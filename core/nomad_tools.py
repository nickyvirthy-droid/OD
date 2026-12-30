"""
OMEGA DRAKON • CORE
Tecnologia que respira.
Módulo: core/nomad_tools.py
Descrição: Saúde das ferramentas do stack Nômade (DECISÃO FINAL 12/10) —
           as 9 ferramentas ativas do docker/tools-compose.yaml monitoradas
           pelo od-core. O Homebox saiu do catálogo em 2026-10-17 (dia do
           desligamento, decisão do dono) e VOLTOU no mesmo dia no v1.38.0
           com uso definido (inventário do dono) — o monitor o reencaixou
           aqui no v1.39.0 (bug achado pelo formato Órion: stats dizia 8/8
           com 9 serviços no ar). Antes desta peça (2026-10-15) nenhuma
           delas era observada: o Stirling PDF ficou 1.917 restarts em crash
           loop e o Kiwix 763 antes de alguém abrir o servidor — o alerta só
           chegou quando a falha já tinha dias.

           - `FERRAMENTAS_NOMAD`: catálogo fixo das 9 (nome, porta local,
             caminho, descrição) — portas conferidas no docker inspect
             (bind 127.0.0.1).
           - `NomadToolsMonitor`: sonda HTTP por ferramenta (stdlib puro,
             http.client) com cache TTL curto — o notifier (tick 60s) e o
             /health podem ler as 9 sem repetir rede dentro da janela.
             Semântica: status < 500 = viva (200/302/401 são vida — auth
             é sinal de serviço no ar); >= 500, timeout ou conexão
             recusada = fora.
           - Contrato do HealthMonitor (check por ferramenta,
             critical=False — nunca derruba o /health) e resumo para o
             /dashboard/stats + sonda do ProactiveNotifier (alerta no
             Telegram quando uma ferramenta cai, com emit_after_s para
             não gritar durante um `compose up` de 20s).
           - `OD_NOMAD_TOOLS=0` desliga (decidido no launcher, onde o
             .env é a fonte).
Interface Viva: Nicky Virthy
Arquiteto: Alex Projeti

Baseado em:
  - docker/tools-compose.yaml (as 9 ferramentas ativas)
  - docs/ANALISE_PROJECT_NOMAD.md § DECISÃO FINAL 12/10 ("integrar
    healthchecks dos tools no /health do OD")
  - observability/health.py (contrato de check não-crítico)
  - integrations/notifier.py (padrão das sondas _check_*)

Decisões registradas (ver CHANGELOG):
  - Probe HTTP em vez de `docker inspect` do health status: mede o
    SERVIÇO respondendo (o que importa pro dono), não o container
    "Up" — 4 ferramentas nem têm healthcheck no compose (Up não é
    "funcionando")
  - Status < 500 = viva: Calibre Web responde 302 na raiz (redirect do
    login) e Vaultwarden 401 em rota protegida — recusar esses seria
    alerta falso eterno
  - Cache TTL 10s: notifier e /health compartilham a mesma sondagem na
    janela — 9 probes/min no máximo, nunca 9 por leitura
  - emit_after_s 120 no notifier: um `docker compose up -d` legítimo
    derruba a porta por 10-30s; só persistência vira alerta
  - Estacionada ≠ fora (02/12, pedido do dono 30/11): quando a porta não
    responde, o estado do container (`compose ps -a`, cache TTL) decide —
    `exited` é parada por decisão do dono (`compose stop`) e vira
    `estacionada` (ok no /health, sem alerta no Telegram); crash não fica
    em `exited` porque `restart: unless-stopped` religa, e docker
    indisponível (`desconhecido`) nunca é confundido com estacionada
"""

from __future__ import annotations

import http.client
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional

from core.logger import get_logger

__signature__ = "OD // CORE"

log = get_logger("omega.core.nomad_tools")

# Sondagem: porta fechada / timeout contam como "fora"; qualquer status
# HTTP < 500 é vida (auth-walled e redirect são serviço no ar).
TIMEOUT_PADRAO_S = 2.0
CACHE_TTL_S = 10.0

# Nome do check no /health por ferramenta (ex.: tool_kiwix).
PREFIXO_CHECK = "tool_"

# Estados do `docker compose ps -a` que significam "parada por decisão do
# dono" (pedido de 30/11: ferramenta estacionada de propósito não deve
# deixar o /health degraded nem mandar "Ferramenta fora" no Telegram).
# Crash NÃO cai aqui: com `restart: unless-stopped` o docker religa sozinho,
# então container que FICA em `exited` foi parado à mão (`compose stop`).
# Docker indisponível devolve `desconhecido` e nunca é confundido com isto.
ESTADOS_ESTACIONADA = frozenset({"exited"})


@dataclass(frozen=True, slots=True)
class FerramentaNomad:
    """Uma ferramenta do stack Nômade monitorada.

    Attributes:
        nome:      Identificador estável (ex.: "stirling-pdf").
        porta:     Porta local em 127.0.0.1 (bind do compose).
        caminho:   Caminho da sonda (default "/").
        descricao: Texto curto para o painel.
        rotulo:    Nome padronizado do painel: "Português (Ferramenta)"
                   (ex.: "Inventário (HomeBox)") — igual no menu e nas
                   pílulas (ordem do dono, 30/12).
    """

    nome: str
    porta: int
    caminho: str = "/"
    descricao: str = ""
    rotulo: str = ""

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.porta}{self.caminho}"

    @property
    def nome_check(self) -> str:
        """Nome canônico no HealthMonitor (hífen vira underscore)."""
        return f"{PREFIXO_CHECK}{self.nome.replace('-', '_')}"


# As 9 ferramentas ativas da DECISÃO FINAL (portas conferidas no docker
# inspect — bind 127.0.0.1; caminhos medidos ao vivo em 15/10). O Homebox
# saiu em 17/10 (compose comentado) e voltou no mesmo dia (v1.38.0, uso
# definido do dono) — reencaixado aqui no v1.39.0.
FERRAMENTAS_NOMAD: tuple[FerramentaNomad, ...] = (
    FerramentaNomad("kiwix", 8090, "/", "Wikipédia offline (ZIM 14,4 GB)",
                    "Wikipédia offline (Kiwix)"),
    FerramentaNomad("cyberchef", 8100, "/",
                    "Ferramentas de dados (~300 operações)",
                    "Dados (CyberChef)"),
    FerramentaNomad("it-tools", 8430, "/", "Utilitários de dev",
                    "Utilitários de dev (IT-Tools)"),
    FerramentaNomad("flatnotes", 8200, "/", "Caderno Markdown",
                    "Caderno (FlatNotes)"),
    FerramentaNomad("stirling-pdf", 8400, "/", "50+ ferramentas de PDF",
                    "Ferramentas de PDF (Stirling PDF)"),
    FerramentaNomad("filebrowser", 8410, "/", "Arquivos na web",
                    "Caixa (File Browser)"),
    FerramentaNomad("calibre-web", 8420, "/", "Biblioteca de e-books",
                    "Biblioteca (Calibre-Web)"),
    FerramentaNomad("homebox", 8470, "/", "Inventário de ferramentas e peças",
                    "Inventário (HomeBox)"),
    FerramentaNomad("vaultwarden", 8480, "/alive", "Cofre de senhas",
                    "Cofre (Vaultwarden)"),
)

# ---------------------------------------------------------------------------
# Estado do container e religação pelo painel (pedido do dono, 30/11)
# ---------------------------------------------------------------------------
# Estacionar (`compose stop`) economiza RAM sem apagar nada — imagens e
# volumes ficam no lugar, então religar é `compose start` (segundos). O
# nome do container segue o padrão `od-<serviço>` do compose.

#: Compose das ferramentas (o mesmo de `tools/actions/actions.py`).
COMPOSE_FILE = Path(__file__).resolve().parents[1] / "docker" / "tools-compose.yaml"

#: Runner injetável nos testes: (argv, timeout_s) -> (rc, stdout, stderr).
Runner = Callable[[list[str], float], tuple[int, str, str]]


def _rodar(argv: list[str], timeout_s: float = 60.0) -> tuple[int, str, str]:
    """Executa comando fixo SEM shell (nada do usuário vira interpretação)."""
    try:
        proc = subprocess.run(argv, capture_output=True, text=True,
                              timeout=timeout_s)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 127, "", f"{type(exc).__name__}: {exc}"
    return proc.returncode, proc.stdout or "", proc.stderr or ""


def _servicos() -> set[str]:
    return {f.nome for f in FERRAMENTAS_NOMAD}


def estados_containers(runner: Optional[Runner] = None) -> dict[str, str]:
    """Estado do SO de cada ferramenta, lido do `compose ps -a`.

    Devolve `{serviço: running|exited|...}`; serviço que o compose nem
    enumera (nunca criado) aparece como `ausente`. Falha do docker vira
    `desconhecido` em todas — aqui nunca se finge que estacionou.
    """
    rodar = runner or _rodar
    rc, out, _err = rodar(
        ["docker", "compose", "-f", str(COMPOSE_FILE), "ps", "-a",
         "--format", "{{.Name}}\t{{.State}}"],
        30.0,
    )
    if rc != 0:
        return {f.nome: "desconhecido" for f in FERRAMENTAS_NOMAD}
    estados: dict[str, str] = {}
    for linha in out.splitlines():
        partes = linha.split("\t")
        if len(partes) != 2:
            continue
        nome, estado = partes[0].strip(), partes[1].strip()
        servico = nome[3:] if nome.startswith("od-") else nome
        if estado and servico in _servicos():
            estados[servico] = estado
    for ferramenta in FERRAMENTAS_NOMAD:
        estados.setdefault(ferramenta.nome, "ausente")
    return estados


def religar(servico: str, runner: Optional[Runner] = None) -> dict[str, Any]:
    """Sobe a ferramenta estacionada (`compose start`) — pedido do dono 30/11.

    `start` mexe só naquele serviço, não apaga nada e, num que já está no
    ar, é no-op (rc 0). Serviço fora do compose é recusado ANTES de rodar
    docker: o comando é fixo, sem montagem com texto de fora.
    """
    if servico not in _servicos():
        return {
            "ok": False,
            "error": "servico_invalido",
            "message": (f"'{servico}' não é uma ferramenta do stack. "
                        f"Opções: {', '.join(sorted(_servicos()))}"),
        }
    rodar = runner or _rodar
    rc, out, err = rodar(
        ["docker", "compose", "-f", str(COMPOSE_FILE), "start", servico],
        60.0,
    )
    if rc != 0:
        return {"ok": False, "error": "compose_falhou",
                "message": (err or out).strip()[:500] or f"exit {rc}"}
    return {"ok": True, "servico": servico,
            "output": (out or "").strip()[:500]}


def _sonda_http(host: str, porta: int, caminho: str, timeout_s: float) -> int:
    """GET na porta local; devolve o status HTTP. Erros de rede sobem."""
    conn = http.client.HTTPConnection(host, porta, timeout=timeout_s)
    try:
        conn.request(
            "GET", caminho, headers={"User-Agent": "OmegaDrakon-Health/1.0"}
        )
        resp = conn.getresponse()
        resp.read()  # consome o corpo — conexão fecha limpo
        return int(resp.status)
    finally:
        conn.close()


class NomadToolsMonitor:
    """Sondagem da saúde das ferramentas do stack Nômade.

    Uso típico:
        monitor = NomadToolsMonitor()
        monitor.registrar_no_health(health)      # /health, não-crítico
        CheckResult(ok=..., ...) = ...           # notifier (via launcher)
        monitor.resumo()                         # /dashboard/stats
    """

    def __init__(
        self,
        *,
        ferramentas: tuple[FerramentaNomad, ...] = FERRAMENTAS_NOMAD,
        host: str = "127.0.0.1",
        timeout_s: float = TIMEOUT_PADRAO_S,
        cache_ttl_s: float = CACHE_TTL_S,
        clock: Optional[Callable[[], float]] = None,
        sonda: Optional[Callable[[str, int, str, float], int]] = None,
        estados: Optional[Callable[[], dict[str, str]]] = None,
    ) -> None:
        self.ferramentas = ferramentas
        self.host = host
        self.timeout_s = timeout_s
        self.cache_ttl_s = cache_ttl_s
        self._clock = clock or time.monotonic
        self._sonda = sonda or _sonda_http
        self._estados = estados or estados_containers
        self._cache: dict[str, tuple[float, dict[str, Any]]] = {}
        self._cache_estados: Optional[tuple[float, dict[str, str]]] = None
        self._lock = threading.RLock()

    # -- Sondagem -------------------------------------------------------------

    def sondar(self, nome: str) -> dict[str, Any]:
        """Resultado da sonda de uma ferramenta (com cache TTL curto).

        Returns:
            dict {nome, ok, status, detail, latency_ms, url} — status é
            "up"/"down"; detail traz o porquê legível.
        """
        ferramenta = self._por_nome(nome)
        agora = self._clock()
        with self._lock:
            entrada = self._cache.get(nome)
        if entrada is not None and (agora - entrada[0]) <= self.cache_ttl_s:
            return entrada[1]
        resultado = self._sondar_sem_cache(ferramenta)
        with self._lock:
            self._cache[nome] = (self._clock(), resultado)
        return resultado

    def estado(self) -> list[dict[str, Any]]:
        """Sonda as 8 (ordem do catálogo), resultado por ferramenta."""
        return [self.sondar(f.nome) for f in self.ferramentas]

    def resumo(self) -> dict[str, Any]:
        """Contagem para /dashboard/stats: total, up, fora e estacionadas.

        Ferramenta estacionada (parada de propósito) não é "fora": ela sai
        da conta de `up`/`fora` e aparece em `estacionadas`.
        """
        resultados = self.estado()
        fora = [r["nome"] for r in resultados if not r["ok"]]
        estacionadas = [
            r["nome"] for r in resultados if r.get("estacionada")
        ]
        return {
            "total": len(resultados),
            "up": len(resultados) - len(fora) - len(estacionadas),
            "fora": fora,
            "estacionadas": estacionadas,
        }

    def limpar_cache(self) -> None:
        with self._lock:
            self._cache.clear()
            self._cache_estados = None

    # -- Integrações ----------------------------------------------------------

    def check_saude(self, nome: str) -> Callable[[Any], dict[str, Any]]:
        """Check plugável no HealthMonitor (contrato dict ok/status/detail)."""

        def check(_monitor: Any = None) -> dict[str, Any]:
            resultado = self.sondar(nome)
            return {
                "ok": resultado["ok"],
                "status": "up" if resultado["ok"] else "degraded",
                "detail": resultado["detail"],
            }

        return check

    def registrar_no_health(self, health: Any) -> list[str]:
        """Registra as 8 ferramentas no /health (critical=False)."""
        nomes: list[str] = []
        for ferramenta in self.ferramentas:
            health.register(
                ferramenta.nome_check,
                self.check_saude(ferramenta.nome),
                critical=False,
            )
            nomes.append(ferramenta.nome_check)
        return nomes

    # -- Interno --------------------------------------------------------------

    def _estado_containers(self) -> dict[str, str]:
        """Estado do SO de cada container, com o mesmo cache TTL da sonda.

        Só é consultado quando a sonda HTTP falha (caminho frio), então o
        custo normal segue zero. Docker fora/indisponível devolve
        `desconhecido` — aqui nunca se finge que a ferramenta foi estacionada.
        """
        agora = self._clock()
        with self._lock:
            entrada = self._cache_estados
        if entrada is not None and (agora - entrada[0]) <= self.cache_ttl_s:
            return entrada[1]
        try:
            estados = self._estados()
        except Exception as exc:  # docker ausente nunca vira "estacionada"
            log.warn("Estado dos containers ilegível",
                     error=type(exc).__name__)
            estados = {f.nome: "desconhecido" for f in self.ferramentas}
        with self._lock:
            self._cache_estados = (self._clock(), estados)
        return estados

    def _resultado_fora(
        self, ferramenta: FerramentaNomad, detalhe: str, latency_ms: float
    ) -> dict[str, Any]:
        """Resultado quando a porta não responde — estacionada ou fora?"""
        estado = self._estado_containers().get(ferramenta.nome, "")
        if estado in ESTADOS_ESTACIONADA:
            return {
                "nome": ferramenta.nome,
                "url": ferramenta.url,
                "ok": True,
                "status": "up",
                "estacionada": True,
                "detail": (
                    f"{ferramenta.nome} estacionada de propósito "
                    f"(container {estado}) — {ferramenta.url}"
                ),
                "latency_ms": latency_ms,
            }
        return {
            "nome": ferramenta.nome,
            "url": ferramenta.url,
            "ok": False,
            "status": "down",
            "estacionada": False,
            "detail": detalhe,
            "latency_ms": latency_ms,
        }

    def _por_nome(self, nome: str) -> FerramentaNomad:
        for ferramenta in self.ferramentas:
            if ferramenta.nome == nome:
                return ferramenta
        raise KeyError(f"ferramenta desconhecida: {nome}")

    def _sondar_sem_cache(
        self, ferramenta: FerramentaNomad
    ) -> dict[str, Any]:
        started = self._clock()
        base = {
            "nome": ferramenta.nome,
            "url": ferramenta.url,
        }
        try:
            status = self._sonda(
                self.host, ferramenta.porta, ferramenta.caminho,
                self.timeout_s,
            )
        except Exception as exc:  # porta fechada, timeout, DNS local...
            return self._resultado_fora(
                ferramenta,
                detalhe=(
                    f"{ferramenta.nome} fora ({type(exc).__name__}: "
                    f"{exc}) — {ferramenta.url}"
                ),
                latency_ms=(self._clock() - started) * 1000.0,
            )
        vivo = status < 500
        if not vivo:
            return self._resultado_fora(
                ferramenta,
                detalhe=(
                    f"{ferramenta.nome} respondeu HTTP {status} — "
                    f"{ferramenta.url}"
                ),
                latency_ms=(self._clock() - started) * 1000.0,
            )
        return {
            **base,
            "ok": True,
            "status": "up",
            "estacionada": False,
            "detail": f"{ferramenta.nome} ok (HTTP {status}) — {ferramenta.url}",
            "latency_ms": (self._clock() - started) * 1000.0,
        }


# Instância única do processo (od-core): launcher registra no health e
# injeta no notifier. Testes criam a própria (mesma linha de SUPERVISION).
_MONITOR: Optional[NomadToolsMonitor] = None
_MONITOR_LOCK = threading.Lock()


def monitor_padrao() -> NomadToolsMonitor:
    """Monitor único do processo atual."""
    global _MONITOR
    with _MONITOR_LOCK:
        if _MONITOR is None:
            _MONITOR = NomadToolsMonitor()
        return _MONITOR


def resetar_monitor() -> None:
    """Descarta a instância única — usado nos testes."""
    global _MONITOR
    with _MONITOR_LOCK:
        _MONITOR = None
