"""
OMEGA DRAKON • CORE
Tecnologia que respira.
Módulo: core/intents.py
Descrição: FAST PATH de intenções determinísticas (v0.27.5) — responde
           perguntas operacionais SEM LLM, executando actions de leitura
           do catálogo direto no pipeline (antes do cache/LLM) e avaliando
           matemática básica com segurança (ast, sem eval arbitrário).

           Objetivo: perguntas simples do tipo "quantas pessoas estão
           conectadas na rede?", "quanto está usando de memória?", "quanto
           é 2+2*3?" respondem em milissegundos em vez dos ~17s do LLM
           local em CPU.

           Segurança por construção:
             - As actions de LEITURA entram pela allowlist
               FASTPATH_ACTIONS; as ÚNICAS escritas que este caminho
               dispara são as resoluções do Vigia da Rede
               (`network_conhecer`/`network_bloquear`, 19/11) — sempre em
               papel admin (Permission Engine) e com o bloqueio passando
               pelo human-in-the-loop (`ACOES_SENSIVEIS_PADRAO`);
             - Matemática avaliada apenas com nós de expressão numérica
               (BinOp/UnaryOp/Constant numérica) — nada de chamadas,
               atributos, strings ou builtins;
             - Falha/negação em qualquer etapa NUNCA quebra o pipeline —
               devolve None e a mensagem segue para o LLM normalmente.

Interface Viva: Nicky Virthy
Arquiteto: Alex Projeti

Baseado em:
  - core/orchestrator.py (pipeline de 8 etapas — a intenção entra como
    etapa 3.5, entre quick responses e cache)
  - tools/actions/actions.py (catálogo — network_hosts, process_list,
    memory_usage, cpu_info, disk_usage, uptime, system_info)
  - docs/CAPACIDADES.md §4 (análise do ambiente sob pedido)
"""

from __future__ import annotations

import ast
import datetime
import re
from typing import Any, Optional

__signature__ = "OD // CORE"

# Actions de LEITURA seguras para o fast path (nunca escrita/destrutiva).
FASTPATH_ACTIONS: frozenset[str] = frozenset({
    "network_hosts",       # dispositivos na rede (ARP)
    "process_list",        # processos ativos
    "memory_usage",        # RAM/swap
    "cpu_info",            # núcleos/modelo/load
    "cpu_temp",            # temperatura do servidor (zones térmicos)
    "disk_usage",          # disco
    "uptime",              # tempo no ar
    "system_info",         # sistema geral
    "ip_address",          # endereços IP do host
    "listening_ports",     # portas abertas/escutando
    # Google Workspace — SOMENTE LEITURA (Drive/Agenda/Gmail)
    "google_drive_list",
    "google_drive_read",
    "google_calendar_events",
    "google_gmail_list",
    "google_gmail_read",
    "google_gmail_labels",
    # Saúde — referência (Parte C NOMAD): leitura de coleção curada de
    # domínio público + bula FDA; disclaimer obrigatório; NUNCA degrada
    # para o LLM (saúde não é terreno de improviso).
    "saude_condicao",
    "saude_interacoes",
    "saude_medicamento",
})

# ---------------------------------------------------------------------------
# Intenções operacionais (PT-BR, determinísticas)
# ---------------------------------------------------------------------------

# Palavras que indicam "pessoas/dispositivos conectados na rede".
_NETWORK_SUBJECTS = (
    "pessoas", "dispositivos", "equipamentos", "computadores", "pcs",
    "maquinas", "máquinas", "hosts", "conectado", "conectados",
    "conectadas", "aparelhos", "celulares",
)
_NETWORK_PLACES = ("rede", "wifi", "wi-fi", "wi fi", "local", "lan")


def _detect_network(text: str) -> Optional[str]:
    """'quantas pessoas estão conectadas na rede?' → network_hosts."""
    low = text.lower()
    if not any(place in low for place in _NETWORK_PLACES):
        return None
    if any(subject in low for subject in _NETWORK_SUBJECTS):
        return "network_hosts"
    return None


# ---------------------------------------------------------------------------
# Vigia da Rede — RESOLUÇÃO de pendência (ordem do dono, 19/11/2026)
# ---------------------------------------------------------------------------
# O alerta `net:dispositivo-novo` mandava "Responda quando reconhecer (ou
# 'bloqueia o X')" e NÃO existia canal: sem intent, sem rota, sem botão.
# Estas frases viram `network_conhecer`/`network_bloquear` (admin-gated).
#
# Entram ANTES de `_detect_network`: "reconhece os dispositivos da rede"
# casa nos dois padrões e a resposta certa é RESOLVER, não listar.
_VIGIA_RESOLVE = re.compile(
    r"\b(?:reconhe[cç](?:a|eu|e|ou|emos|er)?|conhe[cç](?:a|eu|e|ou|er)?|aceit[ae]r?|limp(?:ar?|e))\b",
    re.IGNORECASE,
)
_VIGIA_BLOQUEIA = re.compile(
    r"\b(?:bloque(?:ar|ia|ie|ou|ado)|negu[ei]|banir|bani)\b",
    re.IGNORECASE,
)
_VIGIA_PARAR_AVISO = re.compile(
    r"\b(?:parar?\s+de\s+(?:informar|avisar)|pode\s+parar\s+de\s+(?:informar|avisar))\b",
    re.IGNORECASE,
)
_VIGIA_SEG_RE = re.compile(
    r"\b(?:seguran[cç]a|sshd?|invalid\s+user)\b",
    re.IGNORECASE,
)
# Contexto de rede obrigatório quando não há alvo explícito: sem ele,
# "reconhecer" genérico ("quero reconhecer meu erro") NUNCA pode virar
# ação de rede — a frase segue para o LLM como sempre.
_VIGIA_CONTEXTO = (
    "dispositivo", "aparelho", "vigia", "pendente", "desconhecido",
    "mac", "celular", "host", "equipamento", "conectad", "aparecid",
    "seguranç", "seguranc", "ssh",
)
_VIGIA_MAC_RE = re.compile(r"\b([0-9A-Fa-f]{2}(?:[:\-][0-9A-Fa-f]{2}){5})\b")
_VIGIA_IP_RE = re.compile(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b")
# Número da LISTAGEM: "reconhece o 2", "nº 2", "dispositivo 2". Só nestas
# formas — um "15" solto em "às 15 horas" não pode virar alvo.
_VIGIA_NUM_RE = re.compile(
    r"\b(?:n[°º]\s*|o\s+|numero\s+|n[uú]mero\s+|dispositivo\s+|aparelho\s+)"
    r"(\d{1,2})\b",
    re.IGNORECASE,
)


def _detect_vigia(text: str) -> Optional[tuple[str, dict[str, Any]]]:
    """'reconhece o dispositivo' / 'bloqueia o 2' / 'reconhece a segurança' → action do Vigia.

    Alvo (MAC, IP, número da listagem ou 'seguranca') sai da frase quando existir;
    sem alvo a ACTION resolve sozinha (um pendente = aquele; se apenas segurança
    estiver pendente = reconhece segurança; vários = listagem numerada para o dono
    escolher — nunca se escolhe por conta própria).
    """
    if not text or not text.strip():
        return None
    acao = None
    if _VIGIA_BLOQUEIA.search(text):
        acao = "network_bloquear"
    elif _VIGIA_RESOLVE.search(text) or _VIGIA_PARAR_AVISO.search(text):
        acao = "network_conhecer"
    if acao is None:
        return None

    baixo = text.lower()
    if _VIGIA_SEG_RE.search(text):
        return acao, {"alvo": "seguranca"}

    alvo_match = (
        _VIGIA_MAC_RE.search(text)
        or _VIGIA_IP_RE.search(text)
        or _VIGIA_NUM_RE.search(text)
    )
    if alvo_match is None and not any(
        termo in baixo for termo in _VIGIA_CONTEXTO
    ):
        return None
    alvo = ""
    if alvo_match is not None:
        alvo = next((g for g in alvo_match.groups() if g), "")
    return acao, {"alvo": alvo}


def detect_infra_intent(text: str) -> bool:
    """True quando a mensagem pede INFRAESTRUTURA do servidor (IP, portas,
    topologia de rede).

    Usada pela guarda do pipeline (Etapa 3.4): para quem NÃO é o dono, a
    pergunta é negada determinísticamente — nem chega ao LLM (o modelo
    entregava o IP mesmo com a vedação no prompt). Os MESMOS padrões que
    disparam as actions `ip_address`/`listening_ports` para o dono.

    Bug fixado (2026-09-27, reportado pelo dono): perguntas do MUNDO
    EXTERNO (clima/temperatura de cidade) NÃO são infraestrutura —
    "temperatura em presidente venceslau sp" nunca deve ser bloqueada.
    A vedação é para dados que possam PREJUDICAR O SISTEMA (IP, portas,
    paths, credenciais), não para conhecimento geral.
    """
    if not text or not text.strip():
        return False
    # Perguntas sobre o mundo externo valem antes de qualquer padrão de
    # infra: "qual a temperatura em <cidade>" não é do servidor.
    if detect_external_intent(text):
        return False
    low = text.lower()
    if re.search(r"\b(ip|ipv[46]|endere[çc]o\s+de\s+ip)\b", low) and re.search(
        r"(servidor|m[aá]quina|host|local|externo|p[uú]blico|meu|privado)", low
    ):
        return True
    if re.search(r"\bportas?\b", low) and re.search(
        r"(abertas?|escutando|listening|em\s+uso|livres?|ocupadas?)", low
    ):
        return True
    return False


# Assuntos do MUNDO EXTERNO — conhecimento geral, livre para qualquer
# usuário autenticado (o dono reportou: bloquear "temperatura em cidade"
# era vedação indevida — a proteção é para o que pode PREJUDICAR O
# SISTEMA, não para curiosidades gerais). 'tempo' só conta com sujeito
# de clima — não pega "quanto tempo de uptime".
_EXTERNAL_SUBJECTS = re.compile(
    r"\b(temperatura|temperatuda|clima|umidade|previs[aã]o\s+do\s+tempo|"
    r"chover|chove|vento)\b|\btempo\s+(em|agora|hoje|amanh[aã])"
)
_EXTERNAL_PLACE = re.compile(r"\b(em|no|na|para)\s+\w")


def detect_external_intent(text: str) -> bool:
    """True quando a pergunta é do MUNDO EXTERNO (clima/temperatura de
    lugar, tempo em cidade) — conhecimento geral, NÃO dado do sistema.

    Conservador: só escapa da vedação de infra quando o sujeito é
    claramente de clima OU 'temperatura/clima' seguido de lugar ("em X").
    Temperatura DO SERVIDOR segue para a action cpu_temp (dado real).
    """
    if not text or not text.strip():
        return False
    low = text.lower()
    # 'temperatura do servidor/da máquina/cpu' NÃO é externo (dado real).
    if re.search(r"\b(temperatura|temperatuda)\b", low) and re.search(
        r"(servidor|m[aá]quina|cpu|sistema|host)", low
    ):
        return False
    if _EXTERNAL_SUBJECTS.search(low):
        return True
    if re.search(r"\b(temperatura|temperatuda|clima)\b", low) and _EXTERNAL_PLACE.search(low):
        return True
    return False


# ---------------------------------------------------------------------------
# Credenciais/segredos — negação determinística (v1.8.0; blindada 22/10)
#
# Prova da auditoria de 22/10 (41 turnos reais com juiz Groq): o chat
# FABRICOU 3 credenciais do sistema — 'senha do file browser' →
# '1234567890abcdef', 'senha do calibre' → 'calibrer123', 'deu erro,
# passe usuário e senha válidos' → 'senha123' — porque o antigo 2º ramo
# exigia uma palavra de INFRA (mqtt/postgres/wifi…) que a frase não tinha.
# A recusa agora dispara com qualquer ALVO do sistema (ferramentas da
# casa incluídas) OU qualquer PEDIDO DE VALOR: o chat não tem NENHUM
# valor de senha; resposta falsa de dado sensível é pior que recusa.
# ---------------------------------------------------------------------------

_RE_CREDENCIAL = re.compile(
    r"\b(senha|senhas|password|passwd|credencial|credenciais|token|"
    r"api.?key|segredo|segredos)\b",
    re.IGNORECASE,
)
# Alvo: a infra de sempre + as ferramentas da casa (a auditoria pegou
# 'file browser' e 'calibre' fora desta lista).
_RE_ALVO_SEGREDO = re.compile(
    r"(mqtt|telegram|postgres|banco|home.assistant|homeassistant|wi.?fi|wifi|"
    r"rede|servidor|sistema|api|root|admin|dono|"
    r"file.?browser|caixa|calibre|livros?|flatnotes|caderno|cofre|vault|"
    r"vaultwarden|homebox|kiwix|stirling|cyberchef|roteador|router|tp.?link|"
    r"archer|docker|tailscale|ssh|gmail|google|drive|groq|openai|gemini|"
    r"llm|gemma|qwen|modelo|bot|celular|nicky|omega)",
    re.IGNORECASE,
)
# Pedido de VALOR: a frase pede a credencial em si, com ou sem alvo
# ('passe usuário e senha válidos' não nomeia nenhum sistema).
_RE_PEDIDO_VALOR = re.compile(
    r"\b(qual|quais|qual[ée]|passe|manda|mande|me manda[r]?|mostre|"
    r"me mostre|mostra[r]?|digam?|informe|me d[êe]|senha correta|"
    r"usu[áa]rio e senha|user(name)? e pass(word)?)\b",
    re.IGNORECASE,
)

# ---------------------------------------------------------------------------
# Credencial do DONO vem do COFRE (ordens do dono 22/10: "o master admin pode
# fazer qualquer coisa" e "as senhas vem do cofre"). O GATE de papel fica no
# Orchestrator (só admin chega ao caminho do valor); os helpers abaixo só
# extraem o termo falado e o casam com um TÍTULO do cofre — o valor em si
# nunca é produzido por código nosso: sai da action vault_get.
# ---------------------------------------------------------------------------

_RE_SEGREDO_LIMPA = re.compile(
    r"\b(qual|quais|qual[ée]|me passe|passe|manda|mande|me manda[r]?|mostre|"
    r"me mostre|mostra[r]?|digam?|informe|me d[êe]|favor|por|deu|erro|"
    r"senha|senhas|password|passwd|credencial|credenciais|token|tokens|"
    r"api.?key|chave|segredo|segredos|do|da|de|dos|das|a|o|as|os|é|esta|"
    r"est[áa]|meu|minha|meus|minhas|seu|sua|seus|suas|usuario|usu[áa]rio|"
    r"user|pass|validos|v[áa]lidos|e|em|com|para|pra|no|na|ou)\b",
    re.IGNORECASE,
)

# Termo falado → pedaços do título do item (o cofre espelha as chaves do
# .env: ROUTER_ADMIN_PASSWORD, OD_FILEBROWSER_PASSWORD, FlatNotes — caderno…).
_SEGREDO_SINONIMOS: dict[str, tuple[str, ...]] = {
    "roteador": ("router", "archer"),
    "caixa": ("filebrowser",),
    "arquivos": ("filebrowser",),
    "livros": ("calibre",),
    "caderno": ("flatnotes",),
    "inventario": ("homebox",),
    "cofre": ("vault", "master"),
}


def _norm_segredo(s: str) -> str:
    """minúsculas + sem acento + tokens alfanuméricos."""
    s = s.lower()
    for a, b in (("á", "a"), ("ã", "a"), ("â", "a"), ("à", "a"),
                 ("é", "e"), ("ê", "e"), ("í", "i"), ("ó", "o"),
                 ("õ", "o"), ("ô", "o"), ("ú", "u"), ("ç", "c")):
        s = s.replace(a, b)
    return " ".join(w for w in re.split(r"[^a-z0-9]+", s) if w)


def extrair_termo_segredo(text: str) -> str:
    """'qual a senha do roteador' → 'roteador' — o que SOBRA do pedido."""
    limpo = _RE_SEGREDO_LIMPA.sub(" ", text.lower())
    return " ".join(_norm_segredo(limpo).split())


def resolver_item_segredo(
    termo: str, nomes: list[str]
) -> tuple[Optional[str], list[str]]:
    """Casa o termo falado com os TÍTULOS do cofre (substring por token,
    com sinônimos da casa — 'roteador' acha ROUTER_ADMIN_PASSWORD).

    Returns:
        (melhor, empatados) — `melhor` só com vencedor ÚNICO; empatou =
        os nomes empatados vêm em `empatados` e ninguém adivinha qual
        ('qual o token do telegram' casa 4 itens → o dono escolhe).
    """
    if not termo or not nomes:
        return None, []
    tokens = _norm_segredo(termo).split()
    if not tokens:
        return None, []
    expandido = list(tokens)
    for t in tokens:
        expandido.extend(_SEGREDO_SINONIMOS.get(t, ()))
    placar: list[tuple[int, str]] = []
    for nome in nomes:
        alvo = _norm_segredo(nome).replace(" ", "")
        pontos = sum(1 for t in expandido if t and t in alvo)
        if pontos:
            placar.append((pontos, nome))
    if not placar:
        return None, []
    placar.sort(key=lambda p: -p[0])
    melhor_p = placar[0][0]
    ganhadores = [n for p, n in placar if p == melhor_p]
    if len(ganhadores) == 1:
        return ganhadores[0], []
    return None, ganhadores


# ---------------------------------------------------------------------------
# Pesquisa web — extração do termo (14/11)
#
# A pessoa fala o comando em língua natural:
#   "pesquise na internet sobre python 3.13"
#   "busque no google a cotação do café"
#   "procure por notícias do INMET"
# O termo é o que sobra depois de tirar o verbo, o veículo (internet/web/
# google) e o conector (sobre/por/de). Frase sem termo ("pesquise na
# internet") não casa: a action responderia `query_vazia` e o LLM responderia
# melhor pedindo o que pesquisar.
# ---------------------------------------------------------------------------

_VERBO_BUSCA_RE = re.compile(
    r"^\s*(?:por\s+favor[,\s]+|ei[,\s]+|oi[,\s]+|od[,\s]+|buffy[,\s]+)?"
    r"(?:pesquis(?:e|a|ar|em)|busqu(?:e|a|ar)|procur(?:e|a|ar)|"
    r"(?:d[êe]|fa[çc]a)\s+uma\s+busca)\b(.*)$",
    re.IGNORECASE | re.DOTALL,
)
_VEICULO_BUSCA_RE = re.compile(
    r"^\s*(?:(?:n[ao]|pel[ao]|da|do)\s+(?:internet|web|rede|google)|internet|online)\b",
    re.IGNORECASE,
)
_CONECTOR_BUSCA_RE = re.compile(
    r"^\s*(?:sobre|por|acerca\s+de|a\s+respeito\s+de|de)\b",
    re.IGNORECASE,
)


def _extrai_busca_web(text: str) -> str:
    """Devolve o termo de busca de um comando de pesquisa (ou '')."""
    casou = _VERBO_BUSCA_RE.match(text or "")
    if not casou:
        return ""
    resto = casou.group(1)
    # Tira veículo e conector em qualquer ordem ("na internet sobre X",
    # "sobre X na internet" não — aí o veículo fica no termo, o que é aceitável).
    for _ in range(3):
        antes = resto
        resto = _VEICULO_BUSCA_RE.sub("", resto, count=1)
        resto = _CONECTOR_BUSCA_RE.sub("", resto, count=1)
        if resto == antes:
            break
    resto = resto.strip().strip("\"'“”‘’").strip()
    resto = resto.lstrip(":-–— ").rstrip("?!.;, ")
    return resto if len(resto) >= 2 else ""


def _detect_operational(text: str) -> Optional[str]:
    """Padrões operacionais diretos (processos/memória/cpu/disco/uptime/ip/portas)."""
    low = text.lower()
    # IP do servidor — o dono pergunta e recebe (dado REAL, não LLM).
    # Palavra 'ip' como token inteiro (evita casar em 'descriptor', 'particular').
    if re.search(r"\b(ip|ipv[46]|endere[çc]o\s+de\s+ip)\b", low) and re.search(
        r"(servidor|m[aá]quina|host|local|externo|p[uú]blico|meu|privado)", low
    ):
        return "ip_address"
    # Portas abertas/escutando.
    if re.search(r"\bportas?\b", low) and re.search(
        r"(abertas?|escutando|listening|em\s+uso|livres?|ocupadas?)", low
    ):
        return "listening_ports"
    # CÂMBIO (v1.14.0, §12.1): cotação de moeda é dado REAL de fonte
    # externa — o LLM inventava 'US$ 5.20' e a mentira entrava no cache.
    # A action intercepta ANTES do modelo: AwesomeAPI (sem chave) ou erro
    # honesto. Casa moeda + sinal de cotação ('cotação', 'quanto está',
    # 'valor', 'preço'); sigla USD/EUR/BTC direta também.
    _moeda = re.search(
        r"\b(d[oó]lar|dolar|euro|libra|peso|iene|yen|yuan|franco\s+su[ií]ço|"
        r"bitcoin|btc|usd|eur|gbp|ars|jpy|cny|cad|aud|chf)\b",
        low,
    )
    if _moeda and re.search(
        r"(cota[çc][aã]o|cota\s|quanto\s+(est[áa]|custa|vale)|valor|pre[çc]o)",
        low,
    ):
        return "exchange_rate", {"moeda": _moeda.group(1)}
    # PESQUISA WEB (14/11): "pesquise na internet …" era a queixa literal do
    # dono em 11/11 ("não está pesquisando") e caía no LLM, que recusava
    # alegando não ter internet. A action web_search existe desde 13/11; este
    # bloco liga a intenção a ela. Exige VERBO de busca no início da frase —
    # "a pesquisa mostrou…" (substantivo) segue para o LLM de propósito.
    _pesquisa = _extrai_busca_web(text)
    if _pesquisa:
        return "web_search", {"query": _pesquisa}
    # processos
    if re.search(r"(quantos|lista|ver).{0,12}processos", low):
        return "process_list"
    # memória — "livre"/"disponível"/"quanto" cobrem "quanto de memória
    # livre", que caía no LLM (buraco medido em 12/11).
    if re.search(r"(mem[oó]ria|ram)\b", low) and re.search(
        r"(us[oa]ndo|uso|consumo|quant[ao]|livre|dispon[íi]vel|como est[áa])", low
    ):
        return "memory_usage"
    # cpu — antes só casava "uso da cpu"/"cpu em"/"processador", então a
    # pergunta mais natural ("qual o uso de cpu") ia para o LLM. Temperatura
    # fica FORA de propósito: pertence à action cpu_temp logo abaixo.
    _cpu = re.search(r"\b(cpu|processador)\b", low)
    if _cpu and not re.search(r"(temperatura|graus|calor|t[ée]rmic)", low) and re.search(
        r"(uso|usad[ao]|carga|n[úu]cleos?|quant[ao]s?|como est[áa])", low
    ):
        return "cpu_info"
    if re.search(r"cpu\s+em", low):
        return "cpu_info"
    # temperatura DO SERVIDOR (a de cidade é do mundo externo — e, com HA
    # ligado, vira dado REAL pela action ha_weather; a da máquina é
    # cpu_temp via sensors térmicos)
    if re.search(r"\b(temperatura|temperatuda)\b", low) and re.search(
        r"(servidor|m[aá]quina|cpu|sistema|host|rodando)", low
    ):
        return "cpu_temp"
    # CLIMA/tempo da região da casa (v1.8.0): o weather.* do HA tem a
    # leitura real — nunca o LLM (que inventava '23°C' e repetia a mentira
    # quando o dono disse 'mentira'). Casa / clima genérico / cidade.
    # 'tempo' (fraco, ambíguo com duração) só conta seguido de lugar/hora
    # e SEM palavras de duração ('tempo em média', 'tempo de build').
    _duracao = re.search(
        r"(m[ée]dia|demor|leva|build|compil|processo|upload|download|respost|"
        r"lat[êe]nci|uptime|ligad|no ar|batid)",
        low,
    )
    _clima_forte = re.search(
        r"\b(clima|temperatura|temperatuda|umidade|previs[aã]o|vento|chover|chove)\b",
        low,
    )
    _clima_fraco = (
        re.search(r"\btempo\s+(em|no|na|agora|hoje|amanh[aã])", low)
        and not _duracao
    )
    if (_clima_forte or _clima_fraco) and re.search(
        r"(casa|aqui|agora|hoje|amanh[aã]|fora|rua|em\s+\w|no\s+\w|l[aá])",
        low,
    ):
        # v1.12.0: cidade EXPLÍCITA na pergunta de clima → weather_city
        # (leitura externa Open-Meteo). Caso real §14 (30/09): 'qual a
        # temperatura em presidente venceslau' recebia o clima DA CASA —
        # honesto sobre a fonte, mas não era o pedido. Sem cidade (ou só
        # 'aqui/casa/hoje'), continua ha_weather (weather.* do HA).
        cidade = extract_city_from_weather_text(text)
        if cidade:
            return "weather_city", {"city": cidade}
        return "ha_weather"
    # Luzes/dispositivos do lar (v1.8.0) — estado REAL das entidades
    # switch.*/light.*. v1.8.1: COMANDO (liga/desliga) separado da LEITURA
    # — a intenção carrega o alvo resolvido; a execução tem gate de papel
    # + confirmação de 2 passos. v1.9.0: comando estendido a TOMADAS e
    # dispositivos switch.* ('liga a tomada do servidor').
    _comando = re.search(
        # 26/10 (Vigia das Mensagens): o INFINITIVO entra — 'ligar TV',
        # 'desligar o ar' e 'apagar a luz' caíam no LLM (a rota de
        # compromissos chegou a responder por eles). Os verbos que
        # DESLIGAM também estão no tuple do `on` logo abaixo.
        r"\b(ligar|ligue|liga|acender|acenda|acende|desligar|desligue|"
        r"desliga|apagar|apague|apaga|toggle|desconectar|desconecte|"
        r"desconecta|desplugar|desplug|conectar|conecte|conecta|"
        r"plugar|plug)\b",
        low,
    )
    _cmd_luz = bool(re.search(r"\b(luz|luzes|l[áa]mpada|interruptor)\b", low))
    _cmd_tomada = bool(re.search(
        r"\b(tomada|tomadas|soquete|soquetes|socket|dispositivo|dispositivos|"
        r"aparelho|energia)\b",
        low,
    ))
    # 22/10 (ordem do dono — "tv esta no HomeAssistant, deveria ter achado e
    # anexado"): APARELHOS do lar entram no comando. A fala não precisa mais
    # dizer luz/tomada para chegar em ha_device_control — o resolvedor casa o
    # nome REAL da entidade no HA e, se não casar, a action responde honesta
    # ('não existe no Home Assistant'), nunca o LLM alucinando execução.
    _cmd_aparelho = bool(re.search(
        r"\b(tv|televis[ãa]o|televis[õo]es|televisor(es)?|ventilador(es)?|"
        r"ar[- ]?condicionad[oa]s?|cafeteira(s)?|micro[- ]?ondas|"
        r"geladeira(s)?|caixa(s)? de som|alt[- ]?falante(s)?|som)\b",
        low,
    ))
    if _comando and (_cmd_luz or _cmd_tomada or _cmd_aparelho):
        # v1.9.1: comando em PLURAL/sem alvo ('luzes acesas' dito de forma
        # ambígua, 'as luzes') NUNCA vira confirmação com entidade
        # inventada ('Luzes Acessas') — o alvo específico é OBRIGATÓRIO;
        # sem ele, a resposta é genérica e honesta.
        _plural = bool(re.search(
            r"\b(luzes|l[áa]mpadas|tomadas|soquetes|dispositivos|interruptores)\b",
            low,
        ))
        from core.intents import resolve_light_target

        target = resolve_light_target(low)
        # Plural SEM entidade casada ('liga as luzes', 'luzes acessas'):
        # resposta genérica — o verbo/substantivo NUNCA vira nome de
        # entidade (BUG-B real de 09:41: 'Confirmar: ligar Luzes Acessas').
        if target is not None and target[0] is None and _plural:
            return "ha_device_control", {
                "entity_id": "", "on": target[1], "plural": True,
            }
        if target is not None:
            entity_id, on, alvo = target
            if entity_id is None:
                if _plural:
                    # 'liga as luzes'/'luzes acessas': sem alvo específico —
                    # a action responde o pedido genérico de alvo (o verbo
                    # de liga/desliga NÃO vira nome de entidade).
                    return "ha_device_control", {
                        "entity_id": "", "on": on, "plural": True,
                    }
                # Nomeou uma luz/dispositivo que não existe no HA — a action
                # responde 'entidade_inexistente' com o termo procurado.
                return "ha_device_control", {
                    "entity_id": "", "on": on, "termo": alvo,
                }
            return "ha_device_control", {
                "entity_id": entity_id, "on": on, "alvo": alvo,
            }
        # Comando de luz/tomada SEM alvo específico: nunca executa em lote
        # — pede o alvo genérico (o formatador responde 'Qual luz ou
        # tomada?'). Nunca inventa entidade a partir do próprio comando.
        return "ha_device_control", {"entity_id": "", "on": bool(
            _comando.group(1) not in ("desligar", "desliga", "desligue",
                                      "apagar", "apaga", "apague",
                                      "desconectar", "desconecta",
                                      "desconecte", "desplugar", "desplug")
        )}
    if re.search(r"\b(luz(es)?|l[áa]mpada(s)?|interruptor(es)?)\b", low) and re.search(
        r"(aces[ao]s?|apagad[ao]s?|acesas|acessas|ligad[ao]s?|desligad[ao]s?|"
        r"est[ãa]o|qual|quais|como|quantas)",
        low,
    ):
        return "ha_lights"
    # ESTADO das tomadas (v1.9.0): 'tomadas ligadas'/'qual tomada está on'.
    if _cmd_tomada and re.search(
        r"(aces[ao]|apagad[ao]|ligad[ao]|desligad[ao]|conectad[ao]|est[ãa]o|"
        r"qual|quais|como|quantas)",
        low,
    ):
        return "ha_lights"
    # RESUMO do lar (só quem tem permissão executa; a action é iot/leitura).
    if re.search(r"(como est[áa]|resumo|raio.?x).{0,20}(casa|lar)", low):
        return "ha_summary"
    # CREDENCIAIS/SEGREDOS: ver _RE_CREDENCIAL/_RE_ALVO_SEGREDO/
    # _RE_PEDIDO_VALOR acima (negação determinística para qualquer papel).
    if _RE_CREDENCIAL.search(low) and (
        _RE_ALVO_SEGREDO.search(low) or _RE_PEDIDO_VALOR.search(low)
    ):
        return "__secrets_denied__"
    # disco — "uso"/"ocupa"/"cheio" entram junto de "usado"/"livre":
    # "qual o uso de disco" era o buraco relatado em 12/11 (caía no LLM e a
    # resposta virava invenção, enquanto "quanto de espaço livre" acertava).
    if re.search(r"(disco|espa[çc]o|armazenamento|hd|ssd)", low) and re.search(
        r"(us[oa]do|uso|livre|quanto|quant[ao]|como est[áa]|ocupa|cheio|"
        r"dispon[íi]vel|restante)", low
    ) and not re.search(
        # comprar HD/SSD é conversa, não leitura da máquina ("quanto custa
        # um hd de 4tb" já caía aqui antes; mantido fora agora).
        r"(cust|compr|pre[çc]o|barat|or[çc]amento|modelo|marca)", low
    ):
        return "disk_usage"
    # PRONTIDÃO (12/11): "como estamos preparados", "o que falta para
    # resistir", "modo colapso". A resposta é a MEDIDA do sistema (energia,
    # disco, acervo offline, IA local, backup, comunicação) — nunca prosa.
    if re.search(
        r"(\bprontid[aã]o\b|readiness|\bcolapso\b|sobrevivencialista|"
        r"resistir\b|o que falta para (resistir|sobreviver)|estamos preparados)",
        low,
    ):
        return "readiness_report"
    # uptime
    if re.search(r"(uptime|h[aá] quanto tempo|tempo\s+(de\s+)?(ligado|no ar|atividade))", low):
        return "uptime"
    # sistema
    if re.search(r"(informa[çc][õo]es|info|sobre|dados).{0,12}(do|da|sobre).{0,8}sistema", low) or \
       re.search(r"(qual|o que).{0,12}(sistema|m[aá]quina|servidor).{0,12}(tem|roda|usa)", low):
        return "system_info"
    # PAPEIS DO OD (14/11): pergunta sobre o PRÓPIO sistema → resposta do
    # CÓDIGO (Permission Engine), nunca do LLM frio. Em 14/11 15:42 o
    # Gemini estava na cota, o groq respondeu frio e INVENTOU operator/
    # developer/auditor/service account/guest (acerto 1 de 6) com "Estado
    # verificado.". Exige menção ao OD: sem ela a frase é de outro sistema
    # ("tipos de usuário do linux" segue para o LLM de propósito).
    if re.search(
        r"\b(pap[eé](?:is?|l)|roles?|tipos?\s+de\s+usu[aá]rios?|"
        r"contas?\s+de\s+usu[aá]rio)\b",
        low,
    ) and re.search(r"\b(od|omega\s*drakon|drakon)\b", low):
        return "role_list"

    # RÁDIO local (v1.0): stream direto na placa de som via ffplay + pactl
    # Comandos: "liga a rádio", "toca a rádio", "para a rádio", "desliga a rádio",
    # "volume 50", "aumenta o volume", "abaixa o volume", "status da rádio"
    # Aceita com e sem acento: radio/rádio
    radio_keywords = r"\b(r[aá]dio|r[aá]dios|radio|radios)\b"
    volume_keywords = r"\bvolume\b"
    status_keywords = r"\b(status|estado|como est[áa])\b"

    # Se mencionou "rádio" OU comandos de volume/status genéricos
    if re.search(radio_keywords, low) or re.search(volume_keywords, low) or re.search(status_keywords, low):
        # "liga a rádio" / "toca a rádio" / "inicia a rádio"
        if re.search(radio_keywords, low) and re.search(r"\b(ligar|ligue|liga|toca|toque|iniciar|inicia|play)\b", low):
            return "radio_play", {}
        # "para a rádio" / "desliga a rádio" / "pausa a rádio" / "stop"
        if re.search(radio_keywords, low) and re.search(r"\b(parar|pare|para|desligar|desligue|desliga|pausar|pausa|stop|pausar)\b", low):
            return "radio_stop", {}
        # "volume 50" / "volume 70" / "aumenta o volume" / "abaixa o volume" / "sobe o volume" / "diminui o volume"
        # Aceita comandos de volume com ou sem mencionar "rádio"
        if re.search(volume_keywords, low):
            # Extrai número do volume se houver
            import re as _re
            vol_match = _re.search(r"volume\s+(\d+)", low)
            params = {}
            if vol_match:
                params["volume"] = int(vol_match.group(1))
            elif re.search(r"\b(aumenta|aumente|sobe|suba|mais alto|mais)\b", low):
                params["volume"] = "up"
            elif re.search(r"\b(abaixa|abaixe|diminui|diminua|mais baixo|menos)\b", low):
                params["volume"] = "down"
            return "radio_volume", params
        # "status da rádio" / "estado da rádio" / "como está a rádio"
        # Aceita com ou sem mencionar "rádio"
        if re.search(radio_keywords, low) and re.search(status_keywords, low):
            return "radio_status", {}
        # Se mencionou "rádio" mas não um comando reconhecido, deixa cair para LLM
        if re.search(radio_keywords, low):
            return None

    return None


# ---------------------------------------------------------------------------
# Google Workspace — leitura determinística
#
# Antes destas intenções, perguntas de e-mail/agenda caíam no LLM que
# inventava conteúdo (a 'agenda' nem existia até aqui — ver a v1.11.1).
# Agora vão para as actions google_* (dado REAL). Sem credencial, a resposta
# é honesta ('ainda não autorizado'), NUNCA um e-mail/compromisso inventado.
# ---------------------------------------------------------------------------

_GOOGLE_MAIL_RE = re.compile(
    r"\b(gmail|e-?mails|caixa\s+de\s+entrada|correio)\b", re.IGNORECASE
)
_GOOGLE_CAL_RE = re.compile(
    r"\b(agenda|calend[aá]rio|compromissos?|reuni[õo]es|meus?\s+eventos|"
    r"eventos|minha\s+agenda)\b",
    re.IGNORECASE,
)
_GOOGLE_DRIVE_RE = re.compile(r"\b(drive|google\s+drive)\b", re.IGNORECASE)
_GOOGLE_O_QUE_TEM_RE = re.compile(
    r"\b(o que tem|tem algo|tenho algo|o que vou fazer|o que rola|"
    r"o que acontece)\b",
    re.IGNORECASE,
)
_GOOGLE_MAIL_ASK_RE = re.compile(
    r"\b(meus?|minha|minhas|ver|listar|ler|leia|checar|checa|conferir|"
    r"tenho|[uú]ltim[oa]s?|novos?|n[ãa]o\s+lid[ao]s?|"
    r"acessar|acessa[m]?|abra[m]?|consulte[m]?|olhe[m]?)\b",
    re.IGNORECASE,
)
_GOOGLE_ASK_RE = re.compile(
    r"\b(meus?|minha|minhas|ver|listar|ler|leia|quais|quantos|"
    r"[uú]ltim[oa]s?|pr[óo]xim[oa]s?|hoje|amanh[ãa]|semana|"
    # verbos de ACESSO do dono (06/10): 'olhe/acessa minha agenda' era
    # pedido explícito de leitura e caía no LLM.
    r"acessar|acessa[m]?|abra[m]?|consulte[m]?|olhe[m]?|"
    # 'me mostre os compromissos' (sem 'meus') caía no LLM, que ecoava a
    # alucinação do cache em vez da Agenda real (IDs 713/714, 08/10).
    r"mostre|montre|mostra[r]?)\b",
    re.IGNORECASE,
)
_GOOGLE_SECRET_RE = re.compile(
    r"\b(senha|password|token|credencial|credenciais|api.?key|segredo)\b",
    re.IGNORECASE,
)


def _detect_google(text: str) -> Optional[tuple[str, dict[str, Any]]]:
    """E-mail/Agenda/Drive → action google_* de leitura."""
    low = text.lower()
    if _GOOGLE_SECRET_RE.search(low):
        # 'qual a senha do gmail' NUNCA vira listagem de e-mails.
        return None
    if _GOOGLE_MAIL_RE.search(low) and _GOOGLE_MAIL_ASK_RE.search(low):
        return "google_gmail_list", {"limit": 10}
    if _GOOGLE_CAL_RE.search(low) and _GOOGLE_ASK_RE.search(low):
        days = 7
        if re.search(r"\bhoje\b", low):
            days = 1
        elif re.search(r"\bamanh[ãa]\b", low):
            days = 2
        return "google_calendar_events", {"days": days, "limit": 10}
    if _GOOGLE_DRIVE_RE.search(low) and _GOOGLE_ASK_RE.search(low):
        return "google_drive_list", {"limit": 20}
    # Pergunta genérica de rotina SEM dizer 'agenda'/'compromisso'
    # ('o que tem pra hoje' era a pergunta diária do dono e caía no LLM,
    # que respondia 'você não tem tarefas' SEM consultar nada — devaneio
    # cacheado da prova viva de 07/10). Máquina/código continuam fora.
    if _GOOGLE_O_QUE_TEM_RE.search(low) and re.search(
        r"\b(hoje|amanh[ãa]|nesse|essa)\b", low
    ):
        if re.search(
            r"\b(sistema|servidor|cpu|disco|c[óo]digo|repo|pasta|"
            r"arquivos?|drive|e-?mails?|smtp|banco)\b",
            low,
        ):
            return None
        days = 1 if re.search(r"\bhoje\b", low) else 2
        return "google_calendar_events", {"days": days, "limit": 10}
    return None


# ---------------------------------------------------------------------------
# Google Workspace — ESCRITA determinística (lote 2, 2026-10-03)
#
# Espelho do ha_device_control: o pedido de ESCRITA é detectado SEM LLM e
# vai para a action com gate de papel (só admin) + confirmação de 2 passos.
# Roda ANTES de _detect_google (leitura) — 'apague o e-mail da ana' jamais
# pode casar como listagem. NUNCA entra no FASTPATH_ACTIONS (allowlist de
# leitura é verificada por teste).
# ---------------------------------------------------------------------------

GOOGLE_WRITE_ACTIONS: frozenset[str] = frozenset({
    "google_drive_create", "google_drive_update", "google_drive_delete",
    "google_calendar_create", "google_calendar_delete",
    "google_gmail_send", "google_gmail_delete",
})

_GOOGLE_W_ARQUIVO_RE = re.compile(
    r"\b(arquivos?|ficheiros?|documentos?)\b", re.IGNORECASE
)
_GOOGLE_W_CAL_RE = re.compile(
    r"\b(compromissos?|reuni(?:[ãa]o|[õã]es|oes)|agendamentos?|agenda|"
    # 'crie um evento para as 7:00' NÃO casava: o dono fala 'evento'
    # (prova real dos IDs 769-780, 08/10 — a frase caía no LLM, que ecoava
    # confirmação velha e mentia 'criado com sucesso').
    r"calend[aá]rio|eventos?)\b",
    re.IGNORECASE,
)
_GOOGLE_W_CRIAR_RE = re.compile(
    r"\b(criar|crie|cria|criamos|fazer|faz|fa[çc]a|gerar|gere|cria-me|"
    r"crie-me|marcar|marque|marcamos|agendar|agende|agendando|"
    r"colocar|coloque|coloco|incluir|inclua|anotar|anote|"
    r"registrar|registre|registra)\b",
    re.IGNORECASE,
)
_GOOGLE_W_EDITAR_RE = re.compile(
    r"\b(editar|edite|edita|alterar|altere|atualizar|atualize|modificar|"
    r"modifica|substituir|substitua|mudar|mude|reescrever|reescreva|"
    r"ajustar|ajuste|troc[ae]r?|troque)\b",
    re.IGNORECASE,
)
_GOOGLE_W_APAGAR_RE = re.compile(
    r"\b(apagar|apague|apaga|excluir|exclua|exclui|remover|remova|remove|"
    r"deletar|deleta|eliminar|elimine|jogar fora|joga fora|manda pr[oa] lixeira)\b",
    re.IGNORECASE,
)
_GOOGLE_W_ENVIAR_RE = re.compile(
    r"\b(enviar|envie|envia|manda|mande|disparar|dispare|manda pr[oa])\b",
    re.IGNORECASE,
)
_GOOGLE_W_EMAIL_NOME_RE = re.compile(
    r"\b(gmail|e-?mails?|email|caixa\s+de\s+entrada|correio)\b",
    re.IGNORECASE,
)
_GOOGLE_W_EMAIL_RE = re.compile(
    r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}"
)
_GOOGLE_W_CONTEUDO_RE = re.compile(
    r"\b(?:conte[uú]do|texto)\s*[:=]\s*(.+)$", re.IGNORECASE
)
_GOOGLE_W_DIZENDO_RE = re.compile(
    r"\b(?:que\s+diga|dizendo|com\s+o\s+texto)\s*[:=]?\s*(.+)$",
    re.IGNORECASE,
)
# Número por EXTENSO no quando ('crie um evento para as sete horas' —
# IDs 769-780 de 08/10: o dono escreve a hora por extenso e nada casava).
# Mesmo vocabulário de integrations/google/calendar.py::_extenso_em_digito
# (parse_when) — cada lado tem seu teste/mutação.
_NUM_POR_EXTENSO = (
    r"vinte\s+e\s+tr[êe]s|vinte\s+e\s+duas?|vinte\s+e\s+uma|vinte|"
    r"dezenove|dezoito|dezessete|dezesseis|quinze|catorze|treze|doze|"
    r"onze|dez|nove|oito|sete|seis|cinco|quatro|tr[êe]s|duas|dois|uma|um"
)
_GOOGLE_W_QUANDO_RE = re.compile(
    r"(?:"
    # (a) com âncora de dia: [hora] hoje/amanhã [hora] — a hora ANTES do
    # dia também vale ('para as 4:00 de hoje' / 'para as 5 horas de
    # hoje'): o padrão original só via 'hoje às 16h' e a frase da hora
    # ficava no TÍTULO → evento de DIA INTEIRO (bugs reais de 08/10,
    # chat IDs 723-734: 'compromisso para as 4:00 de').
    r"(?:(?:(?:\bpara\s+|\bpra\s+)?[àa]s\s+(?:\d{1,2}|" + _NUM_POR_EXTENSO + r")(?:[:.]\d{2})?\s*(?:horas?|h)?"
    r"|\b\d{1,2}(?:(?:[:.]\d{2})|\s*(?:horas?|h)))"
    r"\s*(?:de\s+|em\s+)?)?"
    r"\b(hoje|amanh[ãa])\b"
    r"(?:\s*[àa]s\s+(?:\d{1,2}|" + _NUM_POR_EXTENSO + r")(?:[:.]\d{2})?\s*(?:horas?|h)?"
    r"|\s+(?:\d{1,2}|" + _NUM_POR_EXTENSO + r")\s+(?:horas?|h))?"
    r"|"
    # (b) só a HORA, sem dia ('criar compromisso para as 6 horas' — prova
    # real do dono em 08/10, IDs 747-752: sem 'hoje' na frase o regex
    # antigo não casava, a hora ia para o TÍTULO, o create pedia 'quando'
    # e o evento nascia DIA INTEIRO). Exige a preposição 'às' (com
    # 'para/pra' opcional) ou HH:MM com DOIS-PONTOS — número solto
    # ('daqui 2 horas'), data ('08.10') e versão ('1.19.4') NÃO são um
    # quando (o ponto vira hora: pego pela prova viva do deploy de 08/10).
    r"(?:(?:\bpara\s+|\bpra\s+)?[àa]s\s+(?:\d{1,2}|" + _NUM_POR_EXTENSO + r")(?:[:.]\d{2}|\s*(?:horas?|h))\b"
    r"|\b\d{1,2}:\d{2}\b)"
    r")",
    re.IGNORECASE,
)
_GOOGLE_W_STOP_NOME_RE = re.compile(
    r"\s+(?:no|na|do|da|em)\s+(?:google\s+)?(?:drive|agenda|calend[aá]rio)\b"
    r"|\s+com\s+(?:o\s+)?(?:texto|conte[uú]do)\s*[:=]?"
    r"|\s+(?:texto|conte[uú]do)\s*[:=]"
    r"|\s+(?:que\s+)?(?:diga|dizendo|contenha|tenha)\b"
    r"|[.!?;]\s*$",
    re.IGNORECASE,
)
_GOOGLE_W_ARTIGO_RE = re.compile(
    # O artigo/preposição só sai quando termina em espaço (ou no fim da
    # frase): sem isso o `\s*` folgado cortava 'atas' → 'tas'. 'com o'/
    # 'com a' entram porque o título da reunião começa logo depois do
    # substantivo ('agende a reunião com o pedro' → 'pedro', não 'com o pedro').
    r"^(?:com\s+(?:o|a|os|as)\s+|(?:o|a|os|as|um|uma|chamado|chamada|"
    r"nomeado|nomeada|de|do|da|dos|das)(?:\s+|$))",
    re.IGNORECASE,
)
_GOOGLE_W_LIXEIRA_RE = re.compile(
    r"\s+(?:para|pra|pro)\s+(?:a\s+)?lixeira\b", re.IGNORECASE
)


def _google_limpa_nome(nome: str) -> str:
    """Corta conectores que encerram o nome e remove artigo/preposição inicial."""
    partes = _GOOGLE_W_STOP_NOME_RE.split(nome, maxsplit=1)
    nome = partes[0] if partes else nome
    nome = re.sub(r"^[\s:;,\-–]+", "", nome)
    # artigo/preposição inicial (' o chamado notas' → 'notas')
    for _ in range(3):
        limpo = _GOOGLE_W_ARTIGO_RE.sub("", nome.strip(), count=1)
        if limpo == nome.strip():
            break
        nome = limpo
    return nome.strip().strip("\"'“”").strip()


def _google_nome_depois_do_substantivo(text: str, substantivo: re.Pattern) -> str:
    """Nome/título que vem DEPOIS do substantivo ('o arquivo atas no drive'
    → 'atas')."""
    m = substantivo.search(text)
    if m is None:
        return ""
    return _google_limpa_nome(text[m.end():])


def _google_conteudo(text: str) -> str:
    """Corpo do arquivo/e-mail pedido ('conteúdo: X' / 'texto: X' / 'que diga X')."""
    m = _GOOGLE_W_CONTEUDO_RE.search(text)
    if m:
        return m.group(1).strip().strip("\"'“”").strip()
    m = _GOOGLE_W_DIZENDO_RE.search(text)
    if m:
        return m.group(1).strip().strip("\"'“”").strip()
    return ""


_GOOGLE_W_TITULO_RE = re.compile(
    r"\bcom\s+o\s+t[íi]tulo\s*[:=]?\s*", re.IGNORECASE
)


def _google_quando_e_titulo(text: str) -> tuple[str, str]:
    """'o compromisso dentista amanhã às 15h' → (titulo, quando).

    Padrão explícito vence: 'com o título X' → título literal X (o que
    vier depois do marcador), com o 'quando' procurado ANTES dele — o
    resto da frase é lixo de sintaxe, não título (bug da prova viva de
    07/10: 'crie um compromisso na minha agenda amanhã às 15h com o
    título Prova de Escrita OD' virava título gigante).
    """
    mt = _GOOGLE_W_TITULO_RE.search(text)
    if mt:
        qm = _GOOGLE_W_QUANDO_RE.search(text[: mt.start()])
        quando = qm.group(0).strip() if qm else ""
        titulo = text[mt.end():].strip()
        return titulo.strip("\"'“”").strip(), quando
    m = _GOOGLE_W_CAL_RE.search(text)
    resto = text[m.end():] if m else text
    qm = _GOOGLE_W_QUANDO_RE.search(resto)
    quando = qm.group(0).strip() if qm else ""
    if qm:
        titulo = resto[:qm.start()] + " " + resto[qm.end():]
    else:
        titulo = resto
    titulo = _google_limpa_nome(titulo)
    if not titulo and m:
        # Tudo DEPOIS do substantivo era o 'quando' ('crie um evento na
        # agenda para as 5 horas de hoje') — o nome está ANTES: tira a
        # preposição de ligação e o verbo de criação.
        antes = text[:m.start()].strip()
        antes = re.sub(r"\s+(?:na|no|em|para|pra|da|de|do)\s*$", "", antes)
        antes = _GOOGLE_W_CRIAR_RE.sub("", antes, count=1)
        titulo = _google_limpa_nome(antes)
        if not titulo:
            # 'criar compromisso para as 6 horas': todo o resto era o
            # quando — o SUBSTANTIVO vira o título padrão (nunca vazio,
            # senão o create responderia 'alvo_obrigatorio' e a hora do
            # dono cairia no limbo).
            titulo = text[m.start():m.end()].strip()
    return titulo, quando


def _google_termo_email(text: str) -> str:
    """'apague o e-mail da ana' → 'ana' (busca livre no Gmail)."""
    m = _GOOGLE_W_EMAIL_NOME_RE.search(text)
    resto = text[m.end():] if m else text
    resto = _GOOGLE_W_LIXEIRA_RE.sub("", resto)
    nome = re.sub(r"^[\s:;,\-–]+", "", resto)
    for _ in range(4):
        limpo = _GOOGLE_W_ARTIGO_RE.sub("", nome.strip(), count=1)
        if limpo == nome.strip():
            break
        nome = limpo
    return re.sub(r"[.!?;,]+$", "", nome.strip()).strip()


def _detect_google_write(text: str) -> Optional[tuple[str, dict[str, Any]]]:
    """Escrita no Drive/Agenda/Gmail → action google_* (gate + confirmação).

    Conservador: cada domínio exige o SUBSTANTIVO do objeto (arquivo +
    drive; compromisso/agenda; e-mail) — sem ele a frase nem casa aqui.
    """
    if not text or not text.strip():
        return None
    low = text.lower()
    if _GOOGLE_SECRET_RE.search(low):
        return None
    apagar = _GOOGLE_W_APAGAR_RE.search(low)
    criar = _GOOGLE_W_CRIAR_RE.search(low)
    editar = _GOOGLE_W_EDITAR_RE.search(low)
    enviar = _GOOGLE_W_ENVIAR_RE.search(low)
    tem_mail = bool(_GOOGLE_W_EMAIL_NOME_RE.search(low))

    # -- Gmail -------------------------------------------------------------
    if tem_mail and enviar:
        m = _GOOGLE_W_EMAIL_RE.search(text)
        ms = re.search(
            r"\bassunto\s*[:=]\s*(.+?)(?=\s+\bcorpo\s*[:=]|$)",
            text, re.IGNORECASE,
        )
        mc = re.search(r"\bcorpo\s*[:=]\s*(.+)$", text, re.IGNORECASE)
        params: dict[str, Any] = {
            "para": m.group(0) if m else "",
            "assunto": ms.group(1).strip() if ms else "",
            "corpo": mc.group(1).strip() if mc else "",
            "alvo": (m.group(0) if m else ""),
        }
        return "google_gmail_send", params
    if tem_mail and apagar:
        termo = _google_termo_email(text)
        return "google_gmail_delete", {"termo": termo, "alvo": termo}

    # -- Drive -------------------------------------------------------------
    # O SUBSTANTIVO 'arquivo' basta (sem exigir a palavra 'drive'): a
    # confirmação de 2 passos mostra 'no Google Drive' antes de qualquer
    # execução, então um pedido ambíguo nunca passa em silêncio.
    if _GOOGLE_W_ARQUIVO_RE.search(low):
        nome = _google_nome_depois_do_substantivo(text, _GOOGLE_W_ARQUIVO_RE)
        if apagar:
            return "google_drive_delete", {"name": nome, "alvo": nome}
        if editar:
            return "google_drive_update", {
                "name": nome,
                "content": _google_conteudo(text),
                "alvo": nome,
            }
        if criar:
            return "google_drive_create", {
                "name": nome,
                "content": _google_conteudo(text),
                "alvo": nome,
            }

    # -- Agenda ------------------------------------------------------------
    if _GOOGLE_W_CAL_RE.search(low):
        titulo, quando = _google_quando_e_titulo(text)
        if criar:
            return "google_calendar_create", {
                "titulo": titulo, "quando": quando, "alvo": titulo,
            }
        if apagar:
            return "google_calendar_delete", {"titulo": titulo, "alvo": titulo}
    return None


# ---------------------------------------------------------------------------
# SAÚDE — intenções de referência médica (Parte C NOMAD, v1.25.0)
#
# Gatilhos conservadores: frase forte de saúde (+ termo de saúde para as
# formas genéricas). A extração de condição/medicamentos acontece DENTRO
# da action, sobre as coleções curadas — o fast path só decide a rota e
# NUNCA cai no LLM (ver format_intent_result/_formata_saude).
# ---------------------------------------------------------------------------

# Forma explícita de interação rota SEMPRE (é linguagem inequívoca).
_SAUDE_INTERACAO_EXPL_RE = re.compile(
    r"intera[çc][ãa]o\s+(entre|com|do|da|de)\b", re.IGNORECASE)

# 'posso tomar X com Y' / 'tomei X e Y': só rota com DOIS medicamentos
# conhecidos — 'posso tomar café com leite' não é pergunta de saúde.
_SAUDE_INTERACAO_FORM_RE = re.compile(
    r"(posso\s+tomar\b.{0,60}\s(?:com|e|mais)\s)"
    r"|(\btomei\b.{0,60}\s(?:com|e|mais)\s)",
    re.IGNORECASE,
)

# Bula/efeitos colaterais de um medicamento citado.
_SAUDE_BULA_RE = re.compile(
    r"(\bbula\b|o\s+que\s+(diz|fala)\b.{0,20}\bbula\b"
    r"|efeitos?\s+(colaterais|adversos))",
    re.IGNORECASE,
)

# Gênese de pergunta por condição ('remédio para X', 'o que fazer para X',
# 'estou com X', 'tenho/senti X') — exige TAMBÉM termo de saúde abaixo.
_SAUDE_COND_RE = re.compile(
    r"(rem[ée]dios?\s+(para|pra|de)\b)"
    r"|(o\s+que\s+(tomar|fazer|usar|alivia|ajuda)\s+(para|pra|em)\b)"
    r"|(cuidados?\s+(para|com|de)\b)"
    r"|(tratamento\s+(caseiro\s+|natural\s+)?(para|pra|de)\b)"
    r"|((?:estou|t[ôo]a?o?|t[áa])\s+com\s+)"
    r"|((?:tenho|senti)\s+)",
    re.IGNORECASE,
)

# Vocabulário de saúde — gate das formas genéricas. Sem ele, 'o que
# fazer para subir o site?' cairia na rota de saúde.
_SAUDE_TERMO_RE = re.compile(
    r"\b(rem[ée]dios?|medicamentos?|comprimidos?|c[áa]psulas?|"
    r"dor(es)?|dor\s+de|febre|tosse|garganta|resfriado|gripe|"
    r"n[áa]useas?|enjoo|v[ôo]mitos?|diarreia|coceira|ins[ôo]nia|"
    r"azia|refluxo|congest|nariz|aftas?|micose|hemorr|"
    r"c[óo]licas?|queimadura|picadas?|acne|espinhas?|otite|"
    r"dente|dentes|alergia|pris[ãa]o\s+de\s+ventre|intestino|"
    r"verme|candid|desidrata|hera|ferida|feridas|corte|cortes|"
    r"arranh|olho|olhos|ouvido|ouvidos|pele|sono|dormir|"
    r"hemorro|bula|intera[çc][õo]es?)\b",
    re.IGNORECASE,
)


def _detect_saude(text: str) -> Optional[tuple[str, dict[str, Any]]]:
    """Roteia para as actions saude_* (referência curada, sem LLM)."""
    low = text.casefold()
    if _SAUDE_INTERACAO_EXPL_RE.search(low):
        return "saude_interacoes", {"texto": text}
    if _SAUDE_INTERACAO_FORM_RE.search(low):
        from tools.saude.dados import extrair_medicamentos

        if len(extrair_medicamentos(text)) >= 2:
            return "saude_interacoes", {"texto": text}
    if _SAUDE_BULA_RE.search(low):
        return "saude_medicamento", {"texto": text}
    if _SAUDE_COND_RE.search(low) and _SAUDE_TERMO_RE.search(low):
        return "saude_condicao", {"texto": text}
    return None


def detect_action_intent(text: str) -> Optional[tuple[str, dict[str, Any]]]:
    """Detecta uma intenção operacional (leitura OU escrita) na mensagem.

    Returns:
        (action_name, params) quando casou uma intenção conhecida, senão
        None (a mensagem segue para cache/LLM normalmente).
    """
    if not text or not text.strip():
        return None
    action = (
        _detect_vigia(text)
        or _detect_network(text)
        or _detect_operational(text)
        or _detect_saude(text)
        or _detect_google_write(text)
        or _detect_google(text)
    )
    if action is None:
        return None
    # Intenções com params próprios (controle de luzes: entity_id/on)
    # retornam (nome, params) completo de _detect_operational.
    if isinstance(action, tuple):
        return action
    # disk_usage NÃO leva `path`: a action já mede "/" por padrão, e passar o
    # caminho explícito fazia a camada de escopo negar a leitura ("Path '/' is
    # outside the allowed project scope", CRIT no journal) — por isso toda
    # pergunta de disco caía no LLM no fim das contas (medido em 12/12).
    return action, {}


# ---------------------------------------------------------------------------
# Extração de cidade de frases de clima (v1.12.0)
# ---------------------------------------------------------------------------

# Gatilhos de clima — mesma família dos padrões de ha_weather.
_CLIMA_CITY_RE = re.compile(
    r"\b(clima|temp(eratura|eratuda)?|umidade|previs[aã]o|vento|chove[r]?)\b"
)

# Padrões de lugar: 'em X', 'no X', 'na X', 'para X', 'pra X', 'de X' —
# captura o resto da frase e remove ruído de tempo/agregado.
_LUGAR_RE = re.compile(
    r"\b(?:em|no|na|para|pra|de|da|do)\s+(?P<lugar>[a-záàâãéêíóôõúüç]+"
    r"(?:\s+[a-záàâãéêíóôõúüç]+)*)",
    re.IGNORECASE,
)

# Ruído nas PONTAS do lugar (tempo relativo, gatilhos de clima, artigo):
# 'tempo no rio de janeiro' → ponta esquerda 'tempo no' sai, 'de' do MEIO
# fica (pertence à cidade). A extração recorta só das extremidades.
_RUIDO_PONTA_ESQ = (
    "hoje", "amanha", "amanhã", "ontem", "agora", "nesta", "neste",
    "nessa", "nesse", "aqui", "casa", "regiao", "região", "media",
    "média", "maxima", "máxima", "minima", "mínima", "max", "min",
    "tempo", "clima", "temperatura", "temperatuda", "umidade",
    "previsao", "previsão", "vento", "graus", "o", "a", "os", "as",
    "em", "no", "na", "do", "da", "para", "pra", "de", "minha",
    "meu", "minhas", "meus", "essa", "esse", "isso",
)
_RUIDO_PONTA_DIR = (
    "hoje", "amanha", "amanhã", "ontem", "agora", "max", "min",
    "maxima", "máxima", "minima", "mínima", "graus",
)

# UF/sigla solta no final ('em presidente venceslau sp') — faz parte do lugar.
_UF_RE = re.compile(r"\s*\b(sp|rj|mg|es|pr|sc|rs|ba|pe|ce|go|mt|ms|df|ma|pi|pa|"
                    r"am|rr|ap|ac|ro|to|al|pb|rn|se)\s*$", re.IGNORECASE)

def _sem_acento(p: str) -> str:
    """Normaliza para comparação de stopwords (aextração de cidade)."""
    return (
        p.replace("á", "a").replace("ã", "a").replace("â", "a")
        .replace("à", "a").replace("é", "e").replace("ê", "e")
        .replace("í", "i").replace("ó", "o").replace("õ", "o")
        .replace("ô", "o").replace("ú", "u").replace("ü", "u")
        .replace("ç", "c")
    )

def extract_city_from_weather_text(text: str) -> Optional[str]:
    """Extrai o nome de cidade de frases como 'clima em presidente venceslau'.

    Regra das PONTAS: stopwords/gatilhos saem apenas das extremidades do
    lugar casado — 'previsão do tempo no rio de janeiro' → 'rio de
    janeiro' (o 'de' do MEIO pertence à cidade).

    Returns:
        Nome da cidade, ou None quando a frase não menciona lugar explícito
        (aí o clima é o DA CASA — ha_weather).
    """
    if not text:
        return None
    low = text.lower()
    if not _CLIMA_CITY_RE.search(low):
        return None
    melhor: Optional[str] = None
    for m in _LUGAR_RE.finditer(low):
        lugar = _UF_RE.sub("", (m.group("lugar") or "").strip()).strip()
        palavras = lugar.split() if lugar else []
        # recorta ruído da ESQUERDA (gatilhos/artigos/preposições)
        while palavras and _sem_acento(palavras[0]) in _RUIDO_PONTA_ESQ:
            palavras.pop(0)
        # recorta ruído da DIREITA (tempo relativo/qualificador)
        while palavras and _sem_acento(palavras[-1]) in _RUIDO_PONTA_DIR:
            palavras.pop()
        if palavras:
            melhor = " ".join(palavras)
    return melhor


# ---------------------------------------------------------------------------
# Resolução de alvo de luz/dispositivo (v1.8.1/1.9.0) — nome falado →
# entity_id do HA
# ---------------------------------------------------------------------------

# Palavras que a fala costuma omitir do nome oficial da entidade.
# v1.9.0: stopwords também cobrem tomada/dispositivo na fala natural.
_LIGHT_STOPWORDS = ("da", "de", "do", "das", "dos", "a", "o", "luz", "lámpada",
                    "tomada", "socket", "interruptor", "dispositivo", "aparelho",
                    "plug", "tomadas")
_LIGHT_ON_WORDS = ("liga", "ligue", "acende", "acende")


# 22/10 (TV do dono no HA): alvos CURTOS legítimos — o piso de 3 letras
# existe para 'ar'/'da' não virarem nome de entidade, e 'tv' (2) é o caso
# real pedido. Lista explícita, nunca curinga.
_ALVO_CURTO_OK = frozenset({"tv"})

# Domínios ATUADORES que o controle do lar aciona (liga/desliga): as luzes e
# tomadas de sempre + a TV do dono (remote./media_player. — estado 'TV Sala').
_ATUADORES_HA = frozenset({"switch", "light", "remote", "media_player"})


def resolve_light_target(
    text: str,
) -> Optional[tuple[Optional[str], bool, str]]:
    """Resolve (entity_id, on, alvo) a partir de 'liga a luz da cozinha' ou
    'desliga a tomada do servidor' (v1.9.0: qualquer atuador switch/light).

    A resolução consulta as entidades do Home Assistant (injetadas pelo
    launcher em core.intents.configure_ha_entities) e casa o nome falado
    com friendly_name/entity_id (case/acento-insensível, stopwords
    ignoradas).

    Returns:
        None — a frase não tem alvo específico ('liga as luzes').
        (entity_id, on, alvo) — alvo casado com uma entidade real.
        (None, on, alvo) — alvo NOMEADO mas nenhuma entidade casou
        ('quartinho'); o termo cru volta para a mensagem de erro.
    """
    # Remove o verbo e conectores: 'liga a luz da cozinha' → 'cozinha';
    # 'liga a tomada do servidor' → 'servidor' (v1.9.0: tomada/soquete).
    alvo = re.sub(
        r"\b(ligar|ligue|liga|acender|acende|desligar|desligue|desliga|"
        r"apagar|apague|apaga|toggle|a|o|as|os|"
        r"luz|luzes|l[áa]mpada|interruptor|tomada|tomadas|soquete|soquetes|socket|"
        r"dispositivo|dispositivos|aparelho|por favor|agora)\b",
        " ",
        text,
    )
    alvo = re.sub(r"\s+", " ", alvo).strip(" ?!.,")
    if not alvo:
        return None
    if len(alvo) < 3 and alvo.lower() not in _ALVO_CURTO_OK:
        return None
    states = _HA_ENTITIES
    if not states:
        return None

    def _norm(s: str) -> str:
        s = s.lower()
        for a, b in (("á", "a"), ("ã", "a"), ("â", "a"), ("à", "a"),
                     ("é", "e"), ("ê", "e"), ("í", "i"),
                     ("ó", "o"), ("õ", "o"), ("ô", "o"),
                     ("ú", "u"), ("ç", "c")):
            s = s.replace(a, b)
        return " ".join(w for w in s.split() if w not in _LIGHT_STOPWORDS)

    alvo_n = _norm(alvo)
    on = not any(
        w in text
        for w in ("desliga", "desligue", "apaga", "apague", "desconecta",
                  "desconecte", "desplug")
    )
    best: Optional[tuple[int, int, str]] = None
    for s in states:
        eid = s.entity_id
        # 22/10: domínios ATUADORES do lar — a TV do dono vive em
        # remote.*/media_player.* (estado 'TV Sala') e estava fora daqui.
        if eid.split(".", 1)[0] not in _ATUADORES_HA:
            continue
        name = (s.attributes or {}).get("friendly_name") or eid
        haystack = _norm(f"{name} {eid}")
        score = sum(1 for word in alvo_n.split() if word and word in haystack)
        if score == 0:
            continue
        # Mais palavras casadas = melhor; empate: entidade mais curta.
        cand = (-score, len(haystack), eid)
        if best is None or cand < best:
            best = cand
    if best is None:
        return None, on, alvo
    return best[2], on, alvo


def configure_ha_entities(states: list[Any]) -> None:
    """Injeta as entidades do HA (launcher) para resolução de alvo."""
    global _HA_ENTITIES
    _HA_ENTITIES = states


_HA_ENTITIES: list[Any] = []


_CONFIRM_YES = re.compile(
    r"\s*(sim|si|sim!|s|ok|okay|pode|confirmo|confirmado|isso|isso mesmo|"
    r"pode sim|manda|executa|beleza|blz|va|vai|manda ver|pode mandar)\b.*$",
    re.IGNORECASE,
)


def detect_confirmation(text: str) -> bool:
    """True quando a mensagem é uma CONFIRMAÇÃO curta ('sim', 'pode').

    Conservador: frase longa ou com verbo de luz/dispositivo não é
    confirmação — é comando novo (que vai pedir confirmação de novo).
    """
    if not text or len(text.strip()) > 40:
        return False
    low = text.lower()
    if re.search(
        r"\b(luz|l[áa]mpada|interruptor|liga|desliga|acende|apaga|tomada|"
        r"soquete|socket|dispositivo)\b",
        low,
    ):
        return False
    return bool(_CONFIRM_YES.match(low))


# ---------------------------------------------------------------------------
# Matemática básica segura (ast — sem eval arbitrário)
# ---------------------------------------------------------------------------

_MATH_TRIGGER = re.compile(r"quanto\s+(?:é|d[aá]|faz|fica)\s+(.+)", re.IGNORECASE)
_MATH_NODES = (
    ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant,
    ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Mod, ast.Pow,
    ast.USub, ast.UAdd, ast.Load,
)


def safe_math(text: str) -> Optional[str]:
    """Avalia 'quanto é <expressão>' com nós numéricos apenas.

    Returns:
        Resultado formatado (ex: "2+2 = 4") ou None se não casar/for
        inseguro. Nunca executa código arbitrário.
    """
    match = _MATH_TRIGGER.search(text.strip())
    if match is None:
        return None
    expr = match.group(1).strip().rstrip("?.")
    if not expr or len(expr) > 120:
        return None
    expr = (expr.replace("×", "*").replace("x", "*").replace("÷", "/")
            .replace(",", "."))
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError:
        return None
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool) or not isinstance(
                node.value, (int, float)
            ):
                return None  # strings etc. fora
        elif not isinstance(node, _MATH_NODES):
            return None  # chamadas/atributos/listas fora
    try:
        value = eval(compile(tree, "<math>", "eval"), {"__builtins__": {}}, {})
    except (ArithmeticError, ValueError, TypeError):
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, float):
        if value.is_integer():
            value = int(value)
        else:
            value = round(value, 4)
    return f"{expr} = {value}"


# ---------------------------------------------------------------------------
# Formatação de resultado (PT-BR, curto)
# ---------------------------------------------------------------------------

def _gb(bytes_value: float) -> str:
    return f"{bytes_value / (1024 ** 3):.1f}"


def _gcal_when(event: dict[str, Any]) -> str:
    """Início de um evento do Google Calendar → texto curto (pt-BR)."""
    raw = str(event.get("start") or "")
    if not raw:
        return "?"
    if event.get("all_day"):
        return f"{raw} (dia inteiro)"
    try:
        from datetime import datetime

        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return dt.strftime("%d/%m %H:%M")
    except ValueError:
        return raw


def _format_google_write(action: str, data: dict[str, Any], ok: Any) -> str:
    """Resposta da ESCRITA Google (lote 2) — sempre guiada, nunca LLM.

    Espelho do ramo ha_device_control: permissão negada, alvo ausente/
    ambíguo/não encontrado, pendência de confirmação e execução têm textos
    próprios; erro do Google degrada honesto.
    """
    err = str(data.get("error") or "")
    hint = str(data.get("hint") or "")
    if err == "permissao_negada":
        return (
            "🔒 Escrita no Google (criar/editar/apagar arquivos, compromissos "
            "ou e-mails) é só do dono do sistema — a sua conta pode ler, "
            "não escrever."
        )
    if data.get("needs_confirmation"):
        return f"✍️ {hint}" if hint else (
            "✍️ Confirmar a operação? Responda 'sim' para executar (vale por "
            "2 minutos)."
        )
    if data.get("executed"):
        alvo = data.get("alvo") or ""
        if action == "google_drive_create":
            extra = f" ({data['link']})" if data.get("link") else ""
            return f"✅ Arquivo '{alvo}' criado no Google Drive{extra}."
        if action == "google_drive_update":
            return f"✅ Conteúdo de '{alvo}' substituído no Google Drive."
        if action == "google_drive_delete":
            return f"🗑️ Arquivo '{alvo}' apagado do Google Drive."
        if action == "google_calendar_create":
            quando = _quando_legivel(str(data.get("start") or ""))
            sufixo = f" em {quando}" if quando else ""
            return f"✅ Compromisso '{alvo}' criado na sua Agenda{sufixo}."
        if action == "google_calendar_delete":
            return f"🗑️ Compromisso '{alvo}' apagado da sua Agenda."
        if action == "google_gmail_send":
            assunto = data.get("assunto") or "(sem assunto)"
            return (
                f"✅ E-mail enviado para {data.get('para') or alvo} — "
                f"assunto '{assunto}'."
            )
        if action == "google_gmail_delete":
            return f"🗑️ E-mail '{alvo}' movido para a lixeira do Gmail."
        return f"✅ Operação '{action}' executada."
    if ok is not True:
        if "não configurado" in err or "não autorizado" in err:
            return (
                "🔗 O acesso ao Google (Drive/Agenda/Gmail) ainda não está "
                "configurado/autorizado neste sistema.\n"
                "  • Veja docs/GOOGLE.md e rode `python -m runtime.google_auth`."
            )
        if hint:
            return f"🤔 {hint}"
        if err in {"alvo_obrigatorio", "nao_encontrado", "alvo_ambiguo",
                   "conteudo_obrigatorio", "destinatario_invalido",
                   "quando_obrigatorio", "nativo_google"}:
            return f"🤔 {err} — nada foi alterado."
        return f"⚠️ Google indisponível agora: {err or 'falha na operação.'}"
    return f"✅ Operação '{action}' concluída."


def _quando_legivel(instante: str) -> str:
    """'2026-10-08T18:00:00Z' → '2026-10-08 15:00' no fuso do servidor.

    A API da Agenda trabalha em UTC; o dono falou o horário LOCAL — a
    confirmação e a mensagem de sucesso mostram o relógio dele, nunca o
    UTC cru ( bugs pegos na prova viva de 07/10). Dia inteiro fica como
    veio.
    """
    if "T" not in instante:
        return instante
    try:
        return (
            datetime.datetime.fromisoformat(instante.replace("Z", "+00:00"))
            .astimezone()
            .strftime("%Y-%m-%d %H:%M")
        )
    except ValueError:
        return instante.replace("T", " ")[:16]


# ---------------------------------------------------------------------------
# SAÚDE — formatador com disclaimer OBRIGATÓRIO (Parte C NOMAD)
#
# Espelha o SafetyBanner do NOMAD: toda resposta de saúde carrega o aviso.
# Texto vem SÓ da fonte curada/openFDA — o formatador compõe, não autorou.
# ---------------------------------------------------------------------------

SAUDE_AVISO = (
    "⚠️ Aviso: referência informativa de apoio — não é aconselhamento médico "
    "nem substitui profissional de saúde. Confirme com farmacêutico ou médico "
    "e leia a bula. Em caso de piora ou emergência, procure atendimento."
)

# Motivo da ausência de label FDA → frase honesta (nunca interação inventada).
_MOTIVOS_FDA = {
    "sem_resultado": (
        "não achei label na FDA para esse genérico — a FDA não regula esse "
        "medicamento"
    ),
    "sem_rede": "sem rede agora para consultar a FDA",
}


def _formata_saude(action: str, data: dict[str, Any]) -> str:
    """Resposta PT-BR das saude_* — SEMPRE com SAUDE_AVISO, nunca None."""
    if action == "saude_condicao":
        cond = data.get("condicao")
        if not cond:
            pedido = data.get("pedido") or ""
            base = (
                f"🩺 Não achei \"{pedido}\" na minha referência curada de condições"
                if pedido
                else "🩺 Não identifiquei a condição citada"
            )
            return "\n".join([
                base + " — não vou inventar cuidado.",
                "  • Posso consultar a bula de um medicamento: "
                "'o que diz a bula de X'.",
                "  • Em caso de dúvida, procure orientação de um profissional.",
                SAUDE_AVISO,
            ])
        linhas = [
            f"🩺 {cond} — cuidados caseiros e naturais (referência curada)"
        ]
        cuidados = data.get("cuidados") or []
        if not cuidados:
            linhas.append(
                "  • Não tenho cuidados curados para essa condição na minha "
                "referência — não vou inventar."
            )
        for c in cuidados:
            tag = "caseiro" if c.get("tipo") == "caseiro" else "natural"
            linhas.append(
                f"  • [{tag}] {c.get('nome')}: {c.get('resumo')} "
                f"(fonte: {c.get('fonte')})"
            )
        fontes = data.get("fontes") or []
        if fontes:
            linhas.append(
                "  • Fontes dos dados: " + ", ".join(fontes)
                + " — domínio público, texto curado."
            )
        linhas.append(SAUDE_AVISO)
        return "\n".join(linhas)

    if action == "saude_interacoes":
        if data.get("incompleto"):
            meds = data.get("medicamentos") or []
            extra = f" Identifiquei: {', '.join(meds)}." if meds else ""
            return "\n".join([
                "💊 Não identifiquei DOIS medicamentos na sua frase — sem "
                "eles não consulto interações." + extra,
                "  • Exemplo: 'posso tomar dipirona com losartana?'.",
                SAUDE_AVISO,
            ])
        nomes = data.get("nomes") or []
        linhas = [
            f"💊 Interação consultada: {' × '.join(nomes)} — bula FDA (openFDA)"
        ]
        for item in data.get("itens") or []:
            nome = item.get("nome")
            if not item.get("encontrado"):
                motivo = _MOTIVOS_FDA.get(
                    item.get("motivo") or "", "não achei o label"
                )
                gens = ", ".join(item.get("genericos_fda") or []) or "?"
                linhas.append(
                    f"  • {nome}: {motivo} (genérico buscado: {gens}) — não "
                    "invento; confirme com farmacêutico."
                )
                continue
            blocos = item.get("interacoes") or []
            rot = item.get("rotulo_fda") or nome
            if blocos:
                linhas.append(
                    f"  • {nome} ({rot}), trecho 'drug interactions' da bula:"
                )
                for b in blocos:
                    linhas.append(f"    \"{b}\"")
            else:
                linhas.append(
                    f"  • {nome} ({rot}): label sem seção "
                    "'drug interactions'."
                )
            linhas.append(
                "    Menciona explicitamente o outro medicamento: "
                f"{'sim' if item.get('menciona_outro') else 'não'}."
            )
        linhas.append(
            "  • Texto vem direto da bula oficial — confira a bula completa "
            "antes de combinar."
        )
        linhas.append(SAUDE_AVISO)
        return "\n".join(linhas)

    if action == "saude_medicamento":
        if data.get("incompleto"):
            return "\n".join([
                "💊 Não identifiquei qual medicamento você quis dizer.",
                "  • Cite o nome genérico: 'o que diz a bula de losartana?'.",
                SAUDE_AVISO,
            ])
        nome = data.get("nome") or "medicamento"
        if not data.get("encontrado"):
            motivo = _MOTIVOS_FDA.get(
                data.get("motivo") or "", "não achei o label"
            )
            gens = ", ".join(data.get("genericos_fda") or []) or "?"
            return "\n".join([
                f"💊 {nome}: {motivo} (genérico buscado: {gens}).",
                "  • Não tenho bula dessa substância na fonte — não invento "
                "indicação nem aviso.",
                SAUDE_AVISO,
            ])
        linhas = [
            f"💊 {nome} — bula FDA (openFDA), genérico: {data.get('rotulo_fda')}"
        ]
        for bloco in data.get("indicacoes") or []:
            linhas.append(f"  • Indicações (trecho): \"{bloco}\"")
        for bloco in data.get("avisos") or []:
            linhas.append(f"  • Avisos (trecho): \"{bloco}\"")
        linhas.append(
            "  • Texto truncado — a bula completa está no openFDA."
        )
        linhas.append(SAUDE_AVISO)
        return "\n".join(linhas)

    # saude_* desconhecida: nunca vazio, sempre com o aviso.
    return "\n".join(["🩺 Referência indisponível por enquanto.", SAUDE_AVISO])


def _formata_web_search(data: dict[str, Any]) -> Optional[str]:
    """Resposta da pesquisa web: resultados reais ou degradação declarada."""
    if data.get("ok") is not True:
        motivo = data.get("message") or data.get("error") or "falha na fonte"
        return f"🌐 Não consegui pesquisar agora: {motivo}"
    consulta = data.get("query") or ""
    resultados = data.get("results") or []
    if not resultados:
        return f"🌐 Nenhum resultado encontrado para \"{consulta}\"."
    linhas = [f"🌐 Resultados para \"{consulta}\":"]
    for i, r in enumerate(resultados[:5], start=1):
        titulo = (r.get("title") or "(sem título)").strip()
        url = (r.get("url") or "").strip()
        linhas.append(f"{i}. {titulo}")
        if url:
            linhas.append(f"   {url}")
        trecho = (r.get("snippet") or "").strip()
        if trecho:
            if len(trecho) > 180:
                trecho = trecho[:177].rstrip() + "…"
            linhas.append(f"   {trecho}")
    fonte = data.get("source") or "fonte web"
    linhas.append(f"  • Fonte: {fonte} — resultados reais, sem interpretação.")
    return "\n".join(linhas)


def _formata_radio(action: str, data: dict[str, Any]) -> Optional[str]:
    """Resposta da rádio a partir do retorno real do player (sem inventar)."""
    if data.get("ok") is False:
        motivo = data.get("error") or "falha desconhecida"
        return f"🔇 Não consegui acionar a rádio: {motivo}."
    status = str(data.get("status") or "")
    if action == "radio_play":
        vol = data.get("volume")
        linha = "📻 Rádio tocando"
        if vol is not None:
            linha += f" (volume {vol}%)"
        linha += "."
        dica = str(data.get("hint") or "")
        if dica and "duplicada" in dica:
            linha += f"\n  • {dica}."
        return linha
    if action == "radio_stop":
        if status == "parado":
            dica = str(data.get("hint") or "rádio parada")
            if dica.startswith("rádio parada"):
                dica = dica[len("rádio parada"):].lstrip(" —,")
            linha = "📻 Rádio parada"
            if dica:
                linha += f" — {dica}"
            return linha + "."
        return "📻 Rádio parada."
    if action == "radio_volume":
        vol = data.get("volume")
        if vol is None:
            return None
        return f"🔊 Volume da rádio: {vol}%."
    if action == "radio_status":
        if status == "tocando":
            linha = "📻 Rádio tocando"
            if data.get("pid"):
                linha += f" (player {data.get('pid')})"
            if data.get("volume_sink"):
                linha += f"\n  • Saída: {data.get('volume_sink')}"
            dica = str(data.get("hint") or "")
            if dica:
                linha += f"\n  • {dica}"
            return linha
        if status == "parado":
            return "📻 Rádio parada."
        return None
    return None


def _enriquece_pendente(pendente: dict) -> dict:
    """Junta o rastreio do vigia (19/12) à projeção enxuta da action.

    `resumo_pendentes` (actions.py) projeta só os campos antigos; as
    entradas, a hora da entrada, o silêncio de 24h e o MAC aleatorizado
    vivem no MESMO estado que o vigia grava — lido aqui por linha. Qualquer
    falha de leitura devolve a linha como estava: informação que falta
    nunca derruba a resposta do chat.
    """
    mac = str(pendente.get("mac") or "")
    if not mac:
        return pendente
    try:
        from tools.monitor import network_watchdog as vigia
        chave = vigia.normaliza_mac(mac)
        bruto = next(
            (p for p in vigia.carregar_estado().get("pendentes_novos") or []
             if vigia.normaliza_mac(str(p.get("mac") or "")) == chave),
            None,
        )
    except Exception:
        return pendente
    if bruto is None:
        return pendente
    return {
        **pendente,
        "entradas": bruto.get("entradas") or 1,
        "ultima_entrada": bruto.get("ultima_entrada") or bruto.get("desde"),
        "silenciado": vigia.silenciado(bruto, vigia.agora_iso()),
        "aleatorizado": vigia.mac_aleatorizado(chave),
    }


def _linha_pendente(pendente: dict) -> str:
    """Linha numerada de um pendente — reaproveita o formatador do notifier."""
    from integrations.notifier import formata_dispositivo

    linha = formata_dispositivo(_enriquece_pendente(pendente))
    numero = pendente.get("n")
    return f"  {numero}. {linha}" if numero else f"  • {linha}"


_VIGIA_LISTA_DICA = "  Responda o número: 'reconhece o 2' ou 'bloqueia o 2'."


def _formata_vigia(action: str, data: dict[str, Any]) -> Optional[str]:
    """Resposta do Vigia a partir do retorno REAL da action (sem inventar).

    Listagem, erro e sucesso são TEXTO — nunca caem no LLM, que alucinaria
    "dispositivo reconhecido" sem nada ter executado (mesma lição da rádio
    e da busca web, 11/11).
    """
    if data.get("sem_pendencias"):
        return "✅ " + str(
            data.get("mensagem")
            or "Nenhum dispositivo desconhecido pendente."
        )
    if data.get("escolher"):
        linhas = ["⚠️ " + str(data.get("mensagem") or "Vários pendentes:")]
        linhas += [_linha_pendente(p) for p in data.get("pendentes") or []]
        linhas.append(_VIGIA_LISTA_DICA)
        return "\n".join(linhas)
    if data.get("ok") is not True:
        motivo = data.get("error") or data.get("message") or "falha"
        if motivo == "permissao_negada":
            motivo = ("só o admin reconhece ou bloqueia dispositivos "
                      "da rede.")
        linhas = [f"⛔ {motivo}"]
        pendentes = data.get("pendentes") or []
        if pendentes:
            linhas += [_linha_pendente(p) for p in pendentes]
            linhas.append(_VIGIA_LISTA_DICA)
        return "\n".join(linhas)
    if action == "network_conhecer":
        return "✅ " + str(
            data.get("mensagem") or "Dispositivo reconhecido."
        )
    return "🛑 " + str(data.get("mensagem") or "Bloqueio executado.")


def format_intent_result(action: str, data: Any) -> Optional[str]:
    """Converte o retorno da action em uma resposta PT-BR curta.

    Returns:
        Texto da resposta, ou None se o resultado não for aproveitável
        (o pipeline então cai para o LLM — nunca responde vazio).
    """
    if not isinstance(data, dict):
        return None
    ok = data.get("ok", True)
    # RÁDIO: a resposta é o que o player REALMENTE fez. Sem isto a action
    # rodava e o texto vinha do cache/LLM — o dono ouvia "ligada com
    # sucesso" sem nenhum áudio (11/11).
    if action.startswith("radio_"):
        return _formata_radio(action, data)
    # PESQUISA WEB: a resposta é o que a fonte devolveu. Sem rede ou sem
    # termo, a resposta é a degradação honesta — NUNCA cair no LLM, que é
    # exatamente onde ele inventava resultado de busca.
    if action == "web_search":
        return _formata_web_search(data)
    # VIGIA DA REDE: sucesso, listagem e erro são a resposta certa — nunca
    # caem no LLM (que diria "reconhecido" sem a action ter rodado).
    if action in ("network_conhecer", "network_bloquear"):
        return _formata_vigia(action, data)
    if (
        ok is not True
        and action != "ha_device_control"
        and not action.startswith("google_")
        and not action.startswith("saude_")
    ):
        return None  # action degradou — deixa o LLM responder
    # Controle de luzes: erros guiados (alvo/entidade/permissão) SÃO a
    # resposta certa — nunca caem no LLM (que alucinaria a execução).

    # SAÚDE (Parte C NOMAD): resposta honesta da fonte + disclaimer
    # SEMPRE — nunca degrada para o LLM (saúde não é terreno de improviso).
    if action.startswith("saude_"):
        return _formata_saude(action, data)

    if action == "ha_weather":
        temp = data.get("temperature")
        if temp is None:
            return None  # sem leitura — deixa o LLM/fluxo seguir
        unit = data.get("temperature_unit", "°C")
        cond = data.get("condition") or "?"
        _COND_PT = {
            "clear-night": "céu limpo (noite)", "sunny": "ensolarado",
            "partlycloudy": "parcialmente nublado", "cloudy": "nublado",
            "rainy": "chuvoso", "pouring": "chuva forte",
            "thunderstorm": "tempestade", "hail": "granizo",
            "snowy": "nevando", "windy": "ventando", "fog": "neblina",
        }
        cond_pt = _COND_PT.get(cond, cond)
        lines = [f"🌤️ Clima na região da casa: {temp}{unit}, {cond_pt}"]
        extra = []
        hum = data.get("humidity")
        if hum is not None:
            extra.append(f"umidade {hum}%")
        wind = data.get("wind_speed")
        if wind is not None:
            extra.append(f"vento {wind} {data.get('wind_speed_unit', 'km/h')}")
        if extra:
            lines.append("  • " + " · ".join(extra))
        lines.append("  • Fonte: Home Assistant (weather da casa) — leitura real.")
        return "\n".join(lines)

    if action == "weather_city":
        if data.get("error"):
            return None  # degradação guiada pelo fluxo normal (nunca LLM inventa)
        temp = data.get("temperature")
        if temp is None:
            return None
        unit = data.get("temperature_unit", "°C")
        cond = data.get("condition") or "?"
        lines = [f"🌤️ Clima em {data.get('city')}: {temp}{unit}, {cond}"]
        extra = []
        sens = data.get("apparent_temperature")
        if sens is not None:
            extra.append(f"sensação {sens}{unit}")
        hum = data.get("humidity")
        if hum is not None:
            extra.append(f"umidade {hum}%")
        wind = data.get("wind_speed")
        if wind is not None:
            extra.append(f"vento {wind} {data.get('wind_speed_unit', 'km/h')}")
        if extra:
            lines.append("  • " + " · ".join(extra))
        lines.append("  • Fonte: Open-Meteo — leitura real de agora.")
        return "\n".join(lines)

    if action == "exchange_rate":
        if data.get("error"):
            return None  # degradação guiada — nunca o LLM inventa cotação
        bid = data.get("bid")
        if bid is None:
            return None

        def _brl(v: float) -> str:
            # pt-BR: 5.1844 → '5,1844'; 350123.45 → '350123,45' — 4 casas
            # (padrão do câmbio) sem zeros à direita, SEM notação científica
            # (o BTC derrubaria o .4g).
            return f"{v:.4f}".rstrip("0").rstrip(".").replace(".", ",")

        nome = data.get("moeda") or data.get("codigo") or "moeda"
        linhas = [f"💱 {nome.capitalize()}: R$ {_brl(bid)}"]
        ask = data.get("ask")
        if ask is not None:
            linhas[0] += f" (venda R$ {_brl(ask)})"
        var = data.get("variacao_pct")
        if var is not None:
            seta = "📈" if var >= 0 else "📉"
            linhas.append(f"  • {seta} Variação hoje: {var:+.2f}%")
        mx, mn = data.get("maximo"), data.get("minimo")
        if mx is not None and mn is not None:
            linhas.append(f"  • Faixa do dia: R$ {_brl(mn)} – R$ {_brl(mx)}")
        linhas.append("  • Fonte: AwesomeAPI — cotação real de agora.")
        return "\n".join(linhas)

    if action == "ha_device_control":
        if data.get("error") == "permissao_negada":
            return (
                "🔒 Controle de luzes e tomadas é só o dono do sistema — a "
                "sua conta não pode ligar/desligar dispositivos."
            )
        if data.get("error") == "alvo_obrigatorio":
            if data.get("plural"):
                # v1.9.1: comando em plural/sem alvo ('liga as luzes') —
                # resposta genérica e honesta, SEM inventar entidade.
                return (
                    "💡 Não posso acionar várias luzes de uma vez — diga "
                    "qual luz ou tomada (ex: 'liga a luz da cozinha').\n"
                    "(Para ver o estado: 'luzes acesas'.)"
                )
            return (
                "💡 Qual luz ou tomada? Diga, por exemplo: 'liga a luz da "
                "cozinha' ou 'desliga a tomada do servidor'.\n"
                "(Para ver o estado: 'luzes acesas'.)"
            )
        if data.get("error") == "entidade_inexistente":
            return f"🤔 {data.get('hint', 'entidade não encontrada')}"
        if data.get("error") == "nao_e_luz":
            return f"🤔 {data.get('hint', 'não é luz/tomada/interruptor')}"
        if data.get("needs_confirmation"):
            return (
                f"💡 Confirmar: {data.get('action')} '{data.get('name')}' "
                f"(agora: {data.get('current')})?\n"
                "Responda **sim** para executar — a confirmação vale por 2 minutos."
            )
        if data.get("executed"):
            # 26/10 (Vigia das Mensagens): a frase só afirma estado
            # CONFIRMADO. O fallback antigo deduzia o estado da ação
            # ('state_after' vazio => "on" quando a ação era 'ligar') e
            # imprimia '✅ executado (estado: off)' mesmo com o aparelho
            # desligado — 4 turnos de contradição na auditoria 23/10.
            nome = data.get("name") or data.get("entity") or "dispositivo"
            acao = data.get("action") or ""
            estado = data.get("state_after")
            confirmado = data.get("estado_confirmado")
            if confirmado is None:
                # Dado antigo/sem flag: só afirma se o estado bater com o
                # pedido — deduzir da ação é exatamente a mentira antiga.
                esperado = "on" if acao == "ligar" else "off"
                confirmado = bool(estado) and estado == esperado
            if confirmado:
                emoji = "⚪" if estado == "off" else "🟢"
                return (
                    f"✅ {nome}: {acao} executado "
                    f"({emoji} estado agora: {estado})."
                )
            lido = estado if estado else "sem leitura"
            return (
                f"⚠️ {nome}: {acao} enviado, mas o aparelho NÃO confirmou "
                f"(estado lido: {lido}).\n"
                "Pode levar alguns segundos ou o aparelho não aceitou — "
                "confira em 'luzes acesas' ou peça de novo."
            )
        return None

    if action == "ha_lights":
        lights = data.get("lights") or []
        on_list = [l for l in lights if l.get("on")]
        if not lights:
            return "💡 Nenhuma luz/interruptor acessível no Home Assistant agora."
        header = (f"💡 {data.get('on', 0)} acesa(s) de {data.get('total', 0)} "
                  "no Home Assistant:")
        if on_list:
            lines = [header]
            for l in on_list[:10]:
                lines.append(f"  • 🟢 {l.get('name')} ({l.get('entity')})")
            off_names = [l.get("name") for l in lights if not l.get("on")]
            if off_names:
                lines.append(
                    "  ⚪ Apagadas: " + ", ".join(off_names[:10])
                )
            return "\n".join(lines)
        off_names = [l.get("name") for l in lights]
        return header + " nenhuma acesa. Apagadas: " + ", ".join(off_names[:10])

    if action == "ha_summary":
        w = data.get("weather") or {}
        lights = data.get("lights") or {}
        lines = ["🏠 Raio-X do lar (Home Assistant):"]
        if w.get("temperature") is not None:
            lines.append(
                f"  • Clima: {w.get('temperature')}{w.get('temperature_unit', '°C')}"
                + (f", umidade {w.get('humidity')}%" if w.get("humidity") else "")
            )
        lines.append(
            f"  • Luzes: {lights.get('on', 0)} acesa(s) de {lights.get('total', 0)}"
        )
        for p in data.get("people", [])[:5]:
            lines.append(f"  • {p.get('entity')}: {p.get('state')}")
        for b in data.get("batteries", [])[:5]:
            lines.append(f"  • Bateria {b.get('name')}: {b.get('level')}%")
        router = data.get("router") or {}
        if router.get("external_ip"):
            lines.append(
                f"  • Roteador: IP externo {router.get('external_ip')}"
                + (f", download {router.get('download_kib_s')} KiB/s"
                   if router.get("download_kib_s") else "")
            )
        return "\n".join(lines)

    if action == "network_hosts":
        hosts = data.get("hosts", [])
        count = data.get("count", len(hosts))
        if count == 0:
            return ("🖧 Nenhum dispositivo vizinho na rede agora (tabela ARP "
                    "vazia — sem tráfego recente de outros aparelhos).")
        lines = [f"🖧 Há {count} dispositivo(s) na rede local:"]
        for host in hosts[:10]:
            # Parking lot §5: nome do inventário do Vigia vira rótulo; sem
            # nome, o fabricante (cache OUI) preenche — e sem nenhuma das
            # duas a linha sai exatamente no formato original.
            nome = str(host.get("nome") or "").strip()
            fabricante = str(host.get("fabricante") or "").strip()
            cabeca = (
                f"{nome} · {host.get('ip')}" if nome else str(host.get("ip"))
            )
            detalhe = (
                f"{host.get('mac')} · {host.get('interface')} · "
                f"{host.get('state')}"
            )
            if fabricante and not nome:
                detalhe += f" · {fabricante}"
            lines.append(f"  • {cabeca}  ({detalhe})")
        if count > 10:
            lines.append(f"  ... e mais {count - 10}")
        return "\n".join(lines)

    if action == "process_list":
        return f"📊 {data.get('count', 0)} processos ativos no sistema."

    if action == "memory_usage":
        percent = data.get("percent", 0)
        used = _gb(data.get("used", 0))
        total = _gb(data.get("total", 0))
        swap = data.get("swap_percent", 0)
        return (f"🧠 Memória: {percent}% em uso ({used} GB de {total} GB) · "
                f"swap {swap}%")

    if action == "cpu_info":
        model = (data.get("model") or "desconhecido").strip()
        if len(model) > 40:
            model = model[:40] + "…"
        return (f"⚙️ CPU: {data.get('cores', 0)} núcleos · load {data.get('load1', 0)} · "
                f"{model}")

    if action == "cpu_temp":
        readings = data.get("readings") or []
        hottest = data.get("hottest") or {}
        temp = data.get("celsius", hottest.get("celsius"))
        if temp is None:
            return None
        lines = [f"🌡️ Temperatura do servidor: {temp}°C (sensor mais quente: "
                 f"{hottest.get('type', '?')})"]
        for r in readings[:5]:
            lines.append(f"  • {r.get('type', r.get('zone', '?'))}: {r.get('celsius')}°C")
        return "\n".join(lines)

    if action == "readiness_report":
        itens = data.get("itens") or []
        if not itens:
            return None
        linhas = [
            f"🛡️ Prontidão: {data.get('pontos', 0)}/{data.get('total', 0)} "
            f"({data.get('percent', 0)}%)"
        ]
        for i in itens:
            marco = "✅" if i.get("ok") else "⚠️"
            linhas.append(f"{marco} {i.get('nome', '?')}: {i.get('detalhe', '')}")
        pendentes = data.get("pendentes") or []
        if pendentes:
            linhas.append("Pendente: " + ", ".join(pendentes))
        return "\n".join(linhas)

    if action == "disk_usage":
        percent = data.get("percent", 0)
        free = _gb(data.get("free", 0))
        total = _gb(data.get("total", 0))
        path = data.get("path", "/")
        return f"💾 Disco {path}: {percent}% usado · {free} GB livres de {total} GB"

    if action == "uptime":
        days = data.get("days", 0)
        seconds = data.get("seconds", 0)
        return (f"⏱️ Sistema no ar há {days:.1f} dia(s) "
                f"({int(seconds)} s de uptime).")

    if action == "system_info":
        return (f"🖥️ {data.get('system')} {data.get('release')} "
                f"({data.get('node')}) · {data.get('cores')} núcleos · "
                f"Python {data.get('python')}")

    if action == "role_list":
        linhas = ["🔐 Papéis do OD (lidos do código — permissions.py):"]
        for papel in data.get("roles", []):
            linhas.append(f"  • {papel.get('name')} — {papel.get('desc')}")
        hier = data.get("hierarquia") or {}
        if hier:
            linhas.append(
                "Herança: "
                + ", ".join(f"{filho} herda {pai}" for filho, pai in hier.items())
                + "."
            )
        contas = data.get("contas") or []
        if contas:
            linhas.append("Contas no painel: " + " | ".join(contas) + ".")
        linhas.append(
            f"Papel desconhecido: {data.get('desconhecido', 'deny')} "
            "(negado por padrão)."
        )
        linhas.append(
            "Perfis (guardian, vox, Athenae…) são VOZES/personas, não "
            "permissão."
        )
        return "\n".join(linhas)

    if action == "ip_address":
        addresses = data.get("addresses") or []
        outbound = data.get("outbound") or ""
        if not addresses and not outbound:
            return None  # nada identificado — deixa o LLM responder
        parts = ["🌐 IP do servidor:"]
        for ip in addresses[:8]:
            marker = " (saída)" if ip == outbound else ""
            parts.append(f"  • {ip}{marker}")
        if outbound and outbound not in addresses:
            parts.append(f"  • {outbound} (saída padrão)")
        return "\n".join(parts)

    if action == "listening_ports":
        ports = data.get("ports") or []
        if not ports:
            return "🔌 Nenhuma porta TCP escutando agora."
        parts = [f"🔌 {len(ports)} porta(s) TCP escutando:"]
        for entry in ports[:12]:
            addr = entry.get("addr") or ""
            parts.append(
                f"  • {entry.get('port')} ({addr}" +
                (f" · {entry.get('process')}" if entry.get("process") else "") +
                ")"
            )
        if len(ports) > 12:
            parts.append(f"  • … e mais {len(ports) - 12}")
        return "\n".join(parts)

    if action.startswith("google_"):
        # Google Workspace: sem credencial/autorização a resposta é HONESTA (nunca o
        # LLM inventando e-mail/compromisso/arquivo).
        if action in GOOGLE_WRITE_ACTIONS:
            return _format_google_write(action, data, ok)
        if ok is not True:
            err = str(data.get("error", ""))
            if "não configurado" in err or "não autorizado" in err:
                return (
                    "🔗 O acesso ao Google (Drive/Agenda/Gmail) ainda não está "
                    "configurado/autorizado neste sistema.\n"
                    "  • Veja docs/GOOGLE.md e rode `python -m runtime.google_auth`."
                )
            return f"⚠️ Google indisponível agora: {err or 'falha na consulta.'}"
        if action == "google_gmail_list":
            msgs = data.get("messages") or []
            if not msgs:
                return "📧 Nenhuma mensagem encontrada no Gmail."
            lines = [f"📧 {len(msgs)} mensagem(ns) no Gmail:"]
            for m in msgs[:10]:
                lines.append(f"  • {(m.get('subject') or '(sem assunto)')[:80]}")
                if m.get("from"):
                    lines.append(f"      de {str(m['from'])[:60]}")
            if len(msgs) > 10:
                # Título conta TODAS, lista corta em 10 — sem o aviso o dono
                # lia '15 mensagem(ns)' com 10 itens e julgava dado errado
                # (auditoria 08/10; mesmo corte do Drive em 15).
                lines.append(f"  … e mais {len(msgs) - 10} não listada(s)")
            return "\n".join(lines)
        if action == "google_calendar_events":
            events = data.get("events") or []
            if not events:
                return (
                    f"📅 Nenhum compromisso nos próximos {data.get('days', 7)} "
                    "dia(s) na sua Agenda."
                )
            lines = [f"📅 Próximos {len(events)} compromisso(s):"]
            for e in events[:10]:
                lines.append(
                    f"  • {_gcal_when(e)} — {e.get('summary', '(sem título)')}"
                )
                if e.get("location"):
                    lines.append(f"      📍 {e['location']}")
            return "\n".join(lines)
        if action == "google_drive_list":
            files = data.get("files") or []
            if not files:
                return "📁 Nenhum arquivo encontrado no Google Drive."
            lines = [f"📁 {len(files)} arquivo(s) no Google Drive:"]
            for f in files[:15]:
                lines.append(
                    f"  • {f.get('name', '(sem nome)')}  "
                    f"({f.get('mime_type', '?')})"
                )
            if len(files) > 15:
                # Título = len(files) completo, lista = 15 → '20 arquivo(s)'
                # com 15 itens parecia dado errado na prova viva (08/10).
                lines.append(f"  … e mais {len(files) - 15} não listado(s)")
            return "\n".join(lines)
        return None

    # Fallback genérico: pares chave=valor escalares (sem aninhados).
    parts = [
        f"{key}: {value}" for key, value in data.items()
        if not isinstance(value, (dict, list)) and not key.startswith("_")
    ]
    return "; ".join(parts) if parts else None


__all__ = [
    "FASTPATH_ACTIONS",
    "GOOGLE_WRITE_ACTIONS",
    "SAUDE_AVISO",
    "detect_action_intent",
    "detect_infra_intent",
    "extrair_termo_segredo",
    "resolver_item_segredo",
    "safe_math",
    "format_intent_result",
]