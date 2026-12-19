"""
OMEGA DRAKON • CORE
Tecnologia que respira.
Módulo: integrations/notifier.py
Descrição: ProactiveNotifier (Fase 5, item 5.3) — notificações proativas do
           legado Nicky reimplementadas em stdlib (sem httpx): health check
           periódico, alertas de restart (EVENTO: um disparo por boot),
           LLM offline >threshold e disco acima do limite, com ANTI-SPAM
           (cooldown por alerta, padrão 1/h), sinks plugáveis (Telegram,
           log, stdout), Event Bus e estado persistido em arquivo
           (cooldowns e detecção de restart entre reinícios).
Interface Viva: Nicky Virthy
Arquiteto: Alex Projeti

Baseado em:
  - Nicky interfaces/notifier.py (ProactiveNotifier)
  - docs/NICKY_LEGACY_ANALYSIS.md §4.3 (health 60s, restart, LLM offline
    >5min, disco >85% 1 alerta/hora, anti-spam)
  - ROADMAP_ABSORCAO.md Fase 5, item 5.3

Decisões registradas (ver CHANGELOG):
  - Canal de envio plugável (sink) em vez de httpx acoplado ao Telegram:
    o ProactiveNotifier não conhece transporte; sinks recebem o texto
    formatado (ex: TelegramBot, log, stdout)
  - 'emit_after_s' por check: problemas persistentes (ex: LLM offline)
    só viram alerta depois de N segundos, como no legado (>5min)
  - Cooldown por chave de alerta (anti-spam): repetição respeita o
    intervalo configurado (padrão 3600s — 1 alerta/hora)
  - Alerta de restart é EVENTO, não condição (2026-10-16): um disparo
    por boot (`CheckResult.cooldown_s` = guarda de rajada de 300s), no
    lugar do anti-spam de 1/h — que atrasava o aviso do boot novo em até
    uma hora e fazia o alerta parecer repetitivo
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Awaitable, Callable, Optional, Protocol, Union

from core.logger import get_logger
from core.orchestrator import Orchestrator
from core.queda_energia import detectar_queda, resumo_queda
from core.supervision import CRASH_LOOP_RESTARTS, get_supervision
# Fonte única do bit de administração local do MAC (rastreio do vigia,
# 19/12): sem importar o módulo inteiro em cada linha do alerta.
from tools.monitor.network_watchdog import mac_aleatorizado

__signature__ = "OD // CORE"

log = get_logger("omega.integrations.notifier")

SEVERITY_OK = "ok"
SEVERITY_WARN = "warn"
SEVERITY_CRIT = "crit"

SEVERITY_EMOJI = {
    SEVERITY_OK: "🟢",
    SEVERITY_WARN: "🟡",
    SEVERITY_CRIT: "🔴",
}

DEFAULT_COOLDOWN_S = 3600.0  # 1 alerta/hora (anti-spam do legado)
# Guarda do alerta de `restart` (2026-10-16). Restart é EVENTO, não
# condição: a deduplicação é POR BOOT (um disparo por processo — ver
# `_restart_reported`), então o anti-spam de 1/hora só atrapalhava —
# medido em 16/10: os deploys 11:17/11:38/12:23 geraram 3 alertas, mas o
# 2º e o 3º saíram com 39 e 54 min de ATRASO (o cooldown de 1 h ficava
# armado pelo boot anterior) e isso parecia um push de hora em hora.
# Esta guarda curta existe só contra RAJADA de boots (Restart=on-failure
# + RestartSec=10 deixa o serviço reiniciando a cada ~10 s numa queda que
# não sobe); o sinal de crash loop tem sonda própria (`systemd:nrestarts`,
# warn >= 1 / crit >= 3, com o anti-spam de 1/hora).
RESTART_ALERT_GUARD_S = 300.0
DEFAULT_LLM_OFFLINE_S = 300.0  # 5 minutos
DEFAULT_DISK_THRESHOLD_PERCENT = 85.0
ALERT_TRACE_LIMIT = 100
# Ponte do /health (item 3.6 do TODO, 2026-10-16): um degraded do
# HealthMonitor vira alerta no Telegram. O atraso espelha o das tools —
# um restart/compose up legítimo derruba checks por poucos segundos.
HEALTH_DEGRADADO_APOS_S = 120.0
# Falhas que UMA SONDA DEDICADA deste notifier já grita (tool:*, llm,
# orchestrator, loop:*) — o agregado do /health só fala do que ninguém
# cobre (audit, metrics, database, mqtt, perception, auto_update...),
# senão o dono receberia a mesma queda duas vezes.
SAUDE_JA_COBERTA = (
    "tool_", "orchestrator", "llm", "loops", "memoria", "discos_usb",
)
# Pressão de memória é CONDIÇÃO, não evento: espera 120 s (mesma régua das
# tools) para um pico de swap durante um backup não gritar. Queda de disco
# USB é EVENTO e alerta no primeiro tick (o anti-spam de 1 h segura a
# repetição do mesmo disco).
HOST_EMITIR_APOS_S = 120.0
# Timeout do `systemctl show` (a sonda nunca pode travar o tick).
NRESTARTS_TIMEOUT_S = 5.0


@dataclass(slots=True)
class CheckResult:
    """Resultado de uma sonda (check) de saúde.

    Attributes:
        ok:          True quando tudo bem (nenhum alerta).
        detail:      Texto legível do estado atual.
        severity:    warn/crit quando `ok` é False.
        source:      Nome estável da sonda (ex: "llm", "disk:/").
        key:         Chave estável do problema (anti-spam). Padrão: source.
        emit_after_s: Tempo mínimo de persistência do problema antes de
                      virar alerta (ex: LLM offline só alerta após 5min).
        cooldown_s:  Anti-spam PRÓPRIO desta sonda — vence
                     `config.cooldowns`/`default_cooldown_s`. Usado pelo
                     alerta de EVENTO (`restart`): a dedupe é por boot e
                     aqui só entra a guarda de rajada.
    """

    ok: bool
    detail: str = ""
    severity: str = SEVERITY_WARN
    source: str = ""
    key: str = ""
    emit_after_s: float = 0.0
    cooldown_s: Optional[float] = None

    def __post_init__(self) -> None:
        if not self.key:
            self.key = self.source

    def is_problem(self) -> bool:
        return not self.ok


@dataclass(slots=True)
class Alert:
    """Um alerta emitido (depois do anti-spam).

    `ts` é o relógio MONOTÔNICO do notifier (serve ao anti-spam e ao
    emit_after_s); `wall` é `time.time()` carimbado na emissão e é o que
    a mensagem mostra — monotônico não é hora de parede (oTelegram já
    recebeu "(31/12 21:16)" por causa disso — conserto da 3.6, 16/10).
    """

    key: str
    severity: str
    title: str
    detail: str = ""
    source: str = ""
    ts: float = 0.0
    wall: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "severity": self.severity,
            "title": self.title,
            "detail": self.detail,
            "source": self.source,
            "ts": self.ts,
            "wall": self.wall,
        }


@dataclass(slots=True)
class NotifierMetrics:
    """Métricas acumuladas do notificador."""

    ticks: int = 0
    checks_run: int = 0
    problems: int = 0
    alerts_emitted: int = 0
    alerts_blocked: int = 0
    errors: int = 0

    def snapshot(self) -> dict[str, Any]:
        return {
            "ticks": self.ticks,
            "checks_run": self.checks_run,
            "problems": self.problems,
            "alerts_emitted": self.alerts_emitted,
            "alerts_blocked": self.alerts_blocked,
            "errors": self.errors,
        }


@dataclass(slots=True)
class NotifierConfig:
    """Configuração do ProactiveNotifier.

    Attributes:
        interval_s:             Pausa entre ticks do loop (health check).
        llm_offline_threshold_s: Tempo sem LLM até virar alerta (padrão 300).
        disk_threshold_percent: Percentual de disco que dispara alerta.
        disk_paths:             Caminhos monitorados (shutil.disk_usage).
        default_cooldown_s:     Anti-spam padrão entre alertas iguais.
        cooldowns:              Cooldown específico por chave de alerta.
        restart_alert_guard_s:  Guarda de rajada do alerta `restart` (que
                                é um disparo POR BOOT, não por hora) —
                                vence `cooldowns["restart"]`.
        state_file:             Persistência JSON opcional (pid/started_at +
                                cooldowns) para restart e anti-spam entre
                                reinícios. None = tudo em memória.
    """

    interval_s: float = 60.0
    llm_offline_threshold_s: float = DEFAULT_LLM_OFFLINE_S
    disk_threshold_percent: float = DEFAULT_DISK_THRESHOLD_PERCENT
    disk_paths: tuple[str, ...] = ("/",)
    default_cooldown_s: float = DEFAULT_COOLDOWN_S
    cooldowns: dict[str, float] = field(default_factory=dict)
    restart_alert_guard_s: float = RESTART_ALERT_GUARD_S
    state_file: Optional[Union[str, Path]] = None


# -- Contratos plugáveis ------------------------------------------------------

CheckOutcome = Union[CheckResult, list[CheckResult]]


class CheckFn(Protocol):
    """Sonda de saúde: sync ou async, resultado único ou múltiplo."""

    def __call__(
        self, notifier: "ProactiveNotifier",
    ) -> Union[CheckOutcome, Awaitable[CheckOutcome]]: ...


class SinkFn(Protocol):
    """Canal de envio: recebe o texto formatado do alerta (sync ou async)."""

    def __call__(self, text: str) -> Union[Any, Awaitable[Any]]: ...


# ---------------------------------------------------------------------------
# Sondas embutidas (assinatura CheckFn: recebem o notifier)
# ---------------------------------------------------------------------------

def _check_orchestrator(notifier: "ProactiveNotifier") -> CheckResult:
    if notifier.orchestrator is None:
        return CheckResult(
            ok=False,
            severity=SEVERITY_WARN,
            source="orchestrator",
            detail="Orchestrator não conectado ao notifier.",
        )
    return CheckResult(
        ok=True, source="orchestrator",
        detail="Orchestrator conectado.",
    )


def _check_llm(notifier: "ProactiveNotifier") -> CheckResult:
    if notifier.orchestrator is None:
        return CheckResult(
            ok=True, source="llm", detail="LLM não avaliável (sem orchestrator)."
        )
    available = [
        p for p in notifier.orchestrator.providers
        if ProactiveNotifier._provider_available(p)
    ]
    if available:
        notifier._problem_since.pop("llm:offline", None)
        return CheckResult(
            ok=True, source="llm",
            detail=f"{len(available)} provider(s) disponível(eis): "
                   f"{', '.join(ProactiveNotifier._provider_names(available))}.",
        )
    # Nenhum provider disponível — problema com latência (emit_after_s)
    return CheckResult(
        ok=False,
        severity=SEVERITY_CRIT,
        source="llm",
        key="llm:offline",
        detail="Nenhum provider de LLM disponível.",
        emit_after_s=notifier.config.llm_offline_threshold_s,
    )


def _check_disk(notifier: "ProactiveNotifier") -> list[CheckResult]:
    results: list[CheckResult] = []
    threshold = notifier.config.disk_threshold_percent
    for path in notifier.config.disk_paths:
        try:
            usage = shutil.disk_usage(path)
        except OSError as exc:  # path inexistente/sem permissão
            results.append(
                CheckResult(
                    ok=False, severity=SEVERITY_WARN, source=f"disk:{path}",
                    key="disk:unreadable",
                    detail=f"Falha ao medir disco de {path}: {exc}.",
                )
            )
            continue
        percent = (usage.used / usage.total) * 100.0 if usage.total else 0.0
        if percent >= threshold:
            severity = (
                SEVERITY_CRIT if percent >= threshold + 10.0 else SEVERITY_WARN
            )
            results.append(
                CheckResult(
                    ok=False, severity=severity, source=f"disk:{path}",
                    key=f"disk:high:{path}",
                    detail=(
                        f"Disco {path} em {percent:.1f}% "
                        f"(limite {threshold:.0f}%)."
                    ),
                )
            )
        else:
            results.append(
                CheckResult(
                    ok=True, source=f"disk:{path}",
                    detail=f"Disco {path} em {percent:.1f}%.",
                )
            )
    return results


def _check_loops(notifier: "ProactiveNotifier") -> list[CheckResult]:
    """Alerta quando um loop do núcleo cai e é reiniciado pela supervisão.

    Os loops do modo all rodam no MESMO processo e são isolados pelo launcher
    (`runtime.launcher._supervise`): a queda fica contida em vez de derrubar o
    core — mas precisa aparecer. Antes da supervisão (2026-09-15) ela era
    justamente o motivo de 89 restarts silenciosos do od-core.

    O anti-spam é o do notifier (1 alerta/hora por loop); a severidade sobe
    para `crit` quando o loop já reiniciou 3+ vezes (laço de falha).
    """
    resultados: list[CheckResult] = []
    for estado in get_supervision().evaluate():
        nome = estado["name"]
        if estado["degraded"]:
            queda = estado.get("last_kind") or "?"
            erro = (estado.get("last_error") or "").strip()
            sufixo = f": {erro}" if erro else ""
            acao = (
                f"reiniciado {estado['restarts']}x pela supervisão"
                if estado["restarts"]
                else "sem reinício automático"
            )
            # ex: "Loop telegram caiu (TimeoutError), reiniciado 1x pela
            #      supervisão: The read operation timed out."
            resultados.append(
                CheckResult(
                    ok=False,
                    severity=(
                        SEVERITY_CRIT
                        if estado["crash_loop"]
                        else SEVERITY_WARN
                    ),
                    source=f"loop:{nome}",
                    key=f"loop:{nome}",
                    detail=f"Loop {nome} caiu ({queda}), {acao}{sufixo}.",
                )
            )
        else:
            resultados.append(
                CheckResult(
                    ok=True,
                    source=f"loop:{nome}",
                    detail=(
                        f"Loop {nome} estável "
                        f"({estado['restarts']} reinício(s) acumulado(s))."
                    ),
                )
            )
    return resultados


def _check_restart(notifier: "ProactiveNotifier") -> CheckResult:
    """Restart = EVENTO pontual: **um disparo por boot**.

    O boot é a identidade do processo: `_restart_detected` é decidido no
    `__init__` (pid gravado no estado != pid de agora) e
    `_restart_reported` vira True na PRIMEIRA emissão — por mais ticks que
    o processo rode, ele não repete o aviso. O cooldown desta sonda é a
    guarda de rajada (`restart_alert_guard_s`, 300 s), NÃO o anti-spam de
    1 h: boot novo alerta no primeiro tick, mesmo que o boot anterior
    tenha alertado minutos antes (era o atraso medido em 16/10 — ver
    `RESTART_ALERT_GUARD_S`); boot em cima de boot espera a guarda vencer
    e ainda assim emite UMA vez.
    """
    if notifier._restart_detected and not notifier._restart_reported:
        # Boot recente + desligamento sem despedida no journal = queda de
        # energia provável (core/queda_energia.py). Restart do serviço dias
        # depois do boot não é anunciado como queda.
        detalhe = "Sistema foi reiniciado (PID mudou desde o último estado)."
        queda = detectar_queda()
        if queda:
            detalhe = resumo_queda(queda)
        return CheckResult(
            ok=False,
            severity=SEVERITY_WARN,
            source="restart",
            key="restart",
            detail=detalhe,
            cooldown_s=notifier.config.restart_alert_guard_s,
        )
    return CheckResult(ok=True, source="restart", detail="Sem reinício detectado.")


# Ferramentas fora só viram alerta depois de 120s: um `docker compose
# up -d` legítimo derruba a porta por 10-30s e não deve gritar.
TOOLS_EMITIR_APOS_S = 120.0


def _check_tools(notifier: "ProactiveNotifier") -> list[CheckResult]:
    """Alerta quando uma ferramenta do stack Nômade está fora.

    As 8 ferramentas ativas do docker/tools-compose.yaml (Kiwix, Stirling
    PDF, CyberChef...) eram invisíveis: o Stirling PDF ficou 1.917 restarts
    em crash loop e o Kiwix 763 antes de alguém abrir o servidor. Este
    probe mede o SERVIÇO respondendo em 127.0.0.1 (não o container
    "Up") — ver core/nomad_tools.py pelas decisões (status < 500 =
    viva; cache TTL 10s compartilhado com o /health).

    Anti-spam: o notifier (cooldown 1/hora por chave `tool:<nome>`) e o
    `emit_after_s` de 120s por ferramenta. `ok=True` no tick seguinte
    limpa o problema (mesma semântica do router).
    """
    monitor = notifier.nomad_tools
    if monitor is None:
        return []
    resultados: list[CheckResult] = []
    for estado in monitor.estado():
        nome = estado["nome"]
        if estado["ok"]:
            resultados.append(
                CheckResult(
                    ok=True,
                    source=f"tool:{nome}",
                    detail=estado["detail"],
                )
            )
        else:
            resultados.append(
                CheckResult(
                    ok=False,
                    severity=SEVERITY_WARN,
                    source=f"tool:{nome}",
                    key=f"tool:{nome}",
                    detail=f"Ferramenta fora — {estado['detail']}.",
                    emit_after_s=TOOLS_EMITIR_APOS_S,
                )
            )
    return resultados


def _check_memoria(notifier: "ProactiveNotifier") -> CheckResult:
    """Alerta quando a memória do host entra em pressão (02/12/2026).

    O travamento de 02/12 começou com `Under memory pressure` no journal às
    14:06 e parou todos os processos de usuário às 14:18; o dono só soube
    quando o PC congelou. A medição vem de `core/saude_host.py` (PSI de
    `/proc/pressure/memory` + RAM disponível + swap).

    `ok=True` no tick seguinte limpa a condição (mesma semântica das tools).
    """
    from core.saude_host import resumo_memoria

    r = resumo_memoria()
    if r["ok"]:
        return CheckResult(ok=True, source="memoria", detail=r["detail"])
    return CheckResult(
        ok=False,
        severity=SEVERITY_CRIT if r.get("nivel") == "crit" else SEVERITY_WARN,
        source="memoria",
        key="memoria:pressao",
        detail=f"Memória sob pressão — {r['detail']}.",
        emit_after_s=HOST_EMITIR_APOS_S,
    )


def _check_discos_usb(notifier: "ProactiveNotifier") -> list[CheckResult]:
    """Alerta quando um disco USB cai/erra I/O no boot atual (02/12/2026).

    O sdc (Seagate Expansion, /mnt/Arquivos) caiu três vezes entre 10:36 e
    10:47 e o journal do ext4 foi abortado; a única prova na época era a foto
    do monitor de 7". A sonda lê o journal do kernel (cache de 60 s em
    `core/saude_host.py`) e usa uma chave por dispositivo
    (`disco:usb:<dev>`) para o anti-spam de 1 h não esconder um segundo disco.

    Journal ilegível NÃO vira alarme: o resumo devolve `ok=True` com o motivo.
    """
    from core.saude_host import resumo_discos

    r = resumo_discos()
    if r["ok"]:
        return [CheckResult(ok=True, source="discos_usb", detail=r["detail"])]
    resultados: list[CheckResult] = []
    for disco in r.get("discos") or []:
        onde = f" ({disco['montagem']})" if disco.get("montagem") else ""
        resultados.append(
            CheckResult(
                ok=False,
                severity=SEVERITY_CRIT if disco.get("grave") else SEVERITY_WARN,
                source="discos_usb",
                key=f"disco:usb:{disco['dev']}",
                detail=(
                    f"Disco USB {disco['dev']}{onde} com falha: "
                    f"{disco['n']} evento(s) [{', '.join(disco['tipos'])}]. "
                    "Confira cabo/porta e faça backup do que estiver nele."
                ),
            )
        )
    # Defensivo: resumo fora do contrato não pode deixar o tick sem resultado.
    if not resultados:
        resultados.append(
            CheckResult(ok=True, source="discos_usb", detail=r["detail"])
        )
    return resultados


def _check_router(notifier: "ProactiveNotifier") -> CheckResult:
    """Alerta quando o roteador está fora (monitor do roteador detectou 'down').

    O monitor do roteador (tools/monitor/router_monitor.sh) escreve
    JSON-lines em ``<OD_LOG_DIR>/router_monitor.log`` a cada minuto.
    Esta sonda lê a **última linha** e verifica se ``status`` é ``down``.

    O monitor NÃO alerta sozinho — ele só registra no log. Esta sonda
    é a ponte entre o log e o notificador (Telegram/push).

    Anti-spam: cooldown padrão do notifier (1 hora por chave
    ``router:down``). Quando o roteador volta, ``ok=True`` limpa o
    problema no notifier.
    """
    log_dir = os.environ.get("OD_LOG_DIR", "logs")
    log_path = Path(log_dir) / "router_monitor.log"

    if not log_path.exists():
        return CheckResult(
            ok=True,
            source="router",
            detail="Monitor do roteador não configurado (log ausente).",
        )

    try:
        # Lê só os últimos 1 KB — uma linha típica tem ~200 bytes.
        with open(log_path, "rb") as fh:
            fh.seek(0, 2)
            size = fh.tell()
            if size == 0:
                return CheckResult(
                    ok=True,
                    source="router",
                    detail="Monitor do roteador: log vazio.",
                )
            fh.seek(max(0, size - 1024))
            chunk = fh.read().decode("utf-8", errors="replace")
            lines = chunk.strip().split("\n")
            last_line = lines[-1].strip()

        data = json.loads(last_line)
        status = data.get("status", "unknown")

        if status == "down":
            detail_msg = data.get("detail", "ping_failed")
            gateway = data.get("gateway", "?")
            return CheckResult(
                ok=False,
                severity=SEVERITY_WARN,
                source="router",
                key="router:down",
                detail=f"Roteador fora (gateway {gateway}: {detail_msg}).",
            )

        latency = data.get("latency_ms", "?")
        return CheckResult(
            ok=True,
            source="router",
            detail=f"Roteador OK (latência {latency}ms).",
        )
    except Exception as exc:
        return CheckResult(
            ok=True,
            source="router",
            detail=f"Monitor do roteador: erro ao ler log: {exc}.",
        )


def _visto_quando(iso: Optional[str]) -> str:
    """Instante ISO → frase curta de distância ('há 2 h 14 min', 'agora').

    Devolve '' quando o valor é vazio/ilegível — o alerta nunca quebra por
    causa de data ruim (o vigia já gravou 't' em teste e sem fuso em outro).
    """
    if not iso:
        return ""
    try:
        momento = datetime.fromisoformat(str(iso))
    except ValueError:
        return ""
    try:
        if momento.tzinfo is None:
            delta = datetime.now() - momento
        else:
            delta = datetime.now(momento.tzinfo) - momento
    except Exception:
        return ""
    total = int(delta.total_seconds())
    if total < 60:
        return "agora"
    minutos = total // 60
    if minutos < 60:
        return f"há {minutos} min"
    horas, resto = divmod(minutos, 60)
    if horas < 24:
        return f"há {horas} h {resto} min" if resto else f"há {horas} h"
    return f"há {horas // 24} d"


def _desde_curto(iso: Optional[str]) -> str:
    """'2026-11-16T18:09:50-03:00' → '16/11' (ou '' se ilegível)."""
    if not iso:
        return ""
    try:
        momento = datetime.fromisoformat(str(iso))
    except ValueError:
        return ""
    return f"{momento.day:02d}/{momento.month:02d}"


def _hora_curta(iso: Optional[str]) -> str:
    """'2026-12-13T11:32:00-03:00' → '13/12 11:32' (ou '' se ilegível).

    A HORA da entrada era o dado que faltava no alerta (ordem do dono,
    19/12: "saber hora que entrou na rede").
    """
    if not iso:
        return ""
    try:
        momento = datetime.fromisoformat(str(iso))
    except ValueError:
        return ""
    return (
        f"{momento.day:02d}/{momento.month:02d} "
        f"{momento.hour:02d}:{momento.minute:02d}"
    )


def formata_dispositivo(pendente: dict) -> str:
    """Uma linha de pendente para o alerta do dono (função pura, testada).

    O texto antigo era só ``MAC (fabricante, ip)`` — o dono não sabia se o
    aparelho ainda estava na rede nem quando foi visto por último (ordem
    dele, 19/11: "não diz se o dispositivo ainda está conectado").

    Sem o campo ``conectado`` (linha de estado gravada pelo vigia antes
    desta versão) a função NÃO afirma status nenhum — manda o dado que
    existe em vez de chutar. Mesma regra para o rastreio novo (19/12):
    ``entradas``/``ultima_entrada`` ausentes caem no ``desde`` e o aviso
    continua saindo do jeito antigo; ``silenciado`` só entra quando a
    projeção rica o manda — o MAC aleatorizado, não: sai do próprio MAC.
    """
    mac = str(pendente.get("mac") or "?")
    fab = pendente.get("fabricante") or "?"
    ip = pendente.get("ip") or "?"
    nome = str(pendente.get("nome") or "").strip()
    rotulo = f"{mac} ({fab}, {ip})"
    if nome:
        rotulo = f"{mac} — {nome} ({fab}, {ip})"
    partes = [rotulo]
    conectado = pendente.get("conectado")
    if conectado is True:
        partes.append("conectado agora")
    elif conectado is False:
        visto = _visto_quando(pendente.get("ultima_vez"))
        partes.append(f"fora da rede · visto {visto}" if visto
                      else "fora da rede")
    # Rastreio (19/12): quantas vezes entrou + a HORA da entrada atual;
    # voltou depois de sair vira "3ª entrada · entrou 19/12 02:44".
    entradas = int(pendente.get("entradas") or 1)
    entrou = _hora_curta(pendente.get("ultima_entrada"))
    desde = _desde_curto(pendente.get("desde"))
    if entradas > 1 and entrou:
        partes.append(f"{entradas}ª entrada · entrou {entrou}")
    elif entrou or desde:
        partes.append(f"pendente desde {entrou or desde}")
    if pendente.get("silenciado"):
        partes.append("🔇 silenciado >24h (sem aviso)")
    # Bit de administração local calculado do PRÓPIO MAC (fonte única no
    # vigia) — funciona até em linha de estado gravada antes desta versão.
    if mac_aleatorizado(mac):
        partes.append("MAC aleatorizado (celular)")
    return " · ".join(partes)


# Onde responder: hoje existem exatamente estes dois caminhos (o alerta
# prometia 'Responda quando reconhecer' sem dizer onde — lacuna apontada
# pelo dono em 19/11 e fechada com o painel /admin + o intent do chat).
ONDE_RESPONDER = (
    "Responda no painel /admin → seção Vigia da Rede (botões Reconhecer/"
    "Bloquear) ou digite no chat: 'reconhece o dispositivo'."
)


def _check_network(notifier: "ProactiveNotifier") -> CheckResult:
    """Vigia da Rede (tools/monitor/network_watchdog.py) — dispositivo novo
    e eventos de segurança na LAN.

    O vigia escreve JSON-lines em ``<OD_LOG_DIR>/network_watchdog.log`` e a
    **última linha** é sempre o estado corrente (``tipo="estado"``), no
    mesmo espelho do ``router_monitor`` (contrato documentado no módulo do
    vigia). Esta sonda lê os últimos KB, localiza essa linha e traduz
    pendências em alerta:

    - ``pendentes_novos`` (MAC fora do inventário) → ``net:dispositivo-novo``
      (WARN; repete a cada cooldown enquanto o dono não reconhecer — é o
      lembrete pedido: "avise se alguém tentar invadir"). Cada pendente é
      formatado por ``formata_dispositivo`` com **status de conexão**,
      **última vista**, **desde quando** pendente, **quantas vezes entrou**
      e **a que horas** (projeção rica do vigia) e o texto aponta **onde
      responder** (painel /admin ou o chat) — o "Responda quando
      reconhecer" antigo não tinha canal nenhum;
    - pendente **silenciado** (janela de 24h desde a entrada venceu —
      ordem do dono, 19/12) fica DE FORA do alerta: some do Telegram,
      continua no /admin e volta a avisar sozinho quando reaparecer;
    - ``pendentes_seguranca`` (login errado/DoS/bloqueio no roteador,
      Failed password/Invalid user no sshd) → ``net:seguranca``;
    - sem pendências → ok com o resumo de dispositivos ativos.

    Sem log (vigia ainda não instalado) → ok, como no ``_check_router``.
    """
    log_dir = os.environ.get("OD_LOG_DIR", "logs")
    log_path = Path(log_dir) / "network_watchdog.log"

    if not log_path.exists():
        return CheckResult(
            ok=True,
            source="network",
            detail="Vigia da Rede não configurado (log ausente).",
        )

    try:
        with open(log_path, "rb") as fh:
            fh.seek(0, 2)
            size = fh.tell()
            if size == 0:
                return CheckResult(
                    ok=True, source="network",
                    detail="Vigia da Rede: log vazio.",
                )
            fh.seek(max(0, size - 8192))
            chunk = fh.read().decode("utf-8", errors="replace")

        estado: Optional[dict] = None
        for linha in reversed(chunk.strip().split("\n")):
            try:
                dados = json.loads(linha)
            except Exception:
                continue
            if dados.get("tipo") == "estado":
                estado = dados
                break

        if estado is None:
            return CheckResult(
                ok=True, source="network",
                detail="Vigia da Rede: ainda sem linha de estado.",
            )

        pendentes_novos = estado.get("pendentes_novos") or []
        # Silêncio de 24h (ordem do dono, 19/12): pendente cuja janela de
        # alerta venceu some do Telegram — continua no /admin como
        # "silenciado" e volta a avisar sozinho quando reaparecer.
        pendentes_ativos = [
            p for p in pendentes_novos if not p.get("silenciado")
        ]
        silenciados = len(pendentes_novos) - len(pendentes_ativos)
        if pendentes_ativos:
            resumos = [
                formata_dispositivo(p) for p in pendentes_ativos[:3]
            ]
            extra = (
                f" +{len(pendentes_ativos) - 3} outro(s)"
                if len(pendentes_ativos) > 3 else ""
            )
            nota_sil = (
                f" · {silenciados} silenciado(s) >24h (voltam quando "
                f"reaparecerem)" if silenciados else ""
            )
            return CheckResult(
                ok=False,
                severity=SEVERITY_WARN,
                source="network",
                key="net:dispositivo-novo",
                detail=(
                    f"Dispositivo(s) desconhecido(s) na rede: "
                    f"{'; '.join(resumos)}{extra}{nota_sil}. "
                    f"{ONDE_RESPONDER}"
                ),
            )

        pendentes_seg = estado.get("pendentes_seguranca") or []
        if pendentes_seg:
            ultima = pendentes_seg[-1]
            return CheckResult(
                ok=False,
                severity=SEVERITY_WARN,
                source="network",
                key="net:seguranca",
                detail=(
                    f"{len(pendentes_seg)} evento(s) de segurança "
                    f"pendente(s) — última: "
                    f"[{ultima.get('origem', '?')}] "
                    f"{str(ultima.get('msg', '?'))[:140]}. "
                    f"Para reconhecer, use o botão no Painel do app/admin ou "
                    f"responda no chat: 'reconhece a segurança'."
                ),
            )

        ativos = estado.get("conhecidos_ativos", "?")
        detalhe = (
            f"Rede sob vigia — {ativos} dispositivo(s) conhecido(s) "
            f"ativo(s)."
        )
        if silenciados:
            detalhe += (
                f" {silenciados} pendente(s) silenciado(s) >24h — sem "
                f"aviso; voltam ao alerta quando reaparecerem."
            )
        return CheckResult(ok=True, source="network", detail=detalhe)
    except Exception as exc:
        return CheckResult(
            ok=True,
            source="network",
            detail=f"Vigia da Rede: erro ao ler log: {exc}.",
        )


def nrestarts_do_systemd(unit: str) -> Optional[int]:
    """NRestarts da unit do systemd — o contador de restart AUTOMÁTICO.

    `NRestarts` só sobe quando o systemd ressuscita o serviço depois de
    uma queda anormal (Restart=on-failure): um `systemctl restart`
    manual zera o contador. É exatamente o sinal que hoje não alerta
    ninguém — o od-core pode cair e voltar sozinho que o dono só vê o
    PID novo no próximo deploy.

    Devolve None quando o ambiente não é systemd (sem binário, sem
    bus, valor não numérico): desconhecido NUNCA vira alerta — a sonda
    responde ok e o tick continua.
    """
    try:
        proc = subprocess.run(
            ["systemctl", "--user", "show", unit,
             "-p", "NRestarts", "--value"],
            capture_output=True,
            text=True,
            timeout=NRESTARTS_TIMEOUT_S,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    texto = (proc.stdout or "").strip()
    return int(texto) if texto.isdigit() else None


async def _check_nrestarts(notifier: "ProactiveNotifier") -> CheckResult:
    """Alerta quando o systemd reinicia o serviço sozinho (queda anormal).

    A leitura roda em thread (`asyncio.to_thread`) — subprocess não pode
    prender o event loop dos outros loops. `nrestarts_fn` é injetável
    (launcher passa `nrestarts_do_systemd(unit)`; testes passam um fake);
    None = sonda desligada (fora do systemd / OD_NOTIFIER_NRESTARTS=0).
    """
    fn = notifier.nrestarts_fn
    if fn is None:
        return CheckResult(
            ok=True, source="systemd",
            detail="NRestarts: sonda desligada (fora do systemd).",
        )
    try:
        valor = await asyncio.to_thread(fn)
    except Exception as exc:  # pragma: no cover — systemd indisponível
        return CheckResult(
            ok=True, source="systemd",
            detail=f"NRestarts indisponível ({type(exc).__name__}).",
        )
    if valor is None:
        # Sem dado conclusivo (fora do systemd / leitura vazia): não
        # grita e também NÃO dá baixa no problema — a baixa só vem de
        # uma leitura 0 de verdade (próximo tick com systemd respondendo).
        return CheckResult(
            ok=True, source="systemd",
            detail="NRestarts indisponível (sem systemd neste ambiente).",
        )
    if int(valor) <= 0:
        # Mesmo padrão de `_check_llm`: o resultado ok limpa o problema
        # pela chave EXATA (o default da sonda seria só "systemd").
        notifier._problem_since.pop("systemd:nrestarts", None)
        return CheckResult(
            ok=True, source="systemd",
            detail="NRestarts=0 (nenhum restart automático).",
        )
    total = int(valor)
    return CheckResult(
        ok=False,
        severity=(
            SEVERITY_CRIT if total >= CRASH_LOOP_RESTARTS else SEVERITY_WARN
        ),
        source="systemd",
        key="systemd:nrestarts",
        detail=(
            f"{notifier.unidade} reiniciado {total}x pelo systemd "
            f"(queda anormal — NRestarts={total})."
        ),
    )


async def _check_health(notifier: "ProactiveNotifier") -> list[CheckResult]:
    """Ponte do /health (HealthMonitor) para o Telegram — item 3.6.

    O ProactiveNotifier vive no mesmo processo do HealthMonitor mas não o
    conhecia: um degraded do /health (audit, metrics, database, mqtt,
    perception, auto_update, supply_depot...) acontecia sem ninguém
    gritar — o precedente é o Stirling PDF com 1.917 restarts e o Kiwix
    com 763 antes de a DECISÃO FINAL 12/10 medir o stack.

    Regras (todas medidas contra os 20 checks reais de produção):
      * `health_monitor` None → sonda fora (lista vazia, padrão da casa);
      * falhas já cobertas por sonda dedicada (SAUDE_JA_COBERTA) não
        disparam o agregado — o dedupe impede mensagem dupla;
      * `down` (check crítico) grita na hora (crit);
      * `degraded` espera HEALTH_DEGRADADO_APOS_S para não gritar com o
        transitório de um restart/compose up;
      * check com `transitorio: true` (container/broker subindo na janela de
        boot — ver `observability/health.py`) não conta como falha: o /health
        já separou, e gritar no boot seria alarme falso.
    Roda por ÚLTIMO no tick de propósito: as tools já encheram o cache
    de 10s que o HealthMonitor compartilha com a sonda `tool:*`.
    """
    monitor = notifier.health_monitor
    if monitor is None:
        return []
    aggregate = await monitor.health()
    checks = aggregate.get("checks") or {}
    falhas = {
        nome: item for nome, item in checks.items()
        if not item.get("ok") and not item.get("transitorio")
    }
    if not falhas:
        _limpar_saude(notifier)
        return [
            CheckResult(
                ok=True, source="health",
                detail=f"/health {aggregate.get('status', 'up')} "
                       f"({len(checks)} checks).",
            )
        ]
    novas = {
        nome: item for nome, item in falhas.items()
        if not nome.startswith(SAUDE_JA_COBERTA)
    }
    if not novas:
        _limpar_saude(notifier)
        return [
            CheckResult(
                ok=True, source="health",
                detail=f"/health {aggregate.get('status')} com falhas já "
                       f"cobertas por sondas dedicadas "
                       f"({', '.join(sorted(falhas))}).",
            )
        ]
    status = str(aggregate.get("status") or "degraded")
    criticas = [n for n, i in novas.items() if i.get("critical")]
    if criticas:
        status = "down"  # check não-crítico não derruba o agregado (contrato)
    nomes = ", ".join(sorted(novas)[:6])
    chave = f"health:{status}"
    # Uma chave de saúde por vez: transição degraded→down (ou o volta)
    # não deixa entrada zumbi em active_problems.
    outro = "health:down" if chave == "health:degraded" else "health:degraded"
    notifier._problem_since.pop(outro, None)
    return CheckResult(
        ok=False,
        severity=SEVERITY_CRIT if status == "down" else SEVERITY_WARN,
        source="health",
        key=chave,
        detail=(
            f"/health {status}: {len(falhas)} check(s) fora — {nomes}"
            f"{'…' if len(novas) > 6 else ''}."
        ),
        emit_after_s=(
            0.0 if status == "down" else HEALTH_DEGRADADO_APOS_S
        ),
    )


def _limpar_saude(notifier: "ProactiveNotifier") -> None:
    """Baixa das duas chaves de saúde (o ok da sonda traz key='health')."""
    notifier._problem_since.pop("health:degraded", None)
    notifier._problem_since.pop("health:down", None)


# ---------------------------------------------------------------------------
# ProactiveNotifier
# ---------------------------------------------------------------------------

class ProactiveNotifier:
    """Health check periódico + alertas proativos com anti-spam.

    Uso típico:
        notifier = ProactiveNotifier(orchestrator, config=..., sinks=[send])
        notifier.start()  # thread com loop próprio
        ...
        notifier.stop()
    """

    def __init__(
        self,
        orchestrator: Optional[Orchestrator] = None,
        *,
        config: Optional[NotifierConfig] = None,
        sinks: Optional[list[SinkFn]] = None,
        checks: Optional[list[CheckFn]] = None,
        event_bus: Any = None,
        clock: Optional[Callable[[], float]] = None,
        nomad_tools: Any = None,
        health_monitor: Any = None,
        nrestarts_fn: Optional[Callable[[], Optional[int]]] = None,
        unidade: str = "od-core.service",
    ) -> None:
        self.orchestrator = orchestrator
        self.config = config or NotifierConfig()
        self.event_bus = event_bus
        # Monitor das ferramentas do stack Nômade (core/nomad_tools.py) —
        # injetado pelo launcher; None = sonda desligada (OD_NOMAD_TOOLS=0
        # ou testes sem stack).
        self.nomad_tools = nomad_tools
        # HealthMonitor do /health (observability/health.py) — injetado
        # pelo launcher; None = ponte desligada (OD_NOTIFIER_HEALTH=0).
        self.health_monitor = health_monitor
        # Leitor de NRestarts do systemd (integrations.notifier.
        # nrestarts_do_systemd) — injetado pelo launcher; None = sonda
        # desligada (fora do systemd / OD_NOTIFIER_NRESTARTS=0).
        self.nrestarts_fn = nrestarts_fn
        self.unidade = unidade
        self._clock = clock or time.monotonic
        self._sinks: list[SinkFn] = list(sinks or [])
        self._checks: list[CheckFn] = (
            list(checks) if checks is not None else self._default_checks()
        )
        self.metrics = NotifierMetrics()
        self._closed = False
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.RLock()
        self._pid = os.getpid()
        self.started_at = self._clock()
        self._last_alerts: dict[str, float] = {}  # key -> clock do envio
        self._problem_since: dict[str, float] = {}  # key -> clock do início
        self._alerts: deque[Alert] = deque(maxlen=ALERT_TRACE_LIMIT)
        # Estado persistido (restart + cooldowns entre processos)
        self._state: dict[str, Any] = self._load_state() or {}
        persisted_alerts = self._state.get("last_alerts") or {}
        agora = self._clock()
        for chave, valor in persisted_alerts.items():
            quando = float(valor)
            # Veneno de boot anterior (incidente 11/09 → 16/10/2026): o
            # monotônico gravado no boot velho fica MAIOR que o do boot
            # novo e o anti-spam `(now - last) < cooldown` via um delta
            # NEGATIVO — bloqueava `restart` e `llm:offline` para sempre
            # (35 dias sem alerta; prova em iniciar/2026-10-16_conversa_
            # omegadrakon.md §4). Timestamp futuro nunca é válido =>
            # descartado aqui; o _save_state() deste __init__ regrava o
            # arquivo limpo. Folga de 10 ms cobre o round(v, 3) do save
            # com relógio congelado nos testes (erro máx. 0,5 ms).
            if quando <= agora + 0.01:
                self._last_alerts[str(chave)] = quando
        self._restart_detected = self._detect_restart()
        self._restart_reported = False
        if self.config.state_file is not None:
            self._save_state()

    # -- Lifecycle ------------------------------------------------------------

    def add_sink(self, sink: SinkFn) -> None:
        with self._lock:
            self._sinks.append(sink)

    def start(self) -> threading.Thread:
        """Sobe o loop de ticks em thread daemon (runtime)."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return self._thread
            self._closed = False
            self._thread = threading.Thread(
                target=self._run_loop, daemon=True
            )
            self._thread.start()
            return self._thread

    def _run_loop(self) -> None:
        try:
            asyncio.run(self.run())
        except Exception as exc:  # pragma: no cover — loop interno
            with self._lock:
                self.metrics.errors += 1
            log.error("Loop do notifier encerrado", error=type(exc).__name__)

    def stop(self) -> None:
        with self._lock:
            self._closed = True

    def close(self) -> None:
        self.stop()

    # -- Checks embutidos -----------------------------------------------------

    def _default_checks(self) -> list[CheckFn]:
        checks: list[CheckFn] = [
            _check_orchestrator,
            _check_llm,
            _check_disk,
            _check_memoria,
            _check_discos_usb,
            _check_loops,
            _check_restart,
            _check_router,
            _check_network,
        ]
        if self.nomad_tools is not None:
            checks.append(_check_tools)
        if self.nrestarts_fn is not None:
            checks.append(_check_nrestarts)
        if self.health_monitor is not None:
            # Por último de propósito: as tools já preenchemem o cache
            # de 10s que o HealthMonitor compartilha com o `tool_*`.
            checks.append(_check_health)
        return checks

    # -- Pipeline do tick -----------------------------------------------------

    async def tick(self) -> list[Alert]:
        """Roda todas as sondas e emite alertas (com anti-spam).

        Returns:
            Alertas efetivamente emitidos neste tick.
        """
        with self._lock:
            self.metrics.ticks += 1
        emitted: list[Alert] = []
        for check in self._checks:
            try:
                outcome = check(self)
                if isinstance(outcome, Awaitable):
                    outcome = await outcome
                results = (
                    outcome if isinstance(outcome, list) else [outcome]
                )
            except Exception as exc:  # pragma: no cover — sonda quebrou
                with self._lock:
                    self.metrics.errors += 1
                log.error("Check falhou", check=repr(check), error=str(exc))
                continue
            with self._lock:
                self.metrics.checks_run += len(results)
            for result in results:
                await self._consume_result(result, emitted)
        return emitted

    async def _consume_result(
        self, result: CheckResult, emitted: list[Alert]
    ) -> None:
        with self._lock:
            if result.ok:
                self._problem_since.pop(result.key, None)
                return
            self.metrics.problems += 1
            now = self._clock()
            since = self._problem_since.setdefault(result.key, now)
            if result.emit_after_s > 0 and (now - since) < result.emit_after_s:
                return  # problema ainda abaixo do threshold de alerta
            # Anti-spam: cooldown PRÓPRIO da sonda (alerta de evento, ex:
            # restart) ou o do config por chave/padrão
            cooldown = (
                result.cooldown_s
                if result.cooldown_s is not None
                else self.config.cooldowns.get(
                    result.key, self.config.default_cooldown_s
                )
            )
            last = self._last_alerts.get(result.key)
            if last is not None and (now - last) < cooldown:
                self.metrics.alerts_blocked += 1
                return
            alert = Alert(
                key=result.key,
                severity=result.severity,
                title=result.source,
                detail=result.detail,
                source=result.source,
                ts=now,
            )
            await self._emit(alert, now)
            emitted.append(alert)

    async def _emit(self, alert: Alert, now: float) -> None:
        self._last_alerts[alert.key] = now
        alert.wall = time.time()  # hora de parede p/ a mensagem (ver Alert)
        self._alerts.append(alert)
        self.metrics.alerts_emitted += 1
        if alert.key == "restart":
            self._restart_reported = True
        text = self.format_alert(alert)
        log.warn(
            "Alerta proativo",
            key=alert.key,
            severity=alert.severity,
            detail=alert.detail,
        )
        for sink in self._sinks:
            try:
                out = sink(text)
                if isinstance(out, Awaitable):
                    await out
            except Exception as exc:  # pragma: no cover — sink quebrou
                self.metrics.errors += 1
                log.error("Sink falhou", error=str(exc))
        if self.event_bus is not None:
            try:
                await self.event_bus.publish(_make_event(alert))
            except RuntimeError:  # pragma: no cover — sem loop ativo
                log.warn("Event bus indisponível — alerta só logado.")
        if self.config.state_file is not None:
            self._save_state()

    # -- Loop de execução -----------------------------------------------------

    async def run(
        self,
        interval: Optional[float] = None,
        max_ticks: Optional[int] = None,
    ) -> int:
        """Loop de health check: tick a cada `interval` até stop()/limite.

        Returns:
            Número de ticks executados.
        """
        pause = interval if interval is not None else self.config.interval_s
        ticks = 0
        while not self._closed:
            await self.tick()
            ticks += 1
            if max_ticks is not None and ticks >= max_ticks:
                break
            await asyncio.sleep(pause)
        return ticks

    # -- Saúde e introspecção -------------------------------------------------

    async def health(self) -> dict[str, Any]:
        """Roda as sondas e devolve o estado atual (sem emitir alertas)."""
        checks: dict[str, Any] = {}
        for check in self._checks:
            try:
                outcome = check(self)
                if isinstance(outcome, Awaitable):
                    outcome = await outcome
                results = outcome if isinstance(outcome, list) else [outcome]
            except Exception as exc:  # pragma: no cover
                results = [
                    CheckResult(
                        ok=False, severity=SEVERITY_CRIT,
                        source=repr(check),
                        detail=f"erro na sonda: {exc}",
                    )
                ]
            for result in results:
                checks[result.key] = {
                    "ok": result.ok,
                    "severity": SEVERITY_OK if result.ok else result.severity,
                    "detail": result.detail,
                }
        overall = all(item["ok"] for item in checks.values())
        return {
            "ok": overall,
            "status": SEVERITY_OK if overall else SEVERITY_WARN,
            "checks": checks,
            "ts": self._clock(),
        }

    def snapshot(self) -> dict[str, Any]:
        """Estado acumulado (sem rodar sondas)."""
        with self._lock:
            return {
                "started_at": self.started_at,
                "pid": self._pid,
                "checks": [getattr(c, "__name__", repr(c)) for c in self._checks],
                "sinks": len(self._sinks),
                "metrics": self.metrics.snapshot(),
                "active_problems": sorted(self._problem_since),
                "last_alerts": {
                    k: round(v, 3) for k, v in self._last_alerts.items()
                },
            }

    def history(self) -> list[dict[str, Any]]:
        with self._lock:
            return [a.to_dict() for a in self._alerts]

    def dump(self) -> dict[str, Any]:
        data = self.snapshot()
        data["alerts"] = self.history()
        return data

    @staticmethod
    def format_alert(alert: Alert) -> str:
        emoji = SEVERITY_EMOJI.get(alert.severity, "•")
        # `wall` primeiro: `ts` é monotônico (não é hora de parede).
        quando = alert.wall or alert.ts
        when = time.strftime(
            "%d/%m %H:%M:%S", time.localtime(quando)
        ) if quando else "-"
        title = alert.title or alert.key
        detail = f" — {alert.detail}" if alert.detail else ""
        return f"{emoji} [{alert.severity.upper()}] {title}{detail} ({when})"

    # -- Estado persistido ----------------------------------------------------

    def _load_state(self) -> Optional[dict[str, Any]]:
        path = self._state_path()
        if path is None or not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            log.warn("State do notifier ilegível — ignorado.")
            return None

    def _save_state(self) -> None:
        path = self._state_path()
        if path is None:
            return
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            data = {
                "pid": self._pid,
                "started_at": self.started_at,
                "last_alerts": {
                    k: round(v, 3) for k, v in self._last_alerts.items()
                },
            }
            tmp = path.with_suffix(".tmp")
            tmp.write_text(
                json.dumps(data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            tmp.replace(path)
        except OSError as exc:  # pragma: no cover — sem permissão
            log.warn("State do notifier não pôde ser salvo", error=str(exc))

    def _state_path(self) -> Optional[Path]:
        if self.config.state_file is None:
            return None
        return Path(self.config.state_file)

    def _detect_restart(self) -> bool:
        if not self._state:
            return False  # primeira execução (baseline criado)
        previous_pid = self._state.get("pid")
        if previous_pid is not None:
            return int(previous_pid) != self._pid
        # Estado antigo sem pid: compara o timestamp de início
        previous_started = self._state.get("started_at")
        return bool(
            previous_started is not None
            and abs(float(previous_started) - self.started_at) > 1.0
        )

    # -- Helpers --------------------------------------------------------------

    @staticmethod
    def _provider_available(provider: Any) -> bool:
        available = getattr(provider, "is_available", None)
        if available is None:
            return True  # sem sonda declarada, considera disponível
        try:
            return bool(available())
        except Exception:  # pragma: no cover — sonda quebrou
            return False

    @staticmethod
    def _provider_names(providers: list[Any]) -> list[str]:
        return [
            getattr(p, "name", "") or type(p).__name__ for p in providers
        ]


def _make_event(alert: Alert) -> Any:
    """Evento do bus (import tardio evita dependência pesada no módulo)."""
    from core.event_bus import Event

    return Event(
        topic="notifier.alert",
        data=alert.to_dict(),
        source="notifier",
    )