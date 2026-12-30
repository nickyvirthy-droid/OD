"""
OMEGA DRAKON • CORE
Tecnologia que respira.
Módulo: integrations/api/server.py
Descrição: API REST sobre o Orchestrator (Fase 5, item 5.2) — os 17
           endpoints do legado Nicky (interfaces/api.py) reimplementados em
           http.server stdlib (ThreadingHTTPServer), sem FastAPI/uvicorn:
           health, profiles, presence, dashboard/chat (HTML), metrics,
           message (pipeline), transcribe/tts (hooks plugáveis), history,
           memory (RAG) — com API key via header X-API-Key (mesma semântica
           do legado), rate limit por IP (janela deslizante) e CORS.
Interface Viva: Nicky Virthy
Arquiteto: Alex Projeti

Baseado em:
  - Nicky interfaces/api.py (17 endpoints, porta 8000)
  - docs/NICKY_LEGACY_ANALYSIS.md §9 (tabela de endpoints)
  - ROADMAP_ABSORCAO.md Fase 5, item 5.2

Decisões registradas (ver CHANGELOG):
  - Sem dependência externa: http.server + urllib, não FastAPI/uvicorn
  - WebSocket /ws/chat responde 501 (streaming token-a-token exige servidor
    assíncrono dedicado — tema de evolução da Fase 5)
  - STT/TTS reais são Fase 6 (6.3/6.4): os endpoints aceitam handlers
    plugáveis injetados; sem handler, 501
  - HTML do dashboard/chat é placeholder mínimo (sem JS/PWA)
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import http.client
import io
import json
import mimetypes
import os
import queue as queue_mod
import re
import signal
import subprocess
import sys
import threading
import time
import uuid
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Optional
import urllib.error
import urllib.request
from urllib.parse import parse_qs, quote, unquote, urlsplit

from core import telemetry
from tools.registry import ActionRegistry

from core.capabilities import OD_VERSION, capabilities_manifest
from core.dev_canal import ideia_ja_implementada

# versionCode do APK publicado em site/ — sincronizado no bump (v1.7.0:
# auto-atualização do app compara este número com o dele).
# 2017 (e não 17): builds ATÉ a 1.6.1 somavam 2000 no split arm64 — o
# celular do dono está na linhagem arm64 (2016). Um code abaixo disso é
# downgrade e o instalador recusa ("pacote parece ser inválido").
# O versionName (X.Y.Z) é o OD_VERSION — vem do core.capabilities.
_APP_VERSION_CODE = 2099  # versionCode cru do APK publicado (v1.49.32+2099)

# Cache dos metadados do APK (F3, 2026-11-10): o handler de /app/version
# relia e re-hashava ~70 MB a CADA chamada (p50 medido: 174 ms; 20 req/s com
# 8 threads). O app sonda esse endpoint a cada abertura, e o site também.
# O cache invalida por (mtime_ns, tamanho): publicar um APK novo muda os dois
# e o próximo request recalcula. `stat()` por request custa microssegundos.
_APK_CACHE: dict[str, tuple[int, int, str]] = {}
_APK_CACHE_LOCK = threading.Lock()


def _hash_apk(caminho: Path) -> str:
    """SHA-256 do APK em blocos de 1 MB (uma leitura, sem carregar tudo)."""
    digest = hashlib.sha256()
    with caminho.open("rb") as fh:
        for bloco in iter(lambda: fh.read(1 << 20), b""):
            digest.update(bloco)
    return digest.hexdigest()


def _metadados_apk(caminho: Path) -> Optional[tuple[int, str]]:
    """(tamanho, sha256) do APK, com cache invalidado por mtime+tamanho."""
    try:
        st = caminho.stat()
    except OSError:
        return None
    chave = str(caminho)
    with _APK_CACHE_LOCK:
        em_cache = _APK_CACHE.get(chave)
        if em_cache is not None:
            mtime_ns, tamanho, digest = em_cache
            if mtime_ns == st.st_mtime_ns and tamanho == st.st_size:
                return tamanho, digest
        digest = _hash_apk(caminho)
        _APK_CACHE[chave] = (st.st_mtime_ns, st.st_size, digest)
        return st.st_size, digest
from core.identity import resolve_account
from agents.profiles import resolve_auto as resolve_auto_profile
from agents.profiles import profile_display_name as _profile_display_name
from core.orchestrator import cache_failure_reason as _cache_failure_reason
from core.logger import get_logger
from core.orchestrator import OrchestrationResult, Orchestrator
from core.supervision import get_supervision
from integrations.telegram.commands import (
    _classificar_risco,
    NIVEL_1_ADMIN,
    NIVEL_2_DESTRUTIVO,
)
from integrations.api.auth import AuthError, PAPEIS_CONTA_VALIDOS, _hash_password
from tools.registry import ActionNotFoundError

__signature__ = "OD // CORE"

# Identificador de servidor HTTP, derivado da versão do sistema.
# Quando a versão central mudar, aqui também se atualiza sem tocar no código.
SERVER_VERSION = f"OmegaDrakon/{OD_VERSION}"

if TYPE_CHECKING:
    from memory.vector import VectorStore

log = get_logger("omega.integrations.api")

# Perfis do agente (mesma lista do legado Nicky; Profile Manager é o 6.5;
# nexus/Conector = 7º perfil da Plêiade — v1.0.0, item 1.3).
DEFAULT_PROFILES = (
    "auto", "guardian", "regulus", "luma", "vox", "athenae", "nyx", "nexus",
)
DEFAULT_PROFILE = "guardian"

API_NAME = "Omega Drakon REST API"


def _bloco_os_updater() -> dict[str, Any]:
    """Bloco `os_updater` do /health (26/11) — números do atualizador de SO.

    O check `os_updater` resume o mesmo estado em uma linha de texto; este
    bloco existe para o painel e o app mostrarem os números sem parsear
    string. Falha nunca derruba o /health: vira `{"ok": False, "error": ...}`.
    """
    try:
        from core.os_updater import resumo_health

        return {**resumo_health(), "ok": True}
    except Exception as exc:  # atualizador quebrado não derruba a saúde
        return {"ok": False, "error": type(exc).__name__}

# Site do projeto (landing + APK) servido estaticamente em /site*.
# Caminho padrão: pasta site/ na raiz do repo (config.site_dir sobrescreve).
DEFAULT_SITE_DIR = Path(__file__).resolve().parents[2] / "site"
# Páginas INTERNAS do dono (habilitar/autorizar o Google). Saíram de site/
# em 2026-10-10: eram alcançáveis por qualquer um via /site/google_auth.html
# e vazavam IP da rede local, o número do projeto Google, o client_id e o
# caminho do token. Continuam existindo — só que atrás do gate de dono.
DEFAULT_SITE_ADMIN_DIR = Path(__file__).resolve().parents[2] / "site_admin"

# Shells de página (HTML estático, sem dados) — com page_shells_public,
# continuam abertos para o navegador carregar a UI mesmo com auth_all.
# /site* entra aqui para a landing + download do APK funcionarem no
# celular (Tailscale) sem exigir X-API-Key no navegador.
PAGE_PATHS = frozenset({"/", "/chat", "/dashboard", "/admin", "/admin/secao/{secao}", "/site", "/site/{file}", "/auth/register", "/auth/login",
                        # Área do ouvinte: shell de página, gate de sessão
                        # no handler (anônimo cai no /chat).
                        "/radio-pro",
                        # Curadoria do acervo em página própria (16/12):
                        # mesma régua — gate de sessão + papel admin no
                        # handler; o arquivo mora em site_admin/.
                        "/radio-curadoria",
                        # Legado (16/12, ordem do dono: *"legado é
                        # administrativo e não público"*): mesma régua —
                        # gate de sessão + papel admin no handler; arquivo
                        # em site_admin/, fora do site público.
                        "/legado",
                        # Documentos MD do projeto (29/12, ordem do dono):
                        # páginas do DONO — gate de dono no handler; lê só
                        # os .md das pastas allowlist (md_docs).
                        "/legado/docs", "/legado/md/{file}",
                        # Marketplace (16/12, ordem do dono: *"se
                        # marketplace é admin, esta no local errado,
                        # transfira para a cessão admin"*): mesma régua
                        # do Legado — gate de sessão + papel admin no
                        # handler; arquivo em site_admin/.
                        "/marketplace"})

# Endpoints que NÃO passam pela chave mesmo com auth_all ligado: o fluxo de
# autenticação em si (register/login), a conversa ANÔNIMA (quem só quer
# conversar, sem conta — privilégio mínimo, nada é gravado) e o anúncio de
# versão (o app consulta /app/version SEM credencial no boot — e o APK em si
# já é público por /site/, coberto por test_site_public_under_auth_all).
#: Portário de ferramentas (fase 1 — ordem do dono 21/10): o Site vira
#: portaria das ferramentas atrás do SEU login (gate de sessão + papel
#: admin feitos DENTRO do handler — navegador não manda header).
#: As 4 do portário (IT Tools saiu em 22/10 por decisão do dono — fica
#: em casa/tailnet); todas suportam subcaminho (CHANGELOG §1.44.0). As
#: outras 4 (Livros/Kiwix/Stirling/Homebox) também ficam casa+celular.
ROTA_FERRAMENTAS = (
    "/f/(?P<nome>caderno|cyberchef|caixa|cofre)(?P<resto>/.*)?"
)

AUTH_EXEMPT_PATHS = frozenset(
    {"/auth/register", "/auth/login", "/auth/session-cookie",
     "/anon/message", "/app/version",
     # Rádio (Item 1): a página da rádio consulta /api/radio/agora sem
     # credencial — mesma natureza de /app/version (só metadados).
     "/api/radio/agora",
     "/registry", "/registry/collections", "/registry/{codigo}",
     "/registry/{codigo}/photo", "/registry/{codigo}/chat",
     # Área do ouvinte logado (04/11): o gate é a sessão do ouvinte no
     # handler (cookie od_sessao / Bearer) — o dispatch não exige header.
     "/radio-pro", "/api/radio/pro/dados", "/api/radio/pro/pedido",
     "/api/radio/pro/traducao",
     # Curadoria do acervo em página própria (16/12): mesma régua da
     # área do ouvinte — o gate (sessão + papel admin) é do handler, no
     # dispatch não há header (a página opera por cookie).
     "/radio-curadoria",
     # Legado (16/12, ordem do dono): página administrativa — o gate
     # (sessão + papel admin) é do handler; o markdown também.
     "/legado", "/legado/consolidado.md",
     # Documentos MD (29/12, ordem do dono): páginas do DONO — gate de dono
     # (só a conta OD_OWNER_USERNAME) no handler; o navegador opera por
     # cookie, então a rota fica fora do header.
     "/legado/docs", "/legado/md/{file}",
     # Marketplace (16/12, ordem do dono): página administrativa — o
     # gate (sessão + papel admin) é do handler; opera por cookie.
     "/marketplace",
     # Curadoria do acervo (17/11): mesma régua da área do ouvinte — o
     # gate (sessão do dono + papel admin) é do handler, no dispatch não
     # há header (a página /radio-pro opera por cookie).
     "/api/radio/musicas", "/api/radio/musicas/excluir",
     "/api/radio/musicas/curiosidade",
     "/api/radio/musicas/bloqueadas", "/api/radio/musicas/excecoes",
     "/api/radio/musicas/decisao",
     # Pré-escuta da quarentena (28/11): mesma régua — gate no handler e o
     # áudio sai por <audio src>, que também não manda header.
     "/api/radio/quarentena", "/api/radio/quarentena/audio",
     "/api/radio/quarentena/editar", "/api/radio/quarentena/apagar",
     "/api/radio/quarentena/acervo-audio",
     "/api/radio/quarentena/aprovar", "/api/radio/quarentena/aprovar-lote",
     "/api/radio/quarentena/vinheta",
     # Atualizador do acervo (30/11): mesmo gate da curadoria, no handler —
     # a página do painel também opera por cookie, não por header.
     "/api/radio/acervo/atualizar",
     # Religação das ferramentas Nômade (30/11): mesma régua — gate admin
     # no handler; o painel consulta por cookie.
     "/api/nomad/estado", "/api/nomad/religar",
     # Atalho do Homebox (30/11): mesmo portão do portário (_portal_admin)
     # no handler; navegador não manda X-API-Key.
     "/homebox",
     # /f/*: o gate é o cookie od_sessao + papel admin no handler
     # (APIHandler.ferramentas) — o dispatch não exige header.
     ROTA_FERRAMENTAS,
     # /radio/webhook/{token}: o gate é o token secreto no path
     # (hmac.compare_digest no handler radio_webhook) — o AzuraCast não
     # envia X-API-Key e o auth_all de produção bloquearia o POST.
     "/radio/webhook/{token}",
     # /webhook/meta: a Meta autentica por assinatura (X-Hub-Signature-256)
     # no POST e por hub.verify_token no GET — não manda X-API-Key. O gate
     # é do handler (integrations/meta.py).
     "/webhook/meta",
     # Sondas públicas (ordem do dono, 21/11): ping sem credencial e
     # inventário SÓ com nome/local/categoria/quantidade (o handler monta a
     # lista campo a campo em HomeboxClient.publico — nada sensível sai).
     "/api/ping", "/api/public/inventario"}
)


class APIError(Exception):
    """Erro de API com status HTTP correspondente.

    `extra` são campos que entram NO CORPO da resposta junto do código
    (ex.: o commit/data da ideia "já implementado" — o painel precisa deles
    para montar o aviso, e só o código não diz nada).
    """

    def __init__(self, status: int, message: str,
                 extra: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.message = message
        self.extra: dict[str, Any] = extra or {}


@dataclass(slots=True)
class APIConfig:
    """Configuração do servidor REST.

    Attributes:
        host:           Endereço de bind (padrão loopback — nunca 0.0.0.0
                        sem auth; ver decisão de segurança no CHANGELOG).
        port:           Porta (0 = efêmera, útil em testes).
        api_key:        Chave exigida nos endpoints protegidos (header
                        X-API-Key). Vazia = sem auth (uso local/dev).
        auth_all:       Quando True, a API key passa a ser exigida em TODOS
                        os endpoints (inclusive os públicos) — modo para
                        bind exposto na LAN (0.0.0.0).
        page_shells_public: Com auth_all=True, os SHELLS das páginas web
                        (GET /chat e /dashboard — HTML estático sem dados)
                        continuam abertos para o navegador carregar a UI; a
                        chave é exigida em TODA chamada de dados/API. False
                        fecha também os shells.
        rate_limit_max: Máximo de requests por IP na janela (0 desliga).
        rate_window_s:  Janela do rate limit em segundos.
        profiles:       Perfis válidos expostos em /profiles.
        max_body_bytes: Limite de corpo em POSTs (413 acima disso).
        stt:            Handler plugável de transcrição (bytes) -> texto.
        tts:            Handler plugável de síntese (texto) -> áudio bytes.
        radio:          Handler plugável do webhook do locutor da rádio
                        (payload do Now Playing) -> {"status", ...}
                        (integrations/radio_webhook.py). Ausente = 503.
        radio_token:    Segredo no path /radio/webhook/{token} (o AzuraCast
                        não manda X-API-Key; o gate é o token, padrão /f/*).
        metrics:        MetricsCollector opcional (Fase 7.2): quando
                        presente, o GET /metrics renderiza o coletor
                        (que inclui os contadores od_api_* e fontes
                        externas). Ausente = comportamento legado inline.
        health:         HealthMonitor opcional (Fase 7.3): quando presente,
                        o GET /health responde o agregado do monitor
                        (up/degraded/down + checks por componente).
                        Ausente = comportamento legado.
        site_dir:       Diretório do site estático servido em /site*
                        (landing + OmegaDrakon.apk). None = padrão
                        site/ na raiz do repo.
        account_aliases: Mapa id-legado → conta do dono (core/identity.py,
                        `OD_ACCOUNT_ALIASES`). O app manda `user_id: "app"`
                        fixo e o bot do Telegram usa o id numérico do chat;
                        apontar esses ids para a conta faz a conversa cair no
                        balde do dono. Vazio = desligado (comportamento
                        antigo). Só vale no caminho SEM usuário (OD_API_KEY).
        owner_username: conta do DONO (`OD_OWNER_USERNAME`, ex.: "alex").
                        A `OD_API_KEY` é a chave do dono: com esse nome
                        configurado e a conta existindo, a chave assume a
                        conta (histórico contínuo) e ganha o papel admin —
                        inclusive para ler qualquer histórico. Essa conta
                        também é admin quando entra por sessão/API key
                        própria. Vazio = sem dono (OD_API_KEY segue sem
                        conta, comportamento anterior).
    """

    host: str = "127.0.0.1"
    port: int = 8000
    api_key: str = ""
    auth_all: bool = False
    page_shells_public: bool = True
    # 27/12: era 30/min por IP — o /admin sozinho gasta ~8 contados por
    # abertura e 3 recargas já davam 429 (que, no /auth/me, mandava o dono
    # para a tela de senha). 120/min (2/s) mantém o freio de abuso e deixa
    # o dono trabalhar; o login segue com o LoginGuard próprio.
    rate_limit_max: int = 120
    rate_window_s: float = 60.0
    profiles: tuple[str, ...] = DEFAULT_PROFILES
    max_body_bytes: int = 256_000
    stt: Optional[Callable[[bytes], Optional[str]]] = None
    tts: Optional[Callable[[str], Optional[bytes]]] = None
    # Rádio Nicky (Etapa D, 27/10): webhook do AzuraCast → locução.
    radio: Optional[Callable[[dict[str, Any]], dict[str, Any]]] = None
    radio_token: str = ""
    # WhatsApp Cloud API (Meta, 21/11): handler do POST /webhook/meta e o
    # segredo da verificação (hub.verify_token). O app secret chega por
    # env no próprio handler (a assinatura é conferida lá).
    meta: Optional[Callable[[dict[str, Any]], dict[str, Any]]] = None
    meta_verify_token: str = ""
    meta_app_secret: str = ""
    metrics: Optional[Any] = None
    health: Optional[Any] = None
    site_dir: Optional[str] = None
    action_registry: Optional[Any] = None
    push: Optional[Any] = None
    user_store: Optional[Any] = None  # integrations.api.auth.UserStore
    registry: Optional[Any] = None    # core.registry.RegistryStore (peças)
    # Fila de downloads resumable (Parte D do NOMAD, 2026-10-14):
    # core.downloads.DownloadQueue — worker em thread própria. None =
    # fila desligada (as rotas /admin/downloads* respondem 503).
    downloads: Optional[Any] = None
    # Auto-update de modelos/conteúdo (Parte E do NOMAD, 2026-10-14):
    # core.auto_update.AutoUpdateService — janela/cool-off/cap/auto-disable.
    # None = serviço fora (as rotas /admin/auto-update* respondem 503).
    auto_update: Optional[Any] = None
    # Registro de ferramentas/skills estilo Supply Depot (Parte F do NOMAD,
    # 2026-10-15): tools/supply_depot.py — pré-voo (conflito/versão/tamanho),
    # rollback e customização preservada. None = depot fora (as rotas
    # /admin/ferramentas* respondem 503).
    supply_depot: Optional[Any] = None
    # Marketplace de plugins (E1, 09/11): core.marketplace.MarketplaceService
    # — catálogo assinado, reviews e instalação. **Faltava este campo**: as
    # rotas /admin/marketplace/* liam `config.marketplace` e, sem o atributo,
    # respondiam 503 para sempre (a página site_admin/marketplace.html e o app
    # ficavam sem catálogo). None = marketplace fora (503).
    marketplace: Optional[Any] = None
    # Ferramentas do stack Nômade (DECISÃO FINAL, 2026-10-15):
    # core.nomad_tools.NomadToolsMonitor — sonda HTTP das 9 do compose
    # (Kiwix, Stirling PDF, CyberChef...). None = monitor fora (o bloco
    # nomad_tools some do /dashboard/stats).
    nomad_tools: Optional[Any] = None
    # Métricas do ProactiveNotifier (pedido do dono, 2026-10-16):
    # integrations.notifier.NotifierMetrics — ticks, alertas emitidos ×
    # bloqueados pelo anti-spam e erros. None = notifier fora
    # (OD_NOTIFIER_ENABLED=0) e o bloco notifier some do /dashboard/stats.
    notifier: Optional[Any] = None
    # Backups automáticos (TODO §3.6, ordem do dono 2026-10-16): lista de
    # core.backup.BackupService, UM POR PERFIL — `estado` (diário, .env +
    # data/ sem capturas) e `capturas` (semanal, com as fotos/vídeos).
    # None/[] = backups fora (OD_BACKUP=0) e o bloco backup some do
    # /dashboard/stats.
    backups: Optional[list[Any]] = None
    # Off-site pelo canal PRIVADO do Telegram (core/offsite.py, 20/10):
    # envia os tars locais para fora de casa. None = off-site fora
    # (OD_OFFSITE=0 ou sem OD_OFFSITE_CHAT) e o bloco offsite some do
    # /dashboard/stats.
    offsite: Optional[Any] = None
    # Task Queue (R1, 2026-11-13): core.task_queue.TaskQueue — workers assíncronos
    # com RetryPolicy exponencial + jitter, dead letter, persistência JSON.
    # None = fila desligada (OD_TASK_QUEUE_ENABLED=0).
    task_queue: Optional[Any] = None
    # URL pública absoluta (Etapa 4): base do QR de posse — o QR precisa
    # de URL com esquema/hospedeiro (o site em si é relativo). Padrão =
    # hostname do Funnel; o launcher pode sobrescrever (OD_PUBLIC_URL).
    public_url: str = "https://nicky-server.tail1b1f51.ts.net"
    # Callable síncrono(texto) → avisa o dono no Telegram (sala das peças);
    # montado pelo launcher com o loop principal (build_chat_notify).
    chat_notify: Optional[Any] = None
    # Freio contra força bruta em POST /auth/login (integrations.api.auth
    # .LoginGuard). `login_guard` permite injetar uma instância (testes);
    # ausente = o servidor constrói uma a partir dos números abaixo.
    login_guard: Optional[Any] = None
    login_max_attempts: int = 5
    login_window_s: float = 300.0
    login_lockout_s: float = 900.0
    # Alias de transporte legado → conta do dono (core/identity.py).
    account_aliases: dict[str, str] = field(default_factory=dict)
    # Conta do dono: OD_API_KEY assume essa conta e ganha papel admin.
    owner_username: str = ""

    # Nota (SLOTS): campos novos entram aqui, como `push` (core/push.py) —
    # registro de dispositivos + envio FCM usados por /push/*.


# ---------------------------------------------------------------------------
# Roteamento declarativo
# ---------------------------------------------------------------------------

# (method, path_pattern, handler_name, requires_api_key)
_ROUTE_SPECS: list[tuple[str, str, str, bool]] = [
    ("GET", "/", "info", False),
    ("GET", "/health", "health", False),
    # Sondas públicas pedidas pelo dono (21/11, txt.txt): /api/ping é um
    # "estou de pé" barato e /api/public/inventario mostra o inventário
    # SÓ com nome/local/categoria/quantidade (nada de série, preço ou id).
    ("GET", "/api/ping", "api_ping", False),
    ("GET", "/api/public/inventario", "api_public_inventario", False),
    ("GET", "/profiles", "profiles", False),
    ("GET", "/profiles/{name}", "profile_detail", False),
    ("GET", "/presence/today", "presence_today", False),
    ("GET", "/dashboard", "dashboard_html", False),
    ("GET", "/admin", "admin_html", False),
    ("GET", "/chat", "chat_html", False),
    ("GET", "/metrics", "metrics_text", False),
    ("GET", "/site", "site_index", False),
    ("GET", "/site/{file}", "site_file", False),
    ("GET", "/app/version", "app_version", False),
    # Rádio (Item 1 do dono, 01/11): a página da rádio sonda a seção
    # "Tocando agora" a cada 15 s — público como /app/version (só
    # metadados; o áudio continua exclusivamente no /radio.mp3).
    ("GET", "/api/radio/agora", "api_radio_agora", False),
    # Área do ouvinte LOGADO (ordem do dono, 04/11): página própria com a
    # letra da música do ar e o pedido de música. auth=False porque o gate
    # é a SESSÃO dentro do handler (cookie od_sessao / Bearer) — navegador
    # não manda header e a página redireciona o anônimo para o login.
    ("GET", "/radio-pro", "radio_pro_page", False),
    # Curadoria do acervo em página própria (ordem do dono, 16/12): os
    # cards saíram de /radio-pro ("uma pagina separada acessível pelo
    # menu adm"). auth=False de propósito: o gate é a SESSÃO + papel
    # admin dentro do handler (o navegador não manda header).
    ("GET", "/radio-curadoria", "radio_curadoria_page", False),
    # Legado (ordem do dono, 16/12): página ADMINISTRATIVA, não pública —
    # saiu de /site/ e mora em site_admin/; gate de sessão + papel admin
    # dentro do handler (navegador não manda header). O markdown canônico
    # (legado_consolidado.md) segue a mesma régua.
    ("GET", "/legado", "legado_page", False),
    ("GET", "/legado/consolidado.md", "legado_md", False),
    # Documentos MD do projeto (29/12, ordem do dono: *"já gera as
    # páginas para abrir os arquivos MD, já que citou então quero ler"*):
    # índice em /legado/docs e cada .md em /legado/md/{file} — gate de DONO
    # (só a conta OD_OWNER_USERNAME) no handler; lê só as pastas allowlist.
    ("GET", "/legado/docs", "legado_docs_index", False),
    ("GET", "/legado/md/{file}", "legado_md_page", False),
    # Marketplace (16/12, ordem do dono: "se marketplace é admin, esta no
    # local errado, transfira para a cessão admin"): saiu de /site/ e mora
    # em site_admin/; gate de sessão + papel admin dentro do handler.
    ("GET", "/marketplace", "marketplace_page", False),
    # Homebox pelo site (ordem do dono, 30/11): atalho do inventário a
    # partir do /site. auth=False pelo mesmo motivo do portário — o gate
    # é a SESSÃO de dono dentro do handler (navegador não manda header).
    ("GET", "/homebox", "homebox_abrir", False),
    # Fluxo foto → identificar → cadastrar (pendência nº 4, 08/12): a foto
    # vai ao Gemini enxergar e volta PROPOSTA + token; o cadastro em si é a
    # action `homebox_criar` (com foto_token ela vira 2 passos) — nunca aqui.
    ("POST", "/homebox/identifica", "homebox_identifica", True),
    ("GET", "/api/radio/pro/dados", "api_radio_pro_dados", False),
    # Lista paralela da letra (ordem do dono, 17/11): a tradução vem da
    # cadeia de LLM do OD e fica em cache — o gate é a mesma sessão do
    # ouvinte, no handler.
    ("GET", "/api/radio/pro/traducao", "api_radio_pro_traducao", False),
    ("POST", "/api/radio/pro/pedido", "api_radio_pro_pedido", False),
    # Cantores indesejados (ordem do dono, 05/11): a lista mora em
    # data/cantores_indesejados.txt (editável à mão) e o dono também pode
    # incluir/tirar pela API. Só admin — é curadoria do acervo.
    ("GET", "/api/radio/cantores", "api_radio_cantores", True),
    ("POST", "/api/radio/cantores", "api_radio_cantores_add", True),
    ("DELETE", "/api/radio/cantores", "api_radio_cantores_remove", True),
    # Curadoria do acervo (pedidos 2 e 3 do txt.txt, 17/11): excluir a
    # música que o dono não gosta, bloquear a faixa para não voltar e
    # liberar músicas escolhidas de cantores indesejados. auth=False de
    # propósito: o gate é do handler (_exige_admin_do_acervo) porque a
    # MESMA página /radio-pro opera por cookie od_sessao — navegador não
    # manda X-API-Key. Todas em AUTH_EXEMPT_PATHS pelo mesmo motivo.
    ("GET", "/api/radio/musicas", "api_radio_musicas", False),
    ("POST", "/api/radio/musicas/excluir", "api_radio_musicas_excluir", False),
    # Curiosidade da faixa (ordem do dono, 29/11): reescrever, ou apagar e
    # pedir outra. Mesmo gate do resto da curadoria (dono/admin no handler).
    ("POST", "/api/radio/musicas/curiosidade",
     "api_radio_musicas_curiosidade", False),
    ("POST", "/api/radio/musicas/bloqueadas",
     "api_radio_musicas_bloqueadas_add", False),
    ("DELETE", "/api/radio/musicas/bloqueadas",
     "api_radio_musicas_bloqueadas_remove", False),
    ("POST", "/api/radio/musicas/excecoes",
     "api_radio_musicas_excecoes_add", False),
    ("DELETE", "/api/radio/musicas/excecoes",
     "api_radio_musicas_excecoes_remove", False),
    # Janela de decisão de 24 h (ordem do dono, 17/11): permitir a faixa de
    # cantor/música bloqueada ou apagá-la agora.
    ("POST", "/api/radio/musicas/decisao",
     "api_radio_musicas_decisao", False),
    # Pré-escuta da quarentena (ordem do dono, 28/11): ouvir antes de decidir
    # as faixas de `revisar/` + `reprovadas/`. Mesmo gate da curadoria
    # (sessão do dono + papel admin, no handler) — o navegador manda cookie,
    # não header, então as duas entram em AUTH_EXEMPT_PATHS.
    ("GET", "/api/radio/quarentena", "api_radio_quarentena", False),
    ("GET", "/api/radio/quarentena/audio",
     "api_radio_quarentena_audio", False),
    # Correções da quarentena (ordem do dono, 29/11): mudar cantor/título e
    # apagar a faixa que ele não quer. Mesmo gate do dono; apagar exige
    # `confirmar: true` no corpo.
    ("POST", "/api/radio/quarentena/editar",
     "api_radio_quarentena_editar", False),
    ("POST", "/api/radio/quarentena/apagar",
     "api_radio_quarentena_apagar", False),
    # Ouvir a versão que já está no acervo (para comparar antes de decidir) e
    # aprovar a faixa da quarentena (entra em acervo/<gênero> + sync).
    ("GET", "/api/radio/quarentena/acervo-audio",
     "api_radio_quarentena_acervo_audio", False),
    ("POST", "/api/radio/quarentena/aprovar",
     "api_radio_quarentena_aprovar", False),
    # Aprovar em lote (ordem do dono, 29/11): as faixas de um filtro entram
    # de uma vez, com UM sync no fim; recusa por faixa não derruba as outras.
    ("POST", "/api/radio/quarentena/aprovar-lote",
     "api_radio_quarentena_aprovar_lote", False),
    # Vinheta (ordem do dono, 29/11): as faixas curtas vão para `vinhetas/` e
    # para a playlist `vinhetas` da estação, fora do acervo de música.
    ("POST", "/api/radio/quarentena/vinheta",
     "api_radio_quarentena_vinheta", False),
    # Atualizador do acervo pelo painel (ordem do dono, 30/11): o
    # `tools/atualizar_acervo.py` só rodava por linha de comando. GET lê o
    # estado do último ciclo; POST dispara. O trabalho pesado roda num
    # processo separado (minutos de Gemini), por isso o POST volta na hora.
    ("GET", "/api/radio/acervo/atualizar",
     "api_radio_acervo_atualizar_estado", False),
    ("POST", "/api/radio/acervo/atualizar",
     "api_radio_acervo_atualizar_iniciar", False),
    # Religação das ferramentas do stack Nômade pelo painel (pedido do dono,
    # 30/11): estacionar economiza RAM e religar é `compose start` (segundos,
    # nada apagado — ver core/nomad_tools.py). GET devolve o estado de cada
    # uma; POST sobe uma. Gate admin no handler (a página opera por cookie).
    ("GET", "/api/nomad/estado", "api_nomad_estado", False),
    ("POST", "/api/nomad/religar", "api_nomad_religar", False),
    # Registro Mestre: consulta pública de autenticidade de peças — o ID
    # vem GRAVADO na peça; público sem credencial (mesma natureza de
    # /app/version, v. AUTH_EXEMPT_PATHS). /registry (lista) alimenta a
    # loja do site; /registry/posse é o REGISTRO DO COMPRADOR (conta).
    ("GET", "/registry", "registry_list", False),
    # Ciclos de coleção (frente NV, 16/10) ANTES de /{codigo} — o matcher
    # pega a primeira rota que casa, senão "collections" viraria um código.
    ("GET", "/registry/collections", "registry_collections", False),
    ("GET", "/registry/{codigo}", "registry_verify", False),
    ("POST", "/registry/posse", "registry_posse", True),
    # Foto do produto (pública) e sala de bate-papo da peça: leitura
    # pública, escrita exige conta.
    ("GET", "/registry/{codigo}/photo", "registry_photo", False),
    ("GET", "/registry/{codigo}/chat", "registry_chat_get", False),
    ("POST", "/registry/{codigo}/chat", "registry_chat_post", True),
    # Auth — sem auth (o handler valida internamente)
    ("POST", "/auth/register", "auth_register", False),
    ("POST", "/auth/login", "auth_login", False),
    ("POST", "/auth/logout", "auth_logout", True),
    ("GET", "/auth/me", "auth_me", True),
    # Portário (22/10): a sessão do chat vira cookie od_sessao — o handler
    # valida o Bearer e seta o cookie (AUTH_EXEMPT pelo mesmo motivo das
    # rotas /f/*: navegador sem header no dispatch; gate é do handler).
    ("POST", "/auth/session-cookie", "auth_session_cookie", False),
    # Portário de ferramentas (fase 1 — 21/10): /f/<nome>/* atrás do
    # login do Site. auth=False porque o gate (cookie od_sessao + admin)
    # é do handler; a rota está em AUTH_EXEMPT_PATHS pelo mesmo motivo.
    ("GET", ROTA_FERRAMENTAS, "ferramentas", False),
    ("POST", ROTA_FERRAMENTAS, "ferramentas", False),
    ("PUT", ROTA_FERRAMENTAS, "ferramentas", False),
    ("DELETE", ROTA_FERRAMENTAS, "ferramentas", False),
    # Preferências do perfil (TODO §3.8: tema claro/escuro sincronizado):
    # a MESMA preferência serve app, site e painel — o valor é validado no
    # servidor (allowlist) porque orienta a UI dos três.
    ("GET", "/profile/preferences", "profile_preferences_get", True),
    ("PUT", "/profile/preferences", "profile_preferences_put", True),
    # Conta do usuário logado (dashboard do usuário)
    ("POST", "/account/password", "account_password", True),
    ("POST", "/account/api-key", "account_api_key", True),
    # Admin — handlers exigem papel admin (403 para os demais)
    ("GET", "/admin/users", "admin_users", True),
    # Páginas INTERNAS do dono (2026-10-10): antes eram /site/google_*.html,
    # alcançáveis sem credencial pelo Funnel e vazavam IP local + client_id
    # do projeto. Agora ficam em site_admin/ e o handler valida o dono.
    # auth=False na rota porque a navegação é de navegador (link do painel);
    # o gate real é o _require_owner_page() dentro do handler.
    ("GET", "/admin/google/apis", "admin_google_apis", False),
    ("GET", "/admin/google/auth", "admin_google_auth", False),
    ("POST", "/admin/users/{username}/password", "admin_reset_password", True),
    ("PUT", "/admin/users/{username}/role", "admin_set_role", True),
    ("DELETE", "/admin/users/{username}", "admin_delete_user", True),
    ("POST", "/admin/cache/prune", "admin_cache_prune", True),
    # Sessão de desenvolvimento on-demand + caixa de autorização (2026-10-08)
    ("POST", "/admin/dev/sessao", "admin_dev_sessao", True),
    ("GET", "/admin/dev/sessao", "admin_dev_sessao_status", True),
    ("GET", "/admin/dev/caixa", "admin_dev_caixa_status", True),
    ("POST", "/admin/dev/caixa", "admin_dev_caixa_write", True),
    ("DELETE", "/admin/dev/caixa", "admin_dev_caixa_clear", True),
    # Canal de ideias do dono (txt.txt) + Casa de Limitações (limitacoes.txt)
    # — v1.13.0, mesmo gate do canal de pedidos
    ("GET", "/admin/ideias", "admin_ideias_status", True),
    ("PUT", "/admin/ideias", "admin_ideias_write", True),
    ("DELETE", "/admin/ideias", "admin_ideias_clear", True),
    ("GET", "/admin/limitacoes", "admin_limitacoes_status", True),
    ("DELETE", "/admin/limitacoes", "admin_limitacoes_clear", True),
    # Vigia da Rede (ordem do dono, 19/11): o alerta "dispositivo
    # desconhecido na rede" mandava responder sem dizer ONDE. O painel
    # ganha os botões — as MESMAS funções do chat (`network_conhecer`/
    # `network_bloquear`), com `_require_admin` no handler.
    ("GET", "/admin/vigia", "admin_vigia_status", True),
    ("POST", "/admin/vigia/conhecer", "admin_vigia_conhecer", True),
    ("POST", "/admin/vigia/bloquear", "admin_vigia_bloquear", True),
    # Registro Mestre de peças (item 2 da pauta, 2026-10-09) — escrita só
    # do dono; a consulta pública é GET /registry/{codigo}.
    ("POST", "/admin/registry", "admin_registry_create", True),
    ("GET", "/admin/registry", "admin_registry_list", True),
    # Ciclos de coleção (frente NV): abrir ciclo e encerrar PARA SEMPRE
    # (PROTOCOLO_NV: "uma vez Encerrada, nunca é reeditada"). Não existe
    # DELETE/PUT de coleção — a imutabilidade é por ausência de rota.
    ("POST", "/admin/registry/collections", "admin_registry_collection_create", True),
    ("POST", "/admin/registry/collections/{nome}/encerrar",
     "admin_registry_collection_close", True),
    ("PUT", "/admin/registry/{public_id}", "admin_registry_update", True),
    ("DELETE", "/admin/registry/{public_id}", "admin_registry_delete", True),
    ("POST", "/admin/registry/{public_id}/photo", "admin_registry_photo", True),
    # Etapa 4 (2026-10-15): código de posse (QR) — gerar/regenerar e o
    # SVG do QR para imprimir no cartão da compra.
    ("POST", "/admin/registry/{public_id}/posse", "admin_registry_posse", True),
    ("GET", "/admin/registry/{public_id}/posse/qr", "admin_registry_qr", True),
    ("DELETE", "/admin/registry/{public_id}/chat/{msg_id}",
     "admin_registry_chat_delete", True),
    # Fila de downloads resumable (Parte D do NOMAD, 2026-10-14) —
    # retry com backoff, progresso ao vivo (SSE), dedup e cancelamento.
    # /events ANTES de /{job_id}: o matcher pega a primeira rota que casa.
    ("POST", "/admin/downloads", "admin_downloads_create", True),
    ("GET", "/admin/downloads", "admin_downloads_list", True),
    ("GET", "/admin/downloads/events", "admin_downloads_events", True),
    ("GET", "/admin/downloads/{job_id}", "admin_downloads_detail", True),
    ("POST", "/admin/downloads/{job_id}/cancel", "admin_downloads_cancel", True),
    ("DELETE", "/admin/downloads/{job_id}", "admin_downloads_delete", True),

    # Task Queue (R1, 2026-11-13) — workers assíncronos + RetryPolicy exponencial
    # + dead letter + persistência JSON. /events = SSE do progresso.
    # Brief multi-IA no painel (18/11, regra 24): checkpoint vigente, árvore
    # suja e há quanto tempo ninguém registra — o que a próxima IA encontra.
    ("GET", "/admin/estado-ia", "admin_estado_ia", True),

    ("POST", "/admin/tasks", "admin_tasks_create", True),
    ("GET", "/admin/tasks", "admin_tasks_list", True),
    ("GET", "/admin/tasks/events", "admin_tasks_events", True),
    ("GET", "/admin/tasks/{task_id}", "admin_tasks_detail", True),
    ("POST", "/admin/tasks/{task_id}/retry", "admin_tasks_retry", True),
    ("DELETE", "/admin/tasks/{task_id}", "admin_tasks_delete", True),

    # Auto-update de modelos/conteúdo (Parte E do NOMAD, 2026-10-14) —
    # estado por alvo, dry-run do pipeline (o MESMO caminho do ciclo) e
    # religação manual de um alvo auto-desligado.
    ("GET", "/admin/auto-update", "admin_auto_update_get", True),
    ("POST", "/admin/auto-update/dry-run", "admin_auto_update_dry_run", True),
    ("POST", "/admin/auto-update/reset", "admin_auto_update_reset", True),
    ("POST", "/admin/auto-update/rollback", "admin_auto_update_rollback", True),
    # Registro de ferramentas/skills estilo Supply Depot (Parte F do NOMAD,
    # 2026-10-15) — catálogo persistente: instala/atualiza com pré-voo,
    # customização do dono (PUT), rollback por versão e desinstalação.
    ("GET", "/admin/ferramentas", "admin_ferramentas_list", True),
    ("POST", "/admin/ferramentas", "admin_ferramentas_create", True),
    # Exporta/importa o catálogo inteiro (TODO §3.1). O GET em /import é
    # alias de compatibilidade; o canônico é /export.
    ("GET", "/admin/ferramentas/export", "admin_ferramentas_export", True),
    ("GET", "/admin/ferramentas/import", "admin_ferramentas_export", True),
    ("POST", "/admin/ferramentas/import", "admin_ferramentas_import", True),
    ("PUT", "/admin/ferramentas/{id}", "admin_ferramentas_update", True),
    ("POST", "/admin/ferramentas/{id}/rollback",
     "admin_ferramentas_rollback", True),
    ("DELETE", "/admin/ferramentas/{id}", "admin_ferramentas_delete", True),
    # Plugin Marketplace (E1, 2026-11-09) — catálogo público, descoberta,
    # instalação verificada (Ed25519), reviews, sandbox.
    ("GET", "/admin/marketplace/catalogo", "admin_marketplace_catalogo", True),
    ("GET", "/admin/marketplace/catalogo/{id}", "admin_marketplace_catalogo_obter", True),
    ("POST", "/admin/marketplace/publicar", "admin_marketplace_publicar", True),
    ("DELETE", "/admin/marketplace/publicar/{id}", "admin_marketplace_remover", True),
    ("GET", "/admin/marketplace/instalados", "admin_marketplace_instalados", True),
    ("POST", "/admin/marketplace/instalar/{id}", "admin_marketplace_instalar", True),
    ("POST", "/admin/marketplace/desinstalar/{id}", "admin_marketplace_desinstalar", True),
    ("POST", "/admin/marketplace/atualizar/{id}", "admin_marketplace_atualizar", True),
    ("GET", "/admin/marketplace/reviews/{id}", "admin_marketplace_reviews", True),
    ("GET", "/admin/marketplace/reviews/media/{id}", "admin_marketplace_reviews_media", True),
    ("POST", "/admin/marketplace/reviews/{id}", "admin_marketplace_review_add", True),
    ("GET", "/admin/marketplace/categorias", "admin_marketplace_categorias", True),
    ("GET", "/admin/marketplace/tags", "admin_marketplace_tags", True),
    ("GET", "/admin/marketplace/stats", "admin_marketplace_stats", True),
    # OS Updater (2026-11-10) — atualização semanal do SO (apt + firmware + reboot)
    ("GET", "/admin/os-updater/status", "admin_os_updater_status", True),
    ("POST", "/admin/os-updater/executar", "admin_os_updater_executar", True),
    ("POST", "/admin/os-updater/reboot", "admin_os_updater_reboot", True),
    # Comparador de modelos (fila item 5, 26/11) — o mesmo prompt em 2+ IAs
    ("GET", "/admin/comparador/modelos", "admin_comparador_modelos", True),
    ("POST", "/admin/comparador/comparar", "admin_comparador_comparar", True),
    # Admin dividido em páginas (30/12/2026, ordem do dono: *"quero a
    # pagina admin. divida as secoes em paginas"*): /admin vira o ÍNDICE e
    # cada seção ganha /admin/secao/<slug>. O prefixo `secao/` evita
    # colidir com as APIs GET /admin/ideias, /admin/limitacoes,
    # /admin/downloads, /admin/ferramentas, /admin/vigia, /admin/auto-update
    # (registradas antes e casadas primeiro pelo roteador, que usa a ordem
    # de ROUTES). Ainda assim fica DEPOIS de todas as rotas /admin/*.
    ("GET", "/admin/secao/{secao}", "admin_secao_html", False),
    # Dados protegidos
    ("GET", "/dashboard/stats", "dashboard_stats", True),
    ("GET", "/llms", "llms", True),
    ("GET", "/capabilities", "capabilities", True),
    ("GET", "/actions", "actions_catalog", True),
    ("POST", "/message", "message", True),
    ("POST", "/anon/message", "anon_message", False),
    ("POST", "/executa", "executa", True),
    ("POST", "/push/register", "push_register", True),
    ("POST", "/push/unregister", "push_unregister", True),
    ("POST", "/push/test", "push_test", True),
    ("GET", "/push/devices", "push_devices", True),
    ("GET", "/supervision", "supervision", True),
    ("POST", "/transcribe", "transcribe", True),
    ("POST", "/tts", "tts", True),
    # SSE Streaming (I5) — Server-Sent Events para chat web
    ("GET", "/api/v1/chat/stream", "api_chat_stream", True),
    # Decisão humana de turno pausado (human_loop)
    ("POST", "/api/v1/chat/decision", "api_chat_decision", True),
    # Rádio Nicky (Etapa D, 27/10): o AzuraCast dispara quando a música
    # muda e o od-core monta a fala + gera o MP3 da locução. Auth é o
    # token secreto no path (em AUTH_EXEMPT_PATHS; gate no handler).
    ("POST", "/radio/webhook/{token}", "radio_webhook", False),
    # WhatsApp Cloud API (Meta, 21/11): GET verifica o webhook no painel,
    # POST recebe as mensagens (assinatura conferida no handler). Sem
    # credencial as duas rotas respondem 503 e o resto segue igual.
    ("GET", "/webhook/meta", "meta_verify", False),
    ("POST", "/webhook/meta", "meta_webhook", False),
    ("DELETE", "/history/{user_id}", "history_delete", True),
    ("DELETE", "/history/{user_id}/messages/{message_id}", "history_delete_message", True),
    ("GET", "/history/{user_id}/stats", "history_stats", True),
    ("GET", "/history/{user_id}", "history_get", True),
    ("GET", "/memory/{user_id}/search", "memory_search", True),
    ("GET", "/ws/chat", "ws_chat", True),
]


#: Parâmetros de rota que podem conter barra (caminho de arquivo do site).
#: Ex.: GET /site/avatares/nicky.png — subpastas de galeria criadas a partir
#: da pasta analise/ do dono (2026-10-12). Os demais parâmetros são ids de
#: um único segmento ([^/]+). A trava de path traversal continua no handler
#: (_serve_site_file: resolve() + is_relative_to()).
_ROUTE_PARAMS_COM_BARRA = frozenset({"file"})


def _compile_route(pattern: str) -> re.Pattern[str]:
    """Converte '/history/{user_id}/stats' em regex de fullmatch."""
    def _param(m: re.Match[str]) -> str:
        nome = m.group(1)
        classe = r".+" if nome in _ROUTE_PARAMS_COM_BARRA else r"[^/]+"
        return f"(?P<{nome}>{classe})"

    regex = re.sub(r"\{(\w+)\}", _param, pattern)
    return re.compile(regex + r"/?\Z")


# --- Canal de desenvolvimento (orquestrador.py) ----------------------------

#: Raiz do projeto (integrations/api/server.py → 3 níveis acima).
REPO_ROOT = Path(__file__).resolve().parents[2]

#: Estado da sessão on-demand — escrito pelo runner, lido pelo painel (atômico).
SESSAO_ESTADO_FILE = Path("data/dev_sessao.json")

#: Caixa de desenvolvimento: perguntas do sistema e respostas do dono.
SESSAO_CAIXA_FILE = Path("data/dev_caixa.json")

#: Log da sessão (stdout/stderr do processo desanexado).
SESSAO_LOG_FILE = Path("logs/dev_sessao.log")

#: Teto de uma mensagem do dono na caixa.
SESSAO_CAIXA_MAX_CHARS = 4000

#: argv que identifica UMA SESSÃO do orquestrador.
_SESSAO_ARGV_MARK = "--sessao"


# --- Sessão de desenvolvimento on-demand (2026-10-08) ----------------------
#
# O dono escreve a ideia no `txt.txt` (seção "Ideias (txt.txt)" do painel) e
# aperta ▶ Ativar na seção "Canal de desenvolvimento": o od-core sobe
# `orquestrador.py --sessao` desanexado (start_new_session — sobrevive a
# restart do od-core). A sessão pausa na CAIXA de desenvolvimento
# (data/dev_caixa.json) quando a CLI pede autorização e encerra com
# validação (suíte canônica) + commit (sem push). A fila `pedido.txt` e a
# UI dela foram removidas em 2026-10-08 a pedido do dono.


def _ler_json_caminho(caminho: Path) -> dict:
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return dados if isinstance(dados, dict) else {}


def _gravar_json_caminho(caminho: Path, objeto: object) -> None:
    """Escrita atômica (tmp + rename) — o runner escreve concorrentemente."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_suffix(caminho.suffix + ".tmp")
    tmp.write_text(json.dumps(objeto, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(caminho)


def _ler_caixa_caminho(caminho: Path) -> list[dict]:
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return dados if isinstance(dados, list) else []


def _gravar_caixa_caminho(caminho: Path, mensagens: list[dict]) -> None:
    _gravar_json_caminho(caminho, mensagens)


def _pid_sessao_vivo(pid: int) -> bool:
    """True quando `pid` é um `orquestrador.py --sessao` vivo (varredura /proc)."""
    if pid <= 0:
        return False
    try:
        bruto = Path("/proc", str(pid), "cmdline").read_bytes()
    except OSError:
        return False
    partes = [p.decode("utf-8", "replace") for p in bruto.split(b"\x00") if p]
    return any(p.endswith("orquestrador.py") for p in partes) and _SESSAO_ARGV_MARK in partes


def _tail_log(caminho: Path, linhas: int = 40) -> str:
    """Últimas `linhas` do log da sessão para o painel (best-effort)."""
    try:
        texto = caminho.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return "\n".join(texto.splitlines()[-linhas:])


# Formato aceito para `user_id` vindo do CLIENTE (corpo de /message, frame de
# auth do WebSocket). O id entra em nome de arquivo no backend JSON
# (`data/conversations/{user_id}`) e no cache — sem essa peneira, um `../..`
# escaparia do diretório. Os ids legados casam todos: "web", "app",
# "ws_user", "deploy-check-2", "660518870" (Telegram) e os usernames das contas.
_USER_ID_RE = re.compile(r"[A-Za-z0-9._-]{1,64}\Z")


# Teto de contexto aceito na conversa anônima (mensagens do cliente).
ANON_HISTORY_MAX = 20


def valid_user_id(user_id: str) -> bool:
    """True quando o `user_id` é seguro para virar chave de histórico/cache."""
    return bool(_USER_ID_RE.fullmatch(user_id)) and user_id not in (".", "..")


_APROVACOES_HUMANAS = {
    "sim", "s", "yes", "y", "aprovar", "aprovo", "confirmo", "ok",
    "true", "1",
}
_RECUSAS_HUMANAS = {
    "nao", "não", "n", "no", "cancelar", "cancela", "recusar", "recuso",
    "false", "0",
}


def normalizar_decisao(bruto: str) -> Optional[str]:
    """Normaliza a resposta do dono para "aprovar"/"cancelar".

    Usado pelo REST (/api/v1/chat/decision) e pelo frame `decision` do
    WebSocket — o app fala "sim"/"não", e a retomada espera a decisão
    canônica. Devolve None quando o texto não é uma decisão.
    """
    valor = str(bruto or "").strip().lower()
    if valor in _APROVACOES_HUMANAS:
        return "aprovar"
    if valor in _RECUSAS_HUMANAS:
        return "cancelar"
    return None


@dataclass(slots=True)
class _Route:
    method: str
    path: str
    pattern: re.Pattern[str]
    handler: str
    auth: bool


ROUTES: list[_Route] = [
    _Route(method, path, _compile_route(path), handler, auth)
    for method, path, handler, auth in _ROUTE_SPECS
]

# ---------------------------------------------------------------------------
# Tema do painel: FIXO ESCURO (14/12/2026, ordem do dono — "manter a cor do
# sistema sem ficar mudando de claro para escuro", escopo "tudo")
# ---------------------------------------------------------------------------
# `_TEMA_PAINEL_CSS`/`_TEMA_PAINEL_VARS` (paleta CLARA + botão #odTema +
# data-theme, TODO §3.8 de 16/10) foram REMOVIDOS: temas nunca funcionaram
# bem e o manual de identidade (§4) manda fundo escuro com as 5 cores
# canônicas — nada de paleta suave. A paleta ESCURA do painel vive no
# `:root` de cada página (/dashboard, /admin, /chat), já retintada para as
# cores do sistema; o botão de tema e o ciclo system/claro/escuro saíram do
# site/admin.js junto. O que continua saindo daqui é o FORMATO ÓRION
# (`_FORMATO_ORION_CSS`) + o <script src> do admin.js, via _com_tema.
# (conhecimento/cores_sistema.md é a referência das cores.)

# _TEMA_PAINEL_JS: EXTRAIDO para site/admin.js (dívida técnica §4, item 6,
# 23/10) — o painel recebe por <script src="/site/admin.js"> injetado
# pelo _com_tema; o arquivo é a fonte única (node --check direto).


_FORMATO_ORION_CSS = """<style>
  /* od-formato-orion-css — fonte única, injetada pelo _com_tema (mesma
     arquitetura do tema): /dashboard (todos os usuários), /admin
     (dono) e /chat (inócuo, sem markup) falam a mesma tela. */
  /* --- Painel no FORMATO ÓRION (referência do dono, analisada 17/10) ---
     Herói de saudação + faixa de KPIs + mini-painéis vivos (relógio e
     saúde), tudo lendo as MESMAS fontes das seções (/auth/me, /health,
     /dashboard/stats, /actions, /app/version) — nenhuma fonte paralela.
     Tinta só nas variáveis (--bg/--text/...), então funciona no claro e
     no escuro sem paleta duplicada (§ tema). */
  .od-hero {
    display: flex; gap: 18px; align-items: center; flex-wrap: wrap;
    background: linear-gradient(135deg, var(--bg3), var(--bg2));
    border: 1px solid var(--border); border-radius: 14px; padding: 18px 20px;
  }
  .od-hero-marca {
    width: 54px; height: 54px; border-radius: 14px; flex: none;
    display: grid; place-items: center; font-size: 1.7rem;
    background: var(--bg); border: 1px solid var(--border);
  }
  .od-hero-tag {
    font-size: 0.68rem; text-transform: uppercase; letter-spacing: 0.14em;
    color: var(--muted); display: flex; gap: 8px; align-items: center; flex-wrap: wrap;
  }
  .od-hero-tag b { color: var(--accent); }
  .od-ola { font-size: 1.35rem; font-weight: 800; margin-top: 4px; }
  .od-hero-data { font-size: 0.8rem; color: var(--muted); margin-top: 2px; }
  .od-hero-chips { display: flex; gap: 8px; margin-top: 8px; flex-wrap: wrap; }
  .od-ponto {
    display: inline-block; width: 8px; height: 8px; border-radius: 50%;
    background: var(--ok); margin-right: 6px;
  }
  .od-ponto.err { background: var(--err); }
  .od-vivos { display: flex; gap: 10px; margin-left: auto; flex-wrap: wrap; }
  .od-vivo {
    min-width: 134px; background: var(--bg); border: 1px solid var(--border);
    border-radius: 12px; padding: 10px 14px;
  }
  .od-vivo .k {
    font-size: 0.6rem; text-transform: uppercase; letter-spacing: 0.14em; color: var(--muted);
  }
  .od-vivo .v {
    font-size: 1.05rem; font-weight: 700; margin-top: 2px;
    font-variant-numeric: tabular-nums;
  }
  .od-kpis {
    display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 12px;
  }
  .od-kpi {
    display: flex; gap: 12px; align-items: center;
    background: var(--bg2); border: 1px solid var(--border);
    border-radius: 12px; padding: 12px 14px;
  }
  .od-kpi-ico {
    width: 38px; height: 38px; border-radius: 10px; flex: none;
    display: grid; place-items: center; font-size: 1.1rem; color: var(--text);
  }
  .od-ico-azul { background: linear-gradient(135deg, #0088FF, #00A0FF); }
  .od-ico-laranja { background: linear-gradient(135deg, #FF6B00, #FF8533); }
  .od-ico-roxo { background: linear-gradient(135deg, #8B5CF6, #A78BFA); }
  .od-ico-verde { background: linear-gradient(135deg, #00D47E, #33E09E); }
  .od-kpi .n { font-size: 1.3rem; font-weight: 800; line-height: 1.1; }
  .od-kpi .l {
    font-size: 0.62rem; text-transform: uppercase; letter-spacing: 0.14em; color: var(--muted);
  }
  /* pills do cabeçalho: o /dashboard não tem .pill próprio — escopo
     no .od-hero para não brigar com as páginas. */
  .od-hero .pill {
    display: inline-block; padding: 2px 8px; border-radius: 999px;
    font-size: 0.72rem; background: var(--bg3); border: 1px solid var(--border);
  }
  .od-hero .pill.ok { color: var(--ok); }
  .od-hero .pill.err { color: var(--err); }
  /* --- Menu lateral (2026-10-20, formato Órion do dono) ------------------
     A referência (Sistema Órion, capturas de 16/10) traz barra fixa à
     esquerda: marca em cima, itens embaixo e botão de RECOLHER. Injetado
     pelo site/admin.js (fonte única, mesma arquitetura do tema):
     /dashboard e /admin recebem; /chat mantém o próprio cabeçalho. Tinta
     só nas variáveis do tema → claro e escuro sem paleta duplicada. */
  .od-lateral { display: none; }
  @media (min-width: 1024px) {
    html.od-com-lateral {
      --od-lat-w: 236px;
      padding-left: var(--od-lat-w);
      transition: padding-left .2s;
    }
    html.od-com-lateral.od-lateral-recolhido { --od-lat-w: 68px; }
    html.od-com-lateral .od-lateral {
      display: flex; flex-direction: column; gap: 10px;
      position: fixed; top: 0; bottom: 0; left: 0; z-index: 120;
      width: var(--od-lat-w); padding: 14px 12px; overflow-y: auto;
      background: var(--bg2); border-right: 1px solid var(--border);
      transition: width .2s;
    }
    .od-lateral-marca {
      display: grid; place-items: center;
      /* É um <a> (href=/dashboard): sem cor própria caía no azul de link
         do navegador (#9e9eff, fora da paleta — auditoria 25/12). */
      color: var(--text);
    }
    .od-lateral-marca img { width: 30px; height: 30px; }
    .od-lateral-btn {
      width: 34px; height: 34px; border-radius: 8px; flex: none; margin-left: auto;
      background: transparent; border: 1px solid var(--border);
      color: var(--text); cursor: pointer; font-size: 1rem; line-height: 1;
      display: grid; place-items: center;
      transition: border-color .18s, background .18s;
    }
    .od-lateral-btn:hover { border-color: var(--accent); background: var(--bg3); }
    .od-lateral-links a {
      display: flex; align-items: center; gap: 9px;
      padding: 10px 6px; color: var(--text);
      font-size: .78rem; letter-spacing: .09em; text-transform: uppercase;
      text-decoration: none; border-bottom: 1px solid var(--border);
      white-space: nowrap; overflow: hidden;
      transition: background .18s;
    }
    .od-lateral-links a .od-ico {
      flex: none; font-size: 1.05rem; letter-spacing: 0; line-height: 1;
      /* Família explícita: sem ela, máquina sem fonte de emoji vira
         quadradinho (o produto já usa emoji na UI — 🛡 Admin do topo,
         🤖/⚖️ do select do chat — e este é o mesmo contrato). */
      font-family: "Apple Color Emoji", "Segoe UI Emoji", "Noto Color Emoji",
        "Twemoji Mozilla", sans-serif;
    }
    .od-lateral-links a .od-rot {
      overflow: hidden; text-overflow: ellipsis;
      /* 30/12 (nomes padronizados "Português (Ferramenta)"): quebra em 2
         linhas em vez de cortar o nome com "…" (espelho do od.css). */
      white-space: normal; min-width: 0; line-height: 1.25;
      /* 25/12, opção A do dono (rótulo colorido): o RÓTULO fica na cor
         da paleta do item (--od-cor sobe do <a>); sem a classe, herda o
         que já herdava. Espelho do od.css do site. */
      color: var(--od-cor, inherit);
    }
    .od-lateral-links a:last-child { border-bottom: 0; }
    .od-lateral-links a:hover { color: var(--accent); background: var(--od-cor-suave, transparent); }
    /* 25/12, ordem do dono + opção A: MESMAS classes do od.css do site
       (rótulo na cor da paleta + hover no -soft da mesma cor). O tema do
       painel só tem accent/ok/err/warn, então a paleta do menu entra
       aqui com o hex canônico (conhecimento/cores_sistema.md). Magenta
       ficou de fora: cor destrutiva, nenhum item do menu é. */
    .od-lateral-links a.od-cor-laranja { --od-cor: #FF6B00; --od-cor-suave: rgba(255, 107, 0, .12); }
    .od-lateral-links a.od-cor-azul { --od-cor: #0088FF; --od-cor-suave: rgba(0, 136, 255, .14); }
    .od-lateral-links a.od-cor-vermelho { --od-cor: #FF0000; --od-cor-suave: rgba(255, 0, 0, .12); }
    .od-lateral-links a.od-cor-branco { --od-cor: #F2F2F2; --od-cor-suave: rgba(242, 242, 242, .12); }
    .od-lateral-links a.od-cor-ciano { --od-cor: #06B6D4; --od-cor-suave: rgba(6, 182, 212, .12); }
    .od-lateral-links a.od-cor-verde { --od-cor: #00D47E; --od-cor-suave: rgba(0, 212, 126, .12); }
    .od-lateral-links a.od-cor-roxo { --od-cor: #8B5CF6; --od-cor-suave: rgba(139, 92, 246, .12); }
    .od-lateral-links a.od-cor-ambar { --od-cor: #FFB800; --od-cor-suave: rgba(255, 184, 0, .12); }
    /* Recolhida (pedido do dono 20/10 — "quando o menu retrai fica pedaços
       de palavras, seria melhor ícones"): a marca sai e os RÓTULOS saem
       junto — só oÍCONE centrado; o nome fica no title (hover) e no
       .od-rot do DOM (leitor de tela). Espelho exato do od.css do site. */
    html.od-lateral-recolhido .od-lateral-marca { display: none; }
    html.od-lateral-recolhido .od-lateral-links a {
      justify-content: center; padding: 10px 2px; gap: 0;
    }
    html.od-lateral-recolhido .od-lateral-links a .od-rot { display: none; }
    /* Player da rádio (29/10, pedido do dono — "leva o mesmo player para
       /dashboard, /admin e /chat"): espelho das regras do od.css do site,
       MESMAS classes — o estado é o do localStorage compartilhado, então o
       som atravessa a troca site ↔ painel. Fica entre a marca e os links. */
    .od-lateral .od-radio {
      display: flex; align-items: center; gap: 8px;
      padding-bottom: 8px; border-bottom: 1px solid var(--border);
    }
    .od-radio-btn {
      width: 34px; height: 34px; border-radius: 8px; flex: none;
      background: var(--accent); border: 1px solid var(--accent); color: var(--bg2);
      font-size: .95rem; line-height: 1; cursor: pointer;
      display: grid; place-items: center;
      transition: filter .18s;
    }
    .od-radio-btn:hover { filter: brightness(1.12); }
    .od-radio-ico {
      /* Família explícita (mesmo contrato de .od-lateral-links a .od-ico). */
      font-family: "Apple Color Emoji", "Segoe UI Emoji", "Noto Color Emoji",
        "Twemoji Mozilla", sans-serif;
      line-height: 1;
    }
    .od-radio-rot {
      font-size: .72rem; letter-spacing: .09em; text-transform: uppercase;
      color: var(--muted); white-space: nowrap; overflow: hidden;
      text-overflow: ellipsis;
    }
    .od-radio.ativo .od-radio-rot { color: var(--accent); }
    html.od-lateral-recolhido .od-lateral .od-radio {
      justify-content: center; padding-bottom: 6px;
    }
    html.od-lateral-recolhido .od-radio-rot { display: none; }
  }
  /* Pílula flutuante: abaixo de 1024px a barra é display:none e sem este
     controle não haveria como parar o áudio que a página nova religou.
     Só aparece quando tem som; acima de 1024px some (a barra já mostra). */
  .od-radio-flut { display: none; }
  .od-radio-audio { display: none; }   /* <audio> invisível, som continua */
  @media (max-width: 1023px) {
    .od-radio-flut.ativo {
      display: flex; align-items: center; gap: 8px;
      position: fixed; left: 12px; bottom: 14px; z-index: 130;
      padding: 6px 14px 6px 6px; border-radius: 999px;
      background: var(--bg2); border: 1px solid var(--border);
      box-shadow: 0 8px 22px rgba(0, 0, 0, .38);
    }
    .od-radio-flut .od-radio-btn { width: 30px; height: 30px; font-size: .85rem; }
  }
</style>"""


# Tag do JS do painel: site/admin.js (tema + formato Órion), extraído
# das strings do Python em 23/10 (dívida técnica §4, item 6).
_TAG_JS_PAINEL = '<script src="/site/admin.js"></script>'


def _com_tema(html: str) -> str:
    """Injeta o FORMATO ÓRION (CSS) + o JS do painel no HTML da página.

    (O nome ficou por referência histórica — o tema claro/escuro saiu em
    14/12/2026; hoje esta função injeta só o formato e o admin.js.)

    O JS vive no arquivo estático `site/admin.js` (saído das strings
    gigantes do Python, dívida técnica §4) e entra como <script src>
    ANTES do `<script>` da página: script clássico bloqueia, então a
    ordem de execução é garantida — `window.odFormato` existe quando o
    script da página roda (mesma garantia da injeção antiga, que colocava
    o JS DENTRO do bloco).

    Idempotente pela tag em si: chamada duas vezes não duplica nada.
    """
    if _TAG_JS_PAINEL in html:
        return html
    # Formato Órion (v1.39.2): CSS com a PRÓPRIA marca. Marca
    # compartilhada entrei errado na v1.39.1: o JS (comentado com a
    # marca) entrava primeiro e o guarda do CSS achava que o CSS já
    # estava lá — o herói aparecia pelado ("texto comum", reporte do
    # dono em 17/10).
    if "od-formato-orion-css" not in html and "</head>" in html:
        html = html.replace("</head>", _FORMATO_ORION_CSS + "\n</head>", 1)
    marca = "<script>"
    pos = html.find(marca)
    if pos >= 0:
        html = html[:pos] + _TAG_JS_PAINEL + "\n" + html[pos:]
    return html


# ---------------------------------------------------------------------------
# Página de chat (shell público + chave no navegador + POST /message)
# ---------------------------------------------------------------------------

_DASHBOARD_PAGE_HTML = """<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>OmegaDrakon — Meu painel</title>
<link rel="icon" href="/site/favicon.png">
<style>
  :root {
    color-scheme: dark;
    --bg: #0A0A0A; --bg2: #111111; --bg3: #171717;
    --text: #F2F2F2; --muted: #9aa3b2; --border: #2C2C2C;
    --accent: #0088FF; --ok: #00D47E; --err: #FF0000;
  }
  * { margin: 0; padding: 0; box-sizing: border-box; }
  body {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    background: var(--bg); color: var(--text); min-height: 100dvh;
    -webkit-font-smoothing: antialiased;
  }
  header {
    /* Barra do topo fixa (pedido do dono, 22/10): o nome do usuário
       fica visível ao rolar a página. */
    position: sticky; top: 0; z-index: 30;
    padding: 12px 20px; background: var(--bg2);
    border-bottom: 1px solid var(--border);
    display: flex; align-items: center; gap: 16px;
  }
  header a { color: var(--text); text-decoration: none; font-weight: 700; }
  header a:hover { color: var(--accent); }
  header h1 { font-size: 15px; font-weight: 600; margin: 0; color: var(--muted); }
  #badge { margin-left: auto; font-size: 0.85rem; color: var(--muted); }
  #badge b { color: var(--accent); }
  main { max-width: 960px; margin: 0 auto; padding: 20px; display: grid; gap: 16px; }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 12px; }
  .card {
    background: var(--bg2); border: 1px solid var(--border);
    border-radius: 12px; padding: 14px 16px;
  }
  .card .k { font-size: 0.75rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.05em; }
  .card .v { font-size: 1.6rem; font-weight: 700; margin-top: 4px; }
  section h2 { font-size: 1rem; margin-bottom: 10px; color: var(--accent); }
  table { width: 100%; border-collapse: collapse; font-size: 0.85rem; }
  th, td { text-align: left; padding: 8px 10px; border-bottom: 1px solid var(--border); }
  th { color: var(--muted); font-weight: 600; font-size: 0.72rem; text-transform: uppercase; }
  td.num, th.num { text-align: right; }
  .muted { color: var(--muted); }
  .msg { font-size: 0.85rem; min-height: 1.2em; margin-top: 8px; }
  .msg.ok { color: var(--ok); }
  .msg.err { color: var(--err); }
  button {
    background: var(--bg3); color: var(--text); border: 1px solid var(--border);
    border-radius: 8px; padding: 8px 14px; font-size: 0.85rem; cursor: pointer;
  }
  button:hover { border-color: var(--accent); color: var(--accent); }
  button.danger:hover { border-color: var(--err); color: var(--err); }
  label { display: block; font-size: 0.8rem; color: var(--muted); margin: 8px 0 4px; }
  input {
    background: var(--bg); color: var(--text); border: 1px solid var(--border);
    border-radius: 8px; padding: 8px 10px; font-size: 0.9rem; width: 260px; max-width: 100%;
  }
  .row { display: flex; gap: 10px; align-items: end; flex-wrap: wrap; }
  code { color: var(--accent); font-size: 0.8rem; word-break: break-all; }
</style>
</head>
<body>
<header>
  <a href="/"><img src="/site/simbolo_minimo.png" alt="OD" style="width:22px;height:22px;vertical-align:-4px"></a><h1>Meu painel</h1>
  <div id="badge"></div>
</header>
<main>
  <!-- Formato Órion (v1.39.1, pedido do dono 17/10): o MESMO cabeçalho do
       /admin no painel de TODOS — CSS/JS vêm da fonte única injetada pelo
       _com_tema. Aqui só o que é público (saúde, versão, relógio, KPIs de
       sistema); as seções administrativas continuam no /admin. -->
  <div class="od-hero">
    <div class="od-hero-marca"><img src="/site/simbolo_minimo.png" alt="OD" style="width:30px;height:30px"></div>
    <div>
      <div class="od-hero-tag">Omega Drakon · <b id="odVer">…</b>
        <span class="pill" id="odOn"><span class="od-ponto"></span>CARREGANDO</span></div>
      <div class="od-ola" id="odOla">Boa tarde</div>
      <div class="od-hero-data" id="odData">—</div>
      <div class="od-hero-chips">
        <span class="pill" id="odChipUptime">uptime —</span>
        <span class="pill" id="odChipStack">stack —</span>
      </div>
    </div>
    <div class="od-vivos">
      <div class="od-vivo">
        <div class="k">Horário</div>
        <div class="v" id="odRelogio">—</div>
        <div class="k">São Paulo · GMT-3</div>
      </div>
      <div class="od-vivo">
        <div class="k">Tempo</div>
        <div class="v" id="odTempo">—</div>
        <div class="k" id="odTempoDet">carregando…</div>
      </div>
      <div class="od-vivo">
        <div class="k">Saúde do sistema</div>
        <div class="v" id="odSaude">—</div>
        <div class="k" id="odSaudeDet">carregando…</div>
      </div>
    </div>
  </div>
  <div class="od-kpis">
    <div class="od-kpi"><div class="od-kpi-ico od-ico-azul">⚡</div>
      <div><div class="n" id="kpiAcoes">—</div><div class="l">Actions prontas</div></div></div>
    <div class="od-kpi"><div class="od-kpi-ico od-ico-laranja">🧰</div>
      <div><div class="n" id="kpiStack">—</div><div class="l">Stack Nômade</div></div></div>
    <div class="od-kpi"><div class="od-kpi-ico od-ico-roxo">🩺</div>
      <div><div class="n" id="kpiChecks">—</div><div class="l">Checks de saúde</div></div></div>
    <div class="od-kpi"><div class="od-kpi-ico od-ico-verde">⏱</div>
      <div><div class="n" id="kpiUptime">—</div><div class="l">Uptime do núcleo</div></div></div>
  </div>
  <section>
    <h2>Uso da conta</h2>
    <div class="grid" id="stats"></div>
    <div class="muted msg" id="stats-note"></div>
  </section>

  <section>
    <h2>Minha conversa</h2>
    <table><tbody id="hist"></tbody></table>
    <div class="row">
      <button class="danger" id="btn-limpar">🧹 Limpar meu histórico</button>
      <span class="muted msg" id="limpar-msg"></span>
    </div>
  </section>

  <section>
    <h2>Conta</h2>
    <div class="card">
      <b>Trocar senha</b>
      <div class="row">
        <div><label>Senha atual</label><input type="password" id="cur-pass"></div>
        <div><label>Nova senha (mín. 6)</label><input type="password" id="new-pass"></div>
        <button id="btn-trocar-senha">Trocar</button>
      </div>
      <div class="msg" id="senha-msg"></div>
    </div>
    <div class="card" style="margin-top:12px">
      <b>API key</b>
      <p class="muted" style="font-size:0.8rem;margin-top:4px">Chave de app/curl. Rotacionar invalida a antiga na hora.</p>
      <div class="row" style="margin-top:8px">
        <code id="api-key" class="muted">rotacionar gera uma chave nova</code>
        <button class="danger" id="btn-rotacionar">Rotacionar</button>
      </div>
      <div class="msg" id="key-msg"></div>
    </div>
  </section>
</main>
<script>
let token = localStorage.getItem("od_session_token") || "";
let key = localStorage.getItem("od_api_key") || "";

function authHeaders(extra) {
  const h = extra || {};
  if (token) h["Authorization"] = "Bearer " + token;
  else if (key) h["X-API-Key"] = key;
  return h;
}

async function whoAmI() {
  const resp = await fetch("/auth/me", { headers: authHeaders() });
  if (resp.status === 401 || resp.status === 403) {
    location.href = "/chat";
    return null;
  }
  if (!resp.ok) {
    // 27/12: 429/5xx não é falta de login — NÃO mandar para a tela de
    // senha; avisar e tentar de novo (o 429 do /auth/me caía aqui e
    // mandava o dono para o /chat a cada recarga do painel).
    let espera = 2;
    try {
      const d = await resp.json();
      espera = Math.min(30, Math.max(1, Number(d.retry_after_s) || 2));
    } catch (e) {}
    const b = document.getElementById("badge");
    if (b) b.textContent = "⚠ servidor ocupado (HTTP " + resp.status +
      ") — tentando de novo em " + espera + "s…";
    setTimeout(whoAmI, espera * 1000);
    return null;
  }
  const data = await resp.json();
  const role = data.role || "user";
  document.getElementById("badge").innerHTML =
    "👤 <b>" + data.user.username + "</b> · " + role +
    ' · <a href="/chat">💬 Chat</a>' + (role === "admin" ? ' · <a href="/admin">🛡 Admin</a>' : "");
  if (window.odFormato) window.odFormato.nome(data.user.username, role);
  return data;
}

async function loadStats() {
  const resp = await fetch("/history/me/stats", { headers: authHeaders() });
  const note = document.getElementById("stats-note");
  if (!resp.ok) { note.textContent = "Stats indisponível (HTTP " + resp.status + ")."; return; }
  const data = await resp.json();
  const s = data.stats || {};
  const cards = [
    ["Mensagens", s.messages != null ? s.messages : "—"],
    ["Conversas", s.conversations != null ? s.conversations : "—"],
  ];
  const profiles = s.profiles || (s.per_user && s.per_user[data.user_id] ? s.per_user[data.user_id].profiles : {});
  let last = null;
  for (const p of Object.values(profiles)) {
    if (p.last_ts && (!last || p.last_ts > last)) last = p.last_ts;
  }
  cards.push(["Última atividade", last ? new Date(last * 1000).toLocaleString("pt-BR") : "—"]);
  document.getElementById("stats").innerHTML = cards.map(c =>
    '<div class="card"><div class="k">' + c[0] + '</div><div class="v">' + c[1] + "</div></div>"
  ).join("");
}

async function loadHistory() {
  const resp = await fetch("/history/me?limit=20", { headers: authHeaders() });
  const tbody = document.getElementById("hist");
  if (!resp.ok) { tbody.innerHTML = '<tr><td class="muted">Histórico indisponível (HTTP ' + resp.status + ").</td></tr>"; return; }
  const data = await resp.json();
  const msgs = data.messages || [];
  if (!msgs.length) { tbody.innerHTML = '<tr><td class="muted">Nenhuma mensagem ainda.</td></tr>'; return; }
  tbody.innerHTML = msgs.slice(-20).map(m => {
    const who = m.role === "user" ? "🙋" : '<img src="/site/simbolo_minimo.png" alt="OD" style="width:14px;height:14px;vertical-align:-2px">';
    const when = m.ts ? new Date(m.ts * 1000).toLocaleString("pt-BR") : "";
    const text = String(m.content || "").slice(0, 140);
    return "<tr><td>" + who + " " + escapeHtml(text) +
      '</td><td class="muted" style="white-space:nowrap">' + when + "</td></tr>";
  }).join("");
}

function escapeHtml(s) {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

document.getElementById("btn-limpar").onclick = async () => {
  if (!window.confirm("Apagar TODAS as suas conversas?") ) return;
  if (!window.confirm("Confirma de novo? Não dá para desfazer.")) return;
  const resp = await fetch("/history/me", { method: "DELETE", headers: authHeaders() });
  const data = await resp.json().catch(() => ({}));
  const el = document.getElementById("limpar-msg");
  el.textContent = resp.ok ? ("Removidas: " + (data.removed || 0)) : ("Erro HTTP " + resp.status);
  el.className = "msg " + (resp.ok ? "ok" : "err");
  loadStats(); loadHistory();
};

document.getElementById("btn-trocar-senha").onclick = async () => {
  const msg = document.getElementById("senha-msg");
  const cur = document.getElementById("cur-pass").value;
  const nova = document.getElementById("new-pass").value;
  if (!cur || nova.length < 6) { msg.textContent = "Preencha a atual e a nova (mín. 6)."; msg.className = "msg err"; return; }
  const resp = await fetch("/account/password", {
    method: "POST", headers: authHeaders({"Content-Type": "application/json"}),
    body: JSON.stringify({current_password: cur, new_password: nova})
  });
  const data = await resp.json().catch(() => ({}));
  if (resp.ok && data.ok) {
    msg.textContent = "Senha trocada. Faça login novamente com a nova.";
    msg.className = "msg ok";
    localStorage.removeItem("od_session_token");
    setTimeout(() => { location.href = "/chat"; }, 1500);
  } else {
    msg.textContent = data.error || ("Erro HTTP " + resp.status);
    msg.className = "msg err";
  }
};

document.getElementById("btn-rotacionar").onclick = async () => {
  if (!window.confirm("Rotacionar a API key? A antiga para de valer AGORA.")) return;
  const resp = await fetch("/account/api-key", { method: "POST", headers: authHeaders() });
  const data = await resp.json().catch(() => ({}));
  const msg = document.getElementById("key-msg");
  if (resp.ok && data.ok) {
    msg.textContent = "Nova chave: " + data.api_key;
    msg.className = "msg ok";
  } else {
    msg.textContent = data.error || ("Erro HTTP " + resp.status);
    msg.className = "msg err";
  }
};

whoAmI().then(u => { if (u) { loadStats(); loadHistory(); } });
</script>
</body>
</html>
"""


#: Rótulos do seletor de CLI do painel — a ORDEM vem de
#: `APIHandler.SESSAO_CLIS` (fonte única, medida em 19/11). Antes as opções
#: eram fixas no HTML e só listavam auto/OpenCode/Kilo, escondendo as outras
#: 11 CLIs da cascata.
_ROTULOS_CLI = {
    "auto": "CLI: automática (cascata)",
    "kilo": "Kilo", "agy": "Agy", "openclaude": "OpenClaude",
    "cline": "Cline", "codex": "Codex", "qwen": "Qwen",
    "gemini": "Gemini", "claude": "Claude", "opencode": "OpenCode",
    "crush": "Crush", "openclaw": "OpenClaw",
    "interpreter": "Interpreter", "aider": "Aider",
}


def _opcoes_sessao_html() -> str:
    """Opções do seletor de CLI, na ordem real da cascata."""
    return "".join(
        f'<option value="{slug}">{_ROTULOS_CLI.get(slug, slug)}</option>'
        for slug in APIHandler.SESSAO_CLIS
    )


_ADMIN_PAGE_HTML = """<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>OmegaDrakon — Admin</title>
<link rel="icon" href="/site/favicon.png">
<style>
  :root {
    color-scheme: dark;
    --bg: #0A0A0A; --bg2: #111111; --bg3: #171717;
    --text: #F2F2F2; --muted: #9aa3b2; --border: #2C2C2C;
    --accent: #0088FF; --ok: #00D47E; --err: #FF0000; --warn: #FFB800;
  }
  * { margin: 0; padding: 0; box-sizing: border-box; }
  body {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    background: var(--bg); color: var(--text); min-height: 100dvh;
    -webkit-font-smoothing: antialiased;
  }
  header {
    /* Barra do topo fixa (pedido do dono, 22/10): o nome do usuário
       fica visível ao rolar a página. */
    position: sticky; top: 0; z-index: 30;
    padding: 12px 20px; background: var(--bg2);
    border-bottom: 1px solid var(--border);
    display: flex; align-items: center; gap: 16px;
  }
  header a { color: var(--text); text-decoration: none; font-weight: 700; }
  header a:hover { color: var(--accent); }
  /* 30/12/2026 (auditoria de cores do /admin): link dentro do conteudo
     saia no azul padrao do navegador (#9e9eff, fora da paleta). Agora usa
     o Azul Eletrico (canonica); header e nav.adm-menu tem regras proprias. */
  main a { color: var(--accent); }
  header h1 { font-size: 15px; font-weight: 600; margin: 0; color: var(--warn); }
  #badge { margin-left: auto; font-size: 0.85rem; color: var(--muted); }
  #badge b { color: var(--accent); }
  /* 30/12/2026 (134a): grid com trilha 1fr travada em minmax(0,1fr) —
     antes o min-content de um <pre> com linha longa (Canal de
     desenvolvimento: sess-info/sess-log) alargava a secao e a pagina
     inteira ate ~3800px (scroll horizontal). */
  main { max-width: 1080px; margin: 0 auto; padding: 20px; display: grid; grid-template-columns: minmax(0, 1fr); gap: 18px; }
  section h2 { font-size: 1rem; margin-bottom: 10px; color: var(--accent); }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; }
  .card {
    background: var(--bg2); border: 1px solid var(--border);
    border-radius: 12px; padding: 14px 16px;
  }
  .card .k { font-size: 0.75rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.05em; }
  .card .v { font-size: 1.5rem; font-weight: 700; margin-top: 4px; }
  .card .v.ok { color: var(--ok); }
  .card .v.err { color: var(--err); }
  table { width: 100%; border-collapse: collapse; font-size: 0.85rem; }
  th, td { text-align: left; padding: 8px 10px; border-bottom: 1px solid var(--border); }
  th { color: var(--muted); font-weight: 600; font-size: 0.72rem; text-transform: uppercase; }
  td.num, th.num { text-align: right; }
  .muted { color: var(--muted); }
  .msg { font-size: 0.85rem; min-height: 1.2em; margin-top: 8px; }
  .msg.ok { color: var(--ok); }
  .msg.err { color: var(--err); }
  button {
    background: var(--bg3); color: var(--text); border: 1px solid var(--border);
    border-radius: 8px; padding: 6px 12px; font-size: 0.8rem; cursor: pointer;
  }
  button:hover { border-color: var(--accent); color: var(--accent); }
  button.danger:hover { border-color: var(--err); color: var(--err); }
  input {
    background: var(--bg); color: var(--text); border: 1px solid var(--border);
    border-radius: 8px; padding: 6px 10px; font-size: 0.85rem; width: 180px; max-width: 100%;
  }
  /* 30/12/2026 (auditoria de cores do /admin): select e textarea nao tinham
     regra e herdavam o cinza/branco puro do navegador (#858585, #6b6b6b,
     #3b3b3b, #fff — fora da paleta). Mesmas cores do input. */
  select, textarea {
    background: var(--bg); color: var(--text); border: 1px solid var(--border);
    border-radius: 8px; padding: 6px 10px; font-size: 0.85rem;
  }
  textarea { font-family: inherit; }
  select option { background: var(--bg2); color: var(--text); }
  .row { display: flex; gap: 10px; align-items: end; flex-wrap: wrap; }
  .pill { display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 0.72rem; background: var(--bg3); border: 1px solid var(--border); }
  .pill.ok { color: var(--ok); }
  .pill.err { color: var(--err); }
  details summary { cursor: pointer; color: var(--muted); font-size: 0.85rem; margin: 6px 0; }
  pre {
    background: var(--bg2); border: 1px solid var(--border); border-radius: 8px;
    padding: 10px; font-size: 0.75rem; overflow-x: auto; color: var(--muted);
    /* 30/12/2026 (134a): linha longa quebra em vez de rolar de lado
       (dono: "nao gosto de scroll horizontal"). */
    white-space: pre-wrap; overflow-wrap: anywhere;
  }
  /* 30/12/2026: menu das seções do /admin (ordem do dono: "divida as
     seções em páginas"). Links em pílula com as cores do tema; o ativo
     fica na cor de destaque. Sem style inline. */
  nav.adm-menu { display: flex; flex-wrap: wrap; gap: 8px; }
  nav.adm-menu a {
    display: inline-block; padding: 5px 12px; border: 1px solid var(--border);
    border-radius: 999px; background: var(--bg2); color: var(--text);
    text-decoration: none; font-size: 0.8rem;
  }
  nav.adm-menu a:hover { border-color: var(--accent); color: var(--accent); }
  nav.adm-menu a.ativo { border-color: var(--accent); color: var(--accent); background: var(--bg3); }
  [hidden] { display: none !important; }
</style>
</head>
<body>
<header>
  <a href="/"><img src="/site/simbolo_minimo.png" alt="OD" style="width:22px;height:22px;vertical-align:-4px"></a><h1>🛡 Admin</h1>
  <div id="badge"></div>
</header>
<main>
  <!-- Formato Órion (referência analisada do dono, 17/10): herói de
       saudação + faixa de KPIs. O JS do script único preenche tudo a
       partir das MESMAS fontes das seções abaixo. -->
  <div class="od-hero">
    <div class="od-hero-marca"><img src="/site/simbolo_minimo.png" alt="OD" style="width:30px;height:30px"></div>
    <div>
      <div class="od-hero-tag">Omega Drakon · <b id="odVer">…</b>
        <span class="pill" id="odOn"><span class="od-ponto"></span>CARREGANDO</span></div>
      <div class="od-ola" id="odOla">Boa tarde, dono</div>
      <div class="od-hero-data" id="odData">—</div>
      <div class="od-hero-chips">
        <span class="pill" id="odChipBuild">build —</span>
        <span class="pill" id="odChipUptime">uptime —</span>
        <span class="pill" id="odChipStack">stack —</span>
      </div>
    </div>
    <div class="od-vivos">
      <div class="od-vivo">
        <div class="k">Horário</div>
        <div class="v" id="odRelogio">—</div>
        <div class="k">São Paulo · GMT-3</div>
      </div>
      <div class="od-vivo">
        <div class="k">Tempo</div>
        <div class="v" id="odTempo">—</div>
        <div class="k" id="odTempoDet">carregando…</div>
      </div>
      <div class="od-vivo">
        <div class="k">Saúde</div>
        <div class="v" id="odSaude">—</div>
        <div class="k" id="odSaudeDet">carregando…</div>
      </div>
    </div>
  </div>
    <div class="od-kpis">
    <div class="od-kpi" title="Actions prontas: quantas actions (comandos) existem no catálogo do núcleo (/actions). Elas podem ser executadas ou enfileiradas em Tarefas."><div class="od-kpi-ico od-ico-azul">⚡</div>
      <div><div class="n" id="kpiAcoes">—</div><div class="l">Actions prontas</div></div></div>
    <div class="od-kpi" title="Stack Nômade: ferramentas do stack que estão ligadas sobre o total (ex.: 5/9). Lidas de /dashboard/stats."><div class="od-kpi-ico od-ico-laranja">🧰</div>
      <div><div class="n" id="kpiStack">—</div><div class="l">Stack Nômade</div></div></div>
    <div class="od-kpi" title="Checks de saúde: checks do /health que estão OK sobre o total (ex.: 37/37). Mesmo resultado da pílula ONLINE/DEGRADADO do topo."><div class="od-kpi-ico od-ico-roxo">🩺</div>
      <div><div class="n" id="kpiChecks">—</div><div class="l">Checks de saúde</div></div></div>
    <div class="od-kpi" title="Uptime do núcleo: tempo desde que o od-core subiu (ex.: 1m). Zera a cada reinício."><div class="od-kpi-ico od-ico-verde">⏱</div>
      <div><div class="n" id="kpiUptime">—</div><div class="l">Uptime do núcleo</div></div></div>
  </div>

  <section>
    <h2>Visão do sistema (System Overview)
      <span class="pill" id="sys-resumo">…</span></h2>
    <p class="muted" style="font-size:0.8rem;margin-bottom:8px">
      Um card por subsistema — tudo lido das MESMAS fontes de sempre
      (/health · /supervision · /dashboard/stats · /actions), sem busca
      nova. Bloco sem dado, o campo fica "—"; verde só com dado existindo.
    </p>
    <div class="grid" id="sys"></div>
    <details><summary>Loops do núcleo (/supervision)</summary><pre id="loops">—</pre></details>
    <details><summary>Métricas do orquestrador (/dashboard/stats)</summary><pre id="metrics">—</pre></details>
    <details><summary>Stack Nômade — ferramentas ativas (DECISÃO FINAL)</summary><pre id="nomadTools">—</pre></details>
    <div class="row" style="margin-top:8px">
      <button id="btn-refresh">↻ Atualizar</button>
      <span class="muted msg" id="sys-msg"></span>
    </div>
  </section>

  <section>
    <h2>Ferramentas estacionadas <span class="pill" id="nomad-resumo">…</span></h2>
    <p class="muted" style="font-size:0.8rem;margin-bottom:8px">
      Estacionar economiza RAM <b>sem apagar nada</b> (imagens e notas ficam);
      religar é <code>compose start</code> — a volta leva segundos. Chip verde =
      no ar, âmbar = estacionado, com botão <b>Religar</b>. O estado vem do
      <b>container</b> (compose) cruzado com a sonda HTTP (o que o /health vê);
      religar também é no-op no que já está no ar.
    </p>
    <div id="nomad-lista" style="display:flex;flex-wrap:wrap;gap:6px;font-size:0.85rem">— carregando… —</div>
    <div class="row" style="margin-top:10px">
      <button id="nomad-refresh">↻ Atualizar</button>
      <span class="muted msg" id="nomad-msg"></span>
    </div>
  </section>

  <section>
    <h2>IAs no projeto <span class="pill" id="ia-resumo">…</span></h2>
    <p class="muted" style="font-size:0.8rem;margin-bottom:8px">
      O que a PRÓXIMA IA vai encontrar: checkpoint vigente, árvore suja e
      há quanto tempo ninguém registra (regra 24 · tools/brief_multi_ia.py).
      Registro parado há horas com árvore suja é lote órfão.
    </p>
    <div class="grid" id="iaCards"></div>
    <details style="margin-top:10px"><summary>Árvore de trabalho (git status)</summary>
      <pre id="iaArvore">—</pre></details>
    <details><summary>Prioridades P0/P1 abertas</summary><pre id="iaPrio">—</pre></details>
  </section>

  <section>
    <h2>Google (Drive · Agenda · Gmail)</h2>
    <p class="muted" style="font-size:0.8rem;margin-bottom:8px">
      Páginas internas de configuração. Saíram do site público em 2026-10-10
      (vazavam IP local, o número do projeto e o client_id) — agora exigem a
      sua sessão de dono. O link abre já com o token da sessão.
    </p>
    <div class="row">
      <a id="g-apis" href="/admin/google/apis">⚙️ Habilitar as 3 APIs</a>
      <a id="g-auth" href="/admin/google/auth" style="margin-left:12px">🔑 Autorizar o Google</a>
    </div>
  </section>

  <section>
    <h2>Ideias (txt.txt)</h2>
    <p class="muted" style="font-size:0.8rem;margin-bottom:8px">
      Canal do DONO: ideias de melhoria e pedidos de informação que o
      sistema ainda não cobre. Escreva aqui e leia de qualquer lugar
      (site ou app) — é o mesmo arquivo que o orquestrador/leitura do
      sistema consomem.
    </p>
    <textarea id="ideias-texto" placeholder="Ex.: o sistema não sabe o valor do dólar — criar action de cotação..."
      style="width:100%;min-height:110px;background:var(--bg);color:var(--text);border:1px solid var(--border);border-radius:8px;padding:10px;font-size:0.85rem;font-family:inherit"></textarea>
    <div class="row" style="margin-top:8px">
      <button id="ideias-load">↻ Carregar</button>
      <button id="ideias-save" style="border-color:var(--accent);color:var(--accent)">💾 Salvar txt.txt</button>
      <button id="ideias-clear" class="danger">🗑 Zerar</button>
      <span class="muted msg" id="ideias-msg"></span>
    </div>
  </section>

  <section>
    <h2>Canal de desenvolvimento</h2>
    <p class="muted" style="font-size:0.8rem;margin-bottom:8px">
      A ideia vem do <b>txt.txt</b> (seção <b>Ideias (txt.txt)</b> — escreva
      lá) e aperte <b>▶ Ativar desenvolvimento</b>. O canal faz três coisas:
      <b>txt.txt vazio → não faz nada</b>; <b>ideia igual a uma sessão já
      concluída → avisa "já implementado" e pergunta se quer limpar o
      txt.txt</b>; <b>ideia nova → a CLI analisa viabilidade, prós, contras
      e alternativas, publica a análise na caixa abaixo e implementa a
      melhor opção</b>, validando com a suíte antes de commitar. Se precisar
      de autorização, pergunta na <b>caixa de desenvolvimento</b> — responda
      ali que a sessão retoma. A fila <code>pedido.txt</code> foi removida
      (2026-10-08): o canal agora é só sob demanda.
    </p>
    <div class="row">
      <button id="sess-ativar" style="border-color:var(--accent);color:var(--accent)">▶ Ativar desenvolvimento</button>
      <button id="sess-parar" class="danger">⏹ Parar</button>
      <select id="sess-cli" style="background:var(--bg);color:var(--text);border:1px solid var(--border);border-radius:8px;padding:8px;font-size:0.85rem">__SESSAO_CLIS_OPCOES__</select>
      <span class="pill" id="sess-estado">sessão: —</span>
      <span class="muted msg" id="sess-msg"></span>
    </div>
    <pre id="sess-info" style="display:none;max-height:150px;overflow:auto;margin-top:8px">—</pre>
    <div style="margin-top:10px">
      <h3 style="font-size:0.95rem;margin-bottom:6px">Caixa de desenvolvimento (autorizações)</h3>
      <div id="sess-caixa" style="max-height:220px;overflow:auto;border:1px solid var(--border);border-radius:8px;padding:8px;font-size:0.82rem;white-space:pre-wrap;word-break:break-word">— nenhuma mensagem —</div>
      <div class="row" style="margin-top:6px">
        <input id="sess-resposta" placeholder="Resposta/autorização para a sessão..."
          style="flex:1;min-width:200px;background:var(--bg);color:var(--text);border:1px solid var(--border);border-radius:8px;padding:8px;font-size:0.85rem">
        <button id="sess-enviar">➤ Enviar</button>
        <button id="sess-limpar-caixa" class="danger">🗑 Limpar caixa</button>
      </div>
    </div>
    <details style="margin-top:8px">
      <summary class="muted" style="cursor:pointer;font-size:0.85rem">Log da sessão</summary>
      <pre id="sess-log" style="max-height:220px;overflow:auto;margin-top:6px">—</pre>
    </details>
  </section>

  <section>
    <h2>Limitações (registro automático)</h2>
    <p class="muted" style="font-size:0.8rem;margin-bottom:8px">
      O que o sistema NÃO soube responder — registrado sozinho:
      fallback honesto esgotado e action degradada (sem rede, fonte
      indisponível). Cada linha é uma candidata a melhoria: resolva,
      teste e limpe.
    </p>
    <div class="row">
      <button id="lim-load">↻ Carregar</button>
      <button id="lim-clear" class="danger">🗑 Limpar registro</button>
      <span class="pill" id="lim-total">total: —</span>
      <span class="muted msg" id="lim-msg"></span>
    </div>
    <pre id="lim-lista" style="display:none;max-height:220px;overflow:auto">—</pre>
  </section>

  <section>
    <h2>Rádio — acervo e cantores</h2>
    <p class="muted" style="font-size:0.8rem;margin-bottom:8px">
      Curadoria do acervo (ordem do dono, 17/11): <b>excluir</b> a música que
      você não gosta (sai do disco, do banco e das playlists, e não volta em
      pedido futuro) e <b>liberar</b> uma música específica de um cantor da
      lista de indesejados — a lista negra é por música
      (<code>data/musicas_bloqueadas.txt</code>) e a exceção também
      (<code>data/cantores_excecoes.txt</code>). Tudo funciona igual na
      <a href="/radio-pro">área do ouvinte</a>, que também é sua.
    </p>

    <h3 style="font-size:0.95rem;margin-bottom:6px">Músicas do acervo</h3>
    <div class="row">
      <input id="mus-busca" placeholder="Buscar por artista ou música" style="flex:1;min-width:200px">
      <button id="mus-buscar">🔎 Buscar</button>
      <button id="mus-refresh">↻ Carregar</button>
      <span class="muted msg" id="mus-msg"></span>
    </div>
    <div id="mus-lista" style="margin-top:10px;max-height:340px;overflow:auto;border:1px solid var(--border);border-radius:8px;padding:8px">— carregando… —</div>

    <div style="display:flex;gap:22px;flex-wrap:wrap;margin-top:14px">
      <div style="flex:1;min-width:280px">
        <h3 style="font-size:0.95rem;margin-bottom:6px">Músicas bloqueadas</h3>
        <p class="muted" style="font-size:0.78rem;margin-bottom:6px">
          Não voltam ao acervo nem por pedido de link.
        </p>
        <div class="row">
          <input id="blq-artista" placeholder="Artista" style="width:132px">
          <input id="blq-titulo" placeholder="Título" style="width:132px">
          <button id="blq-add" style="border-color:var(--accent);color:var(--accent)">＋ Bloquear</button>
        </div>
        <div id="blq-lista" style="margin-top:8px">— carregando… —</div>
      </div>
      <div style="flex:1;min-width:280px">
        <h3 style="font-size:0.95rem;margin-bottom:6px">Exceções (cantor bloqueado)</h3>
        <p class="muted" style="font-size:0.78rem;margin-bottom:6px">
          O cantor continua bloqueado, mas ESTA música fica no acervo.
        </p>
        <div class="row">
          <input id="exc-artista" placeholder="Artista" style="width:132px">
          <input id="exc-titulo" placeholder="Título" style="width:132px">
          <button id="exc-add" style="border-color:var(--accent);color:var(--accent)">＋ Liberar</button>
        </div>
        <div id="exc-lista" style="margin-top:8px">— carregando… —</div>
      </div>
    </div>

    <h3 style="font-size:0.95rem;margin:18px 0 6px">Decisões pendentes (24 h)</h3>
    <p class="muted" style="font-size:0.8rem;margin-bottom:8px">
      Faixa de cantor ou música bloqueada que tocou para o ouvinte e está
      esperando você: <b>permitir</b> mantém no acervo (vira exceção) e
      <b>sem decisão em 24 h</b> ela é apagada automaticamente.
    </p>
    <div id="dec-lista" style="margin-top:6px">— nenhuma pendente —</div>

    <h3 style="font-size:0.95rem;margin:18px 0 6px">Cantores indesejados</h3>
    <p class="muted" style="font-size:0.8rem;margin-bottom:8px">
      Lista do dono (fila A2, 05/11): se um ouvinte pedir música de um
      artista daqui, ela <b>toca uma vez</b> para ele e depois sai do acervo
      (arquivo, banco e playlists) — a não ser que a música esteja nas
      exceções acima. A mesma lista mora em
      <code>data/cantores_indesejados.txt</code> — dá para editar à mão; aqui
      é o atalho, inclusive do celular.
    </p>
    <div class="row">
      <input id="cantor-nome" placeholder="Nome do cantor (ex.: Annita)" style="width:230px">
      <button id="cantor-add" style="border-color:var(--accent);color:var(--accent)">＋ Incluir</button>
      <button id="cantor-refresh">↻ Carregar</button>
      <span class="muted msg" id="cantor-msg"></span>
    </div>
    <div id="cantor-lista" style="margin-top:10px">— carregando… —</div>
    <details style="margin-top:8px">
      <summary>Marcadas para apagar depois de tocar</summary>
      <table style="margin-top:6px">
        <thead><tr><th>Artista</th><th>Título</th><th>Marcada em</th></tr></thead>
        <tbody id="cantor-pendentes"><tr><td colspan="3" class="muted">— nenhuma —</td></tr></tbody>
      </table>
    </details>
    <details style="margin-top:8px">
      <summary>Arquivo como está (data/cantores_indesejados.txt)</summary>
      <pre id="cantor-arquivo" style="max-height:200px;overflow:auto">—</pre>
    </details>

    <h3 style="font-size:0.95rem;margin:18px 0 6px">Atualizador do acervo</h3>
    <p class="muted" style="font-size:0.8rem;margin-bottom:8px">
      Fecha o ciclo das faixas que entraram pela quarentena:
      <b>enriquece</b> o que falta (curiosidade, pronúncia, ano e gênero via
      Gemini), <b>reclassifica</b> pelo TCON (tira de <code>Outros/</code>),
      <b>reindexa</b> banco e playlists na estação e <b>aquece as letras</b>.
      Roda em segundo plano — pode fechar a página. Não apaga nem move música
      para fora do acervo; só troca de pasta dentro dele.
    </p>
    <div class="row">
      <button id="acervo-atualizar" style="border-color:var(--accent);color:var(--accent)">▶ Atualizar acervo</button>
      <button id="acervo-refresh">↻ Estado</button>
      <span class="muted msg" id="acervo-msg"></span>
    </div>
    <div id="acervo-estado" style="margin-top:8px">— carregando… —</div>
  </section>

  <section>
    <h2>Contas</h2>
    <table>
      <thead><tr>
        <th>Usuário</th><th>E-mail</th><th class="num">Msgs</th>
        <th class="num">Sessões</th><th>Criada em</th><th>Papel</th><th>Ações</th>
      </tr></thead>
      <tbody id="users"></tbody>
    </table>
    <div class="msg" id="users-msg"></div>
  </section>

  <section>
    <h2>Baldes sem conta (legado)</h2>
    <table><tbody id="buckets"></tbody></table>
  </section>

  <section>
    <h2>Registro Mestre (peças)</h2>
    <p class="muted" style="font-size:0.8rem;margin-bottom:8px">
      Cadastro de todas as peças físicas do ecossistema. O público consulta
      pelo ID gravado na peça em <a href="/site/verificacao.html">/site/verificacao.html</a>
      — lá aparecem nome, coleção, status e o <b>username</b> de quem registrou;
      <b>preço e notas nunca saem daqui</b>. Status: estoque → vendida →
      registrada (registrar exige o username de quem comprou — o QR é a
      prova de posse).
    </p>
    <div class="row">
      <input id="reg-nome" placeholder="Nome (ex.: Anel Abissal)" style="width:180px">
      <select id="reg-frente" title="Frente do ID (FRENTE-TIPO-AAAA-NNNN)" style="background:var(--bg);color:var(--text);border:1px solid var(--border);border-radius:8px;padding:6px;font-size:0.85rem">
        <option value="NV" selected>NV (joias)</option>
        <option value="PROD">PROD</option>
        <option value="SYS">SYS</option>
        <option value="NUC">NUC</option>
        <option value="SUP">SUP</option>
      </select>
      <select id="reg-tipo" title="Tipo do ID" style="background:var(--bg);color:var(--text);border:1px solid var(--border);border-radius:8px;padding:6px;font-size:0.85rem">
        <option value="SJ">SJ (semi-joia)</option>
        <option value="PE" selected>PE (peça especial)</option>
        <option value="COD">COD</option>
        <option value="MAN">MAN</option>
        <option value="AUTH">AUTH</option>
        <option value="COL">COL</option>
        <option value="EMB">EMB</option>
        <option value="CART">CART</option>
      </select>
      <input id="reg-colecao" title="Frente NV: só entra peça em coleção com ciclo ABERTO (crie abaixo)"
        placeholder="Coleção (NV: obrigatória/aberta)" style="width:170px">
      <select id="reg-kind" style="background:var(--bg);color:var(--text);border:1px solid var(--border);border-radius:8px;padding:6px;font-size:0.85rem">
        <option value="exclusiva">exclusiva</option>
        <option value="publica">pública</option>
      </select>
      <input id="reg-codigo" placeholder="Cód. gravado (auto se vazio)" style="width:170px">
      <input id="reg-preco" type="number" step="0.01" min="0" placeholder="Preço R$" style="width:110px">
      <button id="reg-add" style="border-color:var(--accent);color:var(--accent)">＋ Cadastrar peça</button>
      <button id="reg-refresh">↻ Carregar</button>
      <span class="muted msg" id="reg-msg"></span>
    </div>
    <div class="row" style="margin-top:6px">
      <input id="reg-notas" placeholder="Notas internas (opcional — nunca públicas)"
        style="flex:1;min-width:220px">
    </div>
    <table style="margin-top:10px">
      <thead><tr>
        <th>ID</th><th>Foto</th><th>Nome</th><th>Coleção</th><th>Tipo</th>
        <th>Cód. gravado</th><th>Status</th><th>Dono</th>
        <th class="num">Preço R$</th><th>Ações</th>
      </tr></thead>
      <tbody id="reg-pecas"><tr><td colspan="10" class="muted">Carregando…</td></tr></tbody>
    </table>
    <p class="muted" style="font-size:0.75rem;margin-top:6px">
      📷 envia a foto do produto (reduzida aqui no navegador; o público vê em
      /site/verificacao.html) · 💬 abre a sala de bate-papo da peça — leitura
      pública, escrita com conta, ✕ apaga mensagem (moderação).
    </p>

    <h3 style="margin-top:16px">Coleções (ciclo fechado — frente NV)</h3>
    <p class="muted" style="font-size:0.8rem;margin-bottom:8px">
      Regra do Protocolo NV: <b>coleção é ciclo fechado — uma vez encerrada,
      nunca é reeditada</b> (não existe reabrir, renomear nem apagar). Peça NV
      só nasce em coleção com ciclo <b>aberto</b>. Encerrar é para sempre:
      confirme só quando a série estiver de fato fechada.
    </p>
    <div class="row">
      <input id="col-nome" placeholder="Nova coleção (ex.: DRAKONIS)" style="width:200px">
      <button id="col-add" style="border-color:var(--accent);color:var(--accent)">＋ Abrir ciclo</button>
      <span class="muted msg" id="col-msg"></span>
    </div>
    <table style="margin-top:10px">
      <thead><tr>
        <th>Coleção</th><th>Ciclo</th><th class="num">Peças</th>
        <th>Aberta em</th><th>Encerrada em</th><th>Ações</th>
      </tr></thead>
      <tbody id="col-lista"><tr><td colspan="6" class="muted">Carregando…</td></tr></tbody>
    </table>
  </section>

  <section>
    <h2>Downloads (fila resumable)</h2>
    <p class="muted" style="font-size:0.8rem;margin-bottom:8px">
      Fila de downloads do servidor (Parte D do NOMAD): modelos, datasets e
      documentos grandes. Retomada por <code>Range</code> — um restart no
      meio não zera 14 GB —, retry com backoff, dedup por URL+destino e
      cancelamento preservando o parcial. O progresso chega ao vivo por SSE.
    </p>
    <div class="row">
      <input id="dl-url" placeholder="https://…/arquivo.bin" style="flex:1;min-width:260px">
      <input id="dl-destino" placeholder="destino (opcional, sob downloads/)" style="width:210px">
      <select id="dl-prioridade" title="prioridade na fila">
        <option value="alta">alta</option>
        <option value="normal" selected>normal</option>
        <option value="baixa">baixa</option>
      </select>
      <button id="dl-add" style="border-color:var(--accent);color:var(--accent)">↓ Baixar</button>
      <button id="dl-refresh">↻ Carregar</button>
      <span class="muted msg" id="dl-msg"></span>
    </div>
    <table style="margin-top:10px">
      <thead><tr>
        <th>ID</th><th>Arquivo</th><th>Prior.</th><th>Progresso</th><th>Status</th>
        <th>Tentativas</th><th class="num">Bytes</th><th>Ações</th>
      </tr></thead>
      <tbody id="dl-jobs"><tr><td colspan="8" class="muted">Carregando…</td></tr></tbody>
    </table>
    <p class="muted" style="font-size:0.75rem;margin-top:6px">
      📡 ao vivo por SSE (<code>/admin/downloads/events</code>); se a conexão
      cair, o painel volta a consultar sozinho. ✕ cancela (o parcial fica
      guardado), 🗑 apaga o registro (só de job já terminado — o arquivo em
      disco não é mexido).
    </p>
  </section>

  <section>
    <h2>Tarefas (Task Queue)</h2>
    <p class="muted" style="font-size:0.8rem;margin-bottom:8px">
      Fila assíncrona do servidor (R1): a task roda pelo catálogo de actions
      com retry exponencial + jitter e cai em <b>dead letter</b> quando
      esgota. O histórico de concluídas é limitado por
      <code>OD_TASK_QUEUE_KEEP_COMPLETED</code> (200 por padrão) e podado
      sozinho pelas mais antigas. Fila desligada responde 503.
    </p>
    <div class="row">
      <select id="tq-status" title="filtrar por status">
        <option value="">todas</option>
        <option value="pending">pendentes</option>
        <option value="running">rodando</option>
        <option value="completed">concluídas</option>
        <option value="failed">falhas</option>
        <option value="dead_letter">dead letter</option>
      </select>
      <button id="tq-refresh">↻ Carregar</button>
      <span class="muted msg" id="tq-msg"></span>
    </div>
    <!-- Criação de task (14/11, backlog §4): a mesma coisa que o
         POST /admin/tasks aceita — action do catálogo + payload JSON
         objeto. O servidor valida; aqui só enfileira e pinta. -->
    <div class="row" style="margin-top:8px;gap:6px;flex-wrap:wrap;align-items:center">
      <select id="tq-nova-action" title="action do catálogo (GET /actions)"></select>
      <input type="text" id="tq-nova-payload"
             placeholder='payload JSON (objeto) — ex.: {"path": "data/x.txt"}'
             style="flex:1;min-width:240px;font-size:0.78rem">
      <button id="tq-nova" title="POST /admin/tasks">＋ Enfileirar</button>
    </div>
    <div class="row" id="tq-resumo" style="font-size:0.78rem;gap:14px;margin-top:8px;align-items:center">
      <span class="muted">carregando…</span>
    </div>
    <table style="margin-top:10px">
      <thead><tr>
        <th>Tarefa</th><th>Status</th><th>Tentativas</th><th>Criada</th>
        <th>Duração</th><th>Resultado / erro</th><th>Ações</th>
      </tr></thead>
      <tbody id="tq-tasks"><tr><td colspan="7" class="muted">Carregando…</td></tr></tbody>
    </table>
    <p class="muted" style="font-size:0.75rem;margin-top:6px">
      📡 ao vivo por SSE (<code>/admin/tasks/events</code>). ⟳ reenfileira
      falha/dead letter como task nova; 🗑 apaga o registro terminal
      (concluída ou dead letter) — o histórico é o que a poda consome.
    </p>
  </section>

  <section>
    <h2>Auto-update (modelos/conteúdo)</h2>
    <p class="muted" style="font-size:0.8rem;margin-bottom:8px">
      Parte E do NOMAD: o servidor atualiza o que consome sozinho, mas só
      dentro da <b>janela</b>, depois do <b>cool-off</b>, sem passar do
      <b>cap de bytes</b> e nunca num <b>major</b> (é com você). Três
      falhas duras e o alvo se <b>desliga sozinho</b> com o motivo gravado —
      religar é seu, aqui embaixo. O dry-run é o MESMO caminho do ciclo,
      só que sem executar.
    </p>
    <div class="row">
      <span class="muted" id="au-config" style="font-size:0.8rem">carregando…</span>
      <span style="flex:1"></span>
      <button id="au-dry">🧪 Dry-run</button>
      <button id="au-refresh">↻ Carregar</button>
      <span class="muted msg" id="au-msg"></span>
    </div>
    <table style="margin-top:10px">
      <thead><tr>
        <th>Alvo</th><th>Categoria</th><th>Versão</th><th>Status</th>
        <th>Falhas</th><th>Último ciclo</th><th>Ações</th>
      </tr></thead>
      <tbody id="au-alvos"><tr><td colspan="7" class="muted">Carregando…</td></tr></tbody>
    </table>
    <pre id="au-decisoes" class="muted" style="font-size:0.72rem;margin-top:8px;display:none"></pre>
    <div class="muted" id="au-metricas" style="font-size:0.75rem;margin-top:8px"></div>
    <p class="muted" style="font-size:0.75rem;margin-top:6px">
      Alvos de arquivo entram pelo manifesto <code>data/auto_update_alvos.json</code>
      (url + sha256 + versão de destino — edite e salve, o ciclo pega na
      próxima janela). O índice RAG (<code>indice-rag</code>) se atualiza
      sozinho quando <code>docs/</code> ou <code>knowledge/</code> mudam.
      🧪 dry-run mostra o que o próximo ciclo FARIA; ⟳ religa um alvo
      desligado (zera as falhas).
    </p>
  </section>

  <section>
    <h2>Ferramentas (Supply Depot)</h2>
    <p class="muted" style="font-size:0.8rem;margin-bottom:8px">
      Parte F do NOMAD: o catálogo de ferramentas do orquestrador virou
      registro de verdade. Toda entrada passa por <b>pré-voo</b> — conflito
      (nome de outra fonte? recusa), versão (downgrade não entra, major
      exige sua confirmação) e tamanho — e toda atualização guarda
      <b>backup</b> da versão anterior, com <b>rollback</b> de um clique.
      Suas personalizações (descrição/params) <b>sobrevivem</b> a qualquer
      atualização. Ferramenta gerada pelo <code>/gerar</code> agora
      <b>persiste</b>: reiniciou o core, ela continua lá.
    </p>
    <div class="row">
      <input id="fr-nome" placeholder="nome (ex.: util.calcular)" style="flex:1;min-width:180px">
      <input id="fr-versao" placeholder="1.0.0" style="width:80px">
      <input id="fr-desc" placeholder="descrição" style="flex:1;min-width:160px">
      <button id="fr-add" style="border-color:var(--accent);color:var(--accent)">＋ Instalar</button>
      <button id="fr-refresh">↻ Carregar</button>
      <button id="fr-export" title="baixar catálogo + código + histórico em JSON">⤓ Exportar</button>
      <button id="fr-import-btn" title="restaurar catálogo de um JSON">⤒ Importar</button>
      <input id="fr-import" type="file" accept=".json,application/json" style="display:none">
      <span class="muted msg" id="fr-msg"></span>
    </div>
    <textarea id="fr-codigo" rows="5" spellcheck="false"
      placeholder="def calcular(**params):&#10;    return {&quot;ok&quot;: True, &quot;result&quot;: ...}"
      style="width:100%;margin-top:8px;font-family:monospace;font-size:0.8rem"></textarea>
    <table style="margin-top:10px">
      <thead><tr>
        <th>Ferramenta</th><th>Versão</th><th>Origem</th>
        <th class="num">Tam</th><th>Custom</th><th>Histórico</th><th>Ações</th>
      </tr></thead>
      <tbody id="fr-lista"><tr><td colspan="7" class="muted">Carregando…</td></tr></tbody>
    </table>
    <p class="muted" style="font-size:0.75rem;margin-top:6px">
      ✎ edita a descrição (sobrevive a atualizações); ⟲ volta para a versão
      anterior (backup em <code>data/ferramentas_backup/</code>); ✕
      desinstala (o arquivo é preservado no backup); ⤓/⤒ exporta/importa o
      catálogo inteiro em JSON (código + histórico; importar substitui ou
      mescla, sempre com confirmação). No bot, <code>/gerar</code> cria
      ferramentas novas e avisa conflito antes de gastar o LLM.
    </p>
  </section>

  <section>
    <h2>Vigia da Rede (dispositivo desconhecido)</h2>
    <p class="muted" style="font-size:0.8rem;margin-bottom:8px">
      O aviso <b>"Dispositivo(s) desconhecido(s) na rede"</b> chega no
      Telegram e no app — e é <b>aqui</b> que se responde. Cada linha mostra
      se o aparelho está <b>conectado agora</b>, quando foi visto pela
      última vez e desde quando está pendente. <b>Reconhecer</b> é da casa
      (os avisos param na hora); <b>Bloquear</b> é modo de operador — põe o
      MAC na lista de negação do roteador pela UI real (leva até ~2 min e
      pede confirmação). No chat do OD vale a mesma coisa: digite
      <i>"reconhece o dispositivo"</i> ou <i>"bloqueia o 2"</i>.
    </p>
    <div class="row">
      <span class="muted" id="vigia-resumo" style="font-size:0.8rem">carregando…</span>
      <span style="flex:1"></span>
      <button id="vigia-refresh">↻ Carregar</button>
      <span class="muted msg" id="vigia-msg"></span>
    </div>
    <div id="vigia-seg-box" style="display:none;margin-top:8px;padding:8px 10px;border:1px solid #FFB800;border-radius:6px;background:rgba(255,184,0,0.12);font-size:0.82rem">
      <div class="row" style="align-items:center">
        <span id="vigia-seg-texto"></span>
        <span style="flex:1"></span>
        <button data-acao="conhecer" data-alvo="seguranca">✅ Reconhecer segurança</button>
      </div>
    </div>
    <table style="margin-top:10px">
      <thead><tr>
        <th>#</th><th>MAC</th><th>Nome</th><th>Fabricante</th><th>IP</th>
        <th>Status</th><th>Última vez</th><th>Pendente desde</th>
        <th>Entradas</th><th>Ações</th>
      </tr></thead>
      <tbody id="vigia-lista"><tr><td colspan="10" class="muted">Carregando…</td></tr></tbody>
    </table>
    <p class="muted" style="font-size:0.75rem;margin-top:6px">
      Inventário em <code>logs/network_watchdog_estado.json</code> (Vigia da
      Rede, ciclo de 5 min via <code>network-watchdog.timer</code>). Sem
      pendências a tabela fica vazia e o aviso para de repetir.
      <b>Rastreio (19/12):</b> a coluna <b>Entradas</b> mostra quantas vezes
      o aparelho entrou e a hora da entrada atual; pendente na rede há mais
      de 24 h fica <b>🔇 silenciado</b> — some do Telegram, continua aqui —
      e volta a avisar sozinho quando <b>reaparecer</b>. "MAC aleatorizado"
      é privacidade de celular (MAC sorteado por rede), não invasor.
    </p>
  </section>
  <section>
    <h2>Atualizador de SO</h2>
    <p class="muted" style="font-size:0.8rem;margin-bottom:8px">
      O timer aplica sozinho aos domingos 03:00 — e <b>este botão aplica
      agora</b>. O ciclo é o mesmo: <code>apt update</code> +
      <code>full-upgrade</code> + <code>autoremove</code>, <code>fwupdmgr</code>
      e, se a máquina pedir, <b>reboot em +5 min</b>. Roda como root na unit
      <code>od-os-updater-forcar.service</code> (o od-core é <code>alex</code> e
      apt/dpkg exigem root) e nada acontece sem as <b>duas confirmações</b>.
      O desfecho do ciclo — concluído ou falhou, com o passo que quebrou —
      chega no seu <b>Telegram</b>, mesmo que você feche o painel.
    </p>
    <div class="row">
      <span class="muted" id="so-resumo" style="font-size:0.8rem">carregando…</span>
      <span style="flex:1"></span>
      <button id="so-aplicar" class="danger">⚠ Aplicar atualizações</button>
      <span class="muted msg" id="so-msg"></span>
    </div>
    <div id="so-secoes"></div>
  </section>
  <section>
    <h2>Comparador de modelos</h2>
    <p class="muted" style="font-size:0.8rem;margin-bottom:8px">
      O mesmo prompt vai para <b>2 a 4 IAs da cadeia do chat ao mesmo tempo</b>,
      com a resposta e a latência lado a lado. É a comparação ao vivo — a
      resposta de cada modelo é um retrato do agora, nada fica em cache.
      Um modelo que falha não derruba os outros: o erro aparece no cartão dele.
      Embaixo de cada nome vem o <b>custo de máquina</b> medido durante a
      chamada (CPU e RAM). Como as chamadas correm em paralelo, esse número é
      do <b>servidor inteiro</b> — numa comparação simultânea ele aparece
      parecido em todos os cartões; a diferença real fica na latência.
    </p>
    <div class="row" style="margin-bottom:8px">
      <span class="muted" id="cmp-modelos" style="font-size:0.8rem">carregando modelos…</span>
      <span style="flex:1"></span>
      <button id="cmp-comparar">⚖ Comparar</button>
      <span class="muted msg" id="cmp-msg"></span>
    </div>
    <textarea id="cmp-prompt" rows="3" placeholder="Prompt que vai igual para todos os modelos selecionados…"
      style="width:100%;box-sizing:border-box"></textarea>
    <div id="cmp-resultado" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:12px;margin-top:10px"></div>
  </section>
</main>
<script>
let token = localStorage.getItem("od_session_token") || "";
let key = localStorage.getItem("od_api_key") || "";

function authHeaders(extra) {
  const h = extra || {};
  if (token) h["Authorization"] = "Bearer " + token;
  else if (key) h["X-API-Key"] = key;
  return h;
}

async function whoAmI() {
  const resp = await fetch("/auth/me", { headers: authHeaders() });
  if (resp.status === 401 || resp.status === 403) {
    location.href = "/chat";
    return null;
  }
  if (!resp.ok) {
    // 27/12: 429/5xx não é falta de login — NÃO mandar para a tela de
    // senha; avisar e tentar de novo (o 429 do /auth/me caía aqui e
    // mandava o dono para o /chat a cada recarga do painel).
    let espera = 2;
    try {
      const d = await resp.json();
      espera = Math.min(30, Math.max(1, Number(d.retry_after_s) || 2));
    } catch (e) {}
    const b = document.getElementById("badge");
    if (b) b.textContent = "⚠ servidor ocupado (HTTP " + resp.status +
      ") — tentando de novo em " + espera + "s…";
    setTimeout(whoAmI, espera * 1000);
    return null;
  }
  const data = await resp.json();
  const role = data.role || "user";
  document.getElementById("badge").innerHTML =
    "👤 <b>" + data.user.username + "</b> · " + role + ' · <a href="/chat">💬 Chat</a>';
  if (role !== "admin") {
    document.body.innerHTML = "<main><h2>Acesso restrito ao admin.</h2><p class='muted'>Sua conta não tem papel admin. <a href='/chat'>Voltar ao chat</a></p></main>";
    return null;
  }
  if (window.odFormato) window.odFormato.nome(data.user.username, role);
  return data;
}

// O herói do /admin é alimentado pelo loadSystem (pintar() com os
// dados que a página JÁ busca) — o JS injetado não repete as buscas
// (bandeira lida no DOMContentLoaded antes da injeção iniciar).
window.odFormatoGerenciado = true;

function visaoCards(health, sup, stats) {
    // Atualizador de SO (26/11): o bloco health.os_updater traz os números do
    // check `os_updater` já estruturados (pacotes, firmwares, reboot, falhas),
    // sem parsear o texto do detail. Reboot pendente é aviso; falha de ciclo
    // é problema de verdade (vermelho).
    const so = health.os_updater || {};
    // Sem o bloco (servidor antigo) é "—" honesto, nunca zero verde.
    const soOk = !!health.os_updater && so.ok !== false;
    const soTxt = soOk
      ? (so.upgradable == null ? "?" : so.upgradable) + " pac · " +
        (so.firmware_upgrades == null ? "?" : so.firmware_upgrades) + " fw · " +
        (so.precisa_reboot ? "reboot pendente" : "sem reboot") +
        (so.falhas_consecutivas ? " · " + so.falhas_consecutivas + " falha(s)" : "")
      : "—";
    const soErr = !soOk || so.falhas_consecutivas > 0 ? "err" : "";
    const cards = [
      ["Estado", health.status || (health.ok ? "up" : "?"), health.ok ? "ok" : "err",
        "Estado geral do núcleo lido de /health: up quando ok; outro valor indica núcleo degradado."],
      ["Uptime", fmtUptime(stats.uptime_s != null ? stats.uptime_s : health.uptime_s), "",
        "Tempo desde que o od-core subiu (de /dashboard/stats ou /health). Zera a cada reinício."],
      ["Processadas", stats.processed != null ? stats.processed : "—", "",
        "Mensagens processadas pelo orquestrador desde que subiu (contador de /dashboard/stats)."],
      ["Latência média", stats.avg_latency_ms != null ? stats.avg_latency_ms + " ms" : "—", "",
        "Tempo médio de resposta das mensagens processadas, em milissegundos (total de latência dividido pelas processadas)."],
      ["Loops", sup.restarts + " restart", sup.ok ? "ok" : "err",
        "Reinícios dos loops supervisionados de fundo (de /supervision), somados. Vermelho se a supervisão aponta problema."],
      ["Cache LLM", stats.cache && stats.cache.entries != null ? stats.cache.entries : "—", "",
        "Respostas de LLM guardadas em cache para não chamar o modelo de novo (de /dashboard/stats)."],
      ["Sistema (SO)", soTxt, soErr,
        "Checagem de atualizações do SO: pacotes disponíveis (pac), firmwares (fw), reboot pendente e falhas consecutivas (check os_updater do /health)."],
      ["Stack Nômade", stats.nomad_tools
        ? stats.nomad_tools.up + "/" + stats.nomad_tools.total
          + (stats.nomad_tools.estacionadas && stats.nomad_tools.estacionadas.length
            ? " +" + stats.nomad_tools.estacionadas.length + " estacionada(s)" : "")
        : "—",
        stats.nomad_tools && stats.nomad_tools.fora.length ? "err" : "",
        "Ferramentas do Stack Nômade ligadas sobre o total (+ estacionadas). Vermelho se alguma ferramenta está fora."],
      ["Alertas", stats.notifier
        ? stats.notifier.alerts_emitted + " env · " + stats.notifier.alerts_blocked + " blq" : "—",
        stats.notifier && stats.notifier.errors ? "err" : "",
        "Alertas emitidos (env) e bloqueados pelo anti-spam (blq) pelo notificador. Vermelho se houver erro."],
      ["Backup", stats.backup && stats.backup.estado
        ? (stats.backup.estado.ultimo_sucesso_em || "—") + " · " + fmtBytes(stats.backup.estado.ultimo_bytes)
        : "—",
        stats.backup && stats.backup.estado && (stats.backup.estado.pendente_hoje || stats.backup.estado.falhas) ? "err" : "",
        "Último backup de dados bem-sucedido (perfil estado) e tamanho. Vermelho se está pendente hoje ou com falhas."],
      ["Backup fotos", stats.backup && stats.backup.capturas
        ? (stats.backup.capturas.ultimo_sucesso_em || "—") + " · " + fmtBytes(stats.backup.capturas.ultimo_bytes)
        : "—",
        stats.backup && stats.backup.capturas && (stats.backup.capturas.pendente_hoje || stats.backup.capturas.falhas) ? "err" : "",
        "Último backup de fotos bem-sucedido (perfil capturas) e tamanho. Vermelho se está pendente hoje ou com falhas."],
      // Snapshots de HD externo (core/hd_backup.py): um card por alvo,
      // com o rótulo do dono — "HD fora" quando o fstab nofail montou
      // sem disco (pendente honesto, não verde de mentira).
      ...Object.keys(stats.backup || {}).filter(k => k.startsWith("hd_")).map(k => {
        const b = stats.backup[k];
        return [b.rotulo || k,
          b.ultimo_sucesso_em
            ? b.ultimo_sucesso_em + " · " + fmtBytes(b.ultimo_bytes)
            : (b.montado ? "nunca" : "HD fora"),
          (b.pendente_hoje || b.falhas || !b.montado) ? "err" : "",
          "Snapshot do HD externo: último envio e tamanho. HD fora quando o HD não está montado; vermelho se pendente, com falha ou fora."];
      }),
      // Off-site (canal privado do Telegram, 20/10): "nunca" em vermelho
      // enquanto o primeiro envio não acontecer — pendente honesto.
      ["Off-site", stats.offsite
        ? (stats.offsite.ultimo_diario
            ? "ok · " + stats.offsite.ultimo_diario : "nunca")
        : "—", stats.offsite && !stats.offsite.ultimo_diario ? "err" : "",
        "Último envio do backup off-site (cópia fora de casa, pelo canal privado do Telegram). nunca fica vermelho até o primeiro envio."],
      // --- System Overview (TODO §3.6, 20/10): os quatro subsistemas que
      // o /dashboard/stats JÁ trazia e a visão não mostrava. Sempre com
      // fallback honesto: bloco ausente = "—" (nunca verde de mentira).
      // RAG: a memória viva — documentos indexados e namespaces.
      ["RAG", stats.vector_store
        ? stats.vector_store.docs + " docs · " +
          (stats.vector_store.namespaces || []).length + " ns"
        : "—", "",
        "Memória viva (RAG): documentos indexados (docs) e namespaces (ns) no vector store."],
      // Auto-update (Parte E): alvos do manifesto × auto-disable ×
      // pendentes — desligado é problema de verdade (vermelho).
      ["Auto-update", stats.auto_update
        ? stats.auto_update.alvos + " alvos · " +
          stats.auto_update.desabilitados + " desl · " +
          stats.auto_update.pendentes + " pend"
        : "—",
        stats.auto_update && stats.auto_update.desabilitados ? "err" : "",
        "Auto-update: total de alvos do manifesto, alvos desabilitados por falha (desl) e pendentes (pend). Vermelho se algum está desabilitado."],
      // Fila de downloads (Parte D): em voo × concluídos × erros.
      ["Downloads", stats.downloads
        ? stats.downloads.ativas + " ativas · " +
          stats.downloads.concluidos + " ok · " +
          stats.downloads.erros + " erro"
        : "—",
        stats.downloads && stats.downloads.erros ? "err" : "",
        "Fila de downloads: ativas (em voo), concluídas (ok) e com erro (erro). Vermelho se houver erro."],
      // Supply Depot (Parte F): catálogo ativo, versões guardadas e o
      // último erro de restauração (se existe, o card fica vermelho).
      ["Ferramentas", stats.ferramentas
        ? stats.ferramentas.ativas + "/" + stats.ferramentas.total +
          " · " + stats.ferramentas.com_historico + " c/ histórico"
        : "—",
        stats.ferramentas && stats.ferramentas.ultimo_erro ? "err" : "",
        "Supply Depot: ferramentas ativas sobre o total e quantas têm histórico de versões (rollback). Vermelho se houve erro na última restauração."],
    ];
  return cards;
}

async function loadSystem() {
  const msg = document.getElementById("sys-msg");
  try {
    const [health, sup, stats, acoes] = await Promise.all([
      fetch("/health", { headers: authHeaders() }).then(r => r.json()),
      fetch("/supervision", { headers: authHeaders() }).then(r => r.json()),
      fetch("/dashboard/stats", { headers: authHeaders() }).then(r => r.json()),
      fetch("/actions", { headers: authHeaders() }).then(r => r.ok ? r.json() : null)
    ]);
    const cards = visaoCards(health, sup, stats);
    document.getElementById("sys").innerHTML = cards.map(c =>
      '<div class="card" title="' + esc(c[3] || "") + '"><div class="k">' + c[0] + '</div><div class="v ' + c[2] + '">' + c[1] + "</div></div>"
    ).join("");
    // Resumo da visão (§3.6): a pill conta os cards em atenção — o
    // número vem dos MESMOS cards, então nunca pinta "tudo ok" por fora.
    const resumo = document.getElementById("sys-resumo");
    const atencao = cards.filter(c => c[2] === "err").length;
    resumo.className = "pill " + (atencao ? "err" : "ok");
    resumo.textContent = atencao ? atencao + " em atenção" : "tudo ok";
    document.getElementById("loops").textContent = JSON.stringify(sup, null, 2);
    document.getElementById("metrics").textContent = JSON.stringify(stats, null, 2);
    document.getElementById("nomadTools").textContent = stats.nomad_tools
      ? JSON.stringify(stats.nomad_tools, null, 2)
      : "monitor desligado (OD_NOMAD_TOOLS=0)";
    if (window.odFormato) window.odFormato.pintar(health, stats, acoes);
    msg.textContent = "Atualizado " + new Date().toLocaleTimeString("pt-BR");
    msg.className = "muted msg";
  } catch (e) {
    msg.textContent = "Falha ao carregar: " + e.message;
    msg.className = "msg err";
  }
}

function fmtUptime(s) {
  if (s == null) return "—";
  const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60);
  return (d ? d + "d " : "") + (h ? h + "h " : "") + m + "m";
}

function fmtBytes(n) {
  if (n == null || !n) return "—";
  if (n < 1048576) return Math.round(n / 1024) + " KB";
  return (n / 1048576).toFixed(2) + " MB";
}

function esc(s) { return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;"); }

async function loadUsers() {
  const resp = await fetch("/admin/users", { headers: authHeaders() });
  const msg = document.getElementById("users-msg");
  if (!resp.ok) { msg.textContent = "Erro HTTP " + resp.status; msg.className = "msg err"; return; }
  const data = await resp.json();
  document.getElementById("users").innerHTML = (data.users || []).map(u => {
    const isOwner = !!u.owner;
    // 23/10 (frente C): seletor de papel por conta. O dono fixa "admin"
    // (não alterável); as demais escolhem user/familia. Grava via PUT.
    const papelCell = isOwner
      ? '<span class="pill ok">admin (dono)</span>'
      : '<select class="admin-role" data-user="' + esc(u.username) + '">' +
        '<option value="user"' + (u.role !== "familia" ? " selected" : "") + '>user (comum)</option>' +
        '<option value="familia"' + (u.role === "familia" ? " selected" : "") + '>família (luzes/aparelhos)</option>' +
        '</select>';
    const actions = isOwner
      ? '<span class="pill ok">dono</span>'
      : '<input type="password" class="admin-pass" data-user="' + esc(u.username) + '" placeholder="nova senha" style="width:120px"> ' +
        '<button class="admin-reset" data-user="' + esc(u.username) + '">Reset</button> ' +
        '<button class="danger admin-del" data-user="' + esc(u.username) + '">Remover</button>';
    return "<tr><td><b>" + esc(u.username) + "</b>" + "</td><td class='muted'>" + esc(u.email) + '</td><td class="num">' + (u.messages || 0) +
      '</td><td class="num">' + (u.sessions || 0) + "</td><td class='muted'>" +
      new Date(u.created_at * 1000).toLocaleDateString("pt-BR") + "</td><td>" + papelCell + "</td><td>" + actions + "</td></tr>";
  }).join("");
  document.querySelectorAll(".admin-role").forEach(s =>
    s.addEventListener("change", () => setUserRole(s.dataset.user, s.value)));
  document.querySelectorAll(".admin-reset").forEach(b =>
    b.addEventListener("click", () => resetPass(b.dataset.user)));
  document.querySelectorAll(".admin-del").forEach(b =>
    b.addEventListener("click", () => delUser(b.dataset.user)));
  document.getElementById("buckets").innerHTML = (data.legacy_buckets || []).length
    ? (data.legacy_buckets || []).map(b =>
        "<tr><td>" + esc(b.user_id) + '</td><td class="num">' + (b.messages || 0) + " msgs</td></tr>"
      ).join("")
    : '<tr><td class="muted">Nenhum balde legado.</td></tr>';
}

async function resetPass(username) {
  const inp = document.getElementById("pass-" + username);
  const nova = (inp && inp.value || "").trim();
  if (nova.length < 6) { alert("Senha nova deve ter pelo menos 6 caracteres."); return; }
  if (!window.confirm("Resetar a senha de '" + username + "'? As sessões da conta caem.")) return;
  const resp = await fetch("/admin/users/" + encodeURIComponent(username) + "/password", {
    method: "POST", headers: authHeaders({"Content-Type": "application/json"}),
    body: JSON.stringify({new_password: nova})
  });
  const data = await resp.json().catch(() => ({}));
  const msg = document.getElementById("users-msg");
  msg.textContent = resp.ok ? ("Senha de " + username + " resetada. Sessões fechadas: " + data.sessions_closed) : (data.error || "Erro HTTP " + resp.status);
  msg.className = "msg " + (resp.ok ? "ok" : "err");
  if (resp.ok) loadUsers();
}

async function delUser(username) {
  if (!window.confirm("REMOVER a conta '" + username + "'? Sessões e vínculo do Telegram caem. O histórico de conversas NÃO é apagado.")) return;
  if (!window.confirm("Confirma de novo? Não dá para desfazer.")) return;
  const resp = await fetch("/admin/users/" + encodeURIComponent(username), { method: "DELETE", headers: authHeaders() });
  const data = await resp.json().catch(() => ({}));
  const msg = document.getElementById("users-msg");
  msg.textContent = resp.ok ? ("Conta removida: " + username) : (data.error || "Erro HTTP " + resp.status);
  msg.className = "msg " + (resp.ok ? "ok" : "err");
  if (resp.ok) loadUsers();
}

async function setUserRole(username, role) {
  const resp = await fetch("/admin/users/" + encodeURIComponent(username) + "/role", {
    method: "PUT", headers: authHeaders({"Content-Type": "application/json"}),
    body: JSON.stringify({role: role})
  });
  const data = await resp.json().catch(() => ({}));
  const msg = document.getElementById("users-msg");
  msg.textContent = resp.ok
    ? ("Papel de " + username + " agora: " + role)
    : (data.error || "Erro HTTP " + resp.status);
  msg.className = "msg " + (resp.ok ? "ok" : "err");
  if (!resp.ok) loadUsers();  // reverte o select para o valor real do banco
}

// --- Sessão de desenvolvimento on-demand — canal (2026-10-08) ----------
function sessSetMsg(t, cls) {
  const el = document.getElementById("sess-msg");
  el.textContent = t;
  el.className = "muted msg " + (cls || "");
}
function sessErro(cod) {
  const mapa = {
    sem_ideia: "txt.txt vazio — nada a ativar. Escreva a ideia em Ideias (txt.txt).",
    ja_implementado: "Essa ideia já foi implementada — txt.txt mantido.",
    sessao_ativa: "Já existe uma sessão ativa — pare antes de ativar outra.",
    sessao_nao_ativa: "Nenhuma sessão ativa.",
    cli_invalida: "CLI inválida.",
    acao_invalida: "Ação inválida.",
  };
  return mapa[cod] || cod || "Erro";
}
function sessRender(estado) {
  const rotulo = {
    parada: "PARADA", parado: "PARADA", preparando: "PREPARANDO",
    executando: "EXECUTANDO", aguardando_autorizacao: "AGUARDANDO AUTORIZAÇÃO",
    validando: "VALIDANDO", concluido: "CONCLUÍDA", falhou: "FALHOU",
    interrompida: "INTERROMPIDA",
  };
  const status = estado.status || "parada";
  const pill = document.getElementById("sess-estado");
  pill.textContent = "sessão: " + (rotulo[status] || String(status).toUpperCase()) +
    (estado.pid ? " (pid " + estado.pid + ")" : "");
  pill.className = "pill " + (estado.ativo
    ? (status === "aguardando_autorizacao" ? "err" : "ok")
    : (status === "concluido" ? "ok" : "err"));
  const partes = [];
  if (estado.ideia_preview) partes.push("ideia: " + String(estado.ideia_preview).slice(0, 300));
  if (estado.analise) partes.push("análise:\\n" + String(estado.analise).slice(0, 1500));
  if (estado.cli_usada || estado.rodando) partes.push("CLI: " + (estado.cli_usada || estado.rodando));
  if (estado.rodada) partes.push("rodada: " + estado.rodada + " · autorizações: " + (estado.autorizacoes || 0));
  // Batimento (10/10): sessão longa mostra o tempo — deixar de parecer travado.
  if (estado.decorrido_s) {
    const m = Math.floor(estado.decorrido_s / 60), s = estado.decorrido_s % 60;
    partes.push("executando há: " + (m ? m + "min" : "") + s + "s");
  }
  if (estado.testes) partes.push("testes: " + estado.testes);
  if (estado.diff) partes.push("diff: " + estado.diff);
  if (estado.commit) partes.push("commit: " + estado.commit);
  if (estado.motivo) partes.push("motivo: " + estado.motivo);
  const info = document.getElementById("sess-info");
  info.style.display = partes.length ? "block" : "none";
  info.textContent = partes.join("\\n");
  document.getElementById("sess-log").textContent = estado.log_tail || "—";
}
async function sessaoStatus() {
  try {
    const resp = await fetch("/admin/dev/sessao", { headers: authHeaders() });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { sessSetMsg(sessErro(data.error) + " (HTTP " + resp.status + ")", "err"); return null; }
    sessRender(data);
    if (data.status === "aguardando_autorizacao" && data.caixa_pendente > 0) {
      sessSetMsg("⚠ A sessão pediu autorização — responda na caixa abaixo.", "err");
    }
    return data;
  } catch (e) { sessSetMsg("Falha ao consultar a sessão: " + e.message, "err"); return null; }
}
function renderCaixa(mensagens) {
  const caixa = document.getElementById("sess-caixa");
  if (!mensagens.length) { caixa.textContent = "— nenhuma mensagem —"; return; }
  caixa.textContent = mensagens.map(m =>
    "[" + m.ts + "] " + (m.de === "dono" ? "VOCÊ" : "SISTEMA") +
    (m.tipo === "pedir_autorizacao" ? (m.respondida ? " (respondida)" : " ⚠ AGUARDANDO") : "") +
    ": " + m.texto
  ).join("\\n\\n");
  caixa.scrollTop = caixa.scrollHeight;
}
async function caixaLoad() {
  try {
    const resp = await fetch("/admin/dev/caixa", { headers: authHeaders() });
    const data = await resp.json().catch(() => ({}));
    if (resp.ok) renderCaixa(data.mensagens || []);
  } catch (e) { /* o próximo refresh tenta de novo */ }
}
async function sessaoAtivar() {
  try {
    const cli = document.getElementById("sess-cli").value;
    // A ideia vem do txt.txt (canal do dono) — só mostra um trecho no confirm.
    let ideia = "";
    let previewOk = false;
    try {
      const ide = await fetch("/admin/ideias", { headers: authHeaders() });
      const d = await ide.json().catch(() => ({}));
      ideia = String(d.conteudo || "").trim();
      previewOk = ide.ok;
    } catch (e) { /* sem preview, o servidor ainda decide */ }
    // (1) txt.txt vazio → NÃO faz nada: nem diálogo, nem chamada.
    if (previewOk && !ideia) {
      sessSetMsg("txt.txt vazio — nada a ativar. Escreva a ideia em Ideias (txt.txt).");
      return;
    }
    if (!window.confirm("▶ Ativar desenvolvimento com a CLI '" + cli + "'? A sessão lê o txt.txt, iniciar/ e docs/, analisa viabilidade/prós/contras/alternativas e só commita com testes verdes." +
      (ideia ? "\\n\\nIdeia no txt.txt:\\n" + ideia.slice(0, 300) + (ideia.length > 300 ? "…" : "")
             : "\\n\\n⚠ sem prévia do txt.txt — o servidor valida antes de subir."))) return;
    const resp = await fetch("/admin/dev/sessao", {
      method: "POST", headers: authHeaders({"Content-Type":"application/json"}),
      body: JSON.stringify({acao: "ativar", cli: cli})
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      // (2) ideia igual a uma sessão concluída → aviso + oferta de limpeza.
      if (data.error === "ja_implementado") { sessJaImplementado(data); return; }
      sessSetMsg(sessErro(data.error), "err"); return;
    }
    sessSetMsg("▶ Sessão iniciada (pid " + data.pid + ").", "ok");
    sessaoStatus(); caixaLoad();
  } catch (e) { sessSetMsg("Falha ao ativar: " + e.message, "err"); }
}
async function sessJaImplementado(data) {
  const onde = (data.commit ? "commit " + data.commit : "sessão concluída") +
    (data.ts ? " em " + data.ts : "");
  const limpar = window.confirm(
    "✔ Essa ideia já foi implementada (" + onde + ").\\n\\nLimpar o txt.txt agora?" +
    "\\n\\n(Cancelar mantém o texto — para rodar de novo, edite a ideia.)");
  if (!limpar) { sessSetMsg("Ideia já implementada — txt.txt mantido.", "err"); return; }
  const del = await fetch("/admin/ideias", { method: "DELETE", headers: authHeaders() });
  if (del.ok) {
    const campo = document.getElementById("ideias-texto");
    if (campo) campo.value = "";
    sessSetMsg("✔ Ideia já implementada — txt.txt zerado.", "ok");
  } else {
    sessSetMsg("Ideia já implementada, mas não consegui limpar o txt.txt.", "err");
  }
}
async function sessaoParar() {
  if (!window.confirm("⏹ Parar a sessão de desenvolvimento? A CLI em execução é encerrada.")) return;
  try {
    const resp = await fetch("/admin/dev/sessao", {
      method: "POST", headers: authHeaders({"Content-Type":"application/json"}),
      body: JSON.stringify({acao: "parar"})
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { sessSetMsg(sessErro(data.error), "err"); return; }
    sessSetMsg("⏹ Sessão parada.", "ok");
    sessaoStatus();
  } catch (e) { sessSetMsg("Falha ao parar: " + e.message, "err"); }
}
async function caixaEnviar() {
  const campo = document.getElementById("sess-resposta");
  const texto = campo.value.trim();
  if (!texto) { sessSetMsg("Escreva a resposta antes de enviar.", "err"); return; }
  try {
    const resp = await fetch("/admin/dev/caixa", {
      method: "POST", headers: authHeaders({"Content-Type":"application/json"}),
      body: JSON.stringify({texto: texto})
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { sessSetMsg(sessErro(data.error), "err"); return; }
    campo.value = "";
    sessSetMsg("➤ Resposta enviada — a sessão retoma.", "ok");
    caixaLoad();
  } catch (e) { sessSetMsg("Falha ao enviar: " + e.message, "err"); }
}
async function caixaLimpar() {
  if (!window.confirm("🗑 Limpar a caixa de desenvolvimento?")) return;
  try {
    const resp = await fetch("/admin/dev/caixa", { method: "DELETE", headers: authHeaders() });
    if (resp.ok) { caixaLoad(); sessSetMsg("🗑 Caixa limpa.", "ok"); }
  } catch (e) { sessSetMsg("Falha ao limpar: " + e.message, "err"); }
}
document.getElementById("sess-ativar").onclick = sessaoAtivar;
document.getElementById("sess-parar").onclick = sessaoParar;
document.getElementById("sess-enviar").onclick = caixaEnviar;
document.getElementById("sess-limpar-caixa").onclick = caixaLimpar;
document.getElementById("sess-resposta").addEventListener("keydown", e => { if (e.key === "Enter") caixaEnviar(); });

// --- Ideias (txt.txt) — v1.13.0 -------------------------------------
function ideiasSetMsg(t, cls) {
  const el = document.getElementById("ideias-msg");
  el.textContent = t;
  el.className = "muted msg " + (cls || "");
}
async function ideiasLoad() {
  try {
    const resp = await fetch("/admin/ideias", { headers: authHeaders() });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { ideiasSetMsg(data.error || "Erro HTTP " + resp.status, "err"); return; }
    document.getElementById("ideias-texto").value = data.conteudo || "";
    ideiasSetMsg("Carregado (" + (data.bytes || 0) + " bytes).", "ok");
  } catch (e) { ideiasSetMsg("Falha ao carregar: " + e.message, "err"); }
}
async function ideiasSave() {
  try {
    const resp = await fetch("/admin/ideias", {
      method: "PUT", headers: authHeaders(),
      body: JSON.stringify({ conteudo: document.getElementById("ideias-texto").value }),
    });
    const data = await resp.json().catch(() => ({}));
    ideiasSetMsg(resp.ok ? "💾 Salvo (" + (data.bytes || 0) + " bytes)." : (data.error || "Erro HTTP " + resp.status), resp.ok ? "ok" : "err");
  } catch (e) { ideiasSetMsg("Falha ao salvar: " + e.message, "err"); }
}
async function ideiasClear() {
  if (!window.confirm("Zerar o txt.txt? (snapshot manual recomendado)")) return;
  try {
    const resp = await fetch("/admin/ideias", { method: "DELETE", headers: authHeaders() });
    const data = await resp.json().catch(() => ({}));
    if (resp.ok) { document.getElementById("ideias-texto").value = ""; ideiasSetMsg("🗑 Zerado.", "ok"); }
    else ideiasSetMsg(data.error || "Erro HTTP " + resp.status, "err");
  } catch (e) { ideiasSetMsg("Falha ao zerar: " + e.message, "err"); }
}
document.getElementById("ideias-load").onclick = ideiasLoad;
document.getElementById("ideias-save").onclick = ideiasSave;
document.getElementById("ideias-clear").onclick = ideiasClear;

// --- Limitações (registro automático) — v1.13.0 -----------------------
function limSetMsg(t, cls) {
  const el = document.getElementById("lim-msg");
  el.textContent = t;
  el.className = "muted msg " + (cls || "");
}
async function limLoad() {
  try {
    const resp = await fetch("/admin/limitacoes", { headers: authHeaders() });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { limSetMsg(data.error || "Erro HTTP " + resp.status, "err"); return; }
    document.getElementById("lim-total").textContent = "total: " + (data.total || 0);
    const pre = document.getElementById("lim-lista");
    pre.style.display = "block";
    pre.textContent = (data.entradas || []).length
      ? (data.entradas || []).map(e => "[" + e.ts + "] " + e.motivo + "\\n  " + e.pergunta).join("\\n\\n")
      : "— nenhuma limitação registrada —";
    limSetMsg("Carregado.", "ok");
  } catch (e) { limSetMsg("Falha ao carregar: " + e.message, "err"); }
}
async function limClear() {
  if (!window.confirm("Limpar o registro de limitações?")) return;
  try {
    const resp = await fetch("/admin/limitacoes", { method: "DELETE", headers: authHeaders() });
    const data = await resp.json().catch(() => ({}));
    if (resp.ok) { limSetMsg("🗑 Registro limpo.", "ok"); limLoad(); }
    else limSetMsg(data.error || "Erro HTTP " + resp.status, "err");
  } catch (e) { limSetMsg("Falha ao limpar: " + e.message, "err"); }
}
document.getElementById("lim-load").onclick = limLoad;
document.getElementById("lim-clear").onclick = limClear;

// --- Vigia da Rede (dispositivo desconhecido) — ordem do dono, 19/11/2026 ---
// O aviso "Dispositivo(s) desconhecido(s) na rede" mandava responder sem
// dizer ONDE; estes botões são a metade "painel" da resposta (a outra é o
// intent do chat). Ambas chamam as MESMAS actions do catálogo.
function vigiaSetMsg(t, cls) {
  const el = document.getElementById("vigia-msg");
  el.textContent = t;
  el.className = "muted msg " + (cls || "");
}
function vigiaEsc(s) {
  return String(s == null ? "" : s).replace(/[&<>"']/g, c => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]
  ));
}
function vigiaQuando(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (isNaN(d.getTime())) return vigiaEsc(iso);
  const s = Math.max(0, Math.round((Date.now() - d.getTime()) / 1000));
  if (s < 60) return "agora";
  if (s < 3600) return "há " + Math.round(s / 60) + " min";
  if (s < 86400) return "há " + Math.floor(s / 3600) + " h";
  return "há " + Math.floor(s / 86400) + " d";
}
function vigiaStatus(p) {
  let base = null;
  if (p.conectado === true) base = "✅ conectado agora";
  else if (p.conectado === false) base = "⏸ fora da rede";
  // Silêncio de 24h (19/12): some do Telegram mas fica visível aqui.
  if (p.silenciado) {
    return "🔇 silenciado >24h" + (base ? " · " + base : "");
  }
  return base || '<span class="muted">—</span>';  // linha de estado antiga
}
function vigiaDataCurta(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (isNaN(d.getTime())) return "";
  const z = n => String(n).padStart(2, "0");
  return z(d.getDate()) + "/" + z(d.getMonth() + 1) + " " +
         z(d.getHours()) + ":" + z(d.getMinutes());
}
function vigiaEntradas(p) {
  // Rastreio (19/12): quantas vezes entrou + a hora da entrada atual.
  const n = p.entradas || 1;
  let txt = vigiaEsc(n) + "×";
  const quando = vigiaDataCurta(p.ultima_entrada);
  if (quando) {
    txt += '<br><span class="muted">entrou ' + vigiaEsc(quando) + "</span>";
  }
  return txt;
}
async function vigiaLoad() {
  try {
    const resp = await fetch("/admin/vigia", { headers: authHeaders() });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { vigiaSetMsg(data.error || "Erro HTTP " + resp.status, "err"); return; }
    const linhas = data.pendentes || [];
    const seg = data.pendentes_seguranca || [];
    const segBox = document.getElementById("vigia-seg-box");
    if (segBox) {
      if (seg.length) {
        const ultima = seg[seg.length - 1] || {};
        document.getElementById("vigia-seg-texto").textContent =
          "🛡 " + seg.length + " evento(s) de segurança pendente(s) — [" +
          (ultima.origem || "?") + "] " + String(ultima.msg || "").slice(0, 120);
        segBox.style.display = "block";
      } else {
        segBox.style.display = "none";
      }
    }
    document.getElementById("vigia-resumo").textContent =
      data.existe === false
        ? "vigia ainda sem inventário"
        : (linhas.length || seg.length
            ? (linhas.length ? linhas.length + " dispositivo(s)" : "") +
              (linhas.length && seg.length ? " · " : "") +
              (seg.length ? seg.length + " segurança" : "") +
              " · ciclo " + (data.ciclos || 0) +
              (data.ultima_varredura && data.ultima_varredura.ts
                ? " · última varredura " + vigiaQuando(data.ultima_varredura.ts)
                : "")
            : "nenhuma pendência — sem aviso novo");
    const tbody = document.getElementById("vigia-lista");
    if (!linhas.length) {
      tbody.innerHTML = '<tr><td colspan="10" class="muted">— nenhum dispositivo desconhecido pendente —</td></tr>';
      return;   // não toca em vigiaMsg: a confirmação da última ação fica
    }
    tbody.innerHTML = linhas.map(p =>
      "<tr>" +
        "<td>" + vigiaEsc(p.n) + "</td>" +
        '<td><code>' + vigiaEsc(p.mac) + "</code></td>" +
        "<td>" + (p.nome ? vigiaEsc(p.nome) : '<span class="muted">—</span>') + "</td>" +
        "<td>" + vigiaEsc(p.fabricante || "?") +
          (p.aleatorizado ? ' <span class="muted">(MAC aleatorizado)</span>' : "") + "</td>" +
        "<td>" + vigiaEsc(p.ip || "?") + "</td>" +
        "<td>" + vigiaStatus(p) + "</td>" +
        "<td>" + vigiaQuando(p.ultima_vez) + "</td>" +
        "<td>" + vigiaEsc(String(p.desde || "—").slice(0, 16).replace("T", " ")) + "</td>" +
        "<td>" + vigiaEntradas(p) + "</td>" +
        "<td>" +
          '<button data-acao="conhecer" data-alvo="' + vigiaEsc(p.mac) + '">✅ Reconhecer</button> ' +
          '<button data-acao="bloquear" data-alvo="' + vigiaEsc(p.mac) + '" class="danger">🛑 Bloquear</button>' +
        "</td>" +
      "</tr>"
    ).join("");
  } catch (e) { vigiaSetMsg("Falha ao carregar: " + e.message, "err"); }
}
async function vigiaAcao(acao, alvo) {
  const rotulo = acao === "conhecer" ? "Reconhecer" : "Bloquear";
  const aviso = acao === "conhecer"
    ? (alvo === "seguranca"
        ? "Reconhecer os eventos de segurança pendentes? Os avisos param na hora."
        : "Reconhecer " + alvo + " como dispositivo da casa? Os avisos param na hora.")
    : "Bloquear " + alvo + " na lista de negação do roteador? (pode levar até ~2 min)";
  if (!window.confirm(aviso)) return;
  vigiaSetMsg(rotulo + " " + alvo + " — processando" +
    (acao === "bloquear" ? " (até ~2 min, a UI do roteador abre sozinha)" : "") + "…", "");
  try {
    const resp = await fetch("/admin/vigia/" + acao, {
      method: "POST", headers: authHeaders(),
      body: JSON.stringify({ alvo: alvo }),
    });
    const data = await resp.json().catch(() => ({}));
    if (data.ok === true) vigiaSetMsg("✅ " + (data.mensagem || rotulo + " feito."), "ok");
    else vigiaSetMsg("⛔ " + (data.error || data.mensagem || ("Erro HTTP " + resp.status)), "err");
  } catch (e) { vigiaSetMsg("Falha: " + e.message, "err"); }
  vigiaLoad();
}
document.getElementById("vigia-refresh").onclick = vigiaLoad;

// --- Atualizador de SO (26/11): status + botão "Aplicar" ---------------------
// O ciclo real vai por systemd (root); aqui só se pede e se acompanha.
function soEsc(s) {
  return String(s == null ? "" : s)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

function soQuando(ts) {
  if (!ts) return "—";
  const d = new Date(ts * 1000);
  return d.toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit" }) + " " +
    d.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
}

// Seções do último ciclo (apt_update, apt_upgrade, fwupdmgr, reboot...).
// Função PURA: o node do teste chama direto, sem DOM (mesmo padrão do
// visaoCards). O estado guarda em ordem de execução — aqui a mais recente
// vem primeiro, que é o que o dono quer ver.
function soSecoesHtml(secoes) {
  const lista = Array.isArray(secoes) ? secoes.slice().reverse() : [];
  if (!lista.length) {
    return '<p class="muted" style="font-size:0.8rem;margin-top:8px">' +
      'nenhuma seção registrada ainda — o ciclo ainda não rodou</p>';
  }
  const linhas = lista.map(function (s) {
    const ok = s && s.ok === true;
    return "<tr>" +
      "<td>" + soQuando(s && s.timestamp) + "</td>" +
      "<td><code>" + soEsc(s && s.acao) + "</code></td>" +
      '<td class="' + (ok ? "" : "err") + '">' + (ok ? "ok" : "falhou") + "</td>" +
      '<td class="muted">' +
        soEsc(String((s && s.detalhes) || "").slice(0, 160)) + "</td>" +
      "</tr>";
  }).join("");
  return '<table style="margin-top:10px"><thead><tr><th>Quando</th>' +
    "<th>Seção</th><th>Resultado</th><th>Detalhe</th></tr></thead><tbody>" +
    linhas + "</tbody></table>";
}

// --- Recarga automática enquanto o ciclo roda ----------------------------
// O ciclo real leva minutos (apt + fwupdmgr). O dono não deve ficar
// apertando "Atualizar" para saber se acabou: se o status disser
// `em_andamento`, o painel se relê sozinho a cada 5 s e PARA quando o
// ciclo termina (ou quando o status deixa de ser legível).
const SO_INTERVALO_MS = 5000;
let soTimer = null;
let soEstavaRodando = false;

// Função PURA (testada no node): só acompanha com `em_andamento === true`.
// Qualquer outro valor — null, ausente, "true" string — não agenda nada.
function soDeveRecarregar(d) {
  return !!(d && d.em_andamento === true);
}

// Agenda a próxima leitura se o ciclo roda; cancela se não roda. Nunca
// empilha timers (um soLoad atrasado não vira dois laços).
function soAgendarRecarga(d) {
  if (!soDeveRecarregar(d)) {
    if (soTimer) { clearTimeout(soTimer); soTimer = null; }
    return false;
  }
  if (soTimer) return true;
  soTimer = setTimeout(function () { soTimer = null; soLoad(); }, SO_INTERVALO_MS);
  return true;
}

async function soLoad() {
  const alvo = document.getElementById("so-resumo");
  try {
    const resp = await fetch("/admin/os-updater/status", { headers: authHeaders() });
    const d = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      alvo.textContent = "status indisponível (HTTP " + resp.status + ")";
      soAgendarRecarga(null);
      return;
    }
    const partes = [
      (d.upgradable == null ? "?" : d.upgradable) + " pacotes",
      (d.firmware_upgrades == null ? "?" : d.firmware_upgrades) + " firmwares",
      d.precisa_reboot ? "reboot pendente" : "sem reboot pendente",
      d.falhas_consecutivas ? d.falhas_consecutivas + " falha(s) no ciclo" : "sem falhas",
      d.em_andamento ? "aplicando agora…" : "parado"
    ];
    alvo.textContent = partes.join(" · ");
    document.getElementById("so-secoes").innerHTML = soSecoesHtml(d.secoes);
    document.getElementById("so-aplicar").disabled = !!d.em_andamento;
    // transição rodando → parado: avisa que a acompanhamento terminou.
    if (d.em_andamento) {
      soEstavaRodando = true;
    } else if (soEstavaRodando) {
      soEstavaRodando = false;
      const msg = document.getElementById("so-msg");
      msg.textContent = "ciclo concluído — seções atualizadas abaixo";
      msg.className = "msg ok";
    }
    soAgendarRecarga(d);
  } catch (e) {
    alvo.textContent = "falha ao ler o status: " + e.message;
    // não insiste sozinho em erro de rede/autenticação
    soAgendarRecarga(null);
  }
}

async function soAplicar() {
  const btn = document.getElementById("so-aplicar");
  const msg = document.getElementById("so-msg");
  const resumo = document.getElementById("so-resumo").textContent;
  // 1ª confirmação: o que será aplicado.
  if (!window.confirm("Aplicar as atualizações do sistema agora? " + resumo +
      " — é apt update + full-upgrade + autoremove e fwupdmgr; o ciclo pode levar vários minutos.")) return;
  // 2ª confirmação: o reboot, que é o que dói.
  if (!window.confirm("Confirmação FINAL: se a máquina pedir reinício, o servidor AGENDA UM REBOOT EM +5 MINUTOS e o OD sai do ar por alguns minutos. Aplicar mesmo assim?")) return;
  btn.disabled = true;
  msg.textContent = "iniciando…";
  msg.className = "muted msg";
  try {
    const resp = await fetch("/admin/os-updater/executar", {
      method: "POST",
      headers: authHeaders({"Content-Type": "application/json"}),
      body: "{}"
    });
    const d = await resp.json().catch(() => ({}));
    if (resp.status === 202) {
      msg.textContent = "ciclo iniciado — o status se atualiza sozinho";
      msg.className = "msg ok";
      // relê já no arranque (a unit pode estar em `activating`)
      setTimeout(soLoad, 1500);
    } else {
      msg.textContent = "não iniciou: " + (d.detalhe || d.erro || ("HTTP " + resp.status));
      msg.className = "msg err";
      btn.disabled = false;
    }
  } catch (e) {
    msg.textContent = "falha ao pedir: " + e.message;
    msg.className = "msg err";
    btn.disabled = false;
  }
  soLoad();
}

document.getElementById("so-aplicar").onclick = soAplicar;

// --- Comparador de modelos (fila item 5, 26/11) --------------------------
// O mesmo prompt em 2+ modelos da cadeia, em paralelo no servidor. O render
// é uma função PURA (cmpCartoesHtml) para o teste node provar ordem,
// escape e o vazio honesto sem navegador.
let cmpModelos = [];

function cmpMs(ms) {
  if (ms == null) return "—";
  return ms >= 1000 ? (ms / 1000).toFixed(2) + " s" : ms + " ms";
}

function cmpNum(v) {
  return typeof v === "number" && isFinite(v);
}

// Custo de máquina da chamada (CPU/RAM do servidor) — função pura para o
// teste node provar formatação e o "sem medição" sem navegador.
function cmpHw(hw) {
  if (!hw || !hw.amostras) return "";
  const partes = [];
  if (cmpNum(hw.cpu_pct_medio)) {
    let cpu = "CPU " + hw.cpu_pct_medio.toFixed(1) + "%";
    if (cmpNum(hw.cpu_pct_pico)) cpu += " (pico " + hw.cpu_pct_pico.toFixed(1) + "%)";
    partes.push(cpu);
  }
  if (cmpNum(hw.ram_delta_mb_pico)) {
    partes.push("RAM +" + hw.ram_delta_mb_pico.toFixed(0) + " MB");
  }
  if (cmpNum(hw.ram_pct_pico)) {
    partes.push(hw.ram_pct_pico.toFixed(0) + "% da RAM do servidor");
  }
  if (!partes.length) return "";
  return '<div class="muted" style="font-size:0.72rem;margin-top:4px">' +
    esc(partes.join(" · ") + " · " + hw.amostras + " amostras") + "</div>";
}

function cmpCartoesHtml(resultados) {
  const lista = Array.isArray(resultados) ? resultados : [];
  if (!lista.length) {
    return '<p class="muted" style="font-size:0.8rem">nenhuma comparação ainda — ' +
      "escolha 2 modelos, escreva o prompt e clique em Comparar.</p>";
  }
  return lista.map(function (r) {
    const nome = esc(r.nome || "?");
    const modelo = r.modelo ? ' <span class="muted" style="font-size:0.72rem">' + esc(r.modelo) + "</span>" : "";
    const selo = r.ok
      ? '<span class="pill ok">ok</span>'
      : '<span class="pill err">falhou</span>';
    const corpo = r.ok
      ? '<div style="white-space:pre-wrap;font-size:0.85rem;margin-top:6px">' + esc(r.resposta || "") + "</div>"
      : '<div class="muted" style="font-size:0.8rem;margin-top:6px">' + esc(r.erro || "sem resposta") + "</div>";
    return '<div class="card" style="padding:10px"><div class="row">' +
      "<b>" + nome + "</b>" + modelo + '<span style="flex:1"></span>' +
      selo + " · <b>" + cmpMs(r.latencia_ms) + "</b></div>" +
      cmpHw(r.hardware) + corpo + "</div>";
  }).join("");
}

function cmpSelecionados() {
  const marcados = document.querySelectorAll("input[data-cmp-modelo]:checked");
  const nomes = [];
  for (let i = 0; i < marcados.length; i++) nomes.push(marcados[i].value);
  return nomes;
}

async function cmpLoad() {
  const alvo = document.getElementById("cmp-modelos");
  try {
    const resp = await fetch("/admin/comparador/modelos", { headers: authHeaders() });
    const d = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      alvo.textContent = "modelos indisponíveis (HTTP " + resp.status + ")";
      return;
    }
    cmpModelos = d.modelos || [];
    if (cmpModelos.length < 2) {
      alvo.textContent = "menos de 2 modelos configurados — a comparação precisa de dois";
      document.getElementById("cmp-comparar").disabled = true;
      return;
    }
    alvo.innerHTML = cmpModelos.map(function (m) {
      return '<label style="margin-right:12px;font-size:0.8rem">' +
        '<input type="checkbox" data-cmp-modelo value="' + esc(m.nome) + '" checked> ' +
        esc(m.nome) + (m.modelo ? ' <span class="muted">(' + esc(m.modelo) + ")</span>" : "") +
        "</label>";
    }).join("");
  } catch (e) {
    alvo.textContent = "falha ao listar modelos: " + e.message;
  }
}

async function cmpComparar() {
  const btn = document.getElementById("cmp-comparar");
  const msg = document.getElementById("cmp-msg");
  const prompt = document.getElementById("cmp-prompt").value.trim();
  const nomes = cmpSelecionados();
  if (!prompt) {
    msg.textContent = "escreva o prompt primeiro";
    msg.className = "msg err";
    return;
  }
  if (nomes.length < 2) {
    msg.textContent = "marque pelo menos 2 modelos";
    msg.className = "msg err";
    return;
  }
  btn.disabled = true;
  msg.textContent = "consultando " + nomes.length + " modelos em paralelo…";
  msg.className = "muted msg";
  document.getElementById("cmp-resultado").innerHTML =
    '<p class="muted" style="font-size:0.8rem">aguardando as respostas…</p>';
  try {
    const resp = await fetch("/admin/comparador/comparar", {
      method: "POST",
      headers: authHeaders({"Content-Type": "application/json"}),
      body: JSON.stringify({ prompt: prompt, modelos: nomes })
    });
    const d = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      msg.textContent = "não comparou: " + (d.detalhe || d.erro || ("HTTP " + resp.status));
      msg.className = "msg err";
      document.getElementById("cmp-resultado").innerHTML = "";
      return;
    }
    document.getElementById("cmp-resultado").innerHTML = cmpCartoesHtml(d.modelos);
    msg.textContent = d.ok ? "comparação concluída" : "nenhum modelo respondeu — veja o erro de cada um";
    msg.className = "msg " + (d.ok ? "ok" : "err");
  } catch (e) {
    msg.textContent = "falha ao comparar: " + e.message;
    msg.className = "msg err";
  } finally {
    btn.disabled = false;
  }
}

document.getElementById("cmp-comparar").onclick = cmpComparar;
["vigia-lista", "vigia-seg-box"].forEach(id => {
  const el = document.getElementById(id);
  if (!el) return;
  el.addEventListener("click", e => {
    const b = e.target.closest ? e.target.closest("button[data-acao]") : null;
    if (!b) return;
    vigiaAcao(b.dataset.acao, b.dataset.alvo);
  });
});

// --- Registro Mestre (peças) — cadastro do dono (item 2, 2026-10-09) ------
function regSetMsg(t, cls) {
  const el = document.getElementById("reg-msg");
  el.textContent = t;
  el.className = "muted msg " + (cls || "");
}

const REG_STATUS = { estoque: "Em estoque", vendida: "Vendida", registrada: "Registrada" };

async function regLoad() {
  try {
    const resp = await fetch("/admin/registry", { headers: authHeaders() });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { regSetMsg(data.error || "Erro HTTP " + resp.status, "err"); return; }
    const pecas = data.pecas || [];
    document.getElementById("reg-pecas").innerHTML = pecas.length ? pecas.map(p => {
      let acoes = "";
      if (p.status === "estoque") {
        acoes += '<button class="reg-vender" data-id="' + esc(p.public_id) + '">→ Vender</button> ';
        acoes += '<button class="reg-registrar" data-id="' + esc(p.public_id) + '">🔑 Registrar</button>';
      } else if (p.status === "vendida") {
        acoes = '<button class="reg-registrar" data-id="' + esc(p.public_id) + '">🔑 Registrar</button> ';
        // Desfazer venda (1.24.0): o comprador desistiu antes de concluir —
        // a peça volta para o estoque e some da consulta como "vendida".
        acoes += '<button class="reg-desfazer" data-id="' + esc(p.public_id) + '">↩ Desfazer</button>';
      } else {
        acoes = '<span class="pill ok">com dono</span> ';
        // Etapa 4 (2026-10-15): desfazer o REGISTRO exige o código de
        // posse — a prova secreta que o bloqueio pedia desde 09/10.
        acoes += '<button class="reg-desreg" data-id="' + esc(p.public_id) + '">↩ Registro</button>';
      }
      if (p.kind === "exclusiva") {
        acoes += ' <button class="reg-posse" data-id="' + esc(p.public_id) + '">🧾 QR</button>';
      }
      acoes += ' <button class="reg-chat-btn" data-id="' + esc(p.public_id) + '">💬</button>';
      acoes += ' <button class="reg-foto-btn" data-id="' + esc(p.public_id) + '">📷</button>';
      acoes += ' <button class="danger reg-del" data-id="' + esc(p.public_id) + '">✕</button>';
      const foto = p.photo
        ? '<img src="' + esc(p.photo) + '" alt="" style="width:34px;height:34px;object-fit:cover;border-radius:6px;border:1px solid var(--border)" loading="lazy">'
        : '<span class="muted">—</span>';
      const linha = "<tr><td><code>" + esc(p.public_id) + "</code></td>" +
        "<td>" + foto + "</td>" +
        "<td><b>" + esc(p.name) + "</b></td>" +
        '<td class="muted">' + esc(p.collection || "—") + "</td>" +
        "<td>" + (p.kind === "publica" ? "pública" : "exclusiva") + "</td>" +
        '<td class="muted">' + esc(p.engraved_code || "—") + "</td>" +
        '<td><span class="pill ' + (p.status === "registrada" ? "ok" : "") + '">' +
          esc(REG_STATUS[p.status] || p.status) + "</span></td>" +
        "<td>" + (p.owner_username ? "<b>@" + esc(p.owner_username) + "</b>" : '<span class="muted">—</span>') + "</td>" +
        '<td class="num">' + (p.price_brl != null ? Number(p.price_brl).toFixed(2) : "—") + "</td>" +
        "<td>" + acoes + "</td></tr>" +
        '<tr class="reg-chat-linha" data-id="' + esc(p.public_id) + '" style="display:none">' +
        '<td colspan="10" style="background:var(--bg2)">' +
        '<div class="muted" style="font-size:0.78rem">Carregando sala…</div></td></tr>' +
        // Etapa 4: linha que abre com o QR/código de posse (🧾).
        '<tr class="reg-posse-linha" data-id="' + esc(p.public_id) + '" style="display:none">' +
        '<td colspan="10" style="background:var(--bg2)">' +
        '<div class="muted" style="font-size:0.78rem">Clique em 🧾 QR para gerar o código.</div></td></tr>';
      return linha;
    }).join("") : '<tr><td colspan="10" class="muted">Nenhuma peça cadastrada ainda.</td></tr>';
    document.querySelectorAll(".reg-vender").forEach(b =>
      b.addEventListener("click", () => regStatus(b.dataset.id, "vendida")));
    document.querySelectorAll(".reg-registrar").forEach(b =>
      b.addEventListener("click", () => regRegistrar(b.dataset.id)));
    document.querySelectorAll(".reg-desfazer").forEach(b =>
      b.addEventListener("click", () => regDesfazer(b.dataset.id)));
    document.querySelectorAll(".reg-posse").forEach(b =>
      b.addEventListener("click", () => regPosse(b.dataset.id)));
    document.querySelectorAll(".reg-desreg").forEach(b =>
      b.addEventListener("click", () => regDesreg(b.dataset.id)));
    document.querySelectorAll(".reg-del").forEach(b =>
      b.addEventListener("click", () => regDel(b.dataset.id)));
    document.querySelectorAll(".reg-chat-btn").forEach(b =>
      b.addEventListener("click", () => regChatToggle(b)));
    document.querySelectorAll(".reg-foto-btn").forEach(b =>
      b.addEventListener("click", () => regFotoPicker(b.dataset.id)));
    regSetMsg(pecas.length + " peça(s) no Registro Mestre.", "");
  } catch (e) { regSetMsg("Falha ao carregar: " + e.message, "err"); }
}

async function regAdd() {
  const nome = (document.getElementById("reg-nome").value || "").trim();
  if (!nome) { regSetMsg("Dê um nome à peça.", "err"); return; }
  const preco = document.getElementById("reg-preco").value;
  const body = {
    name: nome,
    kind: document.getElementById("reg-kind").value,
    frente: (document.getElementById("reg-frente").value || "").trim() || null,
    tipo: (document.getElementById("reg-tipo").value || "").trim() || null,
    collection: (document.getElementById("reg-colecao").value || "").trim() || null,
    engraved_code: (document.getElementById("reg-codigo").value || "").trim() || null,
    price_brl: preco === "" ? null : Number(preco),
    notes: (document.getElementById("reg-notas").value || "").trim() || null,
  };
  try {
    const resp = await fetch("/admin/registry", {
      method: "POST", headers: authHeaders({"Content-Type": "application/json"}),
      body: JSON.stringify(body)
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { regSetMsg(data.error || "Erro HTTP " + resp.status, "err"); return; }
    ["reg-nome", "reg-colecao", "reg-codigo", "reg-preco", "reg-notas"]
      .forEach(id => document.getElementById(id).value = "");
    regSetMsg("✔ Cadastrada: " + data.peca.public_id, "ok");
    regLoad();
  } catch (e) { regSetMsg("Falha: " + e.message, "err"); }
}

// --- Ciclo fechado das coleções (frente NV, 16/10) ------------------------
function colSetMsg(t, cls) {
  const el = document.getElementById("col-msg");
  el.textContent = t;
  el.className = "muted msg " + (cls || "");
}

function colData(ts) {
  return ts ? new Date(ts * 1000).toLocaleString("pt-BR") : "—";
}

async function colLoad() {
  try {
    // Mesma projeção pública (GET /registry/collections) — o painel não
    // tem campos privados de coleção: o ciclo aberto/fechado é de todos.
    const resp = await fetch("/registry/collections");
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { colSetMsg(data.error || "Erro HTTP " + resp.status, "err"); return; }
    const cols = data.colecoes || [];
    document.getElementById("col-lista").innerHTML = cols.length ? cols.map(c => {
      const aberta = c.ciclo === "aberta";
      const acao = aberta
        ? '<button class="danger col-encerrar" data-nome="' + esc(c.name) +
          '">⛔ Encerrar (para sempre)</button>'
        : '<span class="pill ok">fechado — imutável</span>';
      return "<tr><td><b>" + esc(c.name) + "</b></td>" +
        '<td><span class="pill ' + (aberta ? "" : "ok") + '">' + c.ciclo + "</span></td>" +
        '<td class="num">' + c.pecas + "</td>" +
        '<td class="muted">' + colData(c.criada_em) + "</td>" +
        '<td class="muted">' + colData(c.encerrada_em) + "</td>" +
        "<td>" + acao + "</td></tr>";
    }).join("") : '<tr><td colspan="6" class="muted">Nenhuma coleção ainda — abra o primeiro ciclo.</td></tr>';
    document.querySelectorAll(".col-encerrar").forEach(b =>
      b.addEventListener("click", () => colEncerrar(b.dataset.nome)));
  } catch (e) { colSetMsg("Falha ao carregar: " + e.message, "err"); }
}

async function colAdd() {
  const nome = (document.getElementById("col-nome").value || "").trim();
  if (!nome) { colSetMsg("Dê um nome à coleção.", "err"); return; }
  try {
    const resp = await fetch("/admin/registry/collections", {
      method: "POST", headers: authHeaders({"Content-Type": "application/json"}),
      body: JSON.stringify({ name: nome })
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { colSetMsg(data.error || "Erro HTTP " + resp.status, "err"); return; }
    document.getElementById("col-nome").value = "";
    colSetMsg("✔ Ciclo aberto: " + data.colecao.name, "ok");
    colLoad();
  } catch (e) { colSetMsg("Falha: " + e.message, "err"); }
}

async function colEncerrar(nome) {
  if (!window.confirm("ENCERRAR o ciclo de " + nome + "?\\n\\n" +
      "PARA SEMPRE — o Protocolo NV proíbe reabrir, renomear ou apagar " +
      "a coleção. Confirme só se a série estiver de fato fechada.")) return;
  try {
    const resp = await fetch(
      "/admin/registry/collections/" + encodeURIComponent(nome) + "/encerrar",
      { method: "POST", headers: authHeaders() });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { colSetMsg(data.error || "Erro HTTP " + resp.status, "err"); return; }
    colSetMsg("⛔ Ciclo de " + data.colecao.name + " encerrado — para sempre.", "ok");
    colLoad();
  } catch (e) { colSetMsg("Falha: " + e.message, "err"); }
}

async function regStatus(id, status, owner, posseCode) {
  const body = { status: status };
  if (owner) body.owner_username = owner;
  // Etapa 4: prova secreta para sair de "registrada" (sem ela o store
  // levanta registro_pendente_codigo_secreto).
  if (posseCode) body.posse_code = posseCode;
  try {
    const resp = await fetch("/admin/registry/" + encodeURIComponent(id), {
      method: "PUT", headers: authHeaders({"Content-Type": "application/json"}),
      body: JSON.stringify(body)
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      let erro = data.error || "Erro HTTP " + resp.status;
      if (erro === "registro_pendente_codigo_secreto")
        erro = "Código de posse inválido — registro protegido.";
      regSetMsg(erro, "err"); return;
    }
    regSetMsg(id + " → " + (REG_STATUS[status] || status), "ok");
    regLoad();
  } catch (e) { regSetMsg("Falha: " + e.message, "err"); }
}

function regRegistrar(id) {
  const username = (window.prompt(
    "Username de quem passa a ser o dono — na consulta pública aparece SÓ o username, nunca o nome real:") || "").trim();
  if (!username) return;
  regStatus(id, "registrada", username);
}

async function regDesfazer(id) {
  // Desfazer venda (1.24.0): o comprador desistiu antes de concluir.
  // A peça volta para o estoque e o carimbo de venda é apagado.
  if (!window.confirm("DESFAZER a venda de " + id + "? A peça volta para o estoque.")) return;
  await regStatus(id, "estoque");
}

// --- Etapa 4 (2026-10-15): código de posse (QR do cartão da compra) -------
async function regPosse(id) {
  const linha = document.querySelector('.reg-posse-linha[data-id="' + CSS.escape(id) + '"]');
  if (!linha) return;
  const aberta = linha.style.display !== "none";
  document.querySelectorAll(".reg-posse-linha").forEach(l => { l.style.display = "none"; });
  if (aberta) return;
  linha.style.display = "";
  linha.firstElementChild.innerHTML = '<div class="muted" style="font-size:0.78rem">Gerando código de posse…</div>';
  try {
    const resp = await fetch("/admin/registry/" + encodeURIComponent(id) + "/posse", {
      method: "POST", headers: authHeaders()
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      linha.firstElementChild.innerHTML = '<span class="msg err">Erro ' + resp.status + ': ' + esc(data.error || "?") + '</span>';
      regSetMsg(data.error || "Erro HTTP " + resp.status, "err"); return;
    }
    const aviso = data.regenerado
      ? '<b style="color:var(--accent)">O código ANTERIOR foi invalidado</b> — imprima só o novo.'
      : 'Imprima no cartão: quem TIVER o QR registra a peça no app no próprio nome.';
    linha.firstElementChild.innerHTML =
      '<div style="display:flex;gap:14px;flex-wrap:wrap;align-items:center">' +
      '<img src="/admin/registry/' + encodeURIComponent(id) + '/posse/qr?codigo=' + encodeURIComponent(data.codigo_posse) + '" ' +
      'alt="QR de posse" width="132" height="132" style="background:#fff;border-radius:8px;padding:6px" loading="lazy">' +
      '<div style="font-size:.8rem;min-width:260px">' +
      '<div>Código: <code style="font-size:1.05rem;letter-spacing:.08em">' + esc(data.codigo_posse) + '</code> ' +
      '<button class="reg-copiar-posse" data-url="' + esc(data.url) + '">Copiar link</button></div>' +
      '<div class="muted" style="margin-top:6px">' + aviso + '</div>' +
      '<div class="muted" style="margin-top:4px;word-break:break-all">QR abre: ' + esc(data.url) + '</div>' +
      '</div></div>';
    const copiar = linha.querySelector(".reg-copiar-posse");
    if (copiar) copiar.onclick = () => {
      navigator.clipboard.writeText(copiar.dataset.url)
        .then(() => regSetMsg("Link do QR copiado.", "ok"))
        .catch(() => regSetMsg("Não deu para copiar — selecione o texto do QR.", "err"));
    };
    regSetMsg("Código de posse " + (data.regenerado ? "REGENERADO" : "gerado") + ": " + data.codigo_posse, "ok");
  } catch (e) { regSetMsg("Falha: " + e.message, "err"); }
}

async function regDesreg(id) {
  // Desfazer REGISTRO (Etapa 4): sai de "registrada" só com a prova
  // secreta — o mesmo código que estava no cartão do comprador.
  const codigo = (window.prompt(
    "Código de posse de " + id + " (POSSE-…) para DESFAZER o registro — sem ele a posse fica protegida:") || "").trim();
  if (!codigo) return;
  if (!window.confirm("Desfazer o REGISTRO de " + id + "? A peça deixa de ter dono e vai para o estado VENDIDA.")) return;
  await regStatus(id, "vendida", undefined, codigo);
}

async function regDel(id) {
  if (!window.confirm("REMOVER a peça " + id + " do Registro Mestre? Some também da consulta pública.")) return;
  if (!window.confirm("Confirma de novo? Não dá para desfazer.")) return;
  try {
    const resp = await fetch("/admin/registry/" + encodeURIComponent(id), { method: "DELETE", headers: authHeaders() });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { regSetMsg(data.error || "Erro HTTP " + resp.status, "err"); return; }
    regSetMsg("Peça removida: " + id, "ok");
    regLoad();
  } catch (e) { regSetMsg("Falha: " + e.message, "err"); }
}

// --- Foto do produto (1.23.0): reduz no navegador e envia ------------------
function regFotoPicker(id) {
  const inp = document.createElement("input");
  inp.type = "file";
  inp.accept = "image/*";
  inp.onchange = () => { if (inp.files && inp.files[0]) regFotoEnviar(id, inp.files[0]); };
  inp.click();
}

async function regFotoEnviar(id, file) {
  regSetMsg("Reduzindo e enviando a foto de " + id + "…", "");
  try {
    const dataUrl = await regReduzirImagem(file, 900, 0.82);
    const b64 = dataUrl.split(",")[1];
    const mime = dataUrl.slice(5, dataUrl.indexOf(";"));
    const resp = await fetch("/admin/registry/" + encodeURIComponent(id) + "/photo", {
      method: "POST", headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ image_b64: b64, mime: mime })
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { regSetMsg(data.error || "Erro HTTP " + resp.status, "err"); return; }
    regSetMsg("✔ Foto de " + id + " no ar — aparece na verificação pública.", "ok");
    regLoad();
  } catch (e) { regSetMsg("Falha na foto: " + e.message, "err"); }
}

function regReduzirImagem(file, maxLado, qualidade) {
  // Reduz no navegador (canvas → JPEG) antes de enviar: foto de celular
  // vira ~100-200 KB em vez de 5 MB — e o servidor fica burro de propósito.
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      const escala = Math.min(1, maxLado / Math.max(img.width, img.height));
      const c = document.createElement("canvas");
      c.width = Math.max(1, Math.round(img.width * escala));
      c.height = Math.max(1, Math.round(img.height * escala));
      c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
      URL.revokeObjectURL(url);
      resolve(c.toDataURL("image/jpeg", qualidade));
    };
    img.onerror = () => { URL.revokeObjectURL(url); reject(new Error("não consegui ler a imagem")); };
    img.src = url;
  });
}

// --- Sala de bate-papo da peça (1.23.0): leitura + moderação ----------------
async function regChatToggle(botao) {
  const id = botao.dataset.id;
  const linha = document.querySelector('.reg-chat-linha[data-id="' + CSS.escape(id) + '"]');
  if (!linha) return;
  const aberta = linha.style.display !== "none";
  document.querySelectorAll(".reg-chat-linha").forEach(l => { l.style.display = "none"; });
  if (aberta) return;
  linha.style.display = "";
  linha.firstElementChild.innerHTML = '<div class="muted" style="font-size:0.78rem">Carregando sala…</div>';
  try {
    const resp = await fetch("/registry/" + encodeURIComponent(id) + "/chat");
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { linha.firstElementChild.innerHTML = '<span class="msg err">Erro ' + resp.status + '</span>'; return; }
    const msgs = data.mensagens || [];
    if (!msgs.length) {
      linha.firstElementChild.innerHTML = '<span class="muted" style="font-size:0.78rem">Sala vazia — ninguém falou ainda.</span>';
      return;
    }
    linha.firstElementChild.innerHTML =
      '<div class="muted" style="font-size:0.75rem;margin-bottom:6px">Sala de ' + esc(id) +
      ' — leitura pública · ✕ apaga mensagem (moderação)</div>' +
      msgs.map(m =>
        '<div style="display:flex;gap:10px;align-items:baseline;padding:3px 0;font-size:0.82rem">' +
        '<b style="color:var(--accent)">@' + esc(m.username) + '</b>' +
        '<span style="flex:1">' + esc(m.text) + '</span>' +
        '<span class="muted" style="font-size:0.7rem">' +
          new Date(m.created_at * 1000).toLocaleString("pt-BR") + '</span>' +
        '<button class="danger reg-chat-del" data-id="' + esc(id) + '" data-mid="' + m.id + '">✕</button>' +
        '</div>'
      ).join("");
    linha.querySelectorAll(".reg-chat-del").forEach(b =>
      b.addEventListener("click", () => regChatApagar(b.dataset.id, b.dataset.mid)));
  } catch (e) {
    linha.firstElementChild.innerHTML = '<span class="msg err">Falha: ' + esc(e.message) + '</span>';
  }
}

async function regChatApagar(id, mid) {
  if (!window.confirm("Apagar a mensagem #" + mid + " da sala de " + id + "?")) return;
  try {
    const resp = await fetch("/admin/registry/" + encodeURIComponent(id) + "/chat/" + mid,
      { method: "DELETE", headers: authHeaders() });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { regSetMsg(data.error || "Erro HTTP " + resp.status, "err"); return; }
    regSetMsg("Mensagem #" + mid + " apagada.", "ok");
    const botao = document.querySelector('.reg-chat-btn[data-id="' + CSS.escape(id) + '"]');
    if (botao) {
      const linha = document.querySelector('.reg-chat-linha[data-id="' + CSS.escape(id) + '"]');
      linha.style.display = "none";
      regChatToggle(botao);
    }
  } catch (e) { regSetMsg("Falha: " + e.message, "err"); }
}

// --- Fila de downloads resumable — Parte D do NOMAD (2026-10-14) ----------
const DL_STATUS = {
  na_fila: "Na fila", baixando: "Baixando", aguardando: "Retry agendado",
  concluido: "Concluído", erro: "Erro", cancelado: "Cancelado"
};
let dlJobs = {};      // id → job (espelho da fila, alimentado pelo SSE)
let dlResumo = null;

function dlSetMsg(t, cls) {
  const el = document.getElementById("dl-msg");
  if (el) { el.textContent = t; el.className = "muted msg " + (cls || ""); }
}

function dlBytes(n) {
  if (n == null || isNaN(Number(n))) return "—";
  const u = ["B", "KB", "MB", "GB", "TB"];
  let i = 0; let v = Number(n);
  while (v >= 1024 && i < u.length - 1) { v /= 1024; i++; }
  return v.toFixed(i === 0 || v >= 100 ? 0 : 1) + " " + u[i];
}

function dlRender() {
  const jobs = Object.values(dlJobs);
  const corpo = jobs.map(j => {
    const pct = j.pct != null ? Math.round(j.pct * 100) : null;
    const mostrando = j.status === "baixando" || j.status === "concluido";
    const barra = mostrando
      ? '<div style="background:var(--bg3);border-radius:6px;height:10px;min-width:120px;overflow:hidden">' +
        '<div style="height:100%;width:' + (pct != null ? pct : 100) + '%;background:var(--accent)"></div></div>'
      : '<span class="muted">—</span>';
    const pill = j.status === "concluido" ? "ok" : (j.status === "erro" ? "err" : "");
    let acoes = "";
    if (["baixando", "na_fila", "aguardando"].indexOf(j.status) >= 0)
      acoes += '<button class="dl-cancel" data-id="' + esc(j.id) + '">✕</button> ';
    const terminal = ["concluido", "erro", "cancelado"].indexOf(j.status) >= 0;
    acoes += '<button class="dl-del" data-id="' + esc(j.id) + '"' +
             (terminal ? "" : " disabled") + '>🗑</button>';
    const detalhe = j.erro
      ? '<div class="muted" style="font-size:0.72rem">' + esc(j.erro) +
        (j.proximo_retry ? " · próxima tentativa agendada" : "") + "</div>"
      : "";
    const prior = j.priority === "alta" ? "▲ alta" :
                  (j.priority === "baixa" ? "▽ baixa" : "normal");
    const corPrior = j.priority === "alta" ? "color:var(--accent)" : "";
    return "<tr><td><code>" + esc(j.id) + "</code></td>" +
      "<td><b>" + esc(j.nome) + "</b>" + detalhe + "</td>" +
      '<td class="muted" style="' + corPrior + '">' + prior + "</td>" +
      "<td>" + barra + (pct != null ? " " + pct + "%" : "") + "</td>" +
      '<td><span class="pill ' + pill + '">' + (DL_STATUS[j.status] || esc(j.status)) + "</span></td>" +
      '<td class="muted">' + j.tentativas + "/" + j.max_tentativas + "</td>" +
      '<td class="num muted">' + dlBytes(j.bytes_feitos) +
        (j.bytes_total > 0 ? " / " + dlBytes(j.bytes_total) : "") + "</td>" +
      "<td>" + acoes + "</td></tr>";
  }).join("");    document.getElementById("dl-jobs").innerHTML = corpo ||
    '<tr><td colspan="8" class="muted">Nenhum download ainda.</td></tr>';
  document.querySelectorAll(".dl-cancel").forEach(b =>
    b.addEventListener("click", () => dlAcao(b.dataset.id, "cancel")));
  document.querySelectorAll(".dl-del").forEach(b =>
    b.addEventListener("click", () => dlAcao(b.dataset.id, "del")));
  if (dlResumo) {
    dlSetMsg(dlResumo.ativas + " ativa(s) · " + dlResumo.concluidos +
             " concluído(s) · " + dlResumo.erros + " erro(s) · " +
             dlBytes(dlResumo.bytes_baixados) + " gravados", "");
  }
}

function dlAplicar(pacote) {
  if (!pacote || !pacote.job) return;
  if (pacote.evento === "removido") delete dlJobs[pacote.job.id];
  else dlJobs[pacote.job.id] = pacote.job;
  dlRender();
}

async function dlLoad() {
  try {
    const resp = await fetch("/admin/downloads", { headers: authHeaders() });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { dlSetMsg(data.error || "Erro HTTP " + resp.status, "err"); return; }
    dlJobs = {};
    (data.jobs || []).forEach(j => { dlJobs[j.id] = j; });
    dlResumo = data.resumo || null;
    dlRender();
  } catch (e) { dlSetMsg("Falha: " + e.message, "err"); }
}

async function dlAdd() {
  const url = (document.getElementById("dl-url").value || "").trim();
  if (!url) { dlSetMsg("Cole a URL do arquivo.", "err"); return; }
  const destino = (document.getElementById("dl-destino").value || "").trim();
  const prioridade = (document.getElementById("dl-prioridade").value || "normal");
  try {
    const resp = await fetch("/admin/downloads", {
      method: "POST",
      headers: authHeaders({"Content-Type": "application/json"}),
      body: JSON.stringify({ url: url, destino: destino, priority: prioridade })
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { dlSetMsg(data.error || "Erro HTTP " + resp.status, "err"); return; }
    document.getElementById("dl-url").value = "";
    dlSetMsg((data.duplicado ? "⟳ Já estava na fila: " : "✔ Enfileirado: ") + data.job.id, "ok");
    dlLoad();
  } catch (e) { dlSetMsg("Falha: " + e.message, "err"); }
}

async function dlAcao(id, acao) {
  const url = "/admin/downloads/" + encodeURIComponent(id) +
              (acao === "cancel" ? "/cancel" : "");
  try {
    const resp = await fetch(url, {
      method: acao === "cancel" ? "POST" : "DELETE",
      headers: authHeaders()
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { dlSetMsg(data.error || "Erro HTTP " + resp.status, "err"); return; }
    if (acao !== "cancel") delete dlJobs[id];
    dlSetMsg((acao === "cancel" ? "✕ Cancelado " : "🗑 Removido ") + id, "ok");
    dlRender();
  } catch (e) { dlSetMsg("Falha: " + e.message, "err"); }
}

// SSE do progresso ao vivo: snapshot inicial e depois cada transição.
// Queda (rede/servidor) desliga o stream — o carregarTudo continua
// consultando e uma nova chamada reabre.
let dlSseAtiva = false;
function dlSse() {
  if (dlSseAtiva || typeof ReadableStream === "undefined") return;
  dlSseAtiva = true;
  fetch("/admin/downloads/events", { headers: authHeaders() })
    .then(resp => {
      if (!resp.ok || !resp.body) { dlSseAtiva = false; return null; }
      const leitor = resp.body.getReader();
      const decodificador = new TextDecoder();
      let buffer = "";
      const pacotes = () => leitor.read().then(res => {
        if (res.done) { dlSseAtiva = false; return; }
        buffer += decodificador.decode(res.value, { stream: true });
        const partes = buffer.split("\\n\\n");
        buffer = partes.pop();
        partes.forEach(p => {
          const linha = p.split("\\n").find(l => l.indexOf("data: ") === 0);
          if (!linha) return;
          try {
            const pacote = JSON.parse(linha.slice(6));
            if (pacote.evento === "snapshot") {
              dlJobs = {};
              (pacote.jobs || []).forEach(j => { dlJobs[j.id] = j; });
              dlResumo = pacote.resumo || dlResumo;
              dlRender();
            } else if (pacote.evento === "removido") {
              delete dlJobs[pacote.job.id];
              dlRender();
            } else {
              dlAplicar(pacote);
            }
          } catch (e) { /* linha parcial — o próximo pacote completa */ }
        });
        return pacotes();
      }).catch(() => { dlSseAtiva = false; });
      return pacotes();
    })
    .catch(() => { dlSseAtiva = false; });
}

// --- Task Queue (R1) — histórico com status e resultado (14/11) ------------
// Fonte: GET /admin/tasks (lista) e GET /admin/tasks/events (SSE). O SSE abre
// com `snapshot` (tasks + metrics) e depois empurra task_created/task_<status>.
// Fila desligada = 503: a seção avisa em vez de quebrar o painel.
const TQ_STATUS = {
  pending: "Pendente", running: "Rodando", completed: "Concluída",
  failed: "Falha", dead_letter: "Dead letter"
};
let tqTasks = {};     // task_id → task
let tqMetrics = null; // contadores acumulados (metrics)
let tqQueue = null;   // snapshot: fila, workers, dead letter e retenção
let tqSseAtiva = false;

function tqSetMsg(t, cls) {
  const el = document.getElementById("tq-msg");
  if (el) { el.textContent = t; el.className = "muted msg " + (cls || ""); }
}

function tqData(ts) {
  return ts ? new Date(ts * 1000).toLocaleString("pt-BR") : "—";
}

function tqDuracao(t) {
  if (!t.started_ts) return "—";
  const fim = t.finished_ts || (Date.now() / 1000);
  const s = Math.max(0, fim - t.started_ts);
  return s < 1 ? Math.round(s * 1000) + " ms" : s.toFixed(1) + " s";
}

// Resultado (JSON curto) ou o erro da última tentativa; nada de despejar
// objeto inteiro na tabela.
function tqResumo(t) {
  if (t.status === "dead_letter" || t.status === "failed") {
    return t.last_error
      ? '<span style="color:var(--err)">' + esc(t.last_error) + "</span>"
      : '<span class="muted">—</span>';
  }
  if (t.result == null) return '<span class="muted">—</span>';
  let bruto = typeof t.result === "string" ? t.result : JSON.stringify(t.result);
  if (bruto.length > 160) bruto = bruto.slice(0, 160) + "…";
  return '<code style="font-size:0.72rem">' + esc(bruto) + "</code>";
}

function tqRender() {
  const filtroEl = document.getElementById("tq-status");
  const filtro = filtroEl ? filtroEl.value : "";
  const tarefas = Object.values(tqTasks)
    .filter(t => !filtro || t.status === filtro)
    .sort((a, b) => (b.created_ts || 0) - (a.created_ts || 0));
  const corpo = tarefas.map(t => {
    const pill = t.status === "completed" ? "ok"
      : (t.status === "failed" || t.status === "dead_letter" ? "err" : "");
    const terminal = ["completed", "failed", "dead_letter"].indexOf(t.status) >= 0;
    let acoes = "";
    if (t.status === "failed" || t.status === "dead_letter")
      acoes += '<button class="tq-retry" data-id="' + esc(t.task_id) +
               '" title="reenfileirar como task nova">⟳</button> ';
    acoes += '<button class="tq-del" data-id="' + esc(t.task_id) + '"' +
             (terminal ? "" : " disabled") + ' title="apagar registro terminal">🗑</button>';
    return "<tr><td><b>" + esc(t.action_name) + "</b>" +
      '<div class="muted" style="font-size:0.7rem">' + esc(t.task_id) + "</div></td>" +
      '<td><span class="pill ' + pill + '">' + (TQ_STATUS[t.status] || esc(t.status)) + "</span></td>" +
      '<td class="muted">' + (t.attempts || 0) + "/" + (t.max_retries || 0) + "</td>" +
      '<td class="muted">' + tqData(t.created_ts) + "</td>" +
      '<td class="muted">' + tqDuracao(t) + "</td>" +
      "<td>" + tqResumo(t) + "</td>" +
      "<td>" + acoes + "</td></tr>";
  }).join("");
  document.getElementById("tq-tasks").innerHTML = corpo ||
    '<tr><td colspan="7" class="muted">Nenhuma tarefa' +
    (filtro ? " com status " + esc(TQ_STATUS[filtro] || filtro) : "") +
    ". A fila enche por POST /admin/tasks (chat/automações) ou pelos botões aqui.</td></tr>";
  document.querySelectorAll(".tq-retry").forEach(b =>
    b.addEventListener("click", () => tqAcao(b.dataset.id, "retry")));
  document.querySelectorAll(".tq-del").forEach(b =>
    b.addEventListener("click", () => tqAcao(b.dataset.id, "del")));
  tqResumoFila();
}

// Resumo do topo (14/11): os MESMOS números do bloco `task_queue` do
// /health — aqui vêm no snapshot da própria lista/SSE, sem outra chamada.
function tqResumoFila() {
  const alvo = document.getElementById("tq-resumo");
  if (!alvo) return;
  if (!tqQueue) {
    alvo.innerHTML = '<span class="muted">métricas indisponíveis</span>';
    return;
  }
  const q = tqQueue;
  const m = q.metrics || {};
  // Fila e execução contadas das PRÓPRIAS tasks da tabela (o SSE atualiza
  // cada linha; o snapshot só abre e o ↻ recarrega), com o teto de 200 da
  // lista. Dead letter, histórico e poda vêm do disco (snapshot).
  const vivas = Object.values(tqTasks);
  const pendentes = vivas.filter(t => t.status === "pending").length;
  const rodando = vivas.filter(t => t.status === "running").length;
  const peca = (rotulo, valor, dica) =>
    '<span title="' + esc(dica || "") + '"><b>' + esc(String(valor)) +
    '</b> <span class="muted">' + esc(rotulo) + "</span></span>";
  let html = peca("na fila", pendentes, "tasks esperando um worker (até 200 listadas)") +
    peca("executando", rodando, "tasks rodando agora") +
    peca("workers", q.workers || 0, "tamanho do pool") +
    peca("dead letter", q.dead_letter || 0,
         "arquivos em dead_letter/ — o que pede atenção") +
    peca("concluídas", (q.completed_on_disk || 0) + "/" + (q.keep_completed || 0),
         "histórico em disco / teto de OD_TASK_QUEUE_KEEP_COMPLETED") +
    peca("podadas", q.pruned || 0, "concluídas que a poda já removeu") +
    '<span class="muted" style="font-size:0.72rem">total: ' +
    (m.enqueued || 0) + " recebida(s) · " + (m.completed || 0) + " ok · " +
    (m.retried || 0) + " retry · " + (m.dead_letter || 0) + " falha(s) final(is)</span>";
  if (q.running === false)
    html += '<span class="pill err">workers parados</span>';
  alvo.innerHTML = html;
}

function tqLoad() {
  fetch("/admin/tasks?limit=200", { headers: authHeaders() })
    .then(async resp => {
      const data = await resp.json().catch(() => ({}));
      if (resp.status === 503) {
        tqTasks = {}; tqMetrics = null; tqQueue = null;
        tqSetMsg("Fila desligada (OD_TASK_QUEUE_ENABLED=0).", "err");
        tqRender();
        return;
      }
      if (!resp.ok) {
        tqSetMsg(data.error || "Erro HTTP " + resp.status, "err");
        return;
      }
      tqTasks = {};
      (data.tasks || []).forEach(t => { tqTasks[t.task_id] = t; });
      tqQueue = data.queue || tqQueue;
      tqMetrics = (data.queue && data.queue.metrics) || tqMetrics;
      tqRender();
    })
    .catch(e => tqSetMsg("Falha: " + e.message, "err"));
}

async function tqAcao(id, acao) {
  const url = "/admin/tasks/" + encodeURIComponent(id) +
              (acao === "retry" ? "/retry" : "");
  try {
    const resp = await fetch(url, {
      method: acao === "retry" ? "POST" : "DELETE",
      headers: authHeaders()
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { tqSetMsg(data.error || "Erro HTTP " + resp.status, "err"); return; }
    if (acao === "retry" && data.task) {
      tqTasks[data.task.task_id] = data.task;
      tqSetMsg("⟳ Reenfileirada como " + data.task.task_id, "ok");
    } else {
      delete tqTasks[id];
      tqSetMsg("🗑 Registro removido " + id, "ok");
    }
    tqRender();
  } catch (e) { tqSetMsg("Falha: " + e.message, "err"); }
}

// Criação de task pelo painel (14/11 — item 2 do backlog §4): action do
// catálogo (mesmo GET /actions do cartão de Ações) + payload JSON objeto.
// Enfileira e já pinta na tabela — o SSE task_created repete o MESMO id,
// então não duplica.
async function tqCarregarActions() {
  const sel = document.getElementById("tq-nova-action");
  if (!sel) return;
  try {
    const resp = await fetch("/actions", { headers: authHeaders() });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok || !Array.isArray(data.actions)) return;
    const escolhida = sel.value;
    sel.innerHTML = data.actions
      .slice()
      .sort((a, b) => a.name.localeCompare(b.name))
      .map(a => '<option value="' + esc(a.name) + '">' + esc(a.name) +
                (a.description ? " — " + esc(String(a.description).slice(0, 60)) : "") +
                "</option>")
      .join("");
    if (escolhida) sel.value = escolhida;
  } catch (e) { /* select vazio: o POST continua válido se a action existir */ }
}

async function tqCriar() {
  const sel = document.getElementById("tq-nova-action");
  const campo = document.getElementById("tq-nova-payload");
  const action = sel ? sel.value : "";
  if (!action) { tqSetMsg("Escolha uma action no catálogo.", "err"); return; }
  let payload = {};
  const bruto = campo ? campo.value.trim() : "";
  if (bruto) {
    try { payload = JSON.parse(bruto); }
    catch (e) { tqSetMsg("Payload não é JSON válido: " + e.message, "err"); return; }
  }
  if (!payload || typeof payload !== "object" || Array.isArray(payload)) {
    tqSetMsg("Payload deve ser um objeto JSON {…}.", "err");
    return;
  }
  try {
    const resp = await fetch("/admin/tasks", {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ action: action, payload: payload })
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { tqSetMsg(data.error || "Erro HTTP " + resp.status, "err"); return; }
    tqTasks[data.task.task_id] = data.task;
    if (campo) campo.value = "";
    tqSetMsg("✓ " + data.task.task_id + " enfileirada (" + action + ")", "ok");
    tqRender();
  } catch (e) { tqSetMsg("Falha: " + e.message, "err"); }
}

// SSE: snapshot (tasks + métricas) e cada transição. Queda do stream volta ao
// botão ↻ (a seção não fica atualizando sozinha em segundo plano).
function tqSse() {
  if (tqSseAtiva || typeof ReadableStream === "undefined") return;
  tqSseAtiva = true;
  fetch("/admin/tasks/events", { headers: authHeaders() })
    .then(resp => {
      if (!resp.ok || !resp.body) { tqSseAtiva = false; return null; }
      const leitor = resp.body.getReader();
      const decodificador = new TextDecoder();
      let buffer = "";
      const pacotes = () => leitor.read().then(res => {
        if (res.done) { tqSseAtiva = false; return; }
        buffer += decodificador.decode(res.value, { stream: true });
        const partes = buffer.split("\\n\\n");
        buffer = partes.pop();
        partes.forEach(p => {
          const linha = p.split("\\n").find(l => l.indexOf("data: ") === 0);
          if (!linha) return;
          try {
            const pacote = JSON.parse(linha.slice(6));
            if (pacote.evento === "snapshot") {
              tqTasks = {};
              (pacote.tasks || []).forEach(t => { tqTasks[t.task_id] = t; });
              tqMetrics = pacote.metrics || tqMetrics;
              tqQueue = pacote.queue || tqQueue;
            } else if (pacote.task) {
              tqTasks[pacote.task.task_id] = pacote.task;
            }
            tqRender();
          } catch (e) { /* linha parcial — o próximo pacote completa */ }
        });
        return pacotes();
      }).catch(() => { tqSseAtiva = false; });
      return pacotes();
    })
    .catch(() => { tqSseAtiva = false; });
}

// --- Auto-update de modelos/conteúdo — Parte E do NOMAD (2026-10-14) --------
// Estado do serviço: config (janela/cool-off/cap), alvos do manifesto +
// índice RAG, e o estado por alvo (falhas/auto-disable). Dry-run mostra o
// que o próximo ciclo FARIA — é o mesmo caminho do tick de produção.
let auAlvos = [];
let auEstado = {};

function auSetMsg(t, cls) {
  const el = document.getElementById("au-msg");
  if (el) { el.textContent = t; el.className = "muted msg " + (cls || ""); }
}

function auQuando(ts) {
  if (!ts) return "—";
  const d = new Date(ts * 1000);
  return String(d.getHours()).padStart(2, "0") + ":" +
         String(d.getMinutes()).padStart(2, "0");
}

function auRender() {
  const cfg = auEstado.config || {};
  // Contadores do processo (TODO §3.2): os mesmos od_auto_update_* do
  // /metrics — aqui sem precisar de um Prometheus apontado.
  const mm = auEstado.metricas || {};
  const alvo = document.getElementById("au-metricas");
  if (alvo) alvo.innerHTML = "ciclos <b>" + (mm.ticks || 0) + "</b>" +
    " (+ " + (mm.ticks_dry_run || 0) + " dry-run) · aplicados <b>" +
    (mm.aplicados || 0) + "</b> · falhas <b>" + (mm.falhas || 0) + "</b>" +
    " · auto-desligados <b>" +
    (mm.auto_desligados || 0) + "</b> · baixados <b>" + (mm.downloads || 0) +
    "</b> · desde o boot; soma-se no <code>/metrics</code> " +
    "(<code>od_auto_update_*</code>)";
  document.getElementById("au-config").innerHTML =
    "janela <b>" + esc(cfg.janela || "—") + "</b> · cool-off " +
    esc(cfg.cooloff_h != null ? cfg.cooloff_h + "h" : "—") +
    " · cap " + esc(cfg.cap_mb != null ? cfg.cap_mb + " MB" : "—") +
    " · máx " + esc(cfg.max_falhas != null ? cfg.max_falhas + " falhas" : "—") +
    " · ciclo " + esc(cfg.intervalo_min != null ? cfg.intervalo_min + " min" : "—");
  const est = {};
  (auEstado.estado || []).forEach(e => { est[e.id] = e; });
  const corpo = auAlvos.map(a => {
    const e = est[a.id] || {};
    const versao = e.versao_instalada
      ? esc(e.versao_instalada) + (a.versao_nova && a.versao_nova !== e.versao_instalada
          ? " → <b>" + esc(a.versao_nova) + "</b>" : "")
      : (a.versao_nova ? "<b>" + esc(a.versao_nova) + "</b>" : "—");
    let pill, status, acoes = "";
    const temBackup = (auEstado.backups || []).some(b => b.alvo === a.id);
    if (temBackup)
      acoes += '<button class="au-rollback" data-id="' + esc(a.id) + '" title="voltar à versão anterior">↩</button> ';
    if (e.desabilitado) {
      pill = "err";
      status = "Desligado: " + esc(e.motivo_desabilitado || "");
      acoes += '<button class="au-reset" data-id="' + esc(a.id) + '">⟳</button>';
    } else if (a.versao_nova && a.versao_nova !== (e.versao_instalada || "")) {
      pill = "";
      status = "Atualização pendente";
    } else if (a.versao_nova) {
      pill = "ok";
      status = "Atualizado";
    } else {
      pill = "ok";
      status = "Sem atualização";
    }
    const erro = e.ultimo_erro
      ? '<div class="muted" style="font-size:0.72rem">' + esc(e.ultimo_erro) + "</div>" : "";
    return "<tr><td><b>" + esc(a.nome || a.id) + "</b>" +
      '<div class="muted" style="font-size:0.72rem"><code>' + esc(a.id) + "</code></div></td>" +
      '<td class="muted">' + esc(a.categoria) + "</td>" +
      "<td>" + versao + "</td>" +
      '<td><span class="pill ' + pill + '">' + status + "</span>" + erro + "</td>" +
      '<td class="muted">' + (e.falhas || 0) + "</td>" +
      '<td class="muted">' + auQuando(e.ultima_tentativa) + "</td>" +
      "<td>" + acoes + "</td></tr>";
  }).join("");
  document.getElementById("au-alvos").innerHTML = corpo ||
    '<tr><td colspan="7" class="muted">Nenhum alvo declarado.</td></tr>';        document.querySelectorAll(".au-reset").forEach(b =>
    b.addEventListener("click", () => auReset(b.dataset.id)));
  document.querySelectorAll(".au-rollback").forEach(b =>
    b.addEventListener("click", () => auRollback(b.dataset.id)));
}

async function auLoad() {
  try {
    const resp = await fetch("/admin/auto-update", { headers: authHeaders() });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { auSetMsg(data.error || "Erro HTTP " + resp.status, "err"); return; }
    auAlvos = data.alvos || [];
    auEstado = data;
    auRender();
    if (data.ultimo_tick)
      auSetMsg("último ciclo às " + auQuando(data.ultimo_tick), "");
  } catch (e) { auSetMsg("Falha: " + e.message, "err"); }
}

async function auDry() {
  auSetMsg("avaliando…", "");
  try {
    const resp = await fetch("/admin/auto-update/dry-run", {
      method: "POST", headers: authHeaders() });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { auSetMsg(data.error || "Erro HTTP " + resp.status, "err"); return; }
    const linhas = (data.decisoes || []).map(d =>
      d.alvo.padEnd(14) + d.acao.padEnd(9) + d.motivo);
    const pre = document.getElementById("au-decisoes");
    const nl = String.fromCharCode(10);
    pre.textContent = "próximo ciclo (" + (data.decisoes || []).length +
      " alvo(s)):" + (linhas.length ? nl + linhas.join(nl) : " sem alvos");
    pre.style.display = "block";
    auAlvos = data.alvos || [];
    auEstado = data;
    auRender();
    auSetMsg("dry-run: nada foi executado", "ok");
  } catch (e) { auSetMsg("Falha: " + e.message, "err"); }
}

async function auRollback(id) {
  if (!window.confirm("↩ Voltar " + id + " para a versão anterior? A versão atual fica guardada e o ciclo não reaplica a rejeitada.")) return;
  try {
    const resp = await fetch("/admin/auto-update/rollback", {
      method: "POST",
      headers: authHeaders({"Content-Type": "application/json"}),
      body: JSON.stringify({ alvo: id })
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { auSetMsg(data.error || "Erro HTTP " + resp.status, "err"); return; }
    auSetMsg("↩ " + id + " voltou para " + (data.versao || "?") +
             " (rejeitada: " + (data.versao_rejeitada || "—") + ")", "ok");
    auLoad();
  } catch (e) { auSetMsg("Falha: " + e.message, "err"); }
}

async function auReset(id) {
  try {
    const resp = await fetch("/admin/auto-update/reset", {
      method: "POST",
      headers: authHeaders({"Content-Type": "application/json"}),
      body: JSON.stringify({ alvo: id })
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { auSetMsg(data.error || "Erro HTTP " + resp.status, "err"); return; }
    auSetMsg("⟳ " + id + " religado (falhas zeradas)", "ok");
    auLoad();
  } catch (e) { auSetMsg("Falha: " + e.message, "err"); }
}

// --- Ferramentas (Supply Depot) — Parte F do NOMAD (2026-10-15) --------------
// Catálogo persistente com pré-voo: 409 = conflito/versão/tamanho (o motivo
// vem da resposta), 400 = código rejeitado. Rollback é um clique e a
// customização do dono (✎) sobrevive a qualquer atualização.
let frLista = [];

function frSetMsg(t, cls) {
  const el = document.getElementById("fr-msg");
  if (el) { el.textContent = t; el.className = "muted msg " + (cls || ""); }
}

function frRender() {
  const corpo = frLista.map(f => {
    const custom = Object.keys(f.custom || {});
    const hist = (f.anteriores || []).length;
    let pill, status;
    if (!f.ativa) { pill = ""; status = "desinstalada"; }
    else if (!f.no_registry) { pill = "err"; status = "fora do registry"; }
    else { pill = "ok"; status = "registrada"; }
    const acoes =
      (hist ? '<button class="fr-rollback" data-id="' + esc(f.id) + '" title="voltar para ' +
        esc(f.anteriores[hist - 1].versao || "v anterior") + '">⟲</button>' : "") +
      '<button class="fr-custom" data-id="' + esc(f.id) + '">✎</button>' +
      '<button class="fr-del" data-id="' + esc(f.id) + '">✕</button>';
    return "<tr><td><b>" + esc(f.id) + "</b>" +
      '<div class="muted" style="font-size:0.72rem">' +
      esc((f.descricao || "—").slice(0, 72)) + "</div></td>" +
      "<td>" + esc(f.versao) + "</td>" +
      '<td class="muted">' + esc(f.origem) + "</td>" +
      '<td class="num muted">' + f.bytes + " B</td>" +
      '<td class="muted">' + esc(custom.length ? custom.join(", ") : "—") + "</td>" +
      '<td><span class="pill ' + pill + '">' + status +
      (hist ? " · " + hist + " backup(s)" : "") + "</span></td>" +
      "<td>" + acoes + "</td></tr>";
  }).join("");
  document.getElementById("fr-lista").innerHTML = corpo ||
    '<tr><td colspan="7" class="muted">Nenhuma ferramenta no depot.</td></tr>';
  document.querySelectorAll(".fr-rollback").forEach(b =>
    b.addEventListener("click", () => frRollback(b.dataset.id)));
  document.querySelectorAll(".fr-custom").forEach(b =>
    b.addEventListener("click", () => frCustom(b.dataset.id)));
  document.querySelectorAll(".fr-del").forEach(b =>
    b.addEventListener("click", () => frDelete(b.dataset.id)));
}

async function frLoad() {
  try {
    const resp = await fetch("/admin/ferramentas", { headers: authHeaders() });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { frSetMsg(data.error || "Erro HTTP " + resp.status, "err"); return; }
    frLista = data.ferramentas || [];
    frRender();
    frSetMsg(frLista.length + " no catálogo" +
      (data.ultimo_erro ? " · ⚠ " + data.ultimo_erro : ""), "");
  } catch (e) { frSetMsg("Falha: " + e.message, "err"); }
}

async function frExport() {
  frSetMsg("⤓ preparando backup do catálogo…", "");
  try {
    const resp = await fetch("/admin/ferramentas/export",
      { headers: authHeaders() });
    if (!resp.ok) {
      const data = await resp.json().catch(() => ({}));
      frSetMsg(data.error || "Erro HTTP " + resp.status, "err");
      return;
    }
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "ferramentas_catalogo_" +
      new Date().toISOString().slice(0, 10) + ".json";
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    frSetMsg("⤓ catálogo exportado (metadados + código + histórico)", "ok");
  } catch (e) { frSetMsg("Falha: " + e.message, "err"); }
}

async function frImportFile(ev) {
  const file = ev.target.files && ev.target.files[0];
  ev.target.value = "";
  if (!file) return;
  let bundle;
  try {
    bundle = JSON.parse(await file.text());
  } catch (e) {
    frSetMsg("JSON inválido: " + e.message, "err");
    return;
  }
  if (!bundle || typeof bundle !== "object") {
    frSetMsg("JSON sem catálogo de ferramentas", "err");
    return;
  }
  let modo = "substituir";
  if (frLista.length) {
    if (confirm("Substituir TODO o catálogo atual pelo arquivo? " +
                "OK = substituir; Cancelar = escolher mesclar.")) {
      modo = "substituir";
    } else if (confirm("Mesclar com o catálogo atual? " +
                       "(mantém as ferramentas que não estão no arquivo)")) {
      modo = "mesclar";
    } else {
      frSetMsg("importação cancelada", "");
      return;
    }
  }
  const corpo = Array.isArray(bundle) ? { ferramentas: bundle } : bundle;
  corpo.modo = modo;
  corpo.confirmar = true;
  frSetMsg("⤒ importando catálogo…", "");
  try {
    const resp = await fetch("/admin/ferramentas/import", {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify(corpo)
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      frSetMsg(data.error || "Erro HTTP " + resp.status, "err");
      return;
    }
    frSetMsg("⤒ " + data.total + " no catálogo (" + data.adicionados +
      " novos, " + data.atualizados + " atualizados" +
      (data.removidos ? ", " + data.removidos + " removidos" : "") + ")", "ok");
    frLoad();
  } catch (e) { frSetMsg("Falha: " + e.message, "err"); }
}

async function frAdd() {
  const nome = (document.getElementById("fr-nome").value || "").trim();
  const codigo = document.getElementById("fr-codigo").value || "";
  if (!nome || !codigo) { frSetMsg("nome + código obrigatórios", "err"); return; }
  frSetMsg("pré-voo + instalação…", "");
  try {
    const resp = await fetch("/admin/ferramentas", {
      method: "POST",
      headers: authHeaders({"Content-Type": "application/json"}),
      body: JSON.stringify({
        nome: nome,
        versao: (document.getElementById("fr-versao").value || "1.0.0").trim(),
        descricao: (document.getElementById("fr-desc").value || "").trim(),
        codigo: codigo
      })
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { frSetMsg(data.error || "Erro HTTP " + resp.status, "err"); return; }
    frSetMsg("✓ " + (data.acao || "ok") + (data.motivo ? " · " + data.motivo : ""), "ok");
    document.getElementById("fr-nome").value = "";
    document.getElementById("fr-codigo").value = "";
    frLoad();
  } catch (e) { frSetMsg("Falha: " + e.message, "err"); }
}

async function frRollback(id) {
  try {
    const resp = await fetch("/admin/ferramentas/" + encodeURIComponent(id) + "/rollback",
      { method: "POST", headers: authHeaders() });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { frSetMsg(data.error || "Erro HTTP " + resp.status, "err"); return; }
    frSetMsg("⟲ " + esc(data.de) + " → " + esc(data.para), "ok");
    frLoad();
  } catch (e) { frSetMsg("Falha: " + e.message, "err"); }
}

async function frCustom(id) {
  const atual = (frLista.find(f => f.id === id) || {}).descricao || "";
  const desc = prompt("Nova descrição de " + id + " — ela SOBREVIVE a atualizações:", atual);
  if (desc === null) return;
  try {
    const resp = await fetch("/admin/ferramentas/" + encodeURIComponent(id), {
      method: "PUT",
      headers: authHeaders({"Content-Type": "application/json"}),
      body: JSON.stringify({ descricao: desc })
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { frSetMsg(data.error || "Erro HTTP " + resp.status, "err"); return; }
    frSetMsg("✎ descrição atualizada (sobrevive a update)", "ok");
    frLoad();
  } catch (e) { frSetMsg("Falha: " + e.message, "err"); }
}

async function frDelete(id) {
  if (!confirm("Desinstalar " + id + "? (o arquivo é preservado no backup)")) return;
  try {
    const resp = await fetch("/admin/ferramentas/" + encodeURIComponent(id),
      { method: "DELETE", headers: authHeaders() });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { frSetMsg(data.error || "Erro HTTP " + resp.status, "err"); return; }
    frSetMsg("✕ " + data.removido + " desinstalada (arquivo no backup)", "ok");
    frLoad();
  } catch (e) { frSetMsg("Falha: " + e.message, "err"); }
}

// --- Rádio: cantores indesejados (fila A2, 09/11) ---------------------
// A lista é um arquivo (data/cantores_indesejados.txt) e a API já existia
// desde 05/11 — esta seção é só o atalho do painel. Nomes NUNCA vão para
// atributo HTML: o índice é a chave das ações (nome com aspas não quebra).
let cantoresAtuais = [];

function cantorSetMsg(t, cls) {
  const el = document.getElementById("cantor-msg");
  el.textContent = t;
  el.className = "muted msg " + (cls || "");
}

function cantorPintar(data) {
  cantoresAtuais = data.cantores || [];
  const lista = cantoresAtuais.length
    ? cantoresAtuais.map((n, i) =>
        '<span class="pill" style="margin:0 6px 6px 0">' + esc(n) +
        ' <button class="cantor-del" data-i="' + i +
        '" title="Tirar da lista">✕</button></span>').join("")
    : '<span class="muted">— lista vazia —</span>';
  document.getElementById("cantor-lista").innerHTML = lista;
  document.querySelectorAll(".cantor-del").forEach(b => {
    b.onclick = () => cantorRemove(cantoresAtuais[Number(b.getAttribute("data-i"))]);
  });
  const pend = data.apagar_depois || [];
  document.getElementById("cantor-pendentes").innerHTML = pend.length
    ? pend.map(p => "<tr><td>" + esc(p.artista) + "</td><td>" + esc(p.titulo) +
        "</td><td>" + esc(p.criado_em || "—") + "</td></tr>").join("")
    : '<tr><td colspan="3" class="muted">— nenhuma —</td></tr>';
  document.getElementById("cantor-arquivo").textContent = data.conteudo || "—";
}

async function cantoresLoad() {
  try {
    const resp = await fetch("/api/radio/cantores", { headers: authHeaders() });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { cantorSetMsg(data.error || "Erro HTTP " + resp.status, "err"); return; }
    cantorPintar(data);
  } catch (e) { cantorSetMsg("Falha ao carregar: " + e.message, "err"); }
}

async function cantorAdd() {
  const campo = document.getElementById("cantor-nome");
  const nome = (campo.value || "").trim();
  if (!nome) { cantorSetMsg("Escreva o nome do cantor.", "err"); return; }
  try {
    const resp = await fetch("/api/radio/cantores", {
      method: "POST", headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ nome: nome })
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { cantorSetMsg(data.error || "Erro HTTP " + resp.status, "err"); return; }
    campo.value = "";
    await cantoresLoad();
    cantorSetMsg(data.novo ? "＋ " + nome + " incluído." : nome + " já estava na lista.", "ok");
  } catch (e) { cantorSetMsg("Falha ao incluir: " + e.message, "err"); }
}

async function cantorRemove(nome) {
  if (!nome) return;
  if (!window.confirm("Tirar " + nome + " da lista?")) return;
  try {
    const resp = await fetch("/api/radio/cantores", {
      method: "DELETE", headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ nome: nome })
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { cantorSetMsg(data.error || "Erro HTTP " + resp.status, "err"); return; }
    await cantoresLoad();
    cantorSetMsg("✕ " + nome + " removido.", "ok");
  } catch (e) { cantorSetMsg("Falha ao remover: " + e.message, "err"); }
}

document.getElementById("cantor-add").onclick = cantorAdd;
document.getElementById("cantor-refresh").onclick = cantoresLoad;
document.getElementById("cantor-nome").addEventListener("keydown", e => { if (e.key === "Enter") cantorAdd(); });

// --- Rádio: curadoria do acervo (pedidos 2 e 3 do txt.txt, 17/11) -----
// Excluir música (disco + banco + playlists, opcionalmente bloqueando) e
// liberar uma faixa de cantor bloqueado. O gate é o do servidor (dono);
// nomes nunca vão para atributo HTML — o índice é a chave das ações.
let musicasAtuais = [];
let bloqueadasAtuais = [];
let excecoesAtuais = [];

function musSetMsg(t, cls) {
  const el = document.getElementById("mus-msg");
  el.textContent = t;
  el.className = "muted msg " + (cls || "");
}

function musPintarListas(data) {
  bloqueadasAtuais = data.bloqueadas || [];
  excecoesAtuais = data.excecoes || [];
  const pilulas = (itens, classe, titulo) => itens.length
    ? itens.map((p, i) =>
        '<span class="pill" style="margin:0 6px 6px 0">' + esc(p.artista) +
        " — " + esc(p.titulo) + ' <button class="' + classe + '" data-i="' + i +
        '" title="' + titulo + '">✕</button></span>').join("")
    : '<span class="muted">— nenhuma —</span>';
  document.getElementById("blq-lista").innerHTML =
    pilulas(bloqueadasAtuais, "blq-del", "Desbloquear");
  document.getElementById("exc-lista").innerHTML =
    pilulas(excecoesAtuais, "exc-del", "Tirar a exceção");
  document.querySelectorAll(".blq-del").forEach(b => {
    b.onclick = () => blqRemove(bloqueadasAtuais[Number(b.getAttribute("data-i"))]);
  });
  document.querySelectorAll(".exc-del").forEach(b => {
    b.onclick = () => excRemove(excecoesAtuais[Number(b.getAttribute("data-i"))]);
  });
  decPintar(data);
}

function decRestante(seg) {
  if (seg === null || seg === undefined) return "sem prazo";
  if (seg <= 0) return "vencida";
  const h = Math.floor(seg / 3600), m = Math.floor((seg % 3600) / 60);
  return h + "h " + m + "min";
}

function decPintar(data) {
  const box = document.getElementById("dec-lista");
  if (!box) return;
  const itens = (data && data.decisoes) || [];
  if (!itens.length) {
    box.innerHTML = '<span class="muted">— nenhuma pendente —</span>';
    return;
  }
  box.innerHTML = itens.map((i, n) =>
    '<div style="display:flex;gap:8px;align-items:center;padding:6px 0;' +
    'border-bottom:1px solid var(--border)">' +
    '<span style="flex:1;font-size:0.85rem"><b>' + esc(i.artista || "?") +
    " — " + esc(i.titulo || "?") + '</b><br>' +
    '<span class="muted" style="font-size:0.76rem">' +
    (i.motivo === "musica" ? "música bloqueada" : "cantor bloqueado") +
    (i.usuario ? " · pedido de @" + esc(i.usuario) : "") +
    " · apaga em " + esc(decRestante(i.segundos_restantes)) +
    '</span></span>' +
    '<button data-d="' + n + '" data-p="1" style="border-color:var(--accent);' +
    'color:var(--accent);white-space:nowrap">✓ Permitir</button>' +
    '<button data-d="' + n + '" data-p="0" style="white-space:nowrap">✕ Apagar já</button>' +
    '</div>').join("");
  box.querySelectorAll("button").forEach(b => {
    b.onclick = () => decDecidir(itens[Number(b.getAttribute("data-d"))],
                                 b.getAttribute("data-p") === "1");
  });
}

async function decDecidir(item, permitir) {
  if (!item) return;
  const nome = (item.artista ? item.artista + " — " : "") + (item.titulo || "");
  if (!permitir && !window.confirm("APAGAR JÁ " + nome + "?\\n\\n" +
      "Sai do disco, do acervo.db e das playlists agora, sem esperar as 24 h. " +
      "Pode ser baixada de novo num pedido futuro se você quiser.")) return;
  try {
    const resp = await fetch("/api/radio/musicas/decisao", {
      method: "POST", headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ artista: item.artista, titulo: item.titulo,
                             permitir: permitir })
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      musSetMsg(data.motivo === "ja_decidida"
        ? "Essa faixa já foi decidida."
        : (data.motivo || data.error || "Erro HTTP " + resp.status), "err");
      await musCarregar();
      return;
    }
    musPintarListas(data);
    await musCarregar();
    musSetMsg(permitir ? "✓ " + nome + " permitida — fica no acervo."
                       : "✕ " + nome + " apagada.", "ok");
  } catch (e) { musSetMsg("Falha: " + e.message, "err"); }
}

function musPintar(data) {
  musicasAtuais = data.musicas || [];
  const alvo = document.getElementById("mus-lista");
  if (!musicasAtuais.length) {
    alvo.innerHTML = '<span class="muted">— nenhuma música encontrada —</span>';
  } else {
    alvo.innerHTML = musicasAtuais.map((m, i) => {
      const selo = m.bloqueada
        ? ' <span class="pill" style="border-color:#FF0000;color:#FF0000">bloqueada</span>'
        : (m.artista_bloqueado
          ? ' <span class="pill" style="border-color:#FF0000;color:#FF0000">cantor bloqueado</span>'
          : "");
      return '<div style="display:flex;gap:10px;align-items:center;justify-content:space-between;' +
        'padding:4px 0;border-bottom:1px solid var(--border)">' +
        '<span style="font-size:0.85rem">' + esc(m.artista || "?") + " — " +
        esc(m.titulo || "?") + selo +
        ' <span class="muted" style="font-size:0.75rem">' + esc(m.genero || "") + '</span></span>' +
        '<button class="mus-del" data-i="' + i + '" style="white-space:nowrap">🚫 Excluir</button>' +
        '</div>';
    }).join("");
  }
  document.querySelectorAll(".mus-del").forEach(b => {
    b.onclick = () => musExcluir(musicasAtuais[Number(b.getAttribute("data-i"))]);
  });
  musPintarListas(data);
}

async function musCarregar(termo) {
  const q = termo === undefined
    ? ((document.getElementById("mus-busca") || {}).value || "").trim()
    : termo;
  try {
    const resp = await fetch("/api/radio/musicas" +
      (q ? "?q=" + encodeURIComponent(q) : ""), { headers: authHeaders() });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      musSetMsg(data.error === "acesso_negado"
        ? "Só o dono pode ver a curadoria do acervo."
        : (data.error || "Erro HTTP " + resp.status), "err");
      return;
    }
    musPintar(data);
    musSetMsg(musicasAtuais.length + " música(s).", "");
  } catch (e) { musSetMsg("Falha ao carregar: " + e.message, "err"); }
}

async function musExcluir(m) {
  if (!m || !m.caminho) return;
  const nome = (m.artista ? m.artista + " — " : "") + (m.titulo || "");
  if (!window.confirm("EXCLUIR " + nome + " do acervo?\\n\\n" +
      "Sai do disco, do acervo.db e das playlists. NÃO bloqueia: se alguém " +
      "pedir de novo, ela pode ser baixada outra vez (útil quando você " +
      "apaga só para baixar uma versão melhor). Para impedir de voltar, use " +
      "'＋ Bloquear' abaixo.")) return;
  try {
    const resp = await fetch("/api/radio/musicas/excluir", {
      method: "POST", headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ caminho: m.caminho, bloquear: false })
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      musSetMsg(data.motivo || data.error || "Erro HTTP " + resp.status, "err");
      return;
    }
    musPintar(data.musicas ? data : { musicas: musicasAtuais, bloqueadas: data.bloqueadas, excecoes: data.excecoes });
    await musCarregar();
    musSetMsg("✕ " + nome + " excluída" +
      (data.bloqueada ? " e bloqueada" : "") +
      (data.sync ? " (AzuraCast sincronizado)." : " (sync do AzuraCast falhou)."),
      data.sync ? "ok" : "err");
  } catch (e) { musSetMsg("Falha ao excluir: " + e.message, "err"); }
}

async function musPar(rota, metodo, artista, titulo, campoArt, campoTit) {
  const a = (document.getElementById(campoArt).value || "").trim();
  const t = (document.getElementById(campoTit).value || "").trim();
  if (!a || !t) { musSetMsg("Preencha artista e título.", "err"); return null; }
  try {
    const resp = await fetch(rota, {
      method: metodo, headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ artista: a, titulo: t })
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      musSetMsg(data.error === "nao_estava_na_lista"
        ? "Essa música não estava na lista."
        : (data.error || "Erro HTTP " + resp.status), "err");
      return null;
    }
    document.getElementById(campoArt).value = "";
    document.getElementById(campoTit).value = "";
    musPintarListas(data);
    musCarregar();
    return data;
  } catch (e) { musSetMsg("Falha: " + e.message, "err"); return null; }
}

async function blqAdd() {
  const d = await musPar("/api/radio/musicas/bloqueadas", "POST", null, null,
    "blq-artista", "blq-titulo");
  if (d) musSetMsg(d.novo ? "＋ música bloqueada." : "Essa música já estava bloqueada.", "ok");
}

async function blqRemove(p) {
  if (!p) return;
  try {
    const resp = await fetch("/api/radio/musicas/bloqueadas", {
      method: "DELETE", headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ artista: p.artista, titulo: p.titulo })
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { musSetMsg(data.error || "Erro HTTP " + resp.status, "err"); return; }
    musPintarListas(data);
    musCarregar();
    musSetMsg("✕ " + p.titulo + " desbloqueada.", "ok");
  } catch (e) { musSetMsg("Falha: " + e.message, "err"); }
}

async function excAdd() {
  const d = await musPar("/api/radio/musicas/excecoes", "POST", null, null,
    "exc-artista", "exc-titulo");
  if (d) musSetMsg(d.novo ? "＋ exceção criada — a música fica no acervo."
                          : "Essa exceção já existia.", "ok");
}

async function excRemove(p) {
  if (!p) return;
  try {
    const resp = await fetch("/api/radio/musicas/excecoes", {
      method: "DELETE", headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ artista: p.artista, titulo: p.titulo })
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { musSetMsg(data.error || "Erro HTTP " + resp.status, "err"); return; }
    musPintarListas(data);
    musCarregar();
    musSetMsg("✕ exceção de " + p.titulo + " removida.", "ok");
  } catch (e) { musSetMsg("Falha: " + e.message, "err"); }
}

document.getElementById("mus-buscar").onclick = () => musCarregar();
document.getElementById("mus-refresh").onclick = () => musCarregar("");
document.getElementById("mus-busca").addEventListener("keydown", e => { if (e.key === "Enter") musCarregar(); });
document.getElementById("blq-add").onclick = blqAdd;
document.getElementById("exc-add").onclick = excAdd;

// Atualizador do acervo (ordem do dono, 30/11): dispara o ciclo do painel e
// mostra o resultado do último. O ciclo roda em processo separado, então o
// estado é consultado de novo enquanto `ativo` for true.
let acervoTimer = null;

function acervoSetMsg(texto, classe) {
  const el = document.getElementById("acervo-msg");
  if (!el) return;
  el.textContent = texto || "";
  el.className = "muted msg" + (classe ? " " + classe : "");
}

function acervoPintar(d) {
  const alvo = document.getElementById("acervo-estado");
  if (!alvo) return;
  const linhas = [];
  if (d.ativo) {
    linhas.push('<b>rodando</b> desde ' + esc(d.iniciado_em || "?") +
      ' (PID ' + esc(String(d.pid || "?")) + ", limite " +
      esc(String(d.limite || "?")) + " faixas" +
      (d.letras ? " + letras" : "") + ")…");
  } else if (d.terminado_em) {
    linhas.push('<b>último ciclo:</b> ' + esc(d.terminado_em) +
      (d.erro ? ' — <span style="color:#FF0000">' + esc(d.erro) + "</span>" : ""));
    const r = d.resultado || {};
    const enr = r.enriquecer || {};
    const cls = r.classificar || {};
    if (enr.pendentes_antes !== undefined) {
      linhas.push("enriquecidas " + esc(String(enr.enriquecidas || 0)) +
        " de " + esc(String(enr.pendentes_antes)) + " pendente(s)" +
        (enr.gemini ? " (Gemini)" : " (fallback sem Gemini)") +
        (enr.restantes ? " · restam " + esc(String(enr.restantes)) : ""));
    }
    if (cls.movidas !== undefined) {
      linhas.push("reclassificadas " + esc(String(cls.movidas)) +
        " de " + esc(String(cls.total || 0)) + " faixa(s)");
    }
    if (r.sync !== undefined) linhas.push("sync da estação: " + (r.sync ? "ok" : "falhou"));
    if (r.letras) {
      linhas.push("letras: " + esc(String(r.letras.achadas || 0)) + " achada(s) de " +
        esc(String(r.letras.tentadas || 0)) + " tentada(s)");
    }
    if (!r.enriquecer && !r.classificar) {
      linhas.push('<span class="muted">sem resultado gravado</span>');
    }
  } else {
    linhas.push('<span class="muted">nenhum ciclo rodou ainda neste servidor.</span>');
  }
  alvo.innerHTML = linhas.map(l => '<div style="font-size:0.85rem;margin:2px 0">' + l + "</div>").join("");
}

async function acervoEstado() {
  try {
    const resp = await fetch("/api/radio/acervo/atualizar", { headers: authHeaders() });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      acervoSetMsg(data.error === "acesso_negado"
        ? "Só o dono pode rodar o atualizador."
        : (data.error || "Erro HTTP " + resp.status), "err");
      return null;
    }
    acervoPintar(data);
    if (acervoTimer) { clearTimeout(acervoTimer); acervoTimer = null; }
    if (data.ativo) acervoTimer = setTimeout(acervoEstado, 5000);
    return data;
  } catch (e) { acervoSetMsg("Falha ao consultar: " + e.message, "err"); return null; }
}

async function acervoDisparar() {
  try {
    const resp = await fetch("/api/radio/acervo/atualizar", {
      method: "POST", headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({})
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      acervoSetMsg(data.error === "ja_em_execucao"
        ? "Já existe um ciclo rodando — acompanhe abaixo."
        : (data.error || "Erro HTTP " + resp.status), "err");
    } else {
      acervoSetMsg("▶ ciclo iniciado (PID " + (data.pid || "?") +
        ") — pode fechar a página, o servidor termina sozinho.", "ok");
    }
    acervoPintar(data.ativo === undefined ? {} : data);
    acervoEstado();
  } catch (e) { acervoSetMsg("Falha ao disparar: " + e.message, "err"); }
}

document.getElementById("acervo-atualizar").onclick = acervoDisparar;
document.getElementById("acervo-refresh").onclick = () => acervoEstado();
acervoEstado();

// Ferramentas estacionadas (pedido do dono, 30/11): religar é `compose
// start` (segundos, nada apagado — ver core/nomad_tools.py). O estado vem
// do container, não só da sonda: uma ferramenta respondendo mal não vira
// botão de religar à toa.
function nomadSetMsg(texto, classe) {
  const el = document.getElementById("nomad-msg");
  if (!el) return;
  el.textContent = texto || "";
  el.className = "muted msg" + (classe ? " " + classe : "");
}

// Nome padronizado (30/12): "Português (Ferramenta)" vem de "rotulo" na
// API; o estado do docker (running/exited) vira texto do painel em PT.
const NOMAD_ESTADO_PT = {
  running: "no ar", exited: "estacionada", created: "criada",
  restarting: "reiniciando", paused: "pausada", dead: "parada",
  ausente: "ausente", desconhecido: "desconhecido"
};
let nomadRotulos = {};
function nomadEstado(e) { return NOMAD_ESTADO_PT[e] || e || "—"; }

function nomadPintar(d) {
  const alvo = document.getElementById("nomad-lista");
  const resumo = document.getElementById("nomad-resumo");
  if (!alvo) return;
  const lista = d.ferramentas || [];
  nomadRotulos = {};
  lista.forEach(f => { nomadRotulos[f.servico] = f.rotulo || f.servico; });
  const noAr = lista.filter(f => f.no_ar).length;
  if (resumo) resumo.textContent = noAr + "/" + lista.length + " no ar";
  alvo.innerHTML = lista.map(f => {
    const cor = f.no_ar ? "var(--accent,#0088FF)" : "#FFB800";
    const botao = f.no_ar ? "" :
      ' <button class="nomad-religar" data-svc="' + esc(f.servico) +
      '" style="font-size:0.75rem;padding:1px 8px;margin-left:4px">Religar</button>';
    const titulo = esc(f.descricao || "") + (f.detalhe ? " — " + esc(f.detalhe) : "");
    return '<span title="' + titulo + '" style="border:1px solid ' + cor +
      ';color:' + cor + ';border-radius:12px;padding:2px 8px;white-space:nowrap">' +
      esc(f.rotulo || f.servico) + " · " + esc(nomadEstado(f.estado)) + botao + "</span>";
  }).join("") || '<span class="muted">sem dados</span>';
  alvo.querySelectorAll(".nomad-religar").forEach(btn => {
    btn.onclick = () => nomadReligar(btn.dataset.svc);
  });
}

async function nomadCarregar() {
  try {
    const resp = await fetch("/api/nomad/estado", { headers: authHeaders() });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      nomadSetMsg(data.error === "acesso_negado"
        ? "Só o dono pode ver e religar as ferramentas."
        : (data.error || "Erro HTTP " + resp.status), "err");
      return;
    }
    const est = (data.ferramentas || []).filter(f => !f.no_ar)
      .map(f => f.rotulo || f.servico);
    nomadSetMsg(est.length
      ? "estacionada(s): " + est.join(", ")
      : "todas no ar", est.length ? "" : "ok");
    nomadPintar(data);
  } catch (e) { nomadSetMsg("Falha ao consultar: " + e.message, "err"); }
}

async function nomadReligar(servico) {
  const rot = nomadRotulos[servico] || servico;
  nomadSetMsg("religando " + rot + "…");
  try {
    const resp = await fetch("/api/nomad/religar", {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ servico: servico })
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      nomadSetMsg(data.message || data.error || "Erro HTTP " + resp.status, "err");
    } else {
      nomadSetMsg("✓ " + rot + " religado — a sonda confirma em ~10 s.", "ok");
    }
    nomadCarregar();
  } catch (e) { nomadSetMsg("Falha ao religar: " + e.message, "err"); }
}

document.getElementById("nomad-refresh").onclick = nomadCarregar;
nomadCarregar();

// Páginas internas do Google: o link precisa do token da sessão na query
// porque o navegador navega sem header — o handler valida e exige dono.
function linkGoogle() {
  if (!token) return;
  ["g-apis", "g-auth"].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.href = el.getAttribute("href").split("?")[0] + "?t=" + encodeURIComponent(token);
  });
}

// Brief multi-IA no painel (18/11): checkpoint, árvore suja e idade do registro.
function iaIdade(s) {
  if (s === null || s === undefined) return "sem registro legível";
  if (s < 90) return "agora há pouco";
  if (s < 3600) return Math.round(s / 60) + " min atrás";
  const h = Math.floor(s / 3600), m = Math.round((s % 3600) / 60);
  return h + " h" + (m ? " " + m + " min" : "") + " atrás";
}
async function iaLoad() {
  const cards = document.getElementById("iaCards");
  const resumo = document.getElementById("ia-resumo");
  if (!cards) return;
  try {
    const resp = await fetch("/admin/estado-ia", { headers: authHeaders() });
    const d = await resp.json().catch(() => ({}));
    if (!resp.ok) { resumo.textContent = d.error || ("HTTP " + resp.status); return; }
    const cp = d.checkpoint || {};
    const sujos = d.arvore_suja || [];
    cards.innerHTML = "";
    const add = (k, v, cls, dica) => {
      const el = document.createElement("div");
      el.className = "card";
      if (dica) el.title = dica;
      el.innerHTML = "<div class='k'></div><div class='v'></div>";
      el.querySelector(".k").textContent = k;
      const val = el.querySelector(".v");
      val.textContent = v;
      if (cls) val.classList.add(cls);
      cards.appendChild(el);
    };
    add("Versão · build", d.versao + " · " + (d.head || "?"),
        d.sincronizado ? "ok" : "err",
        "Versão do OmegaDrakon e commit atual (HEAD). A pílula ao lado mostra 'sincronizado' quando HEAD == origin/master (publicado) ou 'DIVERGENTE' quando há commit local sem publicar.");
    add("Último registro", iaIdade(cp.idade_s),
        (cp.idade_s !== null && cp.idade_s > 6 * 3600) ? "err" : "ok",
        "Há quanto tempo o checkpoint mais recente (iniciar/session.json) foi atualizado. Acima de 6 horas fica vermelho: o registro está parado.");
    add("Árvore suja", sujos.length ? sujos.length + " arquivo(s)" : "limpa",
        sujos.length ? "" : "ok",
        "Arquivos modificados e ainda não commitados no git (git status). Trabalho parcial de outra IA; não reverter — continuar daí.");
    add("Checkpoint", cp.chave || "—", null,
        "Chave do checkpoint vigente em iniciar/session.json — o ponto de partida que a próxima IA recebe no brief (tools/brief_multi_ia.py).");
    resumo.textContent = d.sincronizado ? "sincronizado" : "DIVERGENTE";
    document.getElementById("iaArvore").textContent =
      sujos.length ? sujos.join("\\n") : "limpa";
    document.getElementById("iaPrio").textContent =
      (d.prioridades || []).join("\\n") || "—";
  } catch (e) { resumo.textContent = "falha: " + e.message; }
}

const carregarTudo = () => { loadSystem(); loadUsers(); sessaoStatus(); caixaLoad(); ideiasLoad(); limLoad(); vigiaLoad(); cantoresLoad(); musCarregar(""); regLoad(); colLoad(); dlLoad(); tqLoad(); auLoad(); frLoad(); linkGoogle(); iaLoad(); soLoad(); cmpLoad(); };
document.getElementById("btn-refresh").onclick = carregarTudo;
document.getElementById("reg-add").onclick = regAdd;
document.getElementById("reg-refresh").onclick = regLoad;
document.getElementById("col-add").onclick = colAdd;
document.getElementById("col-nome").addEventListener("keydown", e => { if (e.key === "Enter") colAdd(); });
document.getElementById("reg-nome").addEventListener("keydown", e => { if (e.key === "Enter") regAdd(); });
document.getElementById("dl-add").onclick = dlAdd;
document.getElementById("dl-refresh").onclick = dlLoad;
document.getElementById("dl-url").addEventListener("keydown", e => { if (e.key === "Enter") dlAdd(); });
document.getElementById("tq-refresh").onclick = tqLoad;
document.getElementById("tq-status").onchange = tqRender;
document.getElementById("tq-nova").onclick = tqCriar;
document.getElementById("au-dry").onclick = auDry;
document.getElementById("au-refresh").onclick = auLoad;
document.getElementById("fr-add").onclick = frAdd;
document.getElementById("fr-refresh").onclick = frLoad;
document.getElementById("fr-export").onclick = frExport;
document.getElementById("fr-import-btn").onclick = () =>
  document.getElementById("fr-import").click();
document.getElementById("fr-import").addEventListener("change", frImportFile);
document.getElementById("fr-nome").addEventListener("keydown", e => { if (e.key === "Enter") frAdd(); });
whoAmI().then(u => { if (u) { carregarTudo(); dlSse(); tqSse(); tqCarregarActions(); } });
// a sessão roda fora do od-core: o painel acompanha de 5 em 5 s
setInterval(async () => {
  const estado = await sessaoStatus();
  if (estado && estado.ativo) caixaLoad();
}, 5000);
</script>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# /admin dividido em páginas (30/12/2026 — ordem do dono: *"quero a pagina
# admin. divida as secoes em paginas"*). A fonte única continua sendo o
# _ADMIN_PAGE_HTML: o parser fatia as 18 <section> uma vez (cache) e o
# handler monta:
#   GET /admin                -> ÍNDICE (herói + KPIs + menu das 18 seções)
#   GET /admin/secao/<slug>   -> índice + só a seção pedida visível
# As demais seções continuam no DOM com o atributo `hidden`: o JS único do
# /admin liga os ids de TODAS elas no fim do script (getElementById sem
# guarda) — tirar do DOM derrubaria o boot inteiro. A URL escolhe o visível.
# ---------------------------------------------------------------------------
_ADMIN_SECOES: tuple[tuple[str, str, str], ...] = (
    # (slug da URL, rótulo do menu, trecho esperado do <h2> da seção)
    ("visao", "Visão do sistema", "Visão do sistema"),
    ("estacionadas", "Ferramentas estacionadas", "Ferramentas estacionadas"),
    ("ias", "IAs no projeto", "IAs no projeto"),
    ("google", "Google", "Google (Drive"),
    ("ideias", "Ideias (txt.txt)", "Ideias (txt.txt)"),
    ("desenvolvimento", "Canal de desenvolvimento", "Canal de desenvolvimento"),
    ("limitacoes", "Limitações", "Limitações (registro automático)"),
    ("radio", "Rádio — acervo e cantores", "Rádio — acervo e cantores"),
    ("contas", "Contas", "Contas"),
    ("baldes", "Baldes sem conta", "Baldes sem conta"),
    ("registro", "Registro Mestre", "Registro Mestre"),
    ("downloads", "Downloads", "Downloads (fila"),
    ("tarefas", "Tarefas", "Tarefas (Task Queue)"),
    ("auto-update", "Auto-update", "Auto-update (modelos"),
    ("ferramentas", "Ferramentas (Supply Depot)", "Ferramentas (Supply Depot)"),
    ("vigia", "Vigia da Rede", "Vigia da Rede"),
    ("so", "Atualizador de SO", "Atualizador de SO"),
    ("comparador", "Comparador de modelos", "Comparador de modelos"),
)

_ADMIN_SEC_RE = re.compile(r"<section\b[^>]*>.*?</section>", re.S)
_ADMIN_PAGINAS: Optional[dict[str, Any]] = None


def _admin_menu_html(ativo: Optional[str]) -> str:
    """Menu das 18 seções (30/12): links /admin/secao/<slug>; o ativo
    ganha a classe `ativo` (cor do tema, sem style inline)."""
    itens = [
        '<a href="/admin"%s>Índice</a>'
        % (' class="ativo"' if ativo is None else "")
    ]
    for slug, rotulo, _chave in _ADMIN_SECOES:
        cls = ' class="ativo"' if slug == ativo else ""
        itens.append(f'<a href="/admin/secao/{slug}"{cls}>{rotulo}</a>')
    return ('<nav class="adm-menu" aria-label="Seções do Admin">'
            + "".join(itens) + "</nav>")


def _admin_paginas() -> Optional[dict[str, Any]]:
    """Fatia o _ADMIN_PAGE_HTML UMA vez (cache): cabeça (até `<main>`),
    topo (herói + KPIs), as 18 `<section>` e o rodapé (`</main>` + script).

    Devolve None se o HTML não casar com _ADMIN_SECOES (contagem ou h2
    diferente) — aí o /admin cai no HTML inteiro de antes, sem risco.
    """
    global _ADMIN_PAGINAS
    if _ADMIN_PAGINAS is not None:
        return _ADMIN_PAGINAS or None
    html = _ADMIN_PAGE_HTML
    secoes = list(_ADMIN_SEC_RE.finditer(html))
    if len(secoes) != len(_ADMIN_SECOES) or "<main>" not in html:
        log.warn("admin em páginas: HTML fora do esperado",
                 secoes=len(secoes))
        _ADMIN_PAGINAS = {}
        return None
    for (slug, _rotulo, chave), m in zip(_ADMIN_SECOES, secoes):
        h2 = re.search(r"<h2[^>]*>(.*?)</h2>", m.group(0), re.S)
        texto = re.sub(r"<[^>]+>", "", h2.group(1)) if h2 else ""
        if chave not in texto:
            log.warn("admin em páginas: seção fora de ordem", slug=slug)
            _ADMIN_PAGINAS = {}
            return None
    pos_main = html.index("<main>") + len("<main>")
    _ADMIN_PAGINAS = {
        "cabeca": html[:pos_main],
        "topo": html[pos_main:secoes[0].start()],
        "secoes": [m.group(0) for m in secoes],
        "rodape": html[secoes[-1].end():],
    }
    return _ADMIN_PAGINAS


def _admin_pagina_html(secao: Optional[str]) -> Optional[str]:
    """HTML da página do /admin: ÍNDICE (secao=None) ou uma seção por slug.

    None = slug desconhecido ou HTML fora do esperado (o chamador decide).
    """
    base = _admin_paginas()
    if base is None:
        if secao is None:
            return _ADMIN_PAGE_HTML.replace(
                "__SESSAO_CLIS_OPCOES__", _opcoes_sessao_html())
        return None
    if secao is not None:
        rotulos = {slug: rotulo for slug, rotulo, _ in _ADMIN_SECOES}
        if secao not in rotulos:
            return None
        cabeca = base["cabeca"].replace(
            "<title>OmegaDrakon — Admin</title>",
            f"<title>OmegaDrakon — Admin · {rotulos[secao]}</title>", 1)
    else:
        cabeca = base["cabeca"]
    partes = [cabeca, _admin_menu_html(secao), base["topo"]]
    for (slug, _r, _c), txt in zip(_ADMIN_SECOES, base["secoes"]):
        if secao is not None and slug == secao:
            partes.append(txt)
        else:
            partes.append(txt.replace("<section", "<section hidden", 1))
    partes.append(base["rodape"])
    return "".join(partes).replace(
        "__SESSAO_CLIS_OPCOES__", _opcoes_sessao_html())


_CHAT_PAGE_HTML = """<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>OmegaDrakon — Chat</title>
<link rel="icon" href="/site/favicon.png">
<link rel="stylesheet" href="/site/od.css">
<style>
  :root {
    color-scheme: dark;
    --bg: #0A0A0A; --bg2: #111111; --bg3: #171717;
    --text: #F2F2F2; --muted: #9aa3b2; --border: #2C2C2C;
    --accent: #0088FF; --accent-glow: rgba(0,136,255,0.2);
    --user-bg: var(--accent); --od-bg: #171717;  /* Azul Elétrico (manual, --bolha-eu-bg do od.css) */
  }
  * { margin: 0; padding: 0; box-sizing: border-box; }
  body {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    background: var(--bg); color: var(--text);
    /* Página normal do site: a nav fixa do topo tem 62px. O chat ocupa o
       resto da tela; o rodapé canônico fica abaixo (a página rola). */
    font-weight: 400; line-height: 1.5; padding-top: 62px;
    display: flex; flex-direction: column; min-height: 100dvh;
    -webkit-font-smoothing: antialiased;
  }
  #chat-app {
    display: flex; flex-direction: column;
    height: calc(100dvh - 62px); min-height: 420px;
  }
  /* --- Header --- */
  header {
    /* Barra do topo fixa (pedido do dono, 22/10): o nome do usuário
       fica visível ao rolar a conversa. */
    position: sticky; top: 62px; z-index: 30;
    padding: 12px 20px; background: var(--bg2);
    border-bottom: 1px solid var(--border);
    display: flex; align-items: center; gap: 16px; flex-wrap: wrap;
    text-align: left;
  }
  .h-brand { display: flex; align-items: center; gap: 8px; }
  .h-brand a { color: var(--text); text-decoration: none; font-weight: 700; font-size: 1rem; display: flex; align-items: center; gap: 6px; }
  .h-brand a:hover { color: var(--accent); }
  .h-sep { color: var(--border); font-size: 1.2rem; }
  header h1 { font-size: 15px; font-weight: 600; margin: 0; color: var(--text);
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    letter-spacing: 0; text-transform: none; }
  .h-right { margin-left: auto; display: flex; align-items: center; gap: 10px; }
  #profile {
    padding: 5px 10px; border-radius: 8px; font-size: 0.8rem;
    border: 1px solid var(--border); background: var(--bg); color: var(--text);
  }
  .transport-badge {
    font-size: 0.7rem; padding: 3px 8px; border-radius: 6px;
    font-weight: 600; display: none;
  }
  .transport-badge.active { display: inline-block; }
  .transport-badge.ws { background: rgba(0,212,126,0.15); color: #00D47E; }
  .transport-badge.rest { background: rgba(0,136,255,0.15); color: var(--accent); }
  #btn-logout {
    padding: 5px 12px; border-radius: 8px; font-size: 0.78rem; font-weight: 600;
    border: 1px solid var(--border); background: var(--bg); color: var(--muted);
    cursor: pointer; display: none;
  }
  #btn-logout.active { display: inline-block; }
  #btn-logout:hover { color: #FF0000; border-color: #FF0000; }
  #hist-note {
    display: none; margin: 10px auto 0; width: fit-content; max-width: 90%;
    font-size: 0.78rem; color: var(--muted); background: var(--bg2);
    border: 1px solid var(--border); border-radius: 8px; padding: 6px 12px;
  }
  #hist-note.active { display: block; }
  /* --- Messages --- */
  #messages {
    flex: 1; overflow-y: auto; padding: 20px;
    display: flex; flex-direction: column; gap: 12px;
  }
  .bubble {
    max-width: 75%; padding: 12px 16px; border-radius: 14px;
    white-space: pre-wrap; word-wrap: break-word; line-height: 1.5;
    font-size: 0.92rem; animation: fadeIn 0.15s ease;
  }
  @keyframes fadeIn { from { opacity: 0; transform: translateY(4px); } }
  .user { align-self: flex-end; background: var(--user-bg); border-bottom-right-radius: 4px; }
  .od { align-self: flex-start; background: var(--od-bg); border: 1px solid var(--border); border-bottom-left-radius: 4px; }
  .meta { font-size: 0.7rem; color: var(--muted); margin-top: 6px; }
  .typing { align-self: flex-start; padding: 12px 16px; font-size: 0.85rem; color: var(--muted); }
  .typing::after { content: '...'; animation: dots 1.2s infinite; }
  @keyframes dots { 0%,20% { content: '.'; } 40% { content: '..'; } 60%,100% { content: '...'; } }
  /* Aprovação (human-in-the-loop): o turno pausou e o dono decide AQUI —
     sem isso a resposta ficava pendurada até o timeout do socket. */
  .approval {
    align-self: flex-start; max-width: 75%; padding: 12px 16px;
    border-radius: 14px; border-bottom-left-radius: 4px;
    background: var(--od-bg); border: 1px solid var(--accent);
    font-size: 0.9rem; line-height: 1.5; animation: fadeIn 0.15s ease;
  }
  .approval .approval-title {
    font-size: 0.72rem; font-weight: 700; letter-spacing: 0.05em;
    text-transform: uppercase; color: var(--accent); margin-bottom: 6px;
  }
  .approval .approval-actions {
    display: flex; gap: 8px; justify-content: flex-end; margin-top: 10px;
  }
  .approval button {
    padding: 7px 16px; border-radius: 9px; font-size: 0.85rem;
    font-weight: 600; cursor: pointer; border: 1px solid var(--border);
    background: var(--bg2); color: var(--text);
  }
  .approval button.primary {
    background: var(--accent); color: var(--bg); border-color: var(--accent);
  }
  .approval button.danger { color: #FF0000; }
  .approval button:disabled { opacity: 0.5; cursor: default; }
  .approval.done { border-color: var(--border); }
  /* Histórico carregado: agrupamento por dia + hora discreta na bolha. */
  .day-sep {
    align-self: center; margin: 8px 0 2px; padding: 3px 12px;
    font-size: 0.68rem; font-weight: 600; letter-spacing: 0.04em;
    text-transform: uppercase; color: var(--muted);
    background: var(--bg2); border: 1px solid var(--border);
    border-radius: 999px;
  }
  .bubble .hist-time {
    display: block; margin-top: 4px; font-size: 0.64rem;
    color: var(--muted); opacity: 0.85; text-align: right;
  }
  .bubble.od .hist-time { text-align: left; }
  #hist-top {
    align-self: center; margin: 0 0 10px; padding: 6px 14px;
    font-size: 0.75rem; font-weight: 600; cursor: pointer;
    border: 1px solid var(--border); background: var(--bg2);
    color: var(--accent); border-radius: 999px; display: none;
  }
  #hist-top.active { display: inline-block; }
  #hist-top:disabled { opacity: 0.5; cursor: wait; }
  /* --- Composer --- */
  #composer {
    display: flex; gap: 10px; padding: 14px 20px; background: var(--bg2);
    border-top: 1px solid var(--border); align-items: center;
  }
  #text {
    flex: 1; padding: 10px 14px; border-radius: 10px; font-size: 0.92rem;
    border: 1px solid var(--border); background: var(--bg); color: var(--text);
    outline: none; transition: border-color 0.2s;
  }
  #text:focus { border-color: var(--accent); }
  #send {
    padding: 10px 20px; border-radius: 10px; font-size: 0.9rem; font-weight: 600;
    border: none; background: var(--accent); color: var(--bg); cursor: pointer;
    transition: all 0.2s; white-space: nowrap;
  }
  #send:hover { box-shadow: 0 0 20px var(--accent-glow); }
  #send:disabled { opacity: 0.4; cursor: not-allowed; box-shadow: none; }
  /* --- Voz (v1.17.3): microfone no composer --- */
  #mic {
    padding: 10px 12px; border-radius: 10px; font-size: 0.95rem; line-height: 1;
    border: 1px solid var(--border); background: var(--bg); color: var(--text);
    cursor: pointer; transition: all 0.2s; white-space: nowrap;
  }
  #mic:hover { border-color: var(--accent); }
  #mic.rec {
    background: #FF0000; border-color: #FF0000; color: var(--text);
    animation: mic-pulse 1.2s infinite;
  }
  @keyframes mic-pulse {
    0%, 100% { opacity: 1; }
    50% { opacity: 0.55; }
  }
  #mic:disabled { opacity: 0.4; cursor: not-allowed; }
  #speaker { background: none; border: none; cursor: pointer;
    font-size: 0.95rem; color: var(--muted); padding: 4px; }
  #speaker.on { color: var(--accent); }
  /* --- Gate --- */
  #gate {
    display: flex; flex-direction: column; gap: 16px; margin: auto;
    width: min(420px, 90vw); padding: 2rem; background: var(--bg2);
    border-radius: 16px; border: 1px solid var(--border);
  }
  #gate h2 { margin: 0; font-size: 1.3rem; }
  #gate p { color: var(--muted); margin: 0; font-size: 0.88rem; line-height: 1.5; }
  #gate input {
    padding: 10px 14px; border-radius: 10px; font-size: 0.92rem;
    border: 1px solid var(--border); background: var(--bg); color: var(--text);
  }
  #gate button {
    padding: 10px; border-radius: 10px; font-size: 0.95rem; font-weight: 600;
    border: none; background: var(--accent); color: var(--bg); cursor: pointer;
  }
  #gate button:hover { box-shadow: 0 0 20px var(--accent-glow); }
  #err, #err2, #err3 { color: #FF0000; font-size: 0.82rem; min-height: 18px; }
  .hidden { display: none !important; }
  .gate-switch { font-size: 0.82rem; color: var(--muted); margin-top: 0.5rem; }
  .gate-switch a { color: var(--accent); text-decoration: none; }
  .gate-switch a:hover { text-decoration: underline; }
  /* --- Layout fixo: header e composer sempre visíveis --- */
  #gate { flex: 1; min-height: 0; overflow-y: auto; }
  #chat {
    flex: 1; min-height: 0; display: flex; flex-direction: column;
  }
  #chat.hidden { display: none; }
  /* Menu da conta: clicar no nome abre Limpar/Sair. */
  #user-menu { position: relative; display: none; }
  #user-menu.active { display: inline-block; }
  #user-badge {
    font-size: 0.78rem; font-weight: 600; color: var(--text);
    background: var(--bg3); border: 1px solid var(--border);
    border-radius: 8px; padding: 5px 10px; cursor: pointer;
  }
  #user-badge::before { content: "👤 "; }
  #user-badge::after { content: " ▾"; font-size: 0.65rem; color: var(--muted); }
  #user-dropdown {
    position: absolute; right: 0; top: calc(100% + 6px); min-width: 200px;
    background: var(--bg2); border: 1px solid var(--border);
    border-radius: 10px; padding: 6px; display: none; z-index: 50;
    box-shadow: 0 8px 24px rgba(0,0,0,0.45);
  }
  #user-dropdown.active { display: block; }
  #user-dropdown .menu-hint {
    font-size: 0.66rem; color: var(--muted); padding: 2px 10px 6px;
    text-transform: uppercase; letter-spacing: 0.05em;
  }
  #user-dropdown button {
    display: flex; width: 100%; gap: 8px; align-items: center;
    padding: 8px 10px; border-radius: 8px; font-size: 0.82rem;
    font-weight: 600; border: none; background: transparent;
    color: var(--text); cursor: pointer; text-align: left;
  }
  #user-dropdown button:hover { background: var(--bg3); }
  #btn-painel {
    display: flex; width: 100%; gap: 8px; align-items: center;
    padding: 8px 10px; border-radius: 8px; font-size: 0.82rem;
    font-weight: 600; color: var(--text); text-decoration: none;
  }
  #btn-painel:hover { background: var(--bg3); color: var(--accent); }
  #btn-limpar:hover { color: var(--accent); }
  #btn-logout:hover { color: #FF0000; }
  /* --- Welcome --- */
  .welcome { text-align: center; margin: auto; color: var(--muted); }
  .welcome .icon { font-size: 3rem; margin-bottom: 0.5rem; }
  .welcome h2 { color: var(--text); font-size: 1.2rem; margin-bottom: 0.3rem; }
  .welcome p { font-size: 0.85rem; }
  /* O od.css (frame do site) entra antes deste <style> e traz Orbitron +
     maiúsculas/letter-spacing para todo h2: os títulos do gate e do
     "welcome" do chat mantêm o desenho de antes. */
  #gate h2, .welcome h2 {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    text-transform: none; letter-spacing: 0;
  }
</style>
</head>
<body>

<nav>
  <div class="wrap">
    <a class="brand" href="/site"><img src="/site/simbolo_minimo.png" alt="OD"> OMEGA DRAKON</a>
    <div class="nav-spacer"></div>
    <button class="nav-toggle" aria-label="Abrir menu" aria-expanded="false" aria-controls="navPanel"><span class="dots">&#8942;</span></button>
  </div>
</nav>
<div class="nav-panel" id="navPanel"></div>

<div id="chat-app">
<header>
  <div class="h-brand">
    <a href="/site"><img src="/site/simbolo_minimo.png" alt="OD" style="width:18px;height:18px;vertical-align:-3px"> OD</a>
    <span class="h-sep">|</span>
    <h1>Chat</h1>
  </div>
  <div class="h-right">
    <span id="transport" class="transport-badge"></span>
    <select id="profile" title="Perfil">
      <option value="auto">🤖 Auto</option>
      <option value="guardian">Nicky Virthy</option>
      <option value="regulus">⚖️ Regulus</option>
      <option value="luma">🌟 Luma</option>
      <option value="vox">📜 Vox</option>
      <option value="athenae">🏛️ Athenae</option>
      <option value="nyx">🌙 Nyx</option>
      <option value="nexus">🔗 Nexus</option>
    </select>
    <span id="user-menu">
      <button id="user-badge" title="Opções da conta"></button>
      <div id="user-dropdown">
        <div class="menu-hint">Conta</div>
        <a id="btn-painel" href="/dashboard" title="Meu painel: uso, histórico e conta">📊 Meu painel</a>
        <button id="btn-limpar" title="Apaga TODA a conversa salva desta conta">🧹 Limpar conversa</button>
        <button id="btn-logout" title="Encerra a sessão neste navegador e no servidor">🚪 Sair</button>
      </div>
    </span>
  </div>
</header>

<div id="gate">
  <div id="gate-login">
    <h2><img src="/site/simbolo_minimo.png" alt="" style="width:26px;height:26px;vertical-align:-5px"> Entrar no Chat</h2>
    <p>Faça login para conversar com o OmegaDrakon.</p>
    <input id="login-user" type="text" placeholder="Username" autocomplete="username">
    <input id="login-pass" type="password" placeholder="Senha" autocomplete="current-password">
    <div id="err"></div>
    <button id="enter">Entrar</button>
    <p class="gate-switch">Não tem conta? <a href="#" id="show-register">Registrar</a></p>
    <p class="gate-switch" style="font-size:0.75rem;color:var(--muted);">Ou use sua API key: <a href="#" id="show-apikey">Modo avançado</a></p>
    <p class="gate-switch" style="font-size:0.75rem;color:var(--muted);">Só conversar? <a href="#" id="anon">Entrar como anônimo</a> — sem histórico salvo, sem comandos</p>
  </div>
  <div id="gate-register" class="hidden">
    <h2>📝 Criar Conta</h2>
    <p>Registre-se para começar a conversar.</p>
    <input id="reg-user" type="text" placeholder="Username (mín. 3 caracteres)" autocomplete="username">
    <input id="reg-email" type="email" placeholder="Email" autocomplete="email">
    <input id="reg-pass" type="password" placeholder="Senha (mín. 6 caracteres)" autocomplete="new-password">
    <div id="err2"></div>
    <button id="register">Criar conta</button>
    <p class="gate-switch">Já tem conta? <a href="#" id="show-login">Fazer login</a></p>
  </div>
  <div id="gate-apikey" class="hidden">
    <h2>🔑 API Key</h2>
    <p>Use sua API key para acessar diretamente.</p>
    <input id="key" type="password" placeholder="Sua OD_API_KEY" autocomplete="off">
    <div id="err3"></div>
    <button id="enter-key">Entrar</button>
    <p class="gate-switch"><a href="#" id="show-login2">← Voltar ao login</a></p>
  </div>
</div>  <div id="chat" class="hidden">
  <div id="messages">
    <button id="hist-top">↑ Carregar conversas anteriores</button>
    <div class="welcome">
      <div class="icon"><img src="/site/logo.png" alt="Omega Drakon" style="width:72px;height:72px"></div>
      <h2>OmegaDrakon</h2>
      <p>Envie uma mensagem para começar a conversar.</p>
    </div>
  </div>
  <div id="hist-note"></div>
  <div id="composer">
    <button id="mic" title="Falar com o OmegaDrakon">🎤</button>
    <input id="text" placeholder="Digite sua mensagem…" autocomplete="off">
    <button id="speaker" title="Resposta por voz (liga/desliga)" aria-pressed="false">🔇</button>
    <button id="send">Enviar</button>
  </div>
</div>

</div><!-- /#chat-app -->

<footer class="site">
  <div class="wrap">
    <div class="f-brand">
      <img src="/site/simbolo_minimo.png" alt="OD">
      <span>OMEGA DRAKON</span>
    </div>
    <p class="f-sig">Interface Viva: Nicky Virthy &nbsp;·&nbsp; Arquiteto: Alex Projeti &nbsp;·&nbsp; Assinatura: OD // CORE</p>
    <div class="f-links">
      <a href="/site#marca">Marca</a>
      <a href="/site#ecossistema">Ecossistema</a>
      <a href="/site#historico">Histórico</a>
      <a href="/site/protomaps.html">ProtoMaps</a>
      <a href="/site/loja.html">Loja</a>
      <a href="/site/verificacao.html">Verificar peça</a>
      <a href="/site/avatares.html">Avatares</a>
      <a href="/chat">Chat</a>
    </div>
    <p class="f-slogan">Tecnologia que respira.</p>
  </div>
</footer>

<button class="to-top" id="toTop" aria-label="Voltar ao topo" title="Voltar ao topo">&#8593;</button>

<script src="/site/od-nav.js"></script>

<script>
const $ = (id) => document.getElementById(id);
// 27/12: o orquestrador/API falam em código ("rate_limited"); quem lê é
// gente — a frase do RATE_LIMITED_MESSAGE, não o código.
function textoErro(msg) {
  if (msg && typeof msg === "object" && msg.message) msg = msg.message;
  if (msg === "rate_limited") return "Muitas mensagens em pouco tempo. Aguarde um instante.";
  return String(msg || "erro");
}
const gate = $("gate"), chat = $("chat");
let token = localStorage.getItem("od_session_token") || "";
let key = localStorage.getItem("od_api_key") || "";
let busy = false;
let ws = null;
let wsReady = false;
// Identidade enviada ao servidor. Com sessão, o servidor usa o usuário
// autenticado de qualquer forma; este valor só importa no modo API key (WS).
let user_id = "web";
// Modo anônimo: quem só quer conversar. O contexto fica AQUI no navegador
// (o servidor não grava nada) e nenhum comando/action é autorizado.
let anonMode = false;
let anonHistory = [];
// Paginação do histórico: cursor = id da mensagem mais antiga já carregada.
let histOldestId = null;
let histHasMore = false;
let histLoading = false;
const WS_PORT = 8001;

// --- Gate switching ---
function showGateView(view) {
  $("gate-login").classList.toggle("hidden", view !== "login");
  $("gate-register").classList.toggle("hidden", view !== "register");
  $("gate-apikey").classList.toggle("hidden", view !== "apikey");
  ["err","err2","err3"].forEach(id => $(id).textContent = "");
}
$("show-register").onclick = (e) => { e.preventDefault(); showGateView("register"); };
$("show-login").onclick = (e) => { e.preventDefault(); showGateView("login"); };
$("show-login2").onclick = (e) => { e.preventDefault(); showGateView("login"); };
$("show-apikey").onclick = (e) => { e.preventDefault(); showGateView("apikey"); };
$("anon").onclick = (e) => {
  e.preventDefault();
  anonMode = true; anonHistory = [];
  showChat();
  const el = $("transport"); el.className = "transport-badge active";
  el.textContent = "🕶 anônimo";
};

function showGate(msg, errId) {
  if (msg) $(errId || "err").textContent = msg;
  gate.classList.remove("hidden");
  chat.classList.add("hidden");
}
function setUserBadge(name) {
  const menu = $("user-menu");
  $("user-badge").textContent = name;
  menu.classList.toggle("active", !!name);
  closeUserMenu();
}
function closeUserMenu() { $("user-dropdown").classList.remove("active"); }
$("user-badge").addEventListener("click", (e) => {
  e.stopPropagation();
  $("user-dropdown").classList.toggle("active");
});
document.addEventListener("click", (e) => {
  if (!$("user-dropdown").contains(e.target)) closeUserMenu();
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") closeUserMenu();
});
function showChat() {
  gate.classList.add("hidden");
  chat.classList.remove("hidden");
  $("text").focus();
  if (!anonMode) {
    setUserBadge(user_id);
    tryConnectWs();  // o anônimo não tem credencial para o WS
    loadHistory();
  } else {
    setUserBadge("");  // anônimo não expõe nome (não há)
  }
}
function histNote(msg) {
  const el = $("hist-note");
  if (msg) { el.textContent = msg; el.classList.add("active"); }
  else { el.textContent = ""; el.classList.remove("active"); }
}
function histAuthHeaders() {
  return token ? {"Authorization": "Bearer " + token} : (key ? {"X-API-Key": key} : {});
}
function setHistTop(visible, loading) {
  const btn = $("hist-top");
  if (!btn) return;  // resetMessages preserva o botão; guarda defensiva
  btn.classList.toggle("active", !!visible);
  btn.disabled = !!loading;
  btn.textContent = loading ? "Carregando…" : "↑ Carregar conversas anteriores";
}
async function loadOlder() {
  // Página ANTERIOR via cursor: mensagens mais antigas que a 1ª já na tela.
  if (!histHasMore || histLoading || histOldestId == null) return;
  histLoading = true;
  setHistTop(true, true);
  try {
    const prof = $("profile").value;
    // "me": a identidade vem da CREDENCIAL no servidor — nunca do estado do
    // navegador. Na troca de usuário ou no 1º acesso, um user_id defasado
    // aqui buscaria o balde errado (ou 403) e o histórico "não atualizaria".
    const url = "/history/me?limit=50&profile=" + prof + "&before=" + histOldestId;
    const res = await fetch(url, { headers: histAuthHeaders() });
    if (!res.ok) { setHistTop(histHasMore, false); return; }
    const data = await res.json();
    const msgs = data.messages || [];
    if (msgs.length > 0) {
      // Preserva a posição: âncora é o 1º elemento visível antes do prepend.
      const box = $("messages");
      const anchor = box.firstChild;
      const antesTop = anchor ? anchor.offsetTop : 0;
      let diaCorrente = dayLabel(new Date(msgs[msgs.length - 1].ts * 1000));
      // O separador do dia da página atual pode já existir: msgs da página
      // anterior mais antigas que ele entram ANTES, então removemos e
      // re-agrupamos só o início da janela.
      for (let i = msgs.length - 1; i >= 0; i--) {
        const m = msgs[i];
        const dia = m.ts ? dayLabel(new Date(m.ts * 1000)) : "";
        if (dia && dia !== diaCorrente) {
          addDaySeparatorBefore(anchor, new Date(m.ts * 1000));
          diaCorrente = dia;
        }
        prependHistoryBubble(m, anchor);
      }
      // Mantém o usuário na mesma mensagem (sem "pulo").
      if (anchor) box.scrollTop += anchor.offsetTop - antesTop;
    }
    histHasMore = !!data.has_more;
    if (data.oldest_id != null) histOldestId = data.oldest_id;
    setHistTop(histHasMore, false);
    if (!histHasMore) {
      const fim = document.createElement("div");
      fim.className = "day-sep";
      fim.textContent = "Início da conversa";
      $("messages").insertBefore(fim, $("messages").firstChild);
    }
  } catch(e) {
    setHistTop(histHasMore, false);
  } finally {
    histLoading = false;
  }
}
function addDaySeparatorBefore(anchor, d) {
  const sep = document.createElement("div");
  sep.className = "day-sep";
  sep.textContent = dayLabel(d);
  $("messages").insertBefore(sep, anchor);
}
function prependHistoryBubble(m, anchor) {
  // Reaproveita addHistoryBubble com insertBefore: constrói fora e move.
  const div = addHistoryBubble(m);
  $("messages").insertBefore(div, anchor);
}
async function loadHistory() {
  histNote("");
  histOldestId = null;
  histHasMore = false;
  setHistTop(false, false);
  try {
    const prof = $("profile").value;
    // "me" (igual ao loadOlder): servidor resolve quem é pela credencial.
    const res = await fetch("/history/me?limit=50&profile=" + prof, {
      headers: histAuthHeaders()
    });
    if (res.ok) {
      const data = await res.json();
      // O servidor é a fonte da verdade da identidade: se o navegador achava
      // que era outro usuário, o badge corrige na hora.
      if (data.user_id) setUserBadge(data.user_id);
      if (data.messages && data.messages.length > 0) {
        clearWelcome();
        let diaCorrente = "";
        data.messages.forEach(m => {
          // Agrupa por dia: separador quando a data muda de uma msg para outra.
          const dia = m.ts ? dayLabel(new Date(m.ts * 1000)) : "";
          if (dia && dia !== diaCorrente) {
            addDaySeparator(new Date(m.ts * 1000));
            diaCorrente = dia;
          }
          addHistoryBubble(m);
        });
        scrollToLatest();  // abre na conversa mais recente, não no topo
        // Cursor da paginação: 1ª mensagem carregada (a mais antiga na tela).
        const first = data.messages[0];
        histHasMore = !!data.has_more;
        histOldestId = data.oldest_id != null ? data.oldest_id : null;
        setHistTop(histHasMore, false);
      } else {
        histNote("Nenhuma conversa anterior nesta conta.");
      }
      return;
    }
    histNote("Histórico indisponível agora (HTTP " + res.status + ") — a conversa nova funciona normalmente.");
  } catch(e) {
    histNote("Histórico indisponível agora (falha de rede) — a conversa nova funciona normalmente.");
  }
}
// Rolar até o topo dispara a página anterior (com folga para não piscar).
$("messages").addEventListener("scroll", () => {
  if (!histHasMore || histLoading) return;
  const box = $("messages");
  if (box.scrollTop <= 60) loadOlder();
});
$("hist-top").addEventListener("click", loadOlder);
// --- Limpar conversa (menu da conta) ---
$("btn-limpar").onclick = async () => {
  closeUserMenu();
  if (anonMode) { histNote("Anônimo não tem conversa salva para limpar."); return; }
  // Dupla confirmação: apaga TODA a conversa da conta no servidor.
  if (!window.confirm("Apagar TODA a conversa salva desta conta? Essa ação não tem volta.")) return;
  if (!window.confirm("Confirma de novo? As mensagens não voltam.")) return;
  try {
    const res = await fetch("/history/me", {
      method: "DELETE",
      headers: histAuthHeaders()
    });
    const data = await res.json().catch(() => ({}));
    if (res.ok && data.ok) {
      histOldestId = null; histHasMore = false;
      resetMessages('<div class="welcome"><div class="icon"><img src="/site/logo.png" alt="Omega Drakon" style="width:72px;height:72px"></div><h2>OmegaDrakon</h2><p>Conversa limpa. Envie uma mensagem para começar de novo.</p></div>');
      histNote("Conversa apagada (" + (data.removed ?? 0) + " mensagens). A IA começa sem memória desta conta.");
    } else {
      histNote("Não deu para limpar agora (HTTP " + res.status + (") — tente novamente."));
    }
  } catch(e) {
    histNote("Não deu para limpar agora (falha de rede) — tente novamente.");
  }
};
// --- Logout (menu da conta) ---
$("btn-logout").onclick = async () => {
  closeUserMenu();
  // O token morre no SERVIDOR (POST /auth/logout) e no navegador; a API key
  // do modo avançado sai só daqui (não há como revogá-la por request).
  try {
    if (token) {
      await fetch("/auth/logout", {
        method: "POST",
        headers: {"Authorization": "Bearer " + token}
      });
    }
  } catch(e) {}
  token = ""; localStorage.removeItem("od_session_token");
  key = ""; localStorage.removeItem("od_api_key");
  anonMode = false; anonHistory = [];
  setUserBadge("");
  if (ws) { try { ws.close(); } catch(e) {} ws = null; wsReady = false; }
  setTransport("");
  const el = $("transport"); el.className = "transport-badge"; el.textContent = "";
  user_id = "web";
  histOldestId = null; histHasMore = false;
  resetMessages('<div class="welcome"><div class="icon"><img src="/site/logo.png" alt="Omega Drakon" style="width:72px;height:72px"></div><h2>OmegaDrakon</h2><p>Envie uma mensagem para começar a conversar.</p></div>');
  showGate("");
};
function setTransport(type) {
  const el = $("transport");
  el.className = "transport-badge active " + type;
  el.textContent = type === "ws" ? "⚡ Streaming" : "↔ REST";
}
function clearWelcome() {
  const w = $("messages").querySelector(".welcome");
  if (w) w.remove();
}
function resetMessages(welcomeHTML) {
  // Zera a lista de mensagens PRESERVANDO o #hist-top: ele é elemento
  // PERMANENTE da lista (paginação). Substituir o innerHTML inteiro o
  // destruiria — e o próximo loadHistory quebraria em setHistTop (botão
  // null) ANTES do fetch do histórico: mensagens só apareciam depois de
  // atualizar a página (F5 recria o botão). Causa do bug de 2026-09-25.
  const box = $("messages");
  const hist = $("hist-top");
  box.innerHTML = "";
  if (hist) box.appendChild(hist);
  box.insertAdjacentHTML("beforeend", welcomeHTML);
  setHistTop(false, false);
}
// Rótulo do agrupamento por dia do histórico (dias recentes por nome).
function dayLabel(d) {
  const hoje = new Date(); hoje.setHours(0,0,0,0);
  const dia = new Date(d); dia.setHours(0,0,0,0);
  const dias = Math.round((hoje - dia) / 86400000);
  if (dias === 0) return "Hoje";
  if (dias === 1) return "Ontem";
  return dia.toLocaleDateString("pt-BR", { day: "2-digit", month: "short" });
}
function addDaySeparator(d) {
  const sep = document.createElement("div");
  sep.className = "day-sep";
  sep.textContent = dayLabel(d);
  $("messages").appendChild(sep);
}
function addHistoryBubble(m) {
  const d = m.ts ? new Date(m.ts * 1000) : null;
  const hora = d
    ? d.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" })
    : "";
  const meta = m.role === "user"
    ? null
    : (m.llm_used ? (m.llm_used + (hora ? " · " + hora : "")) : (hora || null));
  const div = addBubble(m.role === "user" ? "user" : "od", m.content, meta, { noScroll: true });
  if (hora) {
    const t = document.createElement("span");
    t.className = "hist-time";
    t.textContent = hora;
    div.appendChild(t);
  }
  return div;
}
// Leva a conversa para a mensagem mais recente. O duplo rAF garante que a
// rolagem acontece DEPOIS da pintura do último elemento — sem isso o
// scrollHeight ainda é o antigo e a lista abre no meio.
function scrollToLatest() {
  requestAnimationFrame(() => requestAnimationFrame(() => {
    $("messages").scrollTop = $("messages").scrollHeight;
  }));
}
function addBubble(who, text, meta, opts) {
  clearWelcome();
  const div = document.createElement("div");
  div.className = "bubble " + who;
  div.textContent = text;
  if (meta) {
    const m = document.createElement("div");
    m.className = "meta";
    m.textContent = meta;
    div.appendChild(m);
  }
  $("messages").appendChild(div);
  // Durante a montagem do histórico o scroll é feito uma única vez no final
  // (scrollToLatest, pós-pintura) — rolar bolha a bolha para no meio.
  if (!(opts && opts.noScroll)) {
    $("messages").scrollTop = $("messages").scrollHeight;
  }
  return div;
}
let typingEl = null;
function showTyping() {
  clearWelcome();
  typingEl = document.createElement("div");
  typingEl.className = "typing";
  typingEl.textContent = "Digitando";
  $("messages").appendChild(typingEl);
  $("messages").scrollTop = $("messages").scrollHeight;
}
function removeTyping() {
  if (typingEl) { typingEl.remove(); typingEl = null; }
}

// --- WebSocket ---
function tryConnectWs() {
  if (ws && ws.readyState <= 1) return;
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const host = location.hostname;
  const url = proto + "://" + host + ":" + WS_PORT;
  try {
    ws = new WebSocket(url);
    ws.onopen = () => {
      // O token da sessão TEM que ir no frame auth: sem ele o servidor nega
      // (api_key_invalida → close 4001) e o streaming nunca conecta para quem
      // entrou por login/senha. A API key entra quando é o modo avançado.
      ws.send(JSON.stringify({ type: "auth", token: token || "", api_key: key || "", user_id: user_id }));
    };
    ws.onmessage = (ev) => {
      try {
        const frame = JSON.parse(ev.data);
        if (frame.type === "authenticated") { wsReady = true; }
        if (frame.type === "error") { wsReady = false; ws.close(); }
      } catch(e) {}
    };
    ws.onerror = () => { wsReady = false; };
    ws.onclose = () => { wsReady = false; ws = null; };
  } catch(e) { wsReady = false; }
}

function sendWs(text, profile) {
  return new Promise((resolve, reject) => {
    if (!wsReady || !ws || ws.readyState !== 1) return reject("no ws");
    removeTyping();
    showTyping();
    let buffer = "";
    let gotToken = false;
    let bubble = null;
    const timeout = setTimeout(() => { ws.onmessage = null; reject("timeout"); }, 240000);
    ws.onmessage = (ev) => {
      try {
        const frame = JSON.parse(ev.data);
        if (frame.type === "token" && frame.content) {
          if (!gotToken) { removeTyping(); gotToken = true; bubble = addBubble("od", ""); }
          buffer += frame.content;
          bubble.textContent = buffer;
          $("messages").scrollTop = $("messages").scrollHeight;
        }
        if (frame.type === "human_loop_pending") {
          // Turno PAUSADO: a ação sensível espera o "sim"/"não" do dono.
          // Encerra este envio com sucesso (NÃO cai para o REST, que
          // repetiria a mensagem) e mostra os botões.
          clearTimeout(timeout);
          ws.onmessage = null;
          removeTyping();
          setTransport("ws");
          mostrarAprovacao(frame);
          resolve("");
          return;
        }
        if (frame.type === "done") {
          clearTimeout(timeout);
          ws.onmessage = null;
          removeTyping();
          if (bubble && frame.route) {
            const m = document.createElement("div");
            m.className = "meta";
            m.textContent = "WebSocket · " + (frame.route || "") + (frame.latency_ms ? " · " + (frame.latency_ms/1000).toFixed(1) + "s" : "");
            bubble.appendChild(m);
          }
          setTransport("ws");
          resolve(buffer);
        }
        if (frame.type === "error") {
          clearTimeout(timeout);
          ws.onmessage = null;
          removeTyping();
          // Error para o catch do send() ver e.message (o "rate_limited"
          // vira texto amigável só na hora de mostrar).
          reject(new Error(frame.message || "erro"));
        }
      } catch(e) {}
    };
    ws.send(JSON.stringify({ type: "message", text: text, profile: profile, user_id: user_id }));
  });
}

// --- Aprovação de turno pausado (human_loop) ---
// O frame `human_loop_pending` avisa que o OD parou antes de uma ação externa
// (Drive, agenda, dispositivo da casa). O dono decide aqui; a decisão vai pelo
// frame `decision` no MESMO socket e, se ele estiver fora, pelo REST.
let aprovacaoAtual = null;

function mostrarAprovacao(frame) {
  const pend = frame.pending_human_input || {};
  const detalhes = pend.detalhes || pend.acao || "executar uma ação externa";
  aprovacaoAtual = { thread_id: frame.thread_id, detalhes: detalhes };

  const div = document.createElement("div");
  div.className = "approval";
  const titulo = document.createElement("div");
  titulo.className = "approval-title";
  titulo.textContent = "⚠️ Aprovação necessária";
  const texto = document.createElement("div");
  texto.textContent = "O OD quer " + detalhes +
    ". Nada foi executado ainda — responda para liberar ou cancelar.";
  const acoes = document.createElement("div");
  acoes.className = "approval-actions";
  const nao = document.createElement("button");
  nao.className = "danger";
  nao.textContent = "Não";
  nao.onclick = () => decidirAprovacao(false, div);
  const sim = document.createElement("button");
  sim.className = "primary";
  sim.textContent = "Sim";
  sim.onclick = () => decidirAprovacao(true, div);
  acoes.append(nao, sim);
  div.append(titulo, texto, acoes);

  clearWelcome();
  $("messages").appendChild(div);
  scrollToLatest();
}

async function decidirAprovacao(aprovar, card) {
  const atual = aprovacaoAtual;
  if (!atual || busy) return;
  busy = true; $("send").disabled = true;
  card.querySelectorAll("button").forEach(b => b.disabled = true);
  const aviso = document.createElement("div");
  aviso.className = "meta";
  aviso.textContent = aprovar ? "Aprovando…" : "Cancelando…";
  card.appendChild(aviso);
  try {
    const resposta = wsReady
      ? await decidirWs(atual.thread_id, aprovar)
      : await decidirRest(atual.thread_id, aprovar);
    aprovacaoAtual = null;
    card.classList.add("done");
    const acoes = card.querySelector(".approval-actions");
    if (acoes) acoes.remove();
    card.querySelector(".approval-title").textContent =
      aprovar ? "✅ Aprovado" : "🚫 Cancelado";
    aviso.remove();
    speak(resposta);
  } catch (e) {
    aviso.textContent = "Falha ao responder: " + (e.message || e) +
      " — confira se a ação foi executada antes de tentar de novo.";
    card.querySelectorAll("button").forEach(b => b.disabled = false);
  } finally {
    busy = false; $("send").disabled = false; $("text").focus();
  }
}

function decidirWs(threadId, aprovar) {
  return new Promise((resolve, reject) => {
    if (!wsReady || !ws || ws.readyState !== 1) {
      return reject(new Error("WebSocket indisponível"));
    }
    let buffer = "";
    let bubble = null;
    const timeout = setTimeout(() => {
      ws.onmessage = null;
      reject(new Error("sem resposta do servidor"));
    }, 120000);
    ws.onmessage = (ev) => {
      try {
        const frame = JSON.parse(ev.data);
        if (frame.type === "token" && frame.content) {
          if (!bubble) { bubble = addBubble("od", ""); }
          buffer += frame.content;
          bubble.textContent = buffer;
          scrollToLatest();
        }
        if (frame.type === "done") {
          clearTimeout(timeout);
          ws.onmessage = null;
          const rota = frame.route || "";
          // Sem tokens (execução direta), o texto vem inteiro no `done`.
          if (!buffer && frame.content) {
            addBubble("od", frame.content, "WebSocket · " + rota);
          } else if (bubble) {
            const m = document.createElement("div");
            m.className = "meta";
            m.textContent = "WebSocket · " + rota;
            bubble.appendChild(m);
          }
          resolve(buffer || frame.content || "");
        }
        if (frame.type === "error") {
          clearTimeout(timeout);
          ws.onmessage = null;
          reject(new Error(frame.message || "erro"));
        }
      } catch (e) {}
    };
    ws.send(JSON.stringify({
      type: "decision",
      thread_id: threadId,
      decision: aprovar ? "sim" : "nao"
    }));
  });
}

async function decidirRest(threadId, aprovar) {
  const resp = await fetch("/api/v1/chat/decision", {
    method: "POST",
    headers: authHeaders(),
    body: JSON.stringify({
      thread_id: threadId,
      decision: aprovar ? "sim" : "nao"
    })
  });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) throw new Error(data.error || ("erro " + resp.status));
  addBubble("od", data.message || "(sem resposta)", "API · " + (data.route || ""));
  return data.message || "";
}

// --- REST fallback ---
function authHeaders() {
  const h = {"Content-Type": "application/json"};
  if (token) h["Authorization"] = "Bearer " + token;
  else if (key) h["X-API-Key"] = key;
  return h;
}
async function sendRest(text, profile) {
  showTyping();
  const t0 = Date.now();
  const resp = await fetch("/message", {
    method: "POST",
    headers: authHeaders(),
    body: JSON.stringify({ user_id, profile, text })
  });
  removeTyping();
  const data = await resp.json().catch(() => ({}));
  if (resp.status === 401) {
    key = ""; localStorage.removeItem("od_api_key");
    showGate("Chave inválida — informe novamente.");
    throw new Error("auth");
  }
  if (!resp.ok) throw new Error(data.error || "erro " + resp.status);
  const ms = ((Date.now() - t0) / 1000).toFixed(1);
  const meta = (data.profile ? data.profile + " · " : "") + (data.route || "") + " · " + ms + "s";
  addBubble("od", data.message || "(sem resposta)", meta);
  setTransport("rest");
  return data.message;
}

// --- Anônimo (nada é gravado no servidor; o contexto vem daqui) ---
async function sendAnon(text, profile) {
  showTyping();
  const t0 = Date.now();
  const resp = await fetch("/anon/message", {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({ message: text, profile: profile, history: anonHistory })
  });
  removeTyping();
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) throw new Error(data.error || "erro " + resp.status);
  anonHistory.push({ role: "user", content: text });
  anonHistory.push({ role: "assistant", content: data.message || "" });
  if (anonHistory.length > 20) anonHistory = anonHistory.slice(-20);
  const ms = ((Date.now() - t0) / 1000).toFixed(1);
  addBubble("od", data.message || "(sem resposta)", "anônimo · " + (data.route || "") + " · " + ms + "s");
  return data.message;
}

// --- Voz (v1.17.3): microfone → /transcribe → texto no campo; resposta por voz via /tts ---
let mediaRecorder = null;
let micChunks = [];
let speakOn = localStorage.getItem("od_speak") === "1";
const micBtn = $("mic"), speakerBtn = $("speaker");
function setSpeak(on) {
  speakOn = on;
  localStorage.setItem("od_speak", on ? "1" : "0");
  speakerBtn.textContent = on ? "🔊" : "🔇";
  speakerBtn.classList.toggle("on", on);
  speakerBtn.setAttribute("aria-pressed", on ? "true" : "false");
}
setSpeak(speakOn);
speakerBtn.onclick = () => setSpeak(!speakOn);

async function speak(text) {
  // Sintetiza e toca. Best-effort: falha de voz NUNCA derruba a resposta.
  if (!speakOn || !text) return;
  try {
    const resp = await fetch("/tts", {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({ text: text.slice(0, 600) })
    });
    if (!resp.ok) return;
    const data = await resp.json();
    if (!data.audio_b64) return;
    const audio = new Audio("data:audio/wav;base64," + data.audio_b64);
    await audio.play().catch(() => {});
  } catch (e) { /* voz é opcional */ }
}

async function toggleMic() {
  if (mediaRecorder && mediaRecorder.state === "recording") {
    mediaRecorder.stop();
    return;
  }
  if (!window.MediaRecorder || !navigator.mediaDevices) {
    addBubble("od", "Este navegador não suporta captura de áudio.", "voz");
    return;
  }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    micChunks = [];
    mediaRecorder = new MediaRecorder(stream);
    mediaRecorder.ondataavailable = (e) => { if (e.data.size) micChunks.push(e.data); };
    mediaRecorder.onstop = async () => {
      stream.getTracks().forEach(t => t.stop());
      micBtn.classList.remove("rec");
      micBtn.disabled = true;
      micBtn.textContent = "⏳";
      const blob = new Blob(micChunks, { type: mediaRecorder.mimeType || "audio/webm" });
      try {
        const b64 = await new Promise((res, rej) => {
          const r = new FileReader();
          r.onload = () => res(String(r.result).split(",")[1]);
          r.onerror = rej;
          r.readAsDataURL(blob);
        });
        const resp = await fetch("/transcribe", {
          method: "POST",
          headers: authHeaders(),
          body: JSON.stringify({ audio_b64: b64 })
        });
        const data = await resp.json().catch(() => ({}));
        if (!resp.ok || !data.ok) {
          addBubble("od", data.error || "Não consegui transcrever o áudio.", "voz");
          return;
        }
        $("text").value = data.text;
        $("send").click();
      } catch (e) {
        addBubble("od", "Falha na transcrição: " + e.message, "voz");
      } finally {
        micBtn.disabled = false;
        micBtn.textContent = "🎤";
      }
    };
    mediaRecorder.start();
    micBtn.classList.add("rec");
    micBtn.textContent = "⏹";
  } catch (e) {
    addBubble("od", "Microfone indisponível: " + e.message, "voz");
  }
}
micBtn.onclick = toggleMic;

// --- Send ---
async function send() {
  const text = $("text").value.trim();
  if (!text || busy) return;
  busy = true; $("send").disabled = true; $("text").value = "";
  addBubble("user", text);
  const profile = $("profile").value;
  if (anonMode) {
    try { const msg = await sendAnon(text, profile); }
    catch(e) { addBubble("od", "Erro: " + textoErro(e), "anônimo"); }
  } else {
    try {
      const msg = await sendWs(text, profile);
      speak(msg);
    } catch(e) {
      // 27/12: limiter cheio é definitivo — não repete pelo REST (era mais
      // uma tentativa contada) e mostra a frase amigável, não o código.
      if (e && e.message === "rate_limited") {
        addBubble("od", textoErro("rate_limited"), "API");
      } else {
        try { const msg = await sendRest(text, profile); speak(msg); } catch(e2) {
          if (e2.message !== "auth") addBubble("od", "Erro: " + textoErro(e2), "API");
        }
      }
    }
  }
  busy = false; $("send").disabled = false; $("text").focus();
}

// --- Login ---
function resetProfileFilter() {
  // O filtro é da SESSÃO, não do navegador: um perfil com 0 mensagens para
  // o próximo usuário faria o histórico parecer vazio.
  $("profile").value = "auto";
}
$("enter").onclick = async () => {
  const user = $("login-user").value.trim();
  const pass = $("login-pass").value.trim();
  if (!user || !pass) { $("err").textContent = "Preencha username e senha."; return; }
  try {
    const resp = await fetch("/auth/login", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({username: user, password: pass})
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok || !data.ok) {
      $("err").textContent = data.error === "rate_limited"
        ? ("Muitas tentativas em pouco tempo. Aguarde " +
           (data.retry_after_s || "alguns") + " s e tente de novo.")
        : (data.error || "Falha no login.");
      return;
    }
    token = data.token;
    if (data.user && data.user.username) { user_id = data.user.username; }
    localStorage.setItem("od_session_token", token);
    resetProfileFilter();
    // Portário (22/10): grava o cookie da MESMA sessão (o /f/... lê
    // cookie) e, se veio pedindo ferramenta, segue direto para ela.
    const proximo = new URLSearchParams(location.search).get("next");
    try {
      await fetch("/auth/session-cookie", {
        method: "POST", headers: {"Authorization": "Bearer " + token}
      });
    } catch(e) {}
    // Homebox (30/11): o atalho também é portão (302 com ?next=/homebox).
    if (proximo && (proximo.startsWith("/f/")
                    || proximo === "/homebox"
                    || proximo === "/legado"
                    || proximo.startsWith("/legado/")
                    || proximo === "/marketplace"
                    || proximo === "/radio-curadoria")) {
      location.replace(proximo); return;
    }
    showChat();
  } catch(e) { $("err").textContent = "Falha de rede."; }
};
// --- Registro ---
$("register").onclick = async () => {
  const user = $("reg-user").value.trim();
  const email = $("reg-email").value.trim();
  const pass = $("reg-pass").value.trim();
  if (!user || !email || !pass) { $("err2").textContent = "Preencha todos os campos."; return; }
  try {
    const resp = await fetch("/auth/register", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({username: user, email: email, password: pass})
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok || !data.ok) { $("err2").textContent = data.error || "Falha no registro."; return; }
    // Auto-login após registro
    const loginResp = await fetch("/auth/login", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({username: user, password: pass})
    });
    const loginData = await loginResp.json().catch(() => ({}));
    if (loginData.ok && loginData.token) {
      token = loginData.token;
      if (loginData.user && loginData.user.username) { user_id = loginData.user.username; }
      localStorage.setItem("od_session_token", token);
      resetProfileFilter();
      showChat();
    } else { showGate("Conta criada. Faça login.", "err"); showGateView("login"); }
  } catch(e) { $("err2").textContent = "Falha de rede."; }
};
// --- API Key (modo avançado) ---
$("enter-key").onclick = async () => {
  key = $("key").value.trim();
  if (!key) { $("err3").textContent = "Informe a chave."; return; }
  const probe = await fetch("/llms", { headers: { "X-API-Key": key } });
  if (!probe.ok) { $("err3").textContent = "Chave inválida (" + probe.status + ")."; return; }
  localStorage.setItem("od_api_key", key);
  resetProfileFilter();
  showChat();
};
$("send").onclick = send;
$("text").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } });
async function tryAutoLogin() {
  // Tenta relogar com session token salvo
  if (token) {
    try {
      const resp = await fetch("/auth/me", { headers: {"Authorization": "Bearer " + token} });
      if (resp.ok) {
        const data = await resp.json().catch(() => ({}));
        if (data.user && data.user.username) { user_id = data.user.username; }
        // Portário (22/10): a MESMA sessão vira cookie od_sessao (o /f/...
        // lê cookie — cura sessões antigas) e ?next=/f/... segue direto
        // para a ferramenta pedida, já com o cookie gravado.
        const proximoBoot = new URLSearchParams(location.search).get("next");
        try {
          await fetch("/auth/session-cookie", {
            method: "POST",
            headers: {"Authorization": "Bearer " + token}
          });
        } catch(e) {}
        // Homebox (30/11): mesma volta do portário, só que para o atalho.
        if (proximoBoot && (proximoBoot.startsWith("/f/")
                            || proximoBoot === "/homebox"
                            || proximoBoot === "/legado"
                            || proximoBoot.startsWith("/legado/")
                            || proximoBoot === "/marketplace"
                            || proximoBoot === "/radio-curadoria")) {
          location.replace(proximoBoot); return;
        }
        showChat(); return;
      }
    } catch(e) {}
    token = ""; localStorage.removeItem("od_session_token");
  }
  // Tenta com API key salva
  if (key) {
    try {
      const resp = await fetch("/llms", { headers: {"X-API-Key": key} });
      if (resp.ok) { user_id = "web"; showChat(); return; }
    } catch(e) {}
    key = ""; localStorage.removeItem("od_api_key");
  }
  showGate("");
}
tryAutoLogin();
</script>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# Servidor
# ---------------------------------------------------------------------------

class APIServer(ThreadingHTTPServer):
    """Servidor REST (ThreadingHTTPServer) sobre o Orchestrator.

    Uso típico:
        server = APIServer(orch, config=APIConfig(port=8000, api_key="..."))
        thread = server.serve_background()
        ...
        server.shutdown() / server.server_close()
    """

    daemon_threads = True
    allow_reuse_address = True
    # F3 (10/11): o padrão do socketserver é uma fila de listen de 5. Com 200
    # conexões simultâneas (navegador do site + app + sondas) o backlog
    # estourava e o kernel reenviava SYN — medido em ~1,03 s de máximo no
    # /site/, com p95 de 16 ms: stall clássico de accept. 128 absorve rajada.
    request_queue_size = 128
    # serve_forever checa o evento de shutdown a cada poll_interval —
    # padrão 0.5s deixaria stop() lento em testes com muitos servidores.
    poll_interval = 0.05

    def __init__(
        self,
        orchestrator: Optional[Orchestrator] = None,
        *,
        config: Optional[APIConfig] = None,
        vector: Optional["VectorStore"] = None,
    ) -> None:
        self.orchestrator = orchestrator
        self.config = config or APIConfig()
        self.vector = vector
        # Sinal de desligamento: o SSE (GET /admin/downloads/events) fica
        # aberto por natureza — sem este sinal, server_close() esperaria o
        # handler até o próximo ping (15 s) em TODO stop()/restart.
        self.encerrando = threading.Event()
        # Registry usado por POST /executa e GET /actions (v1.2.0 app).
        if self.config.action_registry is not None:
            self._action_registry = self.config.action_registry
        else:
            self._action_registry = self.orchestrator.action_registry \
                if self.orchestrator is not None else None
        # Push FCM (core/push.py) — None = endpoints respondem 503.
        self._push = self.config.push
        # User auth (integrations/api/auth.py) — None = auth desabilitado
        self._user_store = self.config.user_store
        self._registry = self.config.registry
        # Cooldown por peça do aviso de chat no Telegram (anti-spam do dono).
        self._chat_notified: dict[str, float] = {}
        self._chat_notified_lock = threading.Lock()
        # Freio contra força bruta no login — construído só quando há auth
        self._login_guard = self.config.login_guard
        if self._login_guard is None and self._user_store is not None:
            from integrations.api.auth import LoginGuard
            self._login_guard = LoginGuard(
                max_attempts=self.config.login_max_attempts,
                window_s=self.config.login_window_s,
                lockout_s=self.config.login_lockout_s,
            )
        self.started_at = time.time()
        self.requests_total = 0
        self.errors_total = 0
        self._lock = threading.Lock()
        self._rate_buckets: dict[str, list[float]] = {}
        # Fase 7.2: contadores espelhados no MetricsCollector (quando presente)
        self._m_requests = None
        self._m_errors = None
        if self.config.metrics is not None:
            self._m_requests = self.config.metrics.counter(
                "od_api_requests_total",
                "Requisições recebidas pela API REST.",
            )
            self._m_errors = self.config.metrics.counter(
                "od_api_errors_total",
                "Erros respondidos pela API REST.",
            )
        # Off-site (core/offsite.py)
        self._offsite = self.config.offsite
        # Task Queue (R1) — core.task_queue.TaskQueue
        self._task_queue = self.config.task_queue
        super().__init__((self.config.host, self.config.port), APIHandler)

    def _owner_user(self) -> Optional[Any]:
        """Conta do dono (`OD_OWNER_USERNAME`) no UserStore, ou None.

        É a conta que a `OD_API_KEY` assume: o histórico do dono fica contínuo
        entre o app, o curl e o chat, e o gate de actions trata como admin.
        Sem dono configurado ou sem UserStore, devolve None (comportamento
        anterior: a chave não tem conta).
        """
        store = self.config.user_store
        nome = (self.config.owner_username or "").strip()
        if store is None or not nome:
            return None
        try:
            return store.get_user_by_username(nome)
        except Exception as exc:  # pragma: no cover — store indisponível
            log.warn("Falha ao resolver a conta do dono", error=str(exc))
            return None

    # -- Ruído de desconexão de cliente --------------------------------------
    #
    # O `handle_error` herdado do socketserver imprime o traceback inteiro no
    # stderr do processo quando um cliente aborta a conexão no meio do request
    # — e isso é rotina: app Android perdendo rede, navegador fechando a aba,
    # health check que estoura o timeout. No journal do systemd esse traceback
    # vira ruído que esconde erro de verdade (foi o que aconteceu em
    # 2026-09-15 10:14:41, com dois `ConnectionResetError` de um peer do
    # tailnet). Aqui a desconexão vira UMA linha de debug, sem stack.
    #
    # O que NÃO é desconexão continua avisando no nível WARN — e nada de
    # diagnóstico se perde: os erros dos handlers já são tratados em
    # `APIHandler._handle` (APIError → status próprio; Exception → 500 +
    # log.error), então o que chega aqui é falha de socket.
    _CLIENT_GONE_ERRORS = (
        ConnectionError,  # cobre Reset/BrokenPipe/Aborted
        TimeoutError,
    )

    def handle_error(self, request, client_address) -> None:
        """Contém o erro de um request sem poluir o journal (ver acima)."""
        exc = sys.exc_info()[1]
        peer = (
            f"{client_address[0]}:{client_address[1]}"
            if isinstance(client_address, tuple)
            else str(client_address)
        )
        if exc is None or isinstance(exc, self._CLIENT_GONE_ERRORS):
            log.debug(
                "Cliente desconectou durante o request",
                peer=peer,
                error=type(exc).__name__ if exc is not None else "unknown",
            )
            return
        log.warn(
            "Erro inesperado ao atender request",
            peer=peer,
            error=type(exc).__name__,
            detail=str(exc)[:200],
        )

    # -- Métricas internas ---------------------------------------------------

    @property
    def started_at_text(self) -> str:
        return time.strftime("%d/%m/%Y %H:%M:%S", time.localtime(self.started_at))

    @property
    def bound_port(self) -> int:
        """Porta real (útil quando config.port == 0)."""
        return int(self.server_address[1])

    def count_request(self) -> None:
        with self._lock:
            self.requests_total += 1
        if self._m_requests is not None:
            self._m_requests.inc()

    def count_error(self) -> None:
        with self._lock:
            self.errors_total += 1
        if self._m_errors is not None:
            self._m_errors.inc()

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "requests": self.requests_total,
                "errors": self.errors_total,
                "uptime_s": int(time.time() - self.started_at),
            }

    # -- Ciclo de vida -------------------------------------------------------

    def serve_background(self) -> threading.Thread:
        """Sobe o servidor em thread daemon (dev/testes/runtime leve)."""
        thread = threading.Thread(
            target=self.serve_forever,
            kwargs={"poll_interval": self.poll_interval},
            daemon=True,
        )
        thread.start()
        log.info(
            "API REST no ar",
            host=self.config.host,
            port=self.bound_port,
            auth=bool(self.config.api_key),
            orchestrator=self.orchestrator is not None,
        )
        return thread

    def stop(self) -> None:
        """Encerra o serve_forever e libera o socket."""
        self.encerrando.set()   # derruba os streams SSE antes do join
        self.shutdown()
        self.server_close()


# ---------------------------------------------------------------------------
# Handler HTTP
# ---------------------------------------------------------------------------

class APIHandler(BaseHTTPRequestHandler):
    """Dispatch dos 18 endpoints + JSON/HTML, auth e rate limit."""

    protocol_version = "HTTP/1.1"
    server_version = SERVER_VERSION
    sys_version = ""

    @property
    def api(self) -> APIServer:
        return self.server  # type: ignore[return-value]

    # -- Ciclo de requisição -------------------------------------------------

    def do_GET(self) -> None:
        self._handle("GET")

    def do_POST(self) -> None:
        self._handle("POST")

    def do_PUT(self) -> None:
        self._handle("PUT")

    def do_DELETE(self) -> None:
        self._handle("DELETE")

    def do_OPTIONS(self) -> None:
        # CORS preflight
        self.send_response(204)
        self._send_cors()
        self.send_header("Allow", "GET, POST, PUT, DELETE, OPTIONS")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _handle(self, method: str) -> None:
        """Instrumenta a requisição (F2): span + histograma + contador.

        O despacho em si continua em `_despachar` — aqui só envolvemos para
        que todo endpoint, inclusive os que respondem cedo (404/405/401),
        tenha span e duração medidos.
        """
        rota = urlsplit(self.path).path
        self._status_http = 0
        telemetry.contar("http_requests", 1, metodo=method)
        with telemetry.span("http.request", metodo=method, rota=rota) as _sp:
            with telemetry.cronometrar("http_request", metodo=method):
                self._despachar(method)
            if self._status_http:
                telemetry.atribuir("http.status_code", self._status_http)

    def send_response(self, code: int, message: str | None = None) -> None:
        """Registra o código HTTP no span ativo (F2) e responde normalmente."""
        self._status_http = code
        telemetry.atribuir("http.status_code", code)
        super().send_response(code, message)

    def _despachar(self, method: str) -> None:
        self.api.count_request()
        self._current_user = None  # preenchido pelo _check_api_key (sessão/API key de usuário)
        self._auth_via = None  # 'session' | 'api_key' — de onde veio a credencial
        try:
            path = urlsplit(self.path).path
            route, match = self._match_route(method, path)
            if route is None:
                allowed = self._allowed_methods(path)
                if allowed:
                    self._json(
                        405, {"ok": False, "error": "method_not_allowed",
                              "allow": ", ".join(allowed)}
                    )
                else:
                    self._json(
                        404, {"ok": False, "error": "not_found", "path": path}
                    )
                return
            if not self._check_rate_limit():
                return
            # auth_all exige a chave também nos endpoints públicos
            # auth_all exige a chave também nos endpoints públicos, EXCETO
            # nos shells de página (GET /chat, /dashboard): HTML estático
            # sem dados — navegador não envia header X-API-Key. Os dados e
            # serviços (incluindo POST /message) seguem exigindo a chave.
            page_shell = bool(
                method == "GET"
                and route.path in PAGE_PATHS
                and self.api.config.page_shells_public
            )
            # Redirect de / para /site quando navegador pede HTML: assim
            # nicky.theworkpc.com mostra a landing sem /site. O redirect
            # é sem conteúdo sensível, então passa sem auth.
            if route.path == "/" and method == "GET" and page_shell:
                accept = self.headers.get("Accept", "")
                if "text/html" in accept and "application/json" not in accept:
                    self.send_response(302)
                    self._send_cors()
                    self.send_header("Location", "/site")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
            # auth_all: chave exigida em TODOS os endpoints, exceto:
            # - shells de página (GET /chat, /dashboard, /site) — HTML
            #   estático sem dados, navegador não envia X-API-Key
            # - endpoints de auth (POST /auth/register, /auth/login)
            #   — o próprio fluxo de autenticação não pode exigir auth
            auth_exempt = route.path in AUTH_EXEMPT_PATHS
            if (route.auth or (self.api.config.auth_all and not page_shell and not auth_exempt)) \
                    and not self._check_api_key():
                return
            handler = getattr(self, route.handler)
            kwargs: dict[str, str] = dict(match.groupdict()) if match else {}
            handler(**kwargs)
        except APIError as exc:
            self.api.count_error()
            log.warn("API erro", status=exc.status, detail=exc.message)
            # ok/error ficam DEPOIS: um extra nunca pode mascarar o código.
            payload: dict[str, Any] = dict(exc.extra)
            payload.update({"ok": False, "error": exc.message})
            self._json(exc.status, payload)
        except (BrokenPipeError, ConnectionResetError):
            pass  # cliente foi embora no meio da resposta
        except Exception as exc:  # pragma: no cover — defeito inesperado
            self.api.count_error()
            log.error("API interna", error=type(exc).__name__)
            self._json(
                500, {"ok": False, "error": "internal_error",
                      "detail": type(exc).__name__}
            )

    def _match_route(
        self, method: str, path: str
    ) -> tuple[Optional[_Route], Optional[re.Match[str]]]:
        """Rota exata (método+path). None se não houver para o método."""
        for route in ROUTES:
            match = route.pattern.fullmatch(path)
            if match and route.method == method:
                return route, match
        return None, None

    def _allowed_methods(self, path: str) -> list[str]:
        return sorted(
            {r.method for r in ROUTES if r.pattern.fullmatch(path)}
        )

    # -- Segurança -----------------------------------------------------------

    def _check_rate_limit(self) -> bool:
        """Janela deslizante por IP. Escreve 429 e retorna False se estourou.

        Isenções — navegar NUNCA pode cair no limiter (reporte do dono
        em 17/10: páginas abrindo como rate_limited e precisando de F5
        até a janela deslizar):
          * /admin* — gestão do dono (exige auth de admin; evita 429 ao
            salvar o txt.txt longo);
          * GET de shells de página ("/", /chat, /dashboard) e de
            /site/* — HTML/assets estáticos baratos. O orçamento do
            limiter existe para o que faz trabalho de verdade (POST
            /message, /executa, tentativas de login, dados), não para
            o navegador pedir o documento: um abrir de /dashboard custa
            ~10 requests (HTML, ícones, auth, dados, chip do herói);
          * GET /app/version — leitura de um inteiro; o app e os chips
            do site chamam em toda abertura de página;
          * GET /api/radio/agora — sondagem da página da rádio (15 s)
            pela seção "Tocando agora"; o handler cacheia o nowplaying
            por 5 s (mesma natureza de /app/version).
          * GET /auth/me (27/12): é a verificação de sessão chamada por
            TODA página (whoAmI do /admin e /dashboard, sessaoIniciar do
            site). Sem token válido é 401 — não é superfície de força
            bruta. Quando ele caía no 429, o whoAmI achava que era falta
            de login e mandava o dono para a tela de senha (o "admin
            pedindo senha direto" com "rate_limited" no login).
        /auth/register e /auth/login SEGUEM contados (superfície de
        força-bruta) e /health SEGUI contado (roda os checks ao vivo —
        o cache curto do handler é o que o barateia, não a isenção).
        """
        method = self.command
        path = urlsplit(self.path).path
        if path.startswith("/admin"):
            return True
        if method == "GET" and (
            path in ("/", "/chat", "/dashboard", "/site", "/app/version",
                     "/api/radio/agora", "/auth/me")
            or path.startswith("/site/")
        ):
            return True
        limit = self.api.config.rate_limit_max
        if limit <= 0:
            return True
        window = self.api.config.rate_window_s
        client = self.client_address[0]
        now = time.monotonic()
        with self.api._lock:
            stamps = self.api._rate_buckets.setdefault(client, [])
            while stamps and stamps[0] <= now - window:
                stamps.pop(0)
            if len(stamps) >= limit:
                retry = int(window - (now - stamps[0])) + 1
                self._json(
                    429,
                    {"ok": False, "error": "rate_limited",
                     "retry_after_s": retry},
                )
                return False
            stamps.append(now)
            return True

    def _check_api_key(self) -> bool:
        """Autentica por sessão (Bearer), API key de usuário ou API key do servidor.

        Ordem de checagem:
          1. Authorization: Bearer <session_token> — valida via UserStore;
             se não for sessão, o token cai nos passos 2 e 3 (a mesma
             OD_API_KEY no header padrão — raspagem do Prometheus, 30/11);
          2. X-API-Key de usuário (od_...) — valida via UserStore;
          3. X-API-Key do servidor — compara com OD_API_KEY do .env.

        Com UserStore configurada (auth de usuários ligada), uma credencial
        válida passa a ser obrigatória: sem OD_API_KEY configurada, a request é
        negada em vez de liberada — senão um token Bearer inválido cairia no
        caminho "auth desligada" e passaria. A exceção continua sendo o dev
        local explícito: sem auth_all e sem UserStore, tudo fica aberto.

        Retorna False e escreve 401 quando negado.
        """
        store = self.api._user_store
        # 1) Session token (chat web)
        auth_header = self.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:].strip()
            if token and store is not None:
                user = store.validate_session(token)
                if user is not None:
                    self._current_user = user
                    self._auth_via = "session"
                    return True
            # Token inválido ou sem UserStore — cai para checagem de API key

        provided = self.headers.get("X-API-Key", "")
        if not provided and auth_header.startswith("Bearer "):
            # Mesma OD_API_KEY no header padrão (30/11): o Prometheus está em
            # network_mode: host e raspa /metrics com bearer_token_file —
            # credencial idêntica, só o header muda. Sessão válida já
            # retornou acima; aqui o token segue para os passos 2 e 3
            # (chave de usuário e chave do servidor) como se fosse X-API-Key.
            provided = auth_header[7:].strip()
        # 2) API key de usuário (registro/login web) — só quando há UserStore
        if provided and store is not None:
            user = store.login_with_api_key(provided)
            if user is not None:
                self._current_user = user
                self._auth_via = "api_key"
                return True

        # 3) API key do servidor (legado / app mobile)
        expected = self.api.config.api_key
        if not expected:
            if self.api.config.auth_all:
                log.error(
                    "auth_all=True sem api_key — todas as requests negadas; "
                    "defina OD_API_KEY no .env"
                )
                self._json(
                    401,
                    {"ok": False, "error": "unauthorized",
                     "hint": "servidor sem chave configurada (auth_all)"},
                )
                return False
            if store is not None:
                # Auth de usuários ligada sem OD_API_KEY: exige credencial
                self._json(
                    401,
                    {"ok": False, "error": "unauthorized",
                     "hint": "envie X-API-Key ou faça login"},
                )
                return False
            return True  # auth desligada (uso local/dev explícito)
        if not provided or not hmac.compare_digest(provided, expected):
            self._json(
                401,
                {"ok": False, "error": "unauthorized",
                 "hint": "envie X-API-Key ou faça login"},
            )
            return False
        # OD_API_KEY é a chave do DONO (OD_OWNER_USERNAME): com a conta
        # configurada, a chave assume a conta — o histórico do dono fica
        # contínuo entre app, curl e chat — e o papel vira admin. Sem dono
        # configurado, segue como antes (chave sem conta).
        owner = self.api._owner_user()
        if owner is not None:
            self._current_user = owner
            self._auth_via = "server"
        return True

    def _check_owner(self, user_id: str) -> str:
        """Autoriza o acesso a um recurso por username (histórico/memória).

        Credencial de USUÁRIO (sessão Bearer ou API key ``od_...``) só acessa o
        PRÓPRIO recurso: o ``{user_id}`` do caminho tem de ser o username
        autenticado. A ``OD_API_KEY`` do servidor é o passe de admin — não tem
        usuário associado (``_current_user is None``), é a chave do operador e
        do app/bot, e continua lendo e apagando qualquer histórico.

        Antes, qualquer credencial válida lia ou **apagava** o histórico de
        qualquer username: inofensivo enquanto todo mundo era o balde "web",
        inaceitável desde que cada pessoa tem conta e senha.

        Retorna:
            O username já decodificado (``unquote`` + strip).

        Raises:
            APIError: 403 quando o username do caminho não é o autenticado.
        """
        raw = unquote(user_id).strip()
        user = self._current_user
        if raw.lower() in ("me", "@me"):
            uid = user.username if user else ((self.api.config.owner_username or "alex").strip().lower())
        else:
            uid = raw
        if user is None:  # OD_API_KEY sem dono configurado ou dev sem auth
            return uid
        if self._is_owner_username(user.username):
            return uid  # o dono é admin: lê e apaga qualquer histórico
        if uid.lower() != user.username.lower():
            log.warn(
                "Acesso a recurso de outro usuário negado",
                autenticado=user.username,
                alvo=uid,
                path=urlsplit(self.path).path,
            )
            raise APIError(403, "acesso_negado")
        return uid

    def _is_owner_username(self, username: str) -> bool:
        """True quando o username é a conta do dono (OD_OWNER_USERNAME)."""
        owner = (self.api.config.owner_username or "").strip().lower()
        return bool(owner) and str(username or "").strip().lower() == owner

    def _role(self) -> str:
        """Papel de quem chama, para o gate de actions e da segurança.

        - conta do dono (`OD_OWNER_USERNAME`, inclusive assumida pela
          `OD_API_KEY`) → **admin** (pode tudo; destrutiva pede confirmação);
        - conta com papel `familia` no banco → **familia** (leitura +
          ligar/desligar aparelhos e luzes — frente C, 23/10);
        - demais contas → **user** (conversa + ações sobre os próprios dados);
        - sem conta e autenticado pela chave do servidor/dev → **admin**, para
          preservar o comportamento anterior (chave de operador).
        """
        user = self._current_user
        if user is None:
            return "admin"
        if self._is_owner_username(user.username):
            return "admin"
        # Papel da conta (coluna `pessoas.role`); 'user' é o default de quem
        # nunca foi promovido. O banco pode devolver papel fora da allowlist
        # (banco editado à mão) — nesse caso cai no 'user' (fail-safe).
        papel = (getattr(user, "role", "user") or "user").strip().lower()
        return papel if papel in PAPEIS_CONTA_VALIDOS else "user"

    # -- Helpers de corpo/resposta -------------------------------------------

    def _has_body(self) -> bool:
        """True quando há corpo na requisição (Content-Length > 0)."""
        try:
            return int(self.headers.get("Content-Length") or 0) > 0
        except ValueError:
            return False

    def _read_json(self, max_bytes: Optional[int] = None) -> dict[str, Any]:
        """ Lê o corpo JSON. `max_bytes` sobrepõe o limite global (413 acima)."""
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        limite = max_bytes if max_bytes is not None else self.api.config.max_body_bytes
        if length > limite:
            raise APIError(413, "body_too_large")
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise APIError(400, f"json_invalido: {exc}") from exc
        if not isinstance(data, dict):
            raise APIError(400, "esperado objeto JSON")
        return data

    def _json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(
            payload, ensure_ascii=False, indent=2
        ).encode("utf-8")
        self.send_response(status)
        self._send_cors()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        # Cookies enfileirados pelo handler (ex.: od_sessao do portário).
        for _cookie in getattr(self, "_cookies", []):
            self.send_header("Set-Cookie", _cookie)
        self.end_headers()
        self.wfile.write(body)

    def _html(self, status: int, body: str) -> None:
        encoded = body.encode("utf-8")
        self.send_response(status)
        self._send_cors()
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        # Páginas embutidas EVOLUEM junto com o servidor (o JS do /chat é
        # parte do contrato da API). Sem no-store o navegador pode rodar
        # uma versão antiga do script do cache e o site parece "não atualizar"
        # ao trocar de usuário ou depois de um deploy.
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(encoded)

    def _text(self, status: int, body: str) -> None:
        encoded = body.encode("utf-8")
        self.send_response(status)
        self._send_cors()
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def _serve_audio(self, target: Path) -> None:
        """Serve um arquivo de áudio com Range (pré-escuta da quarentena).

        Mesma lógica do `_serve_site_file`, sem `Content-Disposition`: aqui
        o navegador TOCA o arquivo, não baixa. `no-store` porque a faixa
        pode sair da quarentena entre uma escuta e outra — cache enganaria.
        """
        ctype = mimetypes.guess_type(target.name)[0] or "audio/mpeg"
        size = target.stat().st_size
        start, end, status = 0, size - 1, 200
        range_header = self.headers.get("Range")
        if range_header:
            match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header.strip())
            if match and (match.group(1) or match.group(2)):
                raw_start, raw_end = match.group(1), match.group(2)
                if raw_start == "":           # sufixo: bytes=-N
                    start = max(0, size - int(raw_end))
                else:
                    start = int(raw_start)
                    end = int(raw_end) if raw_end else size - 1
                if start >= size or start > end:
                    self.send_response(416)
                    self._send_cors()
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                end = min(end, size - 1)
                status = 206
        length = end - start + 1
        self.send_response(status)
        self._send_cors()
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(length))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-store")
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        with target.open("rb") as fh:
            fh.seek(start)
            remaining = length
            while remaining > 0:
                chunk = fh.read(min(256 * 1024, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)

    def _raw(self, status: int, body: bytes, content_type: str,
             cache: str = "no-store") -> None:
        """Resposta binária bruta (foto da peça e afins)."""
        self.send_response(status)
        self._send_cors()
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.end_headers()
        self.wfile.write(body)

    def _send_cors(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header(
            "Access-Control-Allow-Headers", "Content-Type, X-API-Key"
        )
        self.send_header(
            "Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS"
        )

    def log_message(self, fmt: str, *args: Any) -> None:
        # Log padrão do http.server redirecionado ao NICKY em nível debug
        # (o acesso real é auditado no dispatch), mantendo o console limpo.
        try:
            log.debug(fmt % args if args else fmt)
        except (TypeError, ValueError):  # pragma: no cover — formato inesperado
            log.debug(str(fmt))

    # ------------------------------------------------------------------
    # Endpoints
    # ------------------------------------------------------------------

    # -- Info/health (sem auth, como no legado) ---------------------------

    def info(self) -> None:
        # Navegadores (Accept: text/html) vão direto para /site — assim
        # nicky.theworkpc.com mostra a landing page sem o /site. APIs e
        # curl continuam recebendo o JSON normalmente.
        accept = self.headers.get("Accept", "")
        if "text/html" in accept and "application/json" not in accept:
            self.send_response(302)
            self._send_cors()
            self.send_header("Location", "/site")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        self._json(
            200,
            {
                "name": API_NAME,
                "signature": __signature__,
                "version": OD_VERSION,
                "endpoints": len(ROUTES),
                "orchestrator": self.api.orchestrator is not None,
                "uptime_s": int(time.time() - self.api.started_at),
            },
        )

    def health(self) -> None:
        monitor = self.api.config.health
        if monitor is not None:
            # Fase 7.3: /health responde o agregado do HealthMonitor.
            # Cache curto (8s): health() roda os checks AO VIVO (9 probes
            # docker incluídos) e os chips do herói/site chamam /health
            # em toda abertura de página — sem cache, cada F5 do dono
            # dispara 22 probes e cada chamada gastava o orçamento do
            # limiter. Rajadas compartilham a mesma rodada de probes e
            # o agregado nunca fica com mais de 8s de idade.
            agora = time.monotonic()
            cache = getattr(self.api, "_health_cache", None)
            if cache and agora - cache[0] < 8.0:
                result = dict(cache[1])
            else:
                import asyncio

                try:
                    result = asyncio.run(monitor.health())
                except RuntimeError:  # pragma: no cover — loop ativo
                    result = {
                        "ok": False,
                        "status": "down",
                        "checks": {},
                        "detail": "health indisponível em contexto async",
                    }
                self.api._health_cache = (agora, result)
            result["uptime_s"] = int(time.time() - self.api.started_at)
            # Task Queue (14/11): números da fila no agregado. Fica FORA do
            # cache de 8s de propósito — é só leitura de memória + contagem
            # de arquivos, e o dono quer ver o avanço da fila sem esperar.
            tq = getattr(self.api.config, "task_queue", None)
            if tq is not None:
                try:
                    result["task_queue"] = tq.snapshot()
                except Exception as exc:  # fila quebrada não derruba o /health
                    result["task_queue"] = {
                        "enabled": True,
                        "error": type(exc).__name__,
                    }
            else:
                result.setdefault("task_queue", {"enabled": False})
            # Atualizador de SO (26/11): bloco estruturado para o painel/app.
            # Fica FORA do cache de 8s como a fila — e a sondagem de pacotes
            # tem cache próprio de 30 min dentro de resumo_health().
            result["os_updater"] = _bloco_os_updater()
            self._json(200, result)
            return
        orch = self.api.orchestrator
        llms = self._provider_names()
        ok = orch is not None
        corpo = {
            "ok": ok,
            "status": "up" if ok else "degraded",
            "orchestrator": ok,
            "llms": llms,
            "uptime_s": int(time.time() - self.api.started_at),
        }
        tq = getattr(self.api.config, "task_queue", None)
        corpo["task_queue"] = (
            tq.snapshot() if tq is not None else {"enabled": False}
        )
        corpo["os_updater"] = _bloco_os_updater()
        self._json(200, corpo)

    def profiles(self) -> None:
        items = []
        for name in self.api.config.profiles:
            items.append(
                {
                    "name": name,
                    "display_name": _profile_display_name(name),
                    "default": name == DEFAULT_PROFILE,
                }
            )
        self._json(200, {"ok": True, "profiles": items})

    def profile_detail(self, name: str) -> None:
        decoded = unquote(name)
        valid = decoded in self.api.config.profiles
        self._json(
            200,
            {
                "ok": valid,
                "name": decoded,
                "available": valid,
                "default": decoded == DEFAULT_PROFILE,
                "options": list(self.api.config.profiles),
            },
        )

    def presence_today(self) -> None:
        self._json(
            200,
            {
                "ok": False,
                "message": "Monitor de presença não conectado — capacidade "
                           "da Fase 6.2 (Presence Monitor).",
                "detections": [],
            },
        )

    def dashboard_html(self) -> None:
        """Painel do USUÁRIO logado: uso da própria conta, histórico e conta
        (troca de senha / API key). Shell aberto; dados só via credencial —
        sem login o navegador é redirecionado para /chat."""
        self._html(200, _com_tema(_DASHBOARD_PAGE_HTML))

    def admin_html(self) -> None:
        """Painel do DONO (papel admin): ÍNDICE das seções do admin.

        30/12/2026 (ordem do dono: *"quero a pagina admin. divida as secoes
        em paginas"*): /admin mostra herói + KPIs + menu das 18 seções;
        cada seção vive em /admin/secao/<slug> (admin_secao_html). As seções
        continuam todas no DOM (ocultas com `hidden`) porque o JS único
        liga os ids de todas — a URL escolhe qual aparece. O gate de dados
        é o _require_admin nos handlers /admin/users* — aqui é só o shell;
        sem papel admin a própria página se desliga."""
        pagina = _admin_pagina_html(None)
        if pagina is None:  # pragma: no cover — fallback: HTML de antes
            pagina = _ADMIN_PAGE_HTML.replace(
                "__SESSAO_CLIS_OPCOES__", _opcoes_sessao_html()
            )
        self._html(200, _com_tema(pagina))

    def admin_secao_html(self, secao: str) -> None:
        """GET /admin/secao/<secao> — uma seção da página admin por vez (30/12).

        Slug desconhecido → 404 com link de volta ao índice (nunca 500).
        """
        pagina = _admin_pagina_html(secao)
        if pagina is None:
            self._html(404, (
                '<!doctype html><html lang="pt-BR"><head>'
                '<meta charset="utf-8"><title>OmegaDrakon — Admin</title>'
                '<link rel="stylesheet" href="/site/od.css"></head>'
                '<body><main class="wrap"><h1>Seção não encontrada</h1>'
                '<p><a href="/admin">Voltar ao Admin</a></p>'
                '</main></body></html>'
            ))
            return
        self._html(200, _com_tema(pagina))

    def chat_html(self) -> None:
        """Chat funcional: shell aberto + chave pedida UMA vez no navegador
        (sessionStorage) e usada nas chamadas a POST /message."""
        self._html(200, _com_tema(_CHAT_PAGE_HTML))

    def site_index(self) -> None:
        """Landing do site (index.html) em GET /site e /site/."""
        self._serve_site_file("index.html")

    def app_version(self) -> None:
        """GET /app/version — versão do APK publicada em site/ (sem auth).

        Contrato para a AUTO-ATUALIZAÇÃO do app (v1.7.0):
          {"ok": true, "version": "1.7.0", "version_code": 17,
           "apk": "/site/OmegaDrakon.apk", "size": 52723923,
           "sha256": "..."}

        O app compara `version_code` com o seu (o do pubspec via
        package_info) e baixa /site/OmegaDrakon.apk quando o do servidor é
        maior — sem o usuário precisar entrar no site. `sha256` permite ao
        app conferir o download antes de instalar.

        Metadados do APK são lidos de forma LAZY: o hash de um binário de
        ~50 MB não deve pesar na memória nem na CPU de quem só checa se há
        atualização (o endpoint é público e o app o sonda a cada aberto).
        """
        base = Path(self.api.config.site_dir or DEFAULT_SITE_DIR).resolve()
        apk = base / "OmegaDrakon.apk"
        payload: dict[str, Any] = {
            "ok": True,
            "version": OD_VERSION,
            "version_code": _APP_VERSION_CODE,
            "apk": "/site/OmegaDrakon.apk",
        }
        metadados = _metadados_apk(apk)
        if metadados is not None:
            payload["size"], payload["sha256"] = metadados
        self._json(200, payload)

    def api_ping(self) -> None:
        """GET /api/ping — sonda pública barata (ordem do dono, 21/11).

        Não toca banco nem inventário: responde só o essencial para um
        monitor externo saber que o processo está de pé. O /health continua
        sendo o agregado dos 32 checks (é mais caro de propósito).
        """
        self._json(200, {
            "status": "ok",
            "sistema": "Omega Drakon",
            "versao": "1.0",
        })

    def api_public_inventario(self) -> None:
        """GET /api/public/inventario — inventário SEM dado sensível.

        Ordem do dono (21/11, txt.txt): público, porém só nome, local,
        categoria e quantidade. Série, preço, notas, fabricante, garantia
        e ids ficam fora por construção em HomeboxClient.publico().
        Homebox fora do ar → 503 honesto, nunca 500 nem lista inventada.
        """
        from integrations.homebox import HomeboxError, client_padrao

        try:
            dados = client_padrao().publico()
        except HomeboxError as exc:
            self._json(503, {"ok": False, "error": exc.codigo,
                             "message": exc.mensagem})
            return
        except Exception as exc:              # pragma: no cover — transporte
            self._json(503, {"ok": False, "error": "homebox_indisponivel",
                             "message": str(exc)[:200]})
            return
        self._json(200, {"ok": True, **dados})

    def api_radio_agora(self) -> None:
        """GET /api/radio/agora — "Tocando agora" da rádio (Item 1, público).

        Une três fontes em um JSON barato (integrations/radio_agora):
        nowplaying do AzuraCast (o que toca/ouve), curiosidade lida do
        acervo.db (Item 4, modo leitura) e as últimas 5 do tocadas.txt
        que o webhook alimenta a cada troca de música. Sem credencial —
        é a própria página site/radio.html quem chama a cada 15 s; o
        áudio nunca passa por aqui, só metadados.
        """
        from integrations.radio_agora import montar_agora

        try:
            payload = montar_agora()
        except Exception as exc:              # pragma: no cover — fonte fora
            self._json(503, {"ok": False, "error": str(exc)})
            return
        self._json(200, payload)

    # -- Rádio: área do ouvinte LOGADO (ordem do dono, 04/11) -------------- -
    def _sessao_do_ouvinte(self) -> bool:
        """True com sessão válida de QUALQUER conta; não escreve resposta.

        Mesma régua do _portal_admin, sem exigir papel: o ouvinte comum tem
        a área dele (a página é pública de conteúdo, privada de recursos).
        Cookie od_sessao é a via do navegador; Bearer e X-API-Key atendem
        app e testes. Sem credencial nenhuma → False (quem chama decide:
        302 para a página, 401 para a API).
        """
        store = self.api._user_store
        if store is None:
            return False
        token = ""
        auth_header = self.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:].strip()
        if not token:
            # Qualquer od_sessao válido serve (o navegador pode mandar
            # mais de um após trocas de Path/instância).
            for parte in self.headers.get("Cookie", "").split(";"):
                chave, _sep, valor = parte.partition("=")
                if chave.strip() != "od_sessao" or not valor.strip():
                    continue
                if store.validate_session(valor.strip()) is not None:
                    token = valor.strip()
                    break
        if token:
            user = store.validate_session(token)
            if user is not None:
                self._current_user = user
                self._auth_via = "session"
                return True
        provided = self.headers.get("X-API-Key", "")
        if provided:
            user = store.login_with_api_key(provided)
            if user is not None:
                self._current_user = user
                self._auth_via = "api_key"
                return True
        return False

    def _nome_do_ouvinte(self) -> str:
        """Username da sessão atual (string vazia se não houver)."""
        user = self._current_user
        if isinstance(user, dict):
            return str(user.get("username") or "").strip()
        return str(getattr(user, "username", "") or "").strip()

    def radio_pro_page(self) -> None:
        """GET /radio-pro — área do ouvinte logado (letra + pedido).

        O gate é AQUI, no servidor: anônimo não recebe o HTML (nada de
        esconder por CSS). Sem sessão → /chat?next=/radio-pro, o formulário
        de entrada de verdade do site; quem já está logado vê a página.
        """
        if not self._sessao_do_ouvinte():
            self.send_response(302)
            self.send_header("Location", "/chat?next=/radio-pro")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        self._serve_site_file("radio-pro.html")

    def radio_curadoria_page(self) -> None:
        """GET /radio-curadoria — curadoria do acervo em página própria.

        Ordem do dono (16/12): *"a curadoria do acervo deve ficar em uma
        pagina separada acessível pelo menu adm"* — os cards (curadoria +
        quarentena) saíram de /radio-pro, que voltou a ser só a área do
        ouvinte, e moram agora em site_admin/radio-curadoria.html (página
        interna do dono, como as do Google: não é alcançável por
        /site/{file}).

        Gate aqui, no servidor — nada de esconder por CSS:
          * sem sessão → 302 /chat?next=/radio-curadoria (login de
            verdade; o ?next devolve o dono à ferramenta);
          * logado SEM papel admin → 302 /radio-pro (a área dele, sem
            loop de login);
          * admin → o HTML.
        """
        if not self._sessao_do_ouvinte():
            self.send_response(302)
            self.send_header("Location", "/chat?next=/radio-curadoria")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self._role() != "admin":
            self.send_response(302)
            self.send_header("Location", "/radio-pro")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        self._serve_site_file("radio-curadoria.html", DEFAULT_SITE_ADMIN_DIR)

    def _legado_admin_gate(self, rota: str = "/legado") -> bool:
        """Gate das páginas administrativas do dono (Legado 16/12, ordem
        do dono: *"legado é administrativo e não público"*; Marketplace
        16/12, *"se marketplace é admin, esta no local errado, transfira
        para a cessão admin"*): página interna, como as do Google.

        False quando já respondeu:
          * sem sessão → 302 /chat?next=<rota> (login de verdade; o
            ?next devolve o dono à página);
          * logado SEM papel admin → 302 /site (a casa pública, sem loop);
          * admin → segue.
        """
        if not self._sessao_do_ouvinte():
            self.send_response(302)
            self.send_header("Location", "/chat?next=" + rota)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return False
        if self._role() != "admin":
            self.send_response(302)
            self.send_header("Location", "/site")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return False
        return True

    def _dono_gate(self, rota: str = "/legado") -> bool:
        """Gate das páginas do DONO (Legado e documentos MD, 29/12).

        Mais estreito que o `_legado_admin_gate`: a página Legado expõe
        caminhos do sistema, então só a conta do dono abre — e NÃO qualquer
        papel `admin` (que o `_role()` também devolve para chamadas sem
        conta, como a chave de operador). Usa só `OD_OWNER_USERNAME`.

        False quando já respondeu:
          * sem sessão → 302 /chat?next=<rota> (login de verdade);
          * conta diferente do dono → 302 /site;
          * a conta do dono → segue.
        """
        if not self._sessao_do_ouvinte():
            self.send_response(302)
            self.send_header("Location", "/chat?next=" + rota)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return False
        if not self._is_owner_username(self._nome_do_ouvinte()):
            self.send_response(302)
            self.send_header("Location", "/site")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return False
        return True

    def legado_page(self) -> None:
        """GET /legado — Legado (só o dono) em site_admin/legado.html."""
        if not self._dono_gate("/legado"):
            return
        self._serve_site_file("legado.html", DEFAULT_SITE_ADMIN_DIR)

    def legado_md(self) -> None:
        """GET /legado/consolidado.md — versão Markdown do Legado (dono)."""
        if not self._dono_gate("/legado"):
            return
        self._serve_site_file("legado_consolidado.md", DEFAULT_SITE_ADMIN_DIR)

    def legado_docs_index(self) -> None:
        """GET /legado/docs — índice dos documentos .md do projeto (dono)."""
        if not self._dono_gate("/legado/docs"):
            return
        from integrations.api.md_docs import listar_markdowns, pagina_indice

        itens = listar_markdowns(REPO_ROOT)
        self._html(200, pagina_indice(itens))

    def legado_md_page(self, file: str) -> None:
        """GET /legado/md/{file} — um .md do projeto renderizado (dono).

        `file` é o caminho relativo à raiz do projeto (ex.:
        docs/CHANGELOG.md); só pastas da allowlist (md_docs.MD_DIRS),
        resolve() + is_relative_to() contra path traversal.
        """
        rota = urlsplit(self.path).path or "/legado/docs"
        if not self._dono_gate(rota):
            return
        from integrations.api.md_docs import documento_html, resolver_markdown

        rel = unquote(file).strip().replace("\\", "/")
        try:
            alvo = resolver_markdown(REPO_ROOT, rel)
        except (ValueError, FileNotFoundError):
            raise APIError(404, "not_found")
        rel_real = alvo.relative_to(REPO_ROOT.resolve()).as_posix()
        self._html(200, documento_html(alvo, rel_real))

    def marketplace_page(self) -> None:
        """GET /marketplace — Marketplace (administrativo) em
        site_admin/marketplace.html.

        Ordem do dono (16/12): *"se marketplace é admin, esta no local
        errado, transfira para a cessão admin"*. A página usa as rotas
        /admin/marketplace/* (exigem admin), então vive em site_admin/ e
        o gate é o mesmo do Legado: sem sessão → login; conta comum →
        /site; admin → o HTML."""
        if not self._legado_admin_gate("/marketplace"):
            return
        self._serve_site_file("marketplace.html", DEFAULT_SITE_ADMIN_DIR)

    def api_radio_pro_dados(self) -> None:
        """GET /api/radio/pro/dados — o que a área do ouvinte mostra.

        Só com sessão: tocando agora (radio_agora), letra do acervo/serviço
        público, catálogo do acervo.db (busca ?q=) e os MEUS pedidos.
        Letra indisponível não é erro: a página mostra o aviso e o resto.
        """
        if not self._sessao_do_ouvinte():
            self._json(401, {"ok": False, "error": "login_necessario",
                             "entrar": "/chat?next=/radio-pro"})
            return
        from integrations.radio_agora import montar_agora
        from integrations.radio_pro import (
            catalogo_musicas, letra_da_musica, meus_pedidos,
        )

        query = parse_qs(urlsplit(self.path).query)
        termo = (query.get("q") or [""])[0].strip()[:80]
        try:
            agora = montar_agora()
        except Exception:                     # fonte fora não derruba a tela
            agora = {"ok": False, "tocando": None, "proxima": None,
                     "ultimas": [], "ouvintes": 0}
        tocando = (agora or {}).get("tocando") or {}
        letra = letra_da_musica(str(tocando.get("artista") or ""),
                                str(tocando.get("titulo") or ""))
        usuario = self._nome_do_ouvinte()
        self._json(200, {
            "ok": True,
            "usuario": usuario,
            "agora": agora,
            "letra": letra,
            "catalogo": catalogo_musicas(termo),
            "pedidos": meus_pedidos(usuario),
        })

    def api_radio_pro_traducao(self) -> None:
        """GET /api/radio/pro/traducao — a lista paralela da letra do ar.

        Só com sessão do ouvinte, como o /dados. A letra original continua
        vindo de `letra_da_musica()`; a tradução é da cadeia de LLM do OD
        (`radio_traducao.montar_traducao`) e fica em cache de arquivo — a
        página sonda de 15 s em 15 s e não pode chamar o modelo toda vez.
        Sem letra não há tradução: o motivo volta e a página mantém só a
        coluna original.
        """
        if not self._sessao_do_ouvinte():
            self._json(401, {"ok": False, "error": "login_necessario",
                             "entrar": "/chat?next=/radio-pro"})
            return
        from integrations.radio_agora import montar_agora
        from integrations.radio_pro import letra_da_musica
        from integrations.radio_traducao import montar_traducao

        try:
            agora = montar_agora()
        except Exception:                     # fonte fora não derruba a tela
            agora = {}
        tocando = (agora or {}).get("tocando") or {}
        artista = str(tocando.get("artista") or "")
        titulo = str(tocando.get("titulo") or "")
        letra = letra_da_musica(artista, titulo)
        if not letra.get("ok"):
            self._json(200, {
                "ok": True,
                "artista": artista,
                "titulo": titulo,
                "traducao": {"ok": False,
                             "motivo": letra.get("motivo") or "sem_letra"},
            })
            return
        traducao = montar_traducao(artista, titulo, letra.get("letra") or "")
        self._json(200, {
            "ok": True,
            "artista": artista,
            "titulo": titulo,
            "traducao": traducao,
        })

    def api_radio_pro_pedido(self) -> None:
        """POST /api/radio/pro/pedido — pedido do ouvinte logado.

        Body: {"caminho": str do catálogo, "recado": str opcional} OU
        {"link": str do YouTube, "recado": str opcional} (ordem do dono,
        02/11 — item 1). O caminho só vale se existe no acervo; o link
        nasce 'baixando' e o worker integrations/radio_link.py baixa/
        classifica no pipeline oficial, fora da thread do HTTP. O pedido
        do catálogo entra na fila REAL do AzuraCast (decisão do dono,
        04/11: "com fila") e o dono é avisado no Telegram com o desfecho
        — sem chave da API ele fica 'pendente' e a página avisa, sem
        sumir. Pedido por link avisa o dono já na criação (link + conta,
        a caderneta de infração) e de novo no desfecho.
        """
        if not self._sessao_do_ouvinte():
            self._json(401, {"ok": False, "error": "login_necessario",
                             "entrar": "/chat?next=/radio-pro"})
            return
        from integrations import radio_link
        from integrations.radio_pro import (
            atualizar_pedido, criar_pedido, criar_pedido_link,
            lancar_pedido_na_fila, meus_pedidos,
        )

        data = self._read_json()
        usuario = self._nome_do_ouvinte()
        link = str(data.get("link") or "").strip()
        try:
            if link:
                pedido = criar_pedido_link(
                    usuario, link, str(data.get("recado") or ""))
            else:
                pedido = criar_pedido(
                    usuario,
                    str(data.get("caminho") or ""),
                    str(data.get("recado") or ""),
                )
        except ValueError as exc:
            motivo = str(exc)
            status = {"login_obrigatorio": 401,
                      "musica_desconhecida": 400,
                      "link_invalido": 400,
                      "recado_longo": 400,
                      "musica_repetida": 409,
                      "limite_tempo": 429}.get(motivo, 400)
            self._json(status, {"ok": False, "error": motivo})
            return

        notify = self.api.config.chat_notify
        if link:
            # Aviso NA CRIAÇÃO (ordem do dono): o dono vê o link e a
            # conta do ouvinte ANTES de a música tocar — dá tempo de
            # tirar da lista se for inconveniente.
            if notify is not None:
                try:
                    texto = (f"🎧 Pedido por LINK de @{pedido['usuario']}"
                             " (conta cadastrada para contato):"
                             f" {pedido['link']}")
                    if pedido.get("recado"):
                        texto += f" — recado: “{pedido['recado']}”"
                    texto += " → baixando e classificando; aviso no desfecho."
                    notify(texto)
                except Exception:         # aviso nunca derruba o pedido
                    pass
            try:
                radio_link.iniciar_processamento(int(pedido["id"]))
            except Exception as exc:      # sem worker o pedido não sairia
                log.warn("worker do pedido por link não subiu",
                         error=type(exc).__name__)
                pedido = atualizar_pedido(
                    int(pedido["id"]), status="rejeitada",
                    motivo="falha_agendamento") or pedido
                if notify is not None:
                    try:
                        notify(f"⚠️ Pedido por link de @{pedido['usuario']}"
                               " não pôde ser agendado (falha_agendamento).")
                    except Exception:
                        pass
            self._json(201, {"ok": True, "pedido": pedido,
                             "baixando":
                                 pedido.get("status") == "baixando",
                             "fila": None,
                             "motivo": pedido.get("motivo") or "",
                             "pedidos": meus_pedidos(usuario)})
            return

        pedido = lancar_pedido_na_fila(pedido)
        if notify is not None:
            try:
                texto = (f"🎵 Pedido de @{pedido['usuario']}: "
                         f"{pedido['artista']} - {pedido['titulo']}")
                if pedido["recado"]:
                    texto += f" — recado: “{pedido['recado']}”"
                texto += (" → na fila da rádio ✓" if pedido.get("fila")
                          else f" → pendente ({pedido.get('motivo')})")
                notify(texto)
            except Exception:                 # aviso nunca derruba o pedido
                pass
        self._json(201, {"ok": True, "pedido": pedido,
                         "fila": pedido.get("fila"),
                         "motivo": pedido.get("motivo"),
                         "pedidos": meus_pedidos(usuario)})

    def api_radio_cantores(self) -> None:
        """GET /api/radio/cantores — a lista de cantores indesejados (admin).

        Devolve os nomes cadastrados, o arquivo cru (o dono edita à mão) e
        quantas faixas estão marcadas para sair depois de tocar. Regra do
        dono (05/11): pedida uma música de artista da lista, ela toca uma
        vez para quem pediu e é apagada.
        """
        self._require_admin()
        from integrations import radio_cantores

        self._json(200, {
            "ok": True,
            "cantores": radio_cantores.listar(),
            "arquivo": str(radio_cantores.LISTA),
            "conteudo": radio_cantores.linhas_do_arquivo(),
            "apagar_depois": radio_cantores.pendentes(),
        })

    def api_radio_cantores_add(self) -> None:
        """POST /api/radio/cantores — inclui um cantor (admin).

        Body: {"nome": "Annita"}. Idempotente: 200 com `novo=false`
        quando já estava na lista.
        """
        self._require_admin()
        from integrations import radio_cantores

        nome = str((self._read_json() or {}).get("nome") or "").strip()
        if not nome:
            self._json(400, {"ok": False, "error": "nome_obrigatorio"})
            return
        novo = radio_cantores.adicionar(nome)
        self._json(200, {"ok": True, "novo": novo,
                         "cantores": radio_cantores.listar()})

    def api_radio_cantores_remove(self) -> None:
        """DELETE /api/radio/cantores — tira um cantor da lista (admin).

        Body: {"nome": "Annita"}. 404 quando não estava na lista.
        """
        self._require_admin()
        from integrations import radio_cantores

        nome = str((self._read_json() or {}).get("nome") or "").strip()
        if not nome:
            self._json(400, {"ok": False, "error": "nome_obrigatorio"})
            return
        if not radio_cantores.remover(nome):
            self._json(404, {"ok": False, "error": "nao_estava_na_lista"})
            return
        self._json(200, {"ok": True, "cantores": radio_cantores.listar()})

    # -- Rádio: curadoria do acervo (pedidos 2 e 3 do txt.txt, 17/11) ------
    def _exige_admin_do_acervo(self) -> bool:
        """Gate das rotas de curadoria; False quando já respondeu o erro.

        Três portas, na ordem:
          1. sessão do navegador (cookie `od_sessao`) ou Bearer do app —
             `_sessao_do_ouvinte`, que também aceita a chave de CONTA;
          2. `X-API-Key` do SERVIDOR (`OD_API_KEY`) — `_check_api_key`, a
             mesma porta do resto da API (o painel usa essa);
          3. servidor sem chave e sem contas (sandbox/dev), como o `_role()`.
        Em todas, o papel exigido é `admin`: conta comum leva 403 e quem não
        tem credencial nenhuma leva 401 (escrito pelo `_check_api_key`).
        """
        if self._sessao_do_ouvinte() or self._check_api_key():
            if self._role() != "admin":
                self._json(403, {"ok": False, "error": "acesso_negado"})
                return False
            return True
        return False

    def _par_artista_titulo(
            self, corpo: Optional[dict[str, Any]] = None) -> tuple[str, str]:
        """(artista, titulo) do corpo JSON, aparados e limitados.

        Aceita o corpo já lido (`corpo=`) — ler o stream duas vezes trava a
        requisição até o timeout.
        """
        corpo = (self._read_json() or {}) if corpo is None else corpo
        return (str(corpo.get("artista") or "").strip()[:80],
                str(corpo.get("titulo") or "").strip()[:120])

    def _listas_de_curadoria(self) -> dict[str, Any]:
        """As três listas da curadoria, no formato que a UI repinta."""
        from integrations import radio_cantores

        return {
            "cantores": radio_cantores.listar(),
            "bloqueadas": radio_cantores.listar_musicas_bloqueadas(),
            "excecoes": radio_cantores.listar_excecoes(),
            "decisoes": radio_cantores.pendentes(),
            "horas_decisao": radio_cantores.HORAS_DECISAO,
        }

    def api_radio_musicas(self) -> None:
        """GET /api/radio/musicas?q= — acervo + listas de curadoria (dono).

        Cada faixa vem com `bloqueada` (a música específica está na lista
        negra) e `artista_bloqueado` (o cantor está na lista de indesejados),
        para a UI mostrar por que aquela faixa sairia do ar. As listas
        acompanham para a tela pintar tudo numa chamada só.
        """
        if not self._exige_admin_do_acervo():
            return
        from integrations import radio_cantores
        from integrations.radio_pro import catalogo_musicas

        query = parse_qs(urlsplit(self.path).query)
        termo = (query.get("q") or [""])[0].strip()[:80]
        try:
            limite = int((query.get("limite") or ["200"])[0])
        except (TypeError, ValueError):
            limite = 200
        musicas = catalogo_musicas(termo, limite)
        for musica in musicas:
            musica["bloqueada"] = radio_cantores.musica_bloqueada(
                musica["artista"], musica["titulo"])
            musica["artista_bloqueado"] = bool(
                radio_cantores.indesejado(musica["artista"]))
        self._json(200, {"ok": True, "musicas": musicas,
                         **self._listas_de_curadoria()})

    def api_radio_musicas_excluir(self) -> None:
        """POST /api/radio/musicas/excluir — apaga a faixa do acervo (dono).

        Body: {"caminho": "acervo/Gospel/...", "bloquear": false}. O caminho
        é o MESMO do catálogo; por conveniência aceita também
        "Artista - Título". `bloquear` (padrão FALSE — ordem de 17/11:
        "posso apagar simplesmente por achar uma versão melhor") só grava em
        data/musicas_bloqueadas.txt quando pedido explicitamente; apagar NÃO
        bloqueia, a faixa pode voltar num pedido futuro.
        """
        if not self._exige_admin_do_acervo():
            return
        from integrations import radio_cantores

        corpo = self._read_json() or {}
        identificador = str(corpo.get("caminho")
                            or corpo.get("identificador") or "").strip()
        if not identificador:
            self._json(400, {"ok": False, "error": "caminho_obrigatorio"})
            return
        bloquear = corpo.get("bloquear", False)
        resultado = radio_cantores.excluir_musica_do_acervo(
            identificador, bloquear=bool(bloquear))
        if not resultado.get("ok"):
            motivo = str(resultado.get("motivo") or "falha")
            status = {"musica_nao_encontrada": 404,
                      "banco_acervo_inexistente": 503}.get(motivo, 400)
            self._json(status, resultado)
            return
        self._json(200, {**resultado, **self._listas_de_curadoria()})

    def api_radio_musicas_curiosidade(self) -> None:
        """POST /api/radio/musicas/curiosidade — reescreve ou apaga (dono).

        Body: {"caminho": "acervo/...", "texto": "..."}. `texto` preenchido
        reescreve; `texto` vazio é ORDEM de apagar e o sistema gera outra
        (ordem do dono, 29/11: "se apagar, o sistema gera outra"). Grava a
        tag TIT3 e a coluna `curiosidade` do acervo.db no mesmo passo. A
        geração roda no venv do acervo e pode levar até ~1 min.
        """
        if not self._exige_admin_do_acervo():
            return
        from integrations import radio_cantores

        corpo = self._read_json() or {}
        identificador = str(corpo.get("caminho")
                            or corpo.get("identificador") or "").strip()
        if not identificador:
            self._json(400, {"ok": False, "error": "caminho_obrigatorio"})
            return
        if "texto" not in corpo:
            self._json(400, {"ok": False, "error": "texto_obrigatorio"})
            return
        texto = str(corpo.get("texto") or "")
        if texto.strip():
            resultado = radio_cantores.definir_curiosidade(identificador, texto)
        else:
            resultado = radio_cantores.apagar_curiosidade(identificador)
        if not resultado.get("ok"):
            motivo = str(resultado.get("motivo") or "falha")
            status = {"musica_nao_encontrada": 404,
                      "banco_acervo_inexistente": 503,
                      "falha_tag": 503}.get(motivo, 400)
            self._json(status, resultado)
            return
        self._json(200, resultado)

    def api_radio_musicas_bloqueadas_add(self) -> None:
        """POST /api/radio/musicas/bloqueadas — bloqueia uma faixa (dono).

        Body: {"artista": ..., "titulo": ...}. Idempotente (`novo=false`).
        """
        if not self._exige_admin_do_acervo():
            return
        from integrations import radio_cantores

        artista, titulo = self._par_artista_titulo()
        if not artista or not titulo:
            self._json(400, {"ok": False,
                             "error": "artista_e_titulo_obrigatorios"})
            return
        novo = radio_cantores.adicionar_musica_bloqueada(artista, titulo)
        self._json(200, {"ok": True, "novo": novo,
                         **self._listas_de_curadoria()})

    def api_radio_musicas_bloqueadas_remove(self) -> None:
        """DELETE /api/radio/musicas/bloqueadas — libera a faixa (dono)."""
        if not self._exige_admin_do_acervo():
            return
        from integrations import radio_cantores

        artista, titulo = self._par_artista_titulo()
        if not artista or not titulo:
            self._json(400, {"ok": False,
                             "error": "artista_e_titulo_obrigatorios"})
            return
        if not radio_cantores.remover_musica_bloqueada(artista, titulo):
            self._json(404, {"ok": False, "error": "nao_estava_na_lista"})
            return
        self._json(200, {"ok": True, **self._listas_de_curadoria()})

    def api_radio_musicas_excecoes_add(self) -> None:
        """POST /api/radio/musicas/excecoes — libera faixa de cantor
        bloqueado (dono). Body: {"artista": ..., "titulo": ...}.

        É o inverso do bloqueio: o cantor continua na lista de indesejados,
        mas ESTA música não é apagada depois de tocar.
        """
        if not self._exige_admin_do_acervo():
            return
        from integrations import radio_cantores

        artista, titulo = self._par_artista_titulo()
        if not artista or not titulo:
            self._json(400, {"ok": False,
                             "error": "artista_e_titulo_obrigatorios"})
            return
        novo = radio_cantores.adicionar_excecao(artista, titulo)
        self._json(200, {"ok": True, "novo": novo,
                         **self._listas_de_curadoria()})

    def api_radio_musicas_excecoes_remove(self) -> None:
        """DELETE /api/radio/musicas/excecoes — tira a exceção (dono)."""
        if not self._exige_admin_do_acervo():
            return
        from integrations import radio_cantores

        artista, titulo = self._par_artista_titulo()
        if not artista or not titulo:
            self._json(400, {"ok": False,
                             "error": "artista_e_titulo_obrigatorios"})
            return
        if not radio_cantores.remover_excecao(artista, titulo):
            self._json(404, {"ok": False, "error": "nao_estava_na_lista"})
            return
        self._json(200, {"ok": True, **self._listas_de_curadoria()})

    def api_radio_musicas_decisao(self) -> None:
        """POST /api/radio/musicas/decisao — a decisão de 24 h (dono).

        Body: {"artista": ..., "titulo": ..., "permitir": true|false}.
        `permitir=true` mantém a faixa no acervo e grava o par nas exceções;
        `false` apaga na hora (disco + banco + sync), sem esperar o prazo.
        Sem corpo `permitir`, 400 — decisão implícita não existe.
        """
        if not self._exige_admin_do_acervo():
            return
        from integrations import radio_cantores

        corpo = self._read_json() or {}
        artista, titulo = self._par_artista_titulo(corpo)
        if not artista or not titulo:
            self._json(400, {"ok": False,
                             "error": "artista_e_titulo_obrigatorios"})
            return
        permitir = corpo.get("permitir")
        if not isinstance(permitir, bool):
            self._json(400, {"ok": False, "error": "permitir_obrigatorio"})
            return
        resultado = radio_cantores.decidir(artista, titulo,
                                           permitir=permitir)
        if not resultado.get("ok"):
            status = (404 if resultado.get("motivo") == "nao_encontrado"
                      else 409)
            self._json(status, resultado)
            return
        self._json(200, {**resultado, **self._listas_de_curadoria()})

    def api_radio_quarentena(self) -> None:
        """GET /api/radio/quarentena — as faixas esperando decisão (dono).

        Ordem do dono (28/11): decidir ouvindo. Lista o que está em
        `revisar/` e `reprovadas/` com o motivo de cada uma (dedupe,
        duplicata exata, qualidade) para a página tocar antes do veredito.
        Aqui é só leitura: aprovar/mover/apagar continua sendo decisão dele.

        `?motivo=` (29/11) filtra por `duplicada`, `parecida`, `sem_original`
        ou `qualidade`; a resposta traz a contagem de todos os motivos para os
        chips da página e `total` da quarentena inteira. Motivo desconhecido
        responde 400 — filtro ignorado em silêncio mostraria lista errada.
        `?ordenar=tamanho` (29/11) põe as maiores primeiro para liberar disco;
        chave desconhecida também responde 400.
        """
        if not self._exige_admin_do_acervo():
            return
        from integrations import radio_quarentena

        from urllib.parse import parse_qs, urlsplit

        query = parse_qs(urlsplit(self.path).query)
        motivo = (query.get("motivo") or [""])[0]
        ordenar = (query.get("ordenar") or [""])[0]
        dados = radio_quarentena.listar_quarentena(motivo=motivo,
                                                   ordenar=ordenar)
        if not dados.get("ok"):
            self._json(400, dados)
            return
        dados["generos"] = radio_quarentena.generos_do_acervo()
        self._json(200, dados)

    def api_radio_quarentena_audio(self) -> None:
        """GET /api/radio/quarentena/audio?id=revisar/... — toca a faixa (dono).

        O caminho vem de `resolver_faixa`, que só aceita `revisar/` ou
        `reprovadas/` com extensão de áudio e nunca escapa da pasta
        (`resolve()` + `is_relative_to()`). Range é obrigatório na prática:
        o `<audio>` do navegador pede pedaços e recomeça do meio.
        """
        if not self._exige_admin_do_acervo():
            return
        from integrations import radio_quarentena

        query = parse_qs(urlsplit(self.path).query)
        identificador = (query.get("id") or [""])[0]
        alvo = radio_quarentena.resolver_faixa(identificador)
        if alvo is None:
            self._json(404, {"ok": False, "error": "faixa_nao_encontrada"})
            return
        try:
            self._serve_audio(alvo)
        except OSError:                   # sumiu entre o resolve e o open
            self._json(404, {"ok": False, "error": "faixa_nao_encontrada"})

    def api_radio_quarentena_editar(self) -> None:
        """POST /api/radio/quarentena/editar — corrige artista/título (dono).

        Body: {"id": "revisar/x.mp3", "artista": "...", "titulo": "..."} ou
        {"ids": [..], "artista": "..."} para corrigir o CANTOR de várias de
        uma vez (caso dos "Desconhecido", que são do Raul Seixas). Campo
        omitido mantém o atual. Renomeia o arquivo no padrão do pipeline e
        atualiza TPE1/TIT2 quando o arquivo é MP3 com mutagen disponível.
        """
        if not self._exige_admin_do_acervo():
            return
        from integrations import radio_quarentena

        corpo = self._read_json() or {}
        artista = str(corpo.get("artista") or "")
        titulo = str(corpo.get("titulo") or "")
        ids = corpo.get("ids")
        if not isinstance(ids, list):
            ids = [corpo.get("id") or ""]
        ids = [str(i) for i in ids if str(i).strip()][:200]
        if not ids:
            self._json(400, {"ok": False, "error": "id_obrigatorio"})
            return
        if not artista.strip() and not titulo.strip():
            self._json(400, {"ok": False, "error": "nada_a_corrigir"})
            return
        if len(ids) > 1 and not artista.strip():
            self._json(400, {"ok": False,
                             "error": "artista_obrigatorio_em_lote"})
            return
        resultados = [radio_quarentena.renomear_faixa(
            identificador, artista=artista, titulo=titulo)
            for identificador in ids]
        ok = sum(1 for r in resultados if r.get("ok"))
        self._json(200 if ok else 404, {
            "ok": bool(ok),
            "corrigidas": ok,
            "falhas": [r for r in resultados if not r.get("ok")],
            "resultados": resultados,
        })

    def api_radio_quarentena_apagar(self) -> None:
        """POST /api/radio/quarentena/apagar — apaga UMA faixa (dono).

        Body: {"id": "revisar/x.mp3", "confirmar": true}. Sem `confirmar`
        verdadeiro a rota recusa (400): apagar é irreversível e não pode
        acontecer por engano de um clique só.
        """
        if not self._exige_admin_do_acervo():
            return
        from integrations import radio_quarentena

        corpo = self._read_json() or {}
        if corpo.get("confirmar") is not True:
            self._json(400, {"ok": False, "error": "confirmacao_obrigatoria"})
            return
        resultado = radio_quarentena.apagar_faixa(str(corpo.get("id") or ""))
        if not resultado.get("ok"):
            self._json(404, resultado)
            return
        self._json(200, resultado)

    def api_radio_quarentena_acervo_audio(self) -> None:
        """GET /api/radio/quarentena/acervo-audio?caminho=acervo/... — (dono).

        Toca a versão que JÁ está no acervo, para o dono comparar antes de
        decidir. Só serve caminho registrado no `acervo.db` (além da trava de
        caminho) — nada de arquivo fora do acervo.
        """
        if not self._exige_admin_do_acervo():
            return
        from integrations import radio_quarentena

        query = parse_qs(urlsplit(self.path).query)
        caminho = (query.get("caminho") or [""])[0]
        alvo = radio_quarentena.caminho_do_acervo(caminho)
        if alvo is None:
            self._json(404, {"ok": False, "error": "faixa_nao_encontrada"})
            return
        try:
            self._serve_audio(alvo)
        except OSError:
            self._json(404, {"ok": False, "error": "faixa_nao_encontrada"})

    def api_radio_quarentena_aprovar(self) -> None:
        """POST /api/radio/quarentena/aprovar — a faixa entra no acervo (dono).

        Body: {"id": "revisar/x.mp3", "genero": "Rock"}. Move para
        `acervo/<gênero>/Artista - Título.mp3` e roda o sync do pipeline
        (banco + m3u + AzuraCast). Usa o nome ATUAL do arquivo: corrija com
        `editar` antes se estiver errado. Faixa sem artista é recusada.
        """
        if not self._exige_admin_do_acervo():
            return
        from integrations import radio_quarentena

        corpo = self._read_json() or {}
        resultado = radio_quarentena.aprovar_faixa(
            str(corpo.get("id") or ""), str(corpo.get("genero") or ""))
        if not resultado.get("ok"):
            status = {"ja_existe": 409,
                      "artista_obrigatorio": 400,
                      "titulo_obrigatorio": 400}.get(
                          str(resultado.get("motivo")), 404)
            self._json(status, resultado)
            return
        self._json(200, resultado)

    def api_radio_quarentena_aprovar_lote(self) -> None:
        """POST /api/radio/quarentena/aprovar-lote — várias faixas (dono).

        Body: {"ids": ["revisar/a.mp3", ...], "genero": "Rock"}. Cada faixa
        passa pelas MESMAS regras da aprovação individual (nome atual, artista
        obrigatório, destino não sobrescrito); a recusa de uma não afeta as
        outras e vem discriminada em `recusadas`. O sync do pipeline roda uma
        vez só, depois de mover todas.

        200 quando ao menos uma entrada; 400 se nada foi selecionado, lote
        acima do teto ou nenhuma faixa pôde ser movida.
        """
        if not self._exige_admin_do_acervo():
            return
        from integrations import radio_quarentena

        corpo = self._read_json() or {}
        resultado = radio_quarentena.aprovar_faixas(
            corpo.get("ids") or [], str(corpo.get("genero") or ""))
        if not resultado.get("ok"):
            self._json(400, resultado)
            return
        if not resultado.get("movidas"):
            # Nada entrou: 400 E `ok=false` (o corpo segue listando `recusadas`
            # para a página dizer por quê) — corpo e status contam a mesma
            # história.
            self._json(400, {**resultado, "ok": False,
                             "motivo": "nenhuma_aprovada"})
            return
        self._json(200, resultado)

    def api_radio_quarentena_vinheta(self) -> None:
        """POST /api/radio/quarentena/vinheta — a faixa vira vinheta (dono).

        Body: {"id": "reprovadas/x.mp3"}. Move para `vinhetas/` (fora do
        acervo de música) e publica na playlist `vinhetas` da estação — o
        mesmo lugar do `anuncio_musica.mp3`. Se a estação estiver fora, a
        faixa fica em `vinhetas/` com `publicado=false` e dá para repetir.
        """
        if not self._exige_admin_do_acervo():
            return
        from integrations import radio_quarentena

        corpo = self._read_json() or {}
        resultado = radio_quarentena.enviar_para_vinhetas(
            str(corpo.get("id") or ""))
        if not resultado.get("ok"):
            status = {"ja_existe": 409}.get(
                str(resultado.get("motivo")), 404)
            self._json(status, resultado)
            return
        self._json(200, resultado)

    # -- Atualizador do acervo (ordem do dono, 30/11) ---------------------
    def api_radio_acervo_atualizar_estado(self) -> None:
        """GET /api/radio/acervo/atualizar — estado do último ciclo (dono).

        Devolve `ativo`, `pid`, `iniciado_em`, `terminado_em`, `limite`,
        `resultado` (o JSON de `atualizar_acervo.rodar()`) e `erro`. Processo
        que sumiu sem gravar o fim é fechado como
        `processo_encerrou_sem_resultado` — a tela nunca fica presa em
        "rodando".
        """
        if not self._exige_admin_do_acervo():
            return
        from integrations import acervo_atualizador

        self._json(200, {"ok": True, **acervo_atualizador.estado()})

    def api_radio_acervo_atualizar_iniciar(self) -> None:
        """POST /api/radio/acervo/atualizar — dispara o ciclo (dono).

        Body opcional: {"limite": 30, "letras": true}. Responde 202 com o
        estado já gravado, porque o ciclo roda em processo separado (o
        enriquecimento no Gemini leva minutos). Segundo disparo com um ciclo
        em andamento leva 409 `ja_em_execucao` — nunca dois ao mesmo tempo.
        """
        if not self._exige_admin_do_acervo():
            return
        from integrations import acervo_atualizador

        corpo = self._read_json() or {}
        try:
            limite = int(corpo.get("limite") or acervo_atualizador.LIMITE_PADRAO)
        except (TypeError, ValueError):
            limite = acervo_atualizador.LIMITE_PADRAO
        resultado = acervo_atualizador.iniciar(
            limite=limite, letras=bool(corpo.get("letras", True)))
        if not resultado.get("ok"):
            self._json(409 if resultado.get("error") == "ja_em_execucao"
                       else 500, resultado)
            return
        self._json(202, resultado)

    # -- Religação das ferramentas do stack Nômade (pedido do dono, 30/11) --
    def api_nomad_estado(self) -> None:
        """GET /api/nomad/estado — quem está no ar e quem está estacionado.

        Cruza as duas verdades: o estado do CONTAINER (`compose ps -a`, é
        ele que o botão religa) e a sonda HTTP do monitor (o que o /health
        mostra). Sem monitor (`OD_NOMAD_TOOLS=0`) o estado do container
        mesmo assim sai — o botão não depende da sonda.
        """
        if not self._exige_admin_do_acervo():
            return
        from core import nomad_tools

        estados = nomad_tools.estados_containers()
        monitor = self.api.config.nomad_tools
        sondas = ({s["nome"]: s for s in monitor.estado()}
                  if monitor is not None else {})
        ferramentas: list[dict[str, Any]] = []
        for ferramenta in nomad_tools.FERRAMENTAS_NOMAD:
            estado = estados.get(ferramenta.nome, "desconhecido")
            sonda = sondas.get(ferramenta.nome) or {}
            ferramentas.append({
                "servico": ferramenta.nome,
                # Nome padronizado do painel (30/12): "Português (Ferramenta)"
                # — o mesmo rótulo do menu; "servico" segue técnico para o religar.
                "rotulo": ferramenta.rotulo or ferramenta.nome,
                "estado": estado,
                "no_ar": estado == "running",
                "porta": ferramenta.porta,
                "descricao": ferramenta.descricao,
                "responde": bool(sonda.get("ok")),
                "detalhe": sonda.get("detail", ""),
            })
        estacionadas = [f["servico"] for f in ferramentas if not f["no_ar"]]
        self._json(200, {"ok": True, "ferramentas": ferramentas,
                         "estacionadas": estacionadas})

    def api_nomad_religar(self) -> None:
        """POST /api/nomad/religar — sobe uma ferramenta ({servico}).

        400 `servico_invalido` (fora do compose: docker nem é chamado) e
        502 `compose_falhou` com o stderr aparado; sucesso devolve o
        output do `compose start` — religa estacionado e é no-op no que
        já está no ar.
        """
        if not self._exige_admin_do_acervo():
            return
        from core import nomad_tools

        corpo = self._read_json() or {}
        servico = str(corpo.get("servico") or "").strip()
        resultado = nomad_tools.religar(servico)
        if not resultado.get("ok"):
            self._json(400 if resultado.get("error") == "servico_invalido"
                       else 502, resultado)
            return
        self._json(200, resultado)

    def registry_list(self) -> None:
        """GET /registry — lista PÚBLICA das peças (loja do site).

        Alimenta site/loja.html: projeção pública de todas as peças
        (preço/notas/hash nunca; username só nas registradas — mesma
        regra do verify). Sem preço à vista: a negociação acontece na
        sala da peça (decisão da etapa 1-3 — preço é campo privado).
        """
        store = self.api._registry
        if store is None:
            raise APIError(503, "registry_indisponivel")
        pecas: list[dict[str, Any]] = []
        for item in store.list_all():
            public = store.verify_public(item["public_id"])
            if public is not None:
                pecas.append(public)
        self._json(200, {"ok": True, "total": len(pecas), "pecas": pecas})

    def registry_verify(self, codigo: str) -> None:
        codigo = unquote(codigo).strip()  # espaços/%XX viram caractere normal
        """GET /registry/{codigo} — consulta PÚBLICA de autenticidade.

        O ID vem gravado na peça (ou no cartão/QR): aceita o canônico
        (OD-PROD-2026-0001) ou o código curto gravado (NV-ABI-7F3A).
        Público sem credencial (AUTH_EXEMPT_PATHS), como /app/version.

        Resposta (200): {"ok": true, "peca": {"public_id", "name",
        "collection", "kind", "status", "engraved_code", "owner_username",
        "registered", ...}} — username de quem registrou (nunca nome
        real), SEM preço/notas/dados privados (404 "nao_encontrada" se
        o código não existe).
        """
        store = self.api._registry
        if store is None:
            raise APIError(503, "registry_indisponivel")
        public = store.verify_public(codigo)
        if public is None:
            self._json(404, {"ok": False, "error": "nao_encontrada",
                             "codigo": str(codigo).strip().upper()})
            return
        self._json(200, {"ok": True, "peca": public})

    def registry_collections(self) -> None:
        """GET /registry/collections — lista PÚBLICA dos ciclos (frente NV).

        Projeção sem segredo (mesma natureza de /registry): nome, ciclo
        (aberta/encerrada), contagem de peças e datas. Ciclo encerrado é
        escassez visível — "nunca reeditada" (PROTOCOLO_NV) vira prova
        pública na loja/verificação.
        """
        store = self._registry_store_or_503()
        colecoes = [
            {"name": c["name"], "ciclo": "aberta" if c["aberta"] else "encerrada",
             "pecas": c["pecas"], "criada_em": c["created_at"],
             "encerrada_em": c["closed_at"]}
            for c in store.listar_colecoes()
        ]
        self._json(200, {"ok": True, "total": len(colecoes),
                         "colecoes": colecoes})

    def registry_posse(self) -> None:
        """POST /registry/posse — comprador registra a PEÇA NO PRÓPRIO NOME.

        Etapa 4 (2026-10-15): o QR do cartão da compra carrega o código
        POSSE-…; quem tem CONTA (app, sessão/API key de usuário) cola o
        código e a peça passa a constar como dele na consulta pública
        (username, nunca nome real).

        Body: {"codigo_posse": str}. Erros: 401 sem conta, 400
        posse_invalida (mesma resposta para peça inexistente e para
        chute — sem oráculo), 409 ja_registrada. Rate limit por IP já
        cobre o endpoint (30/min) além dos 64 bits do código.
        """
        store = self.api._registry
        if store is None:
            raise APIError(503, "registry_indisponivel")
        user = self._current_user
        if user is None:
            raise APIError(401, "login_obrigatorio")
        username = str(
            user.get("username") if isinstance(user, dict)
            else getattr(user, "username", "")
        ).strip()
        data = self._read_json()
        try:
            peca = store.registrar_posse(
                str(data.get("codigo_posse") or ""), username
            )
        except ValueError as exc:
            msg = str(exc)
            raise APIError(
                409 if msg == "ja_registrada" else 400, msg
            )
        # O dono da loja fica sabendo que a peça dele ganhou dono
        # (falha do Telegram nunca derruba a resposta do comprador).
        notify = self.api.config.chat_notify
        if notify is not None:
            try:
                notify(
                    f"🔑 Peça {peca.get('public_id')} registrada "
                    f"por @{username} (código de posse)"
                )
            except Exception:  # pragma: no cover — Telegram fora do ar
                log.debug("chat_notify posse falhou (seguindo)",
                          public_id=peca.get("public_id"))
        self._json(201, {"ok": True, "peca": peca})

    def registry_photo(self, codigo: str) -> None:
        codigo = unquote(codigo).strip()
        """GET /registry/{codigo}/photo — foto pública da peça.

        Serve o arquivo enviado pelo dono no painel (jpeg/png/webp).
        Público sem credencial (AUTH_EXEMPT_PATHS).
        """
        store = self.api._registry
        if store is None:
            raise APIError(503, "registry_indisponivel")
        path = store.photo_path(codigo)
        if path is None:
            raise APIError(404, "foto_inexistente")
        try:
            data = path.read_bytes()
        except OSError as exc:  # pragma: no cover — arquivo sumiu no meio
            raise APIError(404, "foto_inexistente") from exc
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        self._raw(200, data, ctype, cache="public, max-age=3600")

    def registry_chat_get(self, codigo: str) -> None:
        codigo = unquote(codigo).strip()
        """GET /registry/{codigo}/chat — mensagens da sala (leitura pública).

        Query opcional: `?since=<id>` devolve só o que é novo (polling).
        """
        store = self.api._registry
        if store is None:
            raise APIError(503, "registry_indisponivel")
        query = parse_qs(urlsplit(self.path).query)
        try:
            since = int(query.get("since", ["0"])[0] or 0)
        except ValueError:
            since = 0
        mensagens = store.chat_messages(codigo, since_id=since)
        if mensagens is None:
            self._json(404, {"ok": False, "error": "nao_encontrada",
                             "codigo": str(codigo).strip().upper()})
            return
        self._json(200, {"ok": True, "mensagens": mensagens,
                         "total": len(mensagens)})

    def registry_chat_post(self, codigo: str) -> None:
        codigo = unquote(codigo).strip()
        """POST /registry/{codigo}/chat — publica na sala (conta obrigatória).

        Qualquer pessoa COM CONTA conversa com quem tem a peça (estoque →
        dono do sistema; registrada → @dono). O username público assina a
        mensagem; nome real nunca. Avisos ao dono no Telegram com cooldown
        por peça (2 min) — falha no aviso nunca derruba o envio.
        """
        store = self.api._registry
        if store is None:
            raise APIError(503, "registry_indisponivel")
        user = self._current_user
        if user is None:
            raise APIError(401, "login_obrigatorio")
        username = str(
            user.get("username") if isinstance(user, dict)
            else getattr(user, "username", "")
        ).strip()
        data = self._read_json()
        try:
            msg = store.chat_post(codigo, username, data.get("text", ""))
        except ValueError as exc:
            raise APIError(
                404 if str(exc) == "peca_inexistente" else 400, str(exc)
            )
        self._maybe_notify_chat(msg["public_id"], username, str(msg["text"]))
        self._json(201, {"ok": True, "mensagem": msg})

    def _maybe_notify_chat(self, public_id: str, username: str,
                           text: str) -> None:
        """Avisa o dono no Telegram (1 aviso a cada 2 min por peça)."""
        cb = self.api.config.chat_notify
        if cb is None:
            return
        now = time.time()
        with self.api._chat_notified_lock:
            if now - self.api._chat_notified.get(public_id, 0.0) < 120.0:
                return
            self.api._chat_notified[public_id] = now
        preview = text if len(text) <= 200 else text[:200] + "…"
        try:
            cb(f"💬 Peça {public_id} — {username}: {preview}")
        except Exception:  # pragma: no cover — Telegram fora do ar
            log.debug("chat_notify falhou (seguindo)", public_id=public_id)

    def site_file(self, file: str) -> None:
        """Arquivo do site (ex.: OmegaDrakon.apk) em GET /site/{file}."""
        self._serve_site_file(unquote(file))

    def _serve_site_file(self, name: str, base: Optional[Path] = None) -> None:
        """Serve um arquivo de site/ com streaming (o APK tem ~50MB).

        `base` permite servir de outro diretório (site_admin/ para as páginas
        internas do dono) — a trava de path traversal vale igual para os dois.

        Segurança: resolve() + is_relative_to() antes de abrir — GET
        /site/../segredo ou /site/etc/passwd nunca escapa do diretório.
        Sem auth (landing pública no tailnet).

        Cache (v1.7.0 — site demorava para carregar às vezes):
          - HTML (index): ETag + Cache-Control max-age=60 — o navegador
            revalida por If-None-Match (304 barato) e a landing abre na
            hora nas visitas repetidas; mtime novo gera ETag nova.
          - APK/outros binários: continuam no-store (download sempre
            completo, sem cache parcial corrompido).

        Robustez p/ celular: suporta Range (o download manager do Android
        retoma em bytes=-N após falha) e envia Content-Disposition
        attachment em arquivos que não são HTML (o APK baixa como arquivo,
        não abre no navegador).
        """
        base = (
            Path(self.api.config.site_dir or DEFAULT_SITE_DIR).resolve()
            if base is None
            else base.resolve()
        )
        target = (base / name).resolve()
        if not target.is_relative_to(base) or not target.is_file():
            raise APIError(404, "not_found")
        ctype = (
            mimetypes.guess_type(target.name)[0]
            or "application/octet-stream"
        )
        # 15/12 (ordem do dono: o .md "está escrevendo caracteres"): todo
        # text/* sai com charset explícito. Sem ele o navegador assume
        # windows-1252 e mostra "AnÃ¡lise" no lugar de "Análise".
        header_ctype = ctype
        if ctype.startswith("text/") and "charset=" not in ctype:
            header_ctype = f"{ctype}; charset=utf-8"
        size = target.stat().st_size
        etag = f'"{int(target.stat().st_mtime)}-{size}"'
        # Revalidação condicional (só para HTML — o APK baixa por inteiro).
        if ctype == "text/html" and self.headers.get("If-None-Match") == etag:
            self.send_response(304)
            self._send_cors()
            self.send_header("ETag", etag)
            self.send_header("Cache-Control", "max-age=60")
            self.end_headers()
            return
        start, end = 0, size - 1
        status = 200
        range_header = self.headers.get("Range")
        if range_header:
            match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header.strip())
            if match and (match.group(1) or match.group(2)):
                raw_start, raw_end = match.group(1), match.group(2)
                if raw_start == "":  # sufixo: bytes=-N (últimos N bytes)
                    length = int(raw_end)
                    start = max(0, size - length)
                else:
                    start = int(raw_start)
                    end = int(raw_end) if raw_end else size - 1
                if start >= size or start > end:
                    self.send_response(416)
                    self._send_cors()
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                end = min(end, size - 1)
                status = 206
        length = end - start + 1
        self.send_response(status)
        self._send_cors()
        self.send_header("Content-Type", header_ctype)
        self.send_header("Content-Length", str(length))
        self.send_header("Accept-Ranges", "bytes")
        if ctype == "text/html":
            # HTML estático: cache curtíssimo + revalidação por ETag.
            self.send_header("ETag", etag)
            self.send_header("Cache-Control", "max-age=60")
        else:
            # Binário (APK): baixar por inteiro, sem cache parcial.
            self.send_header("Cache-Control", "no-store")
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        # Attachment SÓ no que é download de verdade (APK e afins).
        # CSS/JS precisam ser SERVIDOS como texto: sem isto, o navegador
        # baixava od.css/od-nav.js em vez de aplicá-los e o menu
        # compartilhado das páginas do site não carregava (10/10).
        if ctype != "text/html" and not ctype.startswith("text/"):
            self.send_header(
                "Content-Disposition",
                f'attachment; filename="{target.name}"',
            )
        self.end_headers()
        with target.open("rb") as fh:
            fh.seek(start)
            remaining = length
            while remaining > 0:
                chunk = fh.read(min(1 << 20, remaining))  # ≤ 1 MiB
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)

    def metrics_text(self) -> None:
        if self.api.config.metrics is not None:
            # Fase 7.2: /metrics renderiza o MetricsCollector (fontes + api)
            self._text(200, self.api.config.metrics.render())
            return
        orch = self.api.orchestrator
        lines = [
            "# TYPE od_uptime_seconds gauge",
            f"od_uptime_seconds {int(time.time() - self.api.started_at)}",
        ]
        if orch is not None:
            m = orch.metrics.snapshot()
            lines.append("# TYPE od_processed_total counter")
            lines.append(f"od_processed_total {m['processed']}")
            lines.append(f"od_llm_total {m['llm']}")
            lines.append(f"od_fallback_total {m['fallback']}")
            lines.append(f"od_cache_hits_total {m['cache_hits']}")
            lines.append(f"od_quick_total {m['quick']}")
            lines.append(f"od_datetime_total {m['datetime']}")
            lines.append(f"od_rate_limited_total {m['rate_limited']}")
            lines.append(f"od_errors_total {m['errors']}")
        api_stats = self.api.snapshot()
        lines.append("# TYPE od_api_requests_total counter")
        lines.append(f"od_api_requests_total {api_stats['requests']}")
        lines.append(f"od_api_errors_total {api_stats['errors']}")
        self._text(200, "\n".join(lines) + "\n")

    # -- Endpoints protegidos (API Key) -----------------------------------

    def dashboard_stats(self) -> None:
        payload: dict[str, Any] = {"ok": True}
        payload.update(self._orch_snapshot())
        orch = self.api.orchestrator
        if orch is not None and orch.history is not None:
            payload["history"] = orch.history.stats()
        if orch is not None and orch.cache is not None:
            payload["cache"] = orch.cache.stats()
        if self.api.vector is not None:
            payload["vector_store"] = {
                "docs": self.api.vector.count(),
                "namespaces": self.api.vector.list_namespaces(),
            }
        # Fila de downloads (Parte D): contagens vivas — o que está em
        # voo, o que esperou retry e o que já caiu em erro nunca somem.
        downloads = self.api.config.downloads
        if downloads is not None:
            payload["downloads"] = downloads.snapshot()
        # Auto-update (Parte E): o dono vê do Status sem abrir o painel —
        # janela vigente, quantos alvos estão desligados (auto-disable)
        # e quanto tempo faz do último ciclo.
        auto_update = self.api.config.auto_update
        if auto_update is not None:
            estado = auto_update.estado_resumo()
            payload["auto_update"] = {
                "config": estado["config"],
                "alvos": len(estado["alvos"]),
                "desabilitados": len(estado["desabilitados"]),
                "pendentes": len(estado["pendentes"]),
                "ultimo_tick": estado["ultimo_tick"],
                # Contadores do processo (TODO §3.2): os MESMOS números
                # que o /metrics expõe (od_auto_update_*) — o dono vê no
                # Status sem precisar de um Prometheus apontado.
                "metricas": auto_update.metricas.snapshot(),
            }
        # Supply Depot (Parte F): o dono vê do Status quantas ferramentas
        # estão no catálogo, quantas com histórico (rollback disponível) e
        # o último erro de restauração — sem abrir o painel.
        supply_depot = self.api.config.supply_depot
        if supply_depot is not None:
            payload["ferramentas"] = supply_depot.resumo()
        # Ferramentas Nômades (DECISÃO FINAL): quantas das 8 respondem e
        # quem está fora — o dono vê no Status sem abrir o /health.
        nomad_tools = self.api.config.nomad_tools
        if nomad_tools is not None:
            payload["nomad_tools"] = nomad_tools.resumo()
        # Notifier (pedido do dono, 2026-10-16): emitidos × bloqueados ×
        # erros — sem abrir o journal o dono vê se um alerta está sendo
        # engolido pelo anti-spam (o caso de 35 dias mudos do conserto).
        notifier = self.api.config.notifier
        if notifier is not None:
            payload["notifier"] = notifier.metrics.snapshot()
        # Backups automáticos (TODO §3.6): um bloco por perfil (nome =
        # estado/capturas) com o último snapshot, se a janela está pendente
        # e os arquivos que o dono copia para o HD externo.
        backups = self.api.config.backups
        if backups:
            payload["backup"] = {
                backup.cfg.nome: backup.snapshot() for backup in backups
            }
        # Off-site (canal privado do Telegram, 20/10): o dono vê no
        # Status qual artefato já saiu de casa e quando — sem abrir o
        # canal. None = fora e o bloco some.
        offsite = self.api.config.offsite
        if offsite is not None:
            payload["offsite"] = offsite.snapshot()
        # Card do tempo (25/12/2026, 107ª — pedido do dono): clima REAL
        # da casa ao lado do relógio nos dois heróis. Fonte = a MESMA
        # action ha_weather do chat (HA local, weather.forecast_casa) —
        # sem API externa; cache de 5 min no processo (o HA não precisa
        # de leitura por F5). Sem HA degrada com ok=False e o card fica
        # honesto em "tempo indisponível" — nunca derruba o stats.
        payload["clima"] = self._clima_da_casa()
        self._json(200, payload)

    def _clima_da_casa(self) -> dict[str, Any]:
        """Leitura do weather.* do HA para o card do herói (cache 5 min)."""
        condicoes_pt = {
            "clear-night": "Noite limpa", "cloudy": "Nublado",
            "fog": "Nevoeiro", "hail": "Granizo",
            "lightning": "Trovoadas", "lightning-rainy": "Chuva com trovoadas",
            "partlycloudy": "Parcialmente nublado", "pouring": "Chuva forte",
            "rainy": "Chuva", "snowy": "Neve", "snowy-rainy": "Neve com chuva",
            "sunny": "Ensolarado", "windy": "Ventoso",
            "windy-variant": "Ventoso com nuvens",
        }
        agora = time.monotonic()
        cache = getattr(self.api, "_clima_cache", None)
        if cache and agora - cache[0] < 300.0:
            return dict(cache[1])
        try:
            from tools.actions.actions import ha_weather
            bruto = ha_weather()
        except Exception as exc:  # HA fora do ar / import falha
            bruto = {"ok": False, "error": str(exc)}
        if bruto.get("ok"):
            condicao = bruto.get("condition") or ""
            clima: dict[str, Any] = {
                "ok": True,
                "temp": bruto.get("temperature"),
                "unidade": bruto.get("temperature_unit") or "°C",
                "condicao": condicao,
                "condicao_pt": condicoes_pt.get(condicao, condicao),
                "umidade": bruto.get("humidity"),
                "vento": bruto.get("wind_speed"),
                "entidade": bruto.get("entity"),
            }
        else:
            clima = {
                "ok": False,
                "motivo": bruto.get("error") or "tempo indisponível",
            }
        self.api._clima_cache = (agora, clima)
        return dict(clima)

    def llms(self) -> None:
        items = []
        for position, provider in enumerate(self._providers()):
            items.append(
                {
                    "position": position,
                    "name": getattr(provider, "name", ""),
                    "kind": type(provider).__name__,
                }
            )
        self._json(200, {"ok": True, "llms": items})

    def capabilities(self) -> None:
        """Manifesto completo das capacidades do sistema (core/capabilities.py)."""
        self._json(200, capabilities_manifest())

    async def _process_message(
        self, user_id: str, profile: str, text: str,
        system_prompt: str, session_id: str,
        *, role: str = "admin", persist: bool = True,
        extra_history: Optional[list[dict[str, str]]] = None,
    ) -> OrchestrationResult:
        if self.api.orchestrator is None:
            raise APIError(503, "orchestrator_indisponivel")
        return await self.api.orchestrator.process(
            user_id, profile, text,
            system_prompt=system_prompt, session_id=session_id,
            role=role, persist=persist, extra_history=extra_history,
        )

    def anon_message(self) -> None:
        """POST /anon/message — conversa ANÔNIMA (sem conta, sem rastro).

        Não exige credencial (mesmo com auth_all). O contexto da conversa vem
        do CLIENTE (`history`), porque nada é gravado no banco: sem cache e
        sem histórico, e o papel "anonymous" não aciona action nenhuma. O
        limite por IP do servidor continua valendo.
        """
        data = self._read_json()
        text = str(data.get("message") or data.get("text") or "").strip()
        if not text:
            raise APIError(400, "text_obrigatorio")
        profile = str(data.get("profile") or DEFAULT_PROFILE).strip()
        if profile not in self.api.config.profiles:
            raise APIError(400, f"perfil_desconhecido: {profile}")
        if profile == "auto":
            # Mesma detecção por domínio do /message (Plêiade).
            profile = resolve_auto_profile(text)
        historico = data.get("history") or []
        if not isinstance(historico, list):
            raise APIError(400, "history_deve_ser_lista")
        # Anti-abuso: o cliente não manda um prompt gigante de contexto.
        result = asyncio.run(self._process_message(
            "anonimo", profile, text, "", "anon",
            role="anonymous", persist=False, extra_history=historico[-ANON_HISTORY_MAX:],
        ))
        payload = result.to_dict()
        payload["ok"] = result.ok
        payload["anonimo"] = True
        self._json(200, payload)

    def message(self) -> None:
        data = self._read_json()
        # Compat v1.2.0 (app Android): aceita {"message": ...} como alias de
        # "text" e user_id implícito "app" quando ausente (o app não tem
        # login por usuário; a API key já autentica o dispositivo).
        text = str(data.get("text") or data.get("message") or "").strip()
        # Identidade: quando a credencial é de usuário (sessão Bearer ou API key
        # od_...), o servidor usa o usuário AUTENTICADO e ignora o user_id do
        # corpo — antes o chat web mandava sempre "web", o que fazia contas
        # diferentes dividirem o mesmo balde de histórico/cache e permitia
        # postar como qualquer nome. Sem credencial de usuário (OD_API_KEY
        # legado/app), segue valendo o user_id do corpo.
        if self._current_user is not None:
            user_id = self._current_user.username
        else:
            user_id = str(
                data.get("user_id") or ("app" if data.get("message") else "")
            ).strip()
            if not user_id:
                raise APIError(400, "user_id_obrigatorio")
            # Sem credencial de usuário o cliente escolhe o balde — mas só com
            # id de formato conhecido (o legado/app usa "app", o bot usa o id
            # do Telegram, o chat antigo usava "web").
            if not valid_user_id(user_id):
                raise APIError(400, "user_id_invalido")
            # Alias de transporte legado → conta do dono (OD_ACCOUNT_ALIASES):
            # o app ("app") e o bot (id do Telegram) passam a gravar no balde
            # da conta, sem mudança no cliente.
            user_id = resolve_account(user_id, self.api.config.account_aliases)
        if not text:
            raise APIError(400, "text_obrigatorio")
        profile = str(data.get("profile") or DEFAULT_PROFILE).strip()
        if profile not in self.api.config.profiles:
            raise APIError(400, f"perfil_desconhecido: {profile}")
        if profile == "auto":
            # Modo auto: o perfil é detectado pelo DOMÍNIO do texto
            # (ProfileManager — Plêiade). Antes forçava guardian, e uma
            # pergunta de religião respondia como Guardian em vez de Nyx.
            profile = resolve_auto_profile(text)
        system_prompt = str(data.get("system_prompt") or "")
        session_id = str(data.get("session_id") or f"api:{user_id}")
        result = asyncio.run(
            self._process_message(
                user_id, profile, text, system_prompt, session_id,
                role=self._role(),
            )
        )
        payload = result.to_dict()
        payload["ok"] = result.ok
        self._json(200, payload)

    def api_chat_stream(self) -> None:
        """GET /api/v1/chat/stream — SSE streaming token-a-token.
        
        Query params:
            text: Texto da mensagem (obrigatório)
            profile: Perfil (padrão: guardian)
            session_id: ID da sessão (opcional)
            api_key: Chave de API (header X-API-Key ou query param)
        
        Response: text/event-stream
            event: progress
            data: {"type": "progress", "step": 3, "nodes": [...], "next": [...]}
            
            event: token
            data: {"type": "token", "content": "..."}
            
            event: done
            data: {"type": "done", "route": "...", "content": "...", "llm_used": "...", "cached": false}
            
            event: human_loop_pending
            data: {"type": "human_loop_pending", "thread_id": "...", "pending_human_input": {...}}
            
            event: error
            data: {"type": "error", "message": "..."}
        """
        # Query params
        from urllib.parse import urlsplit, parse_qs
        query = parse_qs(urlsplit(self.path).query)
        
        text = str(query.get("text", [""])[0]).strip()
        if not text:
            raise APIError(400, "text_obrigatorio")
        
        profile = str(query.get("profile", [DEFAULT_PROFILE])[0]).strip()
        if profile not in self.api.config.profiles:
            raise APIError(400, f"perfil_desconhecido: {profile}")
        if profile == "auto":
            profile = resolve_auto_profile(text)
        
        session_id = str(query.get("session_id", [f"api:{self._current_user.username if self._current_user else 'anon'}"])[0])
        
        # SSE headers
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.send_header("X-Accel-Buffering", "no")  # nginx
        self._send_cors()
        self.end_headers()
        
        # Stream response
        import asyncio
        import json
        
        async def event_generator():
            if self.api.orchestrator is None:
                yield f"event: error\ndata: {json.dumps({'type': 'error', 'message': 'orchestrator_indisponivel'}, ensure_ascii=False)}\n\n"
                return
            
            try:
                async for chunk in self.api.orchestrator.process_stream_sse(
                    user_id=self._current_user.username if self._current_user else "anon",
                    profile=profile,
                    text=text,
                    system_prompt="",
                    session_id=session_id,
                    role=self._role(),
                ):
                    yield chunk.encode("utf-8")
            except Exception as exc:
                yield f"event: error\ndata: {json.dumps({'type': 'error', 'message': str(exc)}, ensure_ascii=False)}\n\n"
        
        # Write events as they come
        loop = asyncio.new_event_loop()
        try:
            async_gen = event_generator()
            while True:
                try:
                    chunk = loop.run_until_complete(async_gen.__anext__())
                    self.wfile.write(chunk)
                    self.wfile.flush()
                except StopAsyncIteration:
                    break
        finally:
            loop.close()

    def api_chat_decision(self) -> None:
        """POST /api/v1/chat/decision — aprova/cancela um turno pausado.

        Body: {"thread_id": "...", "decision": "sim"|"nao"}
        (aceita também `decisao`, `aprovar`/`cancelar`, sim/não).
        """
        data = self._read_json()
        thread_id = str(data.get("thread_id") or "").strip()
        bruto = str(
            data.get("decision") or data.get("decisao") or ""
        ).strip().lower()
        if not thread_id:
            raise APIError(400, "thread_id_obrigatorio")
        if not bruto:
            raise APIError(400, "decision_obrigatoria")

        decisao = normalizar_decisao(bruto)
        if decisao is None:
            raise APIError(400, "decision_invalida (use sim/nao)")

        if self.api.orchestrator is None:
            raise APIError(503, "orchestrator_indisponivel")

        # A thread começa com o user_id do dono do turno; conta autenticada
        # só decide o próprio turno (API key de operador segue sem user).
        user = self._current_user
        if user is not None and not thread_id.startswith(f"{user.username}:"):
            raise APIError(403, "thread_de_outro_usuario")

        try:
            estado = asyncio.run(
                self.api.orchestrator.retomar_turno_humano(thread_id, decisao)
            )
        except RuntimeError as exc:
            # Grafo desligado ou thread sem checkpoint.
            raise APIError(409, str(exc))

        self._json(200, {
            "ok": True,
            "thread_id": thread_id,
            "decision": decisao,
            "route": estado.get("route", ""),
            "message": estado.get("message", ""),
            "pending_human_input": estado.get("pending_human_input"),
            "pos_processado": bool(estado.get("pos_processado")),
        })

    # -- Catálogo e execução de actions (v1.2.0 — app Android) ---------------

    def actions_catalog(self) -> None:
        """GET /actions — catálogo completo do ActionRegistry com risco.

        Formato consumido pelo app (OdAction.fromJson): name, description,
        category, permission, params (dict do schema) e risk ('low'|'medium'
        |'high') derivado da classificação de risco do Telegram (nível 0/1/2).
        """
        registry = self.api._action_registry
        if registry is None:
            raise APIError(503, "action_registry_indisponivel")
        items = []
        for action in registry.list_actions():
            nivel = _classificar_risco(action["name"])
            items.append({
                "name": action["name"],
                "description": action["description"],
                "category": action["category"],
                "permission": action["permission"],
                "params": action["params"],
                "risk": {0: "low", 1: "medium", 2: "high"}.get(nivel, "low"),
            })
        self._json(200, {"ok": True, "count": len(items), "actions": items})

    def executa(self) -> None:
        """POST /executa — executa uma action do catálogo (paridade /executa
        do Telegram). Body: {"action": str, "params"?: dict, "confirm"?: bool}.

        Segurança (mesma semântica do Telegram):
          - nível 2 (destrutivo) exige confirm=true → 422 sem ele;
          - execução passa pelo pipeline completo do ActionRegistry
            (validação de schema + gate do Security Layer, role admin).
        """
        registry = self.api._action_registry
        if registry is None:
            raise APIError(503, "action_registry_indisponivel")
        data = self._read_json()
        action_name = str(data.get("action") or "").strip().lower()
        if not action_name:
            raise APIError(400, "action_obrigatoria")
        params = data.get("params") or {}
        if not isinstance(params, dict):
            raise APIError(400, "params_deve_ser_objeto")
        try:
            registry.get(action_name)
        except ActionNotFoundError:
            raise APIError(404, f"action_desconhecida: {action_name}")
        # Papel de quem chama: o dono é admin; a conta comum é 'user' e só
        # passa nas ações sobre os próprios dados (leitura + memória). O
        # nível 1 (admin) e o 2 (destrutivo) são do dono — o destrutivo ainda
        # exige confirm=true. Antes o `/executa` mandava role="admin" fixo,
        # então QUALQUER credencial válida rodava ação destrutiva.
        role = self._role()
        nivel = _classificar_risco(action_name)  # 0 público · 1 admin · 2 destrutivo
        if nivel >= 1 and role != "admin":
            raise APIError(403, f"acao_restrita_ao_dono: {action_name}")
        if nivel >= 2 and not data.get("confirm"):
            raise APIError(
                422, f"confirmacao_obrigatoria: {action_name} é destrutiva; "
                     "reenvie com confirm=true"
            )
        result = asyncio.run(registry.execute(
            action_name, params=params, role=role,
            session_id="api:app",
        ))
        status_http = {
            "ok": 200,
            "invalid": 400,
            "denied": 403,
            "not_found": 404,
            "error": 500,
        }.get(result.status, 500)
        payload = result.to_dict()
        payload["ok"] = result.status == "ok"
        self._json(status_http, payload)

    # -- Push FCM (notificações no app) -------------------------------------

    def _push_service(self) -> Any:
        """PushService real, ou 503 quando o push não foi montado."""
        push = self.api._push
        if push is None:
            raise APIError(503, "push_indisponivel")
        return push

    def push_register(self) -> None:
        """POST /push/register — registra o token FCM deste dispositivo.

        Body: {"token": str, "platform"?: str, "device"?: str}
        O token é a chave (upsert): o app reenvia a cada boot e a cada
        refresh, então registrar de novo só atualiza o aparelho.

        Funciona mesmo com o push DESLIGADO (sem credencial): assim, quando a
        service account chegar, o dispositivo já está registrado.
        """
        push = self._push_service()
        data = self._read_json()
        token = str(data.get("token") or "").strip()
        if not token:
            raise APIError(400, "token_obrigatorio")
        device = push.register(
            token,
            platform=str(data.get("platform") or "android"),
            device=str(data.get("device") or ""),
        )
        self._json(200, {
            "ok": True,
            "token": device.masked_token(),
            "devices": push.registry.count(),
            "push_enabled": push.enabled,
        })

    def push_unregister(self) -> None:
        """POST /push/unregister — remove o dispositivo (logout/troca de aparelho)."""
        push = self._push_service()
        data = self._read_json()
        token = str(data.get("token") or "").strip()
        if not token:
            raise APIError(400, "token_obrigatorio")
        removed = push.unregister(token)
        self._json(200, {
            "ok": True,
            "removed": removed,
            "devices": push.registry.count(),
        })

    def push_devices(self) -> None:
        """GET /push/devices — estado do push (tokens mascarados, nunca inteiros)."""
        push = self._push_service()
        self._json(200, {"ok": True, **push.status()})

    # -- Auth (registro, login, sessão) ------------------------------------

    def auth_register(self) -> None:
        """POST /auth/register — registra um novo usuário.

        Body: {"username": ..., "email": ..., "password": ...}
        Retorna o usuário (sem password_hash) e a API key.
        """
        if self.api._user_store is None:
            raise APIError(503, "auth não configurado")
        data = self._read_json()
        username = (data.get("username") or "").strip()
        email = (data.get("email") or "").strip()
        password = (data.get("password") or "").strip()
        if not username or not email or not password:
            raise APIError(400, "username, email e password são obrigatórios")
        try:
            from integrations.api.auth import AuthError
            user = self.api._user_store.register(username, email, password)
        except AuthError as exc:
            raise APIError(exc.status, str(exc))
        self._json(201, {
            "ok": True,
            "user": {
                "id": user.id,
                "username": user.username,
                "email": user.email,
                "api_key": user.api_key,
            },
        })

    def auth_login(self) -> None:
        """POST /auth/login — autentica e retorna session token.

        Body: {"username": ..., "password": ...}
        Retorna {token, user} — o chat web salva o token em localStorage.
        """
        if self.api._user_store is None:
            raise APIError(503, "auth não configurado")
        data = self._read_json()
        username = (data.get("username") or "").strip()
        password = (data.get("password") or "").strip()
        if not username or not password:
            raise APIError(400, "username e password são obrigatórios")
        ip = self.client_address[0]
        guard = self.api._login_guard
        # Freio ANTES de tocar no banco: tentativa bloqueada não consome hash
        retry = guard.retry_after(ip, username) if guard is not None else 0.0
        if retry > 0:
            self._json(
                429,
                {"ok": False, "error": "too_many_attempts",
                 "retry_after_s": int(retry) + 1},
            )
            return
        try:
            from integrations.api.auth import AuthError
            token = self.api._user_store.login(username, password)
        except AuthError as exc:
            if guard is not None:
                guard.register_failure(ip, username)
            raise APIError(exc.status, str(exc))
        if guard is not None:
            guard.reset(ip, username)
        user = self.api._user_store.validate_session(token)
        # Sessão do portário (fase 1 — 21/10): o MESMO token vira cookie
        # HttpOnly para o navegador abrir /f/<ferramenta>/ — mesma
        # validação, mesmo logout. SameSite=Lax fecha CSRF de POST cruzado.
        self._cookies = [
            f"od_sessao={token}; Path=/; HttpOnly; SameSite=Lax; "
            "Max-Age=2592000"
        ]
        self._json(200, {
            "ok": True,
            "token": token,
            "user": {
                "id": user.id,
                "username": user.username,
                "email": user.email,
            } if user else None,
        })

    def auth_session_cookie(self) -> None:
        """POST /auth/session-cookie — grava o cookie od_sessao da sessão.

        O MESMO token que o chat guarda em localStorage vira cookie
        HttpOnly para o navegador abrir /f/<ferramenta>/ (portário). O JS
        do site chama com a sessão já aberta — cura sessões antigas (que
        só tinham o token no localStorage, sem cookie: o dono caía no
        login mesmo logado). Credencial inválida: 401 e nada de cookie.
        """
        auth_header = self.headers.get("Authorization", "")
        token = (
            auth_header[7:].strip()
            if auth_header.startswith("Bearer ") else ""
        )
        user = (
            self.api._user_store.validate_session(token)
            if token and self.api._user_store is not None else None
        )
        if user is None:
            self._json(401, {"ok": False, "error": "unauthorized"})
            return
        self._current_user = user
        self._auth_via = "session"
        self._cookies = [
            f"od_sessao={token}; Path=/; HttpOnly; SameSite=Lax; "
            "Max-Age=2592000"
        ]
        self._json(200, {"ok": True})

    def auth_logout(self) -> None:
        """POST /auth/logout — encerra a sessão atual.

        Requer Authorization: Bearer <token>.
        """
        if self.api._user_store is None:
            raise APIError(503, "auth não configurado")
        auth_header = self.headers.get("Authorization", "")
        token = auth_header[7:].strip() if auth_header.startswith("Bearer ") else ""
        if not token:
            raise APIError(400, "token não fornecido")
        self.api._user_store.logout(token)
        # Portário: derruba TAMBÉM o cookie od_sessao (mesma sessão).
        self._cookies = [
            "od_sessao=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"
        ]
        self._json(200, {"ok": True})

    def auth_me(self) -> None:
        """GET /auth/me — retorna o usuário logado (session token ou API key).

        Requer Authorization: Bearer <token> ou X-API-Key.
        """
        if self.api._user_store is None:
            raise APIError(503, "auth não configurado")
        # Se _current_user foi preenchido pelo middleware de sessão
        # _check_api_key já resolveu a credencial (sessão OU API key de usuário)
        # antes do handler — aqui só resta reportar quem é o usuário.
        if self._current_user is not None:
            u = self._current_user
            store = self.api._user_store
            self._json(200, {
                "ok": True,
                "user": {"id": u.id, "username": u.username, "email": u.email},
                # As preferências vão JUNTO com o "quem sou eu" (TODO §3.8):
                # site, painel e app já chamam /auth/me no boot — assim o
                # tema sincroniza sem uma segunda ida à API.
                "preferences": store.get_preferences(u.id),
                "via": self._auth_via or "session",
                "role": self._role(),
            })
            return
        raise APIError(401, "não autenticado")

    # -- Preferências do perfil (tema claro/escuro) --------------------------

    def _conta_ou_401(self) -> Any:
        """Conta do usuário logado (sessão ou API key de conta).

        Sem conta por trás da credencial (ex.: OD_API_KEY sem admin
        configurado) não há perfil onde gravar — 401 é a resposta honesta.
        """
        if self._current_user is None:
            raise APIError(401, "não autenticado")
        return self._current_user

    def profile_preferences_get(self) -> None:
        """GET /profile/preferences — preferências da conta logada.

        Sempre devolve as chaves conhecidas (padrão + escolhidas), o mesmo
        formato que o PUT aceita — o cliente não precisa do padrão.
        """
        store = self._user_store_or_503()
        user = self._conta_ou_401()
        self._json(200, {"ok": True,
                         "preferences": store.get_preferences(user.id)})

    def profile_preferences_put(self) -> None:
        """PUT /profile/preferences — grava (merge) as preferências da conta.

        Body: {"theme": "system" | "light" | "dark"}. Chave desconhecida
        ou valor fora do contrato é **400** (`preferencia_desconhecida` /
        mensagem do validador): o cliente precisa saber que não guardou.
        """
        store = self._user_store_or_503()
        user = self._conta_ou_401()
        data = self._read_json() if self._has_body() else {}
        try:
            prefs = store.set_preferences(user.id, data)
        except Exception as exc:
            from integrations.api.auth import AuthError
            if isinstance(exc, AuthError):
                raise APIError(exc.status, str(exc))
            raise
        self._json(200, {"ok": True, "preferences": prefs})

    # -- Conta do usuário logado (dashboard do usuário) ---------------------

    def _user_store_or_503(self) -> Any:
        store = self.api._user_store
        if store is None:
            raise APIError(503, "auth não configurado")
        return store

    def account_password(self) -> None:
        """POST /account/password — troca a PRÓPRIA senha (exige a atual).

        Body: {"current_password": ..., "new_password": ...}. Com a troca
        feita, TODAS as sessões da conta são encerradas — força novo login em
        todos os aparelhos, inclusive o de quem trocou.
        """
        store = self._user_store_or_503()
        if self._current_user is None:
            raise APIError(401, "não autenticado")
        data = self._read_json()
        current = str(data.get("current_password") or "")
        new = str(data.get("new_password") or "").strip()
        try:
            store.change_password(self._current_user.id, current, new)
        except AuthError as exc:
            raise APIError(exc.status, str(exc))
        sessions_killed = store.logout_all(self._current_user.id)
        log.info(
            "Senha trocada — sessões encerradas",
            user=self._current_user.username,
            sessoes=int(sessions_killed),
        )
        self._json(200, {
            "ok": True,
            "sessions_closed": int(sessions_killed),
            "message": "Senha trocada. Entre novamente com a nova senha.",
        })

    def account_api_key(self) -> None:
        """POST /account/api-key — rotaciona a PRÓPRIA API key.

        A antiga deixa de valer na hora (app/curl que a usavam recebem 401
        até atualizarem a chave). """
        store = self._user_store_or_503()
        if self._current_user is None:
            raise APIError(401, "não autenticado")
        new_key = store.rotate_api_key(self._current_user.id)
        log.info(
            "API key rotacionada pelo usuário",
            user=self._current_user.username,
        )
        self._json(200, {"ok": True, "api_key": new_key})

    # -- Portário de ferramentas (fase 1 — ordem do dono, 21/10) ------------
    # /f/<nome>/* é a portaria: o MESMO login do chat guarda o token em
    # cookie HttpOnly (od_sessao, criado no auth_login) e o handler valida
    # sessão + papel admin ANTES de proxiar. Ferramenta alguma é exposta
    # direto ao Funnel — o portão é sempre a sessão do dono.

    #: Ferramentas da fase 1 e a porta local de cada uma. Só entram apps
    #: que SUPORTAM subcaminho (assets relativos, baseurl nativo ou
    #: domínio com path — provado a fio em 21/10 no portal legado); as
    #: outras 4 (Livros/Kiwix/Stirling/Homebox) ficam casa+celular.
    FERRAMENTAS_PORTA: dict[str, int] = {
        "caderno": 8200,    # FlatNotes — HTML reescrito pelo proxy (22/10)
        "cyberchef": 8100,  # app client-side puro (sem chamada de API)
        "caixa": 8410,      # FILEBROWSER_BASEURL=/f/caixa (compose)
        "cofre": 8480,      # DOMAIN=.../f/cofre (compose)
        # IT Tools SAIU do portário (decisão do dono, 22/10: pouco uso
        # fora de casa e SPA de caminhos absolutos). Continua em casa e
        # na tailnet, direto em 127.0.0.1:8430.
    }

    #: Ferramentas que NÃO passam pelo portão da sessão — o próprio app
    #: autentica. No cofre, os clientes Bitwarden (app do celular,
    #: extensão) falam o protocolo deles e não têm como mandar cookie
    #: od_sessao: o portão deles é a senha-mestra, mesmo modelo de uma
    #: instância pública do Vaultwarden (decisão do dono, 22/10).
    FERRAMENTAS_SEM_PORTAO = ("cofre",)

    #: Ferramentas cujo backend JÁ vive sob o prefixo no próprio app
    #: (DOMAIN com path): o proxy NÃO tira /f/<nome> delas — só assim o
    #: Vaultwarden acha o web vault dele em /f/cofre/.
    FERRAMENTAS_MANTEN_PREFIXO = frozenset({"cofre"})

    #: Hop-by-hop (RFC 7230) não podem ser repassados de um hop ao outro;
    #: Host e Content-Length são do hop de origem e são refeitos à mão.
    _PROXY_HOP_A_HOP = frozenset({
        "connection", "keep-alive", "proxy-authenticate",
        "proxy-authorization", "te", "trailers", "transfer-encoding",
        "upgrade", "host", "content-length",
    })

    #: Atalho do Homebox (30/11) — endereço da LAN onde o container
    #: escuta (`192.168.0.205:8470`, bind do compose desde 21/10). Fica
    #: SÓ no servidor de propósito: o HTML/JS do site é público e nunca
    #: carrega IP da rede de casa (mesma régua que tirou as páginas do
    #: Google do /site em 10/10). OD_HOMEB_LAN_URL sobrescreve.
    HOMEB_LAN_URL = os.environ.get(
        "OD_HOMEB_LAN_URL", "http://192.168.0.205:8470/"
    )

    def homebox_abrir(self) -> None:
        """GET /homebox — abre o inventário (Homebox) a partir do site.

        NÃO é proxy: o Homebox é um SPA Nuxt que vive na RAIZ — o HTML
        pede `/_nuxt/...` absoluto e a API vive em `/api/v1` —, então sob
        subcaminho ele quebra. Medido em 30/11 no serve da tailnet
        (`:8443/homebox`): a página responde 200, mas o asset de raiz dá
        404 (cai no Vaultwarden) e só `/homebox/_nuxt/...` responde. Por
        isso o atalho é um 302 para o endereço da LAN, onde o container
        escuta de verdade (casa e celular na rede de casa). Gate: o
        MESMO portão do portário (/f/*) — sessão + papel admin.
        """
        if not self._portal_admin():
            return
        host = (self.headers.get("Host") or "").split(":")[0].strip()
        # Quem está no próprio servidor (ou já fala com ele pela LAN)
        # continua no host de onde veio; o resto vai para o endereço de
        # casa configurado.
        alvo = (
            f"http://{host}:8470/"
            if host in ("127.0.0.1", "localhost", "192.168.0.205")
            else self.HOMEB_LAN_URL
        )
        self.send_response(302)
        self.send_header("Location", alvo)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def homebox_identifica(self) -> None:
        """POST /homebox/identifica — enxerga a foto e devolve PROPOSTA (dono).

        Body: {"image_b64": "<base64 ou data URI>", "mime": "image/jpeg"}.
        Primeira metade do fluxo foto → identificar → cadastrar (pendência
        nº 4): NÃO grava no Homebox — guarda a foto em `data/homebox_fotos`
        (TTL de 1 h), devolve o `foto_token` que a action `homebox_criar`
        usa no 2º passo e a proposta (nome/tipo/fabricante/modelo/confiança)
        que o dono pode EDITAR antes de confirmar. O Gemini é o olho; a
        decisão de cadastro é do dono — este handler nunca chama o Homebox.
        Input ruim (base64/mime/tamanho) → 400 com o código tipado; falha
        do modelo/rede/cota → 5xx/429 honesto, sem proposta inventada.
        """
        self._require_admin()
        from core.vision_peca import (
            FOTO_MIME_EXT,
            FOTO_TTL_S,
            VisionError,
            decodificar_foto,
            guardar_foto,
            identificar_peca,
        )

        data = self._read_json(max_bytes=9 * 1024 * 1024)
        b64 = str(data.get("image_b64") or "")
        mime = str(data.get("mime") or "")
        try:
            raw, mime = decodificar_foto(b64, mime)
            resultado = identificar_peca(b64, mime)
        except VisionError as exc:
            raise APIError(400, exc.codigo, {"message": exc.mensagem}) from None
        if not resultado.get("ok"):
            codigo = str(resultado.get("error") or "visao_falhou")
            status = {
                "visao_nao_configurado": 501,
                "visao_nao_configurada": 501,
                "visao_circuito_aberto": 503,
                "visao_indisponivel": 502,
                "visao_resposta_vazia": 502,
                "visao_sem_proposta": 422,
            }.get(codigo, 502)
            if codigo == "visao_http_429":
                status = 429
            raise APIError(
                status, codigo, {"message": resultado.get("message", "")}
            )
        token = guardar_foto(raw, mime)
        self._json(200, {
            "ok": True,
            "foto_token": token,
            "proposta": resultado.get("proposta", {}),
            "modelo": resultado.get("modelo", ""),
            "latencia_s": resultado.get("latencia_s", 0),
            "ttl_s": int(FOTO_TTL_S),
            "ext": FOTO_MIME_EXT.get(mime, ".jpg"),
        })

    def ferramentas(self, nome: str, resto: Optional[str]) -> None:
        """GET/POST/PUT/DELETE /f/<nome>/* — portário atrás do login.

        A rota está em AUTH_EXEMPT_PATHS porque navegador não manda header:
        o gate é AQUI dentro (cookie od_sessao / Bearer / X-API-Key + papel
        admin). Sem credencial → 302 /auth/login; sessão sem papel admin →
        403 (o registro é aberto, jamais vira passagem livre). Cofre não
        passa pelo portão (FERRAMENTAS_SEM_PORTAO): clientes Bitwarden
        não falam cookie — o portão deles é a senha-mestra.
        """
        porta = self.FERRAMENTAS_PORTA.get(nome)
        if porta is None:
            # Fora do portário (IT Tools saiu em 22/10) ou nome inexistente.
            self._json(404, {"ok": False, "error": "ferramenta_desconhecida",
                             "ferramenta": nome})
            return
        if nome not in self.FERRAMENTAS_SEM_PORTAO and not self._portal_admin():
            return
        if not resto:
            # Sem barra final o navegador resolveria "assets/x" contra a
            # raiz (/f/assets/x → 404): normaliza para /f/<nome>/.
            self.send_response(302)
            self.send_header("Location", f"/f/{nome}/")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        caminho = (
            f"/f/{nome}{resto}"
            if nome in self.FERRAMENTAS_MANTEN_PREFIXO else resto
        )
        self._proxy_ferramenta(nome, self.FERRAMENTAS_PORTA[nome], caminho)

    def _portal_admin(self) -> bool:
        """True quando quem chamou é admin (conta do dono) no portário.

        Mesma régua do _check_api_key, mas SEM escrever 401: navegador
        precisa de redirect (302), não de JSON.
        """
        store = self.api._user_store
        token = ""
        motivo = "sem_credencial"
        auth_header = self.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:].strip()
        if not token and store is not None:
            # TODOS os od_sessao do cabeçalho: o navegador pode mandar mais
            # de um (histórico de Path/instância) — aceitar QUALQUER
            # válido; um inválido no meio não pode fechar o portão.
            for parte in self.headers.get("Cookie", "").split(";"):
                chave, _sep, valor = parte.partition("=")
                if chave.strip() != "od_sessao" or not valor.strip():
                    continue
                user = store.validate_session(valor.strip())
                if user is not None:
                    token = valor.strip()
                    break
                motivo = "sessao_invalida"
        if token and store is not None:
            user = store.validate_session(token)
            if user is not None:
                self._current_user = user
                self._auth_via = "session"
                if self._role() == "admin":
                    return True
                # Conta comum logada: 403 (já é quem diz ser — jogar para o
                # login seria loop de "logado sem acesso").
                self._json(403, {"ok": False, "error": "acesso_negado"})
                return False
            motivo = "sessao_invalida"
        provided = self.headers.get("X-API-Key", "")
        if provided and store is not None:
            user = store.login_with_api_key(provided)
            if user is not None:
                self._current_user = user
                self._auth_via = "api_key"
                if self._role() == "admin":
                    return True
        expected = self.api.config.api_key
        if expected and provided and hmac.compare_digest(provided, expected):
            self._auth_via = "server_key"  # chave de operador = admin
            return True
        # Sem credencial: portão fechado e direção para a página de login
        # DE VERDADE (o /chat tem o formulário; /auth/login é só rota de
        # API e devolveria 405 para navegador). O ?next devolve o dono à
        # ferramenta que ele pediu depois de digitar a senha.
        log.info("Portário: redirecionando para o login",
                 path=urlsplit(self.path).path, motivo=motivo)
        self.send_response(302)
        self.send_header(
            "Location",
            "/chat?next=" + quote(urlsplit(self.path).path, safe="/"),
        )
        self.send_header("Content-Length", "0")
        self.end_headers()
        return False

    def _proxy_ferramenta(self, nome: str, porta: int, caminho: str) -> None:
        """Repassa para 127.0.0.1:<porta> e devolve a resposta ao navegador.

        http.client de propósito: ele NÃO segue redirect sozinho — o 3xx do
        backend chega ao navegador com Location reescrito para o portário
        (/f/<nome>/...), porque o backend acha que vive na raiz. Corpo vai
        em blocos de 64 KB (download da Caixa não estoura RAM); só quando o
        backend não manda Content-Length é que se lê tudo (raríssimo aqui).
        """
        query = urlsplit(self.path).query
        alvo = caminho + (f"?{query}" if query else "")
        corpo: Optional[bytes] = None
        tamanho = self.headers.get("Content-Length", "")
        if tamanho.isdigit():
            corpo = self.rfile.read(int(tamanho))
        # WebSocket (notificações do Cofre): o upgrade pede connection/
        # upgrade — justamente os headers que o hop-by-hop manda jogar
        # fora; neste caso eles SÃO o pedido e seguem adiante.
        eh_ws = "websocket" in self.headers.get("Upgrade", "").lower()
        proibidos = (
            self._PROXY_HOP_A_HOP - {"connection", "upgrade"}
            if eh_ws else self._PROXY_HOP_A_HOP
        )
        cabecalhos = {
            chave: valor
            for chave, valor in self.headers.items()
            if chave.lower() not in proibidos
        }
        cabecalhos["Host"] = f"127.0.0.1:{porta}"
        cookie_caixa = None
        if nome == "caixa":
            cookie_caixa = self._caixa_login_automatico(cabecalhos)
        conn = http.client.HTTPConnection("127.0.0.1", porta, timeout=120)
        try:
            try:
                conn.request(self.command, alvo, body=corpo,
                             headers=cabecalhos)
                resp = conn.getresponse()
            except (http.client.HTTPException, OSError, TimeoutError) as exc:
                log.warn("Portário: ferramenta fora do ar",
                         ferramenta=nome, erro=str(exc)[:160])
                self._json(502, {"ok": False,
                                 "error": "ferramenta_indisponivel",
                                 "ferramenta": nome})
                return
            self.send_response(resp.status)
            # HTML das SPA que acham que vivem na raiz: reescreve os
            # caminhos absolutos (e o <base href="/"> do FlatNotes) para
            # /f/<nome>/ — sem isso o navegador pede /assets/... no site
            # e a tela fica branca (repro headless provou: Caderno e IT
            # Tools, 22/10). Só texto puro; resposta comprimida passa crua.
            reescreve = (
                resp.status == 200
                and nome not in self.FERRAMENTAS_MANTEN_PREFIXO
                and "text/html" in resp.getheader("Content-Type", "")
                and not resp.getheader("Content-Encoding")
            )
            if reescreve:
                inteiro = resp.read()
                if len(inteiro) <= 1_048_576:   # shell de SPA cabe fácil
                    extras = ""
                    if cookie_caixa:
                        # SPA do FileBrowser só reconhece o JWT no
                        # localStorage — injeta no shell (fonte protegida
                        # pelo portão; no-store, não vaza por cache).
                        extras = ('<script>try{localStorage.setItem'
                                  '("jwt","' + cookie_caixa[5:]
                                  + '")}catch(e){}</script>')
                    inteiro = self._reescreve_html_ferramenta(
                        inteiro, nome, extras)
                else:
                    reescreve = False           # gigante: passa cru
            for chave, valor in resp.getheaders():
                baixo = chave.lower()
                if baixo in self._PROXY_HOP_A_HOP and not (
                    resp.status == 101
                    and baixo in ("connection", "upgrade")
                ):
                    continue
                if reescreve and baixo == "content-length":
                    # o corpo novo manda no tamanho (reescrito abaixo).
                    continue
                if (baixo == "location" and valor.startswith("/")
                        and not valor.startswith(f"/f/{nome}")):
                    # Backend acha que vive na raiz ("/login..."): ganha o
                    # caminho do portário. Quem já manda prefixado (baseurl
                    # nativo /f/caixa, DOMAIN /f/cofre) passa direto.
                    valor = f"/f/{nome}{valor}"
                self.send_header(chave, valor)
            if cookie_caixa:
                # Navegador ganha o cookie escopado na Caixa: a partir da
                #qui o FileBrowser recebe o login em todo pedido.
                self.send_header(
                    "Set-Cookie",
                    f"{cookie_caixa}; Path=/f/caixa; HttpOnly; "
                    f"SameSite=Lax")
            if resp.status == 101:
                # 101 Switching Protocols: daqui em diante são bytes crus
                # (frames WebSocket) — relé nos dois sentidos até fechar.
                self.end_headers()
                self._rele_websocket(conn)
                return
            if reescreve:
                self.send_header("Content-Length", str(len(inteiro)))
                self.end_headers()
                self.wfile.write(inteiro)
                return
            cl = resp.getheader("Content-Length")
            if cl is not None:
                self.send_header("Content-Length", cl)
                self.end_headers()
                while True:
                    bloco = resp.read(65536)
                    if not bloco:
                        break
                    self.wfile.write(bloco)
            else:
                inteiro = resp.read()
                self.send_header("Content-Length", str(len(inteiro)))
                self.end_headers()
                self.wfile.write(inteiro)
        finally:
            conn.close()

    def _caixa_login_automatico(self, cabecalhos: dict) -> Optional[str]:
        """Login automático do FileBrowser — praticidade (pedido 22/10).

        O dono não quer senha extra em ferramenta nenhuma ("se for ter
        que digitar senha não vou querer"): sem o cookie auth do
        FileBrowser no pedido, o portário loga server-side (credencial só
        no .env + cofre), devolve o cookie ao navegador E usa no pedido
        atual. O JWT vale horas — quando vencer, o próximo pedido loga de
        novo sozinho. Só roda DEPOIS do portão da sessão (quem chega aqui
        já é o dono), então não vira ampulheta de brute force.
        """
        senha = os.environ.get("OD_FILEBROWSER_PASSWORD", "")
        if not senha:
            return None
        atual = cabecalhos.get("Cookie", "")
        if re.search(r"(^|;)\s*auth=", atual):
            return None
        porta = self.FERRAMENTAS_PORTA["caixa"]
        usuario = os.environ.get("OD_FILEBROWSER_USER", "admin")
        conn = http.client.HTTPConnection("127.0.0.1", porta, timeout=15)
        try:
            corpo = json.dumps(
                {"username": usuario, "password": senha}
            ).encode("utf-8")
            conn.request(
                "POST", "/api/login", body=corpo,
                headers={"Content-Type": "application/json",
                         "Host": f"127.0.0.1:{porta}"})
            resp = conn.getresponse()
            bruto = resp.read().decode("utf-8", "replace").strip()
            if resp.status != 200 or not bruto:
                log.warn("Caixa: login automático recusado",
                         status=resp.status)
                return None
            # Contrato do FileBrowser v2 (apurado ao vivo, 22/10): o JWT
            # vem NO CORPO (text/plain) — não existe Set-Cookie no login.
            par = f"auth={bruto}"
            cabecalhos["Cookie"] = f"{atual}; {par}" if atual else par
            return par
        except (http.client.HTTPException, OSError, TimeoutError) as exc:
            log.warn("Caixa: login automático fora do ar",
                     erro=str(exc)[:120])
        finally:
            conn.close()
        return None

    def _reescreve_html_ferramenta(self, bruto: bytes, nome: str,
                                   extras: str = "") -> bytes:
        """HTML das SPA apontando para /f/<nome>/ em vez da raiz.

        Dois defeitos reais (repro headless, 22/10): o FlatNotes publica
        `<base href="/" />` — TODO URL relativo dele resolve contra a raiz
        do site (tela branca no Caderno); o IT Tools referenciava
        `/assets/...` absoluto. Regex só em atributo (src/href/action) e
        nunca em //protocolo nem em /f/... (que já é do portário).
        `extras` entra antes de </body> (ex.: o JWT do FileBrowser, que
        a SPA só aceita pelo localStorage).
        """
        html = bruto.decode("utf-8", "replace")
        prefixo = f"/f/{nome}/"
        html = re.sub(
            r'(<base\b[^>]*?href\s*=\s*["\'])/(["\'])',
            rf"\g<1>{prefixo}\g<2>", html, count=1)
        html = re.sub(
            r'\b(src|href|action)(\s*=\s*["\'])/(?!/|f/)',
            rf"\g<1>\g<2>{prefixo}", html)
        if extras:
            # Fonte só chega aqui atrás do portão (cookie od_sessao) — é
            # o MESMO JWT que o cookie do navegador carrega, em outro
            # suporte (a SPA do FileBrowser não lê cookie, lê localStorage).
            marca = "</body>"
            html = (html.replace(marca, extras + marca, 1)
                    if marca in html else html + extras)
        return html.encode("utf-8")

    def _rele_websocket(self, conn: http.client.HTTPConnection) -> None:
        """Relé cru cliente↔backend depois do 101 (WebSocket).

        O BaseHTTPRequestHandler não fala WebSocket, mas o socket já
        entregou o handshake — basta passar bytes adiante nos dois
        sentidos até qualquer lado fechar. Suficiente para o canal de
        notificações do Cofre (frames não são inspecionados).
        """
        traseira = conn.sock
        if traseira is None:  # pragma: sem cobertura — defensivo
            return
        traseira.settimeout(None)
        self.connection.settimeout(None)
        parado = threading.Event()

        def bom(lado_de, lado_para) -> None:
            try:
                while not parado.is_set():
                    bloco = lado_de.recv(65536)
                    if not bloco:
                        break
                    lado_para.sendall(bloco)
            except OSError:
                pass
            finally:
                parado.set()
                for lado in (lado_de, lado_para):
                    try:
                        lado.close()
                    except OSError:
                        pass

        t1 = threading.Thread(
            target=bom, args=(self.connection, traseira), daemon=True)
        t2 = threading.Thread(
            target=bom, args=(traseira, self.connection), daemon=True)
        t1.start()
        t2.start()
        t1.join()
        t2.join()

    # -- Admin — gestão de contas (papel admin, 403 para os demais) ---------

    def _require_owner_page(self) -> None:
        """Gate de páginas HTML INTERNAS do dono (site_admin/).

        Diferente dos endpoints de dados, isto é navegado pelo browser (link
        clicado no /admin) — browser não manda header, então o token da
        sessão também é aceito na query `?t=<token>`; o /admin monta o link
        já com o token guardado no navegador.

        Só passa quem tem sessão de DONO (o _role() devolve admin apenas
        para o username do dono). Nega também para conta de usuário comum.

        Exceção herdada de _check_api_key: sem UserStore E sem OD_API_KEY a
        auth está explicitamente desligada (dev local) — aí segue liberado,
        como o resto do painel.
        """
        store = self.api._user_store
        if store is None and not self.api.config.api_key:
            return
        token = ""
        auth_header = self.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:].strip()
        if not token:
            query = parse_qs(urlsplit(self.path).query)
            token = (query.get("t") or [""])[0].strip()
        user = store.validate_session(token) if (store is not None and token) else None
        if user is None:
            raise APIError(401, "acesso_restrito")
        self._current_user = user
        self._auth_via = "session"
        if self._role() != "admin":
            log.warn(
                "Acesso à página interna negado (não é o dono)",
                autenticado=user.username,
                path=urlsplit(self.path).path,
            )
            raise APIError(403, "acesso_negado")

    def admin_google_apis(self) -> None:
        """GET /admin/google/apis — habilitar as 3 APIs no projeto Google.

        Página interna do dono: saiu de /site/ (acessível sem credencial)
        e passou a exigir conta de dono — v. _require_owner_page().
        """
        self._require_owner_page()
        self._serve_site_file("google_apis.html", DEFAULT_SITE_ADMIN_DIR)

    def admin_google_auth(self) -> None:
        """GET /admin/google/auth — autorizar o OAuth (Drive/Agenda/Gmail).

        Página interna do dono: saiu de /site/ (acessível sem credencial e
        pelo Funnel público) e passou a exigir conta de dono — v.
        _require_owner_page(). Vazava IP local, client_id e caminho do token.
        """
        self._require_owner_page()
        self._serve_site_file("google_auth.html", DEFAULT_SITE_ADMIN_DIR)

    def _require_admin(self) -> None:
        """403 para quem NÃO é admin (dono pela OD_API_KEY/sessão própria).

        Com auth desligada (dev local sem api_key), o papel resolve admin —
        preserva o uso local sem bloquear o painel.
        """
        if self._role() != "admin":
            log.warn(
                "Acesso admin negado",
                autenticado=(
                    self._current_user.username
                    if self._current_user is not None else "-"
                ),
                path=urlsplit(self.path).path,
            )
            raise APIError(403, "acesso_negado")

    def _admin_store(self) -> Any:
        self._require_admin()
        return self._user_store_or_503()

    def admin_users(self) -> None:
        """GET /admin/users — lista contas com uso real (admin).

        Junto de cada conta: sessões ativas e o MESMO agregado de histórico
        que o /history/{user_id}/stats devolve para cada balde — inclusive
        baldes legados sem conta (app, web, ids do Telegram), porque quem
        conversa sem login também ocupa o banco.
        """
        store = self._admin_store()
        orch = self.api.orchestrator
        hist_stats = (
            orch.history.stats() if orch is not None and orch.history is not None
            else {"per_user": {}}
        )
        per_user = hist_stats.get("per_user", {})
        users = []
        for row in store.list_users():
            uid = row["username"]
            usage = per_user.get(uid, {})
            users.append({
                "id": row["id"],
                "username": uid,
                "email": row["email"],
                "created_at": row["created_at"],
                "sessions": store.count_sessions(row["id"]),
                "messages": usage.get("messages", 0),
                "conversations": usage.get("conversations", 0),
                # 23/10 (frente C): papel da conta p/ o seletor do painel.
                "role": (row["role"] or "user") if "role" in row.keys() else "user",
                # A UI usa para inibir reset/remoção da conta do dono.
                "owner": self._is_owner_username(uid),
            })
        # Baldes sem conta (app/web/Telegram legado) — visíveis para o admin
        # decidir limpar, e para o total de mensagens bater com o banco.
        orfaos = sorted(
            (name for name in per_user if name not in {
                u["username"] for u in users
            }),
        )
        buckets = [
            {
                "user_id": name,
                "messages": per_user.get(name, {}).get("messages", 0),
            }
            for name in orfaos
        ]
        self._json(200, {
            "ok": True,
            "users": users,
            "legacy_buckets": buckets,
            "total": len(users),
        })

    def _admin_target(self, username: str) -> tuple[Any, Any]:
        """Resolve a conta alvo do admin. 404 quando não existe.

        O dono NÃO pode ser alvo: é a conta da OD_API_KEY — removê-la/resetar
        por engano derrubaria o operador de fora do painel.
        """
        store = self._admin_store()
        target = store.get_user_by_username(unquote(username).strip())
        if target is None:
            raise APIError(404, "usuario_inexistente")
        if self._is_owner_username(target.username):
            raise APIError(403, "dono_nao_removivel")
        return store, target

    def admin_reset_password(self, username: str) -> None:
        """POST /admin/users/{username}/password — reset da senha pelo admin.

        Body: {"new_password": ...}. Sem a senha atual (admin não tem): o
        reset é para "esqueci minha senha", não para troca do dia a dia. Mata
        todas as sessões da conta — token antigo não continua valendo.
        """
        store, target = self._admin_target(username)
        data = self._read_json()
        new = str(data.get("new_password") or "").strip()
        if len(new) < 6:
            raise APIError(400, "senha_deve_ter_pelo_menos_6_caracteres")
        store._db.execute(
            "UPDATE pessoas SET password_hash = ? WHERE id = ?",
            (_hash_password(new), target.id),
        )
        sessions_killed = store.logout_all(target.id)
        log.info(
            "Senha resetada pelo admin",
            alvo=target.username,
            sessoes=int(sessions_killed),
        )
        self._json(200, {
            "ok": True,
            "user": target.username,
            "sessions_closed": int(sessions_killed),
        })

    def admin_delete_user(self, username: str) -> None:
        """DELETE /admin/users/{username} — remove a conta (admin).

        Sessões e vínculo do Telegram morrem junto. O histórico de conversas
        NÃO é apagado aqui: balde é separado e o admin usa o botão de
        limpar histórico quando quiser removê-lo também.
        """
        store, target = self._admin_target(username)
        store.delete_user(target.id)
        log.info("Conta removida pelo admin", alvo=target.username)
        self._json(200, {"ok": True, "user": target.username})

    def admin_set_role(self, username: str) -> None:
        """PUT /admin/users/{username}/role — atribui papel a uma conta (admin).

        Body: {"role": "user"|"familia"} (PAPEIS_CONTA_VALIDOS). O papel
        `admin` NÃO é atribuível por aqui — o dono é o OD_OWNER_USERNAME e a
        coluna `role` não concede admin (uma conta comum jamais vira admin
        pelo painel). `familia` = leitura + ligar/desligar aparelhos e luzes
        (frente C, 23/10).

        O dono não pode ser alvo (`_admin_target`): o papel dele é sempre
        admin, resolvido pelo OD_OWNER_USERNAME.
        """
        store, target = self._admin_target(username)
        data = self._read_json()
        papel = str(data.get("role") or "").strip().lower()
        if papel not in PAPEIS_CONTA_VALIDOS:
            raise APIError(
                400, f"papel_invalido: {papel!r} (use um de {PAPEIS_CONTA_VALIDOS})"
            )
        store.set_role(target.id, papel)
        log.info("Papel atribuído pelo admin", alvo=target.username, role=papel)
        self._json(200, {"ok": True, "user": target.username, "role": papel})

    def supervision(self) -> None:
        """GET /supervision — estado dos loops do núcleo (quedas e reinícios).

        Cada loop do modo all é isolado pelo launcher (`_supervise`): uma
        falha não derruba o core. Este endpoint expõe o MESMO estado que o
        check "loops" do /health degrada e que a sonda `_check_loops` do
        notifier alerta — para o app mostrar sem depender do Telegram.

        `ok=false` e `status=degraded` significam "loop caiu dentro da
        janela" (o core segue de pé); passada a janela, volta a ok sozinho.
        """
        registro = get_supervision()
        loops = registro.evaluate()
        degradados = [item["name"] for item in loops if item["degraded"]]
        self._json(200, {
            "ok": not degradados,
            "status": "degraded" if degradados else "up",
            "window_s": registro.degraded_window_s,
            "degraded": degradados,
            "restarts": sum(int(item["restarts"]) for item in loops),
            "loops": loops,
            "ts": time.time(),
        })

    def push_test(self) -> None:
        """POST /push/test — notificação de teste para todos os aparelhos.

        Body opcional: {"title": str, "body": str}. Responde 503 quando o
        push está desligado (sem credencial) — é o teste de ponta a ponta.
        """
        push = self._push_service()
        if not push.enabled:
            raise APIError(
                503, f"push_desligado: {push.sender.reason or 'sem credencial'}"
            )
        data = self._read_json()
        result = push.test(
            str(data.get("title") or "Teste OD"),
            str(data.get("body") or "Push funcionando 🎉"),
        )
        self._json(200, {"ok": bool(result.get("ok")), **result})

    def transcribe(self) -> None:
        handler = self.api.config.stt
        if handler is None:
            raise APIError(
                501,
                "STT não configurado — transcrição real é a Fase 6.3 "
                "(tools/audio/stt.py)",
            )
        data = self._read_json()
        audio_b64 = data.get("audio_b64")
        if not audio_b64:
            raise APIError(400, "audio_b64_obrigatorio")
        try:
            audio = base64.b64decode(audio_b64, validate=True)
        except (ValueError, TypeError) as exc:
            raise APIError(400, "audio_b64_invalido") from exc
        text = handler(audio) or ""
        self._json(200, {"ok": bool(text), "text": text})

    def tts(self) -> None:
        handler = self.api.config.tts
        if handler is None:
            raise APIError(
                501,
                "TTS não configurado — síntese real é a Fase 6.4 "
                "(tools/audio/tts.py)",
            )
        data = self._read_json()
        text = str(data.get("text") or "").strip()
        if not text:
            raise APIError(400, "text_obrigatorio")
        audio = handler(text)
        if not audio:
            raise APIError(502, "sintese_falhou")
        self._json(
            200,
            {
                "ok": True,
                "audio_b64": base64.b64encode(audio).decode("ascii"),
                "bytes": len(audio),
            },
        )

    def radio_webhook(self, token: str) -> None:
        """POST /radio/webhook/{token} — AzuraCast → locução da rádio.

        O AzuraCast dispara quando a música muda (trigger song_changed)
        com o payload do Now Playing; o od-core monta a fala (frases do
        banco + notícia/hora/clima do legado) e grava o MP3 que a
        estação passa a tocar.

        Gate: token secreto no path (hmac.compare_digest) — o AzuraCast
        não envia X-API-Key, então a rota vive em AUTH_EXEMPT_PATHS e o
        segredo é conferido AQUI (mesmo desenho de /f/<ferramenta>).
        Token errado ou rádio não configurada → 404 (a rota não existe
        para quem não sabe o segredo).
        """
        esperado = self.api.config.radio_token
        if not esperado or not hmac.compare_digest(str(token), esperado):
            raise APIError(404, "not_found")
        handler = self.api.config.radio
        if handler is None:
            raise APIError(503, "radio_indisponivel")
        data = self._read_json()
        try:
            resultado = handler(data)
        except Exception as exc:  # pragma: no cover — handler plugado
            raise APIError(502, f"radio_falhou: {exc}") from exc
        if resultado.get("status") != "ok":
            self._json(502, {"ok": False, **resultado})
            return
        self._json(200, {"ok": True, **resultado})

    def meta_verify(self) -> None:
        """GET /webhook/meta — verificação do webhook no painel da Meta.

        A Meta manda `hub.mode=subscribe`, `hub.verify_token` e
        `hub.challenge`; a resposta tem de ser o challenge em texto puro.
        Gate: o verify token do painel == OD_META_VERIFY_TOKEN (constante
        `config.meta_verify_token`, comparação em tempo constante). Sem
        token configurado ou token errado → 403.
        """
        from integrations import meta as meta_mod

        query = parse_qs(urlsplit(self.path).query)
        modo = (query.get("hub.mode") or [""])[0]
        token = (query.get("hub.verify_token") or [""])[0]
        desafio = (query.get("hub.challenge") or [""])[0]
        resposta = meta_mod.verificar(
            modo, token, desafio, self.api.config.meta_verify_token
        )
        if resposta is None:
            raise APIError(403, "meta_verificacao_invalida")
        self._text(200, resposta)

    def meta_webhook(self) -> None:
        """POST /webhook/meta — mensagens do WhatsApp → orquestrador.

        A Meta não manda X-API-Key: o gate é a assinatura
        `X-Hub-Signature-256` (HMAC do corpo cru com o app secret). Sem
        handler plugado (sem credencial) → 503; assinatura inválida → 403.
        O corpo é lido cru AQUI (o `_read_json` perderia os bytes que a
        assinatura cobre).
        """
        import json as _json_mod

        from integrations import meta as meta_mod

        handler = self.api.config.meta
        if handler is None:
            raise APIError(503, "meta_indisponivel")
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            raise APIError(400, "corpo_vazio")
        if length > self.api.config.max_body_bytes:
            raise APIError(413, "body_too_large")
        cru = self.rfile.read(length)
        if not meta_mod.assinatura_valida(
            cru, self.headers.get("X-Hub-Signature-256"),
            self.api.config.meta_app_secret,
        ):
            raise APIError(403, "meta_assinatura_invalida")
        try:
            payload = _json_mod.loads(cru.decode("utf-8"))
        except (UnicodeDecodeError, _json_mod.JSONDecodeError) as exc:
            raise APIError(400, f"json_invalido: {exc}") from exc
        if not isinstance(payload, dict):
            raise APIError(400, "esperado objeto JSON")
        try:
            resultado = handler(payload)
        except Exception as exc:  # pragma: no cover — handler plugado
            raise APIError(502, f"meta_falhou: {exc}") from exc
        self._json(200, {"ok": True, **resultado})

    def _historico_existe(self, uid: str) -> bool:
        """True quando o `user_id` é uma CONTA ou um balde com mensagens.

        404 é só para nome que **não é de ninguém** (`/history/jonas` digitado
        errado). Conta recém-criada responde 200 com zero mensagens — e também
        quem acabou de apagar o próprio histórico (a conta existe) —, senão a
        tela de histórico vazio viraria erro.

        Sem `UserStore` (dev local) não há como dizer que um nome é de alguém:
        o comportamento antigo (sempre 200) permanece.
        """
        store = self.api._user_store
        if store is None:
            return True
        try:
            if store.get_user_by_username(uid) is not None:
                return True
        except Exception:  # pragma: no cover — store indisponível
            return True
        orch = self.api.orchestrator
        if orch is None or orch.history is None:  # pragma: no cover — 501 antes
            return True
        return bool(orch.history.stats(user_id=uid).get("per_user"))

    def history_delete(self, user_id: str) -> None:
        orch = self.api.orchestrator
        if orch is None or orch.history is None:
            raise APIError(501, "historico_indisponivel")
        uid = self._check_owner(user_id)
        if not self._historico_existe(uid):
            raise APIError(404, "historico_inexistente")
        removed = orch.history.clear(uid)
        self._json(
            200,
            {"ok": True, "user_id": uid, "removed": removed},
        )

    def _registry_store_or_503(self) -> Any:
        """RegistryStore ou 503 (banco de peças desligado)."""
        self._require_admin()
        store = self.api._registry
        if store is None:
            raise APIError(503, "registry_indisponivel")
        return store

    def admin_registry_create(self) -> None:
        """POST /admin/registry — cadastra peça no Registro Mestre (dono).

        Body: {"name": str (obrig.), "kind": "exclusiva"|"publica",
        "frente"?: str (2–4 letras, padrão PROD), "tipo"?: str (padrão PE),
        "collection"?: str, "engraved_code"?: str, "price_brl"?: float,
        "notes"?: str}. Gera o public_id canônico FRENTE-TIPO-AAAA-NNNN
        (ex.: NV-SJ-2026-0001); exclusiva sem código gravado ganha um
        curto auto-gerado (NV-ABI-7F3A).

        Frente NV (ciclo fechado, 16/10): coleção OBRIGATÓRIA e precisa
        existir ABERTA — 400 colecao_obrigatoria_nv / colecao_ausente /
        colecao_encerrada (peça não entra em ciclo já encerrado).
        """
        store = self._registry_store_or_503()
        data = self._read_json() if self._has_body() else {}
        if not isinstance(data, dict):
            raise APIError(400, "body_invalido")
        try:
            item = store.create(
                name=data.get("name", ""),
                kind=data.get("kind", ""),
                frente=data.get("frente"),
                tipo=data.get("tipo"),
                collection=data.get("collection"),
                engraved_code=data.get("engraved_code"),
                price_brl=data.get("price_brl"),
                notes=data.get("notes"),
            )
        except ValueError as exc:
            raise APIError(400, str(exc))
        self._json(201, {"ok": True, "peca": self._registry_admin_view(item)})

    def admin_registry_list(self) -> None:
        """GET /admin/registry — lista todas as peças (dono; com preço)."""
        store = self._registry_store_or_503()
        itens = [self._registry_admin_view(i) for i in store.list_all()]
        self._json(200, {"ok": True, "total": len(itens), "pecas": itens})

    def admin_registry_collection_create(self) -> None:
        """POST /admin/registry/collections — ABRE um ciclo (dono).

        Body: {"name": str}. Erros: 400 colecao_nome_invalido (3–40,
        letras/números/espaço) e 400 colecao_ja_existe (não existe
        "reabrir" ciclo velho — um nome = um ciclo, para sempre).
        """
        store = self._registry_store_or_503()
        data = self._read_json() if self._has_body() else {}
        if not isinstance(data, dict):
            raise APIError(400, "body_invalido")
        try:
            col = store.criar_colecao(data.get("name", ""))
        except ValueError as exc:
            raise APIError(400, str(exc))
        self._json(201, {"ok": True,
                         "colecao": {"name": col["name"], "ciclo": "aberta",
                                     "criada_em": col["created_at"],
                                     "encerrada_em": None}})

    def admin_registry_collection_close(self, nome: str) -> None:
        """POST /admin/registry/collections/{nome}/encerrar — fecha o ciclo
        PARA SEMPRE (dono; PROTOCOLO_NV: "uma vez Encerrada, nunca é
        reeditada"). Não existe rota de reabrir/renomear/apagar — só de
        encerrar, e só uma vez: 400 colecao_ja_encerrada na segunda.

        Erros: 404 colecao_inexistente, 400 colecao_ja_encerrada.
        """
        store = self._registry_store_or_503()
        try:
            col = store.encerrar_colecao(unquote(nome))
        except ValueError as exc:
            if str(exc) == "colecao_inexistente":
                raise APIError(404, str(exc))
            raise APIError(400, str(exc))
        self._json(200, {"ok": True,
                         "colecao": {"name": col["name"], "ciclo": "encerrada",
                                     "criada_em": col["created_at"],
                                     "encerrada_em": col["closed_at"]}})

    @staticmethod
    def _registry_admin_view(item: dict[str, Any]) -> dict[str, Any]:
        """Item admin sem o HASH da posse (o hash é interno; vira só
        `tem_posse` para o painel mostrar que já existe QR emitido)."""
        view = {k: v for k, v in item.items() if k != "posse_code_hash"}
        view["tem_posse"] = bool(item.get("posse_code_hash"))
        return view

    def admin_registry_update(self, public_id: str) -> None:
        """PUT /admin/registry/{public_id} — atualiza uma peça (dono).

        Body: campos de whitelist (name, collection, kind, status,
        price_brl, owner_username, notes, engraved_code). Status
        "registrada" exige dono (owner_username); voltar DE registrada
        (estoque/vendida) exige `posse_code` — a prova secreta da
        Etapa 4 (sem ela: 400 registro_pendente_codigo_secreto).
        """
        store = self._registry_store_or_503()
        data = self._read_json() if self._has_body() else {}
        if not isinstance(data, dict):
            raise APIError(400, "body_invalido")
        try:
            item = store.update(public_id, **data)
        except ValueError as exc:
            raise APIError(400, str(exc))
        if item is None:
            raise APIError(404, "peca_inexistente")
        self._json(200, {"ok": True, "peca": self._registry_admin_view(item)})

    def admin_registry_delete(self, public_id: str) -> None:
        """DELETE /admin/registry/{public_id} — remove uma peça (dono).

        Limpeza de cadastros (ex.: peças de teste) — a remoção some também
        da consulta pública.
        """
        store = self._registry_store_or_503()
        if not store.delete(public_id):
            raise APIError(404, "peca_inexistente")
        self._json(200, {"ok": True, "removida": str(public_id).strip().upper()})

    def admin_registry_photo(self, public_id: str) -> None:
        """POST /admin/registry/{public_id}/photo — envia a foto da peça (dono).

        Body: {"image_b64": "<base64 ou data URI>", "mime": "image/jpeg"}.
        Tamanho máximo 6 MB de binário (o painel já reduz para ~700-900 px
        no navegador antes de enviar). Substitui a foto anterior.
        """
        store = self._registry_store_or_503()
        data = self._read_json(max_bytes=9 * 1024 * 1024)
        b64 = str(data.get("image_b64") or "")
        if "," in b64 and b64.strip().startswith("data:"):
            b64 = b64.split(",", 1)[1]  # data:image/jpeg;base64,XXXX
        if not b64:
            raise APIError(400, "image_b64_obrigatorio")
        try:
            raw = base64.b64decode(b64, validate=True)
        except Exception as exc:
            raise APIError(400, "base64_invalido") from exc
        try:
            store.save_photo(public_id, raw, data.get("mime", ""))
        except ValueError as exc:
            raise APIError(
                404 if str(exc) == "peca_inexistente" else 400, str(exc)
            )
        self._json(200, {"ok": True,
                         "photo": f"/registry/{str(public_id).strip().upper()}/photo"})

    def admin_registry_posse(self, public_id: str) -> None:
        """POST /admin/registry/{public_id}/posse — gera/regenera o código (QR).

        Etapa 4: o código sai em claro na resposta (o dono imprime no
        cartão); o banco guarda só o sha256. Regenerar invalida o
        anterior na hora (cartão perdido → código novo, o antigo não
        registra mais). Peça `publica` responde 400 publica_sem_posse.
        """
        store = self._registry_store_or_503()
        try:
            gero = store.gerar_posse(public_id)
        except ValueError as exc:
            raise APIError(
                404 if str(exc) == "peca_inexistente" else 400, str(exc)
            )
        self._json(201, {
            "ok": True,
            "codigo_posse": gero["codigo_posse"],
            "regenerado": gero["regenerado"],
            "public_id": gero["public_id"],
            "url": self._posse_url(gero["codigo_posse"]),
        })

    def admin_registry_qr(self, public_id: str) -> None:
        """GET /admin/registry/{public_id}/posse/qr?codigo=POSSE-… — SVG do QR.

        O código vem na query porque o banco guarda SÓ o hash (não dá
        para re-renderizar do nada); ele precisa bater com o hash da
        peça (?codigo= errado → 400 posse_invalida). QR aponta para a
        página de verificação com o código embutido — o comprador lê
        (câmera do celular) e cola no app. Lib `qrcode` (requirements);
        ausente → 503 qr_indisponivel sem derrubar nada (padrão da casa).
        """
        store = self._registry_store_or_503()
        item = store.get(public_id)
        if item is None:
            raise APIError(404, "peca_inexistente")
        query = parse_qs(urlsplit(self.path).query)
        codigo = str(query.get("codigo", [""])[0] or "")
        if not store.posse_valida(item, codigo):
            raise APIError(400, "posse_invalida")
        try:
            import qrcode
            from qrcode.image.svg import SvgPathImage
        except ImportError as exc:  # pragma: no cover — dep ausente
            raise APIError(503, "qr_indisponivel") from exc
        qr = qrcode.QRCode(
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=10,
            border=2,
        )
        qr.add_data(self._posse_url(codigo))
        qr.make(fit=True)
        imagem = qr.make_image(image_factory=SvgPathImage)
        buffer = io.BytesIO()
        imagem.save(buffer)
        svg = buffer.getvalue()
        self.send_response(200)
        self._send_cors()
        self.send_header("Content-Type", "image/svg+xml; charset=utf-8")
        self.send_header("Content-Length", str(len(svg)))
        self.send_header("Cache-Control", "no-store")  # código é secreto
        self.end_headers()
        self.wfile.write(svg)

    def _posse_url(self, codigo_posse: str) -> str:
        """URL absoluta que o QR carrega (página pública de verificação)."""
        base = str(self.api.config.public_url or "").rstrip("/")
        return f"{base}/site/verificacao.html?posse={codigo_posse}"

    def admin_registry_chat_delete(self, public_id: str, msg_id: str) -> None:
        """DELETE /admin/registry/{public_id}/chat/{msg_id} — moderação (dono)."""
        store = self._registry_store_or_503()
        try:
            mid = int(msg_id)
        except ValueError as exc:
            raise APIError(400, "msg_id_invalido") from exc
        if store.get(public_id) is None:
            raise APIError(404, "peca_inexistente")
        if not store.chat_delete(public_id, mid):
            raise APIError(404, "mensagem_inexistente")
        self._json(200, {"ok": True, "removida": mid})

    # ------------------------------------------------------------------#
    # Fila de downloads resumable (Parte D do NOMAD, 2026-10-14)        #
    # ------------------------------------------------------------------#
    def _downloads_or_503(self) -> Any:
        fila = self.api.config.downloads
        if fila is None:
            raise APIError(503, "downloads_indisponivel")
        return fila

    def _task_queue_or_503(self) -> Any:
        """Valida TaskQueue (R1) ou levanta 503."""
        tq = self.api.config.task_queue
        if tq is None:
            raise APIError(503, "task_queue_indisponivel")
        return tq

    def admin_downloads_create(self) -> None:
        """POST /admin/downloads — enfileira; dedup devolve 200 (não 201).

        Body: {"url": "https://…/peso.gguf", "destino"?: "sub/peso.gguf"}
        """
        self._require_admin()
        fila = self._downloads_or_503()
        data = self._read_json() if self._has_body() else {}
        if not isinstance(data, dict):
            raise APIError(400, "body_invalido")
        try:
            job, criado = fila.enqueue(
                str(data.get("url") or ""), str(data.get("destino") or ""),
                str(data.get("sha256") or ""),
                priority=str(data.get("priority") or "normal"),
            )
        except ValueError as exc:
            raise APIError(400, str(exc)) from exc
        self._json(201 if criado else 200,
                   {"ok": True, "job": job.para_dict(),
                    "duplicado": not criado})

    def admin_downloads_list(self) -> None:
        """GET /admin/downloads — fila inteira (FIFO) + resumo."""
        self._require_admin()
        fila = self._downloads_or_503()
        self._json(200, {"ok": True, "jobs": fila.lista(),
                         "resumo": fila.snapshot()})

    def admin_downloads_events(self) -> None:
        """GET /admin/downloads/events — SSE do progresso ao vivo.

        Abre com um evento `snapshot` (fila inteira); depois vêm
        `estado`/`progresso`/`removido` a cada transição. `: ping` quando
        15 s passam sem eventos (keepalive atrás de proxy — enquanto há
        progresso, o próprio fluxo já mantém o canal vivo). O loop sai em
        ~1 s quando o servidor encerra (stop()) e na primeira escrita
        falha quando o cliente foi embora.
        """
        self._require_admin()
        fila = self._downloads_or_503()
        eventos, cancela = fila.subscribe()
        try:
            self.send_response(200)
            self._send_cors()
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            self._sse({"evento": "snapshot", "jobs": fila.lista(),
                       "resumo": fila.snapshot()})
            ultimo = time.time()
            while not self.api.encerrando.is_set():
                try:
                    pacote = eventos.get(timeout=1.0)
                except queue_mod.Empty:
                    pacote = None
                if pacote is not None:
                    self._sse(pacote)
                    ultimo = time.time()
                elif time.time() - ultimo >= 15.0:
                    self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
                    ultimo = time.time()
        except (BrokenPipeError, ConnectionResetError, OSError):
            return  # cliente fechou o stream
        finally:
            cancela()

    def _sse(self, pacote: dict[str, Any]) -> None:
        """Uma linha `data: <json>` + linha em branco (formato SSE)."""
        linha = json.dumps(pacote, ensure_ascii=False)
        self.wfile.write(f"data: {linha}\n\n".encode("utf-8"))
        self.wfile.flush()

    def admin_downloads_detail(self, job_id: str) -> None:
        """GET /admin/downloads/{job_id} — polling de um job."""
        self._require_admin()
        fila = self._downloads_or_503()
        job = fila.get(job_id)
        if job is None:
            raise APIError(404, "job_inexistente")
        self._json(200, {"ok": True, "job": job.para_dict()})

    def admin_downloads_cancel(self, job_id: str) -> None:
        """POST /admin/downloads/{job_id}/cancel — cancela (idempotente)."""
        self._require_admin()
        fila = self._downloads_or_503()
        try:
            job = fila.cancelar(job_id)
        except ValueError as exc:
            raise APIError(404, str(exc)) from exc
        self._json(200, {"ok": True, "job": job.para_dict()})

    def admin_downloads_delete(self, job_id: str) -> None:
        """DELETE /admin/downloads/{job_id} — só job terminal (409 se ativo).

        Apaga o REGISTRO: o arquivo baixado e o `.part` ficam em disco.
        """
        self._require_admin()
        fila = self._downloads_or_503()
        try:
            fila.remover(job_id)
        except ValueError as exc:
            codigo = str(exc)
            raise APIError(409 if codigo == "job_ativo" else 404,
                           codigo) from exc
        self._json(200, {"ok": True, "removido": job_id})

    # ------------------------------------------------------------------#
    # Task Queue (R1, 2026-11-13) — workers + RetryPolicy + dead letter  #
    # ------------------------------------------------------------------#
    def admin_tasks_create(self) -> None:
        """POST /admin/tasks — enfileira task.

        Body: {
            "action": "filesystem_write",
            "payload": {"path": "data/test.txt", "content": "x"},
            "priority"?: 0,
            "metadata"?: {"role": "admin"},
            "retry_policy"?: {"max_retries": 3, "backoff_base": 5.0}
        }
        """
        self._require_admin()
        tq = self._task_queue_or_503()
        data = self._read_json() if self._has_body() else {}
        if not isinstance(data, dict):
            raise APIError(400, "body_invalido")
        action = str(data.get("action") or "")
        if not action:
            raise APIError(400, "action_obrigatoria")
        payload = data.get("payload") or {}
        if not isinstance(payload, dict):
            raise APIError(400, "payload_deve_ser_objeto")
        priority = int(data.get("priority") or 0)
        metadata = data.get("metadata") or {}
        if not isinstance(metadata, dict):
            raise APIError(400, "metadata_deve_ser_objeto")

        retry_policy = None
        rp_data = data.get("retry_policy")
        if isinstance(rp_data, dict):
            from core.task_queue import RetryPolicy
            retry_policy = RetryPolicy(
                max_retries=int(rp_data.get("max_retries", 3)),
                backoff_base=float(rp_data.get("backoff_base", 5.0)),
            )

        task = tq.enqueue(
            action_name=action,
            payload=payload,
            priority=priority,
            metadata=metadata,
            retry_policy=retry_policy,
        )
        self._json(201, {"ok": True, "task": task.to_dict()})

    def admin_estado_ia(self) -> None:
        """GET /admin/estado-ia — brief multi-IA para o painel (regra 24).

        Devolve checkpoint vigente, árvore suja, HEAD × origin e idade do
        último registro — o que a próxima IA vai encontrar.
        """
        self._require_admin()
        from tools.brief_multi_ia import estado_para_painel

        self._json(200, estado_para_painel())

    def admin_tasks_list(self) -> None:
        """GET /admin/tasks — lista tasks (filtra por status opcional).

        Query: ?status=pending|running|completed|failed|dead_letter&limit=100
        """
        self._require_admin()
        tq = self._task_queue_or_503()
        from urllib.parse import parse_qs, urlsplit

        query = parse_qs(urlsplit(self.path).query)
        status_str = (query.get("status", [""])[0] or "").strip()
        status = None
        if status_str:
            from core.task_queue import TaskStatus
            try:
                status = TaskStatus(status_str)
            except ValueError:
                raise APIError(400, "status_invalido")
        try:
            limit = int(query.get("limit", ["100"])[0])
        except (TypeError, ValueError):
            raise APIError(400, "limit_invalido")
        limit = max(1, min(limit, 1000))
        sort_by_finished = query.get("sort_by_finished", ["0"])[0] == "1"
        tasks = tq.list_tasks(status=status, limit=limit, sort_by_finished=sort_by_finished)
        # `queue` = snapshot da fila (14/11): o painel desenha workers, fila,
        # dead letter e retenção sem precisar de outra requisição.
        self._json(200, {
            "ok": True,
            "tasks": [t.to_dict() for t in tasks],
            "count": len(tasks),
            "queue": tq.snapshot(),
        })

    def admin_tasks_events(self) -> None:
        """GET /admin/tasks/events — SSE de progresso das tasks.

        Abre com snapshot da fila; depois emite eventos `task_created`,
        `task_started`, `task_completed`, `task_failed`, `task_retried`,
        `task_dead_letter`. Keepalive `: ping` a cada 15s sem eventos.
        """
        self._require_admin()
        tq = self._task_queue_or_503()
        # Para SSE, usamos polling simples já que TaskQueue não tem pub/sub nativo
        # (pode evoluir para asyncio.Queue + subscribe no futuro)
        self.send_response(200)
        self._send_cors()
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True

        # Snapshot inicial
        tasks = tq.list_tasks(limit=200, sort_by_finished=True)
        self._sse({"evento": "snapshot", "tasks": [t.to_dict() for t in tasks],
                   "metrics": tq.metrics(), "queue": tq.snapshot()})
        ultimo = time.time()
        # `seen` guarda o último status emitido por task: sem isso o snapshot
        # repetia `task_running`/`task_completed` a cada segundo de polling.
        seen: dict[str, str] = {t.task_id: t.status.value for t in tasks}
        while not self.api.encerrando.is_set():
            try:
                tasks = tq.list_tasks(limit=200, sort_by_finished=True)
                for t in tasks:
                    atual = t.status.value
                    if t.task_id not in seen:
                        self._sse({"evento": "task_created", "task": t.to_dict()})
                        seen[t.task_id] = atual
                    elif seen[t.task_id] != atual:
                        self._sse({"evento": f"task_{atual}", "task": t.to_dict()})
                        seen[t.task_id] = atual
                if time.time() - ultimo >= 15.0:
                    self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
                    ultimo = time.time()
                time.sleep(1.0)
            except (BrokenPipeError, ConnectionResetError, OSError):
                return
            except Exception:
                return

    def admin_tasks_detail(self, task_id: str) -> None:
        """GET /admin/tasks/{task_id} — detalhes de uma task."""
        self._require_admin()
        tq = self._task_queue_or_503()
        task = tq.get_task(task_id)
        if task is None:
            raise APIError(404, "task_inexistente")
        self._json(200, {"ok": True, "task": task.to_dict()})

    def admin_tasks_retry(self, task_id: str) -> None:
        """POST /admin/tasks/{task_id}/retry — re-enfileira task falha/dead_letter."""
        self._require_admin()
        tq = self._task_queue_or_503()
        task = tq.get_task(task_id)
        if task is None:
            raise APIError(404, "task_inexistente")
        if task.status.value not in ("failed", "dead_letter"):
            raise APIError(409, "task_nao_terminal")
        # Re-enfileira com mesma prioridade/metadata, zera attempts
        new_task = tq.enqueue(
            action_name=task.action_name,
            payload=task.payload,
            priority=task.priority,
            metadata=task.metadata,
            retry_policy=task.retry_policy,
        )
        self._json(200, {"ok": True, "task": new_task.to_dict(), "retried_from": task_id})

    def admin_tasks_delete(self, task_id: str) -> None:
        """DELETE /admin/tasks/{task_id} — remove do dead letter (apenas terminal)."""
        self._require_admin()
        tq = self._task_queue_or_503()
        task = tq.get_task(task_id)
        if task is None:
            raise APIError(404, "task_inexistente")
        if task.status.value not in ("completed", "failed", "dead_letter"):
            raise APIError(409, "task_nao_terminal")
        # Apaga o arquivo terminal no diretório da INSTÂNCIA: dead letter em
        # `dead_letter_dir`, concluída no histórico em `completed_dir` (o
        # caminho global deixava o arquivo para trás: o DELETE respondia 200
        # e o GET continuava devolvendo a task).
        pasta = {
            "dead_letter": tq.dead_letter_dir,
            "completed": getattr(tq, "completed_dir", tq.queue_dir / "completed"),
        }.get(task.status.value)
        if pasta is not None:
            try:
                (pasta / f"{task_id}.json").unlink(missing_ok=True)
            except Exception:
                pass
        self._json(200, {"ok": True, "removido": task_id})

    # ------------------------------------------------------------------#
    # Auto-update de modelos/conteúdo (Parte E do NOMAD, 2026-10-14)     #
    # ------------------------------------------------------------------#
    def _auto_update_or_503(self) -> Any:
        svc = self.api.config.auto_update
        if svc is None:
            raise APIError(503, "auto_update_indisponivel")
        return svc

    def admin_auto_update_get(self) -> None:
        """GET /admin/auto-update — config + alvos + estado + decisões.

        O resumo é o MESMO formato do health_check (painel e testes
        leem a mesma fonte); `desabilitados` é o que o dono religa pelo
        POST /admin/auto-update/reset.
        """
        self._require_admin()
        svc = self._auto_update_or_503()
        self._json(200, {"ok": True, "metricas": svc.metricas.snapshot(),
                         **svc.estado_resumo()})

    def admin_auto_update_dry_run(self) -> None:
        """POST /admin/auto-update/dry-run — avalia sem executar (CI/painel).

        O caminho é o MESMO do tick de produção (avaliar() puro), só que
        sobre cópia do estado: nada é gravado, nenhum download é
        enfileirado, nenhum índice é re-sincronizado. Devolve a lista de
        decisões (aplicar/aguardar/pular + motivo) e o resumo do estado.
        """
        self._require_admin()
        svc = self._auto_update_or_503()
        decisoes = svc.tick(dry_run=True)
        self._json(200, {"ok": True, "dry_run": True,
                         "decisoes": [d.para_dict() for d in decisoes],
                         "metricas": svc.metricas.snapshot(),
                         **svc.estado_resumo()})

    def admin_auto_update_rollback(self) -> None:
        """POST /admin/auto-update/rollback — volta à versão anterior.

        Body: {"alvo": "modelo-x"}. Só existe backup quando o alvo já foi
        aplicado com `pos_download=mover`; a versão que estava em uso vira
        backup (rollback desfazível) e a rejeitada não é reaplicada pelo
        ciclo até o manifesto trazer outra versão.
        """
        self._require_admin()
        svc = self._auto_update_or_503()
        data = self._read_json() if self._has_body() else {}
        if not isinstance(data, dict) or not str(data.get("alvo") or ""):
            raise APIError(400, "alvo_obrigatorio")
        resultado = svc.rollback(str(data["alvo"]))
        if not resultado.get("ok"):
            motivo = str(resultado.get("motivo") or "rollback_falhou")
            codigo = (404 if motivo in ("alvo_inexistente",
                                        "sem_backup_de_versao")
                      else 409)
            raise APIError(codigo, motivo)
        self._json(200, resultado)

    def admin_auto_update_reset(self) -> None:
        """POST /admin/auto-update/reset — religa um alvo auto-desligado.

        Body: {"alvo": "indice-rag", ...}. Auto-disable é barato (3 falhas
        duras), religar é do DONO — aqui, e pelo painel.
        """
        self._require_admin()
        svc = self._auto_update_or_503()
        data = self._read_json() if self._has_body() else {}
        if not isinstance(data, dict) or not str(data.get("alvo") or ""):
            raise APIError(400, "alvo_obrigatorio")
        alvo = str(data["alvo"])
        if not svc.resetar_alvo(alvo):
            raise APIError(404, "alvo_inexistente")
        self._json(200, {"ok": True, "religado": alvo})

    # ------------------------------------------------------------------#
    # Supply Depot — registro de ferramentas (Parte F do NOMAD, 2026-10-15) #
    # ------------------------------------------------------------------#
    def _supply_depot_or_503(self) -> Any:
        depot = self.api.config.supply_depot
        if depot is None:
            raise APIError(503, "supply_depot_indisponivel")
        return depot

    def admin_ferramentas_list(self) -> None:
        """GET /admin/ferramentas — catálogo vivo + resumo do depot.

        Cada entrada traz `no_registry` (estado real no ActionRegistry) e
        `anteriores` (backup disponível p/ rollback).
        """
        self._require_admin()
        depot = self._supply_depot_or_503()
        self._json(200, {"ok": True, "ferramentas": depot.listar(),
                         **depot.resumo()})

    def admin_ferramentas_export(self) -> None:
        """GET /admin/ferramentas/export — bundle completo do catálogo.

        Inclui metadados, código atual e código do histórico. O alias
        `GET /admin/ferramentas/import` devolve o mesmo bundle.
        """
        self._require_admin()
        depot = self._supply_depot_or_503()
        self._json(200, {"ok": True, **depot.exportar()})

    def admin_ferramentas_import(self) -> None:
        """POST /admin/ferramentas/import — restaura/mescla um bundle.

        Body: o JSON devolvido pelo export, acrescido de `modo`
        (`substituir` padrão ou `mesclar`) e `confirmar` (obrigatório para
        substituir um catálogo não vazio). 400 = bundle inválido;
        409 = falta confirmação; 500 = falha no meio (rollback feito).
        """
        self._require_admin()
        depot = self._supply_depot_or_503()
        data = self._read_json() if self._has_body() else {}
        if isinstance(data, list):
            data = {"ferramentas": data}
        if not isinstance(data, dict):
            raise APIError(400, "corpo_invalido")
        resultado = depot.importar(
            data,
            modo=str(data.get("modo") or "substituir"),
            confirmar=data.get("confirmar") is True,
        )
        if resultado.get("ok"):
            self._json(200, {"ok": True, **resultado})
            return
        motivo = str(resultado.get("motivo") or "importacao_falhou")
        if resultado.get("rollback"):
            raise APIError(500, motivo)
        if motivo == "confirmacao_necessaria":
            raise APIError(409, motivo)
        raise APIError(400, motivo)

    def admin_ferramentas_create(self) -> None:
        """POST /admin/ferramentas — instala/atualiza com pré-voo no caminho.

        Body: {nome, codigo, versao?, descricao?, categoria?, params?,
        permission?, funcao?, substituir?}. Código obrigatório (é a fonte
        da verdade do depot). 201 = instalou / 200 = atualizou ou já
        estava na versão / 409 = pré-voo bloqueou (conflito, downgrade,
        major sem confirmação) / 400 = código rejeitado (sintaxe,
        allowlist, função ausente) / 500 = falha no meio → rollback.
        """
        self._require_admin()
        depot = self._supply_depot_or_503()
        data = self._read_json() if self._has_body() else {}
        if not isinstance(data, dict):
            raise APIError(400, "corpo_invalido")
        nome = str(data.get("nome") or "").strip()
        codigo = data.get("codigo")
        if not nome:
            raise APIError(400, "nome_obrigatorio")
        if not isinstance(codigo, str) or not codigo.strip():
            raise APIError(400, "codigo_obrigatorio")
        params = data.get("params")
        resultado = depot.instalar(
            nome=nome,
            codigo=codigo,
            versao=str(data.get("versao") or "1.0.0"),
            descricao=str(data.get("descricao") or ""),
            categoria=str(data.get("categoria") or "manual"),
            params=params if isinstance(params, dict) else None,
            permission=str(data.get("permission") or ""),
            origem=str(data.get("origem") or "manual"),
            confirmar=bool(data.get("substituir") or data.get("confirmar")),
            funcao=str(data.get("funcao") or ""),
        )
        if resultado.get("ok"):
            status = 201 if resultado.get("acao") == "instalar" else 200
            self._json(status, {"ok": True, **resultado})
            return
        if resultado.get("rollback"):
            raise APIError(500, str(resultado.get("motivo") or "rollback"))
        if resultado.get("acao") == "bloquear":
            # Pré-voo: conflito de nome, downgrade, major sem confirmação,
            # código grande demais ou disco — o dono decide o próximo passo.
            raise APIError(409, str(resultado.get("motivo") or "bloqueado"))
        raise APIError(400, str(resultado.get("motivo") or "codigo_rejeitado"))

    def admin_ferramentas_update(self, id: str) -> None:
        """PUT /admin/ferramentas/{id} — customização do dono.

        Body: {descricao?, params?, permission?, ativa?}. As
        sobrescritas ficam em `custom` e SOBREVIVEM a atualizações e a
        rollback (é a peça central da "preservar customização").
        `ativa: false` desinstala (arquivo vai pro backup), `ativa: true`
        reativa.
        """
        self._require_admin()
        depot = self._supply_depot_or_503()
        data = self._read_json() if self._has_body() else {}
        if not isinstance(data, dict):
            raise APIError(400, "corpo_invalido")
        resultado = depot.customizar(
            id,
            descricao=data.get("descricao"),
            params=data.get("params"),
            permission=data.get("permission"),
            ativa=data.get("ativa"),
        )
        if resultado.get("ok"):
            self._json(200, resultado)
            return
        motivo = str(resultado.get("motivo") or "")
        if motivo == "ferramenta_inexistente":
            raise APIError(404, motivo)
        if motivo in ("params_invalido", "nada_para_alterar",
                      "codigo_ausente_em_disco", "funcao_nao_encontrada"):
            raise APIError(400, motivo)
        raise APIError(500, motivo or "falha_na_customizacao")

    def admin_ferramentas_rollback(self, id: str) -> None:
        """POST /admin/ferramentas/{id}/rollback — volta para a versão
        anterior (ou a `versao` pedida no body). Histórico guardado em
        data/ferramentas_backup/. 409 = sem histórico (nunca atualizou).
        """
        self._require_admin()
        depot = self._supply_depot_or_503()
        data = self._read_json() if self._has_body() else {}
        versao = str(data.get("versao") or "") if isinstance(data, dict) else ""
        resultado = depot.rollback(id, versao=versao or None)
        if resultado.get("ok"):
            self._json(200, resultado)
            return
        motivo = str(resultado.get("motivo") or "")
        if motivo == "ferramenta_inexistente" or \
                motivo.startswith("versao_nao_encontrada"):
            raise APIError(404, motivo)
        if motivo == "sem_historico_de_versoes":
            raise APIError(409, motivo)
        if resultado.get("rollback") or motivo.startswith("backup_ausente"):
            raise APIError(500, motivo)
        raise APIError(500, motivo or "rollback_falhou")

    def admin_ferramentas_delete(self, id: str) -> None:
        """DELETE /admin/ferramentas/{id} — desinstala (não destrutivo):
        sai do registry e do catálogo, o arquivo fica preservado como
        `data/ferramentas_backup/<id>.removido.v<versao>.py`.
        """
        self._require_admin()
        depot = self._supply_depot_or_503()
        resultado = depot.remover(id)
        if resultado.get("ok"):
            self._json(200, resultado)
            return
        raise APIError(404, str(resultado.get("motivo") or "nao_removido"))

    # --- Marketplace (E1, 2026-11-09) -------------------------------------
    def _marketplace_or_503(self) -> Any:
        svc = getattr(self.api.config, "marketplace", None)
        if svc is None:
            raise APIError(503, "marketplace_indisponivel")
        return svc

    def admin_marketplace_catalogo(self) -> None:
        """GET /admin/marketplace/catalogo — lista plugins com filtros.
        Query: categoria, tag, query (busca em id/nome/descricao).
        Retorna: {ok: true, plugins: [...], categorias: [...], tags: [...]}.
        """
        self._require_admin()
        svc = self._marketplace_or_503()
        from urllib.parse import parse_qs, urlsplit
        qs = parse_qs(urlsplit(self.path).query)
        categoria = (qs.get("categoria", [""])[0] or "").strip()
        tag = (qs.get("tag", [""])[0] or "").strip()
        query = (qs.get("query", [""])[0] or "").strip()
        plugins = svc.buscar(categoria=categoria, tag=tag, query=query)
        self._json(200, {"ok": True, "plugins": plugins,
                         "categorias": svc.categorias(), "tags": svc.tags()})

    def admin_marketplace_catalogo_obter(self, id: str) -> None:
        """GET /admin/marketplace/catalogo/{id} — detalhes de um plugin."""
        self._require_admin()
        svc = self._marketplace_or_503()
        p = svc.obter(id)
        if not p:
            raise APIError(404, "plugin_nao_encontrado")
        self._json(200, {"ok": True, "plugin": p})

    def admin_marketplace_publicar(self) -> None:
        """POST /admin/marketplace/publicar — publica/atualiza plugin no catálogo.
        Body: manifest completo + assinatura + chave_publica (Ed25519).
        O manifest deve ter: id, nome, versao, descricao, autor, categoria,
        tags, codigo, funcao, depende, permission, build_ts, build_sha256.
        A assinatura Ed25519 é OBRIGATÓRIA (verificada pelo catálogo).
        """
        self._require_admin()
        svc = self._marketplace_or_503()
        data = self._read_json() if self._has_body() else {}
        if not isinstance(data, dict):
            raise APIError(400, "corpo_invalido")
        manifest_dict = data.get("manifest")
        assinatura = str(data.get("assinatura") or "").strip()
        chave_publica = str(data.get("chave_publica") or "").strip()
        if not manifest_dict or not isinstance(manifest_dict, dict):
            raise APIError(400, "manifest_obrigatorio")
        if not assinatura or not chave_publica:
            raise APIError(400, "assinatura_e_chave_publica_obrigatorias")
        from core.marketplace import PluginManifest
        manifest = PluginManifest.from_dict(manifest_dict)
        resultado = svc.publicar(manifest, assinatura, chave_publica)
        if resultado.get("ok"):
            self._json(201, {"ok": True, **resultado})
        else:
            raise APIError(400, str(resultado.get("motivo") or "publicacao_falhou"))

    def admin_marketplace_remover(self, id: str) -> None:
        """DELETE /admin/marketplace/publicar/{id} — remove do catálogo."""
        self._require_admin()
        svc = self._marketplace_or_503()
        resultado = svc.remover_publicacao(id)
        if resultado.get("ok"):
            self._json(200, resultado)
        else:
            raise APIError(404, str(resultado.get("motivo") or "nao_removido"))

    def admin_marketplace_instalados(self) -> None:
        """GET /admin/marketplace/instalados — lista plugins instalados localmente."""
        self._require_admin()
        svc = self._marketplace_or_503()
        self._json(200, {"ok": True, "instalados": svc.listar_instalados()})

    def admin_marketplace_instalar(self, id: str) -> None:
        """POST /admin/marketplace/instalar/{id} — instala plugin do catálogo.
        Body opcional: {forcar: bool}. Retorna info da instalação.
        """
        self._require_admin()
        svc = self._marketplace_or_503()
        data = self._read_json() if self._has_body() else {}
        forcar = bool(data.get("forcar")) if isinstance(data, dict) else False
        resultado = svc.instalar(id, forcar=forcar)
        if resultado.get("ok"):
            self._json(200, resultado)
        else:
            motivo = str(resultado.get("motivo") or "")
            if motivo == "plugin_nao_encontrado_no_catalogo":
                raise APIError(404, motivo)
            if motivo == "ja_instalado":
                raise APIError(409, motivo)
            raise APIError(400, motivo or "instalacao_falhou")

    def admin_marketplace_desinstalar(self, id: str) -> None:
        """POST /admin/marketplace/desinstalar/{id} — remove plugin instalado."""
        self._require_admin()
        svc = self._marketplace_or_503()
        resultado = svc.desinstalar(id)
        if resultado.get("ok"):
            self._json(200, resultado)
        else:
            raise APIError(404, str(resultado.get("motivo") or "nao_desinstalado"))

    def admin_marketplace_atualizar(self, id: str) -> None:
        """POST /admin/marketplace/atualizar/{id} — atualiza para versão do catálogo."""
        self._require_admin()
        svc = self._marketplace_or_503()
        resultado = svc.atualizar(id)
        if resultado.get("ok"):
            self._json(200, resultado)
        else:
            motivo = str(resultado.get("motivo") or "")
            if motivo == "plugin_nao_encontrado_no_catalogo":
                raise APIError(404, motivo)
            raise APIError(400, motivo or "atualizacao_falhou")

    def admin_marketplace_reviews(self, id: str) -> None:
        """GET /admin/marketplace/reviews/{id} — lista reviews do plugin."""
        self._require_admin()
        svc = self._marketplace_or_503()
        self._json(200, {"ok": True, "reviews": svc.reviews_listar(id)})

    def admin_marketplace_reviews_media(self, id: str) -> None:
        """GET /admin/marketplace/reviews/media/{id} — média das reviews."""
        self._require_admin()
        svc = self._marketplace_or_503()
        self._json(200, {"ok": True, **svc.reviews_media(id)})

    def admin_marketplace_review_add(self, id: str) -> None:
        """POST /admin/marketplace/reviews/{id} — adiciona review.
        Body: {estrelas: 1-5, texto?: string, usuario?: string}.
        Se usuario não informado, usa identidade da sessão/API key.
        """
        self._require_admin()
        svc = self._marketplace_or_503()
        data = self._read_json() if self._has_body() else {}
        if not isinstance(data, dict):
            raise APIError(400, "corpo_invalido")
        estrelas = int(data.get("estrelas", 0))
        texto = str(data.get("texto") or "").strip()
        usuario = str(data.get("usuario") or "").strip()
        if not 1 <= estrelas <= 5:
            raise APIError(400, "estrelas_invalidas")
        if not usuario:
            auth = self.headers.get("Authorization", "")
            if auth.startswith("Bearer "):
                usuario = auth[7:20]
            else:
                usuario = "anon"
        from core.marketplace import PluginReview
        review = PluginReview(
            plugin_id=id,
            usuario=usuario,
            estrelas=estrelas,
            texto=texto,
            ts=time.time(),
        )
        resultado = svc.reviews_adicionar(review)
        if resultado.get("ok"):
            self._json(200, resultado)
        else:
            raise APIError(400, str(resultado.get("motivo") or "review_falhou"))

    def admin_marketplace_categorias(self) -> None:
        """GET /admin/marketplace/categorias — lista categorias disponíveis."""
        self._require_admin()
        svc = self._marketplace_or_503()
        self._json(200, {"ok": True, "categorias": svc.categorias()})

    def admin_marketplace_tags(self) -> None:
        """GET /admin/marketplace/tags — lista tags disponíveis."""
        self._require_admin()
        svc = self._marketplace_or_503()
        self._json(200, {"ok": True, "tags": svc.tags()})

    def admin_marketplace_stats(self) -> None:
        """GET /admin/marketplace/stats — estatísticas gerais."""
        self._require_admin()
        svc = self._marketplace_or_503()
        self._json(200, {"ok": True, **svc.stats()})

    # --- OS Updater (2026-11-10) -----------------------------------------
    def _os_updater_or_503(self) -> Any:
        """Instância do atualizador — criada sob demanda (26/11).

        `APIConfig` nunca teve o campo `os_updater`, então as 3 rotas
        respondiam 503 desde 10/11. A instância lê o estado persistido e não
        tem efeito colateral; status/reboot passaram a funcionar.
        """
        updater = getattr(self.api.config, "os_updater", None)
        if updater is None:
            from core.os_updater import OSUpdater

            updater = OSUpdater()
        return updater

    def admin_os_updater_status(self) -> None:
        """GET /admin/os-updater/status — status barato do atualizador do SO.

        Usa `status_painel()` (JSON de estado + cache da sondagem) em vez de
        `status()`, que roda `apt list` e `fwupdmgr` a cada chamada: o painel
        consulta esta rota no carregamento e depois do botão Aplicar.
        """
        self._require_admin()
        from core.os_updater import status_painel

        self._json(200, {"ok": True, **status_painel()})

    def admin_os_updater_executar(self) -> None:
        """POST /admin/os-updater/executar — aplica o ciclo AGORA.

        O od-core roda como `alex` e apt/dpkg exigem root: a aplicação real vai
        pela unit oneshot `od-os-updater-forcar.service` (root, via
        `sudo -n systemctl start --no-block`, regra em
        /etc/sudoers.d/od-os-updater) e a rota responde **202** na hora —
        o ciclo pode durar minutos e termina agendando reboot em +5 min.
        Body `{"dry_run": true}` continua fazendo a simulação em processo.
        """
        self._require_admin()
        data = self._read_json() if self._has_body() else {}
        dry_run = bool(data.get("dry_run")) if isinstance(data, dict) else False
        from core.os_updater import UNIDADE_FORCAR, iniciar_ciclo_forcado

        if dry_run:
            updater = self._os_updater_or_503()
            from core.os_updater import OSUpdater

            if not updater.dry_run:
                updater = OSUpdater(dry_run=True)
            resultado = updater.executar_ciclo(forcar=True)
            self._json(200 if resultado.get("ok") else 500, {"ok": resultado.get("ok"), "dry_run": True, **resultado})
            return
        ok, motivo = iniciar_ciclo_forcado()
        if ok:
            self._json(202, {"ok": True, "iniciado": True, "unidade": UNIDADE_FORCAR})
        else:
            self._json(
                503,
                {"ok": False, "erro": "nao_foi_possivel_iniciar", "detalhe": motivo},
            )

    def admin_os_updater_reboot(self) -> None:
        """POST /admin/os-updater/reboot — força reboot se necessário."""
        self._require_admin()
        updater = self._os_updater_or_503()
        from core.os_updater import _precisa_reboot
        if not _precisa_reboot():
            self._json(409, {"ok": False, "motivo": "reboot_nao_necessario"})
            return
        ok, msg = updater._reboot()
        if ok:
            self._json(200, {"ok": True, "reboot": "agendado"})
        else:
            self._json(500, {"ok": False, "erro": msg})

    # --- Comparador de modelos (2026-11-26) --------------------------------
    def admin_comparador_modelos(self) -> None:
        """GET /admin/comparador/modelos — quais IAs respondem AGORA.

        A lista vem da cadeia real do chat (`OD_CHAT_PROVIDERS`): provider
        sem chave já sai fora, então o painel nunca oferece um modelo que
        só produziria erro.
        """
        self._require_admin()
        from core.comparador_modelos import modelos_disponiveis

        self._json(200, {"ok": True, "modelos": modelos_disponiveis()})

    def admin_comparador_comparar(self) -> None:
        """POST /admin/comparador/comparar — mesmo prompt em 2+ modelos.

        Roda em paralelo (asyncio) e responde só quando todos terminarem ou
        estourarem o teto por modelo: o painel mostra resposta E latência
        lado a lado, inclusive a falha de cada um.
        """
        self._require_admin()
        data = self._read_json() if self._has_body() else {}
        if not isinstance(data, dict):
            self._json(400, {"ok": False, "erro": "corpo_invalido"})
            return
        from core.comparador_modelos import (
            ComparadorError,
            TIMEOUT_PADRAO_S,
            comparar,
        )

        nomes = data.get("modelos")
        if isinstance(nomes, str):
            nomes = [parte.strip() for parte in nomes.split(",") if parte.strip()]
        if not isinstance(nomes, list):
            nomes = None
        try:
            teto = float(data.get("timeout_s") or TIMEOUT_PADRAO_S)
        except (TypeError, ValueError):
            teto = TIMEOUT_PADRAO_S
        try:
            resultado = comparar(
                str(data.get("prompt") or ""),
                nomes=nomes,
                timeout_s=max(1.0, min(teto, 300.0)),
            )
        except ComparadorError as exc:
            self._json(400, {"ok": False, "erro": "pedido_invalido", "detalhe": str(exc)})
            return
        except Exception as exc:  # montagem da cadeia quebrada, nunca 500 cru
            self._json(500, {"ok": False, "erro": "comparador_indisponivel", "detalhe": f"{type(exc).__name__}: {exc}"})
            return
        self._json(200, resultado)

    def admin_cache_prune(self) -> None:
        """POST /admin/cache/prune — saneia o cache LLM (admin/dono).

        Body: {"dry_run"?: bool, "keys"?: [str, ...]}
        - Sem `keys`: varre a tabela e remove entradas de FALHA (respostas
          com etiqueta de log [CRIT]/[WARN]/..., vazias ou truncadas) — as
          "respostas de cache sem nexo" que renasciam a cada repetição.
        - Com `keys`: remove exatamente as chaves passadas (poda cirúrgica).
        dry_run=true devolve o que SERIA removido, sem tocar nos dados.
        """
        orch = self.api.orchestrator
        cache = orch.cache if orch is not None else None
        if cache is None:
            raise APIError(503, "cache_indisponivel")
        data = self._read_json() if self._has_body() else {}
        if not isinstance(data, dict):
            raise APIError(400, "body_invalido")
        dry_run = bool(data.get("dry_run", False))
        keys = data.get("keys")
        database = getattr(cache, "_database", None)
        if keys is not None:
            if not isinstance(keys, list) or not all(isinstance(k, str) for k in keys):
                raise APIError(400, "keys_deve_ser_lista_de_strings")
            targets = [(k, "", "", "chave informada") for k in keys]
        elif database is not None:
            rows = database.query(
                "SELECT key, response FROM llm_cache", (), limit=100000
            )
            targets = []
            for r in rows or []:
                resp = str(r.get("response") or "")
                reason = _cache_failure_reason(resp)
                if reason:
                    targets.append((r["key"], resp, "", reason))
        elif isinstance(getattr(cache, "_entries", None), dict):
            # Modo JSON: varre as entradas em memória/disco.
            targets = []
            for key, entry in list(cache._entries.items()):
                resp = str(getattr(entry, "response", "") or "")
                reason = _cache_failure_reason(resp)
                if reason:
                    targets.append((key, resp, "", reason))
        else:
            raise APIError(501, "cache_json_sem_varredura")
        removed = 0
        details = []
        for key, preview, _profile, reason in targets:
            details.append({"key": key, "motivo": reason,
                            "resposta": preview[:80]})
            if not dry_run and key:
                if database is not None:
                    database.execute(
                        "DELETE FROM llm_cache WHERE key = ?", (key,)
                    )
                elif isinstance(getattr(cache, "_entries", None), dict):
                    with cache._lock:
                        cache._entries.pop(key, None)
                        cache._persist()
                removed += 1
        self._json(
            200,
            {
                "ok": True,
                "dry_run": dry_run,
                "total_varrido": len(targets) if keys is None else None,
                "removidas": removed if not dry_run else 0,
                "candidatas": len(targets),
                "detalhes": details[:200],
            },
        )

    # --- Sessão de desenvolvimento on-demand (2026-10-08) -----------------

    #: CLIs aceitas no seletor do painel (mesmas opções do `--cli` do runner).
    #: 'freebuff' saiu em 10/10: a 0.2.22 ficou interativa apenas (ver
    #: orquestrador.CLIS) — aceitá-la aqui devolveria 400 em todo clique.
    #: Em 18/11 acompanhou a expansão da cascata (13 CLIs com modo
    #: não-interativo medido no `--help`; cota nunca é motivo de exclusão
    #: — régua do dono) — tem que casar com
    #: orquestrador.CLI_SESSAO_OPCOES (teste de contrato).
    # Mesma ordem medida de `orquestrador.CLIS` (19/11): melhor resultado
    # primeiro; o teste de contrato compara as duas tuplas.
    SESSAO_CLIS = (
        "auto", "kilo", "agy", "openclaude", "cline", "codex", "qwen",
        "gemini", "claude", "opencode", "crush", "openclaw", "interpreter",
        "aider",
    )

    def admin_dev_sessao(self) -> None:
        """POST /admin/dev/sessao — ativa/para UMA sessão de desenvolvimento.

        Body: {"acao": "ativar"|"parar", "cli"?: "auto"|"opencode"|"kilo"}

        `ativar` exige ideia no txt.txt (400 `sem_ideia`), nenhuma sessão
        viva (409 `sessao_ativa`), uma CLI válida (400 `cli_invalida`) e que
        a ideia NÃO tenha sido implementada antes (409 `ja_implementado`,
        com `commit`/`ts`/`motivo` no corpo para o painel oferecer a limpeza
        do txt.txt); spawna
        `orquestrador.py --sessao` com cwd na raiz e stdout em
        logs/dev_sessao.log. `start_new_session=True` desanexa o processo:
        a sessão sobrevive a um restart do od-core, e Parar derruba o GRUPO
        inteiro (runner + CLI), não só o pai.
        """
        self._require_admin()
        data = self._read_json()
        if not isinstance(data, dict):
            raise APIError(400, "body_invalido")
        acao = data.get("acao")
        if acao == "ativar":
            self._sessao_ativar(data)
        elif acao == "parar":
            self._sessao_parar()
        else:
            raise APIError(400, "acao_invalida")

    def _sessao_ativar(self, data: dict) -> None:
        estado = _ler_json_caminho(SESSAO_ESTADO_FILE)
        if estado.get("ativo") and _pid_sessao_vivo(int(estado.get("pid") or 0)):
            raise APIError(409, "sessao_ativa")
        # A ideia vem do txt.txt — o canal onde o dono anota as atualizações
        # (decisão dele de 08/10; o pedido.txt e a fila saíram do sistema).
        try:
            ideia = self.IDEIAS_FILE.read_text(
                encoding="utf-8", errors="replace"
            ).strip()
        except OSError:
            ideia = ""
        if not ideia:
            raise APIError(400, "sem_ideia")
        # Mesma ideia de uma sessão já CONCLUÍDA → não roda de novo: o dono
        # é avisado (409 com o commit/data) e pode limpar o txt.txt.
        entrada = ideia_ja_implementada(ideia)
        if entrada is not None:
            log.warn(
                "Ativação recusada — ideia já implementada",
                commit=entrada.get("commit") or "",
                ts=entrada.get("ts") or "",
            )
            raise APIError(409, "ja_implementado", extra={
                "commit": str(entrada.get("commit") or ""),
                "ts": str(entrada.get("ts") or ""),
                "motivo": str(entrada.get("motivo") or ""),
            })
        cli = data.get("cli") or "auto"
        if not isinstance(cli, str) or cli not in self.SESSAO_CLIS:
            raise APIError(400, "cli_invalida")

        comando = [
            sys.executable, str(REPO_ROOT / "orquestrador.py"),
            "--sessao", "--cli", cli,
        ]
        try:
            SESSAO_LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
            with open(SESSAO_LOG_FILE, "ab") as log_handle:
                processo = subprocess.Popen(  # noqa: S603 — comando fixo da casa
                    comando,
                    cwd=str(REPO_ROOT),
                    stdin=subprocess.DEVNULL,
                    stdout=log_handle,
                    stderr=subprocess.STDOUT,
                    start_new_session=True,
                )
        except OSError as erro:
            raise APIError(500, "falha_ao_iniciar_sessao") from erro

        _gravar_json_caminho(SESSAO_ESTADO_FILE, {
            "ativo": True,
            "pid": processo.pid,
            "cli": cli,
            "status": "preparando",
            "started_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "ideia_preview": ideia[:2000],
            "testes": "",
            "diff": "",
            "commit": "",
            "motivo": "",
        })
        log.info(
            "Sessão de desenvolvimento ativada",
            pid=processo.pid, cli=cli, chars=len(ideia),
        )
        self._json(200, {
            "ok": True,
            "pid": processo.pid,
            "cli": cli,
            "status": "preparando",
        })

    def _sessao_parar(self) -> None:
        estado = _ler_json_caminho(SESSAO_ESTADO_FILE)
        if not estado.get("ativo"):
            raise APIError(409, "sessao_nao_ativa")
        pid = int(estado.get("pid") or 0)
        if _pid_sessao_vivo(pid):
            try:
                os.killpg(pid, signal.SIGTERM)  # grupo = runner + CLI
            except OSError as erro:
                raise APIError(500, "falha_ao_parar") from erro
        estado["ativo"] = False
        estado["status"] = "parado"
        estado["motivo"] = "parada_pelo_dono"
        _gravar_json_caminho(SESSAO_ESTADO_FILE, estado)
        log.info("Sessão de desenvolvimento parada pelo painel", pid=pid)
        self._json(200, {"ok": True, "pid": pid, "status": "parado"})

    def admin_dev_sessao_status(self) -> None:
        """GET /admin/dev/sessao — estado + log + caixa pendente do painel.

        Contrato: {ok, ativo, pid, cli, status, started_at, ideia_preview,
        analise, testes, diff, commit, motivo, caixa_pendente, log_tail}.
        Sessão cujo processo morreu sem registrar (crash/restart) é
        normalizada aqui — o painel nunca mente sobre "executando".
        """
        self._require_admin()
        estado = _ler_json_caminho(SESSAO_ESTADO_FILE)
        pid = int(estado.get("pid") or 0)
        if estado.get("ativo") and not _pid_sessao_vivo(pid):
            estado["ativo"] = False
            estado["status"] = "interrompida"
            estado["motivo"] = "processo_ausente"
            _gravar_json_caminho(SESSAO_ESTADO_FILE, estado)
        caixa = _ler_caixa_caminho(SESSAO_CAIXA_FILE)
        pendentes = [
            m for m in caixa
            if m.get("de") == "sistema"
            and m.get("tipo") == "pedir_autorizacao"
            and not m.get("respondida")
        ]
        resposta: dict[str, Any] = {
            "ok": True,
            "ativo": False,
            "status": "parada",
            "pid": None,
            "cli": "auto",
            "caixa_pendente": 0,
        }
        resposta.update(estado)
        resposta["caixa_pendente"] = len(pendentes)
        resposta["log_tail"] = _tail_log(SESSAO_LOG_FILE)
        self._json(200, resposta)

    # --- Caixa de desenvolvimento (autorização do dono) -------------------

    def admin_dev_caixa_status(self) -> None:
        """GET /admin/dev/caixa — mensagens sistema ↔ dono da sessão.

        O runner publica `pedir_autorizacao` quando a CLI emite o marcador
        [AUTORIZACAO]; o dono responde aqui (POST) e a sessão retoma.
        Contrato: {ok, mensagens, total, pendentes}.
        """
        self._require_admin()
        mensagens = _ler_caixa_caminho(SESSAO_CAIXA_FILE)
        pendentes = [
            m for m in mensagens
            if m.get("de") == "sistema"
            and m.get("tipo") == "pedir_autorizacao"
            and not m.get("respondida")
        ]
        self._json(200, {
            "ok": True,
            "mensagens": mensagens,
            "total": len(mensagens),
            "pendentes": len(pendentes),
        })

    def admin_dev_caixa_write(self) -> None:
        """POST /admin/dev/caixa — resposta/autorização do dono (texto novo).

        Body: {"texto": str (1..4000)}. O runner só conta mensagens NOVAS
        depois do pedido — a história nunca é re-enviada à CLI.
        """
        self._require_admin()
        data = self._read_json()
        if not isinstance(data, dict):
            raise APIError(400, "body_invalido")
        texto = data.get("texto")
        if not isinstance(texto, str) or not texto.strip():
            raise APIError(400, "texto_obrigatorio")
        if len(texto) > SESSAO_CAIXA_MAX_CHARS:
            raise APIError(400, "texto_muito_longo")
        mensagens = _ler_caixa_caminho(SESSAO_CAIXA_FILE)
        if len(mensagens) > 500:  # teto anti-desborro do histórico
            mensagens = mensagens[-400:]
        mensagem = {
            "id": str(uuid.uuid4()),
            "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
            "de": "dono",
            "tipo": "resposta",
            "texto": texto.strip(),
            "respondida": False,
        }
        mensagens.append(mensagem)
        _gravar_caixa_caminho(SESSAO_CAIXA_FILE, mensagens)
        log.info(
            "Resposta do dono na caixa de desenvolvimento",
            chars=len(texto),
            sessao_ativa=bool(_ler_json_caminho(SESSAO_ESTADO_FILE).get("ativo")),
        )
        self._json(200, {"ok": True, "mensagem": mensagem, "total": len(mensagens)})

    def admin_dev_caixa_clear(self) -> None:
        """DELETE /admin/dev/caixa — limpa o histórico da caixa (idempotente)."""
        self._require_admin()
        _gravar_caixa_caminho(SESSAO_CAIXA_FILE, [])
        log.info("Caixa de desenvolvimento limpa pelo painel admin")
        self._json(200, {"ok": True, "total": 0})

    # -- Canal de ideias (txt.txt) + Casa de Limitações (v1.13.0) ------------

    IDEIAS_FILE = Path("txt.txt")
    IDEIAS_MAX_CHARS = 20000  # mesmo teto do canal de pedidos

    def admin_ideias_status(self) -> None:
        """GET /admin/ideias — conteúdo do txt.txt (canal do DONO).

        O dono escreve ideias/pedidos de informação aqui (pelo painel do
        site ou do app); v1.13.0. Contrato: {ok, existe, conteudo, bytes}.
        """
        self._require_admin()
        caminho = self.IDEIAS_FILE
        if not caminho.is_file():
            self._json(200, {"ok": True, "existe": False, "conteudo": "", "bytes": 0})
            return
        bruto = caminho.read_text(encoding="utf-8", errors="replace")
        self._json(200, {
            "ok": True,
            "existe": True,
            "conteudo": bruto,
            "bytes": len(bruto.encode("utf-8")),
        })

    def admin_ideias_write(self) -> None:
        """PUT /admin/ideias — o dono escreve no txt.txt (substitui).

        Body: {"conteudo": str (0..20000 chars)} — vazio é válido (rascunho
        limpo). Escrita ATÔMICA (tmp + rename), padrão do canal de pedidos.
        """
        self._require_admin()
        data = self._read_json()
        if not isinstance(data, dict):
            raise APIError(400, "body_invalido")
        conteudo = data.get("conteudo")
        if not isinstance(conteudo, str):
            raise APIError(400, "conteudo_obrigatorio")
        if len(conteudo) > self.IDEIAS_MAX_CHARS:
            raise APIError(400, "conteudo_muito_longo")
        tmp = self.IDEIAS_FILE.with_suffix(".txt.tmp")
        try:
            tmp.write_text(conteudo, encoding="utf-8")
            tmp.replace(self.IDEIAS_FILE)
        except OSError as erro:
            raise APIError(500, "falha_ao_gravar") from erro
        log.info(
            "txt.txt gravado pelo painel admin", chars=len(conteudo)
        )
        self._json(200, {
            "ok": True,
            "bytes": len(conteudo.encode("utf-8")),
        })

    def admin_ideias_clear(self) -> None:
        """DELETE /admin/ideias — zera o txt.txt (idempotente)."""
        self._require_admin()
        tmp = self.IDEIAS_FILE.with_suffix(".txt.tmp")
        try:
            tmp.unlink()
        except FileNotFoundError:
            pass
        try:
            self.IDEIAS_FILE.write_text("", encoding="utf-8")
        except OSError as erro:
            raise APIError(500, "falha_ao_limpar") from erro
        log.info("txt.txt zerado pelo painel admin")
        self._json(200, {"ok": True, "bytes": 0})

    def admin_limitacoes_status(self) -> None:
        """GET /admin/limitacoes — o que o sistema NÃO soube responder.

        Registro AUTOMÁTICO (core/limitacoes.py): fallback honesto esgotado
        e action de fastpath degradada. O dono lê aqui as candidatas a
        melhoria — o sistema percebendo as próprias limitações (v1.13.0).
        Contrato: {ok, existe, entradas: [{ts, motivo, pergunta}], total, bytes}.
        """
        self._require_admin()
        from core.limitacoes import ler_limitacoes
        self._json(200, ler_limitacoes())

    def admin_limitacoes_clear(self) -> None:
        """DELETE /admin/limitacoes — limpa o registro (idempotente)."""
        self._require_admin()
        from core.limitacoes import limpar_limitacoes
        self._json(200, limpar_limitacoes())

    # -- Vigia da Rede (ordem do dono, 19/11/2026) ------------------------
    def _vigia_body(self) -> tuple[str, str]:
        """Body ``{alvo?, nome?}`` validado → (alvo, nome).

        `alvo` aceita MAC, IP ou o NÚMERO da listagem (regra 14: o dono
        não digita MAC); vazio = o único pendente quando há um só.
        """
        data = self._read_json()
        if not isinstance(data, dict):
            raise APIError(400, "body_invalido")
        alvo = str(data.get("alvo") or "").strip()
        nome = str(data.get("nome") or "").strip()
        if len(alvo) > 64 or len(nome) > 40:
            raise APIError(400, "parametro_invalido")
        return alvo, nome

    def admin_vigia_status(self) -> None:
        """GET /admin/vigia — pendentes do Vigia + status de conexão.

        O inventário já traz `nome`/`ultima_vez`; o "conectado agora" é
        medido na hora pela tabela ARP (a linha do log só a cada 5 min).
        Rastreio (19/12): `entradas`/`ultima_entrada`/`saiu_em` vêm do
        estado (gravados pelo vigia) e `silenciado`/`aleatorizado` da
        projeção rica — merge por posição sobre `resumo_pendentes` (que
        projeta só os campos antigos; actions.py não foi tocado).
        Contrato: {ok, existe, pendentes: [{n, mac, ip, fabricante, nome,
        conectado, ultima_vez, desde, entradas, ultima_entrada, saiu_em,
        silenciado, aleatorizado}], total, ciclos, ultima_varredura}.
        """
        self._require_admin()
        from tools.actions.actions import resumo_pendentes
        from tools.monitor import network_watchdog as vigia

        if not vigia.ESTADO_FILE.exists():
            self._json(200, {
                "ok": True, "existe": False, "pendentes": [], "total": 0,
                "pendentes_seguranca": [], "total_seguranca": 0,
                "ciclos": 0, "ultima_varredura": None,
            })
            return
        estado = vigia.carregar_estado()
        pendentes = [
            p for p in (estado.get("pendentes_novos") or [])
            if isinstance(p, dict)
        ]
        pendentes_seg = [
            p for p in (estado.get("pendentes_seguranca") or [])
            if isinstance(p, dict)
        ]
        ricos = vigia.pendentes_ricos(
            pendentes,
            estado.get("dispositivos") or {},
            set(vigia.vizinhos_sem_ping()),
            vigia.agora_iso(),
        )
        resumo = resumo_pendentes(ricos)
        # Rastreio (19/12): campos novos que `resumo_pendentes` (actions.py)
        # não projeta — merge por posição, as duas listas vêm do mesmo `ricos`.
        for item, rico in zip(resumo, ricos):
            item["entradas"] = rico.get("entradas") or 1
            item["ultima_entrada"] = rico.get("ultima_entrada")
            item["saiu_em"] = rico.get("saiu_em")
            item["silenciado"] = bool(rico.get("silenciado"))
            item["aleatorizado"] = bool(rico.get("aleatorizado"))
        self._json(200, {
            "ok": True,
            "existe": True,
            "pendentes": resumo,
            "total": len(ricos),
            "pendentes_seguranca": pendentes_seg,
            "total_seguranca": len(pendentes_seg),
            "ciclos": int(estado.get("ciclos") or 0),
            "ultima_varredura": estado.get("ultima_varredura"),
        })

    def admin_vigia_conhecer(self) -> None:
        """POST /admin/vigia/conhecer — botão "Reconhecer" do painel.

        Chama a MESMA action do chat (`network_conhecer`) — um caminho só
        de resolução, com reemissão imediata da linha de estado (o aviso
        some na hora, sem esperar o ciclo de 5 min do vigia).
        """
        self._require_admin()
        alvo, nome = self._vigia_body()
        from tools.actions.actions import network_conhecer

        resultado = network_conhecer(alvo, nome)
        log.info(
            "vigia: reconhecido pelo painel",
            alvo=alvo or "(único pendente)",
            ok=bool(resultado.get("ok")),
        )
        self._json(200, resultado)

    def admin_vigia_bloquear(self) -> None:
        """POST /admin/vigia/bloquear — botão "Bloquear" (modo operador).

        Pode levar até ~2 min: a action abre a UI real do roteador
        (Controlo de Acesso) e devolve o que ele respondeu. Cada request
        tem a sua thread no ThreadingHTTPServer — a espera não congela o
        resto do painel.
        """
        self._require_admin()
        alvo, _nome = self._vigia_body()
        from tools.actions.actions import network_bloquear

        log.info(
            "vigia: bloquear pelo painel iniciado",
            alvo=alvo or "(único pendente)",
        )
        resultado = network_bloquear(alvo)
        log.info(
            "vigia: bloquear pelo painel terminou",
            ok=bool(resultado.get("ok")),
            erro=str(resultado.get("error") or "")[:120],
        )
        self._json(200, resultado)

    def history_delete_message(self, user_id: str, message_id: str) -> None:
        """DELETE /history/{user_id}/messages/{message_id} — apaga UMA mensagem.

        Dono ou admin (mesmo gate do /history). A mensagem tem de pertencer
        ao balde do user_id — 404 caso contrário (não revela existência).
        Uso: remover do histórico uma resposta sem nexo (ex.: falha cacheada
        que o cache antigo guardou).
        """
        orch = self.api.orchestrator
        if orch is None or orch.history is None:
            raise APIError(501, "historico_indisponivel")
        uid = self._check_owner(user_id)
        try:
            mid = int(message_id)
        except ValueError:
            raise APIError(400, "message_id_invalido")
        removed = orch.history.delete_message(uid, mid)
        if not removed:
            raise APIError(404, "mensagem_inexistente")
        self._json(200, {"ok": True, "user_id": uid, "message_id": mid})

    def history_stats(self, user_id: str) -> None:
        orch = self.api.orchestrator
        if orch is None or orch.history is None:
            raise APIError(501, "historico_indisponivel")
        uid = self._check_owner(user_id)
        if not self._historico_existe(uid):
            raise APIError(404, "historico_inexistente")
        stats = orch.history.stats(user_id=uid)
        self._json(
            200,
            {"ok": True, "user_id": uid, "stats": stats},
        )

    def history_get(self, user_id: str) -> None:
        orch = self.api.orchestrator
        if orch is None or orch.history is None:
            raise APIError(501, "historico_indisponivel")
        uid = self._check_owner(user_id)
        if not self._historico_existe(uid):
            raise APIError(404, "historico_inexistente")
        query = parse_qs(urlsplit(self.path).query)
        profile = query.get("profile", ["auto"])[0].strip() or "auto"
        raw_limit = query.get("limit", ["50"])[0]
        try:
            limit = max(1, min(int(raw_limit), 200))
        except ValueError:
            limit = 50
        # Paginação por cursor: ?before=<id> devolve a página ANTERIOR (mensagens
        # mais antigas que o id), com has_more/oldest_id para encadear.
        before_raw = query.get("before", [""])[0].strip()
        before_id: Optional[int] = None
        if before_raw:
            try:
                before_id = int(before_raw)
            except ValueError:
                raise APIError(400, "before_invalido")
        has_page = hasattr(orch.history, "get_messages_page")
        if has_page:
            page = orch.history.get_messages_page(
                uid, profile=profile, limit=limit, before_id=before_id
            )
            messages = [m.to_dict() for m in page["messages"]]
            self._json(
                200,
                {
                    "ok": True,
                    "user_id": uid,
                    "profile": profile,
                    "messages": messages,
                    "total": len(messages),
                    "has_more": page["has_more"],
                    "oldest_id": page["oldest_id"],
                },
            )
            return
        msgs = orch.history.get_messages(uid, profile=profile, limit=limit)
        messages = [m.to_dict() for m in msgs]
        self._json(
            200,
            {
                "ok": True,
                "user_id": uid,
                "profile": profile,
                "messages": messages,
                "total": len(messages),
            },
        )

    def memory_search(self, user_id: str) -> None:
        # Dono ANTES da disponibilidade: não revela se o store existe para o
        # histórico de outra pessoa (403 precede o 501).
        uid = self._check_owner(user_id)
        vector = self.api.vector
        if vector is None:
            raise APIError(
                501,
                "memória vetorial não conectada (VectorStore) — RAG "
                "requer store_dir injetado",
            )
        query = parse_qs(urlsplit(self.path).query).get("q", [""])[0].strip()
        if not query:
            raise APIError(400, "q_obrigatorio")
        raw_top = parse_qs(urlsplit(self.path).query).get("top_k", ["3"])[0]
        try:
            top_k = max(1, min(int(raw_top), 20))
        except ValueError:
            top_k = 3
        results = vector.search(uid, query, top_k=top_k)
        self._json(
            200,
            {
                "ok": True,
                "user_id": uid,
                "query": query,
                "results": [
                    {
                        "doc_id": r.doc_id,
                        "text": r.text,
                        "score": round(r.score, 4),
                        "metadata": r.metadata,
                    }
                    for r in results
                ],
            },
        )

    def ws_chat(self) -> None:
        raise APIError(
            501,
            "WebSocket /ws/chat não implementado na camada stdlib — "
            "streaming token-a-token exige servidor assíncrono dedicado "
            "(decisão registrada na Fase 5.2)",
        )

    # -- Helpers internos ----------------------------------------------------

    def _providers(self) -> list[Any]:
        if self.api.orchestrator is None:
            return []
        return list(self.api.orchestrator.providers)

    def _provider_names(self) -> list[str]:
        return [
            getattr(p, "name", "") or type(p).__name__
            for p in self._providers()
        ]

    def _orch_snapshot(self) -> dict[str, Any]:
        orch = self.api.orchestrator
        if orch is None:
            return {"status": "degraded", "orchestrator": False}
        snapshot = orch.metrics.snapshot()
        snapshot["status"] = "up"
        snapshot["orchestrator"] = True
        return snapshot
