"""
OMEGA DRAKON • UTILITÁRIO OPERACIONAL
Tecnologia que respira.
Módulo: vault_env_mirror.py
Descrição: Espelha as credenciais do `.env` para o cofre do sistema
           (Vaultwarden, conta de serviço) — pedido do dono em 17/10/2026
           ("coloque todas as senhas do .env no cofre").

           Regras firmadas:
           - O `.env` CONTINUA a fonte de bootstrap (regra da entrega
             v1.35.0: o boot do od-core nunca depende do cofre). Este
             script COPIA, nunca remove — nada sai do .env.
           - Nenhum valor de segredo é impresso, logado ou commitado:
             a verificação compara em memória e imprime só o NOME da
             chave + "confere"/"ERRO".
           - Reexecutável (idempotente): mesmo nome = mesmo item, o
             `guardar` do VaultClient atualiza sem duplicar. Rode de
             novo após qualquer mudança no .env (ex.: rotação §8.5).
           - Lista de credenciais EXPLÍCITA (allowlist): se um dia
             nascer uma chave nova com cara de segredo no .env e não
             estiver aqui, o script avisa em vez de deixar passar.

Uso:
    .venv/bin/python vault_env_mirror.py           # grava + verifica
    .venv/bin/python vault_env_mirror.py --check   # só verifica

Interface Viva: Nicky Virthy
Arquiteto: Alex Projeti

Baseado em:
  - integrations/vault.py (VaultClient.guardar/obter/listar)
  - .env (credenciais do sistema — fora do git)
  - CHANGELOG [1.35.0] (cofre do sistema interligado)
"""

from __future__ import annotations

import re
import sys
from typing import Any

from integrations.vault import VaultError, client_padrao

# ---------------------------------------------------------------------------
# Credenciais do .env que SÃO segredo (allowlist explícita + notas)
# ---------------------------------------------------------------------------

CREDENCIAIS: dict[str, str] = {
    "TELEGRAM_BOT_TOKEN": "Bot token (Telegram do sistema).",
    "OD_NTFY_TOPIC": (
        "Tópico do canal local ntfy (08/12/2026). Aleatório de propósito, mas "
        "desde 15h0x não é mais credencial: o servidor exige auth "
        "(`auth-default-access: deny-all`) — vale para endereçar, não protege."
    ),
    "OD_NTFY_TOKEN": (
        "Token do usuário ntfy `alex` (label od-core) — o que o od-core manda "
        "em `Authorization: Bearer` ao publicar na LAN. Sem ele, 403."
    ),
    "OD_NTFY_PASSWORD": (
        "Senha do usuário ntfy `alex` (admin; login do app no celular). "
        "OD_NTFY_USER guarda o nome do usuário."
    ),
    "OD_API_KEY": "API key da REST do od-core (header X-API-Key).",
    "OD_DB_URL": "URL de conexão PostgreSQL da Database Layer (contém a senha).",
    "GEMINI_API_KEY": "Chave de API do Google Gemini.",
    "OPENAI_API_KEY": "Chave de API da OpenAI.",
    "OPENAI_API_KEY2": "Segunda chave de API da OpenAI.",
    "GROQ_API_KEY": "Chave de API da Groq.",
    "OD_MQTT_PASSWORD": "Senha do usuário MQTT (username via OD_MQTT_USERNAME).",
    "TELEGRAM_BOT_LEGADO_TOKEN": (
        "Bot @Nexus_Nicky_bot — ROTACIONADO pelo dono em 20/10 (novo "
        "token, o vazado do Legado morreu com /revoke). Chave redundante: "
        "é o MESMO valor de OD_TELEGRAM_USUARIOS_TOKEN (nenhum código "
        "lê esta chave — só o espelho)."
    ),
    "OD_TELEGRAM_USUARIOS_TOKEN": (
        "Bot @Nexus_Nicky_bot — papel 'usuários' (💬 chat das peças, "
        "🔑 registro de posse; divisão de bots do dono, 20/10)."
    ),
    "OD_TELEGRAM_MONITOR_TOKEN": (
        "Bot @nicky_monitor_bot — papel 'monitor' (notifier, presença, "
        "face, resumo do orquestrador; divisão de bots do dono, 20/10)."
    ),
    "HBOX_AUTH_API_KEY_PEPPER": "Pepper do Homebox (HBOX_AUTH_API_KEY_PEPPER).",
    "HBOX_API_KEY": (
        "API key estática do Homebox (inventário do dono; Bearer, sem "
        "expiração; criada na reativação de 17/10 — v1.38.0)."
    ),
    "HBOX_API_PASSWORD": (
        "Senha da conta do Homebox (30/11/2026: passou a ser o par PADRAO "
        "da OD — nickyvirthy@gmail.com; o sistema usa a API key no dia a dia)."
    ),
    "OD_EMAIL_PADRAO": (
        "E-mail PADRAO da OD (30/11/2026, ordem do dono): todo sistema "
        "interno que pedir e-mail e senha usa este par."
    ),
    "OD_SENHA_PADRAO": (
        "Senha PADRAO da OD, pareada com OD_EMAIL_PADRAO (30/11/2026). "
        "Nunca em arquivo rastreado — só .env e este espelho."
    ),
    # Achados pelo próprio aviso do espelho em 30/11/2026: segredos vivos no
    # .env que nunca tinham sido espelhados (o .env era a única cópia).
    "FLATNOTES_PASSWORD": "Senha do FlatNotes (caderno da casa).",
    "FLATNOTES_SECRET_KEY": "Chave de sessão do FlatNotes.",
    "OD_RADIO_TOKEN": "Token da API da rádio (AzuraCast/estação).",
    "AZURACAST_API_KEY": "Chave da API do AzuraCast (estação da rádio).",
    "GRAFANA_ADMIN_PASSWORD": "Senha do admin do Grafana.",
    "OD_META_VERIFY_TOKEN": (
        "Token de verificação do webhook da Meta/WhatsApp Cloud API "
        "(hub.verify_token; app criado pelo dono em 10/12/2026)."
    ),
    # Número 5 da fila — só entram no .env quando o dono entrega os 3 valores
    # (tools/meta_configurar.py valida no Graph e grava). Enquanto isso, o
    # espelho avisa "ausente/vazio" — comportamento esperado e testado.
    "OD_META_TOKEN": (
        "Bearer do Graph API da Meta/WhatsApp Cloud API (temporary token de "
        "24h ou system user token de longa duração)."
    ),
    "OD_META_PHONE_ID": (
        "Phone number ID do WhatsApp Business da Meta (id do número, não é o "
        "telefone)."
    ),
    "OD_META_APP_SECRET": (
        "App secret do app Meta (App ID 1909348087168551) — assinatura "
        "X-Hub-Signature-256 do webhook."
    ),
    "SUDO_PASSWORD": (
        "Senha de sudo do host (entrega do dono; usada só por scripts "
        "sob ordem — espelhada para não existir só no .env)."
    ),
    "ADMIN_TOKEN": "ADMIN_TOKEN do painel do Vaultwarden.",
    "OD_FILEBROWSER_PASSWORD": (
        "Senha do admin do File Browser (caixa de arquivos do dono; "
        "rotacionada pelo sistema em 18/10 — o admin/admin nunca "
        "funcionou; v1.41.0)."
    ),
    "OD_CALIBRE_PASSWORD": (
        "Senha do admin do Calibre Web (biblioteca de e-books do dono; "
        "a admin/admin123 documentada no compose estava VIVA — trocada "
        "pelo sistema em 19/10)."
    ),
    "OD_VAULT_MASTER": (
        "Master da conta de serviço od-sistema — auto-referência do cofre "
        "(fica cifrada aqui; o bootstrap continua no .env)."
    ),
    # Achadas em analise/ em 14/12/2026: as 3 chaves de recuperacao MEGA
    # (22 caracteres) so existiam em dois .txt dentro da caixa de entrada.
    "MEGA_CHAVE_RECUPERACAO_ALEXPROJETI": (
        "Chave de recuperacao da conta MEGA alexprojeti@gmail.com (achada "
        "em analise/ em 14/12/2026; 22 caracteres, sem senha no arquivo)."
    ),
    "MEGA_CHAVE_RECUPERACAO_NICKYVIRTHY": (
        "Chave de recuperacao da conta MEGA nickyvirthy@gmail.com (14/12/2026)."
    ),
    "MEGA_CHAVE_RECUPERACAO_PROJETIYAHOO": (
        "Chave de recuperacao da conta MEGA projeti@yahoo (14/12/2026)."
    ),
    "ROUTER_ADMIN_PASSWORD": (
        "Senha local de admin do roteador TP-Link Archer C6 (192.168.0.1). "
        "Entrega do dono via txt.txt em 21/10/2026 — pauta do reboot "
        "agendado (estava 03:00/diário, colidindo com o backup; mudado "
        "para domingo 05:00 semanal pela UI real). Usada só por scripts "
        "operacionais sob ordem; nunca commitada."
    ),
}

# username pareado (valor de OUTRA chave do .env)
USERNAME_DE: dict[str, str] = {
    "OD_MQTT_PASSWORD": "OD_MQTT_USERNAME",
    "OD_SENHA_PADRAO": "OD_EMAIL_PADRAO",
}

NOTA_PADRAO = (
    "Espelho do .env (17/10/2026, v1.38.0 — +2 chaves do Homebox) — o .env "
    "continua sendo a fonte de bootstrap e o boot nunca depende do cofre. "
    "Não apagar sem decisão do dono."
)

# Padrão de nome que EM GERAL indica segredo — usado só para AVISAR sobre
# chave nova fora da allowlist (fail-safe futuro, nunca adivinha).
_RE_SEGREDO = re.compile(r"TOKEN|SECRET|PASSWORD|PASSWD|PEPPER|_API_KEY$|^API_KEY", re.I)

# Chaves com nome de segredo que NÃO são credencial (identificador/flag).
_NAO_E_SEGREDO = {
    "OD_TELEGRAM_ADMINS",  # chat ids (660518870), identificador
}


def ler_env(caminho: str = ".env") -> dict[str, str]:
    """Chave=valor do .env (sem comentários)."""
    valores: dict[str, str] = {}
    with open(caminho, encoding="utf-8", errors="replace") as fh:
        for linha in fh:
            linha = linha.strip()
            if not linha or linha.startswith("#") or "=" not in linha:
                continue
            chave, _, valor = linha.partition("=")
            valores[chave.strip()] = valor.strip().strip('"').strip("'")
    return valores


def _username_de(chave: str, valores: dict[str, str]) -> str:
    origem = USERNAME_DE.get(chave, "")
    return valores.get(origem, "") if origem else ""


def main(argv: list[str]) -> int:
    so_check = "--check" in argv
    valores = ler_env()

    # Avisos: segredo potencial fora da allowlist / allowlist sem valor
    avisos: list[str] = []
    for chave in valores:
        if chave in _NAO_E_SEGREDO or chave in CREDENCIAIS:
            continue
        if _RE_SEGREDO.search(chave):
            avisos.append(
                f"AVISO: {chave} parece segredo e NÃO está na allowlist — "
                "adicione em CREDENCIAIS se for credencial."
            )
    alvo = {k: valores[k] for k in CREDENCIAIS if valores.get(k)}
    for chave in CREDENCIAIS:
        if not valores.get(chave):
            avisos.append(f"AVISO: {chave} ausente/vazio no .env — item não tratado.")

    for aviso in avisos:
        print(aviso)
    if not alvo:
        print("Nada a espelhar (nenhuma credencial da allowlist no .env).")
        return 1

    cliente = client_padrao()
    if cliente is None:
        print("Cofre não configurado: OD_VAULT_SERVER/EMAIL/MASTER faltam no .env.")
        return 1

    gravados = 0
    conferem = 0
    falhas: list[str] = []
    for chave in sorted(alvo):
        valor = alvo[chave]
        nota = f"{NOTA_PADRAO} {CREDENCIAIS[chave]}"
        try:
            if so_check:
                item = cliente.obter(chave)
                confere = item.get("password") == valor
                acao = "conferiu" if confere else "DIVERGENTE"
            else:
                cliente.guardar(
                    chave,
                    valor,
                    username=_username_de(chave, valores),
                    nota=nota,
                )
                item = cliente.obter(chave)
                confere = item.get("password") == valor
                acao = "gravado+conferiu" if confere else "gravado+DIVERGENTE"
                gravados += 1
        except VaultError as exc:
            print(f"{chave:30s} FALHA [{exc.codigo}]")
            falhas.append(chave)
            continue
        print(f"{chave:30s} {acao}")
        if confere:
            conferem += 1
        else:
            falhas.append(chave)

    try:
        itens = cliente.listar()
    except VaultError as exc:
        print(f"listar falhou [{exc.codigo}]: {exc.mensagem}")
        itens = []

    print(
        f"\nResumo: {conferem}/{len(alvo)} conferem · "
        f"{'gravados' if not so_check else 'checados'}={gravados if not so_check else len(alvo)} · "
        f"cofre={len(itens)} itens"
    )
    print("Títulos: " + ", ".join(i["nome"] for i in itens))
    if falhas:
        print("FALHAS: " + ", ".join(falhas))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
