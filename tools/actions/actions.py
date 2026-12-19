"""
OMEGA DRAKON • CORE
Tecnologia que respira.
Módulo: tools/actions/actions.py
Descrição: Catálogo das 56 Actions operacionais do OmegaDrakon — handlers
           sincronos + metadados (name, category, description, params),
           prontos para registro no Action Registry (tools/registry.py)
           com gate do Security Layer (permission = nome da ação).
Interface Viva: Nicky Virthy
Arquiteto: Alex Projeti

Baseado em:
  - NV Runtime core/actions/ (56 actions operacionais)
  - docs/NV_LEGACY_ANALYSIS.md §3.3 (categorias e nomes)
  - OMEGADRAKON_SPEC.md §7 (execução mediada por Security Layer, escopo
    estrito §7.1)
  - ROADMAP_ABSORCAO.md Fase 4, item 4.4 (depende de Registry 3.3 + Security)

Origem do catálogo:
    54 ações enumeradas na análise legada do NV (sistema, processos,
    docker, serviços, arquivos, git, banco de dados, introspecção) +
    2 ações complementares derivadas, registradas no CHANGELOG:
    process_tree (processos) e action_list (introspecção).

Segurança e robustez:
    - Toda ação declara permission == próprio nome — o Registry consulta o
      Security Layer antes de executar (fail-closed em modo strict).
    - Handlers NUNCA assumem infraestrutura externa: docker/systemd/git/db
      degradam para dados {ok: False, error: ...} quando o binário/recurso
      não está disponível — sem exceção vazando para o Registry.
    - Ações destrutivas por natureza são acionadas apenas por quem o
      Security Layer autorizar (ex: process_kill exige papel com a
      permissão; protege pid < 2).
    - Nenhuma ação usa caminho de repositório padrão: parâmetros de
      arquivo/git são SEMPRE explícitos (sem default para o projeto).
"""

from __future__ import annotations

import base64
import contextlib
import contextvars
import datetime
import fnmatch
import hashlib
import hmac
import ipaddress
import json
import os
import pwd
import re
import shutil
import signal
import socket
import stat
import subprocess
import threading
import time
import zipfile
from pathlib import Path
from typing import Any, Optional

from core.logger import get_logger

__signature__ = "OD // CORE"

log = get_logger("omega.tools.actions")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _run(argv: list[str], timeout: float = 15.0) -> tuple[int, str, str]:
    """Executa um comando externo capturando saída (sem shell)."""
    try:
        proc = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return proc.returncode, proc.stdout, proc.stderr
    except FileNotFoundError:
        return 127, "", f"comando indisponível: {argv[0]}"
    except subprocess.TimeoutExpired:
        return 124, "", f"timeout após {timeout}s"


def _unavailable(tool: str, detail: str = "") -> dict[str, Any]:
    """Resultado de degradação graciosa quando recurso externo falta."""
    data: dict[str, Any] = {"ok": False, "tool": tool}
    if detail:
        data["error"] = detail
    return data


def _read_proc(name: str) -> str:
    """Lê um arquivo de /proc ('' se indisponível)."""
    try:
        return Path("/proc", name).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _path(value: str) -> Path:
    return Path(value).expanduser()


# ---------------------------------------------------------------------------
# Sistema
# ---------------------------------------------------------------------------

def system_info() -> dict[str, Any]:
    """Informações gerais do sistema (platform stdlib)."""
    import platform

    uname = os.uname()
    return {
        "system": uname.sysname,
        "node": uname.nodename,
        "release": uname.release,
        "version": uname.version,
        "machine": uname.machine,
        "python": platform.python_version(),
        "cores": os.cpu_count() or 0,
        "ts": time.time(),
    }


def role_list() -> dict[str, Any]:
    """Papéis de usuário do OD — lido do Permission Engine (código).

    14/11: "quais os tipos de usuários de OD" foi para o LLM frio (Gemini
    na cota → groq) e o modelo INVENTOU operator/developer/auditor/service
    account/guest — acerto 1 de 6 — terminando com "Estado verificado.".
    Papel é dado de sistema: sai do próprio `core/security/permissions.py`.
    """
    from core.security.permissions import (
        DEFAULT_ROLE_PERMISSIONS,
        ROLE_HIERARQUIA,
        UNKNOWN_ROLE_POLICY,
    )

    descricoes = {
        "admin": "dono: tudo (*), confirmado pela OD_API_KEY",
        "user": "conta comum: conversa + leitura; sem escrita nem segredo",
        "familia": "herda o user + a única escrita do lar (ha_device_control)",
        "agent": "leitura interna (system, filesystem leitura, memory, "
                 "knowledge, config.read)",
        "router": "uso interno do roteador (router.*)",
    }
    papeis = [
        {
            "name": nome,
            "desc": descricoes.get(nome, ""),
            "permissoes": len(padroes),
        }
        for nome, padroes in sorted(DEFAULT_ROLE_PERMISSIONS.items())
    ]
    contas: list[str] = []
    try:
        from integrations.api.auth import PAPEIS_CONTA_VALIDOS
        contas = list(PAPEIS_CONTA_VALIDOS)
    except Exception:
        pass
    return {
        "roles": papeis,
        "total": len(papeis),
        "hierarquia": dict(ROLE_HIERARQUIA),
        "desconhecido": UNKNOWN_ROLE_POLICY,
        "contas": contas,
        "ts": time.time(),
    }


def datetime_now() -> dict[str, Any]:
    """Data/hora atual (UTC e local, ISO 8601)."""
    now = datetime.datetime.now()
    return {
        "iso": now.isoformat(timespec="seconds"),
        "date": now.date().isoformat(),
        "time": now.time().isoformat(timespec="seconds"),
        "weekday": now.weekday(),
        "timestamp": time.time(),
    }


def uptime() -> dict[str, Any]:
    """Uptime do sistema (segundos e dias), via /proc/uptime."""
    raw = _read_proc("uptime").split()
    if not raw:
        return _unavailable("uptime", "/proc/uptime indisponível")
    seconds = float(raw[0])
    return {
        "ok": True,
        "seconds": seconds,
        "days": round(seconds / 86400, 2),
        "idle_seconds": float(raw[1]) if len(raw) > 1 else 0.0,
    }


def disk_usage(path: str = "/") -> dict[str, Any]:
    """Uso de disco do caminho (bytes e percentual)."""
    try:
        usage = shutil.disk_usage(_path(path))
    except OSError as exc:
        return _unavailable("disk", f"{type(exc).__name__}: {exc}")
    return {
        "ok": True,
        "path": str(_path(path).resolve()),
        "total": usage.total,
        "used": usage.used,
        "free": usage.free,
        "percent": round(100.0 * usage.used / usage.total, 1),
    }


def _upsc_status(timeout: float = 3.0) -> Optional[dict[str, Any]]:
    """Lê o no-break por NUT (`upsc`), quando ele existir.

    O Attiv do dono não tem USB, então hoje isto devolve `None` quase sempre —
    mas no dia em que entrar um no-break com USB (P2 nº 9), o `readiness_report`
    passa a medir carga e autonomia de verdade, sem mudança de código.

    Falha de qualquer tipo (binário ausente, NUT fora do ar, timeout) vira
    `None`: prontidão nunca derruba por causa do nobreak.
    """
    exe = shutil.which("upsc")
    if not exe:
        return None

    def _run(args: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [exe, *args], capture_output=True, text=True, timeout=timeout,
            check=False,
        )

    try:
        listagem = _run(["-l"])
        nomes = [linha.strip() for linha in listagem.stdout.splitlines() if linha.strip()]
        if not nomes:
            return None
        nome = nomes[0]
        saida = _run([nome])
        campos: dict[str, str] = {}
        for linha in saida.stdout.splitlines():
            if ":" in linha:
                chave, valor = linha.split(":", 1)
                campos[chave.strip()] = valor.strip()
        if not campos:
            return None
        return {"nome": nome, "campos": campos}
    except (OSError, subprocess.SubprocessError):
        return None


def readiness_report(
    zim_dir: str = "",
    zim_dir_frio: str = "",
    backup_dir: str = "",
    llm_host: str = "127.0.0.1",
    llm_port: int = 8081,
) -> dict[str, Any]:
    """Prontidão medida para operar sem internet e sem energia estável.

    Pedido do dono (12/11, `txt.txt`): *"prepare o Omega Drakon para
    resistir... busque todas as alternativas para continuar funcionando e se
    comunicando"*. O relatório é MEDIDO no sistema — nada de opinião: cada
    item diz o número que o sustenta, `ok` quando a condição de sobrevivência
    está cumprida e o que falta quando não está.

    Nada aqui faz chamada de rede que dependa de serviço externo; a única
    sondagem é um TCP curto para saber se a internet está no ar AGORA (o que
    é justamente o recurso que pode faltar).
    """
    itens: list[dict[str, Any]] = []

    def item(nome: str, ok: bool, detalhe: str) -> None:
        itens.append({"nome": nome, "ok": bool(ok), "detalhe": detalhe})

    # 1. Energia: nobreak/UPS visível ao SO (sem isso o servidor morre no apagão)
    nomes_energia: list[str] = []
    try:
        nomes_energia = sorted(os.listdir("/sys/class/power_supply"))
    except OSError:
        pass
    ups = [n for n in nomes_energia if n.lower().startswith(("ups", "hid"))]
    bateria = [n for n in nomes_energia if n.upper().startswith("BAT")]
    nut = _upsc_status()
    if nut:
        campos = nut["campos"]
        carga = campos.get("battery.charge", "?")
        autonomia = campos.get("battery.runtime", "?")
        try:
            minutos = f"{float(autonomia) / 60:.0f} min"
        except (TypeError, ValueError):
            minutos = str(autonomia)
        item(
            "energia", True,
            f"UPS via upsc ({nut['nome']}): status={campos.get('ups.status', '?')}, "
            f"carga={carga}%, autonomia={minutos}",
        )
    elif ups:
        item("energia", True, f"UPS visível: {', '.join(ups)}")
    elif bateria:
        item("energia", True, f"bateria visível: {', '.join(bateria)}")
    else:
        # Sem telemetria do no-break (o Attiv do dono não tem USB), a queda
        # é inferida pelo vigia de energia; ele só conta se o desligamento
        # estiver autorizado (senão avisa e não desliga).
        vigia_ok = False
        detalhe = "sem UPS/bateria no SO — apagão derruba o servidor sem shutdown"
        try:
            from core import energia as _energia

            estado_energia = _energia.estado_atual()
            autorizacao = estado_energia.get("autorizado") or {}
            vigia_ok = bool(
                isinstance(autorizacao, dict) and autorizacao.get("autorizado")
            )
            if vigia_ok:
                detalhe = (
                    "sem UPS no SO; queda inferida pela rede e shutdown "
                    "gracioso pelo vigia de energia (autorizado)"
                )
        except Exception:
            pass
        item("energia", vigia_ok, detalhe)

    # 2. Disco: espaço para conteúdo offline novo
    try:
        uso = shutil.disk_usage("/")
        livres_gb = uso.free / 1024**3
        percentual = 100.0 * uso.used / uso.total
        item(
            "disco",
            livres_gb >= 20.0,
            f"{livres_gb:.1f} GB livres ({percentual:.1f}% usado) — reserva útil pede 20 GB",
        )
    except OSError as exc:
        item("disco", False, f"não consegui medir: {type(exc).__name__}")

    # 3. Memória: a IA local precisa de folga
    livre_mb = 0.0
    try:
        with open("/proc/meminfo", encoding="utf-8") as fh:
            for linha in fh:
                if linha.startswith("MemAvailable:"):
                    livre_mb = float(linha.split()[1]) / 1024.0
                    break
    except OSError:
        pass
    item("memória", livre_mb >= 2048.0, f"{livre_mb:.0f} MB disponíveis (piso 2048 MB)")

    # 4. Conhecimento offline (Kiwix/ZIM): o acervo que sobrevive sem rede.
    #    O acervo pode estar dividido entre o SSD (quente, servido pelo Kiwix)
    #    e o HD USB (frio) — o que importa para sobreviver é o TOTAL, então os
    #    dois diretórios somam (ordem do dono, 12/11: "use os HDs USB para o
    #    que não for prioridade").
    alvo_zim = Path(
        zim_dir
        or os.environ.get("OD_KIWIX_ZIM_DIR")
        or "/home/alex/omegadrakon-tools/zim"
    )
    frio = Path(
        zim_dir_frio
        or os.environ.get("OD_KIWIX_ZIM_DIR_FRIO")
        or "/home/alex/Arquivos/od-zim"
    )
    zims: list[str] = []
    total_zim_gb = 0.0
    for pasta in (alvo_zim, frio):
        try:
            for arquivo in pasta.glob("*.zim"):
                zims.append(arquivo.name)
                total_zim_gb += arquivo.stat().st_size / 1024**3
        except OSError:
            continue
    dica_zim = (
        "faltam acervos: medicina, reparos, agricultura, mapas"
        if total_zim_gb < 30
        else "acervo de base presente"
    )
    item(
        "conhecimento",
        total_zim_gb >= 30.0,
        f"{len(zims)} ZIM(s), {total_zim_gb:.1f} GB (quente: {alvo_zim}; frio: {frio}) ({dica_zim})",
    )

    # 5. IA local (sem internet): o provider de reserva precisa estar de pé
    ia_ok = False
    try:
        with socket.create_connection((llm_host, int(llm_port)), timeout=1.0):
            ia_ok = True
    except OSError:
        pass
    item("ia_local", ia_ok, f"{'respondendo' if ia_ok else 'MUDO'} em {llm_host}:{llm_port}")

    # 6. Internet AGORA (o recurso que pode acabar)
    net_ok = False
    for host, porta in (("1.1.1.1", 443), ("8.8.8.8", 53)):
        try:
            with socket.create_connection((host, porta), timeout=1.0):
                net_ok = True
                break
        except OSError:
            continue
    item("internet", net_ok, "no ar agora" if net_ok else "SEM saída — em modo local")

    # 7. Backup recente (sem backup verificado, colapso = perda)
    alvo_backup = Path(backup_dir) if backup_dir else Path("backups")
    ultimo_backup: Optional[float] = None
    try:
        carimbos = [
            p.stat().st_mtime for p in alvo_backup.rglob("*") if p.is_file()
        ]
        if carimbos:
            ultimo_backup = max(carimbos)
    except OSError:
        pass
    idade_h = (time.time() - ultimo_backup) / 3600.0 if ultimo_backup else None
    item(
        "backup",
        idade_h is not None and idade_h <= 48.0,
        (f"último arquivo em {idade_h:.0f} h" if idade_h is not None else "nenhum backup encontrado")
        + " (piso: 48 h; cópia fora da máquina ainda não automatizada)",
    )

    # 8. Comunicação alternativa: outro nó na malha privada
    pares = 0
    try:
        saida = subprocess.run(
            ["tailscale", "status"], capture_output=True, text=True, timeout=5
        )
        if saida.returncode == 0:
            pares = sum(
                1
                for linha in saida.stdout.splitlines()
                if "offline" not in linha.lower() and "100." in linha and "nicky-server" not in linha
            )
    except (OSError, subprocess.SubprocessError):
        pass
    item(
        "comunicacao",
        pares >= 1,
        f"{pares} nó(s) online na malha privada além do servidor — "
        f"{'há caminho alternativo ao Telegram' if pares else 'Telegram/celular é o único canal hoje'}",
    )

    # 9. Dependência de nuvem (informativo: quanto do cérebro vive fora)
    chaves = [
        nome
        for nome in ("GEMINI_API_KEY", "GROQ_API_KEY", "OPENAI_API_KEY")
        if (os.environ.get(nome) or "").strip()
    ]
    item(
        "nuvem",
        True,  # informativo: não reprova sozinho
        f"{len(chaves)} provedor(es) de IA na nuvem configurado(s) — sem internet quem responde é o local",
    )

    pontos = sum(1 for i in itens if i["ok"])
    total = len(itens)
    return {
        "ok": True,
        "pontos": pontos,
        "total": total,
        "percent": round(100.0 * pontos / total, 1),
        "itens": itens,
        "pendentes": [i["nome"] for i in itens if not i["ok"]],
    }


def memory_usage() -> dict[str, Any]:
    """Memória RAM + swap (bytes), via /proc/meminfo."""
    raw = _read_proc("meminfo")
    if not raw:
        return _unavailable("memory", "/proc/meminfo indisponível")
    fields: dict[str, int] = {}
    for line in raw.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0].endswith(":"):
            try:
                fields[parts[0][:-1]] = int(parts[1]) * 1024
            except ValueError:
                continue
    total = fields.get("MemTotal", 0)
    available = fields.get("MemAvailable", fields.get("MemFree", 0))
    swap_total = fields.get("SwapTotal", 0)
    swap_free = fields.get("SwapFree", 0)
    swap_used = max(0, swap_total - swap_free)
    return {
        "ok": True,
        "total": total,
        "available": available,
        "used": max(0, total - available),
        "percent": round(100.0 * (total - available) / total, 1) if total else 0.0,
        "swap_total": swap_total,
        "swap_used": swap_used,
        "swap_percent": round(100.0 * swap_used / swap_total, 1) if swap_total else 0.0,
    }


def cpu_info() -> dict[str, Any]:
    """Núcleos, modelo e carga da CPU."""
    model = ""
    for line in _read_proc("cpuinfo").splitlines():
        if line.lower().startswith("model name"):
            model = line.split(":", 1)[1].strip()
            break
    load = "0 0 0"
    try:
        load = _read_proc("loadavg").split()[:3]
    except Exception:  # pragma: no cover
        pass
    return {
        "ok": True,
        "cores": os.cpu_count() or 0,
        "model": model or "desconhecido",
        "load1": float(load[0]) if isinstance(load, list) and load else 0.0,
    }


#: Raízes sysfs dos sensores térmicos — constante nomeada (não literal
#: espalhado) para os testes apontarem a um sysfs de fixture em hosts sem
#: sensor legível (o runner do CI não tem /sys/class/thermal com zonas).
#: O comportamento em produção continua idêntico.
THERMAL_DIR = "/sys/class/thermal"
HWMON_DIR = "/sys/class/hwmon"


def cpu_temp() -> dict[str, Any]:
    """Temperatura do servidor (zones térmicos do kernel, via
    THERMAL_DIR e HWMON_DIR — stdlib, sem root).

    Motivação (2026-09-27): o dono perguntou a temperatura do servidor no
    chat e o LLM recusou/alucinou — não existia action para o dado real.
    """
    readings: list[dict[str, Any]] = []
    try:
        for zone in sorted(os.listdir(THERMAL_DIR)):
            if not zone.startswith("thermal_zone"):
                continue
            base = f"{THERMAL_DIR}/{zone}"
            try:
                with open(f"{base}/temp", encoding="utf-8") as fh:
                    millideg = int(fh.read().strip())
                with open(f"{base}/type", encoding="utf-8") as fh:
                    ztype = fh.read().strip() or zone
                readings.append(
                    {"zone": zone, "type": ztype, "celsius": round(millideg / 1000, 1)}
                )
            except (OSError, ValueError):
                continue
    except OSError:
        pass
    if not readings:
        # Fallback hwmon (máquinas sem thermal_zone exposto).
        try:
            for hw in sorted(os.listdir(HWMON_DIR)):
                base = f"/sys/class/hwmon/{hw}"
                try:
                    with open(f"{base}/name", encoding="utf-8") as fh:
                        name = fh.read().strip() or hw
                    for label_file in sorted(os.listdir(base)):
                        if not label_file.startswith("temp") or not label_file.endswith("_input"):
                            continue
                        with open(f"{base}/{label_file}", encoding="utf-8") as fh:
                            millideg = int(fh.read().strip())
                        readings.append(
                            {"zone": f"{hw}/{label_file}", "type": name,
                             "celsius": round(millideg / 1000, 1)}
                        )
                except (OSError, ValueError):
                    continue
        except OSError:
            pass
    if not readings:
        return _unavailable(
            "cpu_temp",
            "nenhum sensor térmico exposto (/sys/class/thermal e hwmon vazios)",
        )
    hottest = max(readings, key=lambda r: r["celsius"])
    return {
        "ok": True,
        "readings": readings,
        "hottest": hottest,
        "celsius": hottest["celsius"],
    }


# ---------------------------------------------------------------------------
# Home Assistant (v1.8.0) — o sistema tem HA no ar (health "HA alcançável")
# com 40 entidades reais, mas o catálogo do chat não expunha NADA: perguntas
# de clima/luzes caíam no LLM que alucinava ("23°C" inventado p/ cidade).
# As actions abaixo leem o HA via IoTManager/HAClient injetado pelo launcher
# (configure_ha_client); SEM client configurado degradam com ok=False e a
# resposta cai para o LLM — igual às demais actions do catálogo.
# ---------------------------------------------------------------------------

_HA_CLIENT: Optional[Any] = None
# Confirmações pendentes do controle do lar (v1.8.0 luzes; v1.9.0 também
# tomadas/dispositivos): chave (user_id, entity_id, on) -> (timestamp da
# intenção, alvo falado pelo user). 2 passos: 'liga a luz/tomada X' cria a
# intenção e responde pedindo confirmação; o SIM do mesmo user executa —
# e o alvo falado permite conferir a coerência do 'sim' (v1.9.1: 'sim'
# seguido de OUTRO dispositivo não executa o anterior).
# Expira em 120s (regra de _device_confirm_check).
_LIGHT_CONFIRMATIONS: dict[tuple[str, str, bool], tuple[float, str]] = {}
_LIGHT_CONFIRM_TTL = 120.0


def configure_ha_client(client: Any) -> None:
    """Injeta o HAClient/IoTManager do launcher (idempotente)."""
    global _HA_CLIENT
    _HA_CLIENT = client


def _ha() -> Any:
    if _HA_CLIENT is None:
        return None
    return _HA_CLIENT


def _ha_states() -> Optional[list[Any]]:
    client = _ha()
    if client is None:
        return None
    try:
        return client.list_states()
    except Exception as exc:  # HAError ou rede — degrada, nunca estoura
        log.warn("ha action: falha ao listar entidades", error=str(exc))
        return None


def _ha_state(entity_id: str) -> Optional[Any]:
    client = _ha()
    if client is None:
        return None
    try:
        return client.get_state(entity_id)
    except Exception as exc:
        log.warn("ha action: falha ao ler entidade", entity_id=entity_id,
                 error=str(exc))
        return None


# Códigos WMO (Open-Meteo) → descrição pt-BR (o modelo nunca traduz —
# o formatter entrega o texto pronto).
_WMO_PT: dict[int, str] = {
    0: "céu limpo", 1: "predominantemente limpo", 2: "parcialmente nublado",
    3: "nublado", 45: "neblina", 48: "neblina com geada",
    51: "garoa leve", 53: "garoa", 55: "garoa forte",
    56: "garoa congelante leve", 57: "garoa congelante forte",
    61: "chuva fraca", 63: "chuva", 65: "chuva forte",
    66: "chuva congelante fraca", 67: "chuva congelante forte",
    71: "neve fraca", 73: "neve", 75: "neve forte", 77: "grãos de neve",
    80: "pancadas leves", 81: "pancadas de chuva", 82: "pancadas fortes",
    85: "pancadas de neve fracas", 86: "pancadas de neve fortes",
    95: "tempestade", 96: "tempestade com granizo leve",
    99: "tempestade com granizo forte",
}

def _wmo_condition(raw_code: Any) -> str:
    """Código WMO (Open-Meteo) → descrição pt-BR.

    0 é código VÁLIDO (céu limpo) — a conversão é falsy-safe:
    `is not None`, nunca `or` (o 0 seria engolido)."""
    code = int(raw_code) if raw_code is not None else -1
    return _WMO_PT.get(code, f"código {code}")


def weather_city(city: str) -> dict[str, Any]:
    """Clima REAL de uma cidade informada, via Open-Meteo (sem chave).

    Motivação (2026-09-30, §14): 'qual a temperatura em presidente
    venceslau' recebia o clima DA CASA (weather.* do HA é da região do
    servidor) — resposta honesta sobre a fonte, mas o pedido não era
    atendido. A leitura aqui é de uma API externa gratuita com geocoding
    próprio; sem rede, degrada com mensagem clara (nunca inventa).
    """
    import json as _json
    import urllib.parse
    import urllib.request

    city = (city or "").strip()
    if not city:
        return {"ok": False, "error": "cidade_vazia",
                "message": "Informe a cidade: 'clima em presidente venceslau'."}

    def _get(url: str, timeout: float = 8.0) -> Optional[dict]:
        try:
            with urllib.request.urlopen(url, timeout=timeout) as resp:
                return _json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            log.warn("weather_city: falha na chamada externa", url=url,
                        error=str(exc))
            return None

    geo = _get(
        "https://geocoding-api.open-meteo.com/v1/search?"
        + urllib.parse.urlencode(
            {"name": city, "count": 1, "language": "pt", "format": "json"}
        )
    )
    if not geo or not geo.get("results"):
        return {"ok": False, "error": "cidade_nao_encontrada",
                "message": f"Não encontrei a cidade '{city}' no geocoding."}
    r = geo["results"][0]
    lat, lon = r.get("latitude"), r.get("longitude")
    nome = ", ".join(
        str(r[k]) for k in ("name", "admin1", "country")
        if r.get(k) and str(r[k]).strip()
    )
    forecast = _get(
        "https://api.open-meteo.com/v1/forecast?"
        + urllib.parse.urlencode({
            "latitude": lat,
            "longitude": lon,
            "current": "temperature_2m,relative_humidity_2m,"
                       "apparent_temperature,weather_code,wind_speed_10m",
        })
    )
    if not forecast or not forecast.get("current"):
        return {"ok": False, "error": "fonte_indisponivel",
                "message": "Serviço de clima indisponível agora — não invento o dado."}
    cur = forecast["current"]
    raw_code = cur.get("weather_code")
    return {
        "ok": True,
        "city": nome,
        "latitude": lat,
        "longitude": lon,
        "temperature": cur.get("temperature_2m"),
        "temperature_unit": forecast.get("current_units", {}).get(
            "temperature_2m", "°C"),
        "apparent_temperature": cur.get("apparent_temperature"),
        "humidity": cur.get("relative_humidity_2m"),
        "wind_speed": cur.get("wind_speed_10m"),
        "wind_speed_unit": forecast.get("current_units", {}).get(
            "wind_speed_10m", "km/h"),
        "condition": _wmo_condition(raw_code),
        "source": "Open-Meteo",
        "observed_at": cur.get("time"),
    }


# Par de moedas → descrição pt-BR (cotação SEMPRE contra o real — a casa
# fala português; o dono pergunta 'quanto está o dólar', não 'USD/BRL').
_MOEDAS_PT = {
    "USD": "dólar americano",
    "EUR": "euro",
    "GBP": "libra esterlina",
    "ARS": "peso argentino",
    "JPY": "iene japonês",
    "CNY": "yuan chinês",
    "CAD": "dólar canadense",
    "AUD": "dólar australiano",
    "CHF": "franco suíço",
    "BTC": "bitcoin",
}

# Alias da fala do dono → código da moeda ('dólar'/'dolar' → USD).
_MOEDAS_ALIAS = {
    "dolar": "USD", "dólar": "USD", "dolares": "USD", "dólares": "USD",
    "dollar": "USD", "usd": "USD",
    "euro": "EUR", "eur": "EUR", "euros": "EUR",
    "libra": "GBP", "libras": "GBP", "gbp": "GBP",
    "peso": "ARS", "pesos": "ARS", "ars": "ARS",
    "iene": "JPY", "ienes": "JPY", "jpy": "JPY", "yen": "JPY",
    "yuan": "CNY", "cny": "CNY", "renminbi": "CNY",
    "dolar canadense": "CAD", "cad": "CAD",
    "dolar australiano": "AUD", "aud": "AUD",
    "franco suico": "CHF", "franco suíço": "CHF", "chf": "CHF",
    "bitcoin": "BTC", "btc": "BTC",
}


def exchange_rate(moeda: str) -> dict[str, Any]:
    """Cotação REAL de moeda contra o real, via AwesomeAPI (sem chave).

    Motivação (2026-09-30, §12.1): 'quanto está a cotação do dólar hoje?'
    era respondida com valor INVENTADO pelo LLM ('US$ 5.20' — e a mentira
    entrou no cache e renascia). A action intercepta a pergunta ANTES do
    modelo: dado real da fonte ou erro honesto (nunca inventa).
    """
    import json
    import urllib.parse
    import urllib.request

    bruto = (moeda or "").strip().lower()
    if not bruto:
        return {"ok": False, "error": "moeda_vazia",
                "message": "Informe a moeda: 'cotação do dólar', 'euro'."}

    codigo = _MOEDAS_ALIAS.get(bruto)
    if codigo is None:
        # Última chance: sigla de 3 letras direto (ex: 'usd-brl').
        sigla = bruto.replace("-brl", "").replace("brl", "").strip()
        if len(sigla) == 3 and sigla.isalpha():
            codigo = sigla.upper()
    if codigo is None:
        return {"ok": False, "error": "moeda_desconhecida",
                "message": f"Não conheço a moeda '{moeda}'. Tente: "
                           "dólar, euro, libra, peso, iene, yuan, bitcoin."}

    url = (
        "https://economia.awesomeapi.com.br/json/last/"
        + urllib.parse.quote(f"{codigo}-BRL")
    )
    try:
        with urllib.request.urlopen(url, timeout=8.0) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        log.warn("exchange_rate: falha na chamada externa", url=url,
                    error=str(exc))
        return {"ok": False, "error": "fonte_indisponivel",
                "message": "Serviço de câmbio indisponível agora — "
                           "não invento o dado."}

    entrada = payload.get(f"{codigo}BRL")
    if not isinstance(entrada, dict) or not entrada.get("bid"):
        return {"ok": False, "error": "par_indisponivel",
                "message": f"Sem cotação de {codigo} contra o real agora."}
    return {
        "ok": True,
        "codigo": codigo,
        "moeda": _MOEDAS_PT.get(codigo, codigo),
        "bid": float(entrada["bid"]),
        "ask": float(entrada["ask"]) if entrada.get("ask") else None,
        "variacao_pct": float(entrada["pctChange"]) if entrada.get("pctChange") else None,
        "maximo": float(entrada["high"]) if entrada.get("high") else None,
        "minimo": float(entrada["low"]) if entrada.get("low") else None,
        "timestamp": int(entrada["timestamp"]) if entrada.get("timestamp") else None,
        "source": "AwesomeAPI",
    }


# ---------------------------------------------------------------------------
# WEB SEARCH — pesquisa na web (sem chave, via DuckDuckGo HTML)
#
# Motivação (2026-11-13, dono): 'pesquise na internet ...' hoje cai no LLM
# e ele recusa alegando não ter internet. Esta action usa o endpoint
# lite.duckduckgo.com (HTML simples, sem JS, sem chave) para devolver
# resultados reais com título, URL e snippet.
# ---------------------------------------------------------------------------


def web_search(query: str, max_results: int = 5) -> dict[str, Any]:
    """Pesquisa na web via DuckDuckGo HTML (sem chave de API).

    Devolve lista de resultados com título, URL e snippet. Sem rede, degrada
    com mensagem clara — nunca inventa resultados.
    """
    import urllib.parse
    import urllib.request
    import re

    q = (query or "").strip()
    if not q:
        return {"ok": False, "error": "query_vazia",
                "message": "Informe o termo de busca: 'pesquise sobre python'."}

    url = "https://lite.duckduckgo.com/lite/?" + urllib.parse.urlencode({
        "q": q,
        "kl": "br-pt",
    })

    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10.0) as resp:
            html = resp.read().decode("utf-8")
    except Exception as exc:
        log.warn("web_search: falha na chamada externa", url=url, error=str(exc))
        return {"ok": False, "error": "fonte_indisponivel",
                "message": "Serviço de busca indisponível agora — não invento resultados."}

    # Parse do HTML do DuckDuckGo lite
    # Estrutura dos resultados principais:
    # <a rel="nofollow" href="//duckduckgo.com/l/?uddg=URL_REAL&..." class='result-link'>Título</a>
    #
    # Extrai links com class='result-link' (resultados numerados)
    resultados = []

    for match in re.finditer(
        r'href="([^"]+)"\s+class=\'result-link\'[^>]*>([^<]+)</a>',
        html,
        re.IGNORECASE,
    ):
        link_url, titulo = match.groups()

        # Resolve URL de redirecionamento do DuckDuckGo se necessário
        if link_url.startswith("//duckduckgo.com/l/?uddg="):
            parsed = urllib.parse.urlparse(link_url)
            params = urllib.parse.parse_qs(parsed.query)
            if "uddg" in params:
                link_url = params["uddg"][0]

        # Tenta extrair snippet do contexto anterior (texto no <td> anterior)
        contexto_inicio = max(0, match.start() - 500)
        contexto = html[contexto_inicio:match.start()]
        snippet_match = re.search(r'<td[^>]*>([^<]{20,})</td>', contexto[::-1])
        snippet = ""
        if snippet_match:
            snippet = snippet_match.group(1)[::-1].strip()
            # Limpa tags HTML
            snippet = re.sub(r'<[^>]+>', '', snippet).strip()

        resultados.append({
            "title": titulo.strip(),
            "url": link_url.strip(),
            "snippet": snippet,
        })
        if len(resultados) >= max_results:
            break

    if not resultados:
        return {"ok": True, "query": q, "results": [],
                "message": "Nenhum resultado encontrado."}

    return {
        "ok": True,
        "query": q,
        "results": resultados,
        "source": "DuckDuckGo (HTML lite)",
    }


# ---------------------------------------------------------------------------
# SAÚDE — referência médica determinística (Parte C NOMAD, v1.25.0)
#
# Espelha o "affirmative gate" do NOMAD: consulta SÓ fonte curada de
# domínio público (CDC/NIH/NCCIH) ou bula oficial FDA (openFDA), com
# disclaimer obrigatório no formatador. Conteúdo médico autoral é vedado;
# quando não há dado, a resposta é "não achei" — NUNCA cai no LLM.
# ---------------------------------------------------------------------------


def _saude_label_do_medicamento(
    med: dict[str, Any],
) -> tuple[Optional[dict[str, Any]], Optional[str]]:
    """Busca o label FDA (genérico do lexicon) — 1º que responder."""
    from tools.saude import dados

    label: Optional[dict[str, Any]] = None
    motivo: Optional[str] = None
    for generico in med.get("genericos_fda", []):
        label, motivo = dados.openfda_label(generico)
        if label is not None:
            return label, None
    return None, motivo or "sem_resultado"


def saude_condicao(texto: str) -> dict[str, Any]:
    """Cuidados caseiros/naturais CURADOS para a condição citada.

    Curadoria versionada em tools/saude/collections (CDC, NIH/NCCIH,
    MedlinePlus — domínio público, com atribuição). Condição desconhecida
    devolve ``ok=True`` com ``condicao=None``: a resposta honesta é
    'não consta na minha referência', nunca LLM solto em saúde.
    """
    from tools.saude import dados

    pedido = (texto or "").strip()
    if not pedido:
        return {"ok": True, "condicao": None, "pedido": ""}
    cond = dados.achar_condicao(pedido)
    if cond is None:
        return {"ok": True, "condicao": None, "pedido": pedido[:120]}
    cuidados = dados.cuidados_da_condicao(cond["slug_en"])
    return {
        "ok": True,
        "condicao": cond["rotulo"],
        "slug": cond["slug"],
        "categoria": cond["categoria"],
        "cuidados": cuidados,
        "fontes": sorted({c["fonte"] for c in cuidados}),
        "pedido": pedido[:120],
    }


def saude_interacoes(texto: str) -> dict[str, Any]:
    """Interação entre os dois medicamentos citados — bula FDA (openFDA).

    Devolve o texto VERBATIM do campo ``drug_interactions`` de cada label
    (truncado no formatador) e o fato de cada label mencionar o outro.
    Medicamento sem label na FDA (ex.: dipirona, não comercializada nos
    EUA) é respondido como ausência — nunca com interação inventada.
    """
    from tools.saude import dados

    achados = dados.extrair_medicamentos((texto or "").strip())
    if len(achados) < 2:
        return {
            "ok": True,
            "incompleto": True,
            "medicamentos": [m["nome"] for m in achados],
        }
    a, b = achados[0], achados[1]
    itens: list[dict[str, Any]] = []
    for med, outro in ((a, b), (b, a)):
        termos_outro = [t.casefold() for t in outro["aliases"]] + [
            g.casefold() for g in outro["genericos_fda"]
        ]
        label, motivo = _saude_label_do_medicamento(med)
        if label is None:
            itens.append({
                "nome": med["nome"],
                "genericos_fda": med["genericos_fda"],
                "encontrado": False,
                "motivo": motivo,
                "interacoes": [],
                "menciona_outro": False,
            })
            continue
        brutos = dados.lista_campo(label, "drug_interactions")
        texto_int = " ".join(brutos).casefold()
        itens.append({
            "nome": med["nome"],
            "genericos_fda": med["genericos_fda"],
            "encontrado": True,
            "rotulo_fda": ", ".join(
                label.get("openfda", {}).get("generic_name", [])[:2]
            ),
            "interacoes": [dados.truncar(t) for t in brutos[:3]],
            "menciona_outro": any(t in texto_int for t in termos_outro),
        })
    return {
        "ok": True,
        "incompleto": False,
        "nomes": [a["nome"], b["nome"]],
        "itens": itens,
    }


def saude_medicamento(texto: str) -> dict[str, Any]:
    """Bula FDA (openFDA) do medicamento citado — indicações e avisos."""
    from tools.saude import dados

    achados = dados.extrair_medicamentos((texto or "").strip())
    if not achados:
        return {"ok": True, "incompleto": True, "medicamentos": []}
    med = achados[0]
    label, motivo = _saude_label_do_medicamento(med)
    base = {
        "ok": True,
        "incompleto": False,
        "nome": med["nome"],
        "genericos_fda": med["genericos_fda"],
    }
    if label is None:
        return {**base, "encontrado": False, "motivo": motivo}
    return {
        **base,
        "encontrado": True,
        "rotulo_fda": ", ".join(
            label.get("openfda", {}).get("generic_name", [])[:3]
        ),
        "indicacoes": [
            dados.truncar(t)
            for t in dados.lista_campo(label, "indications_and_usage")[:2]
        ],
        "avisos": [
            dados.truncar(t)
            for t in (
                dados.lista_campo(label, "do_not_use")
                + dados.lista_campo(label, "warnings_and_cautions")
            )[:2]
        ],
    }


def ha_weather() -> dict[str, Any]:
    """Clima REAL da região da casa, do Home Assistant (weather.*).

    Motivação (2026-09-28): 'temperatura agora em presidente venceslau'
    era respondida com temperatura INVENTADA pelo LLM ('23°C' e, quando o
    dono disse 'mentira', repetiu a mentira). O HA tem weather.forecast_casa
    com leitura real da região — o dado agora vem da fonte.
    """
    states = _ha_states()
    if states is None:
        return _unavailable(
            "ha_weather",
            "Home Assistant não configurado ou inacessível",
        )
    weather = [s for s in states if s.entity_id.startswith("weather.")]
    if not weather:
        return _unavailable(
            "ha_weather", "nenhuma entidade weather.* no Home Assistant"
        )
    w = weather[0]
    attrs = w.attributes or {}
    temp = attrs.get("temperature")
    return {
        "ok": True,
        "entity": w.entity_id,
        "condition": w.state,
        "temperature": temp,
        "temperature_unit": attrs.get("temperature_unit", "°C"),
        "humidity": attrs.get("humidity"),
        "wind_speed": attrs.get("wind_speed"),
        "wind_speed_unit": attrs.get("wind_speed_unit"),
        "pressure": attrs.get("pressure"),
        "dew_point": attrs.get("dew_point"),
        "uv_index": attrs.get("uv_index"),
        "cloud_coverage": attrs.get("cloud_coverage"),
    }


def ha_lights() -> dict[str, Any]:
    """Estado das luzes/interruptores do HA (switch.*/light.*) — leitura.

    O dono pergunta 'que luzes estão acesas' e recebe o estado REAL das
    entidades (leitura; controle liga/desliga fica para fase futura).
    """
    states = _ha_states()
    if states is None:
        return _unavailable(
            "ha_lights",
            "Home Assistant não configurado ou inacessível",
        )
    lights: list[dict[str, Any]] = []
    for s in states:
        domain = s.entity_id.split(".", 1)[0]
        if domain not in ("switch", "light"):
            continue
        if s.state in ("unavailable", "unknown", None):
            continue
        name = (s.attributes or {}).get("friendly_name") or s.entity_id
        lights.append(
            {"entity": s.entity_id, "name": name, "state": s.state,
             "on": s.state == "on"}
        )
    on_count = sum(1 for l in lights if l["on"])
    return {
        "ok": True,
        "lights": lights,
        "total": len(lights),
        "on": on_count,
        "off": len(lights) - on_count,
    }


def _light_name_for(entity_id: str, states: Optional[list[Any]]) -> str:
    """friendly_name da entidade (ou o próprio id) dentro da lista dada."""
    for s in states or []:
        if s.entity_id == entity_id:
            return (s.attributes or {}).get("friendly_name") or entity_id
    return entity_id


# Quando o turno foi pausado pelo human_loop e o dono JÁ aprovou, a action
# não deve pedir a confirmação de 2 passos de novo: o contexto marca que a
# aprovação humana já aconteceu (e que ela é a fonte de verdade).
_APROVACAO_HUMANA: contextvars.ContextVar[bool] = contextvars.ContextVar(
    "od_aprovacao_humana", default=False
)


@contextlib.contextmanager
def aprovacao_humana_em_curso():
    """Marca o bloco como execução de uma ação já aprovada pelo dono."""
    token = _APROVACAO_HUMANA.set(True)
    try:
        yield
    finally:
        _APROVACAO_HUMANA.reset(token)


def _light_confirm_check(
    user_id: str, entity_id: str, on: bool,
    *, now: Optional[float] = None, alvo: str = "",
) -> str:
    """Estado da confirmação de 2 passos para a intenção (user, entidade,
    ação) — luz OU tomada/dispositivo (v1.9.0).

    Args:
        alvo: dispositivo que o user nomeou no comando ('corredor');
        guardado para a conferência de coerência do 'sim' (v1.9.1).

    Returns:
        "required" — primeira menção à intenção (ou anterior expirada):
        registra now e pede confirmação.
        "confirmed" — o mesmo user confirmou dentro do TTL.
    """
    if _APROVACAO_HUMANA.get():
        return "confirmed"
    stamp = time.time() if now is None else now
    key = (user_id, entity_id, bool(on))
    pending = _LIGHT_CONFIRMATIONS.get(key)
    if pending is not None and (stamp - pending[0]) <= _LIGHT_CONFIRM_TTL:
        return "confirmed"
    _LIGHT_CONFIRMATIONS[key] = (stamp, alvo)
    return "required"


def drop_pending_light_confirmation(user_id: str) -> None:
    """Descarta TODAS as intenções pendentes do user (incoerência v1.9.1):
    confirmação que não bate com o que está pendente invalida a intenção
    velha — o dono precisa pedir de novo.
    """
    for key in [k for k in _LIGHT_CONFIRMATIONS if k[0] == user_id]:
        _LIGHT_CONFIRMATIONS.pop(key, None)


# Palavras de LUGAR usadas para conferir a coerência do 'sim': se o 'sim'
# menciona um lugar que NÃO está no alvo pendente (nem no nome nem no id
# da entidade), a confirmação não bate (v1.9.1).
_PLACE_WORDS = re.compile(
    r"\b(sala|cozinha|quarto|su[íi]te|corredor|varanda|[áa]rea|oficina|"
    r"garagem|escrit[óo]rio|banheiro|lavanderia|quintal|jardim| servidor|"
    r"notebook|escritorio)\b",
    re.IGNORECASE,
)


def confirm_texts_match_pending(
    text: str, alvo: str, entity_id: str,
) -> bool:
    """Coerência do 'sim' (v1.9.1): a confirmação menciona LUGAR que não
    está no pedido pendente? Caso real (29/09): pendente 'liga a luz do
    corredor' → dono disse 'sim' → executa; a resposta da execução ANTERIOR
    vazou como se fosse a deste turno. Guarda: 'sim, da sala' quando a
    pendente é o corredor NÃO executa o corredor — recusa genérica.

    Regras:
    - 'sim' puro (sem lugar mencionado) → coerente (caso normal).
    - lugar mencionado E contido no alvo/entidade pendente → coerente
      ('sim, a do corredor' quando a pendente é a do corredor).
    - lugar mencionado e FORA do alvo pendente → INCOERENTE (não executa).
    """
    lugares = set(_PLACE_WORDS.findall(text or ""))
    if not lugares:
        return True
    haystack = f"{alvo} {entity_id}".lower()
    for lugar in lugares:
        if lugar.lower() not in haystack:
            return False
    return True


def peek_pending_light_confirmation(
    user_id: str,
) -> Optional[tuple[str, bool, str]]:
    """Intenção de controle pendente mais recente do user (dentro do TTL).

    Retorna (entity_id, on, alvo) — alvo é o dispositivo que o user NOMEAR
    no comando original ('luz do corredor' → 'corredor'); '' quando o
    comando original não nomeou nada. O 'sim' do user não gera intenção de
    action — o orchestrator consulta aqui o que está pendente, confere a
    coerência com o texto do 'sim' (v1.9.1) e executa. NÃO consome: o
    consumo acontece dentro de ha_device_control APÓS a execução
    bem-sucedida. Entradas expiradas são descartadas na varredura.
    """
    now = time.time()
    best: Optional[tuple[str, bool, str]] = None
    best_stamp = -1.0
    for (uid, entity_id, on), (stamp, alvo) in list(
        _LIGHT_CONFIRMATIONS.items()
    ):
        if uid != user_id:
            continue
        if (now - stamp) > _LIGHT_CONFIRM_TTL:
            _LIGHT_CONFIRMATIONS.pop((uid, entity_id, on), None)
            continue
        if stamp > best_stamp:
            best_stamp = stamp
            best = (entity_id, bool(on), alvo)
    return best


# 26/10 (Vigia das Mensagens): o HA nem sempre reflete o comando na
# primeira leitura. Relê até N vezes antes de dizer o estado — e, se não
# confirmar, a resposta diz "não confirmou" em vez de mentir.
_ESTADO_TENTATIVAS = 3
_ESTADO_ESPERA_S = 0.2


def _estado_confirma(after: Optional[str], on: bool, domain: str) -> bool:
    """O estado lido CONFIRMA o pedido de liga/desliga?

    Desligar = `off` em qualquer domínio. Ligar = `on` (switch/light/
    remote); no `media_player` qualquer estado que não seja `off` já é
    aparelho ligado (uma TV ligada fica `playing`/`idle`, não `on`).
    `unknown`/`unavailable` nunca confirmam nada.
    """
    if not after or after in ("unknown", "unavailable"):
        return False
    if not on:
        return after == "off"
    if after == "on":
        return True
    return domain == "media_player" and after != "off"


def _estado_pos_comando(
    client: Any, entity_id: str, on: bool, domain: str,
) -> tuple[Optional[str], bool]:
    """Estado pós-comando + se ele confirma o pedido (best-effort).

    Auditoria 23/10 (4 turnos): a resposta saía como
    "✅ ligar executado (estado: off)" — o estado lido era o CONTRÁRIO do
    comando e o texto imprimia tudo como confirmação. Daqui pra frente o
    par (estado, confirmado) é o único insumo da frase.
    """
    after: Optional[str] = None
    for tentativa in range(max(1, _ESTADO_TENTATIVAS)):
        try:
            post = client.get_state(entity_id)
            after = post.state if post else None
        except Exception:
            after = None
        if _estado_confirma(after, on, domain):
            return after, True
        if tentativa < _ESTADO_TENTATIVAS - 1:
            time.sleep(_ESTADO_ESPERA_S)
    return after, False


def ha_device_control(
    entity_id: str = "", on: bool = True, user_id: str = "", termo: str = "",
    alvo: str = "", plural: bool = False,
) -> dict[str, Any]:
    """Liga/desliga UM dispositivo do HA (luz OU tomada), com gate e
    confirmação.

    Camadas (v1.8.0/1.8.1/1.9.0):
    1. Permissão: a action fica FORA da allowlist do papel user — só o
       admin/dono chega aqui (negação do Registry, denied).
    2. Alvo específico obrigatório: entity_id resolvido pela intenção;
       genérico ("as luzes") nunca executa em lote.
    3. Confirmação de 2 passos: 1ª chamada da intenção registra e pede
       confirmação; o SIM do mesmo user dentro de 120s executa.

    v1.9.0: era ha_light_control — mesmas camadas, domínio switch
    explicitamente na fala ('tomada') e na mensagem.
    """
    if not entity_id:
        if termo:
            return {
                "ok": False,
                "error": "entidade_inexistente",
                "hint": f"'{termo}' não existe no Home Assistant",
            }
        if plural:
            return {
                "ok": False,
                "error": "alvo_obrigatorio",
                "plural": True,
                "hint": (
                    "não aciono várias luzes de uma vez — diga qual luz ou "
                    "tomada (ex: 'liga a luz da cozinha')"
                ),
            }
        return {
            "ok": False,
            "error": "alvo_obrigatorio",
            "hint": "diga qual luz ou tomada (ex: 'liga a luz da cozinha')",
        }
    client = _ha()
    if client is None:
        return _unavailable("ha_device_control", "Home Assistant não configurado")
    # A entidade tem que existir e ser atuador (switch/light — v1.9.0:
    # tomadas e interruptores SONOFF já são o domínio switch do dono).
    entity = None
    try:
        entity = client.get_state(entity_id)
    except Exception as exc:
        return _unavailable("ha_device_control", f"falha ao ler {entity_id}: {exc}")
    if entity is None:
        return {
            "ok": False,
            "error": "entidade_inexistente",
            "hint": f"'{entity_id}' não existe no Home Assistant",
        }
    domain = entity_id.split(".", 1)[0]
    # 22/10: a TV do dono (remote./media_player.) é atuadora como luz/tomada —
    # o resolvedor da intenção já só devolve domínios de _ATUADORES_HA.
    if domain not in ("switch", "light", "remote", "media_player"):
        return {
            "ok": False,
            "error": "nao_e_luz",
            "hint": (
                f"'{entity_id}' não é aparelho controlável aqui "
                f"(domínio '{domain}')"
            ),
        }
    states = _ha_states()
    name = _light_name_for(entity_id, states)
    # Confirmação de 2 passos (por user + luz + ação). O alvo falado é
    # guardado para a coerência do 'sim' (v1.9.1).
    stage = _light_confirm_check(
        user_id or "desconhecido", entity_id, on, alvo=alvo,
    )
    if stage == "required":
        return {
            "ok": True,
            "needs_confirmation": True,
            "entity": entity_id,
            "name": name,
            "action": "ligar" if on else "desligar",
            "current": entity.state,
            "hint": (
                f"Confirmar: ligar '{name}'? Responda 'sim' para executar "
                "(confirmação vale por 2 minutos)."
            ),
        }
    # Confirmado: executa o serviço no HA.
    service = "turn_on" if on else "turn_off"
    try:
        client.call_service(domain, service, entity_id=entity_id)
    except Exception as exc:
        return _unavailable(
            "ha_device_control", f"falha ao {service} {entity_id}: {exc}"
        )
    # Lê o estado pós-comando até bater com o pedido (releitura curta).
    # O resultado é o par honesto que a resposta vai dizer: sem
    # confirmação a frase é "não confirmou", nunca "✅ executado".
    after, confirmado = _estado_pos_comando(client, entity_id, on, domain)
    # Consome a confirmação (um uso).
    _LIGHT_CONFIRMATIONS.pop((user_id or "desconhecido", entity_id, bool(on)), None)
    return {
        "ok": True,
        "executed": True,
        "entity": entity_id,
        "name": name,
        "action": "ligar" if on else "desligar",
        "state_after": after,
        "estado_confirmado": confirmado,
    }


def ha_summary() -> dict[str, Any]:
    """Raio-X do lar no HA: clima, luzes, pessoas, bateria do celular e
    rede (roteador). Somente leitura — a visão geral que o dono pede."""
    states = _ha_states()
    if states is None:
        return _unavailable(
            "ha_summary",
            "Home Assistant não configurado ou inacessível",
        )
    weather = next(
        (s for s in states if s.entity_id.startswith("weather.")), None
    )
    people = [
        {"entity": s.entity_id, "state": s.state}
        for s in states if s.entity_id.startswith("person.")
    ]
    batteries = []
    for s in states:
        if s.entity_id.endswith("_battery_level") and s.state not in (
            "unknown", "unavailable"
        ):
            name = (s.attributes or {}).get("friendly_name") or s.entity_id
            batteries.append({"name": name, "level": s.state})
    router: dict[str, Any] = {}
    for s in states:
        if "router" in s.entity_id and "external_ip" in s.entity_id:
            router["external_ip"] = s.state
        if "router" in s.entity_id and "download_speed" in s.entity_id:
            router["download_kib_s"] = s.state
        if "router" in s.entity_id and "upload_speed" in s.entity_id:
            router["upload_kib_s"] = s.state
    lights_out = ha_lights()
    lights_data = lights_out if lights_out.get("ok") else {"total": 0, "on": 0}
    w_attrs = (weather.attributes or {}) if weather else {}
    return {
        "ok": True,
        "total_entities": len(states),
        "weather": {
            "condition": weather.state if weather else None,
            "temperature": w_attrs.get("temperature"),
            "temperature_unit": w_attrs.get("temperature_unit", "°C"),
            "humidity": w_attrs.get("humidity"),
        } if weather else None,
        "lights": {
            "total": lights_data.get("total", 0),
            "on": lights_data.get("on", 0),
        },
        "people": people,
        "batteries": batteries,
        "router": router,
    }


# ---------------------------------------------------------------------------
# Rádio local — stream direto na placa de som (ffplay + pactl)
# ---------------------------------------------------------------------------

_RADIO_PROCESS: Optional[subprocess.Popen] = None
_RADIO_LOCK = threading.Lock()
#: Marca nos filhos ffplay: permite achar players órfãos de um boot anterior
#: (o `start_new_session=True` os desliga do od-core, mas eles continuam
#: tocando — e o singleton em memória some no restart).
_RADIO_CHILD_ENV = "OD_RADIO_CHILD=1"
_RADIO_STREAM_URL = os.environ.get(
    "OD_RADIO_STREAM_URL", "http://127.0.0.1:8600/radio.mp3"
)
_RADIO_SINK = os.environ.get("OD_RADIO_SINK", "@DEFAULT_SINK@")
_RADIO_POWER_ENTITY = os.environ.get(
    "OD_RADIO_POWER_ENTITY", "switch.note_servidor_socket_1"
)

# volume clamp 0–150% (pactl permite >100%)
def _radio_volume_clamp(v: int) -> int:
    return max(0, min(150, v))


def _radio_ffplay_pids(proc_root: str = "/proc") -> list[int]:
    """PIDs de ffplay da rádio vivos no SO, de qualquer instância do od-core.

    O singleton `_RADIO_PROCESS` só conhece o filho DESTE processo: depois de
    um restart ele volta limpo enquanto o ffplay antigo segue tocando — daí
    duas rádios ao mesmo tempo. Aqui a fonte da verdade é o sistema: ffplay
    com a marca `OD_RADIO_CHILD=1` (players nossos) ou tocando um dos streams
    de rádio conhecidos (players antigos, sem marca).
    """
    alvos = {u for u in (_RADIO_STREAM_URL, os.environ.get("OD_RADIO_STREAM_URL", "")) if u}
    pids: list[int] = []
    try:
        entradas = os.listdir(proc_root)
    except OSError:
        return pids
    for entrada in entradas:
        if not entrada.isdigit():
            continue
        pid = int(entrada)
        if pid == os.getpid():
            continue
        try:
            with open(f"{proc_root}/{pid}/cmdline", "rb") as fh:
                partes = [p.decode("utf-8", "replace") for p in fh.read().split(b"\0") if p]
        except OSError:
            continue
        if not partes or os.path.basename(partes[0]) != "ffplay":
            continue
        marcado = False
        try:
            with open(f"{proc_root}/{pid}/environ", "rb") as fh:
                marcado = _RADIO_CHILD_ENV.encode() in fh.read()
        except OSError:
            pass
        if marcado or any(a in partes for a in alvos):
            pids.append(pid)
    return sorted(pids)


def _radio_pid_vivo(pid: int) -> bool:
    """Vivo de verdade: zumbi conta como morto (já não toca nada).

    `os.kill(pid, 0)` continua respondendo enquanto o pai não faz o `wait`
    do filho — sem o teste de estado, um player encerrado aparecia como
    "resistiram" no hint do radio_stop (visto ao vivo em 11/11).
    """
    try:
        with open(f"/proc/{pid}/stat", "rb") as fh:
            campos = fh.read().split(b")")
        if len(campos) > 1 and campos[1].split()[0:1] == [b"Z"]:
            return False
    except OSError:
        pass
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def _radio_terminate(pid: int) -> bool:
    """Termina o ffplay e o grupo dele (o player roda em sessão própria)."""
    for sinal in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(os.getpgid(pid), sinal)
        except Exception:
            try:
                os.kill(pid, sinal)
            except Exception:
                return not _radio_pid_vivo(pid)
        for _ in range(20):
            if not _radio_pid_vivo(pid):
                return True
            time.sleep(0.05)
    return not _radio_pid_vivo(pid)


def radio_play(
    stream_url: str = "",
    volume: int = 70,
    sink: str = "",
    power_entity: str = "",
    auto_power: bool = True,
) -> dict[str, Any]:
    """Inicia a rádio no stream URL (ffplay) na placa de som padrão.

    Args:
        stream_url: URL do stream (padrão: OD_RADIO_STREAM_URL ou http://127.0.0.1:8600/radio.mp3)
        volume: Volume 0–150 (padrão 70)
        sink: Sink PulseAudio (padrão: @DEFAULT_SINK@)
        power_entity: Entity do Home Assistant para ligar/desligar a energia da caixa (padrão: OD_RADIO_POWER_ENTITY ou switch.note_servidor_socket_1)
        auto_power: Se True, liga a energia antes de tocar e desliga ao parar (padrão: True)

    O player usado é ffplay (vem com ffmpeg) — sem interface gráfica,
    saída direta na placa de som via PulseAudio. Volume controlado via pactl.
    """
    global _RADIO_PROCESS

    url = stream_url or _RADIO_STREAM_URL
    sink = sink or _RADIO_SINK
    power_entity = power_entity or _RADIO_POWER_ENTITY
    vol = _radio_volume_clamp(volume)

    with _RADIO_LOCK:
        # Já existe player no ar? Adota em vez de abrir um segundo áudio —
        # cobre o singleton vivo, o órfão de um restart e o duplicado por engano.
        vivos = _radio_ffplay_pids()
        if vivos:
            meu = _RADIO_PROCESS.pid if _RADIO_PROCESS and _RADIO_PROCESS.poll() is None else None
            if meu not in vivos:
                _RADIO_PROCESS = None
                meu = None
            principal = meu if meu else vivos[0]
            duplicatas = [p for p in vivos if p != principal]
            for pid in duplicatas:
                _radio_terminate(pid)
            hint = "já estava tocando"
            if duplicatas:
                hint += f" ({len(duplicatas)} instância(s) duplicada(s) encerrada(s))"
            log.warn("radio_play: player já no ar, sem abrir segundo", pid=principal, duplicatas=len(duplicatas))
            return {
                "ok": True,
                "status": "tocando",
                "stream_url": url,
                "volume": vol,
                "sink": sink,
                "pid": principal,
                "hint": hint,
            }

    # Liga a energia da caixa (se auto_power e entity configurada)
    if auto_power and power_entity:
        with aprovacao_humana_em_curso():
            power_result = ha_device_control(
                entity_id=power_entity,
                on=True,
                user_id="alex",
                alvo="caixa de som",
            )
            if not power_result.get("ok") and not power_result.get("needs_confirmation"):
                return _unavailable("radio_play", f"falha ao ligar energia: {power_result.get('error')}")
            elif power_result.get("needs_confirmation"):
                # Precisa confirmar - tenta confirmar
                power_result = ha_device_control(
                    entity_id=power_entity,
                    on=True,
                    user_id="alex",
                    alvo="caixa de som",
                )
                if not power_result.get("ok"):
                    return _unavailable("radio_play", f"falha ao confirmar energia: {power_result.get('error')}")

    # Seta volume inicial no sink
    _run(["pactl", "set-sink-volume", sink, f"{vol}%"])

    # Inicia ffplay sem vídeo, sem interface, saída PulseAudio
    # -nodisp: sem janela de vídeo
    # -autoexit: sai quando stream acaba
    # -loglevel error: log mínimo
    cmd = [
        "ffplay",
        "-nodisp",
        "-autoexit",
        "-loglevel",
        "error",
        "-af",
        f"volume={vol/100:.2f}",  # volume interno do ffplay também
        url,
    ]
    try:
        _RADIO_PROCESS = subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,  # grupo de processo próprio
            env={**os.environ, "OD_RADIO_CHILD": "1"},
        )
    except FileNotFoundError:
        return _unavailable("radio_play", "ffplay não encontrado (instale ffmpeg)")
    except Exception as exc:
        return _unavailable("radio_play", f"falha ao iniciar ffplay: {exc}")

    return {
        "ok": True,
        "status": "tocando",
        "stream_url": url,
        "volume": vol,
        "sink": sink,
        "pid": _RADIO_PROCESS.pid,
    }


def radio_stop(
    power_entity: str = "",
    auto_power: bool = True,
) -> dict[str, Any]:
    """Para a rádio (mata TODO ffplay da rádio) e opcionalmente desliga a caixa.

    A varredura é no SO, não só no `_RADIO_PROCESS`: players órfãos de um
    restart (ou abertos por outra instância) também são encerrados — senão
    "desligar a rádio" deixa o áudio tocando.
    """
    global _RADIO_PROCESS

    power_entity = power_entity or _RADIO_POWER_ENTITY

    # Desliga a energia da caixa (se auto_power) - faz isso ANTES de verificar o processo
    # para garantir que a energia seja desligada mesmo se a rádio já estava parada
    power_turned_off = False
    if auto_power and power_entity:
        with aprovacao_humana_em_curso():
            power_result = ha_device_control(
                entity_id=power_entity,
                on=False,
                user_id="alex",
                alvo="caixa de som",
            )
        if not power_result.get("ok") and not power_result.get("needs_confirmation"):
            log.warn("radio_stop: falha ao desligar energia", error=power_result.get("error"))
        elif power_result.get("needs_confirmation"):
            with aprovacao_humana_em_curso():
                power_result = ha_device_control(
                    entity_id=power_entity,
                    on=False,
                    user_id="alex",
                    alvo="caixa de som",
                )
            if not power_result.get("ok"):
                log.warn("radio_stop: falha ao confirmar desligar", error=power_result.get("error"))
            else:
                power_turned_off = True
        else:
            power_turned_off = True

    with _RADIO_LOCK:
        pids = _radio_ffplay_pids()
        parados = [pid for pid in pids if _radio_terminate(pid)]
        if _RADIO_PROCESS is not None:
            try:
                _RADIO_PROCESS.wait(timeout=1)
            except Exception:
                pass
        _RADIO_PROCESS = None

    if not pids:
        msg = "já estava parado"
    else:
        msg = "rádio parada"
        if len(parados) != len(pids):
            msg += f" ({len(pids) - len(parados)} player(s) resistiram)"
        if len(pids) > 1:
            msg += f" — {len(pids)} instâncias encerradas"
    if power_turned_off:
        msg += ", energia da caixa desligada"
    return {"ok": True, "status": "parado", "hint": msg, "pids_encerrados": parados}


def radio_volume(volume: int | str, sink: str = "") -> dict[str, Any]:
    """Ajusta volume da rádio (0–150% ou 'up'/'down' para relativo).

    Ajusta no sink PulseAudio (pactl). Se ffplay rodando, o volume interno
    é setado no start; para volume preciso em tempo real, o volume do
    PulseAudio basta.
    """
    global _RADIO_PROCESS

    sink = sink or _RADIO_SINK

    # Obtém volume atual do sink para ajustes relativos
    current_vol = 50  # default
    rc, out, err = _run(["pactl", "get-sink-volume", sink])
    if rc == 0:
        # Output: "Volume: front-left: 32768 /  50% / -18.06 dB, ..."
        import re as _re
        match = _re.search(r"(\d+)%", out)
        if match:
            current_vol = int(match.group(1))

    # Resolve volume alvo
    if isinstance(volume, str):
        if volume == "up":
            target_vol = min(current_vol + 10, 150)
        elif volume == "down":
            target_vol = max(current_vol - 10, 0)
        else:
            target_vol = current_vol
    else:
        target_vol = _radio_volume_clamp(volume)

    # Ajusta no PulseAudio
    rc, out, err = _run(["pactl", "set-sink-volume", sink, f"{target_vol}%"])
    if rc != 0:
        return _unavailable("radio_volume", f"pactl falhou: {err}")

    with _RADIO_LOCK:
        vivos = _radio_ffplay_pids()
        pid = vivos[0] if vivos else None

    return {
        "ok": True,
        "volume": target_vol,
        "sink": sink,
        "pid": pid,
    }


def radio_status() -> dict[str, Any]:
    """Status atual da rádio."""
    global _RADIO_PROCESS

    with _RADIO_LOCK:
        vivos = _radio_ffplay_pids()
        if not vivos:
            _RADIO_PROCESS = None
            return {"ok": True, "status": "parado", "stream_url": _RADIO_STREAM_URL}

        pid = vivos[0]
        # Volume atual do sink — tenta o sink configurado, cai no default se falhar
        vol_atual = ""
        for sink_tentativa in (_RADIO_SINK, "@DEFAULT_SINK@"):
            rc, out, err = _run(["pactl", "get-sink-volume", sink_tentativa])
            if rc == 0 and out.strip():
                vol_atual = out.strip()
                break
        # Se não conseguiu volume, omite a linha "Saída:" no formatador

    resultado = {
        "ok": True,
        "status": "tocando",
        "stream_url": _RADIO_STREAM_URL,
        "pid": pid,
    }
    if vol_atual:
        resultado["volume_sink"] = vol_atual
    if len(vivos) > 1:
        resultado["instancias"] = vivos
        resultado["hint"] = f"{len(vivos)} players da rádio no ar — fale 'desliga a rádio' para encerrar todos"
    return resultado


# ---------------------------------------------------------------------------
# Mapa de Força (referência Projeti) — leitura de escalas/viaturas
#
# Dados extraídos de analise/Projeti/Cod/ para data/refs_todo/Projeti/Cod/
# (Mapa.csv, MapaForca.txt, MapaForcaTudo.txt, Mapa.txt, efetivo.txt)
# Contém dados pessoais de policiais — NÃO PUBLICAR, NÃO ENVIAR PARA LLM.
# Action somente para consulta local via chat do dono.
# ---------------------------------------------------------------------------


def mapa_forca_consulta(
    tipo: str = "resumo",
    filtro: str = "",
    limite: int = 20,
) -> dict[str, Any]:
    """Consulta dados do Mapa de Força (escalas, viaturas, policiais).

    Fontes (data/refs_todo/Projeti/Cod/):
      - Mapa.csv: CSV estruturado (inicio, final, cmd, municipio, setor, sub, local, vtr, escala, mod, re, func, re2, func2)
      - MapaForca.txt: Turnos com tokens [ID] [TPD...] [Policiais] + viatura/tipo/atividade
      - MapaForcaTudo.txt: Todas as viaturas com status (DISPONÍVEL, OP ESPECIAL, RESERVA, etc.)
      - Mapa.txt: Versão tabular simplificada
      - efetivo.txt: Lista de efetivo (posto + matrícula + dv + nome)

    Args:
        tipo: "resumo" | "viaturas" | "policiais" | "escalas" | "disponiveis"
        filtro: Termo de busca (viatura, nome, matrícula, município, status)
        limite: Máximo de resultados

    Dados sensíveis: contém nomes, matrículas, viaturas de policiais.
    NÃO enviar para LLM externo. Usar apenas localmente.
    """
    from pathlib import Path
    import csv
    import re

    base = Path("data/refs_todo/Projeti/Cod")
    if not base.exists():
        return {"ok": False, "error": "dados_nao_disponiveis",
                "message": "Arquivos de referência não encontrados em data/refs_todo/Projeti/Cod/"}

    resultados = []

    try:
        if tipo in ("resumo", "escalas", "viaturas"):
            # Mapa.csv — CSV estruturado
            csv_path = base / "Mapa.csv"
            if csv_path.exists():
                with open(csv_path, encoding="utf-8") as f:
                    reader = csv.DictReader(f)
                    for row in reader:
                        if not filtro or any(filtro.lower() in str(v).lower() for v in row.values()):
                            resultados.append({"fonte": "Mapa.csv", **row})
                            if len(resultados) >= limite:
                                break

        if tipo in ("resumo", "policiais", "viaturas") and len(resultados) < limite:
            # MapaForca.txt — tokens com colchetes
            txt_path = base / "MapaForca.txt"
            if txt_path.exists():
                conteudo = txt_path.read_text(encoding="utf-8")
                # Padrão: [I-XXXXX] [TPD:...] [Posto_Matricula_NOME] [Posto_Matricula_NOME] ...
                for linha in conteudo.splitlines():
                    if not filtro or filtro.lower() in linha.lower():
                        # Extrai viatura (primeiro token antes do primeiro colchete ou código)
                        match_vtr = re.search(r'^(\S+)\s', linha)
                        vtr = match_vtr.group(1) if match_vtr else ""
                        # Extrai IDs entre colchetes
                        ids = re.findall(r'\[([^\]]+)\]', linha)
                        resultados.append({
                            "fonte": "MapaForca.txt",
                            "linha": linha.strip(),
                            "viatura": vtr,
                            "ids": ids,
                        })
                        if len(resultados) >= limite:
                            break

        if tipo in ("resumo", "disponiveis", "viaturas") and len(resultados) < limite:
            # MapaForcaTudo.txt — todas viaturas com status
            txt_path = base / "MapaForcaTudo.txt"
            if txt_path.exists():
                conteudo = txt_path.read_text(encoding="utf-8")
                secao_atual = ""
                for linha in conteudo.splitlines():
                    linha = linha.strip()
                    if not linha:
                        continue
                    # Seção (ex: 608420000)
                    if re.match(r'^\d{9}$', linha):
                        secao_atual = linha
                        continue
                    if not filtro or filtro.lower() in linha.lower():
                        # Extrai viatura (primeiro token)
                        match_vtr = re.match(r'^(\S+)', linha)
                        vtr = match_vtr.group(1) if match_vtr else ""
                        # Extrai status (DISPONÍVEL, OP ESPECIAL, RESERVA, EM ATENDIMENTO, etc.)
                        match_status = re.search(r'^(?:\S+\s+)?(DISPONÍVEL|OP ESPECIAL|RESERVA|EM ATENDIMENTO|SUPERVISÃO|PROC DESCARGA)', linha)
                        status = match_status.group(1) if match_status else ""
                        # Extrai IDs entre colchetes
                        ids = re.findall(r'\[([^\]]+)\]', linha)
                        resultados.append({
                            "fonte": "MapaForcaTudo.txt",
                            "secao": secao_atual,
                            "viatura": vtr,
                            "status": status,
                            "ids": ids,
                            "linha": linha,
                        })
                        if len(resultados) >= limite:
                            break

        if tipo in ("resumo", "policiais") and len(resultados) < limite:
            # efetivo.txt — lista de efetivo
            txt_path = base / "efetivo.txt"
            if txt_path.exists():
                conteudo = txt_path.read_text(encoding="utf-8")
                for linha in conteudo.splitlines():
                    if not filtro or filtro.lower() in linha.lower():
                        resultados.append({"fonte": "efetivo.txt", "linha": linha.strip()})
                        if len(resultados) >= limite:
                            break

    except Exception as exc:
        return {"ok": False, "error": "erro_leitura", "message": str(exc)}

    return {
        "ok": True,
        "tipo": tipo,
        "filtro": filtro,
        "count": len(resultados),
        "resultados": resultados[:limite],
        "aviso": "Dados sensíveis (nomes, matrículas, viaturas de policiais). Não publicar, não enviar para LLM externo.",
    }


# ---------------------------------------------------------------------------
# Google Workspace (Drive/Agenda/Gmail) — SOMENTE LEITURA
# (decisão do dono, 2026-10-02: leitura primeiro; escrita em 2º lote).
# O cliente OAuth é injetado pelo launcher (configure_google_client); sem
# credenciais/token as actions degradam com ok=False e o chat responde que
# o Google não está configurado — NUNCA inventa e-mail/evento/arquivo.
# ---------------------------------------------------------------------------

_GOOGLE_CLIENT: Optional[Any] = None


def configure_google_client(client: Any) -> None:
    """Injeta o GoogleClient do launcher (idempotente)."""
    global _GOOGLE_CLIENT
    _GOOGLE_CLIENT = client


def _google() -> Any:
    return _GOOGLE_CLIENT


def _google_unavailable() -> dict[str, Any]:
    return _unavailable(
        "google", "Google não configurado/autorizado (rode runtime/google_auth.py)"
    )


def _google_error(exc: Exception) -> dict[str, Any]:
    return {"ok": False, "tool": "google", "error": str(exc)}


def google_drive_list(query: str = "", limit: int = 20) -> dict[str, Any]:
    """Lista/busca arquivos do Google Drive (somente leitura)."""
    client = _google()
    if client is None:
        return _google_unavailable()
    try:
        from integrations.google import DriveService

        data = DriveService(client).list_files(query=query, limit=limit)
        return {"ok": True, "tool": "google_drive", **data}
    except Exception as exc:  # noqa: BLE001 — degrada, nunca estoura
        return _google_error(exc)


def google_drive_read(file_id: str, max_bytes: int = 200_000) -> dict[str, Any]:
    """Lê o conteúdo textual de um arquivo do Drive (exporta nativos Google)."""
    client = _google()
    if client is None:
        return _google_unavailable()
    try:
        from integrations.google import DriveService

        data = DriveService(client).read_text(file_id, max_bytes=max_bytes)
        return {"ok": True, "tool": "google_drive", **data}
    except Exception as exc:  # noqa: BLE001
        return _google_error(exc)


def google_calendar_events(
    days: int = 7, limit: int = 10, calendar_id: str = "primary"
) -> dict[str, Any]:
    """Próximos eventos da Google Agenda (somente leitura)."""
    client = _google()
    if client is None:
        return _google_unavailable()
    try:
        from integrations.google import CalendarService

        data = CalendarService(client).list_events(
            calendar_id=calendar_id or "primary", days=days, limit=limit
        )
        return {"ok": True, "tool": "google_calendar", **data}
    except Exception as exc:  # noqa: BLE001
        return _google_error(exc)


def google_gmail_list(query: str = "", limit: int = 10) -> dict[str, Any]:
    """Lista/busca mensagens do Gmail (somente leitura)."""
    client = _google()
    if client is None:
        return _google_unavailable()
    try:
        from integrations.google import GmailService

        data = GmailService(client).list_messages(query=query, limit=limit)
        return {"ok": True, "tool": "google_gmail", **data}
    except Exception as exc:  # noqa: BLE001
        return _google_error(exc)


def google_gmail_read(message_id: str) -> dict[str, Any]:
    """Lê uma mensagem do Gmail (cabeçalhos + corpo textual)."""
    client = _google()
    if client is None:
        return _google_unavailable()
    try:
        from integrations.google import GmailService

        data = GmailService(client).get_message(message_id)
        return {"ok": True, "tool": "google_gmail", **data}
    except Exception as exc:  # noqa: BLE001
        return _google_error(exc)


def google_gmail_labels() -> dict[str, Any]:
    """Lista os rótulos do Gmail (somente leitura)."""
    client = _google()
    if client is None:
        return _google_unavailable()
    try:
        from integrations.google import GmailService

        data = GmailService(client).list_labels()
        return {"ok": True, "tool": "google_gmail", **data}
    except Exception as exc:  # noqa: BLE001
        return _google_error(exc)


# ---------------------------------------------------------------------------
# Google Workspace — ESCRITA (lote 2, 2026-10-03)
#
# Escopo cheio aprovado pelo dono (txt.txt: criar/editar/apagar arquivos,
# criar/apagar compromissos, enviar/apagar e-mail). Mesmas camadas do
# ha_device_control (v1.8.1):
# 1. Permissão: FORA da allowlist do papel user — só admin/dono executa
#    (a negação do Registry vira permissao_negada guiada, sem LLM).
# 2. Alvo específico obrigatório: nada de operação em lote; alvo falado é
#    resolvido (nome → id) ANTES da confirmação, com 0 ou N>1 recusados.
# 3. Confirmação de 2 passos: 1ª menção registra e pede 'sim'; o mesmo
#    user dentro de 120s executa; consumo só após sucesso.
# ---------------------------------------------------------------------------

_WRITE_CONFIRMATIONS: dict[
    tuple[str, str, str], tuple[float, str, dict[str, Any]]
] = {}
_WRITE_CONFIRM_TTL = 120.0


def _write_chave(action: str, params: dict[str, Any]) -> str:
    """Chave estável da intenção: mesmo pedido = mesma chave."""
    import hashlib

    bruto = repr(sorted((k, str(v)) for k, v in params.items()))
    return hashlib.sha1(bruto.encode("utf-8")).hexdigest()[:32]


def _write_confirm_check(
    user_id: str,
    action: str,
    chave: str,
    *,
    alvo: str,
    params: dict[str, Any],
    now: Optional[float] = None,
) -> str:
    """Confirmação de 2 passos da escrita Google (espelho de
    _light_confirm_check): "required" na 1ª menção, "confirmed" quando o
    mesmo user repete dentro do TTL."""
    if _APROVACAO_HUMANA.get():
        return "confirmed"
    stamp = time.time() if now is None else now
    key = (user_id, action, chave)
    pending = _WRITE_CONFIRMATIONS.get(key)
    if pending is not None and (stamp - pending[0]) <= _WRITE_CONFIRM_TTL:
        return "confirmed"
    _WRITE_CONFIRMATIONS[key] = (stamp, alvo, dict(params))
    return "required"


def peek_pending_google_write(
    user_id: str,
) -> Optional[tuple[str, dict[str, Any], str]]:
    """Intenção de escrita Google pendente mais recente do user (TTL).

    Retorna (action, params, alvo) — params é EXATAMENTO o que o 'sim'
    reexecuta (resolução do alvo já embutida); alvo é o texto que o user
    nomeou, para a conferência de coerência (v1.9.1).
    """
    now = time.time()
    best: Optional[tuple[str, dict[str, Any], str]] = None
    best_stamp = -1.0
    for (uid, action, chave), (stamp, alvo, params) in list(
        _WRITE_CONFIRMATIONS.items()
    ):
        if uid != user_id:
            continue
        if (now - stamp) > _WRITE_CONFIRM_TTL:
            _WRITE_CONFIRMATIONS.pop((uid, action, chave), None)
            continue
        if stamp > best_stamp:
            best_stamp = stamp
            best = (action, dict(params), alvo)
    return best


def drop_pending_google_write(user_id: str) -> None:
    """Descarta as intenções de escrita pendentes do user (incoerência)."""
    for key in [k for k in _WRITE_CONFIRMATIONS if k[0] == user_id]:
        _WRITE_CONFIRMATIONS.pop(key, None)


# Pendência de 'quando' do google_calendar_create: o hint 'não entendi
# quando' pede 'hoje'/'amanhã às 15h' e essa resposta NÃO gera intenção —
# sem este estado a frase caía no LLM, que alucinava 'Marquei o
# compromisso…' sem chamar a API (prova real de 08/10, chat ID 700:
# 'Testar Agenda' nunca existiu no Google Calendar).
_CALENDAR_WHEN: dict[str, tuple[float, str]] = {}
_CALENDAR_WHEN_TTL = 300.0


def peek_pending_calendar_when(
    user_id: str, text: str, *, now: Optional[float] = None
) -> Optional[dict[str, Any]]:
    """Completa o create que ficou aguardando 'quando' com a frase atual.

    Devolve params prontos (titulo + quando + alvo) SOMENTE se a frase for
    um 'quando' válido (parse_when) — texto que não é quando NÃO consome a
    pendência (o dono pode digitar outra coisa e voltar); TTL limpa
    sozinho. O orquestrador só consulta quando a frase não casou nenhuma
    intenção, então um pedido novo nunca é sequestrado.
    """
    uid = user_id or "desconhecido"
    pend = _CALENDAR_WHEN.get(uid)
    if pend is None:
        return None
    stamp, titulo = pend
    stamp_now = time.time() if now is None else now
    if (stamp_now - stamp) > _CALENDAR_WHEN_TTL:
        _CALENDAR_WHEN.pop(uid, None)
        return None
    from integrations.google.calendar import parse_when

    if parse_when(text) is None:
        return None
    _CALENDAR_WHEN.pop(uid, None)
    return {"titulo": titulo, "quando": text.strip(), "alvo": titulo}


def drop_pending_calendar_when(user_id: str) -> None:
    """Descarta a pendência de 'quando' do user (limpeza/testes)."""
    _CALENDAR_WHEN.pop(user_id or "desconhecido", None)


def _write_denied() -> dict[str, Any]:
    return {"ok": False, "error": "permissao_negada"}


def google_drive_create(
    name: str = "", content: str = "", user_id: str = "", alvo: str = ""
) -> dict[str, Any]:
    """Cria UM arquivo de texto no Drive (admin + confirmação)."""
    client = _google()
    if client is None:
        return _google_unavailable()
    name = (name or "").strip()
    if not name:
        return {
            "ok": False,
            "error": "alvo_obrigatorio",
            "hint": "diga o nome do arquivo (ex: 'crie o arquivo atas no drive')",
        }
    uid = user_id or "desconhecido"
    action = "google_drive_create"
    params: dict[str, Any] = {"name": name, "content": content or ""}
    chave = _write_chave(action, params)
    stage = _write_confirm_check(uid, action, chave, alvo=alvo or name, params=params)
    if stage == "required":
        resumo = f"criar o arquivo '{name}'"
        if params["content"]:
            resumo += f" com {len(str(params['content']))} caractere(s) de conteúdo"
        return {
            "ok": True,
            "needs_confirmation": True,
            "alvo": name,
            "hint": (
                f"Confirmar: {resumo} no Google Drive? Responda 'sim' para "
                "executar (a confirmação vale por 2 minutos)."
            ),
        }
    try:
        from integrations.google import DriveService

        data = DriveService(client).create_file(name, str(params["content"]))
    except Exception as exc:  # noqa: BLE001
        return _google_error(exc)
    _WRITE_CONFIRMATIONS.pop((uid, action, chave), None)
    return {
        "ok": True,
        "executed": True,
        "alvo": name,
        "file_id": data.get("id", ""),
        "link": data.get("web_view_link", ""),
    }


def google_drive_update(
    name: str = "",
    content: str = "",
    file_id: str = "",
    user_id: str = "",
    alvo: str = "",
) -> dict[str, Any]:
    """Substitui o conteúdo de UM arquivo de texto do Drive."""
    client = _google()
    if client is None:
        return _google_unavailable()
    content = content or ""
    if not content.strip():
        return {
            "ok": False,
            "error": "conteudo_obrigatorio",
            "hint": (
                "diga o novo conteúdo (ex: 'edite o arquivo notas com o "
                "texto: ...')"
            ),
        }
    uid = user_id or "desconhecido"
    action = "google_drive_update"
    alvo_txt = alvo or name
    if not file_id:
        name = (name or "").strip()
        if not name:
            return {
                "ok": False,
                "error": "alvo_obrigatorio",
                "hint": "diga qual arquivo editar (ex: 'edite o arquivo notas ...')",
            }
        try:
            from integrations.google import DriveService

            matches = DriveService(client).find_by_name(name)
        except Exception as exc:  # noqa: BLE001
            return _google_error(exc)
        if not matches:
            return {
                "ok": False,
                "error": "nao_encontrado",
                "hint": f"nenhum arquivo chamado '{name}' no Drive",
            }
        if len(matches) > 1:
            return {
                "ok": False,
                "error": "alvo_ambiguo",
                "hint": (
                    f"{len(matches)} arquivos se chamam '{name}' — renomeie "
                    "um deles ou me diga o id"
                ),
            }
        alvo_txt = alvo or name
        file_id = str(matches[0].get("id") or "")
        mime = str(matches[0].get("mime_type") or "")
        if mime.startswith("application/vnd.google-apps."):
            return {
                "ok": False,
                "error": "nativo_google",
                "hint": (
                    f"'{name}' é um arquivo nativo do Google (Docs/Planilha) — "
                    "não edito o conteúdo dele por aqui; posso criar um arquivo "
                    "de texto novo com esse conteúdo (peça: 'crie o arquivo ...')"
                ),
            }
    params = {"file_id": file_id, "content": content}
    chave = _write_chave(action, params)
    stage = _write_confirm_check(uid, action, chave, alvo=alvo_txt, params=params)
    if stage == "required":
        return {
            "ok": True,
            "needs_confirmation": True,
            "alvo": alvo_txt,
            "hint": (
                f"Confirmar: substituir o conteúdo de '{alvo_txt}' no Drive "
                f"({len(content)} caractere(s))? Responda 'sim' para executar "
                "(a confirmação vale por 2 minutos)."
            ),
        }
    try:
        from integrations.google import DriveService

        data = DriveService(client).update_content(file_id, content)
    except Exception as exc:  # noqa: BLE001
        return _google_error(exc)
    _WRITE_CONFIRMATIONS.pop((uid, action, chave), None)
    return {
        "ok": True,
        "executed": True,
        "alvo": alvo_txt,
        "file_id": file_id,
        "bytes": len(content.encode("utf-8")),
    }


def google_drive_delete(
    name: str = "", file_id: str = "", user_id: str = "", alvo: str = ""
) -> dict[str, Any]:
    """Apaga UM arquivo do Drive (alvo resolvido por nome exato)."""
    client = _google()
    if client is None:
        return _google_unavailable()
    uid = user_id or "desconhecido"
    action = "google_drive_delete"
    alvo_txt = alvo or name
    if not file_id:
        name = (name or "").strip()
        if not name:
            return {
                "ok": False,
                "error": "alvo_obrigatorio",
                "hint": "diga qual arquivo apagar (ex: 'apague o arquivo notas do drive')",
            }
        try:
            from integrations.google import DriveService

            matches = DriveService(client).find_by_name(name)
        except Exception as exc:  # noqa: BLE001
            return _google_error(exc)
        if not matches:
            return {
                "ok": False,
                "error": "nao_encontrado",
                "hint": f"nenhum arquivo chamado '{name}' no Drive — nada foi apagado",
            }
        if len(matches) > 1:
            return {
                "ok": False,
                "error": "alvo_ambiguo",
                "hint": (
                    f"{len(matches)} arquivos se chamam '{name}' — não apago "
                    "em lote; renomeie ou me diga o id"
                ),
            }
        alvo_txt = alvo or name
        file_id = str(matches[0].get("id") or "")
    params = {"file_id": file_id}
    chave = _write_chave(action, params)
    stage = _write_confirm_check(uid, action, chave, alvo=alvo_txt, params=params)
    if stage == "required":
        return {
            "ok": True,
            "needs_confirmation": True,
            "alvo": alvo_txt,
            "hint": (
                f"Confirmar: apagar '{alvo_txt}' do Google Drive (definitivo)? "
                "Responda 'sim' para executar (a confirmação vale por 2 minutos)."
            ),
        }
    try:
        from integrations.google import DriveService

        DriveService(client).delete_file(file_id)
    except Exception as exc:  # noqa: BLE001
        return _google_error(exc)
    _WRITE_CONFIRMATIONS.pop((uid, action, chave), None)
    return {"ok": True, "executed": True, "alvo": alvo_txt, "file_id": file_id}


def google_calendar_create(
    titulo: str = "",
    quando: str = "",
    start: str = "",
    end: str = "",
    user_id: str = "",
    alvo: str = "",
) -> dict[str, Any]:
    """Cria UM compromisso na Agenda (dia inteiro ou com hora)."""
    client = _google()
    if client is None:
        return _google_unavailable()
    titulo = (titulo or "").strip()
    if not titulo:
        return {
            "ok": False,
            "error": "alvo_obrigatorio",
            "hint": "diga o título do compromisso (ex: 'crie o compromisso reunião amanhã às 15h')",
        }
    from core.intents import _quando_legivel

    if not start:
        from integrations.google.calendar import parse_when

        parsed = parse_when(quando or titulo)
        if not parsed:
            # Guarda o título: a próxima frase do dono ('hoje', 'amanhã
            # às 15h') completa ESTA intenção no fastpath (sem LLM).
            _CALENDAR_WHEN[user_id or "desconhecido"] = (time.time(), titulo)
            return {
                "ok": False,
                "error": "quando_obrigatorio",
                "hint": (
                    "não entendi quando — diga 'hoje' ou 'amanhã' (com "
                    "'às 15h' se tiver hora)"
                ),
            }
        start, end = parsed["start"], parsed["end"]
    uid = user_id or "desconhecido"
    action = "google_calendar_create"
    alvo_txt = alvo or titulo
    params = {"titulo": titulo, "start": start, "end": end}
    chave = _write_chave(action, params)
    stage = _write_confirm_check(uid, action, chave, alvo=alvo_txt, params=params)
    if stage == "required":
        quando_txt = _quando_legivel(start)
        return {
            "ok": True,
            "needs_confirmation": True,
            "alvo": alvo_txt,
            "hint": (
                f"Confirmar: criar o compromisso '{titulo}' em {quando_txt} "
                "na sua Agenda? Responda 'sim' para executar (a confirmação "
                "vale por 2 minutos)."
            ),
        }
    try:
        from integrations.google import CalendarService

        data = CalendarService(client).create_event(
            summary=titulo, when={"start": start, "end": end}
        )
    except Exception as exc:  # noqa: BLE001
        return _google_error(exc)
    _WRITE_CONFIRMATIONS.pop((uid, action, chave), None)
    return {
        "ok": True,
        "executed": True,
        "alvo": titulo,
        "start": start,
        "event_id": data.get("id", ""),
        "link": data.get("link", ""),
    }


def google_calendar_delete(
    titulo: str = "", event_id: str = "", user_id: str = "", alvo: str = ""
) -> dict[str, Any]:
    """Apaga UM compromisso da Agenda (título exato nos próximos 60 dias)."""
    client = _google()
    if client is None:
        return _google_unavailable()
    uid = user_id or "desconhecido"
    action = "google_calendar_delete"
    alvo_txt = alvo or titulo
    if not event_id:
        titulo = (titulo or "").strip()
        if not titulo:
            return {
                "ok": False,
                "error": "alvo_obrigatorio",
                "hint": "diga qual compromisso apagar (ex: 'apague o compromisso reunião')",
            }
        try:
            from integrations.google import CalendarService

            matches = CalendarService(client).find_events_by_title(titulo)
        except Exception as exc:  # noqa: BLE001
            return _google_error(exc)
        if not matches:
            return {
                "ok": False,
                "error": "nao_encontrado",
                "hint": f"nenhum compromisso com o título '{titulo}' nos próximos 60 dias",
            }
        if len(matches) > 1:
            return {
                "ok": False,
                "error": "alvo_ambiguo",
                "hint": (
                    f"{len(matches)} compromissos com o título '{titulo}' — "
                    "especifique qual (ex: data)"
                ),
            }
        alvo_txt = alvo or titulo
        event_id = str(matches[0].get("id") or "")
    params = {"event_id": event_id}
    chave = _write_chave(action, params)
    stage = _write_confirm_check(uid, action, chave, alvo=alvo_txt, params=params)
    if stage == "required":
        return {
            "ok": True,
            "needs_confirmation": True,
            "alvo": alvo_txt,
            "hint": (
                f"Confirmar: apagar o compromisso '{alvo_txt}' da sua Agenda? "
                "Responda 'sim' para executar (a confirmação vale por 2 minutos)."
            ),
        }
    try:
        from integrations.google import CalendarService

        CalendarService(client).delete_event(event_id)
    except Exception as exc:  # noqa: BLE001
        return _google_error(exc)
    _WRITE_CONFIRMATIONS.pop((uid, action, chave), None)
    return {"ok": True, "executed": True, "alvo": alvo_txt, "event_id": event_id}


def google_gmail_send(
    para: str = "",
    assunto: str = "",
    corpo: str = "",
    user_id: str = "",
    alvo: str = "",
) -> dict[str, Any]:
    """Envia UM e-mail (admin + confirmação)."""
    import re as _re

    client = _google()
    if client is None:
        return _google_unavailable()
    para = (para or "").strip()
    corpo = corpo or ""
    if not para or not _re.fullmatch(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}", para):
        return {
            "ok": False,
            "error": "destinatario_invalido",
            "hint": (
                "preciso do endereço de e-mail (ex: 'envie um e-mail para "
                "fulano@exemplo.com assunto: oi corpo: tudo bem')"
            ),
        }
    if not corpo.strip():
        return {
            "ok": False,
            "error": "conteudo_obrigatorio",
            "hint": "diga o corpo do e-mail (ex: 'corpo: tudo bem')",
        }
    uid = user_id or "desconhecido"
    action = "google_gmail_send"
    alvo_txt = alvo or para
    params = {"para": para, "assunto": assunto or "", "corpo": corpo}
    chave = _write_chave(action, params)
    stage = _write_confirm_check(uid, action, chave, alvo=alvo_txt, params=params)
    if stage == "required":
        assunto_txt = assunto or "(sem assunto)"
        return {
            "ok": True,
            "needs_confirmation": True,
            "alvo": alvo_txt,
            "hint": (
                f"Confirmar: enviar e-mail para {para} — assunto "
                f"'{assunto_txt}' ({len(corpo)} caractere(s))? Responda 'sim' "
                "para executar (a confirmação vale por 2 minutos)."
            ),
        }
    try:
        from integrations.google import GmailService

        data = GmailService(client).send_message(
            to=para, subject=assunto or "(sem assunto)", body=corpo
        )
    except Exception as exc:  # noqa: BLE001
        return _google_error(exc)
    _WRITE_CONFIRMATIONS.pop((uid, action, chave), None)
    return {
        "ok": True,
        "executed": True,
        "alvo": para,
        "para": para,
        "assunto": assunto or "(sem assunto)",
        "message_id": data.get("id", ""),
    }


def google_gmail_delete(
    termo: str = "", message_id: str = "", user_id: str = "", alvo: str = ""
) -> dict[str, Any]:
    """Move UM e-mail para a lixeira (busca livre → alvo único)."""
    client = _google()
    if client is None:
        return _google_unavailable()
    uid = user_id or "desconhecido"
    action = "google_gmail_delete"
    alvo_txt = alvo or termo
    if not message_id:
        termo = (termo or "").strip()
        if not termo:
            return {
                "ok": False,
                "error": "alvo_obrigatorio",
                "hint": "diga qual e-mail apagar (ex: 'apague o e-mail da ana')",
            }
        try:
            from integrations.google import GmailService

            found = GmailService(client).list_messages(query=termo, limit=5)
        except Exception as exc:  # noqa: BLE001
            return _google_error(exc)
        msgs = found.get("messages") or []
        if not msgs:
            return {
                "ok": False,
                "error": "nao_encontrado",
                "hint": f"nenhum e-mail bate com '{termo}' — nada foi apagado",
            }
        if len(msgs) > 1:
            assuntos = ", ".join(
                f"'{m.get('subject') or '(sem assunto)'}'" for m in msgs[:3]
            )
            return {
                "ok": False,
                "error": "alvo_ambiguo",
                "hint": (
                    f"{len(msgs)} e-mails batem com '{termo}' ({assuntos}) — "
                    "especifique qual apagar"
                ),
            }
        alvo_txt = alvo or termo
        message_id = str(msgs[0].get("id") or "")
    params = {"message_id": message_id}
    chave = _write_chave(action, params)
    stage = _write_confirm_check(uid, action, chave, alvo=alvo_txt, params=params)
    if stage == "required":
        return {
            "ok": True,
            "needs_confirmation": True,
            "alvo": alvo_txt,
            "hint": (
                f"Confirmar: mover o e-mail '{alvo_txt}' para a lixeira do "
                "Gmail? Responda 'sim' para executar (a confirmação vale por "
                "2 minutos)."
            ),
        }
    try:
        from integrations.google import GmailService

        GmailService(client).trash_message(message_id)
    except Exception as exc:  # noqa: BLE001
        return _google_error(exc)
    _WRITE_CONFIRMATIONS.pop((uid, action, chave), None)
    return {"ok": True, "executed": True, "alvo": alvo_txt, "message_id": message_id}


def ip_address() -> dict[str, Any]:
    """Endereços IP do host (best-effort, sem root)."""
    try:
        infos = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
        ips = sorted({info[4][0] for info in infos})
    except OSError:
        ips = []
    # IP de saída padrão (UDP sem enviar pacotes)
    outbound = ""
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect(("8.8.8.8", 80))
        outbound = probe.getsockname()[0]
        probe.close()
    except OSError:
        pass
    return {"ok": True, "addresses": ips, "outbound": outbound}


def listening_ports() -> dict[str, Any]:
    """Portas TCP em escuta (via /proc/net/tcp — stdlib, sem root para as
    do próprio usuário; portas de outros usuários aparecem sem processo)."""
    # Mapeia inode → processo (via /proc/<pid>/fd, best-effort).
    inode_process: dict[str, str] = {}
    try:
        for pid_dir in os.listdir("/proc"):
            if not pid_dir.isdigit():
                continue
            try:
                with open(f"/proc/{pid_dir}/comm", encoding="utf-8") as fh:
                    comm = fh.read().strip()
                fd_dir = f"/proc/{pid_dir}/fd"
                for fd in os.listdir(fd_dir):
                    try:
                        link = os.readlink(os.path.join(fd_dir, fd))
                        if link.startswith("socket:["):
                            inode = link[8:-1]
                            inode_process.setdefault(inode, comm)
                    except OSError:
                        continue
            except (OSError, PermissionError):
                continue
    except OSError:
        pass

    def _parse(path: str) -> list[dict[str, Any]]:
        ports: list[dict[str, Any]] = []
        try:
            with open(path, encoding="utf-8") as fh:
                fh.readline()  # cabeçalho
                for line in fh:
                    cols = line.split()
                    if len(cols) < 4 or cols[3] != "0A":  # 0A = LISTEN
                        continue
                    local = cols[1]
                    port = int(local.split(":")[1], 16)
                    address_hex = local.split(":")[0]
                    if len(address_hex) == 8:  # IPv4
                        raw = bytes.fromhex(address_hex)
                        addr = ".".join(str(b) for b in raw[::-1])
                    else:  # IPv6: 4 DWORDs little-endian (formato do kernel)
                        raw = bytes.fromhex(address_hex)
                        dwords = [
                            int.from_bytes(raw[i:i + 4], "little")
                            for i in range(0, 16, 4)
                        ]
                        groups: list[int] = []
                        for dword in dwords:
                            groups.append((dword >> 16) & 0xFFFF)
                            groups.append(dword & 0xFFFF)
                        value = sum(
                            g << (16 * (7 - i)) for i, g in enumerate(groups)
                        )
                        addr = str(ipaddress.IPv6Address(value))
                    inode = cols[9] if len(cols) > 9 else ""
                    ports.append({
                        "port": port,
                        "addr": addr,
                        "process": inode_process.get(inode, ""),
                    })
        except OSError:
            pass
        return ports

    seen: dict[int, dict[str, Any]] = {}
    for entry in _parse("/proc/net/tcp") + _parse("/proc/net/tcp6"):
        seen[entry["port"]] = entry
    ports = sorted(seen.values(), key=lambda e: e["port"])
    return {"ok": True, "count": len(ports), "ports": ports}


def system_which(command: str) -> dict[str, Any]:
    """Localiza um executável no PATH."""
    found = shutil.which(command)
    return {"ok": True, "command": command, "path": found}


def system_hostname() -> dict[str, Any]:
    """Nome do host."""
    return {"ok": True, "hostname": socket.gethostname()}


def system_env(keys: list[str] | None = None) -> dict[str, Any]:
    """Variáveis de ambiente: valores apenas para `keys`; sem keys, apenas
    os NOMES (evita vazar segredos em respostas genéricas)."""
    names = sorted(os.environ.keys())
    if keys:
        selected = {key: os.environ.get(key) for key in keys}
        return {"ok": True, "count": len(keys), "values": selected}
    return {"ok": True, "count": len(names), "keys": names}


def system_ping(host: str, port: int = 443, timeout: float = 1.0) -> dict[str, Any]:
    """Sonda de conectividade TCP (sem ICMP — não exige root)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(timeout)
    try:
        sock.connect((host, port))
        reachable = True
    except OSError:
        reachable = False
    finally:
        sock.close()
    return {"ok": True, "host": host, "port": port, "reachable": reachable}


def _dir_logs_vigia() -> Path:
    """Diretório dos logs do Vigia: `OD_LOG_DIR` ou `<raiz do projeto>/logs`.

    A raiz é `parents[2]` de `tools/actions/actions.py` (`tools/` é o
    `parents[1]`). O código de 26/10 de manhã trazia `parents[1]` — ou
    seja, `tools/logs`, que **não existe** — e como o od-core roda SEM
    `OD_LOG_DIR` no ambiente, o inventário voltava **vazio em produção**:
    "quantas pessoas estão conectadas" perdia o nome/fabricante de cada
    aparelho (os testes setavam a variável e nunca caiam no fallback).
    Guarda: sonda `inventario_fora_da_raiz` + tests/test_intents.py.
    """
    return Path(
        os.environ.get("OD_LOG_DIR")
        # 26/10 (Vigia das Mensagens): parents[1] é tools/, não a
        # raiz — tools/logs não existe e o od-core roda SEM
        # OD_LOG_DIR, então o inventário voltava vazio em produção
        # (a resposta de rede perdia o nome de cada aparelho).
        or Path(__file__).resolve().parents[2] / "logs"
    )


def _inventario_vigia() -> dict[str, dict[str, Any]]:
    """Inventário do Vigia (MAC canônico -> entrada) — parking lot §5.

    Fonte única: `logs/network_watchdog_estado.json`, o MESMO arquivo que o
    Vigia (`tools/monitor/network_watchdog.py`) grava a cada ciclo, com nome,
    fabricante e estado de cada dispositivo conhecido da rede. `OD_LOG_DIR`
    respeitado — mesmo contrato do Vigia.

    Leitura tolerante e sem depender do processo do Vigia: arquivo ausente,
    ilegível ou corrompido = dicionário vazio e `network_hosts` responde só
    com o ARP, exatamente como sempre (o Vigia é opcional, nunca quebra a
    ação nem o boot).
    """
    log_dir = _dir_logs_vigia()
    try:
        estado = json.loads(
            (log_dir / "network_watchdog_estado.json").read_text(
                encoding="utf-8"
            )
        )
    except (OSError, ValueError):
        return {}
    dispositivos = estado.get("dispositivos") if isinstance(estado, dict) else None
    if not isinstance(dispositivos, dict):
        return {}
    # O ARP do kernel vem em minúsculas; as chaves do Vigia são o MAC
    # canônico (maiúsculo, com dois-pontos) — normalizar os dois lados.
    return {
        str(mac).strip().upper(): entrada
        for mac, entrada in dispositivos.items()
        if isinstance(entrada, dict)
    }


# 26/10 (Vigia das Mensagens): bridges virtuais (docker, veth,
# tailscale…) não são aparelhos de ninguém na rede da casa —
# "quantas pessoas estão conectadas" listava 9 contêineres do
# Docker atrás de br-b7119289ffc4.
_IFACES_VIRTUAIS = ("br-", "docker", "veth", "virbr", "tailscale",
                    "zt", "wg", "tun", "tap")


def network_hosts() -> dict[str, Any]:
    """Hosts da rede local via /proc/net/arp (vizinhança real IP+MAC).

    Leitura 100% stdlib e sem rede ativa — responde "quantos dispositivos /
    pessoas estão conectados na rede" com a tabela ARP do kernel (entradas
    válidas = endereço MAC real). Complementar OD (não existia no NV).

    Parking lot §5 (ideia do dono de 21/10): cada vizinho conhecido pelo
    Vigia ganha o `nome` do inventário (e o `fabricante` do cache OUI quando
    não há nome) — "quem está na rede?" responde "TV Samsung", não só um IP.
    Sem entrada no inventário o host fica intocado (formato original).
    """
    raw = _read_proc("net/arp")
    if not raw:
        return _unavailable("network", "/proc/net/arp indisponível")
    inventario = _inventario_vigia()
    hosts: list[dict[str, Any]] = []
    for line in raw.splitlines()[1:]:  # pula o cabeçalho
        parts = line.split()
        if len(parts) < 6:
            continue
        ip, _hw_type, flags, mac, _mask, iface = parts[:6]
        if mac == "00:00:00:00:00:00":
            continue  # entrada sem vizinho resolvido
        if iface.startswith(_IFACES_VIRTUAIS):
            continue  # bridge/container: não é dispositivo da casa
        host: dict[str, Any] = {
            "ip": ip,
            "mac": mac,
            "interface": iface,
            "state": "reachable" if flags == "0x2" else "stale",
        }
        entrada = inventario.get(mac.strip().upper())
        if entrada:
            nome = str(entrada.get("nome") or "").strip()
            if nome:
                host["nome"] = nome
            fabricante = str(entrada.get("fabricante") or "").strip()
            if fabricante and fabricante.lower() != "desconhecido":
                host["fabricante"] = fabricante
        hosts.append(host)
    hosts.sort(key=lambda h: h["ip"])
    return {"ok": True, "count": len(hosts), "hosts": hosts}


# ---------------------------------------------------------------------------
# Vigia da Rede — RESOLUÇÃO de pendência (ordem do dono, 19/11/2026)
# ---------------------------------------------------------------------------
# O alerta `net:dispositivo-novo` mandava "Responda quando reconhecer (ou
# 'bloqueia o X')" e NÃO existia canal nenhum para isso: sem intent no
# chat, sem rota na API, sem botão no painel. Estas duas actions fecham a
# promessa — o chat e o painel /admin chamam as MESMAS funções, e a
# resolução reemite a linha de estado do log (`reemite_estado`) para o
# aviso sumir na hora em vez de esperar o próximo ciclo do timer.
#
# Papel: `network_conhecer`/`network_bloquear` NÃO estão nas listas de
# leitura dos papéis comuns (user/família) — só o admin (`"*"`) executa,
# e a negação vira resposta honesta via _PAPEL_GATE_ACTIONS.


def resumo_pendentes(pendentes: list[dict]) -> list[dict]:
    """Lista enxuta e NUMERÁVEL — o dono responde o número, nunca o MAC.

    Campos da projeção rica do vigia (`nome`, `ultima_vez`, `conectado`);
    ausentes em linha de estado antiga saem como None e o formatares
    trata como "sem informação" (nunca inventa status).
    """
    return [
        {
            "n": i + 1,
            "mac": p.get("mac"),
            "ip": p.get("ip"),
            "fabricante": p.get("fabricante"),
            "nome": p.get("nome") or "",
            "conectado": p.get("conectado"),
            "ultima_vez": p.get("ultima_vez"),
            "desde": p.get("desde"),
        }
        for i, p in enumerate(pendentes)
    ]


def _alvo_do_vigia(alvo: str) -> dict[str, Any]:
    """Resolve QUAL pendente do Vigia a ação vai tocar.

    Contrato de retorno:
      * ``{"ok": True, "chave": <MAC>}`` → executar reconhecimento de MAC;
      * ``{"ok": True, "tipo": "seguranca", "pendentes_seguranca": [...]}`` → executar ack_seguranca;
      * ``{"ok": True, "sem_pendencias": True, ...}`` → nada a resolver;
      * ``{"ok": False, ...}`` → devolver como está (erro ou listagem).

    ``alvo`` aceita MAC, IP ou o NÚMERO da listagem (regra 14: o dono não
    digita MAC) ou "seguranca" / "ssh" / "eventos" para eventos de segurança.
    Sem ``alvo``: um pendente só = aquele; se só houver eventos de segurança =
    reconhece segurança; vários = listagem numerada para ele escolher —
    **nunca** se escolhe por conta própria.
    """
    from tools.monitor import network_watchdog as vigia

    if not vigia.ESTADO_FILE.exists():
        return _unavailable(
            "network",
            "Vigia da Rede sem inventário (logs/network_watchdog_estado.json "
            "ainda não existe) — não há dispositivo pendente para resolver.",
        )
    estado = vigia.carregar_estado()
    pendentes = [
        p for p in (estado.get("pendentes_novos") or []) if isinstance(p, dict)
    ]
    pendentes_seg = [
        p for p in (estado.get("pendentes_seguranca") or []) if isinstance(p, dict)
    ]
    bruto = str(alvo or "").strip()
    baixo = bruto.lower()

    if baixo in ("seguranca", "segurança", "ssh", "evento", "eventos", "alerta", "alertas"):
        if not pendentes_seg:
            return {
                "ok": True, "sem_pendencias": True, "tipo": "seguranca",
                "mensagem": "Nenhum evento de segurança pendente — nada a reconhecer.",
            }
        return {
            "ok": True, "tipo": "seguranca", "chave": "seguranca",
            "pendentes_seguranca": pendentes_seg,
        }

    if not bruto:
        if not pendentes:
            if pendentes_seg:
                return {
                    "ok": True, "tipo": "seguranca", "chave": "seguranca",
                    "pendentes_seguranca": pendentes_seg,
                }
            return {
                "ok": True, "sem_pendencias": True,
                "mensagem": "Nenhum dispositivo desconhecido nem evento de segurança pendente — "
                            "nada a reconhecer nem a bloquear.",
            }
        if len(pendentes) > 1:
            return {
                "ok": False, "escolher": True,
                "pendentes": resumo_pendentes(pendentes),
                "mensagem": (
                    f"{len(pendentes)} dispositivos desconhecidos pendentes."
                ),
            }
        chave = str(pendentes[0].get("mac") or "")
    elif bruto.isdigit():
        indice = int(bruto)
        if not 1 <= indice <= len(pendentes):
            return {
                "ok": False,
                "error": (f"Não existe pendente nº {indice} — a listagem tem "
                          f"{len(pendentes)}."),
                "pendentes": resumo_pendentes(pendentes),
            }
        chave = str(pendentes[indice - 1].get("mac") or "")
    elif "." in bruto:
        achou = next(
            (p for p in pendentes if str(p.get("ip") or "") == bruto), None
        )
        if achou is None:
            return {
                "ok": False, "error": f"Nenhum pendente com IP {bruto}.",
                "pendentes": resumo_pendentes(pendentes),
            }
        chave = str(achou.get("mac") or "")
    else:
        chave = vigia.normaliza_mac(bruto)
        if chave not in (estado.get("dispositivos") or {}):
            return {
                "ok": False,
                "error": f"MAC {chave} não está no inventário do Vigia.",
                "pendentes": resumo_pendentes(pendentes),
            }
    pendentes_mac = {str(p.get("mac") or "") for p in pendentes}
    if chave not in pendentes_mac:
        return {
            "ok": False,
            "error": f"{chave} não está pendente (já resolvido, ou nunca "
                     f"foi um dispositivo novo).",
            "pendentes": resumo_pendentes(pendentes),
        }
    return {"ok": True, "chave": chave}


def network_conhecer(alvo: str = "", nome: str = "") -> dict[str, Any]:
    """Reconhece um dispositivo ou eventos de segurança e encerra o alerta do Vigia.

    O MESMO caminho do CLI `network_watchdog.py --conhecer MAC [nome]` ou
    `network_watchdog.py --ack-seguranca`:
    se o alvo for "seguranca" (ou vazio quando apenas eventos de segurança estiverem
    pendentes), limpa os eventos de segurança pendentes. Para dispositivo, marca
    `conhecido=True`, guarda o nome (se vier) e tira o MAC de `pendentes_novos`.
    A linha de estado é reemitida na hora — o aviso some imediatamente em vez de
    repetir até o próximo ciclo do timer (5 min).
    """
    alvo_resolvido = _alvo_do_vigia(alvo)
    if not alvo_resolvido.get("ok"):
        return alvo_resolvido
    if alvo_resolvido.get("sem_pendencias"):
        return alvo_resolvido
    from tools.monitor import network_watchdog as vigia

    if alvo_resolvido.get("tipo") == "seguranca":
        n = len(alvo_resolvido.get("pendentes_seguranca") or [])
        vigia.ack_seguranca()
        return {
            "ok": True,
            "reconhecido": True,
            "tipo": "seguranca",
            "quantidade": n,
            "mensagem": (
                f"{n} evento(s) de segurança reconhecido(s) — avisos de "
                f"segurança encerrados."
            ),
        }

    chave = str(alvo_resolvido.get("chave") or "")
    nome_limpo = str(nome or "").strip()[:40]
    vigia.conhecer(chave, nome_limpo)
    return {
        "ok": True, "reconhecido": True, "mac": chave, "nome": nome_limpo,
        "mensagem": (
            f"{chave} reconhecido" + (f" como {nome_limpo}" if nome_limpo
                                      else "")
            + " — avisos de dispositivo desconhecido encerrados."
        ),
    }


def network_bloquear(alvo: str = "") -> dict[str, Any]:
    """OPERADOR: põe o MAC pendente na lista de negação do roteador.

    Modo de operador do Vigia (`network_watchdog.py --bloquear`): abre a UI
    real do roteador (Controlo de Acesso) e devolve o que ele respondeu —
    pode levar até ~2 min. Bloqueio confirmado encerra a pendência (não
    é "reconhecido", é "negado": o registro fica com a nota do bloqueio).

    Exige `ROUTER_ADMIN_PASSWORD` + venv com chromium; sem eles a resposta
    é degradação honesta (nunca finge que bloqueou).
    """
    alvo_resolvido = _alvo_do_vigia(alvo)
    if not alvo_resolvido.get("ok"):
        return alvo_resolvido
    if alvo_resolvido.get("sem_pendencias"):
        return alvo_resolvido
    if alvo_resolvido.get("tipo") == "seguranca":
        return {
            "ok": False,
            "error": "Bloqueio só se aplica a dispositivos da rede (MAC/IP/número), não a eventos de segurança.",
        }
    from tools.monitor import network_watchdog as vigia

    chave = str(alvo_resolvido.get("chave") or "")
    codigo = vigia.bloquear(chave)
    if codigo == 0:
        return {
            "ok": True, "bloqueado": True, "mac": chave,
            "mensagem": (
                f"{chave} adicionado à lista de negação do roteador — "
                f"pendência encerrada."
            ),
        }
    if codigo == 2:
        return _unavailable(
            "network",
            "Bloqueio não executado: sem ROUTER_ADMIN_PASSWORD ou sem o "
            "venv do chromium (camada rica desligada).",
        )
    return {
        "ok": False, "tool": "network",
        "error": f"Bloqueio falhou (exit {codigo}) — confira o painel do "
                 f"roteador antes de repetir.",
    }


def system_user() -> dict[str, Any]:
    """Usuário atual (uid/gid/nome/home)."""
    try:
        info = pwd.getpwuid(os.getuid())
        return {
            "ok": True,
            "name": info.pw_name,
            "uid": info.pw_uid,
            "gid": info.pw_gid,
            "home": info.pw_dir,
            "shell": info.pw_shell,
        }
    except KeyError:
        return {"ok": True, "name": os.environ.get("USER", "?"), "uid": os.getuid()}


def system_groups() -> dict[str, Any]:
    """Grupos do usuário atual."""
    return {"ok": True, "groups": sorted(os.getgroups())}


# ---------------------------------------------------------------------------
# Processos
# ---------------------------------------------------------------------------

def _processes() -> list[dict[str, Any]]:
    """Leitura básica de /proc: pid, comm, estado."""
    result: list[dict[str, Any]] = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        comm = ""
        try:
            comm = (entry / "comm").read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            continue
        state = ""
        try:
            stat_fields = (entry / "stat").read_text(
                encoding="utf-8", errors="replace"
            ).split()
            if len(stat_fields) > 2:
                state = stat_fields[2]
        except OSError:
            pass
        result.append({"pid": pid, "comm": comm, "state": state})
    return result


def process_list() -> dict[str, Any]:
    """Lista processos do sistema."""
    procs = sorted(_processes(), key=lambda p: p["pid"])
    return {"ok": True, "count": len(procs), "processes": procs}


def process_info(pid: int) -> dict[str, Any]:
    """Detalhes de um processo (comm, estado, ppid, cmdline)."""
    proc_dir = Path("/proc") / str(pid)
    if not proc_dir.is_dir():
        return _unavailable("process", f"processo {pid} não encontrado")
    info: dict[str, Any] = {"pid": pid}
    try:
        info["comm"] = (proc_dir / "comm").read_text(
            encoding="utf-8", errors="replace"
        ).strip()
    except OSError:
        pass
    try:
        raw = (proc_dir / "stat").read_text(encoding="utf-8", errors="replace")
        # comm entre parênteses pode conter espaços — fatiar por último ')'
        rest = raw.rsplit(")", 1)[-1].split()
        info["state"] = rest[0] if rest else ""
        info["ppid"] = int(rest[1]) if len(rest) > 1 else None
    except (OSError, ValueError, IndexError):
        pass
    try:
        cmd = (proc_dir / "cmdline").read_bytes().replace(b"\x00", b" ").decode(
            "utf-8", errors="replace"
        )
        info["cmdline"] = cmd.strip()
    except OSError:
        pass
    info["ok"] = True
    return info


def process_kill(pid: int, sig: int = 15) -> dict[str, Any]:
    """Envia um sinal a um processo (protege pid < 2)."""
    if pid < 2:
        raise ValueError("pid < 2 é protegido (nunca encerre init)")
    try:
        os.kill(pid, sig)
    except ProcessLookupError:
        return _unavailable("process", f"processo {pid} não encontrado")
    except PermissionError as exc:
        return _unavailable("process", f"permissão negada: {exc}")
    return {"ok": True, "pid": pid, "signal": sig}


def process_tree(pid: int = 1) -> dict[str, Any]:
    """Árvore de processos a partir de um pid (ppid via /proc)."""
    procs = _processes()
    by_pid = {p["pid"]: p for p in procs}
    # parentes de cada processo (stat -> ppid)
    children: dict[int, list[int]] = {}
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            raw = (entry / "stat").read_text(encoding="utf-8", errors="replace")
            rest = raw.rsplit(")", 1)[-1].split()
            ppid = int(rest[1]) if len(rest) > 1 else 0
            children.setdefault(ppid, []).append(int(entry.name))
        except (OSError, ValueError, IndexError):
            continue

    def build(node: int, depth: int = 0) -> dict[str, Any]:
        leaf: dict[str, Any] = {"pid": node}
        info = by_pid.get(node)
        if info:
            leaf["comm"] = info["comm"]
        kids = sorted(children.get(node, []))
        if kids and depth < 32:
            leaf["children"] = [build(k, depth + 1) for k in kids]
        return leaf

    return {"ok": True, "root": pid, "tree": build(pid)}


# ---------------------------------------------------------------------------
# Docker (via CLI — degrada graciosamente sem binário/daemon)
# ---------------------------------------------------------------------------

def _docker(args: list[str], timeout: float = 15.0) -> dict[str, Any]:
    rc, out, err = _run(["docker", *args], timeout=timeout)
    if rc != 0:
        return _unavailable("docker", (err or out).strip()[:400])
    return {"ok": True, "output": out}


def docker_list() -> dict[str, Any]:
    """Lista contêineres (docker ps -a)."""
    return _docker(["ps", "-a", "--no-trunc"])


def docker_status() -> dict[str, Any]:
    """Status do daemon (docker info resumido)."""
    result = _docker(["info"], timeout=20.0)
    if not result.get("ok"):
        return result
    out = result.get("output", "")
    extract = re.findall(
        r"^(Server Version|Containers|Running|Images):\s*(.+)$",
        out,
        flags=re.MULTILINE,
    )
    result["summary"] = {k.strip(): v.strip() for k, v in extract}
    return result


def docker_logs(container: str, lines: int = 100) -> dict[str, Any]:
    """Últimas linhas de log de um contêiner."""
    if lines <= 0:
        raise ValueError("lines deve ser > 0")
    return _docker(["logs", "--tail", str(lines), container])


def docker_stats() -> dict[str, Any]:
    """Métricas ao vivo (docker stats --no-stream)."""
    return _docker(
        ["stats", "--no-stream", "--format", "{{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}"]
    )


# ---------------------------------------------------------------------------
# Docker Compose — Ferramentas Nômade (Project NOMAD absorvido)
# ---------------------------------------------------------------------------

NOMAD_COMPOSE_FILE = "/home/alex/OmegaDrakon/docker/tools-compose.yaml"
NOMAD_TOOLS_DIR = "/home/alex/omegadrakon-tools"

_NOMAD_SERVICES = (
    "kiwix",
    "cyberchef",
    "it-tools",
    "flatnotes",
    "stirling-pdf",
    "filebrowser",
    "calibre-web",
    "vaultwarden",
)

_NOMAD_PORTS = {
    "kiwix": 8090,
    "cyberchef": 8100,
    "it-tools": 8430,
    "flatnotes": 8200,
    "stirling-pdf": 8400,
    "filebrowser": 8410,
    "calibre-web": 8420,
    "vaultwarden": 8480,
}


def _compose(args: list[str], timeout: float = 60.0) -> dict[str, Any]:
    """Executa docker compose com o arquivo das ferramentas Nômade."""
    base = ["docker", "compose", "-f", NOMAD_COMPOSE_FILE]
    rc, out, err = _run(base + args, timeout=timeout)
    if rc != 0:
        return _unavailable("docker_compose", (err or out).strip()[:500])
    return {"ok": True, "output": out}


def nomad_tools_up() -> dict[str, Any]:
    """Sobe todos os containers das ferramentas Nômade (docker compose up -d)."""
    return _compose(["up", "-d"], timeout=120.0)


def nomad_tools_down() -> dict[str, Any]:
    """Derruba todos os containers das ferramentas Nômade (docker compose down)."""
    return _compose(["down"], timeout=60.0)


def nomad_tools_status() -> dict[str, Any]:
    """Status dos containers Nômade (docker compose ps)."""
    return _compose(["ps", "--format", "json"])


def nomad_tools_logs(service: str = "", lines: int = 100) -> dict[str, Any]:
    """Logs de um serviço Nômade (docker compose logs)."""
    if lines <= 0:
        raise ValueError("lines deve ser > 0")
    args = ["logs", "--tail", str(lines)]
    if service:
        if service not in _NOMAD_SERVICES:
            return {"ok": False, "error": "servico_invalido", "message": f"Serviço '{service}' não é uma ferramenta Nômade conhecida. Opções: {', '.join(_NOMAD_SERVICES)}"}
        args.append(service)
    return _compose(args, timeout=30.0)


def nomad_tools_restart(service: str) -> dict[str, Any]:
    """Reinicia um serviço Nômade específico."""
    if service not in _NOMAD_SERVICES:
        return {"ok": False, "error": "servico_invalido", "message": f"Serviço '{service}' não é uma ferramenta Nômade conhecida. Opções: {', '.join(_NOMAD_SERVICES)}"}
    return _compose(["restart", service], timeout=60.0)


def nomad_tools_tailscale_serve(service: str = "", action: str = "up") -> dict[str, Any]:
    """Gerencia tailscale serve para ferramentas Nômade.

    action: "up" (publica), "down" (remove), "status" (lista)
    service: nome do serviço (se vazio, aplica a todos quando action=up/down)
    """
    if service and service not in _NOMAD_SERVICES:
        return {"ok": False, "error": "servico_invalido", "message": f"Serviço '{service}' não é uma ferramenta Nômade conhecida."}

    if action == "status":
        rc, out, err = _run(["tailscale", "serve", "status"])
        if rc != 0:
            return _unavailable("tailscale", (err or out).strip()[:400])
        return {"ok": True, "output": out}

    targets = [service] if service else list(_NOMAD_SERVICES)
    results = []
    for svc in targets:
        port = _NOMAD_PORTS[svc]
        if action == "up":
            # tailscale serve --bg http://127.0.0.1:<port>
            rc, out, err = _run(["tailscale", "serve", "--bg", f"http://127.0.0.1:{port}"])
        elif action == "down":
            # tailscale serve --bg off http://127.0.0.1:<port>
            rc, out, err = _run(["tailscale", "serve", "--bg", "off", f"http://127.0.0.1:{port}"])
        else:
            return {"ok": False, "error": "acao_invalida", "message": "action deve ser 'up', 'down' ou 'status'"}
        results.append({"service": svc, "port": port, "ok": rc == 0, "output": out if rc == 0 else err})

    return {"ok": True, "action": action, "results": results}


def nomad_wikipedia_zim_download(url: str = "", dest: str = "") -> dict[str, Any]:
    """Baixa o arquivo ZIM da Wikipédia para o Kiwix.

    url: URL do arquivo .zim (se vazio, tenta URL padrão do Kiwix)
    dest: caminho de destino (se vazio, usa /home/alex/omegadrakon-tools/zim/wikipedia.zim)
    """
    import os

    if not dest:
        dest = os.path.join(NOMAD_TOOLS_DIR, "zim", "wikipedia.zim")
    os.makedirs(os.path.dirname(dest), exist_ok=True)

    if not url:
        # URLs conhecidas do Kiwix (podem mudar — owner deve verificar no mirror)
        url = "https://download.kiwix.org/zim/wikipedia/wikipedia_en_all_mini.zim"

    rc, out, err = _run(["wget", "-c", "-O", dest, url], timeout=3600.0)
    if rc != 0:
        return {"ok": False, "error": "download_falhou", "message": (err or out).strip()[:500]}
    size = os.path.getsize(dest) if os.path.exists(dest) else 0
    return {"ok": True, "dest": dest, "size_bytes": size, "size_gb": round(size / (1024**3), 2)}


def _vw_hkdf_expand(prk: bytes, info: bytes, length: int) -> bytes:
    """HKDF-Expand (RFC 5869 §2.2) com HMAC-SHA256 — mesmo que o jslib `stretchKey`."""
    out = b""
    block = b""
    counter = 1
    while len(out) < length:
        block = hmac.new(prk, block + info + bytes([counter]), hashlib.sha256).digest()
        out += block
        counter += 1
    return out[:length]


def _vw_encstring(plain: bytes, enc_key: bytes, mac_key: bytes) -> str:
    """AES-256-CBC + HMAC-SHA256 no formato EncString tipo `2.iv|data|mac`.

    Preenchimento PKCS7; MAC cobre iv||ct (AesCbc256_HmacSha256_B64 do Bitwarden).
    """
    from cryptography.hazmat.primitives import padding as sym_padding
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    iv = os.urandom(16)
    padder = sym_padding.PKCS7(128).padder()
    padded = padder.update(plain) + padder.finalize()
    encryptor = Cipher(algorithms.AES(enc_key), modes.CBC(iv)).encryptor()
    ct = encryptor.update(padded) + encryptor.finalize()
    mac = hmac.new(mac_key, iv + ct, hashlib.sha256).digest()
    return "2." + "|".join(
        base64.b64encode(part).decode("ascii") for part in (iv, ct, mac)
    )


def _vw_decstring(encstr: str, enc_key: bytes, mac_key: bytes) -> bytes:
    """Decifra EncString tipo 2 (autentica MAC e remove PKCS7) — usado nos testes."""
    from cryptography.hazmat.primitives import padding as sym_padding
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    version, body = encstr.split(".", 1)
    if version != "2" or body.count("|") != 2:
        raise ValueError("EncString tipo 2 malformado")
    iv_b64, ct_b64, mac_b64 = body.split("|")
    iv, ct, mac = (base64.b64decode(p) for p in (iv_b64, ct_b64, mac_b64))
    if not hmac.compare_digest(hmac.new(mac_key, iv + ct, hashlib.sha256).digest(), mac):
        raise ValueError("MAC inválido")
    decryptor = Cipher(algorithms.AES(enc_key), modes.CBC(iv)).decryptor()
    padded = decryptor.update(ct) + decryptor.finalize()
    unpadder = sym_padding.PKCS7(128).unpadder()
    return unpadder.update(padded) + unpadder.finalize()


_VW_KDF_ITER = 600_000  # PBKDF2-SHA256 (KdfType 0) — padrão Bitwarden


def _vw_register_payload(admin_email: str, admin_password: str, name: str = "Admin") -> dict[str, Any]:
    """Gera o payload `RegisterData` oficial para POST /identity/accounts/register.

    Crypto idêntica aos clientes Bitwarden oficiais (jslib/SDK):
      material    = PBKDF2-SHA256(senha, email, 600000, 32B)
      authHash    = PBKDF2-SHA256(material, senha, 1, 32B)  -> masterPasswordHash
      enc/mac     = HKDF-Expand(material, "enc"/"mac", 32B)  -> embrulho da user key
      userKey     = 64B aleatórios (AES-256-CBC + HMAC-SHA256)
      RSA-2048    = PKCS8 embrulhado com a user key; pública SPKI em base64

    Formato e chaves verificados em 2026-10-15 contra o SDK oficial
    (@bitwarden/sdk-internal) e E2E com CLI bw 2026.8.0 + servidor 1.36.0.
    """
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    email = admin_email.strip().lower()
    pwd = admin_password.encode("utf-8")
    material = hashlib.pbkdf2_hmac(
        "sha256", pwd, email.encode("utf-8"), _VW_KDF_ITER, dklen=32
    )
    auth_hash = base64.b64encode(
        hashlib.pbkdf2_hmac("sha256", material, pwd, 1, dklen=32)
    ).decode("ascii")
    enc_key = _vw_hkdf_expand(material, b"enc", 32)
    mac_key = _vw_hkdf_expand(material, b"mac", 32)
    user_key = os.urandom(64)
    wrapped_key = _vw_encstring(user_key, enc_key, mac_key)

    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pkcs8 = priv.private_bytes(
        serialization.Encoding.DER,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    spki = priv.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    wrapped_priv = _vw_encstring(pkcs8, user_key[:32], user_key[32:])

    return {
        "email": email,
        "name": name,
        "kdf": 0,  # UserKdfType::Pbkdf2
        "kdfIterations": _VW_KDF_ITER,
        "key": wrapped_key,
        "keys": {
            "encryptedPrivateKey": wrapped_priv,
            "publicKey": base64.b64encode(spki).decode("ascii"),
        },
        "masterPasswordHash": auth_hash,
    }


def nomad_vaultwarden_setup(admin_email: str = "", admin_password: str = "", disable_signups: bool = True) -> dict[str, Any]:
    """Configura o Vaultwarden: cria conta admin e/ou fecha signups de verdade.

    - Criação de conta: POST /identity/accounts/register com payload RegisterData
      completo (rota e crypto corrigidas em 2026-10-15; a rota antiga
      /api/accounts/register devolvia 404).
    - Fechamento de signups: edita SIGNUPS_ALLOWED=false no compose, recria o
      container e confere a env aplicada — sem sucesso falso.
    Requer container de pé (execute nomad_tools_up primeiro).
    """
    import json
    import urllib.error
    import urllib.request

    # 1) container de pé
    status = nomad_tools_status()
    if not status.get("ok"):
        return status
    running = any(
        "vaultwarden" in line and "running" in line.lower()
        for line in status.get("output", "").splitlines()
    )
    if not running:
        return {"ok": False, "error": "container_nao_rodando", "message": "Container vaultwarden não está rodando. Execute nomad_tools_up primeiro."}

    result: dict[str, Any] = {"ok": True}

    # 2) cria conta (se credenciais fornecidas)
    if admin_email and admin_password:
        try:
            payload = _vw_register_payload(admin_email, admin_password)
        except ImportError as exc:
            return {"ok": False, "error": "crypto_indisponivel", "message": f"Dependência 'cryptography' indisponível: {exc}"}
        except Exception as exc:
            return {"ok": False, "error": "gerar_payload_falhou", "message": str(exc)}
        try:
            req = urllib.request.Request(
                "http://127.0.0.1:8480/identity/accounts/register",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=10.0) as resp:
                resp_data = json.loads(resp.read().decode("utf-8") or "{}")
            result["conta"] = {
                "email": payload["email"],
                "criada": True,
                "object": resp_data.get("object", "register"),
            }
        except urllib.error.HTTPError as exc:
            body = ""
            try:
                body = exc.read().decode("utf-8", "replace")[:300]
            except Exception:
                pass
            return {
                "ok": False,
                "error": "registro_recusado",
                "http_status": exc.code,
                "message": f"Registro recusado pelo Vaultwarden (HTTP {exc.code}): signups fechados ou conta já existe. {body}",
            }
        except Exception as exc:
            return {"ok": False, "error": "criar_conta_falhou", "message": str(exc)}

    # 3) fecha signups de verdade (compose + recriação + confere env)
    if disable_signups:

        def _falha_signups(error: str, message: str) -> dict[str, Any]:
            out: dict[str, Any] = {"ok": False, "error": error, "message": message, "etapa": "fechar_signups"}
            if result.get("conta"):
                out["conta"] = result["conta"]
            return out

        try:
            texto = Path(NOMAD_COMPOSE_FILE).read_text(encoding="utf-8")
        except OSError as exc:
            return _falha_signups("ler_compose_falhou", str(exc))
        alterado = "- SIGNUPS_ALLOWED=true" in texto
        if alterado:
            try:
                Path(NOMAD_COMPOSE_FILE).write_text(
                    texto.replace("- SIGNUPS_ALLOWED=true", "- SIGNUPS_ALLOWED=false"),
                    encoding="utf-8",
                )
            except OSError as exc:
                return _falha_signups("editar_compose_falhou", str(exc))
        up = _compose(["up", "-d", "vaultwarden"], timeout=90.0)
        if not up.get("ok"):
            return _falha_signups("recriar_container_falhou", str(up.get("error") or up.get("message") or up))
        rc, out, _err = _run(
            ["docker", "inspect", "-f", "{{range .Config.Env}}{{println .}}{{end}}", "od-vaultwarden"],
            timeout=15.0,
        )
        if not (rc == 0 and "SIGNUPS_ALLOWED=false" in out):
            return _falha_signups("signups_nao_fecharam", "Container não aplicou SIGNUPS_ALLOWED=false (env ausente).")
        result["signups"] = {
            "compose_atualizado": alterado,
            "signups_allowed": False,
            "container_env": True,
        }

    # mensagem final (sem sucesso falso: só afirma o que foi verificado)
    partes: list[str] = []
    if result.get("conta"):
        partes.append(f"Conta {result['conta']['email']} criada em /identity/accounts/register.")
    if result.get("signups"):
        partes.append("Signups fechados (SIGNUPS_ALLOWED=false, container recriado e env verificada).")
    if not partes:
        partes.append("Vaultwarden pronto. Acesse via tailscale serve https://127.0.0.1:8480")
    result["message"] = " ".join(partes)
    return result


# ---------------------------------------------------------------------------
# Vaultwarden — cofre do SISTEMA (1ª interligação das ferramentas, 17/10)
# ---------------------------------------------------------------------------

def _vault_op(op: Any) -> dict[str, Any]:
    """Roda uma operação no cofre com erro honesto e tipado.

    Cliente LAZY (integrations/vault.py): cofre fora do ar ou não
    configurado degrada ESTA ação — nunca o boot do od-core. A conta é a
    de SERVIÇO (OD_VAULT_EMAIL); a do dono não é usada aqui.
    """
    from integrations.vault import VaultError, client_padrao

    cliente = client_padrao()
    if cliente is None:
        return {
            "ok": False,
            "error": "vault_nao_configurado",
            "message": "Cofre não configurado: defina OD_VAULT_SERVER, "
            "OD_VAULT_EMAIL, OD_VAULT_MASTER (e OD_BW_BIN) no .env.",
        }
    try:
        return {"ok": True, **op(cliente)}
    except VaultError as exc:
        return {"ok": False, "error": exc.codigo, "message": exc.mensagem}


def vault_status() -> dict[str, Any]:
    """Estado do cofre: sessão do bw (unauthenticated/locked/unlocked) + rede."""
    return _vault_op(lambda c: c.status())


def vault_list() -> dict[str, Any]:
    """Títulos dos itens do cofre — NUNCA valores (segredo é só em vault_get)."""
    def _op(c: Any) -> dict[str, Any]:
        itens = c.listar()
        return {"total": len(itens), "itens": itens}

    return _vault_op(_op)


def vault_get(name: str) -> dict[str, Any]:
    """Lê um segredo do cofre pelo nome (case-insensitive)."""
    return _vault_op(lambda c: {"item": c.obter(name)})


def vault_set(
    name: str,
    password: str,
    username: str = "",
    note: str = "",
) -> dict[str, Any]:
    """Cria (ou atualiza, se o nome já existe) um item no cofre."""
    return _vault_op(
        lambda c: c.guardar(name, password, username=username, nota=note)
    )


# ---------------------------------------------------------------------------
# Stirling PDF — pipeline de documentos (2ª interligação, 17/10)
# ---------------------------------------------------------------------------

def _stirling_op(op: Any) -> dict[str, Any]:
    """Roda uma operação no Stirling PDF com erro honesto e tipado.

    Cliente LAZY (integrations/stirling.py): a ferramenta fora do ar
    degrada ESTA ação — nunca o boot do od-core. API local sem login
    (127.0.0.1:8400), operações síncronas; a saída só é gravada depois
    da validação de mágica do arquivo.
    """
    from integrations.stirling import StirlingError, client_padrao

    try:
        cliente = client_padrao()
        return {"ok": True, **op(cliente)}
    except StirlingError as exc:
        return {"ok": False, "error": exc.codigo, "message": exc.mensagem}


def stirling_status() -> dict[str, Any]:
    """Estado do Stirling PDF: versão + status da API local."""
    return _stirling_op(lambda c: c.status())


def stirling_merge(
    arquivos: str,
    saida: str,
    substituir: bool = False,
) -> dict[str, Any]:
    """Junta 2+ PDFs (caminhos separados por vírgula) em um arquivo só."""
    lista = [p.strip() for p in str(arquivos or "").split(",") if p.strip()]
    return _stirling_op(lambda c: c.merge(lista, saida, substituir=substituir))


def stirling_split(
    arquivo: str,
    saida: str,
    cortes: str = "all",
    substituir: bool = False,
) -> dict[str, Any]:
    """Corta um PDF nos pontos de corte (ex.: "2", "2,5", "5-9", "all")."""
    return _stirling_op(
        lambda c: c.split(arquivo, cortes, saida, substituir=substituir)
    )


def stirling_compress(
    arquivo: str,
    saida: str,
    nivel: int = 4,
    alvo: str = "25KB",
    cinza: bool = False,
    substituir: bool = False,
) -> dict[str, Any]:
    """Comprime um PDF (nivel 1–9, alvo tipo "25KB"; cinza converte p/ P&B)."""
    return _stirling_op(
        lambda c: c.compress(
            arquivo, saida, nivel=nivel, alvo=alvo, cinza=cinza,
            substituir=substituir,
        )
    )


def _kiwix_op(op: Any) -> dict[str, Any]:
    """Roda uma operação no Kiwix Serve com erro honesto e tipado.

    Cliente LAZY (integrations/kiwix.py): a ferramenta fora do ar
    degrada ESTA ação — nunca o boot do od-core. Acervo offline em
    127.0.0.1:8090 (Wikipédia en_all_mini, 12,5 GB), somente LEITURA
    (ZIM montado :ro) — busca vazia é resposta honesta, não erro.
    """
    from integrations.kiwix import KiwixError, client_padrao

    try:
        cliente = client_padrao()
        return {"ok": True, **op(cliente)}
    except KiwixError as exc:
        return {"ok": False, "error": exc.codigo, "message": exc.mensagem}


def kiwix_status() -> dict[str, Any]:
    """Acervos carregados no Kiwix (nome, idioma, nº de artigos)."""
    return _kiwix_op(lambda c: c.status())


def kiwix_busca(pattern: str, quantidade: int = 5) -> dict[str, Any]:
    """Busca na Wikipédia OFFLINE (título, caminho, trecho, palavras)."""
    return _kiwix_op(lambda c: c.buscar(pattern, quantidade))


def kiwix_leitura(caminho: str, max_chars: int = 8000) -> dict[str, Any]:
    """Lê um artigo offline pelo caminho (devolve texto limpo + truncado)."""
    return _kiwix_op(lambda c: c.ler(caminho, max_chars=max_chars))


def _homebox_op(op: Any) -> dict[str, Any]:
    """Roda uma operação no Homebox com erro honesto e tipado.

    Cliente LAZY (integrations/homebox.py): a ferramenta fora do ar
    degrada ESTA ação — nunca o boot do od-core. Inventário do dono em
    127.0.0.1:8470 (API key estática via Bearer); uso definido pelo dono
    em 17/10: cadastrar ferramentas/peças e responder o que ele tem e o
    que falta para uma montagem. NENHUMA ação apaga — só lê e cadastra.
    """
    from integrations.homebox import HomeboxError, client_padrao

    try:
        cliente = client_padrao()
        return {"ok": True, **op(cliente)}
    except HomeboxError as exc:
        return {"ok": False, "error": exc.codigo, "message": exc.mensagem}


def homebox_status() -> dict[str, Any]:
    """Inventário: versão + totais (itens, locais, tags, preço)."""
    return _homebox_op(lambda c: c.status())


def homebox_busca(query: str, quantidade: int = 10) -> dict[str, Any]:
    """Busca peças no inventário (texto livre: nome, tipo, descrição)."""
    return _homebox_op(lambda c: c.buscar(query, quantidade))


def homebox_listar(quantidade: int = 25, tags: str = "") -> dict[str, Any]:
    """Lista o inventário (opcional: filtro por tags, "a, b")."""
    return _homebox_op(lambda c: c.listar(quantidade, tags))


def homebox_detalhar(id: str) -> dict[str, Any]:
    """Detalha UMA peça (quantidade, notas, compra, garantia, série)."""
    return _homebox_op(lambda c: c.detalhar(id))


def homebox_locais() -> dict[str, Any]:
    """Locais do inventário (id + nome), para organizar a parte física."""
    return _homebox_op(lambda c: {"total": len(c.locais()), "locais": c.locais()})


def homebox_criar(
    nome: str,
    quantidade: int = 1,
    tipo: str = "",
    descricao: str = "",
    notas: str = "",
    tags: str = "",
    preco: Optional[float] = None,
    local: str = "",
    fabricante: str = "",
    modelo: str = "",
    serie: str = "",
    criar_tipo: bool = True,
    criar_tag: bool = True,
    criar_local: bool = True,
    campos: str = "",
    foto_token: str = "",
    user_id: str = "",
) -> dict[str, Any]:
    """Cadastra UMA peça (tipo/tag/local inexistentes são criados e DECLARADOS).

    `campos` preenche a ficha técnica da peça: `"Tomadas=8; Monitorável=nao"`.

    `foto_token` (fluxo foto → identificar → cadastrar, pendência nº 4 de
    08/12): token de `data/homebox_fotos` devolvido por
    `POST /homebox/identifica`. Com token, DUAS coisas mudam:
      1. **confirmação de 2 passos** (espelho do Google Drive:
         `_write_confirm_check`) — a 1ª chamada devolve `needs_confirmation`
         com o resumo para o dono aprovar; a repetição idêntica em 120 s
         executa. A ação é escrita no inventário do dono: sem foto segue
         1 passo (comportamento antigo intocado), com foto NUNCA grava
         na primeira chamada;
      2. após criar, a foto é **anexada** à entidade
         (`HomeboxClient.anexar_arquivo`) e o token é consumido. Foto
         vencida/expirada é recusada ANTES de criar nada (nada de peça
         sem foto nem foto órfã).
    """
    from integrations.homebox import campos_de_texto
    from core.vision_peca import FOTO_MIME_EXT, apagar_foto, carregar_foto

    uid = user_id or "desconhecido"
    chave = ""
    foto: Optional[tuple[bytes, str]] = None
    if foto_token:
        # Passo 0: a foto precisa existir AGORA — recusar antes de pedir
        # confirmação evita "sim" que cadastro peça sem a foto prometida.
        foto = carregar_foto(foto_token)
        if foto is None:
            return {
                "ok": False,
                "error": "foto_ausente",
                "message": (
                    "foto_token ausente ou expirado (1 h) — tire a foto de "
                    "novo e tente cadastrar outra vez."
                ),
            }
        # Chave só com params de negócio (espelho Google: user_id/alvo ficam
        # de fora para o 'sim' reexecutar com os extras sem mudar a chave).
        params_chave: dict[str, Any] = {
            "nome": nome, "quantidade": int(quantidade or 0), "tipo": tipo,
            "local": local, "fabricante": fabricante, "modelo": modelo,
            "foto_token": foto_token,
        }
        chave = _write_chave("homebox_criar", params_chave)
        stage = _write_confirm_check(
            uid, "homebox_criar", chave, alvo=nome, params=dict(params_chave)
        )
        if stage == "required":
            marca = f" ({fabricante})" if fabricante else ""
            return {
                "ok": True,
                "needs_confirmation": True,
                "alvo": nome,
                "hint": (
                    f"Confirmar: cadastrar '{nome}'{marca} no inventário COM "
                    "a foto identificada? Responda 'sim' para gravar "
                    "(a confirmação vale por 2 minutos)."
                ),
            }

    def _cria(c: Any) -> dict[str, Any]:
        r = c.criar(
            nome, quantidade=quantidade, tipo=tipo, descricao=descricao,
            notas=notas, tags=tags, preco=preco, local=local,
            fabricante=fabricante, modelo=modelo, serie=serie,
            criar_tipo=criar_tipo, criar_tag=criar_tag, criar_local=criar_local,
            campos=campos_de_texto(campos) if campos else None,
        )
        if foto is not None:
            raw, ext = foto
            mime = next(
                (k for k, v in FOTO_MIME_EXT.items() if v == ext), "image/jpeg"
            )
            try:
                res_anexo = c.anexar_arquivo(
                    r.get("id", ""), f"{nome}{ext}", raw, mime=mime, primario=True
                )
                # anexar_arquivo CONFIRMA o vínculo na resposta (o 201 do
                # Homebox mente — medido 10/12); sem prova, honestidade.
                r["foto_anexada"] = bool(res_anexo.get("anexado"))
                if not r["foto_anexada"]:
                    r["foto_erro"] = str(
                        res_anexo.get("motivo") or "anexo_nao_confirmado"
                    )
            except Exception as exc:  # noqa: BLE001 — peça criada é fato;
                # a foto falhada vira campo honesto, não erro do cadastro.
                r["foto_anexada"] = False
                r["foto_erro"] = getattr(exc, "codigo", str(exc))
        return r

    resultado = _homebox_op(_cria)
    if foto_token and resultado.get("ok"):
        # Consumo só após sucesso (mesma régua do Google): foto baixada e
        # pendência de confirmação encerrada.
        _WRITE_CONFIRMATIONS.pop((uid, "homebox_criar", chave), None)
        apagar_foto(foto_token)
    return resultado


def homebox_atualizar(
    id: str,
    quantidade: Optional[int] = None,
    notas: Optional[str] = None,
    descricao: Optional[str] = None,
    preco: Optional[float] = None,
    local: Optional[str] = None,
    fabricante: Optional[str] = None,
    modelo: Optional[str] = None,
    serie: Optional[str] = None,
    campos: Optional[str] = None,
) -> dict[str, Any]:
    """Atualiza UMA peça (ex.: gastou resistores → nova quantidade).

    `campos` MESCLA na ficha técnica: `"Tomadas=3; Porta=nenhuma"` (texto
    vazio remove o campo). Editar notas/local não apaga os campos.
    """
    from integrations.homebox import campos_de_texto

    return _homebox_op(
        lambda c: c.atualizar(
            id, quantidade=quantidade, notas=notas, descricao=descricao,
            preco=preco, local=local, fabricante=fabricante, modelo=modelo,
            serie=serie,
            campos=campos_de_texto(campos) if campos else None,
        )
    )


def colapso(acao: str = "status") -> dict[str, Any]:
    """Modo colapso: status, ligar (só IA local) ou desligar."""
    try:
        from core import colapso as mod

        escolha = (acao or "status").strip().lower()
        if escolha in ("ligar", "declarar", "on"):
            dados = mod.declarar_pelo_dono(True)
        elif escolha in ("desligar", "revogar", "off"):
            dados = mod.declarar_pelo_dono(False)
        elif escolha != "status":
            return {
                "ok": False,
                "error": "colapso_acao_invalida",
                "message": "acao deve ser status, ligar ou desligar.",
            }
        else:
            dados = {
                **mod.estado(),
                "mensagem": (
                    "Modo colapso ATIVO: só a IA local responde."
                    if mod.ativo() else "Modo normal: nuvem disponível."
                ),
            }
        return {"ok": True, **dados, "internet_ok": mod.internet_ok()}
    except Exception as exc:
        return {"ok": False, "error": "colapso_indisponivel", "message": str(exc)}


def energia_status() -> dict[str, Any]:
    """Vigia de energia: estado inferido (sem USB), âncoras e permissão."""
    try:
        from core import energia as mod

        dados = mod.estado_atual()
        return {"ok": True, **dados}
    except Exception as exc:  # degrada ESTA ação, nunca o núcleo
        return {"ok": False, "error": "energia_indisponivel", "message": str(exc)}


def energia_cancelar(motivo: str = "cancelado pelo dono") -> dict[str, Any]:
    """Cancela o desligamento por queda de energia (janela de carência)."""
    try:
        from core import energia as mod

        feito = mod.cancelar(motivo)
        return {
            "ok": feito,
            "cancelado": feito,
            "estado": mod.estado_atual().get("estado", ""),
            "message": (
                "Desligamento cancelado." if feito
                else "Não havia desligamento pendente para cancelar."
            ),
        }
    except Exception as exc:
        return {"ok": False, "error": "energia_indisponivel", "message": str(exc)}


def _flatnotes_op(op: Any) -> dict[str, Any]:
    """Roda uma operação no FlatNotes com erro honesto e tipado.

    Cliente LAZY (integrations/flatnotes.py): a ferramenta fora do ar
    degrada ESTA ação — nunca o boot do od-core. Caderno do dono em
    127.0.0.1:8200 (auth=none, só Tailscale); notas = arquivos .md
    numa pasta plana já coberta pelos snapshots das 2 HDs. NENHUMA
    ação apaga — 409 (título repetido) vira flatnotes_ja_existe
    honesto, sobrescrever é flag explícita.
    """
    from integrations.flatnotes import FlatNotesError, client_padrao

    try:
        cliente = client_padrao()
        return {"ok": True, **op(cliente)}
    except FlatNotesError as exc:
        return {"ok": False, "error": exc.codigo, "message": exc.mensagem}


def flatnotes_status() -> dict[str, Any]:
    """Vida do caderno: auth, nº de notas e a última editada."""
    return _flatnotes_op(lambda c: c.status())


def flatnotes_anota(
    titulo: str,
    conteudo: str = "",
    sobrescrever: bool = False,
) -> dict[str, Any]:
    """Cria UMA nota markdown (título repetido: recusa, salvo sobrescrever=true)."""
    return _flatnotes_op(
        lambda c: c.anota(titulo, conteudo=conteudo, sobrescrever=sobrescrever)
    )


def flatnotes_busca(termo: str, limite: int = 10) -> dict[str, Any]:
    """Busca nas notas do dono (texto livre; trecho limpo do que casou)."""
    return _flatnotes_op(lambda c: c.buscar(termo, limite=limite))


def _filebrowser_op(op: Any) -> dict[str, Any]:
    """Roda uma operação no File Browser com erro honesto e tipado.

    Cliente LAZY (integrations/filebrowser.py): a ferramenta fora do
    ar degrada ESTA ação — nunca o boot do od-core. Caixa de arquivos
    do dono em 127.0.0.1:8410 (login admin + JWT de 2h via
    OD_FILEBROWSER_PASSWORD, só Tailscale); serve SÓ a pasta
    omegadrakon-tools/filebrowser/files (UID 1000 = dono, coberta
    pelos snapshots das 2 HDs). NENHUMA ação apaga — o DELETE da API
    fica de fora do catálogo (régua do dono); 409 (arquivo repetido)
    vira filebrowser_ja_existe honesto e substituir é flag explícita
    que vem declarada na resposta.
    """
    from integrations.filebrowser import FileBrowserError, client_padrao

    try:
        cliente = client_padrao()
        return {"ok": True, **op(cliente)}
    except FileBrowserError as exc:
        return {"ok": False, "error": exc.codigo, "message": exc.mensagem}


def filebrowser_status() -> dict[str, Any]:
    """Vida da caixa de arquivos: saúde, versão, nº de itens e disco."""
    return _filebrowser_op(lambda c: c.status())


def filebrowser_lista(caminho: str = "") -> dict[str, Any]:
    """Lista o que tem na caixa (raiz por padrão; pasta por extensão)."""
    return _filebrowser_op(lambda c: c.lista(caminho))


def calibre_resync() -> dict[str, Any]:
    """Espelha a biblioteca do dono (Google Drive) e importa na Calibre.

    Dois passos honestos, um depois do outro:
    1) `core.biblioteca_drive.sincronizar` — Drive "Biblioteca" do dono →
       inbox local (incremental: arquivo igual não rebaixa; erro contido
       por arquivo, o resto segue).
    2) `integrations.calibre.importar_da_inbox` — importação dirigida por
       LEDGER (`.calibre_ledger.json`: caminho→tamanho): só o que o
       ledger não viu vai no `calibredb add -d --automerge new_record`,
       então resync NUNCA duplica registro e NENHUM título colidido fica
       escondido (a saída viva de 19/10 provou que o dedup do calibre
       sozinho escondia 156 arquivos — o ledger é nosso, a régua é do
       dono: nada some, nada sobrescreve, nada apaga).
    Sem Google autorizado, sem calibredb ou sem ledger, degrada com erro
    tipado — nunca derruba o chat.
    """
    from core.biblioteca_drive import sincronizar
    from integrations.calibre import (
        CalibreError,
        caminhos_espelho,
        importar_da_inbox,
    )
    from integrations.google import DriveService

    cliente = _google()
    if cliente is None:
        return _google_unavailable()
    caminhos = caminhos_espelho()
    try:
        espelho = sincronizar(
            caminhos["inbox"],
            drive=DriveService(cliente),
            pasta_id=caminhos["pasta_id"] or None,
        )
    except Exception as exc:  # noqa: BLE001 — degrada com erro honesto
        return {"ok": False, "tool": "calibre", "error": f"espelho_falhou: {exc}"}
    if not espelho.get("ok"):
        return {"ok": False, "tool": "calibre", "etapa": "espelho", **espelho}
    try:
        imp = importar_da_inbox()
    except CalibreError as exc:
        return {"ok": False, "tool": "calibre", "etapa": "importacao",
                "error": exc.codigo, "message": exc.mensagem, "espelho": espelho}
    return {"ok": True, "tool": "calibre", "espelho": espelho, "importacao": imp}


def calibre_status() -> dict[str, Any]:
    """Vida da Biblioteca: sonda OPDS ao vivo + inventário exato + pendências.

    Cliente LAZY (integrations/calibre.py): ferramenta fora do ar
    degrada ESTA ação — nunca o boot do od-core. A sonda bate no
    `/opds/` real da tailnet com Basic Auth (a senha vai no header e
    NUNCA aparece no retorno) e devolve o nº de seções do feed; junto
    vai o inventário local (livros/formatos do metadata.db em leitura,
    arquivos no espelho e PENDENTES de importar pelo ledger). Erros
    tipados `opds_*`/`calibre_*` voltam {ok: False, error, message}.
    """
    from integrations.calibre import CalibreError, opds_status

    try:
        return opds_status()
    except CalibreError as exc:
        return {"ok": False, "tool": "calibre", "error": exc.codigo,
                "message": exc.mensagem}


def calibre_busca(termo: str, limite: int = 10) -> dict[str, Any]:
    """Busca livros no Calibre Web pelo OPDS real (título/autor).

    `/opds/search/<termo>` com url-encode e Basic Auth — o MESMO feed
    que um leitor de e-book consome (nada de consulta direta no banco).
    Cada hit volta com id, título, autor, formatos e links de download
    prontos (URL absoluta da tailnet); `encontrados` é o total do feed
    e `mais_disponiveis` avisa se o feed veio paginado. Sem termo ou
    com o serviço fora, degrada com erro tipado — nunca derruba o chat.
    """
    from integrations.calibre import CalibreError, opds_busca

    try:
        return opds_busca(termo, limite=limite)
    except CalibreError as exc:
        return {"ok": False, "tool": "calibre", "error": exc.codigo,
                "message": exc.mensagem}


def filebrowser_envia(
    origem: str,
    destino: str,
    substituir: bool = False,
) -> dict[str, Any]:
    """Deixa um arquivo do sistema na caixa (o dono baixa no celular)."""
    return _filebrowser_op(
        lambda c: c.envia(origem, destino, substituir=substituir)
    )


# ---------------------------------------------------------------------------
# Serviços (systemd — degrada graciosamente)
# ---------------------------------------------------------------------------

def service_list() -> dict[str, Any]:
    """Lista unidades de serviço (systemctl)."""
    rc, out, err = _run(
        ["systemctl", "list-units", "--type=service", "--all", "--plain", "--no-pager"]
    )
    if rc != 0:
        return _unavailable("systemd", (err or out).strip()[:400])
    services = []
    for line in out.splitlines():
        fields = line.split()
        if len(fields) >= 2 and fields[0].endswith(".service"):
            services.append({"name": fields[0], "state": fields[1]})
    return {"ok": True, "count": len(services), "services": services}


def service_status(name: str) -> dict[str, Any]:
    """Status de um serviço (systemctl status)."""
    rc, out, err = _run(["systemctl", "status", name, "--no-pager"])
    active = ""
    match = re.search(r"Active:\s*([^(]+)", out)
    if match:
        active = match.group(1).strip()
    return {
        "ok": True,
        "name": name,
        "loaded": rc == 0,
        "active": active,
        "output": (out if rc == 0 else (err or out)).strip()[:400],
    }


def service_logs(name: str, lines: int = 50) -> dict[str, Any]:
    """Logs de um serviço (journalctl -u)."""
    if lines <= 0:
        raise ValueError("lines deve ser > 0")
    rc, out, err = _run(["journalctl", "-u", name, "-n", str(lines), "--no-pager"])
    if rc != 0:
        return _unavailable("journald", (err or out).strip()[:400])
    return {"ok": True, "name": name, "logs": out}


# ---------------------------------------------------------------------------
# Arquivos (escopo estrito validado pelo Security Layer no Registry)
# ---------------------------------------------------------------------------

def filesystem_search(path: str, pattern: str, recursive: bool = True) -> dict[str, Any]:
    """Busca arquivos por padrão glob dentro de um diretório."""
    base = _path(path)
    if not base.is_dir():
        raise ValueError(f"diretorio nao encontrado: {path}")
    matcher = base.rglob if recursive else base.glob
    matches = [
        str(p.relative_to(base))
        for p in sorted(matcher("*"))
        if p.is_file() and fnmatch.fnmatch(p.name, pattern)
    ]
    return {"ok": True, "path": str(base.resolve()), "count": len(matches), "matches": matches}


def filesystem_read(path: str, encoding: str = "utf-8") -> str:
    """Lê um arquivo de texto."""
    return _path(path).read_text(encoding=encoding, errors="replace")


def filesystem_write(
    path: str, content: str, encoding: str = "utf-8", append: bool = False
) -> dict[str, Any]:
    """Escreve (ou anexa) conteúdo em um arquivo."""
    target = _path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    mode = "a" if append else "w"
    with open(target, mode, encoding=encoding) as handle:
        handle.write(content)
    return {"ok": True, "path": str(target.resolve()), "append": append}


def filesystem_delete(path: str) -> dict[str, Any]:
    """Remove um arquivo (não diretórios)."""
    target = _path(path)
    if target.is_dir():
        raise ValueError("use filesystem.rmdir para diretórios")
    target.unlink(missing_ok=True)
    return {"ok": True, "deleted": str(target)}


def filesystem_exists(path: str) -> bool:
    """True se o caminho existe."""
    return _path(path).exists()


def filesystem_info(path: str) -> dict[str, Any]:
    """Metadados do arquivo (size, mtime, mode, type)."""
    target = _path(path)
    try:
        st = target.stat()
    except OSError as exc:
        return _unavailable("filesystem", f"{type(exc).__name__}: {exc}")
    kind = "dir" if stat.S_ISDIR(st.st_mode) else "file"
    return {
        "ok": True,
        "path": str(target.resolve()),
        "type": kind,
        "size": st.st_size,
        "mtime": st.st_mtime,
        "mode": stat.S_IMODE(st.st_mode),
    }


def filesystem_list(path: str) -> dict[str, Any]:
    """Lista entradas de um diretório."""
    base = _path(path)
    if not base.is_dir():
        raise ValueError(f"diretorio nao encontrado: {path}")
    entries = sorted(p.name for p in base.iterdir())
    return {"ok": True, "path": str(base.resolve()), "count": len(entries), "entries": entries}


def filesystem_mkdir(path: str) -> dict[str, Any]:
    """Cria diretório (com pais)."""
    target = _path(path)
    target.mkdir(parents=True, exist_ok=True)
    return {"ok": True, "path": str(target.resolve())}


def filesystem_move(source: str, destination: str) -> dict[str, Any]:
    """Move/renomeia arquivo ou diretório."""
    shutil.move(str(_path(source)), str(_path(destination)))
    return {"ok": True, "source": source, "destination": destination}


def filesystem_copy(source: str, destination: str) -> dict[str, Any]:
    """Copia arquivo (ou árvore) para o destino."""
    src, dst = _path(source), _path(destination)
    if src.is_dir():
        shutil.copytree(src, dst)
    else:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
    return {"ok": True, "source": source, "destination": destination}


def filesystem_touch(path: str) -> dict[str, Any]:
    """Cria arquivo vazio (ou atualiza mtime)."""
    target = _path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.touch()
    return {"ok": True, "path": str(target.resolve())}


def filesystem_tree(path: str, max_depth: int = 3) -> dict[str, Any]:
    """Árvore de diretórios (profundidade limitada)."""
    base = _path(path)
    if not base.is_dir():
        raise ValueError(f"diretorio nao encontrado: {path}")

    def walk(current: Path, depth: int) -> list[dict[str, Any]]:
        if depth > max_depth:
            return [{"name": "...", "truncated": True}]
        result = []
        for child in sorted(current.iterdir()):
            if child.is_dir():
                entry: dict[str, Any] = {"name": child.name, "type": "dir"}
                entry["children"] = walk(child, depth + 1)
                result.append(entry)
            else:
                result.append({"name": child.name, "type": "file"})
        return result

    return {"ok": True, "path": str(base.resolve()), "tree": walk(base, 0)}


def filesystem_hash(path: str, algorithm: str = "sha256") -> dict[str, Any]:
    """Hash do arquivo (sha256 padrão)."""
    if algorithm not in hashlib.algorithms_available:
        raise ValueError(f"algoritmo desconhecido: {algorithm}")
    digest = hashlib.new(algorithm)
    with open(_path(path), "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return {"ok": True, "path": str(_path(path).resolve()), "algorithm": algorithm, "hash": digest.hexdigest()}


def filesystem_archive(path: str, archive_path: str = "") -> dict[str, Any]:
    """Compacta um diretório/arquivo em ZIP."""
    src = _path(path)
    dst = _path(archive_path) if archive_path else _path(str(src) + ".zip")
    if not src.exists():
        raise ValueError(f"caminho nao encontrado: {path}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        dst.unlink()
    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zf:
        if src.is_dir():
            for file in src.rglob("*"):
                if file.is_file():
                    zf.write(file, file.relative_to(src.parent))
        else:
            zf.write(src, src.name)
    return {"ok": True, "archive": str(dst.resolve()), "source": path}


def filesystem_extract(archive_path: str, destination: str) -> dict[str, Any]:
    """Extrai um ZIP para o destino."""
    archive = _path(archive_path)
    if not archive.exists():
        raise ValueError(f"arquivo nao encontrado: {archive_path}")
    dest = _path(destination)
    dest.mkdir(parents=True, exist_ok=True)
    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as zf:
            zf.extractall(dest)
    else:
        raise ValueError(f"formato não suportado (apenas zip): {archive_path}")
    return {"ok": True, "destination": str(dest.resolve()), "archive": archive_path}


# ---------------------------------------------------------------------------
# Git (todos exigem `repo` explícito — nunca o projeto por padrão)
# ---------------------------------------------------------------------------

def _git(repo: str, *args: str) -> dict[str, Any]:
    rc, out, err = _run(["git", "-C", repo, *args])
    if rc != 0:
        return _unavailable("git", (err or out).strip()[:400])
    return {"ok": True, "output": out.rstrip()}


def git_branch(repo: str, all: bool = False) -> dict[str, Any]:
    """Lista branches (local ou com -a)."""
    args = ["branch"]
    if all:
        args.append("-a")
    return _git(repo, *args)


def git_status(repo: str, short: bool = False) -> dict[str, Any]:
    """Status do working tree."""
    args = ["status"]
    if short:
        args.append("--short")
    else:
        args.append("--porcelain=v1")
    return _git(repo, *args)


def git_commit(repo: str, message: str) -> dict[str, Any]:
    """Cria um commit (git commit -m)."""
    if not message.strip():
        raise ValueError("message obrigatória")
    return _git(repo, "commit", "-m", message)


def git_add(repo: str, pathspec: str = ".") -> dict[str, Any]:
    """Adiciona arquivos ao índice."""
    return _git(repo, "add", "--", pathspec)


def git_log(repo: str, limit: int = 20) -> dict[str, Any]:
    """Histórico recente (oneline)."""
    if limit <= 0:
        raise ValueError("limit deve ser > 0")
    return _git(repo, "log", f"-{limit}", "--oneline")


def git_diff(repo: str, staged: bool = False) -> dict[str, Any]:
    """Diff do working tree (ou do índice quando staged)."""
    args = ["diff"]
    if staged:
        args.append("--cached")
    return _git(repo, *args)


def git_checkout(repo: str, branch: str) -> dict[str, Any]:
    """Troca de branch (git checkout)."""
    return _git(repo, "checkout", branch)


def git_fetch(repo: str, remote: str = "origin") -> dict[str, Any]:
    """Busca refs do remoto (git fetch)."""
    return _git(repo, "fetch", remote)


def git_pull(repo: str, remote: str = "origin") -> dict[str, Any]:
    """Puxa do remoto (git pull)."""
    return _git(repo, "pull", remote)


def git_push(repo: str, remote: str = "origin", branch: str = "") -> dict[str, Any]:
    """Envia commits ao remoto (git push). Sem remoto configurado, degrada."""
    args = ["push", remote]
    if branch:
        args.append(branch)
    return _git(repo, *args)


# ---------------------------------------------------------------------------
# Banco de dados (camada Fase 7.5 — degrada graciosamente)
# ---------------------------------------------------------------------------

_DB_UNAVAILABLE = "database layer indisponível (Fase 7.5 — storage/database.py)"

# Database Layer real — injetada via configure_database() (Fase 7.5)
_DB: Any = None


def configure_database(db: Any) -> None:
    """Conecta o catálogo de actions de banco à Database Layer real.

    Chamada pelo launcher com a instância de storage/database.py. Sem
    injeção, as actions continuam degradando graciosamente (ok=False).
    """
    global _DB
    _DB = db


def database_tables() -> dict[str, Any]:
    """Lista tabelas do banco (Database Layer da Fase 7.5)."""
    if _DB is None:
        return _unavailable("database", _DB_UNAVAILABLE)
    try:
        return {"ok": True, "tool": "database", "tables": _DB.tables()}
    except Exception as exc:
        return {"ok": False, "tool": "database", "error": str(exc)}


def database_schema(table: str) -> dict[str, Any]:
    """Schema de uma tabela (Database Layer da Fase 7.5)."""
    if _DB is None:
        return _unavailable("database", _DB_UNAVAILABLE)
    try:
        return {"ok": True, "tool": "database", "table": table,
                "columns": _DB.table_info(table)}
    except Exception as exc:
        return {"ok": False, "tool": "database", "error": str(exc)}


def database_query(query: str) -> dict[str, Any]:
    """Consulta SQL (Database Layer da Fase 7.5, até 100 linhas)."""
    if _DB is None:
        return _unavailable("database", _DB_UNAVAILABLE)
    try:
        rows = _DB.query(query, limit=101)
        return {
            "ok": True,
            "tool": "database",
            "rows": rows[:100],
            "count": len(rows[:100]),
            "truncated": len(rows) > 100,
        }
    except Exception as exc:
        return {"ok": False, "tool": "database", "error": str(exc)}


# ---------------------------------------------------------------------------
# Introspecção (catálogo estático)
# ---------------------------------------------------------------------------

def action_list(category: str = "") -> dict[str, Any]:
    """Lista o catálogo (opcionalmente por categoria)."""
    if category:
        actions = [a for a in CATALOG if a["category"] == category]
    else:
        actions = list(CATALOG)
    return {
        "ok": True,
        "count": len(actions),
        "actions": [a["name"] for a in sorted(actions, key=lambda a: a["name"])],
    }


def action_info(name: str) -> dict[str, Any]:
    """Metadados de uma ação do catálogo."""
    spec = next((a for a in CATALOG if a["name"] == name), None)
    if spec is None:
        raise ValueError(f"ação fora do catálogo: {name}")
    return {
        "name": spec["name"],
        "category": spec["category"],
        "description": spec["description"],
        "permission": spec["name"],
        "params": spec["params"],
    }


def action_schema(name: str) -> dict[str, Any]:
    """Schema de parâmetros de uma ação."""
    spec = next((a for a in CATALOG if a["name"] == name), None)
    if spec is None:
        raise ValueError(f"ação fora do catálogo: {name}")
    return {"ok": True, "name": name, "params": spec["params"]}


def action_validate(name: str, params: dict[str, Any]) -> dict[str, Any]:
    """Valida parâmetros contra o schema da ação (sem executar)."""
    from tools.loader import validate_params

    spec = next((a for a in CATALOG if a["name"] == name), None)
    if spec is None:
        raise ValueError(f"ação fora do catálogo: {name}")
    ok, errors, _filled = validate_params(spec["params"], params)
    return {"ok": True, "valid": ok, "name": name, "errors": errors}


# ---------------------------------------------------------------------------
# Catálogo (78 actions)
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# STT — transcrição local de áudio (parking lot "voz", 02/11/2026)
# ---------------------------------------------------------------------------

async def stt_transcrever(caminho: str, idioma: str = "") -> dict[str, Any]:
    """Transcreve um arquivo de áudio local (ogg/mp3/wav/m4a...) via whisper.cpp.

    STT local SEM estado — a MESMA engenheira do bot do Telegram
    (`integrations/telegram/voice.py` → `tools/audio/stt.py`): ffmpeg
    converte para WAV 16 kHz mono e o whisper-cli transcreve (modelo
    ggml-base.bin, sem residência em RAM). Import LAZY do módulo de áudio:
    o whisper só entra no processo quando a action é chamada. Nunca lança —
    arquivo inexistente, binário/modelo ausentes ou transcrição vazia
    viram erro honesto no resultado (padrão das integrações OD).
    """
    from tools.audio.stt import STTConfig, WhisperSTT

    alvo = _path(caminho)
    if not alvo.is_file():
        return {"ok": False, "error": "audio_nao_encontrado", "path": str(alvo)}
    cfg = STTConfig(language=idioma) if idioma else STTConfig()
    stt = WhisperSTT(cfg)
    if not stt.available:
        return {"ok": False, "error": "stt_indisponivel", **stt.snapshot()}
    texto = await stt.transcribe(alvo)
    if texto is None:
        return {
            "ok": False,
            "error": "transcricao_falhou",
            "message": "whisper não devolveu texto (silêncio, timeout ou falha — veja o journal)",
            "path": str(alvo.resolve()),
        }
    return {
        "ok": True,
        "path": str(alvo.resolve()),
        "idioma": cfg.language,
        "chars": len(texto),
        "texto": texto,
    }


# ---------------------------------------------------------------------------
# Memória longa (F4, fase 1) — leitura/escrita do grafo do próprio usuário
# ---------------------------------------------------------------------------

def _memoria() -> Any:
    """Instância compartilhada do grafo (import tardio, sem custo no import)."""
    from core.memory_layer import obter_memoria

    return obter_memoria()


def salvar_fato(texto: str, user_id: str, tipo: str = "") -> dict[str, Any]:
    """Extrai fatos de um texto e grava na memória longa do usuário.

    Exemplos que viram memória: "meu nome é Alex", "moro em Curitiba",
    "prefiro respostas curtas", "lembre que o projeto X vence em março".
    Texto sem fato reconhecível grava nada e devolve `count=0` (não é erro).
    """
    try:
        memoria = _memoria()
        salvos = memoria.salvar(texto, user_id=user_id, origem="chat", tipo=tipo)
    except Exception as exc:  # memória é acessório — nunca derruba o chat
        return {"ok": False, "tool": "salvar_fato", "error": str(exc)}
    return {
        "ok": True,
        "tool": "salvar_fato",
        "count": len(salvos),
        "salvos": [n.to_dict() for n in salvos],
    }


def buscar_memoria(consulta: str, user_id: str, limite: int = 5) -> dict[str, Any]:
    """Busca fatos ativos do usuário (grafo temporal, sem embedding)."""
    try:
        memoria = _memoria()
        encontrados = memoria.buscar(user_id, consulta, limite=limite)
    except Exception as exc:
        return {"ok": False, "tool": "buscar_memoria", "error": str(exc)}
    agora = time.time()
    return {
        "ok": True,
        "tool": "buscar_memoria",
        "count": len(encontrados),
        "memorias": [
            {
                "conteudo": n.conteudo,
                "entidade": n.entidade,
                "tipo": n.tipo,
                "ha_segundos": max(0, int(agora - n.created_at)),
            }
            for n in encontrados
        ],
    }


def _spec(
    name: str,
    category: str,
    description: str,
    handler: Any,
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "name": name,
        "category": category,
        "description": description,
        "handler": handler,
        "params": params or {},
    }


S = {"type": "str"}
I = {"type": "int"}
B = {"type": "bool"}
F = {"type": "float"}
L = {"type": "list"}

CATALOG: list[dict[str, Any]] = [
    # --- Sistema (20) ---
    _spec("system_info", "system", "Informações gerais do sistema", system_info),
    _spec("role_list", "system", "Papéis de usuário do OD (Permission Engine)",
          role_list),
    _spec("datetime", "system", "Data/hora atual (ISO)", datetime_now),
    _spec("uptime", "system", "Uptime do sistema", uptime),
    _spec("disk_usage", "system", "Uso de disco", disk_usage,
          {"path": {**S, "default": "/"}}),
    _spec("readiness_report", "system", "Prontidão para operar sem internet/energia",
          readiness_report, {
              "required": [],
              "properties": {
                  "zim_dir": {**S, "default": ""},
                  "zim_dir_frio": {**S, "default": ""},
                  "backup_dir": {**S, "default": ""},
                  "llm_host": {**S, "default": "127.0.0.1"},
                  "llm_port": {**I, "default": 8081},
              },
          }),
    _spec("memory_usage", "system", "Uso de memória RAM/swap", memory_usage),
    _spec("cpu_info", "system", "Núcleos/modelo/carga da CPU", cpu_info),
    _spec("cpu_temp", "system", "Temperatura do servidor (zones térmicos)", cpu_temp),
    _spec("ha_weather", "iot", "Clima real da região da casa (Home Assistant)", ha_weather),
    _spec("weather_city", "iot", "Clima real de uma cidade informada (Open-Meteo, sem chave)", weather_city,
          {"required": ["city"], "properties": {"city": S}}),
    _spec("exchange_rate", "system", "Cotação real de moeda contra o real (AwesomeAPI, sem chave)", exchange_rate,
          {"required": ["moeda"], "properties": {"moeda": S}}),
    _spec("web_search", "system", "Pesquisa na web (DuckDuckGo HTML, sem chave)", web_search,
          {"required": ["query"], "properties": {"query": S, "max_results": {**I, "default": 5}}}),
    _spec("ha_lights", "iot", "Estado das luzes e interruptores (Home Assistant)", ha_lights),
    _spec("ha_summary", "iot", "Raio-X do lar: clima, luzes, pessoas, bateria, rede", ha_summary),
    _spec("ha_device_control", "iot", "Liga/desliga UMA luz ou tomada específica (dono, com confirmação)", ha_device_control,
          {"required": ["entity_id"], "properties": {
              "entity_id": S,
              "on": {**B, "default": True},
              "user_id": {**S, "default": ""},
              "termo": {**S, "default": ""},
              "alvo": {**S, "default": ""},
              "plural": {**B, "default": False},
          }}),
    # --- Rádio local (stream direto na placa de som via ffplay + pactl) ---
    _spec("radio_play", "iot", "Toca stream de rádio na placa de som (ffplay + pactl) com auto-power da caixa", radio_play,
          {"properties": {
              "stream_url": {**S, "default": ""},
              "volume": {**I, "default": 70},
              "sink": {**S, "default": ""},
              "power_entity": {**S, "default": _RADIO_POWER_ENTITY},
              "auto_power": {**B, "default": True},
          }}),
    _spec("radio_stop", "iot", "Para a rádio e opcionalmente desliga a energia da caixa", radio_stop,
          {"properties": {
              "power_entity": {**S, "default": _RADIO_POWER_ENTITY},
              "auto_power": {**B, "default": True},
          }}),
    _spec("radio_volume", "iot", "Ajusta volume da rádio (0–150%) via pactl", radio_volume,
          {"required": ["volume"], "properties": {
              "volume": I,
              "sink": {**S, "default": ""},
          }}),
    _spec("radio_status", "iot", "Status atual da rádio (tocando/parado, PID, volume)", radio_status),
    _spec("mapa_forca_consulta", "iot", "Consulta escalas/viaturas do Mapa de Força (dados Projeti)", mapa_forca_consulta,
          {"properties": {
              "tipo": {**S, "default": "resumo", "enum": ["resumo", "viaturas", "policiais", "escalas", "disponiveis"]},
              "filtro": {**S, "default": ""},
              "limite": {**I, "default": 20},
          }}),
    # --- Google Workspace (leitura) ---
    _spec("google_drive_list", "google", "Lista/busca arquivos do Google Drive", google_drive_list,
          {"query": {**S, "default": ""}, "limit": {**I, "default": 20}}),
    _spec("google_drive_read", "google", "Lê o conteúdo textual de um arquivo do Drive", google_drive_read,
          {"required": ["file_id"], "properties": {"file_id": S, "max_bytes": {**I, "default": 200000}}}),
    _spec("google_calendar_events", "google", "Próximos eventos da Google Agenda", google_calendar_events,
          {"days": {**I, "default": 7}, "limit": {**I, "default": 10}, "calendar_id": {**S, "default": "primary"}}),
    _spec("google_gmail_list", "google", "Lista/busca mensagens do Gmail", google_gmail_list,
          {"query": {**S, "default": ""}, "limit": {**I, "default": 10}}),
    _spec("google_gmail_read", "google", "Lê uma mensagem do Gmail", google_gmail_read,
          {"required": ["message_id"], "properties": {"message_id": S}}),
    _spec("google_gmail_labels", "google", "Lista os rótulos do Gmail", google_gmail_labels),
    # --- Google Workspace (escrita — admin + confirmação de 2 passos) ---
    _spec("google_drive_create", "google", "Cria UM arquivo de texto no Drive (dono, com confirmação)", google_drive_create,
          {"required": ["name"], "properties": {
              "name": S,
              "content": {**S, "default": ""},
              "user_id": {**S, "default": ""},
              "alvo": {**S, "default": ""},
          }}),
    _spec("google_drive_update", "google", "Substitui o conteúdo de UM arquivo do Drive (dono, com confirmação)", google_drive_update,
          {"required": ["content"], "properties": {
              "name": {**S, "default": ""},
              "content": S,
              "file_id": {**S, "default": ""},
              "user_id": {**S, "default": ""},
              "alvo": {**S, "default": ""},
          }}),
    _spec("google_drive_delete", "google", "Apaga UM arquivo do Drive (dono, com confirmação)", google_drive_delete,
          {"properties": {
              "name": {**S, "default": ""},
              "file_id": {**S, "default": ""},
              "user_id": {**S, "default": ""},
              "alvo": {**S, "default": ""},
          }}),
    _spec("google_calendar_create", "google", "Cria UM compromisso na Agenda (dono, com confirmação)", google_calendar_create,
          {"required": ["titulo"], "properties": {
              "titulo": S,
              "quando": {**S, "default": ""},
              "start": {**S, "default": ""},
              "end": {**S, "default": ""},
              "user_id": {**S, "default": ""},
              "alvo": {**S, "default": ""},
          }}),
    _spec("google_calendar_delete", "google", "Apaga UM compromisso da Agenda (dono, com confirmação)", google_calendar_delete,
          {"properties": {
              "titulo": {**S, "default": ""},
              "event_id": {**S, "default": ""},
              "user_id": {**S, "default": ""},
              "alvo": {**S, "default": ""},
          }}),
    _spec("google_gmail_send", "google", "Envia UM e-mail (dono, com confirmação)", google_gmail_send,
          {"required": ["para"], "properties": {
              "para": S,
              "assunto": {**S, "default": ""},
              "corpo": {**S, "default": ""},
              "user_id": {**S, "default": ""},
              "alvo": {**S, "default": ""},
          }}),
    _spec("google_gmail_delete", "google", "Move UM e-mail para a lixeira (dono, com confirmação)", google_gmail_delete,
          {"properties": {
              "termo": {**S, "default": ""},
              "message_id": {**S, "default": ""},
              "user_id": {**S, "default": ""},
              "alvo": {**S, "default": ""},
          }}),
    _spec("ip_address", "system", "Endereços IP do host", ip_address),
    _spec("listening_ports", "system", "Portas TCP em escuta", listening_ports),
    
    _spec("system_which", "system", "Localiza executável no PATH", system_which,
          {"required": ["command"], "properties": {"command": S}}),
    _spec("system_hostname", "system", "Nome do host", system_hostname),
    _spec("system_env", "system", "Variáveis de ambiente (nomes; valores por chave)", system_env,
          {"keys": {**L, "default": []}}),
    _spec("system_ping", "system", "Sonda de conectividade TCP", system_ping,
          {"required": ["host"], "properties": {"host": S, "port": {**I, "default": 443}, "timeout": {**F, "default": 1.0}}}),
    _spec("system_user", "system", "Usuário atual", system_user),
    _spec("system_groups", "system", "Grupos do usuário atual", system_groups),
    # --- Rede (3, complementar OD) ---
    _spec("network_hosts", "system", "Dispositivos na rede local (ARP)", network_hosts),
    _spec("network_conhecer", "system",
          "Reconhece um dispositivo da rede e encerra o alerta do Vigia "
          "(alvo = MAC, IP ou nº da listagem; vazio = o único pendente)",
          network_conhecer,
          {"alvo": {**S, "default": ""}, "nome": {**S, "default": ""}}),
    _spec("network_bloquear", "system",
          "OPERADOR: põe o MAC pendente na lista de negação do roteador "
          "(alvo = MAC, IP ou nº da listagem; vazio = o único pendente)",
          network_bloquear,
          {"alvo": {**S, "default": ""}}),
    # --- Processos (4) ---
    _spec("process_list", "process", "Lista processos", process_list),
    _spec("process_info", "process", "Detalhes de um processo", process_info,
          {"required": ["pid"], "properties": {"pid": I}}),
    _spec("process_kill", "process", "Envia sinal a um processo", process_kill,
          {"required": ["pid"], "properties": {"pid": I, "sig": {**I, "default": 15}}}),
    _spec("process_tree", "process", "Árvore de processos (complementar)", process_tree,
          {"pid": {**I, "default": 1}}),
    # --- Docker (4) ---
    _spec("docker_list", "docker", "Lista contêineres", docker_list),
    _spec("docker_status", "docker", "Status do daemon Docker", docker_status),
    _spec("docker_logs", "docker", "Logs de um contêiner", docker_logs,
          {"required": ["container"], "properties": {"container": S, "lines": {**I, "default": 100}}}),
    _spec("docker_stats", "docker", "Métricas de contêineres", docker_stats),
    # --- Ferramentas Nômade (Project NOMAD absorvido — 8 containers ativos;
    #     Homebox fora do ar desde 17/10/2026) ---
    _spec("nomad_tools_up", "nomad", "Sobe todos os containers das ferramentas Nômade (docker compose up -d)", nomad_tools_up),
    _spec("nomad_tools_down", "nomad", "Derruba todos os containers das ferramentas Nômade (docker compose down)", nomad_tools_down),
    _spec("nomad_tools_status", "nomad", "Status dos containers Nômade (docker compose ps)", nomad_tools_status),
    _spec("nomad_tools_logs", "nomad", "Logs de um serviço Nômade", nomad_tools_logs,
          {"properties": {"service": {**S, "default": ""}, "lines": {**I, "default": 100}}}),
    _spec("nomad_tools_restart", "nomad", "Reinicia um serviço Nômade específico", nomad_tools_restart,
          {"required": ["service"], "properties": {"service": S}}),
    _spec("nomad_tools_tailscale_serve", "nomad", "Gerencia tailscale serve para ferramentas Nômade", nomad_tools_tailscale_serve,
          {"properties": {"service": {**S, "default": ""}, "action": {**S, "default": "up"}}}),
    _spec("nomad_wikipedia_zim_download", "nomad", "Baixa o arquivo ZIM da Wikipédia para o Kiwix", nomad_wikipedia_zim_download,
          {"properties": {"url": {**S, "default": ""}, "dest": {**S, "default": ""}}}),
    _spec("nomad_vaultwarden_setup", "nomad", "Configura Vaultwarden: cria conta admin e desabilita signups", nomad_vaultwarden_setup,
          {"properties": {"admin_email": {**S, "default": ""}, "admin_password": {**S, "default": ""}, "disable_signups": {**B, "default": True}}}),
    # --- Vaultwarden: cofre do sistema (1ª interligação das ferramentas, 17/10) ---
    _spec("vault_status", "vault", "Estado do cofre do sistema (bw + alcançabilidade)", vault_status),
    _spec("vault_list", "vault", "Lista os itens do cofre (títulos, sem valores)", vault_list),
    _spec("vault_get", "vault", "Lê um segredo do cofre pelo nome", vault_get,
          {"required": ["name"], "properties": {"name": S}}),
    _spec("vault_set", "vault", "Cria/atualiza um segredo no cofre", vault_set,
          {"required": ["name", "password"], "properties": {"name": S, "password": S, "username": {**S, "default": ""}, "note": {**S, "default": ""}}}),
    # --- Stirling PDF: pipeline de documentos (2ª interligação das ferramentas, 17/10) ---
    _spec("stirling_status", "stirling", "Estado do Stirling PDF (versão + status da API)", stirling_status),
    _spec("stirling_merge", "stirling", "Junta 2+ PDFs (caminhos separados por vírgula) em um arquivo", stirling_merge,
          {"required": ["arquivos", "saida"], "properties": {"arquivos": S, "saida": S, "substituir": {**B, "default": False}}}),
    _spec("stirling_split", "stirling", "Corta um PDF nos pontos de corte (ex.: \"2\", \"2,5\", \"5-9\", \"all\")", stirling_split,
          {"required": ["arquivo", "saida"], "properties": {"arquivo": S, "saida": S, "cortes": {**S, "default": "all"}, "substituir": {**B, "default": False}}}),
    _spec("stirling_compress", "stirling", "Comprime um PDF (nivel 1-9, alvo tipo \"25KB\", cinza opcional)", stirling_compress,
          {"required": ["arquivo", "saida"], "properties": {"arquivo": S, "saida": S, "nivel": {**I, "default": 4}, "alvo": {**S, "default": "25KB"}, "cinza": {**B, "default": False}, "substituir": {**B, "default": False}}}),
    # --- Kiwix: acervo offline (3ª interligação das ferramentas, 17/10) ---
    _spec("kiwix_status", "kiwix", "Acervos carregados no Kiwix (Wikipédia offline)", kiwix_status),
    _spec("kiwix_busca", "kiwix", "Busca na Wikipédia OFFLINE (título, caminho, trecho)", kiwix_busca,
          {"required": ["pattern"], "properties": {"pattern": S, "quantidade": {**I, "default": 5}}}),
    _spec("kiwix_leitura", "kiwix", "Lê um artigo offline pelo caminho (texto limpo, com corte declarado)", kiwix_leitura,
          {"required": ["caminho"], "properties": {"caminho": S, "max_chars": {**I, "default": 8000}}}),
    # --- Homebox: inventário do dono (4ª ferramenta, uso definido 17/10) ---
    _spec("homebox_status", "homebox", "Inventário: versão + totais (itens, locais, tags)", homebox_status),
    _spec("homebox_busca", "homebox", "Busca peças no inventário (o dono tem X? o que sobrou de Y?)", homebox_busca,
          {"required": ["query"], "properties": {"query": S, "quantidade": {**I, "default": 10}}}),
    _spec("homebox_listar", "homebox", "Lista o inventário (opcional por tags: \"a, b\")", homebox_listar,
          {"properties": {"quantidade": {**I, "default": 25}, "tags": {**S, "default": ""}}}),
    _spec("homebox_detalhar", "homebox", "Detalha UMA peça (notas, compra, garantia, série, local)", homebox_detalhar,
          {"required": ["id"], "properties": {"id": S}}),
    _spec("homebox_locais", "homebox", "Locais do inventário (id + nome) para organizar a parte física", homebox_locais),
    _spec("homebox_criar", "homebox", "Cadastra UMA peça (tipo/tag/local inexistentes são criados e declarados)", homebox_criar,
          {"required": ["nome"], "properties": {
              "nome": S, "quantidade": {**I, "default": 1}, "tipo": {**S, "default": ""},
              "descricao": {**S, "default": ""}, "notas": {**S, "default": ""}, "tags": {**S, "default": ""},
              "preco": {"type": "float"}, "local": {**S, "default": ""},
              "fabricante": {**S, "default": ""}, "modelo": {**S, "default": ""},
              "serie": {**S, "default": ""},
              "criar_tipo": {**B, "default": True}, "criar_tag": {**B, "default": True},
              "criar_local": {**B, "default": True}, "campos": {**S, "default": ""},
              # Fluxo foto→identificar→cadastrar (08/12): token de
              # data/homebox_fotos — com ele a escrita vira 2 passos e a
              # foto vira anexo da entidade.
              "foto_token": {**S, "default": ""},
          }}),
    _spec("homebox_atualizar", "homebox", "Atualiza UMA peça (quantidade, notas, local, modelo, série, ficha técnica)", homebox_atualizar,
          {"required": ["id"], "properties": {
              "id": S, "quantidade": {"type": "int"}, "notas": S, "descricao": S, "preco": {"type": "float"},
              "local": S, "fabricante": S, "modelo": S, "serie": S, "campos": S,
          }}),
    # --- Modo colapso declarado (P1 nº 6, 21/11) ---
    _spec("colapso", "system", "Modo colapso: status, ligar (só IA local) ou desligar", colapso,
          {"properties": {"acao": {**S, "default": "status"}}}),
    # --- Energia: vigia de queda por inferência (21/11) ---
    _spec("energia_status", "system", "Vigia de energia: estado inferido, âncoras, carência e permissão de desligar", energia_status),
    _spec("energia_cancelar", "system", "Cancela o desligamento por queda de energia (janela de carência)", energia_cancelar,
          {"properties": {"motivo": {**S, "default": "cancelado pelo dono"}}}),
    # --- FlatNotes: caderno de notas do dono (5ª interligação, 18/10) ---
    _spec("flatnotes_status", "flatnotes", "Estado do caderno (auth, nº de notas, última editada)", flatnotes_status),
    _spec("flatnotes_anota", "flatnotes", "Cria uma nota no caderno do dono (título + conteúdo markdown)", flatnotes_anota,
          {"required": ["titulo"], "properties": {
              "titulo": S, "conteudo": {**S, "default": ""}, "sobrescrever": {**B, "default": False},
          }}),
    _spec("flatnotes_busca", "flatnotes", "Busca nas notas do dono (texto livre, trecho do que casou)", flatnotes_busca,
          {"required": ["termo"], "properties": {"termo": S, "limite": {**I, "default": 10}}}),
    # --- File Browser: caixa de arquivos do dono (2ª interligação, 18/10) ---
    _spec("filebrowser_status", "filebrowser", "Estado da caixa de arquivos (saúde, versão, nº de itens, disco)", filebrowser_status),
    _spec("filebrowser_lista", "filebrowser", "Lista o que tem na caixa do dono (raiz por padrão, pasta por extensão)", filebrowser_lista,
          {"properties": {"caminho": {**S, "default": ""}}}),
    _spec("filebrowser_envia", "filebrowser", "Deixa um arquivo do sistema na caixa (o dono baixa pelo celular)", filebrowser_envia,
          {"required": ["origem", "destino"], "properties": {
              "origem": S, "destino": S, "substituir": {**B, "default": False},
          }}),
    # --- Calibre: biblioteca de e-books do dono (3ª análise "uma por vez", 19/10) ---
    _spec("calibre_resync", "calibre", "Espelha a biblioteca do dono (Google Drive) e importa na Calibre (calibredb; nada é sobrescrito/apagado)", calibre_resync),
    _spec("calibre_status", "calibre", "Saúde da Biblioteca: sonda OPDS ao vivo (tailnet), nº de livros/formatos e pendências de importar", calibre_status),
    _spec("calibre_busca", "calibre", "Busca livros no Calibre Web via OPDS (título/autor; formatos e links de download prontos)", calibre_busca,
          {"required": ["termo"], "properties": {
              "termo": S, "limite": {**I, "default": 10},
          }}),
    # --- STT: transcrição local de áudio (02/11, parking lot "voz") ---
    _spec("stt_transcrever", "stt", "Transcreve áudio local (ogg/mp3/wav...) via whisper.cpp — pt por padrão, sem estado", stt_transcrever,
          {"required": ["caminho"], "properties": {"caminho": S, "idioma": {**S, "default": ""}}}),
    # --- Serviços (3) ---
    _spec("service_list", "service", "Lista serviços systemd", service_list),
    _spec("service_status", "service", "Status de um serviço", service_status,
          {"required": ["name"], "properties": {"name": S}}),
    _spec("service_logs", "service", "Logs de um serviço", service_logs,
          {"required": ["name"], "properties": {"name": S, "lines": {**I, "default": 50}}}),
    # --- Arquivos (15) ---
    _spec("filesystem_search", "filesystem", "Busca arquivos por padrão", filesystem_search,
          {"required": ["path", "pattern"], "properties": {"path": S, "pattern": S, "recursive": {**B, "default": True}}}),
    _spec("filesystem_read", "filesystem", "Lê arquivo de texto", filesystem_read,
          {"required": ["path"], "properties": {"path": S, "encoding": {**S, "default": "utf-8"}}}),
    _spec("filesystem_write", "filesystem", "Escreve/anexa arquivo", filesystem_write,
          {"required": ["path", "content"], "properties": {"path": S, "content": S, "encoding": {**S, "default": "utf-8"}, "append": {**B, "default": False}}}),
    _spec("filesystem_delete", "filesystem", "Remove arquivo", filesystem_delete,
          {"required": ["path"], "properties": {"path": S}}),
    _spec("filesystem_exists", "filesystem", "Verifica existência", filesystem_exists,
          {"required": ["path"], "properties": {"path": S}}),
    _spec("filesystem_info", "filesystem", "Metadados do arquivo", filesystem_info,
          {"required": ["path"], "properties": {"path": S}}),
    _spec("filesystem_list", "filesystem", "Lista diretório", filesystem_list,
          {"required": ["path"], "properties": {"path": S}}),
    _spec("filesystem_mkdir", "filesystem", "Cria diretório", filesystem_mkdir,
          {"required": ["path"], "properties": {"path": S}}),
    _spec("filesystem_move", "filesystem", "Move/renomeia", filesystem_move,
          {"required": ["source", "destination"], "properties": {"source": S, "destination": S}}),
    _spec("filesystem_copy", "filesystem", "Copia arquivo/árvore", filesystem_copy,
          {"required": ["source", "destination"], "properties": {"source": S, "destination": S}}),
    _spec("filesystem_touch", "filesystem", "Cria arquivo vazio", filesystem_touch,
          {"required": ["path"], "properties": {"path": S}}),
    _spec("filesystem_tree", "filesystem", "Árvore de diretórios", filesystem_tree,
          {"required": ["path"], "properties": {"path": S, "max_depth": {**I, "default": 3}}}),
    _spec("filesystem_hash", "filesystem", "Hash de arquivo", filesystem_hash,
          {"required": ["path"], "properties": {"path": S, "algorithm": {**S, "default": "sha256"}}}),
    _spec("filesystem_archive", "filesystem", "Compacta em ZIP", filesystem_archive,
          {"required": ["path"], "properties": {"path": S, "archive_path": {**S, "default": ""}}}),
    _spec("filesystem_extract", "filesystem", "Extrai ZIP", filesystem_extract,
          {"required": ["archive_path", "destination"], "properties": {"archive_path": S, "destination": S}}),
    # --- Git (10) ---
    _spec("git_branch", "git", "Lista branches", git_branch,
          {"required": ["repo"], "properties": {"repo": S, "all": {**B, "default": False}}}),
    _spec("git_status", "git", "Status do working tree", git_status,
          {"required": ["repo"], "properties": {"repo": S, "short": {**B, "default": False}}}),
    _spec("git_commit", "git", "Cria commit", git_commit,
          {"required": ["repo", "message"], "properties": {"repo": S, "message": S}}),
    _spec("git_add", "git", "Adiciona ao índice", git_add,
          {"required": ["repo"], "properties": {"repo": S, "pathspec": {**S, "default": "."}}}),
    _spec("git_log", "git", "Histórico recente", git_log,
          {"required": ["repo"], "properties": {"repo": S, "limit": {**I, "default": 20}}}),
    _spec("git_diff", "git", "Diff do working tree", git_diff,
          {"required": ["repo"], "properties": {"repo": S, "staged": {**B, "default": False}}}),
    _spec("git_checkout", "git", "Troca de branch", git_checkout,
          {"required": ["repo", "branch"], "properties": {"repo": S, "branch": S}}),
    _spec("git_fetch", "git", "Busca do remoto", git_fetch,
          {"required": ["repo"], "properties": {"repo": S, "remote": {**S, "default": "origin"}}}),
    _spec("git_pull", "git", "Puxa do remoto", git_pull,
          {"required": ["repo"], "properties": {"repo": S, "remote": {**S, "default": "origin"}}}),
    _spec("git_push", "git", "Envia ao remoto", git_push,
          {"required": ["repo"], "properties": {"repo": S, "remote": {**S, "default": "origin"}, "branch": {**S, "default": ""}}}),
    # --- Banco de dados (3) ---
    _spec("database_tables", "database", "Lista tabelas (Fase 7.5)", database_tables),
    _spec("database_schema", "database", "Schema de tabela (Fase 7.5)", database_schema,
          {"required": ["table"], "properties": {"table": S}}),
    _spec("database_query", "database", "Consulta SQL (Fase 7.5)", database_query,
          {"required": ["query"], "properties": {"query": S}}),
    # --- Introspecção (4) ---
    _spec("action_list", "introspection", "Lista o catálogo de ações (complementar)", action_list,
          {"category": {**S, "default": ""}}),
    _spec("action_info", "introspection", "Metadados de uma ação", action_info,
          {"required": ["name"], "properties": {"name": S}}),
    _spec("action_schema", "introspection", "Schema de parâmetros de uma ação", action_schema,
          {"required": ["name"], "properties": {"name": S}}),
    _spec("action_validate", "introspection", "Valida params contra schema", action_validate,
          {"required": ["name", "params"], "properties": {"name": S, "params": {"type": "dict"}}}),
    # --- Saúde — referência médica determinística (3, Parte C NOMAD) ---
    # Somente fonte curada de domínio público + bula FDA; disclaimer
    # obrigatório no formatador; NUNCA cai no LLM (ver core/intents.py).
    _spec("saude_condicao", "saude", "Cuidados caseiros/naturais curados por condição (CDC/NIH/NCCIH)",
          saude_condicao,
          {"required": ["texto"], "properties": {"texto": S}}),
    _spec("saude_interacoes", "saude", "Interação entre medicamentos citados (bula FDA via openFDA)",
          saude_interacoes,
          {"required": ["texto"], "properties": {"texto": S}}),
    _spec("saude_medicamento", "saude", "Bula FDA (indicações/avisos) do medicamento citado",
          saude_medicamento,
          {"required": ["texto"], "properties": {"texto": S}}),
    # --- Memória longa (F4, fase 1) — grafo temporal por usuário ---
    # Extração determinística (regex), sem LLM e sem embedding; o que não é
    # reconhecido como fato não entra. Escopo sempre o user_id do chamador.
    _spec("salvar_fato", "memoria", "Guarda fatos ditos pelo usuário (nome, cidade, preferências...)",
          salvar_fato,
          {"required": ["texto", "user_id"], "properties": {
              "texto": S, "user_id": S, "tipo": {**S, "default": ""}}}),
    _spec("buscar_memoria", "memoria", "Busca o que já se sabe do usuário sobre um assunto",
          buscar_memoria,
          {"required": ["consulta", "user_id"], "properties": {
              "consulta": S, "user_id": S, "limite": {**I, "default": 5}}}),
]

ACTIONS_COUNT = len(CATALOG)

CATEGORIES: dict[str, int] = {}
for _entry in CATALOG:
    CATEGORIES[_entry["category"]] = CATEGORIES.get(_entry["category"], 0) + 1
