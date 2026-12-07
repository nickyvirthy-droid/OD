"""
OMEGA DRAKON • CORE
Módulo: core/saude_host.py
Descrição: Saúde do HOST (02/12/2026) — pressão de memória e quedas de disco
           USB. Nasceu do travamento de 02/12: o PC congelou às 14:18
           (pressão de memória) e a foto da tela mostrou o disco sdc
           (Seagate Expansion, /mnt/Arquivos) caindo três vezes entre 10:36 e
           10:47, com o journal do ext4 abortado — nada disso aparecia no
           /health nem no Telegram.

           O módulo é puro stdlib e testável: cada leitura aceita caminho
           injetado (/proc/meminfo, /proc/pressure/memory) e o leitor do
           journal aceita um executável falso. Falha de leitura NUNCA vira
           alarme falso: devolve ok=True com o motivo em `detail`.

Interface Viva: Nicky Virthy
Arquiteto: Alex Projeti

Decisões:
  - Pressão de memória usa PSI (`/proc/pressure/memory`, avg10) quando o
    kernel oferece; sem PSI, cai para % disponível e swap. PSI mede o que
    dói de verdade (processo parado esperando memória) e não só o % usado.
  - Limiares escolhidos para não gritar no uso normal da máquina (8 GB com
    Docker + LLM local): RAM disponível < 8% (warn) / < 4% (crit), PSI
    avg10 >= 25% (warn) / >= 50% (crit), swap usado >= 85% (warn) / 95%
    (crit). No boot de 02/12 o uso era ~51% de RAM e 24% de swap: ficaria
    verde, como deve.
  - Queda de disco USB é EVENTO, lida do journal do BOOT ATUAL
    (`journalctl -k`) e não do estado do mount: um disco que caiu e voltou
    em 30 s some do `/proc/mounts` e a evidência se perde. Só contam linhas
    que citam um dispositivo `sd*` (offline, ext4 shutdown, journal
    abortado, I/O error) — `USB disconnect` genérico não serve, pois webcam,
    Bluetooth e Wi-Fi também desconectam.
  - Cache de 60 s no journal: o /health roda a cada 8 s e o notifier a cada
    tick; varrer o journal a cada chamada seria desperdício.
"""

from __future__ import annotations

import os
import re
import subprocess
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Optional

__signature__ = "OD // CORE"

MEMINFO = Path("/proc/meminfo")
PRESSAO = Path("/proc/pressure/memory")
MOUNTS = Path("/proc/self/mounts")

# Janela de eventos de disco e cache do journal (segundos).
JANELA_EVENTOS_S = 30 * 60
CACHE_EVENTOS_S = 60.0
TIMEOUT_JOURNAL_S = 8.0

# Limiares de memória (ver decisões no topo).
RAM_DISPONIVEL_WARN_PCT = 8.0
RAM_DISPONIVEL_CRIT_PCT = 4.0
PSI_WARN_PCT = 25.0
PSI_CRIT_PCT = 50.0
SWAP_WARN_PCT = 85.0
SWAP_CRIT_PCT = 95.0

_NIVEL_OK = "ok"
_NIVEL_WARN = "warn"
_NIVEL_CRIT = "crit"

# Linhas do kernel que provam problema em um disco específico.
#
# 07/12/2026: o boot de 06/12 tinha 112 eventos no sdb1 e os padrões antigos
# reconheciam só 14 deles — as 97 linhas `EXT4-fs warning (device sdb1): ...
# error -5 reading directory block` e a `JBD2: I/O error when updating journal
# superblock for sdb1-8` passavam invisíveis. Eram justamente as que provam
# dano de metadados (EIO lendo bloco de diretório).
_PADROES_DISCO: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"device offline error, dev (?P<dev>sd[a-z]+)"), "offline"),
    (re.compile(r"EXT4-fs \((?P<dev>sd[a-z]+)\d*\): shut down requested"), "ext4"),
    # `EXT4-fs warning|error (device sdX1): ...` — inclui o `error -5 reading
    # directory block` (06/12) e qualquer erro de metadata do ext4.
    (re.compile(r"EXT4-fs (?:warning|error) \(device (?P<dev>sd[a-z]+)\d*\)"), "ext4"),
    (re.compile(r"Aborting journal on device (?P<dev>sd[a-z]+)\d*"), "journal"),
    # `JBD2: I/O error when updating journal superblock for sdb1-8.` e
    # `JBD2: Detected IO errors while flushing file data on sdb1-8.`
    (
        re.compile(
            r"JBD2: (?:I/O error|Detected IO errors)[^(]*?(?P<dev>sd[a-z]+)\d*-?\d*"
        ),
        "journal",
    ),
    (re.compile(r"Buffer I/O error on dev (?P<dev>sd[a-z]+)"), "io"),
    (re.compile(r"I/O error, dev (?P<dev>sd[a-z]+)"), "io"),
)

_cache_lock = threading.Lock()
_cache: dict[str, Any] = {"ts": 0.0, "eventos": None}


# ---------------------------------------------------------------------------
# Memória
# ---------------------------------------------------------------------------

def ler_meminfo(caminho: str | os.PathLike[str] = MEMINFO) -> Optional[dict[str, float]]:
    """Lê /proc/meminfo e devolve os números em kB (None se ilegível)."""
    try:
        texto = Path(caminho).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    campos: dict[str, float] = {}
    for linha in texto.splitlines():
        partes = linha.split()
        if len(partes) < 2 or not partes[0].endswith(":"):
            continue
        try:
            campos[partes[0][:-1]] = float(partes[1])
        except ValueError:
            continue
    total = campos.get("MemTotal", 0.0)
    if total <= 0:
        return None
    disponivel = campos.get("MemAvailable", campos.get("MemFree", 0.0))
    swap_total = campos.get("SwapTotal", 0.0)
    swap_livre = campos.get("SwapFree", 0.0)
    swap_usado = max(0.0, swap_total - swap_livre)
    return {
        "total_kb": total,
        "disponivel_kb": disponivel,
        "usado_kb": max(0.0, total - disponivel),
        "usado_pct": round(max(0.0, total - disponivel) / total * 100.0, 1),
        "disponivel_pct": round(disponivel / total * 100.0, 1),
        "swap_total_kb": swap_total,
        "swap_usado_kb": swap_usado,
        "swap_usado_pct": round(swap_usado / swap_total * 100.0, 1) if swap_total else 0.0,
    }


def ler_pressao(caminho: str | os.PathLike[str] = PRESSAO) -> Optional[dict[str, float]]:
    """Lê o PSI de memória (avg10/avg60/avg300); None se o kernel não tem PSI."""
    try:
        texto = Path(caminho).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    dados: dict[str, float] = {}
    for linha in texto.splitlines():
        if not linha.startswith("some "):
            continue
        for par in linha.split()[1:]:
            if "=" not in par:
                continue
            chave, valor = par.split("=", 1)
            try:
                dados[chave] = float(valor)
            except ValueError:
                continue
        break
    return dados or None


def avaliar_memoria(
    mem: Optional[dict[str, float]],
    pressao: Optional[dict[str, float]] = None,
) -> dict[str, Any]:
    """Classifica a memória em ok/warn/crit e monta o `detail` legível."""
    if not mem:
        return {
            "ok": True,
            "nivel": _NIVEL_OK,
            "detail": "memória indisponível (ok)",
            "numeros": {},
        }
    ram_pct = mem["usado_pct"]
    disp_pct = mem["disponivel_pct"]
    swap_pct = mem["swap_usado_pct"]
    avg10 = float((pressao or {}).get("avg10", 0.0))
    detail = (
        f"RAM {ram_pct:.0f}% usada ({mem['disponivel_kb'] / 1024 / 1024:.1f} GB "
        f"disponíveis de {mem['total_kb'] / 1024 / 1024:.1f} GB) · "
        f"swap {swap_pct:.0f}%"
    )
    if pressao:
        detail += f" · pressão 10s {avg10:.1f}%"
    crit = (
        disp_pct < RAM_DISPONIVEL_CRIT_PCT
        or avg10 >= PSI_CRIT_PCT
        or swap_pct >= SWAP_CRIT_PCT
    )
    warn = (
        disp_pct < RAM_DISPONIVEL_WARN_PCT
        or avg10 >= PSI_WARN_PCT
        or swap_pct >= SWAP_WARN_PCT
    )
    nivel = _NIVEL_CRIT if crit else _NIVEL_WARN if warn else _NIVEL_OK
    return {
        "ok": nivel == _NIVEL_OK,
        "nivel": nivel,
        "detail": detail,
        "numeros": {**mem, "psi_avg10": avg10},
    }


def resumo_memoria() -> dict[str, Any]:
    """Resumo pronto para o /health e para o notifier (nunca levanta)."""
    try:
        return avaliar_memoria(ler_meminfo(), ler_pressao())
    except Exception as exc:  # pragma: no cover — leitura quebrada não grita
        return {
            "ok": True,
            "nivel": _NIVEL_OK,
            "detail": f"memória indisponível (ok): {type(exc).__name__}",
            "numeros": {},
        }


# ---------------------------------------------------------------------------
# Discos USB
# ---------------------------------------------------------------------------

def _executar_journal(args: list[str]) -> Optional[str]:
    """Roda o journalctl de leitura; None quando não foi possível medir.

    Decodifica como UTF-8 **com `errors="replace"`**: o journal do kernel
    carrega bytes que não são UTF-8 válido (mensagens do firmware/driver em
    latin-1) e `text=True` levantava `UnicodeDecodeError` a cada tick do
    notifier — o check `discos_usb` falhava sempre com "utf-8 codec can't
    decode byte 0xe3" (medido em 07/12/2026, erro repetido a cada minuto).
    Um byte inválido numa linha não pode derrubar a medição inteira.
    """
    try:
        proc = subprocess.run(
            args,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=TIMEOUT_JOURNAL_S,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout


def extrair_eventos(saida: Optional[str]) -> Optional[list[dict[str, str]]]:
    """Traduz a saída do journal em eventos de disco (None se não mediu)."""
    if saida is None:
        return None
    eventos: list[dict[str, str]] = []
    for linha in saida.splitlines():
        if not linha.strip():
            continue
        for padrao, tipo in _PADROES_DISCO:
            achado = padrao.search(linha)
            if achado is None:
                continue
            eventos.append(
                {
                    "dev": achado.group("dev"),
                    "tipo": tipo,
                    "linha": linha.strip()[:240],
                }
            )
            break
    return eventos


def eventos_recentes(
    janela_s: float = JANELA_EVENTOS_S,
    *,
    executar: Callable[[list[str]], Optional[str]] = _executar_journal,
    ttl_s: float = CACHE_EVENTOS_S,
    agora: Optional[Callable[[], float]] = None,
) -> Optional[list[dict[str, str]]]:
    """Eventos de disco do boot atual dentro da janela (cache de 60 s).

    Returns:
        Lista (possivelmente vazia) de eventos, ou None quando o journal não
        pôde ser lido — o chamador trata None como "não medido", nunca como
        "disco com problema".
    """
    relogio = agora or time.monotonic
    with _cache_lock:
        if (
            ttl_s > 0
            and _cache["eventos"] is not None
            and (relogio() - _cache["ts"]) < ttl_s
        ):
            return [dict(e) for e in _cache["eventos"]]

    desde = (datetime.now() - timedelta(seconds=max(1, int(janela_s)))).strftime(
        "%Y-%m-%d %H:%M:%S"
    )
    saida = executar(
        [
            "journalctl",
            "-k",
            "--since",
            desde,
            "--no-pager",
            "-o",
            "cat",
            "-q",
        ]
    )
    eventos = extrair_eventos(saida)
    with _cache_lock:
        if eventos is not None:
            _cache["eventos"] = eventos
            _cache["ts"] = relogio()
    return eventos


def limpar_cache() -> None:
    """Zera o cache de eventos (testes e leitura forçada)."""
    with _cache_lock:
        _cache["eventos"] = None
        _cache["ts"] = 0.0


def _montagens(caminho: str | os.PathLike[str] = MOUNTS) -> dict[str, str]:
    """Mapa sdX → primeiro ponto de montagem (ex.: sdc → /home/alex/Arquivos)."""
    mapa: dict[str, str] = {}
    try:
        texto = Path(caminho).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return mapa
    for linha in texto.splitlines():
        partes = linha.split()
        if len(partes) < 2 or not partes[0].startswith("/dev/"):
            continue
        base = os.path.basename(partes[0])
        achado = re.match(r"(sd[a-z]+)", base)
        if achado is not None:
            mapa.setdefault(achado.group(1), partes[1])
    return mapa


_NAO_INFORMADO = object()


def resumo_discos(
    eventos: Optional[list[dict[str, str]]] | object = _NAO_INFORMADO,
) -> dict[str, Any]:
    """Resume eventos de disco em ok/warn/crit.

    Sem argumento, lê o journal (com cache). Com ``None`` explícito, assume
    "não medido" — é o que os testes e uma leitura forçada precisam.
    """
    if eventos is _NAO_INFORMADO:
        eventos = eventos_recentes()
    if eventos is None:
        return {
            "ok": True,
            "nivel": _NIVEL_OK,
            "detail": "discos USB: journal indisponível (ok)",
            "discos": [],
        }
    if not eventos:
        return {
            "ok": True,
            "nivel": _NIVEL_OK,
            "detail": f"discos USB: nenhuma queda nos últimos "
                      f"{JANELA_EVENTOS_S // 60} min",
            "discos": [],
        }

    montagens = _montagens()
    por_disco: dict[str, dict[str, Any]] = {}
    for evento in eventos:
        dev = evento["dev"]
        entrada = por_disco.setdefault(dev, {"dev": dev, "tipos": set(), "n": 0})
        entrada["tipos"].add(evento["tipo"])
        entrada["n"] += 1

    discos: list[dict[str, Any]] = []
    criticos = False
    for dev, entrada in sorted(por_disco.items()):
        grave = (
            "journal" in entrada["tipos"]
            or "ext4" in entrada["tipos"]
            or entrada["n"] >= 2
        )
        criticos = criticos or grave
        onde = montagens.get(dev)
        discos.append(
            {
                "dev": dev,
                "montagem": onde or "",
                "n": entrada["n"],
                "tipos": sorted(entrada["tipos"]),
                "grave": grave,
            }
        )

    partes = []
    for disco in discos:
        rotulo = disco["dev"] + (f" ({disco['montagem']})" if disco["montagem"] else "")
        partes.append(
            f"{rotulo}: {disco['n']} evento(s) "
            f"[{', '.join(disco['tipos'])}]"
        )
    nivel = _NIVEL_CRIT if criticos else _NIVEL_WARN
    return {
        "ok": False,
        "nivel": nivel,
        "detail": (
            f"disco USB com falha nos últimos {JANELA_EVENTOS_S // 60} min — "
            + "; ".join(partes)
            + ". Evidência no journal do kernel (device offline / journal "
              "abortado)."
        ),
        "discos": discos,
    }
