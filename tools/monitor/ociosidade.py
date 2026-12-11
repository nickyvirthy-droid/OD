"""
OMEGA DRAKON • FERRAMENTA
Módulo: tools/monitor/ociosidade.py
Descrição: estaciona sozinho a ferramenta religada e esquecida (ordem do
           dono, 30/11, com o número fechado em 02/12: **24 horas**).
           *"religar… ela volta a desligar depois de um tempo sem usar,
           24 horas?"* — sim, a partir de agora.

Por que existe: `docker compose stop` libera RAM e o botão do `/admin`
religa em segundos, mas "religou e esqueceu" prendia a RAM para sempre. O
relógio de ociosidade fecha esse laço sem precisar que o dono lembre.

Sinal de uso — MEDIDO, não inventado (02/12):
    it-tools    → nginx grava o access log com User-Agent  → dá para separar
    cyberchef   → idem (nginx)
    flatnotes   → grava sem User-Agent (só caminho/método) — serve: o
                  caderno só é usado quando alguém abre uma nota, e isso
                  gera linha fora de `GET /` (dono, 02/12: pode hibernar)
    stirling-pdf→ **não grava requisição nenhuma** (dois `curl` reais em 02/12
                  não produziram uma linha; o log só tem o cleanup agendado)
                  → **11/12: access log do Jetty ligado no compose** (arquivo
                  `/logs/access.log`, formato com User-Agent); o sinal dele
                  mora em ARQUIVO_LOG e não no `docker logs` — o stdout do
                  Stirling é ruído de aplicação (cleanup a cada 30 min,
                  resource monitor) que passaria por "uso" e nunca o
                  estacionaria.
    O OD sonda as ferramentas a cada 10 s com o UA `OmegaDrakon-Health/1.0`;
    essas linhas NÃO são uso e são descartadas na leitura.

Consequência honesta: só entra no auto-estacionamento quem tem sinal
confiável (`OD_ESTACIONAR_AUTO`, padrão `it-tools,cyberchef,flatnotes,
stirling-pdf`; o caderno entrou em 02/12 por ordem do dono — *"se ele ficar
mais de 24 horas sem uso então não tenho tanta necessidade dele"* e o
Stirling em 11/12, pendência nº 6). O uso frequente mantém o relógio zerado e
ele **não** hiberna.

Como decide (por ferramenta a cada ciclo):
    1. não está `running` → nada a fazer, o relógio zera;
    2. leu o log e achou linha que não é nossa sonda → `ultimo_uso = agora`;
    3. log ilegível (docker fora, imagem sem log) → **não estaciona**
       (desconhecido nunca vira "parada");
    4. `agora - ultimo_uso >= 24 h` → `docker compose stop <serviço>`
       (argv fixo, só serviço do catálogo), estado gravado e aviso no
       Telegram do dono; o botão **Religar** do `/admin` continua valendo.

Estado: `data/ferramentas_ociosidade.json` (sobrevive a restart). Não
depende do `od-core` de pé — fala direto com o docker, como a sonda dos
suplentes.

Uso:
    python tools/monitor/ociosidade.py            # humano
    python tools/monitor/ociosidade.py --json     # máquina (timer)
    python tools/monitor/ociosidade.py --horas 1  # ensaio/manual

Interface Viva: Nicky Virthy
Arquiteto: Alex Projeti
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Optional

RAIZ = Path(__file__).resolve().parents[2]
ESTADO_PADRAO = Path(os.environ.get(
    "OD_OCIOSIDADE_STATE", str(RAIZ / "data" / "ferramentas_ociosidade.json")))

#: Compose das ferramentas (o mesmo de core/nomad_tools.py).
COMPOSE_FILE = RAIZ / "docker" / "tools-compose.yaml"

#: UA das nossas sondas de saúde/notifier — linha com ele NÃO é uso.
NOSSO_UA = "OmegaDrakon-Health/1.0"

#: Sondas sem UA (flatnotes) gravam só `"GET / HTTP/1.1" 200` e nada mais;
#: o acesso log do nginx continua depois do status (`200 2787 "-" "UA"`).
PROBE_SEM_UA = re.compile(r'"(?:GET|HEAD) / HTTP/1\.[01]" 200\s*$')

#: Requisição que nasceu DENTRO do próprio container não é uso de ninguém de
#: fora. No Stirling é o healthcheck do docker (`curl localhost:8080/api/v1/
#: info/status`) a cada 30 s, que cai no access log vindo de `::1` — sem
#: essa checagem ele nunca estacionaria, mesmo com o log ligado (medido em
#: 11/12: a linha nasce de `[0:0:0:0:0:0:0:1]` e tem UA `curl/8.5.0`).
RE_ORIGEM_INTERNA = re.compile(
    r"^(?:\[0:0:0:0:0:0:0:1\]|\[::1\]|127\.0\.0\.1)(?:\s|$)")

#: Padrão do dono (02/12): parar depois de 24 h sem uso.
HORAS_PADRAO = 24.0

#: Só quem tem sinal confiável entra por padrão (ver docstring).
#: `flatnotes` entrou em 02/12 por ordem do dono: caderno parado 24 h pode
#: hibernar; uso frequente nunca chega no limite. `stirling-pdf` entrou em
#: 11/12 (pendência nº 6): é o que mais ocupa RAM (~880 MiB) e passou a ter
#: sinal com o access log do Jetty no compose.
CANDIDATOS_PADRAO = ("it-tools", "cyberchef", "flatnotes", "stirling-pdf")

#: Ferramentas cujo sinal de uso mora em ARQUIVO, não no `docker logs`.
#: O `docker logs` continua valendo para as demais (nginx/flatnotes gravam no
#: stdout do container).
ARQUIVO_LOG: dict[str, Path] = {
    "stirling-pdf": Path(os.environ.get(
        "OD_STIRLING_ACCESS_LOG",
        "/home/alex/omegadrakon-tools/stirling-pdf/logs/access.log")),
}

#: Data do access log do Jetty: `[11/Dec/2026:04:24:49 +0000]` (`%t`).
#: Mês lido por mapa (sem `strptime %b`, que depende do locale da máquina).
RE_DATA_ACESSO = re.compile(
    r"\[(\d{2})/([A-Za-z]{3})/(\d{4}):(\d{2}):(\d{2}):(\d{2}) ([+-]\d{4})\]")

MESES = {"Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6,
         "Jul": 7, "Aug": 8, "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12}

#: Serious do catálogo (o comando nunca é montado com texto de fora).
SERVICOS_CONHECIDOS = frozenset({
    "kiwix", "cyberchef", "it-tools", "flatnotes", "stirling-pdf",
    "filebrowser", "calibre-web", "homebox", "vaultwarden",
})

Runner = Callable[[list[str], float], tuple[int, str, str]]


def _rodar(argv: list[str], timeout_s: float = 60.0) -> tuple[int, str, str]:
    """Executa comando fixo SEM shell."""
    try:
        proc = subprocess.run(argv, capture_output=True, text=True,
                              timeout=timeout_s)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 127, "", f"{type(exc).__name__}: {exc}"
    return proc.returncode, proc.stdout or "", proc.stderr or ""


def candidatos(valor: Optional[str] = None) -> list[str]:
    """Lista de candidatos do env (`OD_ESTACIONAR_AUTO`), validada.

    Nome fora do catálogo ou ferramenta sem sinal confiável é recusado com
    aviso — o auto-estacionamento nunca age sobre o que não sabe medir.
    """
    bruto = valor if valor is not None else os.environ.get(
        "OD_ESTACIONAR_AUTO", ",".join(CANDIDATOS_PADRAO))
    pedidos = [p.strip() for p in bruto.split(",") if p.strip()]
    validos = [p for p in pedidos if p in SERVICOS_CONHECIDOS]
    for nome in pedidos:
        if nome not in SERVICOS_CONHECIDOS:
            _log(f"ignorado (fora do catálogo): {nome}")
    return validos


def horas(valor: Optional[str] = None) -> float:
    """Janela de ociosidade em horas (`OD_ESTACIONAR_HORAS`, padrão 24)."""
    bruto = valor if valor is not None else os.environ.get(
        "OD_ESTACIONAR_HORAS", str(HORAS_PADRAO))
    try:
        numero = float(bruto)
    except (TypeError, ValueError):
        return HORAS_PADRAO
    return numero if numero > 0 else HORAS_PADRAO


# ---------------------------------------------------------------------------
#  Leitura do sinal
# ---------------------------------------------------------------------------

def linhas_de_uso(texto_log: str) -> int:
    """Quantas linhas do log são uso de verdade (não são nossa sonda).

    Filtra: (a) qualquer linha com o UA do OD; (b) a linha crua de sondas
    sem UA no formato do flatnotes (`"GET / HTTP/1.1" 200`); (c) requisição
    de dentro do próprio container (healthcheck do docker).
    """
    uso = 0
    for linha in (texto_log or "").splitlines():
        if not linha.strip():
            continue
        if NOSSO_UA in linha:
            continue
        if PROBE_SEM_UA.search(linha):
            continue
        if RE_ORIGEM_INTERNA.match(linha):
            continue
        uso += 1
    return uso


def epoch_da_linha_acesso(linha: str) -> Optional[float]:
    """Epoch da data do access log do Jetty numa linha, ou None.

    Linha sem data reconhecida devolve None e **nunca** conta como uso —
    inventar tempo em linha que não tem seria pior que ignorá-la.
    """
    achou = RE_DATA_ACESSO.search(linha)
    if achou is None:
        return None
    dia, mes_txt, ano, hora, minuto, seg, fuso = achou.groups()
    mes = MESES.get(mes_txt.title())
    if mes is None:
        return None
    sinal = 1 if fuso[0] == "+" else -1
    tz = timezone(timedelta(hours=sinal * int(fuso[1:3]),
                            minutes=sinal * int(fuso[3:5])))
    try:
        return datetime(int(ano), mes, int(dia), int(hora), int(minuto),
                        int(seg), tzinfo=tz).timestamp()
    except ValueError:
        return None


def linhas_de_uso_desde(texto_arquivo: str, desde_epoch: float) -> str:
    """Só as linhas de uso do arquivo **desde** `desde_epoch` (com sonda fora).

    O arquivo de access log não é cortado pelo `--since` do docker: o filtro
    temporal é aqui, pela data de cada linha. Linha sem data parseável é
    descartada (não vira uso nem vira "ilegível").
    """
    validas: list[str] = []
    for linha in (texto_arquivo or "").splitlines():
        if not linha.strip():
            continue
        epoch = epoch_da_linha_acesso(linha)
        if epoch is None or epoch < desde_epoch:
            continue
        if linhas_de_uso(linha):
            validas.append(linha)
    return "\n".join(validas)


def _ler_sinal(servico: str, *, desde_epoch: float,
               runner: Runner) -> Optional[str]:
    """Texto do sinal de uso de `servico` desde `desde_epoch`.

    `None` = sinal ilegível (arquivo apagado/docker fora) e nunca autoriza
    parar. Ferramenta em ARQUIVO_LOG lê o arquivo; as demais usam o
    `docker logs --since`.
    """
    arquivo = ARQUIVO_LOG.get(servico)
    if arquivo is None:
        rc, out, _err = runner(
            ["docker", "logs", "--since", _inicio_iso(desde_epoch),
             f"od-{servico}"], 30.0)
        return out if rc == 0 else None
    try:
        texto = arquivo.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    return linhas_de_uso_desde(texto, desde_epoch)


def _inicio_iso(epoch: float) -> str:
    """Data local ISO (segundos) para `docker logs --since`."""
    return datetime.fromtimestamp(epoch).astimezone().strftime(
        "%Y-%m-%dT%H:%M:%S")


def _agora_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _iniciado_em(servico: str, runner: Runner) -> Optional[float]:
    """Quando o container subiu (epoch), ou None se não der para ler."""
    rc, out, _err = runner(
        ["docker", "inspect", "--format", "{{.State.StartedAt}}",
         f"od-{servico}"], 20.0)
    if rc != 0 or not out.strip():
        return None
    texto = out.strip().replace("Z", "+00:00")
    # Docker manda nanossegundos; o fromisoformat só aceita até 6 dígitos.
    texto = re.sub(r"(\.\d{6})\d+", r"\1", texto)
    try:
        return datetime.fromisoformat(texto).timestamp()
    except ValueError:
        return None


def ler_estado(caminho: Path = ESTADO_PADRAO) -> dict[str, dict[str, Any]]:
    """Estado gravado; arquivo ausente/corrompido devolve vazio."""
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8") or "{}")
    except (OSError, ValueError):
        return {}
    return dados if isinstance(dados, dict) else {}


def gravar_estado(estado: dict[str, dict[str, Any]],
                  caminho: Path = ESTADO_PADRAO) -> None:
    """Grava atômico (tmp + replace) — restart no meio não corrompe."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=str(caminho.parent),
        prefix=caminho.name + ".", suffix=".tmp", delete=False,
    ) as tmp:
        json.dump(estado, tmp, ensure_ascii=False, indent=2, sort_keys=True)
        tmp_path = Path(tmp.name)
    tmp_path.replace(caminho)


# ---------------------------------------------------------------------------
#  Decisão de UMA ferramenta (puro — sem docker, sem rede)
# ---------------------------------------------------------------------------

def avaliar(
    servico: str,
    estado_container: str,
    texto_log: Optional[str],
    *,
    agora: float,
    anterior: Optional[dict[str, Any]] = None,
    iniciado_em: Optional[float] = None,
    limite_horas: float = HORAS_PADRAO,
) -> dict[str, Any]:
    """Decide o que fazer com uma candidata e devolve `{acao, estado}`.

    `acao`: `nada` (não está no ar), `base` (primeira vez/religou, sem
    histórico), `uso` (houve uso agora), `ociosa` (segue ociosa) ou
    `estacionar` (passou do limite). `texto_log=None` = log ilegível, que
    nunca autoriza parar.
    """
    anterior = anterior or {}
    if estado_container != "running":
        return {"acao": "nada", "estado": {"ultimo_uso": None}}

    ultimo = anterior.get("ultimo_uso")
    # Container que subiu DEPOIS do último uso registrado (religar/reboot)
    # reinicia o relógio: 24 h contam a partir de agora, não de antes.
    # Sem histórico NÃO se usa `StartedAt` como "último uso": o log do passado
    # não foi lido, então afirmar que ficou 37 h ociosa seria invenção.
    if ultimo is not None and iniciado_em is not None and iniciado_em > float(ultimo):
        ultimo = iniciado_em

    if texto_log is None:
        # Sem log não há prova de uso — e sem prova não se para nada.
        if ultimo is None:
            return {"acao": "base", "estado": {"ultimo_uso": agora}}
        return {"acao": "ociosa", "estado": {"ultimo_uso": ultimo}}

    if linhas_de_uso(texto_log) > 0:
        return {"acao": "uso", "estado": {"ultimo_uso": agora}}

    if ultimo is None:
        # Primeira vez que vemos a ferramenta no ar: começa a contar agora.
        return {"acao": "base", "estado": {"ultimo_uso": agora}}

    if agora - float(ultimo) >= limite_horas * 3600.0:
        return {"acao": "estacionar", "estado": {"ultimo_uso": ultimo}}
    return {"acao": "ociosa", "estado": {"ultimo_uso": ultimo}}


# ---------------------------------------------------------------------------
#  Execução (docker + Telegram)
# ---------------------------------------------------------------------------

def estacionar(servico: str, runner: Runner = _rodar) -> dict[str, Any]:
    """`docker compose stop` com argv fixo. Serviço inválido não toca o docker."""
    if servico not in SERVICOS_CONHECIDOS:
        return {"ok": False, "error": "servico_invalido"}
    rc, out, err = runner(
        ["docker", "compose", "-f", str(COMPOSE_FILE), "stop", servico], 90.0)
    if rc != 0:
        return {"ok": False, "error": "compose_falhou",
                "detail": (err or out).strip()[:300] or f"exit {rc}"}
    return {"ok": True, "servico": servico}


def _telegram() -> Optional[Callable[[str], None]]:
    token = (os.getenv("TELEGRAM_BOT_TOKEN") or "").strip()
    chat = (os.getenv("OD_TELEGRAM_ADMINS") or "").split(",")[0].strip()
    if not token or not chat:
        return None

    def enviar(texto: str) -> None:
        dados = urllib.parse.urlencode(
            {"chat_id": chat, "text": texto}).encode()
        req = urllib.request.Request(
            f"https://api.telegram.org/bot{token}/sendMessage", data=dados)
        with urllib.request.urlopen(req, timeout=30) as resposta:
            corpo = json.loads(resposta.read().decode("utf-8"))
        if not corpo.get("ok"):
            raise RuntimeError(str(corpo)[:200])

    return enviar


def ciclo(
    *,
    runner: Runner = _rodar,
    agora: Optional[float] = None,
    caminho: Optional[Path] = None,
    limite_horas: Optional[float] = None,
    nomes: Optional[list[str]] = None,
    enviar: Optional[Callable[[str], None]] = None,
    avisar: bool = True,
) -> dict[str, Any]:
    """Um ciclo completo: lê, decide, estaciona e registra."""
    agora = time.time() if agora is None else agora
    caminho = ESTADO_PADRAO if caminho is None else caminho
    limite = horas(None) if limite_horas is None else limite_horas
    nomes = candidatos(None) if nomes is None else nomes
    estado = ler_estado(caminho)
    laudo: dict[str, Any] = {"quando": _agora_iso(), "limite_horas": limite,
                             "candidatos": nomes, "ferramentas": {}}

    for servico in nomes:
        anterior = estado.get(servico) or {}
        ultimo = anterior.get("ultimo_uso")
        inicio = _iniciado_em(servico, runner)
        if ultimo is not None:
            # Janela desde o último uso conhecido — salvo quando o container
            # religou DEPOIS desse uso (aí o relógio recomeça no start).
            # REGRESSÃO 11/12: aqui era `min(...)`, que voltava até o start a
            # cada ciclo; as linhas de BOOT do próprio container (entrypoint
            # do nginx, banner do flatnotes) contavam como uso e o relógio
            # zerava pra nada — journal mostrava "uso" a cada 15 min e
            # NENHUMA ferramenta estacionava em produção.
            desde_epoch = max(float(ultimo), inicio) if inicio else float(ultimo)
        else:
            # Sem histórico: o passado não interessa (startup/uso antigo).
            # Começa a contar agora, sem ler para trás.
            desde_epoch = agora

        if inicio is None:
            estado_container = "desconhecido"
        else:
            # Running é inferível do StartedAt; parada por stop mantém o
            # StartedAt antigo, então confirmamos o estado pelo compose.
            rc, out, _err = runner(
                ["docker", "inspect", "--format", "{{.State.Status}}",
                 f"od-{servico}"], 20.0)
            estado_container = out.strip() if rc == 0 and out.strip() else (
                "desconhecido")

        texto_log: Optional[str] = None
        if estado_container == "running":
            texto_log = _ler_sinal(servico, desde_epoch=desde_epoch,
                                   runner=runner)

        decisao = avaliar(
            servico, estado_container, texto_log,
            agora=agora, anterior=anterior, iniciado_em=inicio,
            limite_horas=limite,
        )
        laudo["ferramentas"][servico] = {
            "acao": decisao["acao"],
            "estado_container": estado_container,
            "ultimo_uso": decisao["estado"].get("ultimo_uso"),
        }
        if decisao["acao"] == "estacionar":
            novo = dict(decisao["estado"])
            # Parada = sem relógio: o próximo start recomeça a contagem.
            novo["ultimo_uso"] = None
            resultado = estacionar(servico, runner)
            novo.update({
                "ultimo_ciclo": _agora_iso(),
                "estacionado_em": _agora_iso() if resultado["ok"] else None,
                "ultimo_ciclo_acao": "estacionar",
                "erro": None if resultado["ok"] else resultado.get("detail"),
            })
            estado[servico] = novo
            laudo["ferramentas"][servico]["estacionada"] = resultado["ok"]
            if resultado["ok"]:
                _log(f"estacionada após {limite:g} h sem uso: {servico}")
                if avisar:
                    _avisar(enviar, servico, limite)
            else:
                _log(f"falha ao estacionar {servico}: {resultado.get('detail')}")
                laudo["ferramentas"][servico]["erro"] = resultado.get("detail")
            continue

        if decisao["acao"] == "nada":
            estado.pop(servico, None)
        else:
            estado[servico] = {
                "ultimo_uso": decisao["estado"].get("ultimo_uso"),
                "ultimo_ciclo": _agora_iso(),
                "ultimo_ciclo_acao": decisao["acao"],
            }

    gravar_estado(estado, caminho)
    return laudo


def _avisar(enviar: Optional[Callable[[str], None]], servico: str,
            limite: float) -> None:
    """Telegram best-effort: parada automática nunca falha por causa do aviso."""
    if enviar is None:
        try:
            enviar = _telegram()
        except Exception as exc:  # token inválido/ambiente sem rede
            _log(f"aviso não enviado: {type(exc).__name__}")
            return
    if enviar is None:
        _log("aviso não enviado: Telegram sem token/chat")
        return
    texto = (
        f"💤 Estacionei {servico} após {limite:g} h sem uso.\n"
        f"RAM liberada, nada apagado. Para religar: botão no /admin "
        f"ou \"sobe o {servico}\" no chat."
    )
    try:
        enviar(texto)
    except Exception as exc:  # nunca derruba o ciclo
        _log(f"aviso não enviado: {type(exc).__name__}: {exc}")


def _log(mensagem: str) -> None:
    print(f"[ociosidade] {mensagem}", flush=True)


# ---------------------------------------------------------------------------
#  CLI
# ---------------------------------------------------------------------------

def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Estaciona ferramenta ociosa (padrão: 24 h sem uso).")
    parser.add_argument("--json", action="store_true",
                        help="imprime só o laudo JSON")
    parser.add_argument("--horas", type=float, default=None,
                        help="janela de ociosidade (ensaio/manual)")
    parser.add_argument("--sem-aviso", action="store_true",
                        help="não manda Telegram (ensaio)")
    args = parser.parse_args(argv)

    laudo = ciclo(limite_horas=args.horas, avisar=not args.sem_aviso)
    if args.json:
        print(json.dumps(laudo, ensure_ascii=False, indent=2))
    else:
        for nome, item in laudo["ferramentas"].items():
            _log(f"{nome}: {item['acao']} ({item['estado_container']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
