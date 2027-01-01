"""
OMEGA DRAKON • TESTS
Módulo: tests/test_api.py
Descrição: Testes da API REST (integrations/api/) — Fase 5, item 5.2:
           tabela de rotas (17 endpoints), servidor real em loopback
           (ThreadingHTTPServer), API key via X-API-Key, rate limit por IP,
           CORS e comportamento de cada endpoint (health, profiles,
           presence, dashboard/chat HTML, metrics, message sobre o
           Orchestrator, transcribe/tts com handlers plugáveis, history,
           memory search/RAG, ws/chat 501).
Interface Viva: Nicky Virthy
Arquiteto: Alex Projeti

Baseado em:
  - Nicky interfaces/api.py (17 endpoints, porta 8000)
  - docs/NICKY_LEGACY_ANALYSIS.md §9
  - ROADMAP_ABSORCAO.md Fase 5, item 5.2
"""

from __future__ import annotations

import json

from storage.database import Database
from pathlib import Path

import pytest

from core.capabilities import OD_VERSION
from core.orchestrator import Orchestrator, RecordingProvider
from core.security import SecurityManager
from integrations.api import (
    APIConfig,
    APIServer,
    DEFAULT_PROFILE,
    ROUTES,
)
from integrations.api.server import ROTA_FERRAMENTAS, _APP_VERSION_CODE
from memory.cache import LLMCache
from memory.history import ConversationHistory
from memory.vector import VectorStore
from tools.actions import build_registry


import urllib.request as _urllib_req


class _NoRedirectHandler(_urllib_req.HTTPRedirectHandler):
    """Redirect handler que NÃO segue 3xx — captura o 302 no teste."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _request(port, method, path, api_key=None, body=None, raw_body=None,
             headers=None):
    """Faz uma requisição HTTP real; devolve (status, corpo, headers)."""
    import urllib.error
    import urllib.request

    url = f"http://127.0.0.1:{port}{path}"
    data = raw_body if raw_body is not None else (
        json.dumps(body).encode("utf-8") if body is not None else None
    )
    request = urllib.request.Request(url, data=data, method=method)
    if api_key:
        request.add_header("X-API-Key", api_key)
    for name, value in (headers or {}).items():
        request.add_header(name, value)
    if data is not None:
        request.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(request, timeout=10) as resp:
            return resp.status, resp.read(), dict(resp.headers)
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), dict(exc.headers)


def _json_response(result) -> dict:
    return json.loads(result[1].decode("utf-8"))


def make_orch(
    base: Path, *, history: bool = True, cache: bool = True,
    database: bool = False,
) -> Orchestrator:
    """Orchestrator com RecordingProvider e memórias opcionais em tmp.
    Com database=True, histórico e cache usam SQLite temporária (com ids)."""
    db = Database(base / "od-test.db") if database else None
    kwargs = {"database": db} if db is not None else {}
    return Orchestrator(
        providers=[RecordingProvider("echo", reply="resposta-od")],
        history=(
            ConversationHistory(base_dir=base / "hist", **kwargs)
            if history else None
        ),
        cache=(
            LLMCache(cache_dir=base / "cache", profile="guardian", **kwargs)
            if cache else None
        ),
    )


@pytest.fixture()
def serve():
    """Sobe APIServers sob demanda e derruba todos no fim do teste."""
    servers: list[APIServer] = []

    def _start(
        orch=None, *, config=None, vector=None
    ) -> APIServer:
        cfg = config or APIConfig(port=0, rate_limit_max=0)
        srv = APIServer(orch, config=cfg, vector=vector)
        srv.serve_background()
        servers.append(srv)
        return srv

    yield _start
    for srv in servers:
        try:
            srv.stop()
        except Exception:  # pragma: no cover — teardown defensivo
            pass


# ===========================================================================
# Tabela de rotas (17 endpoints do legado)
# ===========================================================================

class TestAPIRoutes:
    """Registro declarativo: 17 rotas com método, handler e auth."""

    def test_routes_mirror_legacy(self) -> None:
        """17 endpoints do legado + /capabilities (v0.27.3) + /site* +
        /actions + /executa (v1.2.0 — app Android) + /push/* (push FCM) +
        /supervision (2026-09-15) + /account/* e /admin/* (painéis
        dashboard/admin, 2026-09-26) + deleção de mensagem única e
        saneamento do cache (2026-09-26) + /app/version (v1.7.0,
        auto-atualização do app) + /admin/ideias e
        /admin/limitacoes (v1.13.0 — canal do dono no txt.txt + Casa de
        Limitações) + /admin/dev/sessao e /admin/dev/caixa (2026-10-08 —
        sessão de desenvolvimento on-demand + caixa de autorização) +
        deleção de mensagem única e saneamento do cache (2026-09-26) +
        /app/version (v1.7.0, auto-atualização do app) + fila de
        downloads resumable (Parte D do NOMAD, 2026-10-14) + auto-update
        de modelos/conteúdo (Parte E do NOMAD, 2026-10-14) + registro de
        ferramentas/skills estilo Supply Depot (Parte F do NOMAD,
        2026-10-15) + lista pública /registry, registro do comprador
        /registry/posse e QR de posse do dono (Etapa 4 do Registro
        Mestre, 2026-10-15) + ciclos de coleção da frente NV (16/10) +
        portário /f/<ferramenta> das 5 ferramentas (fase 1, 21/10) +
        /auth/session-cookie (sessão do chat vira cookie, 22/10) +
        PUT /admin/users/{username}/role (papel da conta, frente C, 23/10) +
        GET /api/radio/agora ("Tocando agora" da rádio, Item 1, 02/11) +
        /radio-pro e /api/radio/pro/* (área do ouvinte logado, 04/11) +
        /api/radio/cantores (lista de cantores indesejados, 05/11) +
        export/import do catálogo do Supply Depot (TODO §3.1, 09/11) +
        Task Queue R1 (create/list/events/detail/retry/delete, 13/11) +
        curadoria do acervo da rádio (excluir música, bloqueadas e
        exceções de cantores, 17/11) + /api/radio/pro/traducao (lista
        paralela da letra, 17/11) + Vigia da Rede no painel
        (GET/POST /admin/vigia*, 19/11) + /webhook/meta (WhatsApp
        Cloud API, 21/11) + /api/ping e /api/public/inventario (sondas
        públicas, 21/11) + comparador de modelos lado a lado
        (/admin/comparador/*, fila item 5, 26/11) + pré-escuta da
        quarentena (/api/radio/quarentena e .../audio, 28/11) +
        curiosidade da faixa (/api/radio/musicas/curiosidade, 29/11) +
        atualizador do acervo no painel (/api/radio/acervo/atualizar,
        GET estado e POST disparo, 30/11) + Homebox pelo site (/homebox,
        30/11) + religação das ferramentas Nômade (/api/nomad/estado e
        /api/nomad/religar, 30/11) + curadoria do acervo em página
        própria (/radio-curadoria, 16/12)."""
        # 01/01/2027: 179 = 173 + GET /compras, GET/POST /api/compras e
        # os POST /api/compras/marcar|remover|limpar (lista de compras).
        assert len(ROUTES) == 179
        by = {(r.method, r.path): r for r in ROUTES}
        expected = {
            ("GET", "/"), ("GET", "/health"), ("GET", "/profiles"),
            # Sondas públicas (ordem do dono, 21/11, txt.txt).
            ("GET", "/api/ping"),
            ("GET", "/api/public/inventario"),
            ("GET", "/profiles/{name}"), ("GET", "/presence/today"),
            ("GET", "/dashboard"), ("GET", "/admin"), ("GET", "/chat"),
            # Admin em páginas (30/12): /admin/secao/<secao> — seção por vez.
            ("GET", "/admin/secao/{secao}"),
            ("GET", "/metrics"),
            ("GET", "/site"), ("GET", "/site/{file}"),
            ("GET", "/app/version"),
            # Rádio (Item 1, 02/11): "Tocando agora" — pública como
            # /app/version (a página do ouvinte sonda sem credencial)
            ("GET", "/api/radio/agora"),
            # Mapa nativo no app (31/12, item 7): estilo do MapLibre.
            ("GET", "/api/mapa/estilo"),
            # Área do ouvinte logado (04/11): gate de sessão no handler.
            ("GET", "/radio-pro"),
            # Estação meteorológica (01/01/2027): página e dados com gate
            # de sessão no handler (card do tempo leva pra cá).
            ("GET", "/estacao"), ("GET", "/api/estacao/dados"),
            # Lista de compras (01/01/2027): página interna + API (gate
            # admin no handler; Homebox entra na conferência).
            ("GET", "/compras"), ("GET", "/api/compras"),
            ("POST", "/api/compras"), ("POST", "/api/compras/marcar"),
            ("POST", "/api/compras/remover"),
            ("POST", "/api/compras/limpar"),
            # Curadoria em página própria (16/12, ordem do dono): gate de
            # sessão + papel admin no handler, arquivo em site_admin/.
            ("GET", "/radio-curadoria"),
            # Legado (16/12, ordem do dono): administrativo, gate no handler.
            ("GET", "/legado"), ("GET", "/legado/consolidado.md"),
            # 29/12 (124ª): páginas de leitura dos documentos MD do dono.
            ("GET", "/legado/docs"), ("GET", "/legado/md/{file}"),
            # Marketplace (16/12, ordem do dono): administrativo, gate no handler.
            ("GET", "/marketplace"),
            # Homebox pelo site (30/11): mesmo portão do portário.
            ("GET", "/homebox"),
            # Foto → identificar → cadastrar (pendência nº 4, 08/12).
            ("POST", "/homebox/identifica"),
            ("GET", "/api/radio/pro/dados"),
            ("GET", "/api/radio/pro/traducao"),
            ("POST", "/api/radio/pro/pedido"),
            # Pré-escuta da quarentena (28/11): gate do dono no handler.
            ("GET", "/api/radio/quarentena"),
            ("GET", "/api/radio/quarentena/audio"),
            ("POST", "/api/radio/quarentena/editar"),
            ("POST", "/api/radio/quarentena/apagar"),
            ("GET", "/api/radio/quarentena/acervo-audio"),
            ("POST", "/api/radio/quarentena/aprovar"),
            # Aprovação em lote (29/11): uma sync só para as faixas do filtro.
            ("POST", "/api/radio/quarentena/aprovar-lote"),
            ("POST", "/api/radio/quarentena/vinheta"),
            # Atualizador do acervo pelo painel (30/11): estado e disparo.
            ("GET", "/api/radio/acervo/atualizar"),
            ("POST", "/api/radio/acervo/atualizar"),
            # Religação das ferramentas Nômade (30/11): estado e religar.
            ("GET", "/api/nomad/estado"),
            ("POST", "/api/nomad/religar"),
            # Cantores indesejados (05/11): leitura e escrita só do dono.
            ("GET", "/api/radio/cantores"),
            # Streaming SSE do chat web (I5, 10/11): exige API Key.
            ("GET", "/api/v1/chat/stream"),
            # Decisão humana de turno pausado (human_loop).
            ("POST", "/api/v1/chat/decision"),
            ("POST", "/api/radio/cantores"),
            ("DELETE", "/api/radio/cantores"),
            # Curadoria do acervo (17/11): excluir música, bloqueadas e
            # exceções de cantores — gate do dono no handler.
            ("GET", "/api/radio/musicas"),
            ("POST", "/api/radio/musicas/excluir"),
            ("POST", "/api/radio/musicas/curiosidade"),
            ("POST", "/api/radio/musicas/bloqueadas"),
            ("DELETE", "/api/radio/musicas/bloqueadas"),
            ("POST", "/api/radio/musicas/excecoes"),
            ("DELETE", "/api/radio/musicas/excecoes"),
            ("POST", "/api/radio/musicas/decisao"),
            # Páginas internas do dono (2026-10-10): saíram de /site/ (onde
            # qualquer um as alcançava pelo Funnel) para site_admin/. A rota
            # é pública porque a navegação é de navegador; o gate real é o
            # _require_owner_page() dentro do handler (exige sessão de dono).
            ("GET", "/admin/google/apis"),
            ("GET", "/admin/google/auth"),
            ("GET", "/registry"),
            # Ciclo fechado da frente NV (16/10) — pública ANTES de /{codigo}
            ("GET", "/registry/collections"),
            ("GET", "/registry/{codigo}"),
            ("GET", "/registry/{codigo}/photo"),
            ("GET", "/registry/{codigo}/chat"),
            ("POST", "/registry/{codigo}/chat"),
            ("POST", "/registry/posse"),  # Etapa 4: registro do comprador
            ("POST", "/admin/registry"), ("GET", "/admin/registry"),
            # Ciclo fechado da frente NV (16/10) — abrir/encerrar (dono)
            ("POST", "/admin/registry/collections"),
            ("POST", "/admin/registry/collections/{nome}/encerrar"),
            ("PUT", "/admin/registry/{public_id}"),
            ("DELETE", "/admin/registry/{public_id}"),
            ("POST", "/admin/registry/{public_id}/photo"),
            ("POST", "/admin/registry/{public_id}/posse"),  # QR (Etapa 4)
            ("GET", "/admin/registry/{public_id}/posse/qr"),
            ("DELETE", "/admin/registry/{public_id}/chat/{msg_id}"),
            # Fila de downloads resumable (Parte D do NOMAD)
            ("POST", "/admin/downloads"), ("GET", "/admin/downloads"),
            ("GET", "/admin/downloads/events"),
            ("GET", "/admin/downloads/{job_id}"),
            ("POST", "/admin/downloads/{job_id}/cancel"),
            ("DELETE", "/admin/downloads/{job_id}"),
            # Task Queue (R1, 13/11) — só o dono enfileira/consulta
            ("POST", "/admin/tasks"), ("GET", "/admin/tasks"),
            ("GET", "/admin/tasks/events"),
            ("GET", "/admin/tasks/{task_id}"),
            ("POST", "/admin/tasks/{task_id}/retry"),
            ("DELETE", "/admin/tasks/{task_id}"),
            # Brief multi-IA no painel (18/11, regra 24)
            ("GET", "/admin/estado-ia"),
            # Auto-update de modelos/conteúdo (Parte E do NOMAD)
            ("GET", "/admin/auto-update"),
            ("POST", "/admin/auto-update/dry-run"),
            ("POST", "/admin/auto-update/reset"),
            ("POST", "/admin/auto-update/rollback"),
            # Registro de ferramentas/skills estilo Supply Depot (Parte F)
            ("GET", "/admin/ferramentas"),
            ("POST", "/admin/ferramentas"),
            ("GET", "/admin/ferramentas/export"),
            ("GET", "/admin/ferramentas/import"),
            ("POST", "/admin/ferramentas/import"),
            ("PUT", "/admin/ferramentas/{id}"),
            ("POST", "/admin/ferramentas/{id}/rollback"),
            ("DELETE", "/admin/ferramentas/{id}"),
            # Marketplace (E1, 2026-11-09)
            ("GET", "/admin/marketplace/catalogo"),
            ("GET", "/admin/marketplace/catalogo/{id}"),
            ("POST", "/admin/marketplace/publicar"),
            ("DELETE", "/admin/marketplace/publicar/{id}"),
            ("GET", "/admin/marketplace/instalados"),
            ("POST", "/admin/marketplace/instalar/{id}"),
            ("POST", "/admin/marketplace/desinstalar/{id}"),
            ("POST", "/admin/marketplace/atualizar/{id}"),
            ("GET", "/admin/marketplace/reviews/{id}"),
            ("GET", "/admin/marketplace/reviews/media/{id}"),
            ("POST", "/admin/marketplace/reviews/{id}"),
            ("GET", "/admin/marketplace/categorias"),
            ("GET", "/admin/marketplace/tags"),
            ("GET", "/admin/marketplace/stats"),
            # OS Updater (2026-11-10)
            ("GET", "/admin/os-updater/status"),
            ("POST", "/admin/os-updater/executar"),
            ("POST", "/admin/os-updater/reboot"),
            # Comparador de modelos (fila item 5, 26/11)
            ("GET", "/admin/comparador/modelos"),
            ("POST", "/admin/comparador/comparar"),
            ("POST", "/auth/register"), ("POST", "/auth/login"),
            ("POST", "/auth/logout"), ("GET", "/auth/me"),
            # Portário de ferramentas (fase 1 — 21/10): sem header de
            # dispatch; o gate é cookie od_sessao + papel admin DENTRO do
            # handler (AUTH_EXEMPT) — v. tests/test_portal_ferramentas.py
            ("POST", "/auth/session-cookie"),
            ("GET", ROTA_FERRAMENTAS), ("POST", ROTA_FERRAMENTAS),
            ("PUT", ROTA_FERRAMENTAS), ("DELETE", ROTA_FERRAMENTAS),
            # Preferências do perfil (TODO §3.8: tema claro/escuro)
            ("GET", "/profile/preferences"), ("PUT", "/profile/preferences"),
            ("POST", "/account/password"), ("POST", "/account/api-key"),
            ("GET", "/admin/users"),
            ("POST", "/admin/users/{username}/password"),
            ("PUT", "/admin/users/{username}/role"),
            ("DELETE", "/admin/users/{username}"),
            ("POST", "/admin/cache/prune"),
            ("POST", "/admin/dev/sessao"),
            ("GET", "/admin/dev/sessao"),
            ("GET", "/admin/dev/caixa"),
            ("POST", "/admin/dev/caixa"),
            ("DELETE", "/admin/dev/caixa"),
            ("GET", "/admin/ideias"), ("PUT", "/admin/ideias"),
            ("DELETE", "/admin/ideias"),
            ("GET", "/admin/limitacoes"), ("DELETE", "/admin/limitacoes"),
            # Vigia da Rede (19/11) — responder ao alerta pelo painel
            ("GET", "/admin/vigia"),
            ("POST", "/admin/vigia/conhecer"),
            ("POST", "/admin/vigia/bloquear"),
            ("GET", "/dashboard/stats"), ("GET", "/llms"),
            ("GET", "/capabilities"), ("GET", "/actions"),
            ("POST", "/message"), ("POST", "/anon/message"),
            ("POST", "/executa"),
            ("POST", "/transcribe"), ("POST", "/tts"),
            # WhatsApp Cloud API (Meta, 21/11): gate é do handler.
            ("GET", "/webhook/meta"), ("POST", "/webhook/meta"),
            # Rádio Nicky (Etapa D, 27/10): AzuraCast → locução. Auth é o
            # token no path (AUTH_EXEMPT; gate no handler radio_webhook).
            ("POST", "/radio/webhook/{token}"),
            ("POST", "/push/register"), ("POST", "/push/unregister"),
            ("POST", "/push/test"), ("GET", "/push/devices"),
            ("GET", "/supervision"),
            ("DELETE", "/history/{user_id}"),
            ("DELETE", "/history/{user_id}/messages/{message_id}"),
            ("GET", "/history/{user_id}/stats"),
            ("GET", "/history/{user_id}"),
            ("GET", "/memory/{user_id}/search"), ("GET", "/ws/chat"),
        }
        assert set(by) == expected

    def test_auth_flags_follow_legacy(self) -> None:
        """Somente os endpoints operacionais pedem API Key (como no legado)."""
        auth = {(r.method, r.path) for r in ROUTES if r.auth}
        assert auth == {
            # Preferências do perfil (TODO §3.8: tema claro/escuro)
            ("GET", "/profile/preferences"), ("PUT", "/profile/preferences"),
            ("POST", "/account/password"), ("POST", "/account/api-key"),
            ("POST", "/registry/{codigo}/chat"),
            ("GET", "/admin/users"),
            ("POST", "/admin/registry"), ("GET", "/admin/registry"),
            ("PUT", "/admin/registry/{public_id}"),
            ("DELETE", "/admin/registry/{public_id}"),
            ("POST", "/admin/registry/{public_id}/photo"),
            # Foto → identificar → cadastrar (pendência nº 4, 08/12)
            ("POST", "/homebox/identifica"),
            # Ciclo fechado da frente NV (16/10) — só o dono abre/encerra
            ("POST", "/admin/registry/collections"),
            ("POST", "/admin/registry/collections/{nome}/encerrar"),
            # Etapa 4 (2026-10-15): comprador com conta + QR do dono
            ("POST", "/registry/posse"),
            ("POST", "/admin/registry/{public_id}/posse"),
            ("GET", "/admin/registry/{public_id}/posse/qr"),
            ("DELETE", "/admin/registry/{public_id}/chat/{msg_id}"),
            # Fila de downloads resumable (Parte D do NOMAD)
            ("POST", "/admin/downloads"), ("GET", "/admin/downloads"),
            ("GET", "/admin/downloads/events"),
            ("GET", "/admin/downloads/{job_id}"),
            ("POST", "/admin/downloads/{job_id}/cancel"),
            ("DELETE", "/admin/downloads/{job_id}"),
            # Task Queue (R1, 13/11) — só o dono enfileira/consulta
            ("POST", "/admin/tasks"), ("GET", "/admin/tasks"),
            ("GET", "/admin/tasks/events"),
            ("GET", "/admin/tasks/{task_id}"),
            ("POST", "/admin/tasks/{task_id}/retry"),
            ("DELETE", "/admin/tasks/{task_id}"),
            # Brief multi-IA no painel (18/11, regra 24)
            ("GET", "/admin/estado-ia"),
            # Auto-update de modelos/conteúdo (Parte E do NOMAD)
            ("GET", "/admin/auto-update"),
            ("POST", "/admin/auto-update/dry-run"),
            ("POST", "/admin/auto-update/reset"),
            ("POST", "/admin/auto-update/rollback"),
            # Registro de ferramentas/skills estilo Supply Depot (Parte F)
            ("GET", "/admin/ferramentas"),
            ("POST", "/admin/ferramentas"),
            ("GET", "/admin/ferramentas/export"),
            ("GET", "/admin/ferramentas/import"),
            ("POST", "/admin/ferramentas/import"),
            ("PUT", "/admin/ferramentas/{id}"),
            ("POST", "/admin/ferramentas/{id}/rollback"),
            ("DELETE", "/admin/ferramentas/{id}"),
            # Marketplace (E1, 2026-11-09)
            ("GET", "/admin/marketplace/catalogo"),
            ("GET", "/admin/marketplace/catalogo/{id}"),
            ("POST", "/admin/marketplace/publicar"),
            ("DELETE", "/admin/marketplace/publicar/{id}"),
            ("GET", "/admin/marketplace/instalados"),
            ("POST", "/admin/marketplace/instalar/{id}"),
            ("POST", "/admin/marketplace/desinstalar/{id}"),
            ("POST", "/admin/marketplace/atualizar/{id}"),
            ("GET", "/admin/marketplace/reviews/{id}"),
            ("GET", "/admin/marketplace/reviews/media/{id}"),
            ("POST", "/admin/marketplace/reviews/{id}"),
            ("GET", "/admin/marketplace/categorias"),
            ("GET", "/admin/marketplace/tags"),
            ("GET", "/admin/marketplace/stats"),
            # OS Updater (2026-11-10)
            ("GET", "/admin/os-updater/status"),
            ("POST", "/admin/os-updater/executar"),
            ("POST", "/admin/os-updater/reboot"),
            # Comparador de modelos (fila item 5, 26/11)
            ("GET", "/admin/comparador/modelos"),
            ("POST", "/admin/comparador/comparar"),
            ("POST", "/admin/users/{username}/password"),
            ("PUT", "/admin/users/{username}/role"),
            ("DELETE", "/admin/users/{username}"),
            ("POST", "/admin/cache/prune"),
            ("POST", "/admin/dev/sessao"),
            ("GET", "/admin/dev/sessao"),
            ("GET", "/admin/dev/caixa"),
            ("POST", "/admin/dev/caixa"),
            ("DELETE", "/admin/dev/caixa"),
            ("GET", "/admin/ideias"), ("PUT", "/admin/ideias"),
            ("DELETE", "/admin/ideias"),
            ("GET", "/admin/limitacoes"), ("DELETE", "/admin/limitacoes"),
            # Vigia da Rede (19/11) — responder ao alerta pelo painel
            ("GET", "/admin/vigia"),
            ("POST", "/admin/vigia/conhecer"),
            ("POST", "/admin/vigia/bloquear"),
            ("GET", "/dashboard/stats"), ("GET", "/llms"),
            ("GET", "/capabilities"), ("GET", "/actions"),
            ("POST", "/message"), ("POST", "/executa"),
            ("POST", "/push/register"), ("POST", "/push/unregister"),
            ("POST", "/push/test"), ("GET", "/push/devices"),
            ("GET", "/supervision"),
            ("POST", "/transcribe"), ("POST", "/tts"),
            ("POST", "/auth/logout"), ("GET", "/auth/me"),
            ("DELETE", "/history/{user_id}"),
            ("DELETE", "/history/{user_id}/messages/{message_id}"),
            ("GET", "/history/{user_id}/stats"),
            ("GET", "/history/{user_id}"),
            ("GET", "/memory/{user_id}/search"), ("GET", "/ws/chat"),
            # Streaming SSE do chat web (I5, 10/11): exige API Key.
            ("GET", "/api/v1/chat/stream"),
            # Decisão humana de turno pausado (human_loop).
            ("POST", "/api/v1/chat/decision"),
        }
        public = {(r.method, r.path) for r in ROUTES if not r.auth}
        assert public == {
            ("GET", "/"), ("GET", "/health"), ("GET", "/profiles"),
            ("GET", "/api/ping"), ("GET", "/api/public/inventario"),
            ("GET", "/profiles/{name}"), ("GET", "/presence/today"),
            ("GET", "/dashboard"), ("GET", "/admin"), ("GET", "/chat"),
            # Admin em páginas (30/12): mesmo shell público do /admin; o
            # gate real é o JS whoAmI + os handlers /admin/* (auth=True).
            ("GET", "/admin/secao/{secao}"),
            ("GET", "/metrics"),
            ("GET", "/site"), ("GET", "/site/{file}"),
            ("GET", "/app/version"),
            ("GET", "/api/radio/agora"),  # Tocando agora da rádio (02/11)
            # Mapa nativo no app (31/12, item 7): estilo do MapLibre.
            ("GET", "/api/mapa/estilo"),
            # Área do ouvinte logado (04/11): gate de sessão no handler.
            ("GET", "/radio-pro"),
            # Estação meteorológica (01/01/2027): página e dados com gate
            # de sessão no handler (navegador opera por cookie).
            ("GET", "/estacao"), ("GET", "/api/estacao/dados"),
            # Lista de compras (01/01/2027): página e API com gate admin
            # no handler (navegador opera por cookie).
            ("GET", "/compras"), ("GET", "/api/compras"),
            ("POST", "/api/compras"), ("POST", "/api/compras/marcar"),
            ("POST", "/api/compras/remover"),
            ("POST", "/api/compras/limpar"),
            # Curadoria em página própria (16/12): mesmo portão.
            ("GET", "/radio-curadoria"),
            # Cantores indesejados (31/12/2026, 135ª): a página
            # /radio-curadoria opera por cookie; gate no handler
            # (_exige_admin_do_acervo), como o resto da curadoria.
            ("GET", "/api/radio/cantores"),
            ("POST", "/api/radio/cantores"),
            ("DELETE", "/api/radio/cantores"),
            # Legado (16/12, ordem do dono): administrativo, gate no handler.
            ("GET", "/legado"), ("GET", "/legado/consolidado.md"),
            # 29/12 (124ª): páginas de leitura dos documentos MD do dono.
            ("GET", "/legado/docs"), ("GET", "/legado/md/{file}"),
            ("GET", "/marketplace"),
            # Homebox pelo site (30/11): gate de dono dentro do handler.
            ("GET", "/homebox"),
            ("GET", "/api/radio/pro/dados"),
            ("GET", "/api/radio/pro/traducao"),  # lista paralela (17/11)
            ("POST", "/api/radio/pro/pedido"),
            # Curadoria do acervo (17/11): gate do dono no handler.
            ("GET", "/api/radio/musicas"),
            ("POST", "/api/radio/musicas/excluir"),
            ("POST", "/api/radio/musicas/curiosidade"),
            ("POST", "/api/radio/musicas/bloqueadas"),
            ("DELETE", "/api/radio/musicas/bloqueadas"),
            ("POST", "/api/radio/musicas/excecoes"),
            ("DELETE", "/api/radio/musicas/excecoes"),
            ("POST", "/api/radio/musicas/decisao"),
            # Pré-escuta da quarentena (28/11): gate do dono no handler.
            ("GET", "/api/radio/quarentena"),
            ("GET", "/api/radio/quarentena/audio"),
            ("POST", "/api/radio/quarentena/editar"),
            ("POST", "/api/radio/quarentena/apagar"),
            ("GET", "/api/radio/quarentena/acervo-audio"),
            ("POST", "/api/radio/quarentena/aprovar"),
            # Aprovação em lote (29/11): uma sync só para as faixas do filtro.
            ("POST", "/api/radio/quarentena/aprovar-lote"),
            ("POST", "/api/radio/quarentena/vinheta"),
            # Atualizador do acervo (30/11): gate do dono no handler.
            ("GET", "/api/radio/acervo/atualizar"),
            ("POST", "/api/radio/acervo/atualizar"),
            # Religação das ferramentas (30/11): gate do dono no handler.
            ("GET", "/api/nomad/estado"),
            ("POST", "/api/nomad/religar"),
            ("GET", "/registry"),  # lista pública da loja (Etapa 4)
            ("GET", "/registry/collections"),  # ciclos NV (16/10)
            ("GET", "/registry/{codigo}"),
            ("GET", "/registry/{codigo}/photo"),
            ("GET", "/registry/{codigo}/chat"),
            ("POST", "/auth/register"), ("POST", "/auth/login"),
            ("POST", "/anon/message"),
            # Páginas internas do dono: rota pública (navegação de navegador),
            # gate no handler — v. test_routes_mirror_legacy.
            ("GET", "/admin/google/apis"),
            ("GET", "/admin/google/auth"),
            # Portário de ferramentas (fase 1 — 21/10): rota sem header de
            # dispatch; o gate é cookie od_sessao + papel admin DENTRO do
            # handler (AUTH_EXEMPT) — v. tests/test_portal_ferramentas.py
            ("POST", "/auth/session-cookie"),
            ("GET", ROTA_FERRAMENTAS), ("POST", ROTA_FERRAMENTAS),
            ("PUT", ROTA_FERRAMENTAS), ("DELETE", ROTA_FERRAMENTAS),
            # Rádio Nicky (Etapa D, 27/10): gate é o token no path,
            # conferido no handler (radio_webhook) — v. RADIO_TOKEN.
            ("POST", "/radio/webhook/{token}"),
            # WhatsApp Cloud API (Meta, 21/11): a Meta autentica por
            # assinatura e hub.verify_token (gate no handler).
            ("GET", "/webhook/meta"), ("POST", "/webhook/meta"),
            # Sondas públicas (ordem do dono, 21/11).
            ("GET", "/api/ping"),
            ("GET", "/api/public/inventario"),
        }


# ===========================================================================
# Endpoints públicos (sem API Key)
# ===========================================================================

class TestAPIPublicEndpoints:
    """/, /health, /profiles, /presence/today, HTML e /metrics."""

    def test_api_ping_sem_credencial(self, serve, tmp_path: Path) -> None:
        srv = serve(make_orch(tmp_path))
        status, body, _ = _request(srv.bound_port, "GET", "/api/ping")
        data = _json_response((status, body, _))
        assert status == 200
        assert data == {"status": "ok", "sistema": "Omega Drakon",
                        "versao": "1.0"}

    def test_api_public_inventario_so_campos_publicos(
        self, serve, tmp_path: Path, monkeypatch,
    ) -> None:
        class _Falso:
            def publico(self):
                return {"total": 1, "itens": [{
                    "nome": "Bateria LiFePO4", "local": "Energia — Fase 1",
                    "categoria": "Bateria", "quantidade": 1,
                }]}

        monkeypatch.setattr("integrations.homebox.client_padrao",
                            lambda *a, **k: _Falso())
        srv = serve(make_orch(tmp_path))
        status, body, _ = _request(srv.bound_port, "GET",
                                   "/api/public/inventario")
        data = _json_response((status, body, _))
        assert status == 200
        assert data["ok"] is True and data["total"] == 1
        assert set(data["itens"][0]) == {"nome", "local", "categoria",
                                         "quantidade"}

    def test_api_public_inventario_503_com_homebox_fora(
        self, serve, tmp_path: Path, monkeypatch,
    ) -> None:
        from integrations.homebox import HomeboxError

        class _Fora:
            def publico(self):
                raise HomeboxError("homebox_indisponivel", "fora do ar")

        monkeypatch.setattr("integrations.homebox.client_padrao",
                            lambda *a, **k: _Fora())
        srv = serve(make_orch(tmp_path))
        status, body, _ = _request(srv.bound_port, "GET",
                                   "/api/public/inventario")
        data = _json_response((status, body, _))
        assert status == 503
        assert data["error"] == "homebox_indisponivel"

    def test_info(self, serve, tmp_path: Path) -> None:
        srv = serve(make_orch(tmp_path))
        status, body, _ = _request(srv.bound_port, "GET", "/")
        data = _json_response((status, body, _))
        assert status == 200
        assert data["name"] == "Omega Drakon REST API"
        assert data["endpoints"] == len(ROUTES)
        assert data["orchestrator"] is True

    def test_health_up_with_orchestrator(self, serve, tmp_path: Path) -> None:
        srv = serve(make_orch(tmp_path))
        status, body, _ = _request(srv.bound_port, "GET", "/health")
        data = _json_response((status, body, _))
        assert status == 200 and data["ok"] is True
        assert data["status"] == "up"
        assert data["llms"] == ["echo"]

    def test_health_traz_o_bloco_os_updater(self, serve, monkeypatch) -> None:
        """26/11: o /health emite os números do atualizador de SO (painel/app).

        A sondagem real (`apt list`) é substituída — o teste prova o CONTRATO
        do bloco, não a contagem da máquina.
        """
        from core import os_updater

        monkeypatch.setattr(
            os_updater,
            "resumo_health",
            lambda *a, **k: {
                "precisa_reboot": True,
                "pendente_reboot": False,
                "upgradable": 67,
                "firmware_upgrades": 51,
                "falhas_consecutivas": 1,
                "sucessos_consecutivos": 0,
                "ultima_execucao": 1794273354.0,
                "kernel": "6.8.0-147-generic",
            },
        )
        srv = serve(None)
        status, body, _ = _request(srv.bound_port, "GET", "/health")
        data = _json_response((status, body, _))
        so = data["os_updater"]
        assert status == 200 and so["ok"] is True
        assert so["upgradable"] == 67 and so["firmware_upgrades"] == 51
        assert so["precisa_reboot"] is True
        assert so["falhas_consecutivas"] == 1
        assert so["kernel"] == "6.8.0-147-generic"

    def test_health_degraded_without_orchestrator(self, serve) -> None:
        srv = serve(None)
        status, body, _ = _request(srv.bound_port, "GET", "/health")
        data = _json_response((status, body, _))
        assert data["ok"] is False and data["status"] == "degraded"
        assert data["llms"] == []

    def test_profiles_list(self, serve, tmp_path: Path) -> None:
        srv = serve(make_orch(tmp_path))
        status, body, _ = _request(srv.bound_port, "GET", "/profiles")
        data = _json_response((status, body, _))
        names = {p["name"] for p in data["profiles"]}
        assert status == 200 and len(names) == 8
        assert "auto" in names and "guardian" in names and "nyx" in names
        assert "nexus" in names
        guardian = next(p for p in data["profiles"] if p["name"] == "guardian")
        assert guardian["default"] is True

    def test_profile_detail_valid_and_unknown(self, serve, tmp_path: Path) -> None:
        srv = serve(make_orch(tmp_path))
        port = srv.bound_port
        status, body, _ = _request(port, "GET", "/profiles/regulus")
        data = _json_response((status, body, _))
        assert data["available"] is True and data["default"] is False
        status, body, _ = _request(port, "GET", "/profiles/nao_existe")
        data = _json_response((status, body, _))
        assert status == 200 and data["available"] is False

    def test_presence_today_placeholder(self, serve, tmp_path: Path) -> None:
        srv = serve(make_orch(tmp_path))
        status, body, _ = _request(srv.bound_port, "GET", "/presence/today")
        data = _json_response((status, body, _))
        assert data["ok"] is False and "6.2" in data["message"]

    def test_dashboard_and_chat_html(self, serve, tmp_path: Path) -> None:
        srv = serve(make_orch(tmp_path))
        port = srv.bound_port
        status, body, headers = _request(port, "GET", "/dashboard")
        assert status == 200
        assert headers.get("Content-Type", "").startswith("text/html")
        # 2026-09-26: o /dashboard é o PAINEL DO USUÁRIO (uso, histórico e
        # conta) — não é mais o shell morto com link para /dashboard/stats.
        assert b"Meu painel" in body
        assert b"/history/me/stats" in body
        assert b"/account/password" in body and b"/account/api-key" in body
        assert b"btn-limpar" in body and b"/history/me" in body
        assert headers.get("Cache-Control", "") == "no-store"
        # /admin: shell do painel do dono (dados só nos handlers /admin/users*)
        status, admin_body, admin_headers = _request(port, "GET", "/admin")
        assert status == 200
        assert admin_headers.get("Cache-Control", "") == "no-store"
        assert b"/admin/users" in admin_body
        assert b"/supervision" in admin_body and b"/dashboard/stats" in admin_body
        assert b"resetPass" in admin_body and b"delUser" in admin_body
        status, body, headers = _request(port, "GET", "/chat")
        assert status == 200
        # 2026-09-25: página EVOLUI com o servidor — sem no-store o navegador
        # roda JS velho do cache (histórico "não atualiza" na troca de conta).
        assert headers.get("Cache-Control", "") == "no-store"
        assert b"localStorage" in body  # token salvo no navegador
        # Sessão tem SAÍDA: menu da conta (clique no nome) com Limpar e Sair.
        assert b"btn-logout" in body
        assert b"/auth/logout" in body
        assert b"btn-limpar" in body
        assert "Opções da conta".encode() in body or b"user-dropdown" in body
        # O frame auth do WebSocket leva o token da sessão (sem ele o servidor
        # nega com 4001 e o streaming nunca conecta para quem logou).
        assert b'type: "auth", token: token' in body
        # Histórico carrega ao abrir e avisa quando não carrega.
        assert b"loadHistory" in body and b"hist-note" in body
        # Layout fixo (2026-09-23): header e composer nunca saem da tela —
        # o #chat ocupa o resto com min-height 0 e o scroll fica na lista.
        assert b"min-height: 0" in body
        # Nome do usuário logado visível no cabeçalho.
        assert b"user-badge" in body and b"setUserBadge" in body
        # Histórico agrupado: separador por dia (Hoje/Ontem/data) e hora
        # discreta dentro da bolha (.hist-time).
        assert b"day-sep" in body and b"dayLabel" in body
        assert b"hist-time" in body and b"addHistoryBubble" in body
        # 2026-09-25: histórico e badge pela identidade do SERVIDOR (/history/me
        # + user_id da resposta) e filtro de perfil por sessão (reset no login).
        assert b'/history/me?limit=50' in body
        assert b"resetProfileFilter" in body
        # Abre rolado até a mensagem mais recente (scroll único pós-pintura).
        assert b"scrollToLatest" in body and b"noScroll" in body
        # Paginação infinita: pill no topo + cursor + gatilho por scroll.
        assert b"hist-top" in body and b"loadOlder" in body
        assert b"histOldestId" in body and b"has_more" in body
        # Link para o painel do usuário (2026-09-26).
        assert b'href="/dashboard"' in body
        # Voz (v1.17.3): microfone no composer + resposta por voz opcional.
        assert b'id="mic"' in body and b"toggleMic" in body
        assert b'MediaRecorder' in body and b'"/transcribe"' in body
        assert b'id="speaker"' in body and b'"/tts"' in body
        assert b"speakOn" in body and b"localStorage" in body
        # Guarda de regressão (2026-09-23): o <script> da página tem que ser JS
        # VÁLIDO — um erro de sintaxe (ex.: quebra de linha dentro de string)
        # mata TODOS os handlers e o site não entra nem no anônimo.
        import re as _re
        import shutil as _shutil
        import subprocess as _subprocess
        import tempfile as _tempfile
        script = _re.search(r"<script>(.*)</script>", body.decode(), _re.S).group(1)
        node = _shutil.which("node")
        if node:  # node é opcional no ambiente de teste
            with _tempfile.NamedTemporaryFile(suffix=".js", mode="wb") as _tmp:
                _tmp.write(script.encode())
                _tmp.flush()
                check = _subprocess.run(
                    [node, "--check", _tmp.name], capture_output=True,
                )
            assert check.returncode == 0, check.stderr.decode()[:400]

    def test_chat_carrega_inter_e_usa_so_a_paleta_oficial(self, serve, tmp_path: Path) -> None:
        """16/12/2026 (ordem do dono, paginas do menu): o /chat declara a fonte
        Inter mas nao carregava (mesmo defeito do legado na fase 4) e tinha
        cores fora do manual (--user-bg #1a3a7a, #000 e #fff). Agora carrega a
        Inter e as cores sao da paleta oficial (Azul Eletrico na bolha do
        usuario, Preto Profundo no texto sobre o azul, Branco Tecnico no btn)."""
        import re as _re
        srv = serve(make_orch(tmp_path))
        status, body, _h = _request(srv.bound_port, "GET", "/chat")
        assert status == 200
        # 16/12 (dono: fontes no servidor, site offline): TODAS as fontes
        # são auto-hospedadas no od.css (/site/fonts/) — o /chat não
        # carrega mais nada do Google Fonts.
        assert b"fonts.googleapis.com" not in body
        assert b"fonts.gstatic.com" not in body
        assert b"--user-bg: var(--accent)" in body
        _s, css, _h = _request(srv.bound_port, "GET", "/site/od.css")
        assert _s == 200
        assert b"font-family: 'Inter'" in css
        assert b"/site/fonts/inter/inter-latin.woff2" in css
        for arq in ("inter-latin.woff2", "inter-latin-ext.woff2"):
            _s, fonte, _h = _request(
                srv.bound_port, "GET", "/site/fonts/inter/" + arq)
            assert _s == 200 and fonte[:4] == b"wOF2", arq
        # Orbitron/Montserrat também vivem no servidor (fontes do site)
        assert b"font-family: 'Montserrat'" in css
        assert b"/site/fonts/montserrat/montserrat-latin.woff2" in css
        assert b"font-family: 'Orbitron'" in css
        assert b"/site/fonts/orbitron/orbitron-latin.woff2" in css
        # Só o <style> PRÓPRIO do /chat: o _com_tema injeta depois o CSS
        # compartilhado do formato Órion (fora do escopo desta guarda).
        html = body.decode()
        estilo = _re.search(r"<style>(.*?)</style>", html, _re.S).group(1).lower()
        assert "#1a3a7a" not in estilo
        assert not _re.search(r"#fff\b", estilo)
        assert not _re.search(r"#000\b", estilo)

    def test_site_offline_fontes_e_recursos_dentro_do_servidor(self) -> None:
        """16/12 (dono: *"traga todas as fontes externa para dentro. o site
        tambem deve funcionar offline"*): nenhuma página do site nem do
        admin (nem o /chat do server.py) carrega fonte, script, estilo ou
        imagem de fora; Inter, Montserrat e Orbitron vivem em site/fonts/
        e o @font-face aponta para lá."""
        import re as _re
        raiz = Path(__file__).resolve().parents[1]
        paginas = (list((raiz / "site").glob("*.html"))
                   + list((raiz / "site_admin").glob("*.html"))
                   + [raiz / "integrations" / "api" / "server.py"])
        for p in paginas:
            txt = p.read_text(encoding="utf-8")
            assert "fonts.googleapis.com" not in txt, p.name
            assert "fonts.gstatic.com" not in txt, p.name
            externos = _re.findall(
                r'<(?:link|script|img)\b[^>]*\b(?:href|src)\s*=\s*["\']https?://[^"\']+',
                txt, _re.I)
            assert not externos, (p.name, externos[:3])
            assert not _re.search(r'@import\s+url\(\s*["\']?https?://', txt), p.name
        css = (raiz / "site" / "od.css").read_text(encoding="utf-8")
        fontes = {
            "Inter": ["inter-latin.woff2", "inter-latin-ext.woff2"],
            "Montserrat": ["montserrat-latin.woff2",
                           "montserrat-latin-ext.woff2"],
            "Orbitron": ["orbitron-latin.woff2"],
        }
        for fam, arqs in fontes.items():
            assert f"font-family: '{fam}'" in css, fam
            for a in arqs:
                assert f"/site/fonts/{fam.lower()}/{a}" in css, a
                assert (raiz / "site" / "fonts" / fam.lower() / a).is_file(), a

    def test_chat_e_pagina_normal_com_o_mesmo_menu_do_site(self, serve, tmp_path: Path) -> None:
        """16/12/2026 (ordem do dono: *\"o chat tem um menu diferente. quero o
        mesmo do site, ele é uma pagina normal\"*): o /chat carrega o frame
        canonico das paginas do site — od.css, nav do topo + navPanel (o
        MESMO od-nav.js que monta o menu A-Z e a barra lateral), rodape e o
        botao de voltar ao topo — sem perder o que e do chat."""
        srv = serve(make_orch(tmp_path))
        status, body, _h = _request(srv.bound_port, "GET", "/chat")
        assert status == 200
        texto = body.decode()
        assert 'href="/site/od.css"' in texto
        assert 'src="/site/od-nav.js"' in texto
        assert 'id="navPanel"' in texto
        assert 'class="nav-toggle"' in texto
        assert '<nav>' in texto and 'class="brand"' in texto
        assert '<footer class="site">' in texto
        assert 'id="toTop"' in texto
        assert 'id="chat-app"' in texto
        # A nav do site tem de vir antes do app do chat (frame em volta).
        assert texto.index('id="navPanel"') < texto.index('id="chat-app"')
        assert texto.index('id="chat-app"') < texto.index('<footer class="site">')
        # O que e do chat continua la.
        for marca in ('id="gate"', 'id="messages"', 'id="composer"',
                      'id="btn-logout"', 'id="mic"', 'id="send"'):
            assert marca in texto
        # O FORMATO (admin.js) nao monta uma 2a barra/player quando o menu
        # do site ja esta na pagina (senao o /chat ficava com 2 radios).
        _s, js_bytes, _h = _request(srv.bound_port, "GET", "/site/admin.js")
        assert ('window.odRadio && document.getElementById("navPanel")'
                in js_bytes.decode("utf-8", "replace"))

    def test_painel_pages_js_compiles(self, serve, tmp_path: Path) -> None:
        """Guarda de regressão (2026-09-26) para os painéis novos: o <script>
        de /dashboard e /admin tem de ser JS VÁLIDO — o bug de escape nos
        onclick do /admin só foi pego no AR porque as páginas não tinham a
        guarda que o /chat ganhou em 2026-09-23."""
        import re as _re
        import shutil as _shutil
        import subprocess as _subprocess
        import tempfile as _tempfile
        srv = serve(make_orch(tmp_path))
        node = _shutil.which("node")
        if not node:
            return
        for path in ("/dashboard", "/admin"):
            _status, body, _h = _request(srv.bound_port, "GET", path)
            script = _re.search(
                r"<script>(.*)</script>", body.decode(), _re.S
            ).group(1)
            with _tempfile.NamedTemporaryFile(suffix=".js", mode="wb") as _tmp:
                _tmp.write(script.encode())
                _tmp.flush()
                check = _subprocess.run(
                    [node, "--check", _tmp.name], capture_output=True,
                )
            assert check.returncode == 0, (
                f"{path}: " + check.stderr.decode()[:400]
            )

    def test_painel_admin_no_formato_orion(self, serve, tmp_path: Path) -> None:
        """Formato Órion (17/10 — referência visual escolhida pelo dono):
        o /admin serve o herói de saudação + a faixa de KPIs. O JS do
        formato (e o do tema) vive em site/admin.js desde 23/10 (dívida
        técnica §4) e chega por <script src> injetado ANTES do script
        da página — a guarda de sintaxe continua medindo o bloco próprio
        da página."""
        srv = serve(make_orch(tmp_path))
        status, body, _ = _request(srv.bound_port, "GET", "/admin")
        html = body.decode("utf-8", "replace")
        assert status == 200
        # Herói: marca, versão, pill de estado, saudação, data, relógio
        # e o card do tempo (107ª — ao lado do relógio, nos dois heróis).
        assert 'class="od-hero"' in html
        for elemento in ("odVer", "odOn", "odOla", "odData", "odRelogio",
                         "odTempo", "odTempoDet"):
            assert f'id="{elemento}"' in html, elemento
        # KPIs: quatro cartões (actions, stack, checks, uptime).
        assert 'class="od-kpis"' in html
        for campo in ("kpiAcoes", "kpiStack", "kpiChecks", "kpiUptime"):
            assert f'id="{campo}"' in html, campo
        # Fontes honestas: o herói lê rotas que existem (versão pública e
        # catálogo) — nenhuma fonte paralela inventada. O /app/version
        # vive no FORMATO (site/admin.js); o /actions, no script da página.
        assert '"/actions"' in html
        # O CSS do formato CHEGA na página (regras .od-hero dentro de um
        # <style>) — a v1.39.1 injetou só o JS (marca compartilhada
        # enganou o guarda) e o herói aparecia pelado ("texto comum",
        # reporte do dono em 17/10). Marcas separadas por injeção.
        assert ".od-hero {" in html and ".od-kpis {" in html
        assert "od-formato-orion-css" in html
        # O /admin alimenta o herói pelo loadSystem (sem busca dupla —
        # declara a bandeira; o JS do formato a lê e não repete as buscas).
        assert "odFormatoGerenciado = true" in html
        # JS do painel: UM <script src="/site/admin.js"> ANTES do bloco
        # próprio da página (ordem de execução garantida — script clássico
        # bloqueia); o bloco inline continua sendo só o da página.
        assert html.count('<script src="/site/admin.js"></script>') == 1
        assert html.index('<script src="/site/admin.js"></script>') < html.index("<script>")
        assert html.count("<script>") == 1

    def test_dashboard_no_formato_orion_para_todos(
            self, serve, tmp_path: Path) -> None:
        """v1.39.1 (pedido do dono 17/10): o MESMO cabeçalho do /admin no
        painel de TODOS os usuários — CSS/JS vêm da fonte única injetada
        pelo _com_tema (uma fonte, três páginas — o precedente do tema,
        que saiu em 14/12). Só o que é
        público aparece aqui (saúde, versão, relógio, KPIs de sistema);
        as seções administrativas continuam no /admin."""
        srv = serve(make_orch(tmp_path))
        status, body, _ = _request(srv.bound_port, "GET", "/dashboard")
        html = body.decode("utf-8", "replace")
        assert status == 200
        assert 'class="od-hero"' in html and 'class="od-kpis"' in html
        for elemento in ("odVer", "odOn", "odOla", "odData", "odRelogio",
                         "odTempo", "odTempoDet", "odSaude", "kpiAcoes",
                         "kpiStack", "kpiChecks", "kpiUptime"):
            assert f'id="{elemento}"' in html, elemento
        # Fonte única: o formato chega pela injeção (marcas separadas de
        # CSS e JS), não por cópia dentro da página — e o CSS com as
        # REGRAS (.od-hero {) tem de estar lá: a v1.39.1 perdeu o CSS
        # (marca compartilhada enganou o guarda da injeção) e o herói
        # aparecia como texto sem formatação (reporte do dono em 17/10).
        assert "od-formato-orion-css" in html
        assert ".od-hero {" in html and ".od-kpis {" in html
        assert html.count('<script src="/site/admin.js"></script>') == 1
        assert html.count("<script>") == 1
        # O /dashboard busca sozinho (só o /admin declara a bandeira de
        # alimentação — a referência no JS do formato é de todas as páginas).
        assert "odFormatoGerenciado = true" not in html
        # O /admin bebe da MESMA fonte (injeção), sem cópia local.
        _s, corpo_admin, _h = _request(srv.bound_port, "GET", "/admin")
        admin = corpo_admin.decode("utf-8", "replace")
        assert "od-formato-orion-css" in admin and ".od-hero {" in admin
        # O FORMATO é o MESMO arquivo servido para as três páginas
        # (/site/admin.js é público — só UI, sem dado; dívida §4).
        _s, corpo_js, _h = _request(srv.bound_port, "GET", "/site/admin.js")
        js = corpo_js.decode("utf-8", "replace")
        assert '"/app/version"' in js and "od-formato-orion-js" in js
        # O /chat não ganha cabeçalho: sem #odOla o JS sai cedo e o
        # markup não existe lá (CSS/JS injetados ali são inócuos).
        _s, corpo_chat, _h = _request(srv.bound_port, "GET", "/chat")
        assert 'class="od-hero"' not in corpo_chat.decode("utf-8", "replace")

    def test_admin_dividido_em_paginas_por_secao(
            self, serve, tmp_path: Path) -> None:
        """30/12/2026 (ordem do dono: *"quero a pagina admin. divida as
        secoes em paginas"*): /admin é o ÍNDICE (herói + KPIs + menu das
        seções, nenhuma seção visível) e cada seção ganha /admin/secao/<slug>,
        onde SÓ ela aparece. As <section> continuam no DOM com `hidden`
        nas demais — o JS único do /admin liga os ids de todas
        (getElementById sem guarda) e não pode quebrar. Slug desconhecido
        → 404 com link de volta.
        31/12/2026 (135ª): 17 seções — a antiga "Rádio — acervo e cantores"
        saiu do /admin e foi mesclada em /radio-curadoria (o slug antigo
        `radio` redireciona para lá)."""
        from integrations.api.server import _ADMIN_SECOES

        srv = serve(make_orch(tmp_path))
        n = len(_ADMIN_SECOES)
        assert n == 17
        assert "radio" not in {slug for slug, _r, _c in _ADMIN_SECOES}

        status, body, headers = _request(srv.bound_port, "GET", "/admin")
        assert status == 200
        assert headers.get("Cache-Control", "") == "no-store"
        indice = body.decode("utf-8", "replace")
        assert 'class="adm-menu"' in indice
        assert indice.count("<section hidden") == n
        assert indice.count("<section") == n
        assert '<a href="/admin" class="ativo">Índice</a>' in indice
        for slug, _rotulo, _chave in _ADMIN_SECOES:
            assert f'href="/admin/secao/{slug}"' in indice, slug

        for slug, rotulo, chave in _ADMIN_SECOES:
            s, b, _h = _request(
                srv.bound_port, "GET", f"/admin/secao/{slug}")
            assert s == 200, slug
            html = b.decode("utf-8", "replace")
            assert f"<title>OmegaDrakon — Admin · {rotulo}</title>" in html, slug
            assert html.count("<section") == n, slug
            assert html.count("<section hidden") == n - 1, slug
            assert (f'<a href="/admin/secao/{slug}" class="ativo">{rotulo}</a>'
                    in html), slug
            assert chave in html, slug
            # o JS único segue ligado às seções (ids de todas no DOM)
            assert 'id="btn-refresh"' in html, slug

        s, b, _h = _request(srv.bound_port, "GET", "/admin/secao/nao-existe")
        assert s == 404
        assert b"/admin" in b

        # 31/12/2026: link/favorito antigo do slug `radio` cai na página
        # nova (302), sem 404.
        import urllib.error
        import urllib.request

        class _SemRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *args, **kwargs):  # noqa: ANN002, ANN003
                return None

        opener = urllib.request.build_opener(_SemRedirect)
        try:
            opener.open(f"http://127.0.0.1:{srv.bound_port}/admin/secao/radio",
                        timeout=10)
            raise AssertionError("/admin/secao/radio deveria redirecionar")
        except urllib.error.HTTPError as exc:
            assert exc.code == 302
            assert exc.headers.get("Location") == "/radio-curadoria"

    def test_canal_desenvolvimento_sem_scroll_horizontal(self) -> None:
        """30/12/2026 (134ª, dono: "canal de desenvolvimento esta muito
        comprido, saindo da tela, nao gosto de scroll horizontal"): o
        <main> do admin trava a trilha do grid em minmax(0, 1fr) — sem
        isso o min-content de um <pre> com linha longa (sess-info/sess-log)
        alargava a página até ~3800px — e os <pre> quebram a linha em vez
        de rolar de lado."""
        from integrations.api.server import _ADMIN_PAGE_HTML
        html = _ADMIN_PAGE_HTML
        assert ("display: grid; grid-template-columns: minmax(0, 1fr); "
                "gap: 18px" in html)
        assert "white-space: pre-wrap; overflow-wrap: anywhere;" in html

    def test_card_tempo_no_hero_e_health_autenticada(
            self, serve, tmp_path: Path, monkeypatch) -> None:
        """25/12/2026 (107ª, pedido do dono): card "Tempo" AO LADO do
        relógio nos DOIS heróis, com clima REAL do HA lido pelo
        /dashboard/stats (a MESMA fonte da action ha_weather do chat —
        sem API externa; sem HA, degrada com ok=False e o card fica
        honesto). A auditoria de cores do mesmo dia achou a pílula
        DEGRADADO falsa do /dashboard: o /health exige credencial e o
        atualizar() buscava SEM — agora manda a Bearer da sessão (o /admin
        já fazia). Também fecha os 2 achados da auditoria: a marca do menu
        ganhou regra de cor (sem ela, o <a> caía no azul de link do
        navegador #9e9eff, fora da paleta) e o ícone dos KPI saiu de
        #fff (fora do manual) para a variável do tema."""
        import re as _re
        srv = serve(make_orch(tmp_path))
        # 1) Card presente nos dois heróis, ENTRE o relógio e a saúde.
        for rota in ("/dashboard", "/admin"):
            status, body, _h = _request(srv.bound_port, "GET", rota)
            html = body.decode("utf-8", "replace")
            assert status == 200 and 'id="odTempo"' in html, rota
            assert (html.index('id="odRelogio"')
                    < html.index('id="odTempo"')
                    < html.index('id="odSaude"')), rota
        # 2) JS: /health autenticado + pintar() preenche o card.
        _, js, _h = _request(srv.bound_port, "GET", "/site/admin.js")
        fonte = js.decode("utf-8", "replace")
        assert 'buscarJson("/health", true)' in fonte
        assert 'getElementById("odTempo")' in fonte
        # 3) Marca do menu com regra de cor nos DOIS lados (od.css do
        #    site + espelho do painel) e ícone dos KPI sem #fff.
        _, odcss, _h = _request(srv.bound_port, "GET", "/site/od.css")
        css_site = odcss.decode("utf-8", "replace")
        marca_site = _re.search(r"\.od-lateral-marca \{[^}]*\}", css_site)
        assert marca_site and "color:" in marca_site.group(0)
        # 27/12: a marca da barra (simbolo_minimo.png, 192×192) precisa do
        # tamanho nos DOIS lados — sem ele, nas páginas admin que usam o
        # od.css (Curadoria, Marketplace, Legado) a imagem ficava enorme.
        assert ".od-lateral-marca img { width: 30px; height: 30px; }" in css_site
        _, pagina, _h = _request(srv.bound_port, "GET", "/dashboard")
        html = pagina.decode("utf-8", "replace")
        marca_painel = _re.search(r"\.od-lateral-marca \{[^}]*\}", html)
        assert marca_painel and "color:" in marca_painel.group(0)
        assert ".od-lateral-marca img { width: 30px; height: 30px; }" in html
        assert not _re.search(r"\.od-kpi-ico \{[^}]*#fff\b", html)
        # 4) stats.clima SEM HA: degrada honesto (ok=False), nunca quebra.
        import tools.actions.actions as _acoes
        monkeypatch.setattr(_acoes, "ha_weather", lambda: {
            "ok": False, "tool": "ha_weather",
            "error": "Home Assistant não configurado ou inacessível"})
        status, body, _h = _request(srv.bound_port, "GET", "/dashboard/stats")
        data = _json_response((status, body, _h))
        assert data["clima"]["ok"] is False
        # 5) COM HA (mock da MESMA action): campos prontos pro card,
        #    condição traduzida para o pt-BR do painel.
        monkeypatch.setattr(_acoes, "ha_weather", lambda: {
            "ok": True, "entity": "weather.forecast_casa",
            "condition": "rainy", "temperature": 33.8,
            "temperature_unit": "°C", "humidity": 56, "wind_speed": 12.0})
        srv2 = serve(make_orch(tmp_path))
        status, body, _h = _request(srv2.bound_port, "GET", "/dashboard/stats")
        clima = _json_response((status, body, _h))["clima"]
        assert clima["ok"] is True and clima["temp"] == 33.8
        assert clima["condicao_pt"] == "Chuva" and clima["umidade"] == 56
        assert clima["unidade"] == "°C"

    def test_metrics_text(self, serve, tmp_path: Path) -> None:
        srv = serve(make_orch(tmp_path))
        port = srv.bound_port
        status, body, headers = _request(port, "GET", "/metrics")
        text = body.decode()
        assert status == 200
        assert headers.get("Content-Type", "").startswith("text/plain")
        assert "od_uptime_seconds" in text
        assert "od_processed_total 0" in text
        assert "od_api_requests_total 1" in text
        # Processar mensagem incrementa o contador de LLM
        _request(
            port, "POST", "/message",
            body={"user_id": "alex", "text": "pergunta única"},
        )
        _, body2, _ = _request(port, "GET", "/metrics")
        assert "od_processed_total 1" in body2.decode()


# ===========================================================================
# Site estático (landing + APK) em /site*
# ===========================================================================

class TestTemaFixoEscuro:
    """TEMA FIXO ESCURO (2026-12-12): o site usa APENAS a identidade canônica
    escura (Preto Profundo #0A0A0A + Azul Elétrico #0088FF). Temas nunca
    funcionaram bem; removidos @media prefers-color-scheme, data-theme,
    botão de tema e ciclo system/claro/escuro. O CSS e JS são determinísticos.
    """

    @staticmethod
    def _raiz() -> Path:
        return Path(__file__).resolve().parents[1]

    def test_site_nao_tem_paleta_clara_nem_botao_tema(self) -> None:
        raiz = self._raiz()
        css = (raiz / "site" / "od.css").read_text(encoding="utf-8")
        js = (raiz / "site" / "od-nav.js").read_text(encoding="utf-8")
        # NÃO há tema claro
        assert "@media (prefers-color-scheme: light)" not in css
        assert ':root[data-theme="light"]' not in css
        assert "--bg: #F5F7FA" not in css
        assert ".nav-tema" not in css
        # NÃO há botão de tema injetado pelo JS
        assert "odTema" not in js
        assert "od_theme" not in js
        assert "/profile/preferences" not in js
        # /auth/me só está em comentários (documentação), não no código executável
        # CSS tem as cores canônicas do sistema
        assert "--preto: #0A0A0A" in css
        assert "--azul: #0088FF" in css
        assert "--grafite: #2C2C2C" in css
        assert "--branco: #F2F2F2" in css
        assert "--vermelho: #FF0000" in css

    def test_painel_sem_tema_claro_e_com_paleta_oficial(self, serve) -> None:
        """Painel no mesmo regime do site (14/12, ordem do dono com escopo
        "tudo"): as portas claras (`_TEMA_PAINEL_*`, paleta CLARA + #odTema)
        e o botão de tema saíram do server.py e do admin.js — /dashboard,
        /admin e /chat nascem escuros e fixos, com a paleta do sistema
        (conhecimento/cores_sistema.md: Preto Profundo + Azul Elétrico)."""
        raiz = self._raiz()
        servidor = (raiz / "integrations" / "api" / "server.py").read_text(
            encoding="utf-8")
        js = (raiz / "site" / "admin.js").read_text(encoding="utf-8")
        # fonte única: sem porta clara, sem botão, sem ciclo de tema
        assert "prefers-color-scheme" not in servidor
        assert "#F59E0B" not in servidor and "#F4F6FB" not in servidor
        assert "odTema" not in js and "od_theme" not in js
        assert "prefers-color-scheme" not in js
        assert "/profile/preferences" not in js
        # servido: as três páginas sem porta de tema, com a paleta escura
        srv = serve(None, config=APIConfig(port=0, rate_limit_max=0))
        for pagina in ("/dashboard", "/admin", "/chat"):
            status, corpo, _ = _request(srv.bound_port, "GET", pagina)
            html = corpo.decode("utf-8", "replace")
            assert status == 200, pagina
            assert "prefers-color-scheme" not in html, pagina
            assert "data-theme" not in html, pagina
            assert "odTema" not in html, pagina
            assert "--accent: #0088FF" in html, pagina
            assert "--bg: #0A0A0A" in html, pagina
            assert "color-scheme: dark" in html, pagina

    def test_paginas_nao_usam_variavel_css_inexistente(self) -> None:
        """16/12 (site inteiro): toda var(--x) usada em site/*.html precisa
        existir no od.css ou no <style> da propria pagina — o marketplace
        usava --accent/--ok/--err e o protomaps --card/--text, todos fora do
        od.css (cor caia no padrao do navegador)."""
        import re
        raiz = self._raiz()
        css = (raiz / "site" / "od.css").read_text(encoding="utf-8")
        definidas = set(re.findall(r"(--[a-z0-9-]+)\s*:", css))
        paginas = sorted((raiz / "site").glob("*.html")) + \
            sorted((raiz / "site_admin").glob("*.html"))
        for pagina in paginas:
            html = pagina.read_text(encoding="utf-8")
            definidas_pagina = set(re.findall(r"(--[a-z0-9-]+)\s*:", html))
            usadas = set(re.findall(r"var\((--[a-z0-9-]+)", html))
            falta = sorted(usadas - definidas - definidas_pagina)
            assert not falta, (pagina.name, falta)

    def test_verificacao_sem_style_inline_e_estilo_no_od_css(self) -> None:
        """18/12 (47a parte): a pagina da Verificacao virou fonte unica —
        todo o estilo especifico vive no bloco .verificacao do od.css e a
        pagina nao tem mais nenhum style= inline (os 9 viraram classe
        .oculto/.posse e o JS alterna classList, nao display)."""
        raiz = self._raiz()
        html = (raiz / "site" / "verificacao.html").read_text(encoding="utf-8")
        css = (raiz / "site" / "od.css").read_text(encoding="utf-8")
        assert 'style="' not in html, "style= inline voltou para a pagina"
        assert "style.display" not in html, "JS voltou a mexer em display"
        assert '<body class="verificacao">' in html
        # escopo no od.css (selo/card/campo sao nomes genericos — so aqui)
        for seletor in (".verificacao .busca", ".verificacao .selo",
                        ".verificacao .oculto", ".verificacao .sala",
                        ".verificacao .posse"):
            assert seletor in css, seletor
        # as regras que as guardas do test_api exigem NO HTML continuam
        assert "main.wrap { padding: 130px 24px 70px; }" in html

    def test_paginas_admin_sem_style_inline(self) -> None:
        """24/12 (105ª parte): a PARTE ADMINISTRATIVA do site entrou no
        mesmo regime da pública (ordem do dono: *"a parte comum ja foi
        feita, falta a parte adminstrativa"*). `marketplace.html` (57)
        e `radio-curadoria.html` (35) viraram classes no od.css (`.mp-*`
        e `.cr-*`, reutilizando `.od-*`); o JS não escreve mais `.style.`
        (alterna `hidden`/`classList` — receita da 47ª e da 52ª); as
        duas `google_*` (10/10) ganharam `.logo` no estilo local.
        Trava para não re-entrar."""
        raiz = self._raiz()
        css = (raiz / "site" / "od.css").read_text(encoding="utf-8")
        paginas = sorted((raiz / "site_admin").glob("*.html"))
        assert len(paginas) >= 5, [p.name for p in paginas]
        for pagina in paginas:
            html = pagina.read_text(encoding="utf-8")
            assert 'style="' not in html, (
                pagina.name, "style= inline voltou para a página admin")
            assert ".style." not in html, (
                pagina.name, "JS voltou a escrever .style. — use o "
                "atributo hidden/classList ou classe no od.css")
        # o corpo de estilo das duas de conteúdo vive no od.css
        for seletor in (".mp-modal", ".mp-card-rodape", ".mp-toast",
                        ".cr-linha5", ".cr-quarentena", ".cr-input"):
            assert seletor in css, seletor

    def test_ecossistema_gerador_sincronizado_com_o_disco(self) -> None:
        """18/12 (fase 5): as 5 ecossistema-* são GERADAS por
        tools/gerar_ecossistema.py — disco == gerador, byte a byte. A 40ª
        tirou os links do Google Fonts das páginas e não do gerador:
        sem esta guarda, regenerar reintroduzia fonte externa e quebrava
        o site offline."""
        from tools.gerar_ecossistema import PAGINAS, montar, SITE
        for pagina in PAGINAS:
            disco = (SITE / pagina[0]).read_text(encoding="utf-8")
            assert disco == montar(pagina), (
                f"{pagina[0]}: disco ≠ gerador — rode "
                "`.venv/bin/python tools/gerar_ecossistema.py` e confira "
                "o diff antes de commitar")

    def test_ecossistema_frentes_se_interlinkam(self) -> None:
        """18/12 (fase 5, opção B do dono): as 5 frentes se linkam entre
        si — antes tinham 0 links para as irmãs (só a home conectava o
        conjunto) e o card 'Ver o ecossistema' da marca-mãe era um span
        morto, com cara de botão e sem navegação."""
        from tools.gerar_ecossistema import PAGINAS, SITE
        irmas = [p[0] for p in PAGINAS]
        assert len(irmas) == 5, irmas
        for arquivo in irmas:
            html = (SITE / arquivo).read_text(encoding="utf-8")
            for alvo in irmas:
                if alvo == arquivo:
                    continue
                assert f"/site/{alvo}" in html, (arquivo, alvo)
        # o <nav> da seção casa com o seletor global `nav { position:
        # fixed; z-index: 100 }` da barra do site — sem o reset na
        # classe, os chips pintam no topo da página (defeito visto na
        # prova visual de 18/12).
        import re
        css = (SITE / "od.css").read_text(encoding="utf-8")
        assert re.search(r"\.frentes-nav \{[^}]*position: static", css), (
            "od.css: .frentes-nav sem `position: static` — os chips "
            "herdam o nav fixo da barra")

    def test_ecossistema_systems_com_os_fatos_da_home(self) -> None:
        """18/12 (fase 5): a home linka "Conhecer o Systems por inteiro →",
        mas a página "por inteiro" estava atrás da home em 5 detalhes que só
        ela tinha — intro sem "plataforma de IA", card sem 132 Actions, sem
        /dashboard e /admin, sem o nome odrunner e stack sem Funnel + SSH e
        systemd --user. A trava de frases proíbe copiar a home literalmente,
        então os fatos entram redigidos com palavras próprias; esta guarda
        segura os 6 marcadores na página."""
        from tools.gerar_ecossistema import SITE
        html = (SITE / "ecossistema-systems.html").read_text(encoding="utf-8")
        for fato in ("uma plataforma de IA pessoal", "<h3>132 Actions</h3>",
                     "painéis /dashboard e /admin",
                     "usuário dedicado odrunner",
                     "Tailscale (Funnel + SSH)", "systemd --user"):
            assert fato in html, (
                f"ecossistema-systems.html: fato medido sumiu {fato!r} — "
                "o corpo vive em tools/gerar_ecossistema.py, não na página")

    def test_ecossistema_fab_com_os_detalhes_da_home(self) -> None:
        """18/12 (fase 5, 50ª): a FAB estava completa nos processos, mas a
        home fechava o enunciado com "termina gravado com selo OD" (a
        página cortava no "gravado —" e o selo só aparecia no card do
        laser) e o card Laser falava em "ID canônico" sem dizer qual — o
        formato OD-[CATEGORIA]-[ANO]-[SEQ] só existia na marca-mãe e na
        home. Cópia literal da home derrubaria a guarda de frases: os dois
        entram com artigo/redação própria ("com o selo OD", inciso "—
        formato ... —")."""
        from tools.gerar_ecossistema import SITE
        html = (SITE / "ecossistema-fab.html").read_text(encoding="utf-8")
        for fato in ("termina gravado com o selo OD",
                     "formato OD-[CATEGORIA]-[ANO]-[SEQ]"):
            assert fato in html, (
                f"ecossistema-fab.html: detalhe medido sumiu {fato!r} — "
                "o corpo vive em tools/gerar_ecossistema.py, não na página")

    def test_ecossistema_nicoly_primeiro_ciclo_com_id(self) -> None:
        """18/12 (fase 5, 51ª): a home etiqueta o primeiro ciclo com
        `Em criação · NV-SJ-2026-0001` (mesmo ID que a verificação usa
        de exemplo), mas o card Abissal da página da frente dizia só
        "Primeiro ciclo. Em criação." — a frente que explica a coleção
        não mostrava o ID. A frase da home que contém o ID nasce colada
        ao card vizinho (o `→` não fecha sentença), então o espelho na
        tag não derruba a guarda de frases."""
        from tools.gerar_ecossistema import SITE
        html = (SITE / "ecossistema-nicoly-valentina.html").read_text(
            encoding="utf-8")
        assert "Em criação · NV-SJ-2026-0001" in html, (
            "ecossistema-nicoly-valentina.html: card Abissal sem o ID do "
            "primeiro ciclo (a home e a verificação usam NV-SJ-2026-0001) — "
            "o corpo vive em tools/gerar_ecossistema.py, não na página")

    def test_ecossistema_living_systems_conceitos_e_estado(self) -> None:
        """19/12 (fase 5): Living Systems tem 3 conceitos no Escopo e
        o estado "Conceitual · sem protótipo" — a home menciona a
        interdependência com a FAB mas a página é a fonte autoritativa.
        A guarda evita que o gerador perca os 3 conceitos ou o tag de estado."""
        from tools.gerar_ecossistema import SITE
        html = (SITE / "ecossistema-living-systems.html").read_text(
            encoding="utf-8")
        for fato in ("Ecossistemas Fechados", "Monitoramento Contínuo",
                     "Dioramas &amp; Paludários",
                     "Conceitual · sem protótipo",
                     "a FAB estiver operacional"):
            assert fato in html, (
                f"ecossistema-living-systems.html: fato medido sumiu {fato!r} — "
                "o corpo vive em tools/gerar_ecossistema.py, não na página")

    def test_cores_principais_e_complementares_no_od_css(self) -> None:
        """16/12, ordem do dono: "use todas as cores, as principais e as
        complementares" + "atualiza as cores do site inteiro". As 5 canonicas
        e as 6 secundarias (conhecimento/cores_sistema.md) ficam no :root e o
        card canonico (.card) usa Azul Eletrico + Branco Tecnico."""
        raiz = self._raiz()
        css = (raiz / "site" / "od.css").read_text(encoding="utf-8")
        for var in ("--preto: #0A0A0A", "--azul: #0088FF",
                    "--grafite: #2C2C2C", "--branco: #F2F2F2",
                    "--vermelho: #FF0000", "--laranja: #FF6B00",
                    "--verde: #00D47E", "--ambar: #FFB800",
                    "--roxo: #8B5CF6", "--ciano: #06B6D4",
                    "--magenta: #EC4899"):
            assert var in css, var
        bloco = css[css.index(".card {"):css.index(".card:hover")]
        assert "inset 0 2px 0 var(--azul)" in bloco
        assert "rgba(0,136,255,.40)" in bloco
        inicio = css.index("do Marketplace")
        trecho = css[inicio:inicio + 6000]
        for var in ("--laranja", "--sucesso", "--aviso", "--roxo",
                    "--ciano", "--magenta"):
            # 30/12: em 27/12 (a43b7d3) o .mp-cat da categoria IA passou de
            # var(--roxo) para var(--roxo-hover) (contraste 3,81:1 -> 5,93:1,
            # AA) — a guarda antiga só aceitava o nome exato e quebrou sem
            # ser defeito de cor. Aceita a FAMÍLIA da variável
            # (var(--roxo), var(--roxo-hover), var(--roxo-soft)).
            assert f"var({var}" in trecho, var

    def test_as_paginas_do_site_carregam_css_e_js(self) -> None:
        """Todas as páginas do site carregam od.css e od-nav.js."""
        site = self._raiz() / "site"
        paginas = sorted(site.glob("*.html"))
        assert len(paginas) >= 11
        for pagina in paginas:
            html = pagina.read_text(encoding="utf-8")
            assert "od.css" in html, pagina.name
            assert "od-nav.js" in html, pagina.name

    def test_js_do_site_compila(self) -> None:
        import shutil as _shutil
        import subprocess as _subprocess

        node = _shutil.which("node")
        if not node:  # node é opcional no ambiente de teste
            return
        check = _subprocess.run(
            [node, "--check", str(self._raiz() / "site" / "od-nav.js")],
            capture_output=True,
        )
        assert check.returncode == 0, check.stderr.decode()[:400]


class TestMenuLateralOrion:
    """Menu lateral (20/10, ordem do dono "site + painel"): a barra
    colapsável que a análise da v1.39.0 listou no formato Órion (herói,
    KPIs, mini-painéis vivos e **barra lateral colapsável**) e que só o
    site ficou sem receber — a entrega de 17/10 ao site foi chip vivo +
    números reais, e o menu continuou o ⋮ no topo.

    No SITE ela é injetada pelo od-nav.js a partir dos MESMOS links do
    painel ⋮ (clonagem — o HTML do menu segue existindo num lugar só, a
    divergência entre páginas já aconteceu); no PAINEL, pelo site/admin.js
    (seção od-formato-orion, a fonte única que o _com_tema liga na página).
    Telas estreitas ficam com o que existia; largura e estado recolhido
    vivem em classes da raiz, então claro e escuro usam a mesma folha.
    """

    @staticmethod
    def _raiz() -> Path:
        return Path(__file__).resolve().parents[1]

    def test_site_menu_lateral_injetado_pelo_od_nav(self) -> None:
        raiz = self._raiz()
        css = (raiz / "site" / "od.css").read_text(encoding="utf-8")
        js = (raiz / "site" / "od-nav.js").read_text(encoding="utf-8")
        # o JS monta a barra a partir do painel ⋮ (fonte única dos links:
        # marca e itens são CLONADOS, não reescritos)
        assert "odLateral" in js and "navPanel" in js
        assert "marca.cloneNode(true)" in js
        assert "itens[i].cloneNode(true)" in js
        # 12/12 (pedido do dono, mesmo turno da ordem): a ORDEM em dois
        # blocos ficou, mas *"o texto pagina principal e outras paginas
        # está pra mais, não precisa"* — NENHUM rótulo de grupo no menu:
        # nem `grupo:` no array, nem span.grupo no JS, nem CSS de rótulo
        # na barra. (`.nav-panel .grupo` no od.css é anterior, de outra
        # superfície — não é o menu do site.)
        assert "grupo:" not in js, "rótulo de grupo voltou ao MENU"
        assert "rotulo.className = 'grupo'" not in js
        assert ".od-lateral-links .grupo" not in css
        assert "od_lateral" in js
        assert "od-com-lateral" in js and "od-lateral-recolhido" in js
        # o CSS estiliza só em tela larga (no celular o ⋮ continua)
        assert ".od-lateral" in css and "@media (min-width: 1024px)" in css
        assert "html.od-com-lateral" in css and "od-lateral-recolhido" in css
        # recolhida, a marca sai e os rótulos encolhem (sem ícone inventado)
        assert "html.od-lateral-recolhido .od-lateral .brand" in css
        # O contêiner dos links NUNCA pode ser um <nav>: o od.css tem a
        # regra global `nav { position: fixed; top:0; left:0; right:0 }` e
        # um <nav> aqui viraria uma faixa de ponta a ponta POR CIMA da
        # página — defeito real de 20/10, que só o render mostrou. E o
        # deslocamento do topo é apertado (`body > nav`) pelo mesmo motivo.
        assert "createElement('nav')" not in js
        assert "html.od-com-lateral body > nav" in css

    def test_site_nenhuma_pagina_ganhou_html_de_menu(self) -> None:
        """A barra é INJETADA: as páginas continuam sem o markup novo —
        foi o HTML do menu duplicado em N páginas que divergiu antes."""
        paginas = sorted((self._raiz() / "site").glob("*.html"))
        assert len(paginas) >= 11
        for pagina in paginas:
            html = pagina.read_text(encoding="utf-8")
            assert "odLateral" not in html, pagina.name
            assert "od-lateral" not in html, pagina.name

    def test_painel_menu_lateral_no_formato_orion(
            self, serve, tmp_path: Path) -> None:
        srv = serve(None, config=APIConfig(port=0, rate_limit_max=0))
        # O FORMATO vive em site/admin.js — é dele que saem lateralMontar,
        # lateralAdmin e o item condicional ao papel.
        _s, corpo_js, _h = _request(srv.bound_port, "GET", "/site/admin.js")
        fmt = corpo_js.decode("utf-8", "replace")
        assert "odLateral" in fmt and "od-lateral-btn" in fmt
        assert '"/dashboard"' in fmt and '"/chat"' in fmt
        assert '<div class="od-lateral-links">' in fmt
        assert '<nav class="od-lateral-links">' not in fmt
        assert "lateralAdmin" in fmt
        assert 'papel === "admin"' in fmt
        for pagina in ("/dashboard", "/admin", "/chat"):
            status, corpo, _ = _request(srv.bound_port, "GET", pagina)
            html = corpo.decode("utf-8", "replace")
            assert status == 200, pagina
            # a guarda de sintaxe do painel recorta UM bloco inline
            assert html.count("<script>") == 1, pagina
            assert html.count('<script src="/site/admin.js"></script>') == 1, pagina
            # as páginas que TÊM herói repassam o papel em odFormato.nome
            # (o /chat pergunta sozinho — sem quemAmI)
            if pagina != "/chat":
                assert "nome(data.user.username, role)" in html, pagina
            # a barra é inócua no /chat: sem #odOla o FORMATO sai cedo e
            # o chat mantém o próprio cabeçalho
            if pagina == "/chat":
                continue
            # o container dos links é <div> — um <nav> casaria com regras
            # globais de qualquer folha e viraria faixa por cima da página
            # (defeito real de 20/10, prevenido no JS que a página carrega)

    def test_menu_adm_ordem_e_cores_sem_style_inline(self) -> None:
        """25/12 (106ª parte): ordem do dono — os TRÊS principais no topo
        (Site, Admin, Painel) e o resto em A-Z. A correção do mesmo dia:
        *"quando falei Rádio primeiro era o botão"* — o BOTÃO do player
        (já nasce acima dos links, entre a marca e o menu), não o link da
        ferramenta. Opção A escolhida por ele: rótulo na cor da paleta do
        item + hover no -soft da MESMA cor. O menu nasce em três levas
        (base sempre; admin e ferramentas só com o papel), então a ordem
        canônica vive em MENU_ORDEM e cada item novo entra POSICIONADO
        (data-ordem via lateralInserir), não no fim. Trava: a ordem, o
        mapa de cores (sem magenta — cor destrutiva), as classes no od.css
        E no espelho do painel (_FORMATO_ORION_CSS), e o menu SEM style
        inline."""
        import re
        raiz = self._raiz()
        js = (raiz / "site" / "admin.js").read_text(encoding="utf-8")
        # a ordem canônica, item a item (Site, Admin, Painel no topo)
        m = re.search(r"var MENU_ORDEM = \[(.*?)\];", js, re.S)
        assert m, "MENU_ORDEM sumiu do admin.js"
        ordem = re.findall(r'"([^"]+)"', m.group(1))
        # 30/12 (ordem do dono): nomes padronizados "Português (Ferramenta)"
        # no menu e nas pílulas — ex.: Inventário (HomeBox).
        assert ordem == [
            "Site", "Admin", "Painel", "Caderno (FlatNotes)",
            "Caixa (File Browser)", "Chat", "Cofre (Vaultwarden)",
            "Compras", "Curadoria", "Dados (CyberChef)",
            "Inventário (HomeBox)", "Legado", "Marketplace",
            "Mídia (Jellyfin)", "Rádio (AzuraCast)"], ordem
        # o mapa de cores cobre EXATAMENTE a ordem — e sem magenta
        m2 = re.search(r"var CORES_MENU = \{(.*?)\};", js, re.S)
        assert m2, "CORES_MENU sumiu do admin.js"
        cores = dict(re.findall(r'"([^"]+)":\s*"([^"]+)"', m2.group(1)))
        assert cores == {
            "Rádio (AzuraCast)": "laranja", "Site": "azul",
            "Admin": "vermelho", "Caderno (FlatNotes)": "branco",
            "Caixa (File Browser)": "ciano", "Chat": "azul",
            "Cofre (Vaultwarden)": "verde", "Compras": "verde",
            "Curadoria": "roxo",
            "Dados (CyberChef)": "roxo", "Inventário (HomeBox)": "ciano",
            "Legado": "ambar", "Marketplace": "laranja",
            "Mídia (Jellyfin)": "azul", "Painel": "verde"}, cores
        assert "magenta" not in cores.values()
        # as 13 âncoras continuam no arquivo (reordenar não remove item)
        for href in ("/dashboard", "/chat", "/site", "/homebox",
                     "/radio-curadoria", "/legado", "/marketplace", "/admin",
                     "/f/caderno/", "/f/cyberchef/", "/f/caixa/", "/f/cofre/",
                     "nicky-server.tail1b1f51.ts.net:8446",
                     "nicky-server.tail1b1f51.ts.net:10000"):
            assert href in js, href
        # o menu entra posicionado (lateralInserir/data-ordem) e SEM
        # style inline — topoBotao (fora do trecho) pode usar o seu
        inicio = js.index("function lateralMontar")
        fim = js.index("function topoBotao")
        trecho = js[inicio:fim]
        assert "lateralInserir" in trecho and "data-ordem" in trecho
        assert ".style." not in trecho, "menu adm ganhou style inline"
        # 27/12 (avaliado UM POR VEZ com o dono): só os aprovados (Caderno,
        # Caixa, Cofre, CyberChef, Homebox e Rádio) abrem em outra aba; os
        # demais seguem na mesma aba.
        assert trecho.count('"target", "_blank"') == 1, trecho.count('"target", "_blank"')
        assert trecho.count('"rel", "noopener"') == 1
        assert 'var NOVA_ABA = { "Caderno (FlatNotes)": true, "Caixa (File Browser)": true, "Cofre (Vaultwarden)": true, "Dados (CyberChef)": true, "Inventário (HomeBox)": true, "Mídia (Jellyfin)": true, "Rádio (AzuraCast)": true };' in trecho
        # rótulo colorido: MESMAS classes no od.css e no espelho do painel
        css = (raiz / "site" / "od.css").read_text(encoding="utf-8")
        from integrations.api.server import _FORMATO_ORION_CSS
        for cor in ("laranja", "azul", "vermelho", "branco", "ciano",
                    "verde", "roxo", "ambar"):
            assert f"a.od-cor-{cor}" in css, cor
            assert f"a.od-cor-{cor}" in _FORMATO_ORION_CSS, cor
        assert "--branco-soft" in css   # só o od.css tem :root
        for fonte in (css, _FORMATO_ORION_CSS):
            assert "color: var(--od-cor, inherit)" in fonte
            assert "background: var(--od-cor-suave, transparent)" in fonte

    def test_js_do_site_compila_com_a_barra(self) -> None:
        import shutil as _shutil
        import subprocess as _subprocess

        node = _shutil.which("node")
        if not node:
            return
        check = _subprocess.run(
            [node, "--check", str(self._raiz() / "site" / "od-nav.js")],
            capture_output=True,
        )
        assert check.returncode == 0, check.stderr.decode()[:400]


# DOM de mentira para rodar site/admin.js INTEIRO (seção od-formato-orion
# incluída): é o mesmo formato do harness da barra do site, com o que o
# painel precisa a mais — innerHTML (a barra é montada com string),
# location (a fonte do stream) e <audio> que emite os MESMOS eventos que o
# navegador dá (play/pause). Sem semente o player nasce parado; com a
# semente 'tocando' ele tem que religar sozinho.
_HARNESS_PAINEL = r"""
'use strict';
const fs = require('fs'), vm = require('vm');
const arquivo = process.argv[2];
const comSemente = process.argv[3] === '1';

const registro = {};

function novoEl(tag) {
  const e = {
    tagName: String(tag || 'div').toUpperCase(),
    _id: '', className: '', textContent: '', title: '', href: '', type: '',
    innerHTML: '', style: {}, children: [], parentNode: null,
    _attrs: {}, _h: {},
    setAttribute(k, v) {
      this._attrs[k] = String(v);
      if (k === 'id') { this._id = String(v); registro[this._id] = this; }
    },
    getAttribute(k) { return k in this._attrs ? this._attrs[k] : null; },
    removeAttribute(k) { delete this._attrs[k]; },
    addEventListener(t, f) { this._h[t] = f; },
    appendChild(c) { c.parentNode = this; this.children.push(c); return c; },
    insertBefore(c, ref) {
      c.parentNode = this;
      const i = this.children.indexOf(ref);
      if (i < 0) this.children.push(c); else this.children.splice(i, 0, c);
      return c;
    },
    contains() { return false; },
    querySelector(sel) { return achar(this, sel); },
    querySelectorAll(sel) { return varredura(this, sel); },
    classList: {
      _s: new Set(),
      toggle(c, f) {
        const ligar = f === undefined ? !this._s.has(c) : !!f;
        if (ligar) this._s.add(c); else this._s.delete(c);
        return ligar;
      },
      contains(c) { return this._s.has(c); },
      add(c) { this._s.add(c); },
      remove(c) { this._s.delete(c); },
    },
  };
  Object.defineProperty(e, 'id', {
    get() { return this._id; },
    set(v) { this._id = String(v); registro[this._id] = this; },
    configurable: true,
  });
  return e;
}

function bate(el, sel) {
  if (sel.indexOf(' ') >= 0) return false;
  const m = /^a\[href="([^"]+)"\]$/.exec(sel);
  if (m) return el.tagName === 'A' && el.getAttribute('href') === m[1];
  if (sel[0] === '.') return String(el.className).split(/\s+/).indexOf(sel.slice(1)) >= 0;
  if (/^[a-zA-Z][a-zA-Z0-9-]*$/.test(sel)) return el.tagName === sel.toUpperCase();
  return false;
}
function varredura(raiz, sel) {
  const saida = [];
  (function anda(el) {
    for (const c of el.children) { if (bate(c, sel)) saida.push(c); anda(c); }
  })(raiz);
  return saida;
}
function achar(raiz, sel) { return varredura(raiz, sel)[0] || null; }

const document = {
  readyState: 'complete',
  documentElement: novoEl('html'),
  body: novoEl('body'),
  getElementById(id) { return registro[id] || null; },
  querySelector() { return null; },
  querySelectorAll() { return []; },
  createElement(tag) {
    const e = novoEl(tag);
    if (String(tag).toLowerCase() === 'audio') {
      e.paused = true;
      e.play = function () { this.paused = false;
        const h = this._h.play; if (h) h(); return Promise.resolve(); };
      e.pause = function () { this.paused = true;
        const h = this._h.pause; if (h) h(); };
    }
    return e;
  },
  addEventListener() {},
};

const store = {};
if (comSemente) store.od_radio = 'tocando';
const localStorage = {
  getItem(k) { return k in store ? store[k] : null; },
  setItem(k, v) { store[k] = String(v); },
  removeItem(k) { delete store[k]; },
};
const location = { protocol: 'http:', hostname: '192.168.0.250',
                   origin: 'http://192.168.0.250:8000' };
const window = {
  matchMedia: () => ({ matches: false, addEventListener() {} }),
  addEventListener() {}, scrollTo() {}, requestAnimationFrame() {}, scrollY: 0,
};
const ctx = { document, window, localStorage, location, console, Promise,
              fetch() { return { catch() {} }; },
              setInterval: () => 0, setTimeout: () => 0 };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(arquivo, 'utf8'), ctx, { filename: arquivo });

const barra = registro['odLateral'];
const ctrl = registro['odRadio'];
const flut = registro['odRadioFlut'];
const btn = ctrl ? ctrl.querySelector('button') : null;
const ler = () => ({
  ico: ctrl.querySelector('.od-radio-ico').textContent,
  rot: ctrl.querySelector('.od-radio-rot').textContent,
  ativo: ctrl.classList.contains('ativo'),
  cache: localStorage.getItem('od_radio'),
});
const antes = ctrl ? ler() : null;
if (btn && btn._h.click) btn._h.click();
console.log(JSON.stringify({
  barra: !!barra, radio: !!ctrl, pilula: !!flut,
  audio: document.body.querySelectorAll('.od-radio-audio').length,
  antes: antes, depois: ctrl ? ler() : null,
}));
"""


class TestPlayerDaRadioNoMenu:
    """Player da rádio no MENU LATERAL (29/10, pedido do dono: *"toda vez
    que mudo de página a rádio para. O player deveria ficar no menu
    lateral, assim iria permanecer tocando enquanto navego do site"*).

    O site é MULTIPÁGINA: navegar recarrega o documento e mata o <audio>,
    então só mudar o lugar do elemento não faria nada continuar. O que
    atravessa a troca é o ESTADO no localStorage (``od_radio``) — e é
    isso que esta suíte trava:

    (a) o od-nav.js monta o player DENTRO da barra (depois de ela
        existir) e publica o contrato ``window.odRadio``, do qual a
        página da rádio delega — um SÓ <audio> por página, dois
        brigariam pelo estado;
    (b) o CSS o estiliza na barra e cria a pílula da tela estreita, onde
        a barra é ``display:none`` (sem a pílula o áudio religado pela
        página nova seria mudo);
    (c) no node, com o MESMO DOM de mentira de sempre, o estado real
        percorre parado → tocando → parado e a RETOMADA lê o cache — é
        ela que cumpre o "continuar tocando" do pedido.
    """

    @staticmethod
    def _raiz() -> Path:
        return Path(__file__).resolve().parents[1]

    def _od_nav(self) -> str:
        return (self._raiz() / "site" / "od-nav.js").read_text(encoding="utf-8")

    def test_od_nav_monta_o_player_depois_da_barra(self) -> None:
        js = self._od_nav()
        # o player é FILHO da barra: só monta onde existe menu, e a
        # chamada vem DEPOIS de a barra estar montada
        assert "function radioMontar(" in js
        assert js.index("lateralMontar();") < js.index("radioMontar();")
        assert "getElementById('odLateral')" in js
        assert "insertBefore(controle.caixa, links)" in js
        # um SÓ <audio> por página, fora da barra (recolher não encerra)
        assert "'od-radio-audio'" in js and "document.body.appendChild(audio)" in js
        # estado FORA da página + contrato de quem delega (radio.html)
        assert "'od_radio'" in js and "window.odRadio" in js
        assert "aoMudar" in js
        # a retomada roda no MESMO instante da montagem (lacuna mínima)
        trecho = js[js.index("function radioMontar("):
                    js.index("window.odRadio = {")]
        assert "if (radioQuerOuvir()) radioTocar();" in trecho, trecho[-400:]

    def test_css_do_player_na_barra_e_na_pilha(self) -> None:
        css = (self._raiz() / "site" / "od.css").read_text(encoding="utf-8")
        # barra (tela larga) e barra RECOLHIDA (só o botão, sem rótulo)
        assert ".od-lateral .od-radio" in css
        assert "html.od-lateral-recolhido .od-radio-rot" in css
        # pílula: só em tela estreita e só quando há som
        assert "@media (max-width: 1023px)" in css
        assert ".od-radio-flut { display: none; }" in css
        assert ".od-radio-flut.ativo" in css
        # o <audio> some da tela sem deixar de tocar
        assert ".od-radio-audio { display: none; }" in css

    def test_radio_html_delega_para_o_player_compartilhado(self) -> None:
        html = (self._raiz() / "site" / "radio.html").read_text(encoding="utf-8")
        # sem <audio> próprio: dois players brigariam por od_radio
        assert "<audio" not in html
        assert "window.odRadio" in html and "aoMudar" in html
        # o od-nav.js (que CRIA o player) entra antes do bloco que delega
        assert (html.index('<script src="/site/od-nav.js"></script>')
                < html.index("<script>"))
        # a página continua com botão e aviso — e o aviso nunca mente
        assert 'id="btnTocar"' in html and 'id="status"' in html
        assert "Ao vivo — 192 kb/s" in html and "Retomar" in html

    def test_estado_real_no_node_para_e_religa(self, tmp_path: Path) -> None:
        """od-nav.js de VERDADE com o DOM de mentira de sempre (o MESMO
        harness da barra, com o <audio> jogável): sem semente o player
        nasce parado; clicado, toca e grava; e numa página NOVA com o
        cache 'tocando' ele religa sozinho — a retomada é o que dá vida
        ao "continuar tocando" do pedido."""
        import shutil as _shutil
        import subprocess as _subprocess

        node = _shutil.which("node")
        if not node:
            return
        har = TestAcessoPeloMenuELateralChat._HARNESS_MENU
        # (a) semente: a página anterior SAIU tocando
        antigo = "if (ehDono) store.od_session_token = 'tk-dono';"
        assert antigo in har
        har = har.replace(
            antigo,
            "if (process.argv[4] === '1') store.od_radio = 'tocando';\n" + antigo)
        # (b) location (o player monta a fonte do stream) e um <audio>
        #     que emite os MESMOS eventos que o navegador dá de verdade
        antigo_ctx = ("const ctx = { document, window, localStorage, fetch, "
                      "console, Promise,")
        assert antigo_ctx in har
        har = har.replace(
            antigo_ctx,
            "const ctx = { location: { protocol: 'http:', "
            "hostname: '192.168.0.250', origin: 'http://192.168.0.250:8000' },\n"
            "              document, window, localStorage, fetch, console, Promise,")
        antigo_ce = ("  createElement(tag) { return novoEl(tag); },\n"
                     "  addEventListener() {},\n};")
        assert antigo_ce in har
        har = har.replace(
            antigo_ce,
            "  createElement(tag) {\n"
            "    const e = novoEl(tag);\n"
            "    if (String(tag).toLowerCase() === 'audio') {\n"
            "      e.paused = true;\n"
            "      e.play = function () { this.paused = false;\n"
            "        const h = this._h.play; if (h) h(); return Promise.resolve(); };\n"
            "      e.pause = function () { this.paused = true;\n"
            "        const h = this._h.pause; if (h) h(); };\n"
            "    }\n"
            "    return e;\n"
            "  },\n"
            "  addEventListener() {},\n};")
        # (c) leitura do estado: antes e depois de um clique no controle
        har += """
setTimeout(() => {
  const c = registro['odRadio'];
  const flut = registro['odRadioFlut'];
  const btn = c ? c.querySelector('button') : null;
  const ler = () => ({
    ico: c.querySelector('.od-radio-ico').textContent,
    rot: c.querySelector('.od-radio-rot').textContent,
    ativo: c.classList.contains('ativo'),
    cache: localStorage.getItem('od_radio'),
  });
  const antes = c ? ler() : null;
  if (btn && btn._h.click) btn._h.click();   // o DOM de mentira não tem .click()
  console.log(JSON.stringify({ barra: !!c, pilula: !!flut,
    audio: document.body.querySelectorAll('.od-radio-audio').length,
    antes: antes, depois: c ? ler() : null }));
}, 60);
"""
        js = tmp_path / "od_nav.js"
        js.write_text(self._od_nav(), encoding="utf-8")
        har_arq = tmp_path / "har_radio.js"
        har_arq.write_text(har, encoding="utf-8")

        def rodar(ovo: bool) -> dict:
            r = _subprocess.run(
                [node, str(har_arq), str(js), "0", "1" if ovo else "0"],
                capture_output=True, text=True, encoding="utf-8")
            assert r.returncode == 0, r.stderr[:700]
            return json.loads(r.stdout.strip().splitlines()[-1])

        parado = rodar(False)
        # barra + pílula do MESMO estado, um <audio> só
        assert parado["barra"] and parado["pilula"] and parado["audio"] == 1
        assert parado["antes"]["ico"] == "▶" and parado["antes"]["cache"] is None
        # clique → toca e grava (é a escrita que a próxima página lê)
        assert parado["depois"]["ico"] == "⏸"
        assert parado["depois"]["cache"] == "tocando"
        assert parado["depois"]["ativo"] is True

        retomado = rodar(True)
        # página NOVA com o cache 'tocando' → religa SEM clique algum
        assert retomado["antes"]["ico"] == "⏸"
        assert retomado["antes"]["cache"] == "tocando"
        # e a pausa do ouvinte apaga o cache: a próxima NÃO religa
        assert retomado["depois"]["ico"] == "▶"
        assert retomado["depois"]["cache"] == "parado"

    def test_painel_ganha_o_mesmo_player(self, serve) -> None:
        """/dashboard, /admin e /chat (29/10, ordem do dono: *"leva o mesmo
        player para /dashboard, /admin e /chat, que hoje param ao sair do
        site"*). Não dá para carregar o od-nav.js aqui: ele traz o TEMA e
        botaria um SEGUNDO handler no mesmo botão — o painel tem o próprio
        (precedente da casa: tema e formato já vivem um por superfície,
        cada um com suas guardas). Então o player é irmão, não gêmeo
        esquecido: MESMA chave `od_radio`, para o som atravessar a troca
        site ↔ painel, e MESMAS classes — o CSS do painel é um espelho em
        Python (as três páginas não carregam od.css)."""
        from integrations.api.server import _FORMATO_ORION_CSS

        js = (self._raiz() / "site" / "admin.js").read_text(encoding="utf-8")
        assert '"od_radio"' in js and "function radioMontar(" in js
        assert "window.odRadio" in js
        # monta DEPOIS da barra e ANTES do cedo do herói: o /chat sai cedo
        # (sem #odOla ele faz return) e ainda assim tem que ganhar o player
        # — recortando o iniciar() do FORMATO (desde 14/12 é o único do
        # arquivo: a seção od-tema saiu com o tema fixo escuro)
        inicio = js.rindex("function iniciar()")
        trecho = js[inicio:js.index("})();", inicio)]
        assert "lateralMontar();\n    radioMontar();" in trecho, trecho[:400]
        pos_rail = trecho.index("lateralMontar();\n    radioMontar();")
        assert pos_rail < trecho.index('if (!document.getElementById("odOla"))')
        # o CSS espelho no Python (injetado pelo _com_tema nas 3 páginas)
        assert ".od-lateral .od-radio" in _FORMATO_ORION_CSS
        assert "html.od-lateral-recolhido .od-radio-rot" in _FORMATO_ORION_CSS
        assert ".od-radio-flut.ativo" in _FORMATO_ORION_CSS
        assert ".od-radio-audio { display: none; }" in _FORMATO_ORION_CSS
        # e chega na página SERVIDA, sem mudar a estrutura de scripts
        srv = serve(None, config=APIConfig(port=0, rate_limit_max=0))
        for pagina in ("/dashboard", "/admin", "/chat"):
            status, corpo, _ = _request(srv.bound_port, "GET", pagina)
            html = corpo.decode("utf-8", "replace")
            assert status == 200, pagina
            assert ".od-radio-flut.ativo" in html, pagina
            assert html.count("<script>") == 1, pagina
            assert html.count('<script src="/site/admin.js"></script>') == 1, pagina

    def test_estado_real_no_node_no_painel(self, tmp_path: Path) -> None:
        """site/admin.js de VERDADE (arquivo inteiro) com um DOM de mentira:
        a barra monta, o player entra nela e o estado percorre parado →
        tocando → parado; com o cache 'tocando' a página NOVA nasce tocando
        — o mesmo percurso provado no site, agora nas três páginas do
        painel."""
        import shutil as _shutil
        import subprocess as _subprocess

        node = _shutil.which("node")
        if not node:
            return
        js = tmp_path / "admin.js"
        js.write_text((self._raiz() / "site" / "admin.js").read_text(encoding="utf-8"),
                      encoding="utf-8")
        har_arq = tmp_path / "har_painel.js"
        har_arq.write_text(_HARNESS_PAINEL, encoding="utf-8")

        def rodar(ovo: bool) -> dict:
            r = _subprocess.run([node, str(har_arq), str(js), "1" if ovo else "0"],
                                 capture_output=True, text=True, encoding="utf-8")
            assert r.returncode == 0, r.stderr[:700]
            return json.loads(r.stdout.strip().splitlines()[-1])

        parado = rodar(False)
        assert parado["barra"] and parado["radio"] and parado["pilula"]
        assert parado["audio"] == 1                    # um SÓ <audio> por página
        assert parado["antes"]["ico"] == "▶" and parado["antes"]["cache"] is None
        assert parado["depois"]["ico"] == "⏸"
        assert parado["depois"]["cache"] == "tocando"

        retomado = rodar(True)
        assert retomado["antes"]["ico"] == "⏸"
        assert retomado["antes"]["cache"] == "tocando"
        assert retomado["depois"]["ico"] == "▶"
        assert retomado["depois"]["cache"] == "parado"

    def test_botao_radio_do_painel_adaptativo_a_origem(self, tmp_path: Path) -> None:
        """29/10 — *"o botão rádio dentro do menu admin não está abrindo …
        ERR_CONNECTION_TIMED_OUT"*: a 8446 só existe NA TAILNET (medido:
        302 pela tailnet, 000 pela LAN) e ele estava sem Tailscale no
        aparelho. Avalia o ``hrefNaOrigem`` REAL no node (sem espelho da
        lógica no teste): pela rede local vai direto no painel 8091, que
        já está aberto (regra 18) e responde 200 no /login; por https
        continua a 8446, que nunca é pública."""
        import shutil as _shutil
        import subprocess as _subprocess

        node = _shutil.which("node")
        if not node:
            return
        js = (self._raiz() / "site" / "admin.js").read_text(encoding="utf-8")
        trecho = js[js.index("function hrefNaOrigem("):
                    js.index("function lateralFerramentas(")]
        assert ":8446" in trecho and "8091" in trecho
        arq = tmp_path / "href_origem.js"
        arq.write_text(trecho, encoding="utf-8")
        harness = tmp_path / "har_href.js"
        harness.write_text(
            "'use strict';\n"
            "const fs = require('fs'), vm = require('vm');\n"
            "const codigo = fs.readFileSync(process.argv[2], 'utf8');\n"
            "const casos = JSON.parse(process.argv[3]);\n"
            "const saida = casos.map(function (c) {\n"
            "  const ctx = { location: { protocol: c.p, hostname: c.h } };\n"
            "  vm.createContext(ctx);\n"
            "  vm.runInContext(codigo + '\\nthis.r = hrefNaOrigem(' +\n"
            "                   JSON.stringify(c.href) + ');', ctx);\n"
            "  return ctx.r;\n"
            "});\n"
            "console.log(JSON.stringify(saida));\n", encoding="utf-8")
        casos = [
            {"p": "http:", "h": "192.168.0.250",
             "href": "https://nicky-server.tail1b1f51.ts.net:8446"},
            {"p": "https:", "h": "nicky-server.tail1b1f51.ts.net",
             "href": "https://nicky-server.tail1b1f51.ts.net:8446"},
            {"p": "http:", "h": "192.168.0.250", "href": "/f/caderno/"},
            {"p": "https:", "h": "nicky-server.tail1b1f51.ts.net",
             "href": "/f/cofre/"},
        ]
        r = _subprocess.run([node, str(harness), str(arq), json.dumps(casos)],
                             capture_output=True, text=True, encoding="utf-8")
        assert r.returncode == 0, r.stderr[:600]
        saida = json.loads(r.stdout.strip().splitlines()[-1])
        assert saida == [
            "http://192.168.0.250:8091",
            "https://nicky-server.tail1b1f51.ts.net:8446",
            "/f/caderno/",
            "/f/cofre/",
        ], saida


class TestVisaoDoSistema:
    """Dashboard unificado "System Overview" (TODO §3.6, ordem do dono
    20/10 "Dashboard unificado"): um card por subsistema no /admin, tudo
    lido das MESMAS fontes de sempre (/health · /supervision ·
    /dashboard/stats · /actions). A fila inteira de cards é montada por
    UMA função pura `visaoCards`, que é a alavanca das travas: (a) a seção
    existe e cobre todos os subsistemas; (b) o construtor de cards NÃO
    busca nada (fonte paralela é proibida); (c) no node, com dado de
    verdade cada subsistema aparece, e sem dado todos ficam "—" com a
    classe vazia — verde de mentira é o defeito que esta suíte existe
    para matar.
    """

    @staticmethod
    def _raiz() -> Path:
        return Path(__file__).resolve().parents[1]

    def _js_do_admin(self) -> str:
        """O <script> único da página /admin, cru (sem o FORMATO)."""
        from integrations.api.server import _ADMIN_PAGE_HTML
        html = _ADMIN_PAGE_HTML
        return html[html.index("<script>") + len("<script>"):
                    html.rindex("</script>")]

    def test_visao_no_admin_cobre_todos_os_subsistemas(self, serve) -> None:
        srv = serve(None, config=APIConfig(port=0, rate_limit_max=0))
        status, corpo, _ = _request(srv.bound_port, "GET", "/admin")
        html = corpo.decode("utf-8", "replace")
        assert status == 200
        assert "Vis\u00e3o do sistema (System Overview)" in html
        assert 'id="sys-resumo"' in html and 'id="sys"' in html
        # um card por subsistema: o que J\u00e1 existia + os 4 que faltavam
        for rotulo in ("Estado", "Loops", "Sistema (SO)", "Stack N\u00f4made",
                       "Alertas", "Backup", "Off-site", "RAG", "Auto-update",
                       "Downloads", "Ferramentas"):
            assert f'"{rotulo}"' in html, rotulo
        # cada card l\u00ea o bloco que o /dashboard/stats J\u00e1 emite
        for bloco in ("vector_store", "auto_update", "downloads",
                      "ferramentas", "nomad_tools", "notifier", "offsite"):
            assert f"stats.{bloco}" in html, bloco
        # o card do SO l\u00ea o bloco pr\u00f3prio do /health (26/11), n\u00e3o o stats
        assert "health.os_updater" in html

    def test_construtor_de_cards_nao_busca_nada(self) -> None:
        """Fonte \u00fanica: visaoCards \u00e9 função PURA — recebe os payloads e
        s\u00f3 monta strings. Se um dia um fetch entrar dentro, a visão vira
        fonte paralela e este teste derruba."""
        import re
        js = self._js_do_admin()
        m = re.search(r"function visaoCards\(health, sup, stats\) \{[\s\S]*?\n\}",
                      js)
        assert m, "visaoCards n\u00e3o encontrada — vis\u00e3o sem alavanca"
        corpo = m.group(0)
        assert "fetch" not in corpo and "http" not in corpo.lower()
        # fallback honesto em cada bloco ausente (sem dado, nada de verde)
        assert corpo.count('"\u2014"') >= 4
        # declarada UMA vez e chamada UMA vez (só dentro do loadSystem)
        assert js.count("visaoCards(health, sup, stats)") == 2

    def test_cards_ias_tem_tooltip(self) -> None:
        """Seção IAs no projeto (133ª, 30/12): cada um dos 4 cards ganha
        `title` nativo com explicação (mesmo padrão dos KPIs e da Visão)."""
        from integrations.api.server import _ADMIN_PAGE_HTML
        html = _ADMIN_PAGE_HTML
        inicio = html.index("async function iaLoad() {")
        fim = html.index("const carregarTudo", inicio)
        js = html[inicio:fim]
        assert "el.title = dica" in js
        for rotulo in ("Versão · build", "Último registro", "Árvore suja",
                       "Checkpoint"):
            assert f'add("{rotulo}"' in js, rotulo
        assert js.count("\n    add(\"") == 4
        assert "sincronizado" in js and "git status" in js
        assert "iniciar/session.json" in js
        assert "tools/brief_multi_ia.py" in js

    _HARNESS = """
'use strict';
const fs = require('fs'), vm = require('vm');
const arquivo = process.argv[2];
function novoEl() {
  return { style: {}, dataset: {}, _attrs: {}, innerHTML: '', textContent: '',
    className: '', value: '', href: '', onclick: null,
    setAttribute(k, v) { this._attrs[k] = String(v); },
    getAttribute(k) { return k in this._attrs ? this._attrs[k] : 'href'; },
    addEventListener() {},
    classList: { toggle() {}, add() {}, remove() { return true; },
                 contains() { return false; } } };
}
const document = { getElementById() { return novoEl(); },
  querySelector() { return null; }, querySelectorAll() { return []; },
  createElement() { return novoEl(); }, addEventListener() {},
  documentElement: novoEl(), body: novoEl(), readyState: 'complete' };
const window = { confirm() { return true; }, alert() {}, scrollTo() {},
  matchMedia() { return { matches: true, addEventListener() {} }; } };
const localStorage = { getItem() { return null; }, setItem() {}, removeItem() {} };
const location = { href: '' };
const fetch = () => Promise.resolve({ ok: false, status: 401,
  json: async () => ({ ok: false }) });
const ctx = { document, window, localStorage, location, fetch, console,
  setInterval: () => 0, setTimeout: () => 0, clearTimeout: () => {} };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(arquivo, 'utf8'), ctx, { filename: arquivo });

const health = { ok: true, status: "up" };
const sup = { restarts: 0, ok: true };
const soOk = { ok: true, precisa_reboot: true, upgradable: 67,
  firmware_upgrades: 51, falhas_consecutivas: 0 };
const healthSo = { ok: true, status: "up", os_updater: soOk };
const healthSoRuim = { ok: true, status: "up",
  os_updater: { ok: true, precisa_reboot: false, upgradable: 0,
                firmware_upgrades: 0, falhas_consecutivas: 2 } };
const cheio = {
  uptime_s: 3671, processed: 42, avg_latency_ms: 12, cache: { entries: 3 },
  nomad_tools: { up: 9, total: 9, fora: [] },
  notifier: { alerts_emitted: 5, alerts_blocked: 1, errors: 0 },
  backup: { estado: { ultimo_sucesso_em: "20/10 03:00", ultimo_bytes: 4096,
                      pendente_hoje: false, falhas: 0 },
            capturas: { ultimo_sucesso_em: "19/10 04:00", ultimo_bytes: 1024,
                        pendente_hoje: false, falhas: 0 } },
  offsite: { ultimo_diario: "20/10 03:01" },
  vector_store: { docs: 42, namespaces: ["global"] },
  auto_update: { alvos: 3, desabilitados: 0, pendentes: 1 },
  downloads: { ativas: 2, concluidos: 7, erros: 0 },
  ferramentas: { total: 12, ativas: 12, com_historico: 4, ultimo_erro: null },
};
const problema = JSON.parse(JSON.stringify(cheio));
problema.auto_update.desabilitados = 2;
problema.downloads.erros = 1;
problema.ferramentas.ultimo_erro = "restaura\u00e7\u00e3o falhou";
problema.offsite.ultimo_diario = null;
const saida = {
  cheio: ctx.visaoCards(healthSo, sup, cheio),
  vazio: ctx.visaoCards(health, sup, {}),
  problema: ctx.visaoCards(healthSoRuim, sup, problema),
};
console.log(JSON.stringify(saida));
"""

    def test_cards_no_node_verdade_e_traco(self, tmp_path: Path) -> None:
        """Roda o script do /admin em node com DOM de mentira e avalia a
        visão em 3 estados: dado completo, dado vazio e dado problemático."""
        import shutil as _shutil
        import subprocess as _subprocess

        node = _shutil.which("node")
        if not node:
            return
        js = tmp_path / "admin.js"
        js.write_text(self._js_do_admin(), encoding="utf-8")
        har = tmp_path / "har.js"
        har.write_text(self._HARNESS, encoding="utf-8")
        r = _subprocess.run([node, str(har), str(js)], capture_output=True,
                            text=True, encoding="utf-8")
        assert r.returncode == 0, r.stderr[:800]
        import json as _json
        saida = _json.loads(r.stdout.strip().splitlines()[-1])
        cartoes = {c[0]: c for c in saida["cheio"]}
        # com dado de verdade, NENHUM subsistema fica em "—"
        for rotulo in ("RAG", "Auto-update", "Downloads", "Ferramentas",
                       "Alertas", "Stack N\u00f4made", "Backup", "Off-site",
                       "Sistema (SO)"):
            assert cartoes[rotulo][1] != "\u2014", rotulo
        assert cartoes["RAG"][1].startswith("42 docs")
        # SO (26/11): n\u00fameros estruturados do bloco health.os_updater
        assert cartoes["Sistema (SO)"][1] == "67 pac · 51 fw · reboot pendente"
        assert cartoes["Sistema (SO)"][2] == ""
        # sem dado: os blocos caem em "—" e NUNCA em verde
        vazio = {c[0]: c for c in saida["vazio"]}
        for rotulo in ("RAG", "Auto-update", "Downloads", "Ferramentas",
                       "Alertas", "Stack N\u00f4made", "Backup", "Off-site",
                       "Sistema (SO)"):
            assert vazio[rotulo][1] == "\u2014", rotulo
            assert vazio[rotulo][2] != "ok", rotulo
        # problema real -> vermelho: auto-disable, erro de download,
        # erro do depot, off-site que nunca saiu de casa e ciclo do SO falhando
        prob = {c[0]: c for c in saida["problema"]}
        for rotulo in ("Auto-update", "Downloads", "Ferramentas", "Off-site",
                       "Sistema (SO)"):
            assert prob[rotulo][2] == "err", rotulo
        assert "2 falha(s)" in prob["Sistema (SO)"][1]


class TestAcessoPeloMenuELateralChat:
    """Duas ordens do dono (20/10, logo após o dashboard unificado):
    *"o acesso que poderia ser pelo menu principal, se estiver logado
    entra"* e *"chat também pode manter o menu lateral"*.

    1. O ⛮ do site ganha o item **Painel** (→ /dashboard) ANTES da
       clonagem da barra — os dois menus saem dos MESMOS links; com
       sessão de dono o **Admin** entra nos dois na MESMA resposta
       `/auth/me` da sessão (sessaoIniciar — uma ida à API; sem sessão
       o menu não faz chamada nenhuma).
    2. O FORMATO monta a barra nas TRÊS páginas: no /chat só o herói
       (`#odOla`) some — e o papel do dono lá o FORMATO pergunta
       sozinho (a página náo tem quemAmI).
    """

    @staticmethod
    def _raiz() -> Path:
        return Path(__file__).resolve().parents[1]

    def _od_nav(self) -> str:
        return (self._raiz() / "site" / "od-nav.js").read_text(encoding="utf-8")

    def test_site_painel_no_menu_e_admin_so_no_painel(self) -> None:
        js = self._od_nav()
        # Painel (→ /dashboard) inserido no ⋮, junto do Chat
        assert "acessoInserir" in js and "'/dashboard', 'Painel'" in js
        assert "acessoMontar" in js
        # ANTES do clonar: a barra herda o item do ⋮ (fonte única)
        assert js.index("acessoMontar();") < js.index("lateralMontar();")
        # 16/12 (ordem do dono: *"marketplace ... legado coradoria e outros
        # estou vendo no menu do site"*): o menu DO SITE é só público. Nada
        # de Homebox, Curadoria, Legado, Marketplace ou Admin entram aqui.
        assert "BLOCO_ADMIN" not in js and "acessoAdmin" not in js
        assert "acessoHomebox" not in js and "acessoBarra" not in js
        assert "'/homebox', 'Homebox'" not in js
        assert "'/radio-curadoria', 'Curadoria'" not in js
        assert "'/legado', 'Legado'" not in js
        assert "'/marketplace', 'Marketplace'" not in js
        assert "'/admin', 'Admin'" not in js
        # Admin: papel conferido na resposta da sessão (troca da Rádio);
        # o menu de administração mora no PAINEL (site/admin.js)
        assert "acessoSessao" in js
        adm = (self._raiz() / "site" / "admin.js").read_text(encoding="utf-8")
        adm = adm[adm.index("function lateralAdmin()"):]
        for href in ("/homebox", "/radio-curadoria", "/legado",
                     "/marketplace", "/admin"):
            assert f'href: "{href}"' in adm, href

    def test_chat_mantem_a_barra_no_formato(self, serve) -> None:
        """O FORMATO (site/admin.js, seção od-formato-orion) monta a barra
        nas TRÊS páginas — no /chat, inócua (sem #odOla o herói sai).
        """
        fmt = (self._raiz() / "site" / "admin.js").read_text(encoding="utf-8")
        # a seção do FORMATO (desde 14/12 é a única do arquivo — a
        # seção od-tema saiu junto com o tema fixo escuro)
        fmt = fmt[fmt.index("/* ===== SEÇÃO: od-formato-orion"):]
        # iniciar(): a barra monta ANTES do cedo (sem odOla só não há herói)
        corpo = fmt[fmt.index("function iniciar()"):][:900]
        precoce = 'if (!document.getElementById("odOla"))'
        assert precoce in corpo, corpo[:200]
        assert corpo.index("lateralMontar();") < corpo.index(precoce), corpo[:200]
        assert "papelChat" in fmt and "lateralAdmin()" in fmt
        # só com sessão: anônimo não ganha idà à API nem item Admin
        pc = fmt[fmt.index("function papelChat()"):fmt.index("function iniciar()")]
        assert "od_session_token" in pc and "lateralAdmin()" in pc
        # servido: /chat amarra o arquivo do FORMATO (CSS marcado na página
        # + <script src> na ordem antes do bloco próprio)
        srv = serve(None, config=APIConfig(port=0, rate_limit_max=0))
        status, corpo_bytes, _ = _request(srv.bound_port, "GET", "/chat")
        html = corpo_bytes.decode("utf-8", "replace")
        assert status == 200
        assert "od-formato-orion-css" in html
        assert html.count('<script src="/site/admin.js"></script>') == 1
        assert html.count("<script>") == 1

    # --- Harness: roda o od-nav.js de VERDADE com DOM de mentira, nos dois
    # cenários (dono logado / sem sessão) e lê o menu montado.
    _HARNESS_MENU = r"""
'use strict';
const fs = require('fs'), vm = require('vm');
const arquivo = process.argv[2];
const ehDono = process.argv[3] === '1';
const registro = {};

function novoEl(tag) {
  const e = {
    tagName: String(tag || 'div').toUpperCase(),
    _id: '', className: '', textContent: '', title: '', href: '',
    type: '', style: {}, children: [], parentNode: null,
    _attrs: {}, _h: {},
    setAttribute(k, v) {
      this._attrs[k] = String(v);
      if (k === 'id') { this._id = String(v); registro[this._id] = this; }
    },
    getAttribute(k) { return k in this._attrs ? this._attrs[k] : null; },
    removeAttribute(k) { delete this._attrs[k]; },
    addEventListener(t, f) { this._h[t] = f; },
    appendChild(c) { c.parentNode = this; this.children.push(c); return c; },
    insertBefore(c, ref) {
      c.parentNode = this;
      const i = this.children.indexOf(ref);
      if (i < 0) this.children.push(c); else this.children.splice(i, 0, c);
      return c;
    },
    contains() { return false; },
    cloneNode() {
      const c = novoEl(this.tagName);
      c.href = this.href; c.textContent = this.textContent;
      c.title = this.title; c.className = this.className;
      for (const k in this._attrs) c._attrs[k] = this._attrs[k];
      return c;
    },
    querySelector(sel) { return achar(this, sel); },
    querySelectorAll(sel) { return varredura(this, sel); },
    classList: {
      _s: new Set(),
      toggle(c, f) {
        const ligar = f === undefined ? !this._s.has(c) : !!f;
        if (ligar) this._s.add(c); else this._s.delete(c);
        return ligar;
      },
      contains(c) { return this._s.has(c); },
      add(c) { this._s.add(c); },
      remove(c) { this._s.delete(c); },
    },
  };
  Object.defineProperty(e, 'id', {
    get() { return this._id; },
    set(v) { this._id = String(v); registro[this._id] = this; },
    configurable: true,
  });
  return e;
}

function bate(el, sel) {
  if (sel.indexOf(' ') >= 0) return false;          // 'nav .brand' → nada
  const m = /^a\[href="([^"]+)"\]$/.exec(sel);
  if (m) return el.tagName === 'A' && el.getAttribute('href') === m[1];
  if (sel[0] === '.') return String(el.className).split(/\s+/).indexOf(sel.slice(1)) >= 0;
  if (/^[a-zA-Z][a-zA-Z0-9-]*$/.test(sel)) return el.tagName === sel.toUpperCase();
  return false;
}
function varredura(raiz, sel) {
  const saida = [];
  (function anda(el) {
    for (const c of el.children) { if (bate(c, sel)) saida.push(c); anda(c); }
  })(raiz);
  return saida;
}
function achar(raiz, sel) { return varredura(raiz, sel)[0] || null; }

const navPanel = novoEl('div');
navPanel.id = 'navPanel';
// argv[4] === 'vazio': painel SEM links = o caso REAL das páginas desde
// 11/12 (reorganização: o contêiner é vazio e o MENU canônico do
// od-nav.js preenche). Sem argv[4], o painel vem montado à mão como
// sempre — os testes existentes seguem intactos.
if (process.argv[4] !== 'vazio') {
  [ ['/site/loja.html', 'Loja'], ['/chat', 'Chat'],
    ['/site/radio.html', 'Rádio Nicky'], ['#download', 'Baixar APK'] ]
    .forEach(([href, rot]) => {
      const a = novoEl('a'); a.setAttribute('href', href); a.textContent = rot;
      navPanel.appendChild(a);
    });
}
// pathname do MENU canônico (seção 0 do od-nav.js): '/site' = landing
// (âncora "#ancora"); qualquer outra página = "/site#ancora".
const location = { pathname: process.argv[5] || '/site' };

const document = {
  readyState: 'complete',
  documentElement: novoEl('html'),
  body: novoEl('body'),
  getElementById(id) { return registro[id] || null; },
  querySelector() { return null; },
  querySelectorAll() { return []; },
  createElement(tag) { return novoEl(tag); },
  addEventListener() {},
};
const store = {};
if (ehDono) store.od_session_token = 'tk-dono';
const localStorage = {
  getItem(k) { return k in store ? store[k] : null; },
  setItem(k, v) { store[k] = String(v); },
  removeItem(k) { delete store[k]; },
};
const chamadas = [];
const fetch = (url) => {
  chamadas.push(url);
  if (url === '/auth/me') {
    return Promise.resolve(ehDono
      ? { ok: true, json: async () => ({ ok: true, role: 'admin',
          preferences: {}, user: { username: 'dono' } }) }
      : { ok: false, json: async () => ({}) });
  }
  return Promise.resolve({ ok: true, json: async () => ({}) });
};
const window = {
  matchMedia: () => ({ matches: false, addEventListener() {} }),
  addEventListener() {}, scrollTo() {}, requestAnimationFrame() {},
  scrollY: 0,
};
const ctx = { document, window, localStorage, fetch, console, Promise,
              setTimeout, setInterval: () => 0, location };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(arquivo, 'utf8'), ctx, { filename: arquivo });

setTimeout(() => {
  const nav = registro['navPanel'];
  const barra = registro['odLateral'];
  const hrefs = (el) => el
    ? el.querySelectorAll('a').map((a) => a.getAttribute('href')) : null;
  // rótulos de grupo: o dono tirou de vez em 12/12 ("o texto pagina
  // principal e outras paginas está pra mais, não precisa") — os dois
  // menus têm de voltar VAZIOS aqui.
  const rotulos = (el) => el
    ? el.querySelectorAll('.grupo').map((g) => g.textContent) : null;
  console.log(JSON.stringify({
    auth_me: chamadas.filter((u) => u === '/auth/me').length,
    menu: hrefs(nav),
    barra: hrefs(barra),
    rotulos_menu: rotulos(nav),
    rotulos_barra: rotulos(barra),
    itens: barra ? barra.querySelectorAll('a').map((a) => ({
      href: a.getAttribute('href'),
      title: a.title || null,
      ico: (a.querySelector('.od-ico') || { textContent: null }).textContent,
      rot: (a.querySelector('.od-rot') || { textContent: null }).textContent,
    })) : null,
  }));
}, 30);
"""

    def _menu_no_node(self, tmp_path: Path, dono: bool,
                      *extra: str) -> dict:
        import shutil as _shutil
        import subprocess as _subprocess

        node = _shutil.which("node")
        if not node:
            return {}
        js = tmp_path / "od_nav.js"
        js.write_text(self._od_nav(), encoding="utf-8")
        har = tmp_path / "har_menu.js"
        har.write_text(self._HARNESS_MENU, encoding="utf-8")
        r = _subprocess.run(
            [node, str(har), str(js), "1" if dono else "0", *extra],
            capture_output=True, text=True, encoding="utf-8",
            timeout=30)
        assert r.returncode == 0, r.stderr[:800]
        import json as _json
        return _json.loads(r.stdout.strip().splitlines()[-1])

    def test_menu_no_node_dono_so_publico_sem_itens_admin(self, tmp_path: Path) -> None:
        saida = self._menu_no_node(tmp_path, dono=True)
        if not saida:          # node ausente: harness opcional (padrão da casa)
            return
        menu, barra = saida["menu"], saida["barra"]
        # 16/12 (ordem do dono: *"marketplace ... legado coradoria e outros
        # estou vendo no menu do site"*): mesmo logado como admin, o menu
        # do site é só público — nenhum item administrativo aqui.
        for href in ("/homebox", "/radio-curadoria", "/legado",
                     "/marketplace", "/admin"):
            assert href not in menu, href
            assert href not in barra, href
        # Painel segue (sessão), antes do CTA "Baixar APK"
        assert "/dashboard" in menu and menu[-1] == "#download"
        assert menu.index("/dashboard") < menu.index("#download")
        # os DOIS menus saem da MESMA fonte (paridade: barra == ⋮)
        assert barra == menu, (menu, barra)
        # UMA ida à /auth/me (sessaoIniciar — troca da Rádio)
        assert saida["auth_me"] == 1
        # cada item da barra: ícone real, rótulo e title
        for item in saida["itens"]:
            assert item["ico"] and item["ico"] != "•", item
            assert item["rot"] and item["title"], item

    def test_menu_do_site_do_admin_so_publico_mais_painel(self, tmp_path: Path) -> None:
        """16/12 (ordem do dono: *"marketplace ... legado coradoria e outros
        estou vendo no menu do site"*): o menu do site não tem bloco de
        admin nenhum. No cenário REAL (painel vazio, MENU canônico), admin
        logado vê as âncoras + páginas públicas (A-Z) + Painel + CTA; a
        barra lateral replica a MESMA ordem."""
        saida = self._menu_no_node(tmp_path, True, "vazio", "/site/radio.html")
        if not saida:               # node ausente: harness opcional
            return
        menu, barra = saida["menu"], saida["barra"]
        idx = {h: i for i, h in enumerate(menu)}
        # âncoras da home primeiro (ordem das seções), depois as páginas
        # públicas em A-Z
        assert idx["/site#marca"] < idx["/site#sobre"] < idx["/site/avatares.html"]
        publicas = ["/site/avatares.html", "/chat", "/site/loja.html",
                    "/site/protomaps.html",
                    "/radio-pro", "/site/verificacao.html"]
        for a, b in zip(publicas, publicas[1:]):
            assert idx[a] < idx[b], (a, b, menu)
        # Painel depois das públicas, antes do CTA; nenhum item admin
        assert idx[publicas[-1]] < idx["/dashboard"] < idx["/site#download"]
        assert menu[-1] == "/site#download", menu
        assert menu == (["/site#marca", "/site#ecossistema", "/site#sistemas",
                         "/site#produtos", "/site#autenticidade",
                         "/site#historico", "/site#pleiade", "/site#sobre"]
                        + publicas + ["/dashboard", "/site#download"]), menu
        for href in ("/homebox", "/radio-curadoria", "/legado",
                     "/marketplace", "/admin"):
            assert href not in menu, href
        # barra lateral: os MESMOS itens na MESMA ordem (fonte única)
        assert barra == menu, (menu, barra)
        # sem duplicado
        assert len(menu) == len(set(menu)), menu

    def test_menu_no_node_sem_sessao_so_painel_sem_chamada(
            self, tmp_path: Path) -> None:
        saida = self._menu_no_node(tmp_path, dono=False)
        if not saida:
            return
        menu, barra = saida["menu"], saida["barra"]
        # logado não está: Painel existe (vai dar de cara no /chat),
        # Admin NÃO aparece em nenhum dos dois menus...
        assert "/dashboard" in menu and "/dashboard" in barra
        assert "/admin" not in menu and "/admin" not in barra
        # Legado (16/12): administrativo — anônimo também não vê
        assert "/legado" not in menu and "/legado" not in barra
        # Marketplace (16/12): administrativo — anônimo também não vê
        assert "/marketplace" not in menu and "/marketplace" not in barra
        # nem o Homebox: link que só abre em casa não é oferecido ao anônimo
        assert "/homebox" not in menu and "/homebox" not in barra
        # ...e o menu não fez NENHUMA chamada à API só pra decidir isso
        assert saida["auth_me"] == 0
        # anônimo ou não, item SEM ícone de tabela faltando (nunca "•")
        for item in saida["itens"]:
            assert item["ico"] and item["ico"] != "•", item
            assert item["rot"] and item["title"], item

    def test_menu_no_node_troca_a_radio_pela_area_do_ouvinte(
            self, tmp_path: Path) -> None:
        """05/11 (ordem do dono: *"mesmo conectado ela não aparece no menu.
        devia ficar no lugar do link da rádio"*): logado, o item da rádio
        leva ao /radio-pro nos DOIS menus (⋮ e barra); sem sessão, a rádio
        pública continua — e o menu não inventa chamada extra à API."""
        dono = self._menu_no_node(tmp_path, dono=True)
        if not dono:
            return
        for menu in (dono["menu"], dono["barra"]):
            assert "/radio-pro" in menu, menu
            assert "/site/radio.html" not in menu, menu
        anon = self._menu_no_node(tmp_path, dono=False)
        for menu in (anon["menu"], anon["barra"]):
            assert "/site/radio.html" in menu, menu
            assert "/radio-pro" not in menu, menu

    def test_menu_canonico_preenche_o_painel_vazio(self, tmp_path: Path) -> None:
        """Fase 1 da reorganização (11/12): a página guarda só o contêiner
        VAZIO e o MENU canônico nasce do od-nav.js — na landing as âncoras
        são "#ancora"; em qualquer outra página viram "/site#ancora"."""
        vazio = self._menu_no_node(tmp_path, False,
                                   "vazio", "/site/radio.html")
        if not vazio:               # node ausente: harness opcional
            return
        menu = vazio["menu"]
        assert "/site#marca" in menu and "#marca" not in menu, menu
        assert "/site#download" in menu, menu         # o CTA também é canônico
        # as órfãs fechadas pela fase 2 estão no menu gerado (Legado e
        # Marketplace saíram em 16/12: são administrativos, só entram para admin)
        assert "/site/marketplace.html" not in menu
        assert "/legado" not in menu and "/site/legado.html" not in menu
        assert "/marketplace" not in menu
        # 15 canônicos + Painel injetado (anônimo não ganha Admin/Homebox)
        assert len(menu) == 16, menu
        assert len(menu) == len(set(menu)), menu      # sem duplicado
        # a barra lateral clonou a MESMA lista (primeiro = Marca)
        barra = vazio["barra"]
        assert barra and barra[0] == "/site#marca", barra
        assert "/legado" not in barra and "/site/legado.html" not in barra, barra
        assert "/marketplace" not in barra
        # 12/12 (pedido do dono, mesmo turno): a ORDEM ficou, mas *"o texto
        # pagina principal e outras paginas está pra mais, não precisa"* —
        # os DOIS menus ficam SEM nenhum rótulo de grupo.
        assert vazio["rotulos_menu"] == [], vazio["rotulos_menu"]
        assert vazio["rotulos_barra"] == [], vazio["rotulos_barra"]
        # …e a ordem que ele pediu: âncoras da home primeiro (na ordem da
        # página), loja/marketplace depois; os rótulos não são links.
        idx = {h: i for i, h in enumerate(barra)}
        for anc in ("/site#marca", "/site#ecossistema", "/site#sistemas",
                    "/site#produtos", "/site#autenticidade",
                    "/site#historico", "/site#pleiade", "/site#sobre"):
            assert anc in idx, anc
        assert idx["/site#sobre"] < idx["/site/loja.html"], barra
        assert idx["/site/loja.html"] < idx["/site/protomaps.html"], barra
        assert idx["/site#sobre"] < idx["/chat"] < idx["/site#download"], barra
        # 16/12 (ordem do dono: "separe o publico do admin"): o Painel
        # injetado vive no BLOCO ADMIN, depois da última página pública e
        # antes do CTA — não fica mais no meio do A-Z público
        assert idx["/site/verificacao.html"] < idx["/dashboard"], barra
        assert idx["/dashboard"] < idx["/site#download"], barra
        # na landing a âncora fica relativa à própria página
        landing = self._menu_no_node(tmp_path, False, "vazio", "/site")
        menu_l = landing["menu"]
        assert "#marca" in menu_l and "/site#marca" not in menu_l, menu_l
        assert len(menu_l) == 16, menu_l


class TestIconesDoMenuLateral:
    """Pedido do dono (20/10 ~19:00): "não ficou legal o sistema de
    escrita, quando o menu retrai fica pedaços de palavras, seria melhor
    ícones".

    Réplica ANTES (render headless) mostrou o defeito ao vivo: recolhida
    (68px) a barra lia "MAR… ECO… SIST… PRO… HIST… VERI… PLÊI… PAIN…
    BAI… ADM…". Entrega: cada item da barra vira ícone + rótulo nos DOIS
    lados (site e painel); recolhida, o rótulo SAI e sobra o ícone
    centrado — o nome continua no title (hover) e no .od-rot do DOM
    (leitor de tela). Mesmos glifos nas duas superfícies (paridade).
    """

    @staticmethod
    def _raiz() -> Path:
        return Path(__file__).resolve().parents[1]

    def _js(self) -> str:
        return (self._raiz() / "site" / "od-nav.js").read_text(encoding="utf-8")

    def _css_site(self) -> str:
        return (self._raiz() / "site" / "od.css").read_text(encoding="utf-8")

    def test_icones_nos_dois_lados(self) -> None:
        import re
        from integrations.api.server import _FORMATO_ORION_CSS
        # O FORMATO do painel vive em site/admin.js (dívida técnica §4)
        _FORMATO_ORION_JS = (self._raiz() / "site" / "admin.js").read_text(
            encoding="utf-8")
        js, css = self._js(), self._css_site()
        # -- site: tabela por href + resolvedor + item com os DOIS spans
        assert "var ICONES = {" in js and "function iconeDe(" in js
        assert "'od-ico'" in js and "'od-rot'" in js and "lateralItem(" in js
        assert "|| '•'" in js          # fora da tabela: nunca palavra cortada
        # -- site CSS: flex + ícone fixo + rótulo com ellipsis…
        assert ".od-lateral-links a .od-ico" in css
        # família de emoji explícita no ícone (sem ela, máquina sem
        # fonte de emoji vira quadradinho — prova da casa em 20/10)
        assert '"Segoe UI Emoji"' in css and '"Noto Color Emoji"' in css
        rot_site = re.search(
            r"\.od-lateral-links a \.od-rot \{([^}]*)\}", css)
        assert rot_site and "overflow: hidden" in rot_site.group(1)
        assert "text-overflow: ellipsis" in rot_site.group(1)
        # 25/12 (opção A): o rótulo fica na cor da paleta do item — sem
        # a classe od-cor-*, herda o de sempre (menu do site não pinta)
        assert "color: var(--od-cor, inherit)" in rot_site.group(1)
        bloco = re.search(
            r"html\.od-lateral-recolhido \.od-lateral-links a \{([^}]*)\}",
            css)
        assert bloco, "regra do recolhido ausente no od.css"
        # …e a recolhida NÃO encolhe mais fonte: centraliza e some o rótulo
        # (foi o "font-size: .66rem" que virou "pedaço de palavra" pro dono)
        assert "justify-content: center" in bloco.group(1)
        assert "font-size" not in bloco.group(1)
        assert "html.od-lateral-recolhido .od-lateral-links a .od-rot { display: none; }" in css
        # -- painel: MESMO formato nos itens + title (hover do recolhido)
        fjs = _FORMATO_ORION_JS
        assert fjs.count("ico: ") >= 3
        alvo = "title=\"' + itens[i].rot + '\""
        assert alvo in fjs
        assert '<span class="od-ico"' in fjs and '<span class="od-rot"' in fjs
        adm = fjs[fjs.index("function lateralAdmin()"):]
        assert 'href: "/admin"' in adm and 'ico: "🛡️"' in adm
        assert "od-ico" in adm and "od-rot" in adm
        # -- painel CSS: espelho exato do site (ícone fixo + recolhida)
        assert ".od-lateral-links a .od-ico" in _FORMATO_ORION_CSS
        assert '"Segoe UI Emoji"' in _FORMATO_ORION_CSS
        assert '"Noto Color Emoji"' in _FORMATO_ORION_CSS
        rot = re.search(
            r"\.od-lateral-links a \.od-rot \{([^}]*)\}",
            _FORMATO_ORION_CSS)
        assert rot and "overflow: hidden" in rot.group(1)
        assert "text-overflow: ellipsis" in rot.group(1)
        # 25/12 (opção A): o rótulo fica na cor da paleta do item
        assert "color: var(--od-cor, inherit)" in rot.group(1)
        fb = re.search(
            r"html\.od-lateral-recolhido \.od-lateral-links a \{([^}]*)\}",
            _FORMATO_ORION_CSS)
        assert fb and "justify-content: center" in fb.group(1)
        assert "font-size" not in fb.group(1)
        assert "html.od-lateral-recolhido .od-lateral-links a .od-rot { display: none; }" in _FORMATO_ORION_CSS

    def test_menu_unico_gerado_e_icones_cobrem_tudo(self) -> None:
        """Reorganização do site — fases 1+2 (ordem do dono 11/12: "estou
        achando o site bem embaralhado").

        Medido antes: 16 páginas com **11 menus diferentes** (12/13/14
        itens, ordens distintas) e 4 órfãs (marketplace, legado,
        teste-tema, radio-pro). Agora o painel ⋮ é contêiner VAZIO em
        todas e o conteúdo nasce do **MENU canônico do od-nav.js** (fonte
        única) — esta trava cobra (a) o MENU presente e fechando as
        órfãs, (b) nenhum link estático de volta, (c) ícone de verdade
        para todo href (iconeDe() REAL no node, sem espelho lógico)."""
        import re
        js = self._js()
        bloco = re.search(r"var MENU = \[(.*?)\n\s*\];", js, re.S)
        assert bloco, "MENU canônico ausente do od-nav.js"
        hrefs = set(re.findall(r"href: '([^']+)'", bloco.group(1)))
        # as órfãs fechadas pela fase 2 estão no menu; Legado saiu do MENU
        # público em 16/12 (administrativo: entra só por acessoAdmin)
        assert "/site/marketplace.html" not in hrefs, hrefs
        assert "/site/legado.html" not in hrefs, hrefs
        assert len(hrefs) >= 15, len(hrefs)
        assert "rot: 'Baixar APK'" in bloco.group(1)   # o CTA é item, não sobra
        # …e NENHUMA página tem link de menu estático (fonte única) — e
        # desde a fase 4 (12/12) TODAS têm o contêiner: o legado era a
        # última sem menu e entrou junto com o rodapé canônico.
        paginas = 0
        for pagina in sorted((self._raiz() / "site").glob("*.html")):
            html = pagina.read_text(encoding="utf-8")
            m = re.search(r'<div class="nav-panel"[^>]*>(.*?)</div>', html, re.S)
            assert m, f"{pagina.name}: sem contêiner do menu (fase 4)"
            paginas += 1
            assert "<a" not in m.group(1), f"{pagina.name}: menu estático voltou"
            assert "od-nav.js" in html and "nav-toggle" in html, pagina.name
        assert paginas >= 15, paginas       # as 15 páginas do site
        # (16 era antes da fase 2; teste-tema.html saiu de site/)
        # glifos: MENU + os injetados (Painel/Admin/Homebox)
        import shutil as _shutil
        import subprocess as _subprocess
        node = _shutil.which("node")
        if not node:
            return
        hrefs.update(["/dashboard", "/admin", "/homebox", "/radio-curadoria",
                      "/legado", "/marketplace"])
        trecho = js[js.index("var ICONES ="):js.index("function lateralItem")]
        import json as _json
        import tempfile as _tempfile
        with _tempfile.TemporaryDirectory() as td:
            arq = Path(td) / "icone.js"
            arq.write_text(
                trecho + "\nconsole.log(JSON.stringify("
                "process.argv.slice(2).map(iconeDe)));\n",
                encoding="utf-8")
            r = _subprocess.run(
                [node, str(arq)] + sorted(hrefs),
                capture_output=True, text=True, encoding="utf-8", timeout=30)
        assert r.returncode == 0, r.stderr[:600]
        glifos = _json.loads(r.stdout.strip().splitlines()[-1])
        for href, glifo in zip(sorted(hrefs), glifos):
            assert glifo != "•", f"href sem ícone: {href}"

    def test_menu_ordenado_pagina_principal_depois_outras(self) -> None:
        """12/12, pedido do dono: *"o menu lateral quero uma organização
        melhor. os links da pagina principal devem ficar na ordem. exemplo:
        site#marca, site#ecossistema....autenticidade e historico... loja e
        marketplace são outra pagina, vão para baixo"* — e, no mesmo turno,
        *"o texto pagina principal e outras paginas está pra mais, não
        precisa"*: **a ordem ficou, os rótulos de grupo saíram**.
        13/12 (pendência nº 11, ordem dele): as outras páginas passaram a
        ficar em **ordem alfabética A-Z** — o exemplo de 12/12
        (loja/marketplace primeiro) foi superado por esta ordem.

        Contratos:
          (a) as âncoras da home aparecem NA ORDEM DAS SEÇÕES do
              `index.html` (medido, não decorado) — sem elas no meio;
          (b) tudo que é OUTRA PÁGINA fica depois de todas as âncoras e
              em A-Z (alfabético sem acento, lido dos hrefs);
          (c) NENHUM rótulo de grupo no menu (nem no array, nem no DOM) —
              o CTA "Baixar APK" segue sendo o último item."""
        import re
        js = self._js()
        bloco = re.search(r"var MENU = \[(.*?)\n\s*\];", js, re.S)
        assert bloco, "MENU canônico ausente do od-nav.js"
        itens = re.findall(
            r"\{ href: '([^']+)'(?:, rot: '[^']+')?(?:, cta: true)? \}",
            bloco.group(1))
        assert len(itens) >= 15, itens
        # (c, antes) o CTA "Baixar APK" segue sendo o último item
        assert itens[-1] == "#download", itens[-3:]
        corpo = itens[:-1]
        # (a) a ordem das seções do index, lida do arquivo
        index = (self._raiz() / "site" / "index.html").read_text(
            encoding="utf-8")
        secoes = re.findall(r'<section id="([^"]+)">', index)
        anc = [h[1:] for h in corpo if h.startswith("#")]
        assert anc == [s for s in secoes if s != "download"], (anc, secoes)
        # (b) nenhuma página no meio das âncoras: tudo que não é '#' vem
        #     depois da última âncora
        pos_ultima_anc = max(i for i, h in enumerate(corpo)
                             if h.startswith("#"))
        paginas = [i for i, h in enumerate(corpo) if not h.startswith("#")]
        assert all(i > pos_ultima_anc for i in paginas), corpo
        # (b2) 13/12 (pendência nº 11, ordem dele): as outras páginas em
        #      ordem ALFABÉTICA A-Z — o exemplo de 12/12 (loja/marketplace
        #      primeiro) foi superado por esta ordem.
        outras = [h for h in corpo if not h.startswith("#")]
        chave = lambda h: h.split("/")[-1].lower()
        assert outras == sorted(outras, key=chave), outras
        assert outras == ["/site/avatares.html", "/chat",
                          "/site/loja.html",
                          "/site/protomaps.html",
                          "/site/radio.html",
                          "/site/verificacao.html"], outras
        # (c) nenhum rótulo de grupo: a ordem sozinha organiza — e o CTA
        #     continua no fim
        assert "grupo" not in bloco.group(1), bloco.group(1)

    def test_nenhuma_pagina_orfa_todas_tem_entrada(self) -> None:
        """13/12 (pendência nº 12): **nenhuma página HTML em `site/` sem
        entrada** — sem href no MENU canônico nem link de conteúdo em
        outra página.

        Medido em 14/12: 15 páginas, **0 órfãs**. A fase 1 (11/12) tinha
        medido 4 (marketplace, legado, teste-tema, radio-pro): as duas
        entraram no MENU, teste-tema saiu de `site/`, e `radio-pro`
        (fase 5, só com ordem dele — regra 26) continua FORA do menu
        **com link de conteúdo** em `radio.html` (`/radio-pro`, rota do
        servidor que manda anônimo pro login). As 5 `ecossistema-*` e
        `historico.html` também ficam fora do MENU por design — a home
        linka as fichas delas.

        A regra é de ALCANÇABILIDADE, não de MENU: o MENU é curado (6
        páginas desde 16/12 — o Legado saiu para o menu de admin); o que
        não pode é existir página que ninguém linka. Uma órfã nova (página
        adicionada sem link nenhum) derruba aqui."""
        import re
        raiz = Path(__file__).resolve().parents[1]
        site = raiz / "site"
        paginas = sorted(p.name for p in site.glob("*.html"))

        def alvo(href: str) -> str | None:
            """href → stem da página que carrega ('index' para /site).

            Fragmento puro (`#foo`, `href=""`) é âncora da PRÓPRIA página:
            não conta como entrada de ninguém. `/site`, `/site/` e
            `/site#index` carregam a landing (é pra lá que aponta a brand
            de todas as páginas)."""
            base = href.split("#", 1)[0].split("?", 1)[0]
            if not base:
                return None
            base = base.rstrip("/")
            if base in ("", "/", "/site", "/index.html", "/site/index.html"):
                return "index"
            nome = base.rsplit("/", 1)[-1]
            return nome[: -len(".html")] if nome.endswith(".html") else nome

        # 1) entrada pelo MENU canônico (od-nav.js): href de página, ou
        #    âncora de seção da home (em qualquer página vira /site#…)
        js = (site / "od-nav.js").read_text(encoding="utf-8")
        bloco = re.search(r"var MENU = \[(.*?)\n\s*\];", js, re.S)
        assert bloco, "MENU canônico ausente do od-nav.js"
        menu = set(re.findall(r"href: '([^']+)'", bloco.group(1)))
        entradas: dict[str, set[str]] = {p: set() for p in paginas}
        for href in menu:
            destino = "index" if href.startswith("#") else alvo(href)
            if destino:
                for pagina in paginas:
                    if pagina[: -len(".html")] == destino:
                        entradas[pagina].add("MENU")
        # 2) entrada por link de conteúdo em qualquer HTML (inclusive a
        #    própria landing)
        for origem in sorted(site.glob("*.html")):
            html = origem.read_text(encoding="utf-8")
            for href in re.findall(r'href="([^"]+)"', html):
                destino = alvo(href)
                if not destino:
                    continue
                for pagina in paginas:
                    if pagina == origem.name:
                        continue
                    if pagina[: -len(".html")] == destino:
                        entradas[pagina].add(origem.name)
        orfas = [p for p in paginas if not entradas[p]]
        assert not orfas, f"página(s) órfã(s) — ninguém linka: {orfas}"
        # o MENU segue curado (não virou lista das 15) — as que estão,
        # estão por decisão da reorganização (fases 1+2)
        no_menu = [p for p in paginas if f"/site/{p}" in menu]
        assert len(no_menu) == 5, no_menu

    def test_icone_do_painel_igual_ao_do_site(self) -> None:
        """Os itens compartilhados (Painel/Chat/Site/Admin/Curadoria) falam
        a MESMA língua visual nas duas superfícies — não pode ser 🖥️ de um
        lado e outra coisa do outro.

        22/10: o painel ganhou o grupo do portário (lateralFerramentas,
        5 ferramentas do dono) — paridade só nos COMPARTILHADOS, porque
        o site público não anuncia ferramenta de dono (sem login elas
        levam ao formulário do chat).
        16/12: a Curadoria do acervo entrou nos dois menus (página
        própria) e o ícone do Admin passou a ser derivado pelo TÍTULO do
        item — lateralAdmin() monta dois itens e o primeiro span não é
        mais necessariamente o dele."""
        import re
        _FORMATO_ORION_JS = (self._raiz() / "site" / "admin.js").read_text(
            encoding="utf-8")
        site = dict(re.findall(
            r"'([^']+)':\s*'([^']+)'",
            self._js()[self._js().index("var ICONES ="):
                       self._js().index("function iconeDe")]))
        painel = dict(re.findall(
            r'\{ href: "([^"]+)", rot: "[^"]+",(?: title: "[^"]+",)? ico: "([^"]+)" \}',
            _FORMATO_ORION_JS))
        compartilhados = {"/dashboard", "/chat", "/site", "/admin",
                          "/radio-curadoria", "/homebox", "/legado",
                          "/marketplace", "/compras"}
        ferramentas = {"/f/caderno/", "/f/cyberchef/",
                       "/f/caixa/", "/f/cofre/",
                       # Rádio (28/10): AzuraCast pela porta tailnet 8446,
                       # fora do portário (SPA de caminhos absolutos não
                       # encaixa em /f/ — decisão medida com o dono).
                       "https://nicky-server.tail1b1f51.ts.net:8446",
                       # Mídia (31/12): Jellyfin pela porta Funnel 10000,
                       # mesmo motivo do Rádio (SPA de caminhos absolutos).
                       "https://nicky-server.tail1b1f51.ts.net:10000"}
        assert set(painel) == compartilhados | ferramentas
        for href in compartilhados:
            assert site.get(href) == painel[href], (href, painel[href])
        for href in ferramentas:                    # glifos próprios, não vazios
            assert painel[href] and painel[href] != "•", href

    def test_painel_servido_com_icones(self, serve) -> None:
        srv = serve(None, config=APIConfig(port=0, rate_limit_max=0))
        status, corpo_bytes, _ = _request(srv.bound_port, "GET", "/chat")
        html = corpo_bytes.decode("utf-8", "replace")
        assert status == 200
        # os itens (spans) saem do site/admin.js — o /chat amarra o arquivo
        _s, js_bytes, _h = _request(srv.bound_port, "GET", "/site/admin.js")
        fmt = js_bytes.decode("utf-8", "replace")
        assert '<span class="od-ico"' in fmt and '<span class="od-rot"' in fmt
        assert ".od-lateral-links a .od-ico" in html          # CSS servido
        assert "html.od-lateral-recolhido .od-lateral-links a .od-rot { display: none; }" in html
        assert 'title="' in html                              # hover do recolhido
        # UM bloco inline + as tags dos arquivos (fecha o próprio): o
        # admin.js do painel e o od-nav.js do menu do site — o /chat virou
        # página normal do site em 16/12/2026 (ordem do dono).
        assert html.count("<script>") == 1 and html.count("</script>") == 3
        assert html.count('<script src="/site/od-nav.js"></script>') == 1


class TestSiteUnificado:
    """Reorganização do site — fases 1+2+3 (ordem do dono 11/12: *"estou
    achando o site bem embaralhado"*).

    Medido antes: 16 páginas com **11 menus diferentes**, **4 órfãs**,
    **4 rodapés** (a classe `rodape` nem existia no od.css — o da loja era
    HTML cru), **3 padrões de `<title>`** e **3 versões escritas à mão**
    (`v1.48.1` real × `v1.44.0` no marketplace × `v1.32.0` no teste).
    As três travas abaixo são o contrato da unificação.
    """

    @staticmethod
    def _raiz() -> Path:
        return Path(__file__).resolve().parents[1]

    def test_titulo_com_o_mesmo_padrao(self) -> None:
        import re
        for pagina in sorted((self._raiz() / "site").glob("*.html")):
            html = pagina.read_text(encoding="utf-8")
            m = re.search(r"<title>([^<]+)</title>", html)
            assert m, pagina.name
            assert m.group(1).endswith(" — Omega Drakon"), (
                pagina.name, m.group(1))

    def test_versao_escrita_uma_só(self) -> None:
        """O badge do topo (odSiteVer) e o anúncio do download do index
        falam a MESMA versão — antes o marketplace anunciava v1.44.0."""
        import re
        raiz = self._raiz() / "site"
        versoes = set()
        for pagina in sorted(raiz.glob("*.html")):
            html = pagina.read_text(encoding="utf-8")
            versoes |= set(re.findall(r'odSiteVer">v([\d.]+)<', html))
        assert len(versoes) == 1, f"badges divergentes: {versoes}"
        badge = versoes.pop()
        index = (raiz / "index.html").read_text(encoding="utf-8")
        anunciadas = set(re.findall(r"v\d+\.\d+\.\d+", index))
        assert anunciadas == {f"v{badge}"}, (badge, anunciadas)

    def test_rodape_identico_em_todas_as_paginas(self) -> None:
        """UM rodapé só, byte a byte. O canônico vive no gerador do
        ecossistema (fonte compartilhada com as 5 páginas geradas). A
        exceção do `legado.html` (design próprio) SAIU na fase 4
        (12/12): o rodapé dele é o mesmo bloco, byte a byte."""
        import re
        from tools.gerar_ecossistema import RODAPE
        m = re.search(r'<footer class="site">.*?</footer>', RODAPE, re.S)
        assert m, "RODAPE sem bloco canônico"
        bloco = m.group(0)
        for pagina in sorted((self._raiz() / "site").glob("*.html")):
            html = pagina.read_text(encoding="utf-8")
            assert bloco in html, f"{pagina.name}: rodapé ≠ canônico"


    def test_links_internos_vivos(self) -> None:
        """Nenhum href/src `/site/*` aponta para arquivo que não existe.

        Medido na fase 4 (12/12): o site inteiro tinha UM link morto —
        `/site/legado_consolidado.md`, que nasceu morto no commit
        a622a90 (o link entrou no HTML; o arquivo, nunca)."""
        import re
        site = self._raiz() / "site"
        # APKs são artefato de BUILD gitignored (site/*.apk): num checkout
        # limpo (CI) eles não existem e o link de download cairia como
        # "morto". Se o checkout TEM apk (a máquina do dono), todos os
        # linkados precisam existir; sem nenhum, o .apk não é cobrado.
        tem_apk = any(site.glob("*.apk"))
        mortos = []
        for pagina in sorted(site.glob("*.html")):
            html = pagina.read_text(encoding="utf-8")
            for alvo in set(re.findall(r'(?:href|src)="(/site/[^"?#]*)"', html)):
                nome = alvo[len("/site/"):] or "index.html"
                if not (site / nome).exists():
                    if nome.endswith(".apk") and not tem_apk:
                        continue
                    mortos.append((pagina.name, alvo))
        assert not mortos, f"links/ assets mortos: {mortos}"


class TestLegadoFase4:
    """Fase 4 da reorganização (ordem do dono 12/12: *"faça o 4,
    consertar legado"*).

    Os 4 defeitos apontados na comparação site × app, um por trava:
      (a) fonte `Inter` usada no body mas NUNCA importada (caía no
          system font de quem não tem a fonte);
      (b) link morto `/site/legado_consolidado.md` (nasceu morto no
          commit a622a90 — o arquivo nunca foi criado);
      (c) botão ↑ morto (`display:none` inline que a classe `.visivel`
          do od.css não vencia);
      (d) única página ainda SEM o menu canônico (fase 1) e com rodapé
          próprio (fase 3).
    No caminho (regra 25) apareceu um quinto, achado ao ler a folha: a
    paleta do legado tinha UMA porta de tema (só o aparelho) — o botão
    de tema injetado deixava texto claro sobre fundo claro no claro
    explícito, e o escuro explícito em aparelho claro mantinha o fundo
    claro. A página agora segue as portas do od.css.
    """

    @staticmethod
    def _html() -> str:
        raiz = Path(__file__).resolve().parents[1]
        return (raiz / "site_admin" / "legado.html").read_text(
            encoding="utf-8")

    def test_fonte_inter_importada(self) -> None:
        """16/12 (dono: *"fonte Inter... deve ficar dentro do servidor, não
        quero acesso externo"*): a Inter é AUTO-HOSPEDADA — o @font-face
        vive no od.css apontando para /site/fonts/inter/ (latin+latin-ext)
        e a página não carrega mais nada do Google Fonts para a Inter."""
        html = self._html()
        raiz = Path(__file__).resolve().parents[1]
        assert "font-family: 'Inter'" in html
        assert "fonts.googleapis.com/css2?family=Inter" not in html
        odcss = (raiz / "site" / "od.css").read_text(encoding="utf-8")
        assert "@font-face" in odcss and "font-family: 'Inter'" in odcss
        assert "/site/fonts/inter/inter-latin.woff2" in odcss
        assert "/site/fonts/inter/inter-latin-ext.woff2" in odcss
        for arq in ("inter-latin.woff2", "inter-latin-ext.woff2"):
            assert (raiz / "site" / "fonts" / "inter" / arq).is_file(), arq

    def test_markdown_vivo_e_copia_fiel(self) -> None:
        """O link da versão Markdown aponta para arquivo que EXISTE e é
        cópia byte a byte de `docs/LEGADO_CONSOLIDADO.md` (docs é a
        fonte; a cópia em site/ existe só para o site servi-la)."""
        raiz = Path(__file__).resolve().parents[1]
        # 16/12: Legado é administrativo — o markdown mora em site_admin/
        # e é servido por /legado/consolidado.md (mesmo gate de admin).
        assert '/legado/consolidado.md' in self._html()
        publicado = raiz / "site_admin" / "legado_consolidado.md"
        canonico = raiz / "docs" / "LEGADO_CONSOLIDADO.md"
        assert publicado.is_file(), "link do markdown nasceu morto de novo"
        assert canonico.is_file()
        assert publicado.read_bytes() == canonico.read_bytes(), (
            "site_admin/legado_consolidado.md divergiu de docs/ — copie de novo")

    def test_botao_topo_canonico_sem_display_none(self) -> None:
        """O ↑ é o botão canônico do od.css: a classe `.visivel` (que o
        od-nav.js liga ao rolar) é quem o mostra — o `display:none`
        inline antigo vencia qualquer classe e o círculo nunca aparecia."""
        html = self._html()
        assert html.count('id="toTop"') == 1
        assert '<button class="to-top" id="toTop"' in html
        assert "display:none" not in html
        # 27/12 (ordem do dono: *"pode trocar no Marketplace e Legado"*):
        # o menu é o MESMO do painel (admin.js), não o ⋮ padrão do site; o
        # botão vem antes do script inline que o liga (sem defer).
        assert 'src="/site/admin.js"' in html
        assert "od-nav.js" not in html
        assert 'id="navPanel"' not in html
        assert html.index('id="toTop"') < html.index(
            '<script src="/site/admin.js">')
        assert html.index('id="toTop"') < html.index("<script>")

    def test_paleta_sistema_sem_override_de_tema(self) -> None:
        """O legado.html usa as cores canônicas do sistema (od.css) — sem
        @media prefers-color-scheme, sem data-theme, sem paleta própria.
        As variáveis --ok/--err da página usam as do sistema (--sucesso/--erro).
        O --text antigo (que o od.css não tem) foi renomeado para --texto."""
        html = self._html()
        # NÃO há tema próprio nem portas de tema
        assert '@media (prefers-color-scheme: light)' not in html
        assert ':root:not([data-theme="dark"])' not in html
        assert ':root[data-theme="light"]' not in html
        # Usa as variáveis do sistema
        assert "var(--sucesso)" in html or "var(--ok)" in html
        assert "var(--erro)" in html or "var(--err)" in html
        assert "var(--text)" not in html, "--text sem porta de tema"
        assert "var(--warn)" not in html, "--warn não existe em lugar nenhum"
        # 27/12 (dono: *"faça o mesmo com legado"* — a mesma verificação de
        # cores feita na Curadoria): zero cor fixa na página (fora as
        # entidades numéricas tipo &#8592;); os aliases apontam para as 5
        # canônicas; o .card herda a receita canônica do od.css (sem fundo
        # nem borda próprios); os badges usam lg-badge (não herdam o .badge
        # global com letter-spacing .18em/uppercase/margin-bottom 20px).
        import re as _re
        sem_entidades = _re.sub(r"&#\d+;", "", html)
        assert not _re.search(r"#[0-9a-fA-F]{3,8}\b", sem_entidades), (
            _re.findall(r"#[0-9a-fA-F]{3,8}\b", sem_entidades))
        assert "rgba(" not in html and "hsla(" not in html
        assert "--accent: var(--azul);" in html
        assert "--ok: var(--sucesso);" in html
        assert "--err: var(--erro);" in html
        bloco = html[html.index("<style>"):html.index("</style>")]
        regra_card = _re.search(r"\.card \{([^}]*)\}", bloco)
        assert regra_card, "o bloco <style> perdeu a regra .card"
        assert "background" not in regra_card.group(1)
        assert "border" not in regra_card.group(1)
        assert 'class="badge' not in html
        assert 'class="lg-badge' in html
        css = (Path(__file__).resolve().parents[1] / "site" / "od.css").read_text(
            encoding="utf-8")
        assert ".card {" in css and "var(--azul)" in css[css.index(".card {"):css.index(".card {") + 300]


class TestHomeEnxaguada:
    """Home enxaguada (ordem do dono 12/12: *"ainda acho o site confuso,
    com muitas informações por página"* → *"vou analisar uma página por
    vez"*, *"me mostra antes… não é para perder nenhuma informação, ela só
    precisa ser melhor classificada e retirar as duplicidades"*).

    Três contratos:
      (a) as 9 seções seguem classificadas em 4 rótulos numerados (a ordem
          já era a certa, faltava o rótulo) — e os 9 `id` intactos, porque
          são as âncoras dos 18 itens do MENU canônico;
      (b) a home não repete frases que já existem em outra página do site
          (medido frase a frase em 12/12) — só as 4 da lista medida;
      (c) as 7 fichas da Plêiade viraram retrato+nome+cargo clicáveis,
          apontando para avatares.html (a ficha completa continua a 1 clique).
    """

    @staticmethod
    def _raiz() -> Path:
        return Path(__file__).resolve().parents[1]

    @classmethod
    def _html(cls) -> str:
        return (cls._raiz() / "site" / "index.html").read_text(encoding="utf-8")

    def test_quatro_rotulos_e_nove_ancoras_do_menu(self) -> None:
        import re
        html = self._html()
        rotulos = re.findall(r"<b>(\d\d · [^<]+)</b>", html)
        assert rotulos == ["01 · A Marca", "02 · O Sistema", "03 · A Prova",
                           "04 · Pessoas &amp; App"], rotulos
        # as âncoras do MENU canônico (od-nav.js) continuam todas vivas
        ids = re.findall(r'<section id="([^"]+)">', html)
        assert ids == ["marca", "ecossistema", "sistemas", "produtos",
                       "autenticidade", "historico", "pleiade", "download",
                       "sobre"], ids
        assert html.count('class="sec-grupo"') == 4

    def test_nao_repete_frase_que_ja_existe_em_outra_pagina(self) -> None:
        """Varre frase a frase (>=6 palavras) da home contra as outras 15
        páginas. Medido em 12/12: sobraram 4 — todas com motivo, listadas
        aqui. Se uma quinta aparecer, a trava cai: ou é duplicidade nova
        (tira da home) ou é texto novo que passou a ser repetido (atualize
        a lista SÓ com causa medida)."""
        import html as _html
        import re
        site = self._raiz() / "site"

        def texto(bruto: str) -> str:
            bruto = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", bruto,
                           flags=re.S)
            return re.sub(r"\s+", " ", _html.unescape(
                re.sub(r"<[^>]+>", " ", bruto))).strip()

        def norm(s: str) -> str:
            return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9à-ú ]", "",
                                              s.lower())).strip()

        medidas = {norm(s) for s in (
            # 1) regra de ouro do card Tríade (o enunciado canônico)
            "Qualquer iniciativa que não respeite essa tríade não pertence "
            "ao ecossistema.",
            # 2) final da linha de stack do #sistemas
            "Tudo em hardware próprio — nenhum dado de conversa sai da "
            "casa.",
            # 3+4) descrição do app no card de download (o CTA precisa do
            #      texto à vista; os links/tamanho/versão são exclusivos)
            "App Omega Drakon A Plêiade no bolso.",
            "Chat em streaming, vozes por perfil, comandos de voz, push e "
            "auto-atualização que só instala builds com hash conferido.",
        )}
        alheias = {p.name: norm(texto(p.read_text(encoding="utf-8")))
                   for p in sorted(site.glob("*.html"))
                   if p.name != "index.html"}
        html = self._html()
        secoes = dict(re.findall(r'<section id="([^"]+)">(.*?)</section>',
                                 html, flags=re.S))
        fora = []
        for sid, corpo in secoes.items():
            for frase in re.split(r"(?<=[.!?…])\s+", texto(corpo)):
                if len(frase.split()) < 6:
                    continue
                n = norm(frase)
                if n in medidas:
                    continue
                repetida = [nome for nome, txt in alheias.items() if n in txt]
                if repetida:
                    fora.append((sid, repetida[0], frase[:90]))
        assert not fora, f"frases repetidas na home: {fora}"

    def test_pleiade_em_retratos_que_vao_para_a_ficha(self) -> None:
        import re
        html = self._html()
        rostos = re.findall(
            r'<a class="card pleiade-rosto" href="/site/avatares\.html'
            r'(#[a-z]+)?">', html)
        assert len(rostos) == 8, rostos          # 7 perfis + "Fichas completas"
        assert all(r for r in rostos[:7])        # cada perfil na sua âncora
        assert rostos[7] == ""                   # o 8º aponta p/ a página
        for perfil in ("nicky", "regulus", "luma", "vox", "athenae", "nyx",
                       "nexus"):
            assert f"/site/avatares.html#{perfil}" in html, perfil
        # as fichas com frase sumiram da home (a frase está em avatares)
        assert 'class="ficha"' not in html, "ficha completa voltou p/ home"


class TestRespiroDoMainAbaixoDaNav:
    """Defeito reportado pelo dono (20/10): "página verificação está
    muito alta, está cortando o texto" — e ele confirmou "loja também".

    Causa raiz: o od.css tem `.wrap { padding: 0 24px }` (CLASSE) e as
    páginas mandavam `main { padding: 130px 0 70px }` (ELEMENTO) —
    classe vence elemento, os 130px de respiro perdiam em silêncio e o
    conteúdo subia embaixo da nav fixa (63px), cortando kicker e h1.
    Regressão silenciosa desde 10/10 (b3b86d8 deu `padding: 0 24px` ao
    .wrap; o main nasceu em 09/10 funcionando). Correção: `main.wrap
    { padding: 130px 24px 70px }` — o 24px horizontal mantém a calha.

    Guarda: página com `<main class="wrap">` NÃO pode ter regra de
    `main` elemento puro com padding; e quando tem `main.wrap`, o
    respiro de topo precisa passar a nav (63px) com folga.
    """

    @staticmethod
    def _raiz() -> Path:
        return Path(__file__).resolve().parents[1]

    def test_pagina_de_main_wrap_sem_regra_de_elemento(self) -> None:
        import re
        com_wrap = 0
        for pagina in sorted((self._raiz() / "site").glob("*.html")):
            html = pagina.read_text(encoding="utf-8")
            # aceita classes extras depois de wrap (ex.: "wrap loja",
            # "wrap marketplace") — a guarda vale para elas também
            if not re.search(r'<main class="wrap[\s"]', html):
                continue
            com_wrap += 1
            colisao = re.search(r"(?<![\w.-])main\s*\{[^}]*padding", html)
            assert colisao is None, (
                f"{pagina.name}: regra 'main {{ padding ... }}' perde para "
                f".wrap do od.css (classe vence elemento) — use main.wrap")
        assert com_wrap >= 2, com_wrap      # verificacao + loja (teste-tema
        # saiu de site/ em 11/12 — virou fixture em tests/fixtures/)

    def test_respiro_de_topo_passa_a_nav_fixa(self) -> None:
        import re
        com_regra = 0
        for pagina in sorted((self._raiz() / "site").glob("*.html")):
            html = pagina.read_text(encoding="utf-8")
            regra = re.search(
                r"main\.wrap\s*\{\s*padding:\s*(\d+)px\s+(\d+)px\s+(\d+)px",
                html)
            if not regra:
                continue                    # página sem regra main.wrap
            com_regra += 1
            topo, laterais = int(regra.group(1)), int(regra.group(2))
            assert topo >= 100, (pagina.name, topo)     # nav = 63px no render
            assert laterais >= 16, (pagina.name, laterais)  # calha preservada
        assert com_regra >= 2, com_regra    # as DUAS reportadas

    def test_paginas_relatadas_servidas_ja_corrigidas(self, serve) -> None:
        srv = serve(None, config=APIConfig(port=0, rate_limit_max=0))
        for pagina in ("/site/verificacao.html", "/site/loja.html"):
            status, corpo_bytes, _ = _request(srv.bound_port, "GET", pagina)
            html = corpo_bytes.decode("utf-8", "replace")
            assert status == 200, pagina
            assert "main.wrap { padding: 130px 24px 70px; }" in html, pagina
            assert "main { padding: 130px 0 70px; }" not in html, pagina
            assert 'class="wrap"' in html, pagina


class TestLojaPorSecoes:
    """Loja do site separada por SEÇÕES = linhas da casa (pedido 16/10).

    O dono: "a loja precisa separar por seções". A seção de cada peça vem
    do PREFIXO do ID canônico (NV-… = Nicoly Valentina, PROD-… = produtos
    do ecossistema; linha desconhecida ganha seção própria com o nome).
    O JS da página é RODADO de verdade aqui — harness de node com DOM e
    fetch de mentira (mesmo padrão do TestTemaClaroEscuro), não string
    conferida no HTML.
    """

    _PECAS = {
        "ok": True, "total": 3, "pecas": [
            {"public_id": "PROD-PE-2026-0002", "name": "Trena",
             "kind": "publica", "status": "estoque", "collection": None,
             "photo": None, "registered": False, "owner_username": None},
            {"public_id": "NV-SJ-2026-0003", "name": "Pendente Lumen Nox",
             "kind": "exclusiva", "status": "registrada",
             "collection": "LUMEN NOX", "photo": None, "registered": True,
             "owner_username": "alex"},
            {"public_id": "NV-SJ-2026-0001", "name": "Anel Abissal",
             "kind": "exclusiva", "status": "estoque", "collection": "ABISSAL",
             "photo": None, "registered": False, "owner_username": None},
        ]
    }

    _HARNESS = """
'use strict';
const fs = require('fs'), vm = require('vm');
const pagina = fs.readFileSync(process.argv[2], 'utf8');
const dados = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
const achado = pagina.match(/<script>(\\s*\\(function[\\s\\S]*?)<\\/script>/);
if (!achado) { console.error('script inline da loja não encontrado'); process.exit(2); }
const elems = {};
const sandbox = {
  fetch: () => Promise.resolve({ json: () => Promise.resolve(dados) }),
  document: {
    getElementById: (id) => (elems[id] = elems[id] ||
      { textContent: '', className: '', innerHTML: '' }),
  },
};
vm.createContext(sandbox);
vm.runInContext(achado[1], sandbox);
setTimeout(() => {
  console.log(JSON.stringify({
    prateleira: elems['prateleira'].innerHTML,
    estado: elems['estado'].textContent,
  }));
}, 20);
"""

    def _roda_no_node(self, tmp_path: Path, dados: dict) -> dict:
        import shutil as _shutil
        import subprocess as _subprocess

        node = _shutil.which("node")
        if not node:
            return {}  # node ausente: harness opcional (padrão da casa)
        pagina = Path(__file__).resolve().parents[1] / "site" / "loja.html"
        arquivo = tmp_path / "dados.json"
        arquivo.write_text(json.dumps(dados), encoding="utf-8")
        harness = tmp_path / "harness_loja.js"
        harness.write_text(self._HARNESS, encoding="utf-8")
        r = _subprocess.run(
            [node, str(harness), str(pagina), str(arquivo)],
            capture_output=True, text=True, encoding="utf-8", timeout=30,
        )
        assert r.returncode == 0, r.stderr[:600]
        return json.loads(r.stdout.strip().splitlines()[-1])

    def test_secoes_por_linha_nv_antes_de_prod(self, tmp_path: Path) -> None:
        saida = self._roda_no_node(tmp_path, self._PECAS)
        if not saida:
            return
        html = saida["prateleira"]
        assert html.count('class="secao"') == 2, html[:400]
        # NV (linha das semi-joias) vem ANTES dos produtos
        assert html.index('data-frente="NV"') < html.index('data-frente="PROD"')
        # cada peça cai DENTRO da seção da sua linha
        trecho_nv = html[html.index('data-frente="NV"'):
                         html.index('data-frente="PROD"')]
        assert "Anel Abissal" in trecho_nv and "Pendente Lumen Nox" in trecho_nv
        assert "Trena" not in trecho_nv
        assert "Trena" in html[html.index('data-frente="PROD"'):]
        # contagem no rodapé do catálogo
        assert "3 peça(s)" in saida["estado"] and "2 linha(s)" in saida["estado"]

    def test_linha_desconhecida_ganha_secao_propria(self, tmp_path: Path) -> None:
        dados = dict(self._PECAS)
        dados["pecas"] = list(self._PECAS["pecas"]) + [
            {"public_id": "FAB-PE-2026-0001", "name": "Suporte",
             "kind": "publica", "status": "estoque", "collection": None,
             "photo": None, "registered": False, "owner_username": None}]
        saida = self._roda_no_node(tmp_path, dados)
        if not saida:
            return
        html = saida["prateleira"]
        assert 'data-frente="FAB"' in html
        # seção nova entra depois das linhas canônicas (ordem: NV, PROD, resto)
        assert html.index('data-frente="PROD"') < html.index('data-frente="FAB"')

    def test_catalogo_vazio_avisa(self, tmp_path: Path) -> None:
        saida = self._roda_no_node(tmp_path, {"ok": True, "total": 0,
                                              "pecas": []})
        if not saida:
            return
        assert saida["prateleira"] == ""
        assert "Nenhuma peça" in saida["estado"]

    def test_js_inline_do_marketplace_compila(self) -> None:
        """Medido em 16/12: o escapeHtml do marketplace tinha a chave de
        aspa simples com tres aspas (string quebrada) — o script nem
        compilava e a pagina ficava presa em "Carregando catalogo...". O JS
        tambem usava var(--accent)/--ok/--err, que nao existem no od.css."""
        import shutil as _shutil
        import subprocess as _subprocess
        import tempfile as _tempfile

        node = _shutil.which("node")
        if not node:
            return
        pagina = (Path(__file__).resolve().parents[1]
                  / "site_admin" / "marketplace.html").read_text(encoding="utf-8")
        achado = pagina.split("<script>", 1)[1].rsplit("</script>", 1)[0]
        with _tempfile.NamedTemporaryFile(
                "w", suffix=".mjs", delete=False, encoding="utf-8") as f:
            f.write(achado)
            caminho = f.name
        check = _subprocess.run([node, "--check", caminho],
                                capture_output=True)
        assert check.returncode == 0, check.stderr.decode()[:400]
        assert "var(--accent)" not in pagina
        assert "var(--ok)" not in pagina
        assert "var(--err)" not in pagina
        assert '<main class="wrap marketplace">' in pagina
        assert '&amp;' in pagina  # escapeHtml de verdade
        # 16/12 (causa do "falha ao carregar catálogo"): o JS precisa mandar
        # a SESSÃO do login (od_session_token → Bearer) e/ou a API key; sem
        # isso /admin/marketplace/* respondia 401.
        assert "od_session_token" in pagina
        assert "headers['Authorization'] = 'Bearer ' + token" in pagina
        assert "localStorage.getItem('od_api_key')" in pagina
        # 27/12 (ordem do dono: *"pode trocar no Marketplace e Legado"*): o
        # menu é o MESMO do painel (admin.js), não o ⋮ padrão do site.
        assert 'src="/site/admin.js"' in pagina
        assert "od-nav.js" not in pagina
        assert 'id="navPanel"' not in pagina
        # 27/12 (dono: *"verifique marketplace"* — mesma verificação de
        # cores da Curadoria/Legado): a página não tem cor fixa; o texto da
        # categoria IA/experimental usava --roxo (#8B5CF6) sobre roxo-soft:
        # 3,81:1, abaixo de 4,5:1 — passa a usar --roxo-hover (#A78BFA,
        # 5,93:1); .row (filtros e formulário) e .v (autor no modal) não
        # tinham regra no od.css e agora têm.
        import re as _re
        assert not _re.search(r"#[0-9a-fA-F]{3,8}\b",
                              _re.sub(r"&#\d+;", "", pagina))
        assert "rgba(" not in pagina and "hsla(" not in pagina
        css = (Path(__file__).resolve().parents[1] / "site" / "od.css").read_text(
            encoding="utf-8")
        bloco = css[css.index('[data-categoria="ia"] .mp-cat'):]
        regra = bloco[:bloco.index("}") + 1]
        assert "color: var(--roxo-hover);" in regra
        assert "color: var(--roxo);" not in regra
        assert "\n.row {" in css
        assert ".marketplace .v {" in css

    def test_container_da_loja_nao_e_grid(self) -> None:
        """Medido em 16/12: o container externo #prateleira tinha `grid g3`;
        como cada seção já abre o próprio `.grid g3`, as seções viravam 3
        colunas de ~338px e os cards ficavam com ~100px de largura."""
        pagina = (Path(__file__).resolve().parents[1]
                  / "site" / "loja.html").read_text(encoding="utf-8")
        assert '<div class="prateleira" id="prateleira"></div>' in pagina
        assert 'class="grid g3 prateleira" id="prateleira"' not in pagina

    def test_js_inline_da_loja_compila(self) -> None:
        import shutil as _shutil
        import subprocess as _subprocess
        import tempfile as _tempfile

        node = _shutil.which("node")
        if not node:
            return
        pagina = (Path(__file__).resolve().parents[1]
                  / "site" / "loja.html").read_text(encoding="utf-8")
        achado = pagina.split("<script>", 1)[1].rsplit("</script>", 1)[0]
        with _tempfile.NamedTemporaryFile(
                "w", suffix=".js", delete=False, encoding="utf-8") as f:
            f.write(achado)
            caminho = f.name
        check = _subprocess.run([node, "--check", caminho],
                                capture_output=True)
        assert check.returncode == 0, check.stderr.decode()[:400]

    def test_protomaps_usa_cores_e_controles_escuros(self) -> None:
        """16/12: ProtoMaps usa bloco .protomaps no od.css, card canonico
        para controles/informacoes, status semantico (#modoMapa is-offline /
        is-online / is-erro) e controles MapLibre no tema escuro."""
        raiz = Path(__file__).resolve().parents[1]
        pagina = (raiz / "site" / "protomaps.html").read_text(encoding="utf-8")
        css = (raiz / "site" / "od.css").read_text(encoding="utf-8")
        assert '<body class="protomaps">' in pagina
        assert '<div class="card pm-info">' in pagina
        assert 'class="pm-intro"' in pagina
        assert "is-offline" in pagina and "is-online" in pagina and "is-erro" in pagina
        assert "pm-fallback-btn" in pagina
        assert ".protomaps .maplibregl-ctrl-group" in css
        assert ".protomaps .maplibregl-ctrl-scale" in css
        assert ".protomaps #modoMapa.is-offline { color: var(--sucesso); }" in css

    def test_radio_publica_distingue_tocando_agora_e_status_por_cor(self) -> None:
        """16/12: Rádio Nicky pública usa bloco .radio-pub no od.css, distingue
        curiosidade (--texto-dim), Próxima (--verde) e ouvintes (--laranja)
        por ordem do dono, e aplica cores semânticas no #status."""
        raiz = Path(__file__).resolve().parents[1]
        pagina = (raiz / "site" / "radio.html").read_text(encoding="utf-8")
        css = (raiz / "site" / "od.css").read_text(encoding="utf-8")
        assert '<body class="radio-pub">' in pagina
        assert 'class="card rd-player"' in pagina
        assert "status.className = 'is-' + e;" in pagina
        assert ".radio-pub #agoraCurio" in css and "color: var(--texto-dim);" in css
        assert ".radio-pub #agoraProxima { color: var(--verde); }" in css
        assert ".radio-pub #agoraOuvintes { color: var(--laranja); }" in css
        assert ".radio-pub #status.is-tocando { color: var(--sucesso);" in css
        assert ".radio-pub #status.is-retomar { color: var(--aviso); }" in css
        assert ".radio-pub #status.is-erro { color: var(--erro); }" in css


def test_servidor_tem_fila_de_listen_maior_que_o_padrao():
    """F3 (10/11): com request_queue_size=5 (padrão do socketserver) uma
    rajada de conexões estourava o backlog e o kernel reenviava SYN — ~1,03 s
    de máximo medido no /site/. A fila precisa absorver a rajada."""
    from integrations.api.server import APIServer

    assert APIServer.request_queue_size >= 128


class TestAPISite:
    """GET /site serve a landing e /site/{file} serve arquivos (APK).

    Hermético: usa site_dir=tmp_path em vez do site/ real do repo.
    """

    def _cfg(self, tmp_path: Path, **kwargs) -> APIConfig:
        return APIConfig(
            port=0, rate_limit_max=0, site_dir=str(tmp_path), **kwargs
        )

    def test_site_serves_index_html(self, serve, tmp_path: Path) -> None:
        (tmp_path / "index.html").write_text(
            "<h1>OmegaDrakon</h1>baixar", encoding="utf-8"
        )
        srv = serve(None, config=self._cfg(tmp_path))
        port = srv.bound_port
        status, body, headers = _request(port, "GET", "/site")
        assert status == 200
        assert headers.get("Content-Type", "").startswith("text/html")
        assert b"OmegaDrakon" in body and b"baixar" in body
        # /site/ (barra final) resolve no mesmo index
        status, body, _ = _request(port, "GET", "/site/")
        assert status == 200 and b"OmegaDrakon" in body

    def test_site_text_files_com_charset_utf8(self, serve, tmp_path: Path) -> None:
        """15/12: text/* sai com charset=utf-8 explícito. Sem ele o navegador
        assume windows-1252 e mostra "AnÃ¡lise" no .md (ordem do dono)."""
        (tmp_path / "nota.md").write_text("# Análise\n", encoding="utf-8")
        srv = serve(None, config=self._cfg(tmp_path))
        status, body, headers = _request(srv.bound_port, "GET", "/site/nota.md")
        assert status == 200
        ctype = headers.get("Content-Type", "")
        assert ctype.startswith("text/") and "charset=utf-8" in ctype, ctype
        assert "Análise".encode("utf-8") in body

    def test_site_serves_apk_streaming(self, serve, tmp_path: Path) -> None:
        # > 1 MiB para exercitar o streaming em chunks do handler
        payload = b"x" * (2_500_000)
        (tmp_path / "app.apk").write_bytes(payload)
        srv = serve(None, config=self._cfg(tmp_path))
        status, body, headers = _request(srv.bound_port, "GET", "/site/app.apk")
        assert status == 200
        assert body == payload
        assert int(headers.get("Content-Length", "0")) == len(payload)
        assert headers.get("Accept-Ranges") == "bytes"
        assert headers.get("Content-Type", "") in (
            "application/octet-stream",
            "application/vnd.android.package-archive",
        )
        assert headers.get("Content-Disposition", "").startswith("attachment")

    def test_site_range_requests(self, serve, tmp_path: Path) -> None:
        """Range parcial, sufixo e fora do arquivo (retomada no Android)."""
        payload = bytes(range(256)) * 2000  # 512 KB
        (tmp_path / "app.apk").write_bytes(payload)
        srv = serve(None, config=self._cfg(tmp_path))
        port = srv.bound_port
        status, body, headers = _request(
            port, "GET", "/site/app.apk", headers={"Range": "bytes=1000-1999"}
        )
        assert status == 206
        assert body == payload[1000:2000]
        assert headers.get("Content-Range") == f"bytes 1000-1999/{len(payload)}"
        status, body, _ = _request(
            port, "GET", "/site/app.apk", headers={"Range": "bytes=-10"}
        )
        assert status == 206 and body == payload[-10:]
        status, _, _ = _request(
            port, "GET", "/site/app.apk",
            headers={"Range": f"bytes={len(payload)}-"},
        )
        assert status == 416

    def test_site_html_inline_sem_attachment(self, serve, tmp_path: Path) -> None:
        """A landing continua abrindo no navegador (sem Content-Disposition)."""
        (tmp_path / "index.html").write_text("<h1>OD</h1>", encoding="utf-8")
        srv = serve(None, config=self._cfg(tmp_path))
        status, _, headers = _request(srv.bound_port, "GET", "/site")
        assert status == 200
        assert "Content-Disposition" not in headers

    def test_site_missing_file_404(self, serve, tmp_path: Path) -> None:
        srv = serve(None, config=self._cfg(tmp_path))
        status, _, _ = _request(srv.bound_port, "GET", "/site/nao_existe.apk")
        assert status == 404

    def test_site_subpasta_aninhada(self, serve, tmp_path: Path) -> None:
        """Pastas dentro de site/ servem (galeria site/avatares/, 2026-10-12).

        {file} da rota aceita barra — o dono move arquivos da pasta
        analise/ para subpastas de site/ e elas precisam abrir no site.
        """
        alvo = tmp_path / "avatares"
        alvo.mkdir()
        (alvo / "nicky.png").write_bytes(b"\x89PNG fake")
        srv = serve(None, config=self._cfg(tmp_path))
        status, body, headers = _request(
            srv.bound_port, "GET", "/site/avatares/nicky.png"
        )
        assert status == 200
        assert body == b"\x89PNG fake"
        assert headers.get("Content-Type", "") == "image/png"

    def test_site_path_traversal_blocked(self, serve, tmp_path: Path) -> None:
        secret = tmp_path.parent / "segredo.txt"
        secret.write_text("vazou", encoding="utf-8")
        srv = serve(None, config=self._cfg(tmp_path))
        # %2e%2e evita normalização do client — o handler decodifica o nome
        status, body, _ = _request(
            srv.bound_port, "GET", "/site/%2e%2e/segredo.txt"
        )
        assert status == 404

    def test_site_public_under_auth_all(self, serve, tmp_path: Path) -> None:
        """Landing e APK abrem no navegador mesmo com auth_all."""
        (tmp_path / "index.html").write_text("<h1>OmegaDrakon</h1>",
                                             encoding="utf-8")
        cfg = self._cfg(tmp_path, api_key="segredo123", auth_all=True)
        srv = serve(None, config=cfg)
        port = srv.bound_port
        status, body, _ = _request(port, "GET", "/site")
        assert status == 200 and b"OmegaDrakon" in body
        # Sem page_shells_public, /site fecha e exige a chave
        cfg2 = self._cfg(
            tmp_path, api_key="segredo123", auth_all=True,
            page_shells_public=False,
        )
        srv2 = serve(None, config=cfg2)
        status, _, _ = _request(srv2.bound_port, "GET", "/site")
        assert status == 401

    def test_site_index_chip_vivo_e_numeros_reais(self) -> None:
        """Formato Órion no site (17/10): a badge do herói traz os
        elementos do chip vivo (od-nav.js, comportamento 4) e os números
        do topo são os REAIS do commit — o que o site afirma tem de ser
        verdade agora (os velhos 78 actions / +2.300 testes mentiam e não
        podem voltar). A contagem de testes é a da suíte completa na
        última rodada do gate (6.068 em 30/11: 6.045 passed + 23 skipped).
        O card "Ações" da seção Sistemas tem de dizer o MESMO número do
        topo — ele dizia 78 até 30/11 (dois números para a mesma
        verdade)."""
        raiz = Path(__file__).resolve().parents[1]
        html = (raiz / "site" / "index.html").read_text(encoding="utf-8")
        # Chip vivo: versão (#odSiteVer) e estado (#odSiteOn) preenchidos
        # em runtime pelas rotas públicas /app/version e /health.
        assert 'id="odSiteVer"' in html and 'id="odSiteOn"' in html
        assert '<span class="od-site-ponto"></span>' in html
        # Números reais de hoje.
        assert "<b>132</b><span>Actions</span>" in html
        assert "<b>6.068</b><span>Testes</span>" in html
        assert "<b>9</b><span>Ferramentas no ar</span>" in html
        assert "<b>78</b>" not in html and "+2.300" not in html
        # O card da seção Sistemas e o topo contam a MESMA coisa.
        assert "<h3>132 Actions</h3>" in html

    def test_botao_voltar_ao_topo_unico_e_ligado_em_todas_as_paginas(
        self,
    ) -> None:
        """Pedido do dono (22/10): "as páginas são muito compridas —
        coloque aquele círculo que retorna ao topo".

        O botão já existia em 10 das 12 páginas; a rodada que aplicou o
        pedido DUPLICOU o da loja (dois id="toTop" = HTML inválido e o
        segundo elemento fica morto) e pôs o da página de teste DEPOIS
        do od-nav.js — o script roda no parse e o getElementById chegava
        a ver a página sem botão (nunca ligava, o círculo não aparecia).
        Trava: cada página tem EXATAMENTE UM botão .to-top e ele vem
        antes do od-nav.js — que é o único lugar que liga scroll e clique.
        """
        raiz = Path(__file__).resolve().parents[1]
        paginas = sorted((raiz / "site").glob("*.html"))
        assert paginas, "site sem páginas"
        for pagina in paginas:
            html = pagina.read_text(encoding="utf-8")
            nome = pagina.name
            assert html.count('id="toTop"') == 1, f"{nome}: toTop duplicado"
            assert 'class="to-top"' in html, f"{nome}: sem classe to-top"
            if "<script src=\"/site/od-nav.js\">" in html:
                assert html.index('id="toTop"') < html.index(
                    '<script src="/site/od-nav.js">'
                ), f"{nome}: botão depois do od-nav.js (fica morto)"

    def test_historico_cobre_todos_os_releases_e_contagem_verdadeira(
        self,
    ) -> None:
        """historico.html (20/10): a linha do tempo cobre TODOS os
        releases do projeto e os números anunciados batem com a lista.

        Trava a pauta antiga do TODO ("historico.html parou na v1.25.0")
        e as contagens que já estavam erradas antes (a Era 5 dizia 8
        releases e listava 10; index/od.css repetiam "48 / cinco eras").
        Fonte = união de CHANGELOG e README de Versão: o CHANGELOG não
        traz a 1.24.2 (só no README) e o README não traz a 1.42.0 (só no
        CHANGELOG) — cada um deles sozinho deixaria a guarda cega de um
        lado."""
        import re

        raiz = Path(__file__).resolve().parents[1]
        hist = (raiz / "site" / "historico.html").read_text(encoding="utf-8")
        rel = (raiz / "site" / "releases.html").read_text(encoding="utf-8")
        index = (raiz / "site" / "index.html").read_text(encoding="utf-8")
        ch = (raiz / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
        rv = (raiz / "docs" / "README_VERSAO.md").read_text(encoding="utf-8")

        # 15/12 (ordem do dono, modo "uma página por vez"): os 85 releases
        # saíram de historico.html para site/releases.html (opção 1).
        lista = re.findall(r'<span class="r-ver">([0-9.]+)</span>', rel)
        fonte = set(re.findall(r"^## \[(1\.[0-9.]+)\]", ch, re.M)) | set(
            re.findall(r"^## \[(1\.[0-9.]+)\]", rv, re.M)
        )
        # 1) nada faltando: todo release documentado está na página
        assert fonte <= set(lista), sorted(fonte - set(lista))
        # 2) lista limpa: sem repetida e em ordem crescente
        assert len(lista) == len(set(lista)), "release repetido"
        assert lista == sorted(
            lista, key=lambda s: [int(x) for x in s.split(".")]
        ), "lista fora de ordem"
        # 3) contagens da PRÓPRIA página batem com a lista real
        total = len(lista)
        assert f"Os {total} Lançamentos" in rel
        assert f"{total} releases organizados" in rel
        assert f"de v1.0.0 a v{lista[-1]}" in rel
        spans = [int(n) for n in re.findall(r"· (\d+) releases</span>", rel)]
        n_eras = rel.count('class="era-box"')
        assert len(spans) == n_eras and sum(spans) == total, (
            total,
            n_eras,
            spans,
        )
        # 4) o index anuncia o MESMO número (era a outra contagem velha)
        assert f"<div class=\"num\">{total} Lançamentos</div>" in index
        assert f"Ver os {total} releases" in index
        assert "48 Lançamentos" not in index and "48 releases" not in rel
        assert "48 releases" not in hist
        # 5) a pagina historico aponta para os releases, e nao os repete
        assert 'class="r-ver"' not in hist
        assert f'Ver os {total} lançamentos' in hist
        assert 'href="/site/releases.html"' in hist
        assert '/site/releases.html' in index

    def test_historico_nao_expoe_caminhos_do_servidor_e_abre_a_analise(
        self,
    ) -> None:
        """15/12 (ordem do dono): *"não exponha caminhos do servidor na
        internet"* + *"seria legal abrir o documento já que ele foi
        citado"*. A página citava `docs/ANALISE_AIML_NICKY.md` em texto
        (caminho interno do servidor) e não abria nada. Agora ela linka
        uma cópia pública (`/site/analise_aiml_nicky.md`) sem caminhos
        internos, e releases.html também não tem caminho interno."""
        import re

        raiz = Path(__file__).resolve().parents[1]
        caminhos = re.compile(
            r"(?:docs/|analise/AIML|core/|/home/alex)"
        )
        hist = (raiz / "site" / "historico.html").read_text(encoding="utf-8")
        rel = (raiz / "site" / "releases.html").read_text(encoding="utf-8")
        # 15/12 (2ª ordem do dono: *"abrir o arquivo MD dentro do frame
        # onde as páginas abrem"*): o link leva à página HTML no layout
        # canônico do site (menu lateral + rodapé + od.css), não ao .md cru.
        assert 'href="/site/analise_aiml_nicky.html"' in hist
        pub = raiz / "site" / "analise_aiml_nicky.html"
        assert pub.exists(), "página pública da análise ausente"
        pagina = pub.read_text(encoding="utf-8")
        for nome, html in (("historico.html", hist), ("releases.html", rel),
                           ("analise_aiml_nicky.html", pagina)):
            assert not caminhos.search(html), (nome, caminhos.search(html).group(0))
        # abre no MESMO frame das outras páginas (nav/menu, rodapé, fonte)
        assert 'id="navPanel"' in pagina
        assert '<footer class="site">' in pagina
        assert 'href="/site/od.css"' in pagina
        # 16/12 (dono: fontes para dentro, site offline): as fontes vêm do
        # servidor pelo od.css, sem Google Fonts na página.
        assert "fonts.googleapis.com" not in pagina
        assert "@font-face" in (raiz / "site" / "od.css").read_text(encoding="utf-8")
        assert 'name="viewport"' in pagina
        # conteúdo renderizado (sem markdown cru nem mojibake)
        assert "PascAlice" in pagina and "24.546" in pagina
        assert "**" not in pagina
        assert not re.search(r"Ã[¡©ª£§]", pagina), "mojibake no HTML"
        md = raiz / "site" / "analise_aiml_nicky.md"
        assert md.exists(), "cópia pública da análise ausente"
        texto = md.read_text(encoding="utf-8")
        assert not caminhos.search(texto), caminhos.search(texto).group(0)
        assert "PascAlice" in texto and "24.546" in texto

    def test_docs_de_versao_completos_e_irmãos(self) -> None:
        """CHANGELOG e README de Versão são IRMÃOS desde a nota de
        12/09 ("toda entrega registra aqui ALÉM do README de Versão").

        Trava a classe de defeito que os dois documentos tinham em
        20/10: não era corpo faltando, era CABEÇALHO engolido — o
        CHANGELOG trazia o corpo da 1.24.2 solto (sem `## [1.24.2]`) e o
        README trazia o da 1.42.0 solto (sem `## [1.42.0]`), o mesmo
        bug do `## [1.31.0]` engolido achado em 16/10. Os dois batem
        cabeça a cabeça, e o topo dos dois precisa ser a versão corrente
        (senão o release existe mas ninguém registrou em lugar nenhum)."""
        import re

        from core.capabilities import OD_VERSION

        raiz = Path(__file__).resolve().parents[1]
        ch = (raiz / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
        rv = (raiz / "docs" / "README_VERSAO.md").read_text(encoding="utf-8")
        secoes_ch = set(re.findall(r"^## \[(1\.[0-9.]+)\]", ch, re.M))
        secoes_rv = set(re.findall(r"^## \[(1\.[0-9.]+)\]", rv, re.M))
        assert secoes_ch == secoes_rv, (
            f"só no CHANGELOG: {sorted(secoes_ch - secoes_rv)} · "
            f"só no README: {sorted(secoes_rv - secoes_ch)}"
        )
        chave = lambda s: [int(x) for x in s.split(".")]
        assert max(secoes_ch, key=chave) == OD_VERSION, (
            "o topo dos documentos de versão não é a versão corrente"
        )
        # e nenhuma das duas seções pode estar órfã de cabeçalho: a
        # versão corrente precisa aparecer como `## [x.y.z]` nos dois
        assert f"## [{OD_VERSION}]" in ch and f"## [{OD_VERSION}]" in rv


# ===========================================================================
# Páginas internas do dono — site_admin/ (2026-10-10)
# ===========================================================================

class TestPaginasInternasDoDono:
    """As páginas do Google saíram de /site/ e agora exigem conta de dono.

    Motivo (auditoria de segurança do site, 2026-10-10): /site/google_auth.html
    e /site/google_apis.html eram alcançáveis SEM credencial — inclusive pelo
    Funnel público — e continham o IP da rede local (192.168.0.250), instruções
    de scp/ssh, o número do projeto Google, o client_id OAuth e o caminho do
    token. Este teste trava as duas metades da correção: o vazamento sumiu do
    site público, e o acesso interno continua funcionando para o dono.
    """

    def _dono_e_comum(self, serve, tmp_path: Path):
        """Sobe o servidor com dono + conta comum, e devolve os dois tokens."""
        from integrations.api.auth import UserStore
        db = Database(tmp_path / "roles.db")
        store = UserStore(db)
        store.register("comum", "comum@example.com", "senha-comum-123")
        store.register("dono", "dono@example.com", "senha-dono-123")
        cfg = APIConfig(
            port=0, rate_limit_max=0, user_store=store,
            owner_username="dono",
            site_dir=str(Path("site").resolve()),
        )
        srv = serve(None, config=cfg)
        toks = {}
        for u in ("dono", "comum"):
            _s, body, _h = _request(
                srv.bound_port, "POST", "/auth/login",
                body={"username": u, "password": f"senha-{u}-123"},
            )
            assert _s == 200, body
            toks[u] = _json_response((_s, body, _h))["token"]
        return srv, toks

    def test_vazamento_sumiu_do_site_publico(self, serve, tmp_path: Path,
                                             monkeypatch) -> None:
        """Sem credencial nenhuma, as duas páginas antigas não existem mais."""
        monkeypatch.chdir(Path(__file__).resolve().parents[1])
        from integrations.api.auth import UserStore
        db = Database(tmp_path / "roles.db")
        store = UserStore(db)
        store.register("dono", "dono@example.com", "senha-dono-123")
        cfg = APIConfig(
            port=0, rate_limit_max=0, user_store=store,
            owner_username="dono",
            site_dir=str(Path("site").resolve()),
        )
        srv = serve(None, config=cfg)
        for antiga in ("/site/google_auth.html", "/site/google_apis.html"):
            status, _, _ = _request(srv.bound_port, "GET", antiga)
            assert status == 404, f"{antiga} ainda é pública"

    def test_dono_abre_pela_query_sem_header(self, serve, tmp_path: Path,
                                             monkeypatch) -> None:
        """O navegador navega sem header: o dono abre com ?t=<token>.

        É o caminho real do painel — o /admin monta o link já com o token da
        sessão guardada no navegador.
        """
        monkeypatch.chdir(Path(__file__).resolve().parents[1])
        srv, toks = self._dono_e_comum(serve, tmp_path)
        status, body, _ = _request(
            srv.bound_port, "GET",
            "/admin/google/auth?t=" + toks["dono"],
        )
        assert status == 200
        assert b"Autorizar o Google" in body
        status, body, _ = _request(
            srv.bound_port, "GET",
            "/admin/google/apis?t=" + toks["dono"],
        )
        assert status == 200
        assert b"Habilitar as APIs" in body

    def test_conta_comum_e_anonimo_negados(self, serve, tmp_path: Path,
                                           monkeypatch) -> None:
        """Conta comum não é o dono → 403; sem token → 401."""
        monkeypatch.chdir(Path(__file__).resolve().parents[1])
        srv, toks = self._dono_e_comum(serve, tmp_path)
        # Conta comum, mesmo com sessão válida: 403 (não é o dono).
        status, _, _ = _request(
            srv.bound_port, "GET",
            "/admin/google/auth?t=" + toks["comum"],
        )
        assert status == 403
        # Sem token algum: 401.
        status, _, _ = _request(srv.bound_port, "GET", "/admin/google/auth")
        assert status == 401
        # Token inventado: 401.
        status, _, _ = _request(
            srv.bound_port, "GET", "/admin/google/auth?t=token-inventado"
        )
        assert status == 401

    def test_legado_e_administrativo_e_nao_publico(self, serve, tmp_path: Path,
                                                   monkeypatch) -> None:
        """16/12/2026 (ordem do dono: *"legado é administrativo e não
        público"*): o Legado saiu de site/ e mora em site_admin/; a rota
        /legado (e o markdown /legado/consolidado.md) exigem sessão de
        ADMIN — anônimo cai no login, conta comum cai no /site, admin vê.
        O endereço antigo /site/legado.html deixa de existir (404)."""
        import urllib.error
        import urllib.request

        class _SemRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                return None

        abre = urllib.request.build_opener(_SemRedirect)

        def pedir(rota: str, token: str = ""):
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}{rota}", method="GET")
            if token:
                req.add_header("Authorization", "Bearer " + token)
            try:
                with abre.open(req, timeout=10) as r:
                    return r.status, r.read(), dict(r.headers)
            except urllib.error.HTTPError as exc:
                return exc.code, exc.read(), dict(exc.headers)

        monkeypatch.chdir(Path(__file__).resolve().parents[1])
        srv, toks = self._dono_e_comum(serve, tmp_path)
        port = srv.bound_port
        # endereço antigo: 404 para todo mundo
        for alvo in ("/site/legado.html", "/site/legado_consolidado.md"):
            st, _, _ = _request(port, "GET", alvo)
            assert st == 404, f"{alvo} ainda é público"
        # rotas administrativas
        for rota in ("/legado", "/legado/consolidado.md"):
            st, _, h = pedir(rota)
            assert st == 302, f"{rota} deveria redirecionar o anônimo"
            assert h.get("location", h.get("Location")) == "/chat?next=/legado", h
            st, _, h = pedir(rota, toks["comum"])
            assert st == 302, f"{rota} deveria fechar a conta comum"
            assert h.get("location", h.get("Location")) == "/site", h
            st, body, _ = _request(
                port, "GET", rota,
                headers={"Authorization": "Bearer " + toks["dono"]})
            assert st == 200, f"{rota} deveria abrir para o admin"
            if rota == "/legado":
                assert b"Consolida" in body and b"legado_consolidado" not in body
                assert "/legado/consolidado.md".encode() in body
            else:
                assert b"Legado Omega Drakon" in body
        # o /chat devolve o ?next=/legado depois do login (allowlist)
        _s, js, _h = _request(port, "GET", "/chat")
        assert b'proximo === "/legado"' in js
        assert b'proximoBoot === "/legado"' in js

    def test_documentos_md_paginas_so_do_dono(self, serve, tmp_path: Path,
                                               monkeypatch) -> None:
        """29/12/2026 (dono: *"vamos ajustar a pagina legado. quem pode ver
        ela alem de mim já que expoe caminhos do sistema ... gera as paginas
        para abrir os arquivos MD"*): o Legado é só da conta do dono (gate
        `_dono_gate`, não o papel admin) e as páginas de leitura dos .md
        (/legado/docs e /legado/md/{file}) seguem a MESMA régua. Anônimo
        cai no login, conta comum cai no /site, só o dono lê. Caminho fora
        da allowlist ou com `..` é 404."""
        import urllib.error
        import urllib.request

        class _SemRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                return None

        abre = urllib.request.build_opener(_SemRedirect)

        def pedir(rota: str, token: str = ""):
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}{rota}", method="GET")
            if token:
                req.add_header("Authorization", "Bearer " + token)
            try:
                with abre.open(req, timeout=10) as r:
                    return r.status, r.read(), dict(r.headers)
            except urllib.error.HTTPError as exc:
                return exc.code, exc.read(), dict(exc.headers)

        monkeypatch.chdir(Path(__file__).resolve().parents[1])
        srv, toks = self._dono_e_comum(serve, tmp_path)
        port = srv.bound_port
        for rota in ("/legado/docs", "/legado/md/docs/LEGADO_CONSOLIDADO.md"):
            st, _, h = pedir(rota)
            assert st == 302, f"{rota} deveria redirecionar o anônimo"
            assert h.get("location", h.get("Location")).startswith(
                "/chat?next=/legado"), h
            st, _, h = pedir(rota, toks["comum"])
            assert st == 302, f"{rota} deveria fechar a conta comum"
            assert h.get("location", h.get("Location")) == "/site", h
        # índice: só o dono vê, e lista os .md do projeto
        st, body, _ = pedir("/legado/docs", toks["dono"])
        assert st == 200
        assert b"Documentos MD do projeto" in body
        assert b"CHANGELOG.md" in body
        assert b"/legado/md/docs/CHANGELOG.md" in body
        assert b'name="robots"' in body and b"noindex" in body
        assert b'src="/site/admin.js"' in body
        # documento renderizado (título virou <h1>, markdown virou HTML)
        st, body, _ = pedir(
            "/legado/md/docs/LEGADO_CONSOLIDADO.md", toks["dono"])
        assert st == 200
        assert b"<h1" in body and b"Legado Omega Drakon" in body
        assert b"<table" in body and b"<code" in body
        assert b"/legado/docs" in body  # volta para o índice
        # allowlist de pastas + trava de path traversal
        for ruim in (
            "/legado/md/data/od.db",
            "/legado/md/docs/nao_existe.md",
            "/legado/md/docs/%2e%2e/%2e%2e/.env",
            "/legado/md/.env",
            "/legado/md/.git/config",
        ):
            st, _, _ = pedir(ruim, toks["dono"])
            assert st == 404, f"{ruim} deveria ser 404 (veio {st})"
        # a página Legado aponta para o visualizador
        st, body, _ = pedir("/legado", toks["dono"])
        assert st == 200
        assert b"/legado/docs" in body
        assert b"/legado/md/docs/CHANGELOG.md" in body
        # o /chat devolve o ?next das páginas de MD depois do login
        _s, js, _h = _request(port, "GET", "/chat")
        assert b'proximo.startsWith("/legado/")' in js
        assert b'proximoBoot.startsWith("/legado/")' in js

    def test_marketplace_e_administrativo_e_nao_publico(self, serve,
                                                        tmp_path: Path,
                                                        monkeypatch) -> None:
        """16/12/2026 (ordem do dono: *"se marketplace é admin, esta no
        local errado, transfira para a cessão admin"*): o Marketplace saiu
        de site/ e mora em site_admin/; a rota /marketplace exige sessão
        de ADMIN — anônimo cai no login, conta comum cai no /site, admin
        vê. O endereço antigo /site/marketplace.html deixa de existir."""
        import urllib.error
        import urllib.request

        class _SemRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                return None

        abre = urllib.request.build_opener(_SemRedirect)

        def pedir(rota: str, token: str = ""):
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}{rota}", method="GET")
            if token:
                req.add_header("Authorization", "Bearer " + token)
            try:
                with abre.open(req, timeout=10) as r:
                    return r.status, r.read(), dict(r.headers)
            except urllib.error.HTTPError as exc:
                return exc.code, exc.read(), dict(exc.headers)

        monkeypatch.chdir(Path(__file__).resolve().parents[1])
        srv, toks = self._dono_e_comum(serve, tmp_path)
        port = srv.bound_port
        # endereço antigo: 404 para todo mundo
        st, _, _ = _request(port, "GET", "/site/marketplace.html")
        assert st == 404, "marketplace ainda está no site público"
        # rota administrativa
        st, _, h = pedir("/marketplace")
        assert st == 302, "marketplace deveria redirecionar o anônimo"
        assert h.get("location", h.get("Location")) == "/chat?next=/marketplace", h
        st, _, h = pedir("/marketplace", toks["comum"])
        assert st == 302, "marketplace deveria fechar a conta comum"
        assert h.get("location", h.get("Location")) == "/site", h
        st, body, _ = _request(
            port, "GET", "/marketplace",
            headers={"Authorization": "Bearer " + toks["dono"]})
        assert st == 200, "marketplace deveria abrir para o admin"
        assert b"Plugin Marketplace" in body
        assert b'name="robots"' in body and b"noindex" in body
        # (o catálogo abrindo com a SESSÃO do admin está coberto em
        # TestMarketplaceLigadoNaAPI::test_catalogo_abre_com_sessao_do_admin)
        # o /chat devolve o ?next=/marketplace depois do login (allowlist)
        _s, js, _h = _request(port, "GET", "/chat")
        assert b'proximo === "/marketplace"' in js
        assert b'proximoBoot === "/marketplace"' in js

    def test_dev_local_sem_auth_continua_aberto(self, serve,
                                                tmp_path: Path) -> None:
        """Sem UserStore e sem OD_API_KEY a auth está desligada (dev local)."""
        cfg = APIConfig(
            port=0, rate_limit_max=0,
            site_dir=str(Path("site").resolve()),
        )
        srv = serve(None, config=cfg)
        status, _, _ = _request(srv.bound_port, "GET", "/admin/google/auth")
        assert status == 200


class TestEstacaoMeteorologicaAPI:
    """Estação meteorológica (01/01/2027): card do tempo → /estacao.

    O card do tempo nos dois heróis (/dashboard e /admin) vira link para a
    página própria, que mostra os dados e gráficos de `estacao_leituras`.
    Página e API são gated por sessão (anônimo → login / 401).
    """

    def _servidor(self, serve, tmp_path: Path):
        from integrations.api.auth import UserStore
        from tools import estacao_coletar as ec

        db = Database(tmp_path / "estacao-api.db")
        store = UserStore(db)
        store.register("dono", "dono@example.com", "senha-dono-123")
        ec.registrar_leitura_esp(
            db, "esp32-01", temperatura_c=24.5, umidade_pct=55.0,
            ts="2027-01-02T12:00:00+00:00")
        ec.registrar_leitura_esp(
            db, "esp32-01", temperatura_c=25.0, umidade_pct=55.0,
            ts="2027-01-02T12:10:00+00:00")
        cfg = APIConfig(
            port=0, rate_limit_max=0, user_store=store,
            owner_username="dono", database=db,
        )
        srv = serve(None, config=cfg)
        _s, body, _h = _request(
            srv.bound_port, "POST", "/auth/login",
            body={"username": "dono", "password": "senha-dono-123"},
        )
        assert _s == 200, body
        token = _json_response((_s, body, _h))["token"]
        return srv, token

    def test_card_do_tempo_e_link_para_estacao(self, serve, tmp_path) -> None:
        srv, _ = self._servidor(serve, tmp_path)
        for rota in ("/dashboard", "/admin"):
            status, body, _h = _request(srv.bound_port, "GET", rota)
            html = body.decode("utf-8", "replace")
            assert status == 200
            assert 'class="od-vivo od-vivo-link" href="/estacao"' in html, rota
            assert (html.index('href="/estacao"')
                    < html.index('id="odTempo"')
                    < html.index('id="odSaude"')), rota

    def test_pagina_e_api_exigem_sessao_e_mostram_dados(
            self, serve, tmp_path, monkeypatch) -> None:
        import urllib.error
        import urllib.request

        class _SemRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                return None

        srv, token = self._servidor(serve, tmp_path)
        port = srv.bound_port
        # anônimo: API 401; página 302 para o login com ?next=/estacao
        st, body, _h = _request(port, "GET", "/api/estacao/dados")
        assert st == 401 and _json_response((st, body, _h))["error"] == "login_necessario"
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/estacao", method="GET")
        try:
            with urllib.request.build_opener(_SemRedirect).open(req, timeout=10):
                assert False, "deveria redirecionar"
        except urllib.error.HTTPError as exc:
            assert exc.code == 302
            assert exc.headers.get("Location") == "/chat?next=/estacao"
        # com sessão: página com gráficos e API com as leituras
        st, body, _h = _request(
            port, "GET", "/estacao",
            headers={"Authorization": "Bearer " + token})
        html = body.decode("utf-8", "replace")
        assert st == 200
        for marca in ("grafTemp", "grafUmidade", "grafPressao", "grafVento",
                      "/api/estacao/dados", "/site/admin.js"):
            assert marca in html, marca
        st, body, _h = _request(
            port, "GET", "/api/estacao/dados",
            headers={"Authorization": "Bearer " + token})
        data = _json_response((st, body, _h))
        assert st == 200 and data["ok"] is True
        assert data["total"] == 2
        assert data["atual"]["temperatura_c"] == 25.0
        assert [p["temperatura_c"] for p in data["pontos"]] == [24.5, 25.0]


# ===========================================================================
# /app/version — contrato da auto-atualização do app (v1.7.0)
# ===========================================================================

class TestAPIAppVersion:
    """GET /app/version — sem auth, aponta para o APK publicado em site/.

    Hermético: usa site_dir=tmp_path em vez do site/ real do repo.
    """

    def _cfg(self, tmp_path: Path, **kwargs) -> APIConfig:
        return APIConfig(
            port=0, rate_limit_max=0, site_dir=str(tmp_path), **kwargs
        )

    def test_app_version_public_and_payload(self, serve, tmp_path: Path) -> None:
        """Sem chave nenhuma: ok, versão do sistema e version_code do APK."""
        apk = tmp_path / "OmegaDrakon.apk"
        apk.write_bytes(b"PK\x03\x04" + b"x" * 4096)
        srv = serve(None, config=self._cfg(tmp_path))
        status, body, headers = _request(srv.bound_port, "GET", "/app/version")
        data = _json_response((status, body, headers))
        assert status == 200
        assert data["ok"] is True
        assert data["version"] == OD_VERSION
        assert data["version_code"] == _APP_VERSION_CODE
        assert data["apk"] == "/site/OmegaDrakon.apk"
        assert data["size"] == apk.stat().st_size
        assert len(data["sha256"]) == 64  # hex SHA-256

    def test_app_version_matches_published_apk(self, serve, tmp_path: Path) -> None:
        """sha256/size descrevem EXATAMENTE o binário que /site/ entregar —
        é o que permite ao app conferir o download antes de instalar."""
        import hashlib

        payload = b"PK\x03\x04" + bytes(range(256)) * 1024  # 256 KB
        (tmp_path / "OmegaDrakon.apk").write_bytes(payload)
        srv = serve(None, config=self._cfg(tmp_path))
        port = srv.bound_port
        _, body, _ = _request(port, "GET", "/app/version")
        data = _json_response((_, body, _))
        status, got, _ = _request(port, "GET", "/site/OmegaDrakon.apk")
        assert status == 200 and got == payload
        assert data["size"] == len(payload)
        assert data["sha256"] == hashlib.sha256(payload).hexdigest()

    def test_app_version_cacheia_hash_e_invalida_por_mtime(
        self, serve, tmp_path: Path, monkeypatch
    ) -> None:
        """F3 (10/11): /app/version re-hashava ~70 MB por chamada (p50 174 ms).

        O cache vale por (mtime_ns, tamanho) e é refeito quando o APK muda —
        o app confia no sha256 para instalar, então stale não é opção.
        """
        import os
        import time

        from integrations.api import server as server_mod

        apk = tmp_path / "OmegaDrakon.apk"
        apk.write_bytes(b"PK\x03\x04" + b"y" * 4096)
        contagem = {"n": 0}
        original = server_mod._hash_apk

        def _contando(caminho):
            contagem["n"] += 1
            return original(caminho)

        monkeypatch.setattr(server_mod, "_hash_apk", _contando)
        srv = serve(None, config=self._cfg(tmp_path))
        port = srv.bound_port
        for _ in range(3):
            status, body, headers = _request(port, "GET", "/app/version")
            assert status == 200
            assert len(_json_response((status, body, headers))["sha256"]) == 64
        assert contagem["n"] == 1, "o hash deve ser reaproveitado entre requests"

        # Republicação: conteúdo e mtime mudam → próximo request recalcula.
        apk.write_bytes(b"PK\x03\x04" + b"z" * 4096)
        futuro = time.time() + 10
        os.utime(apk, (futuro, futuro))
        status, body, headers = _request(port, "GET", "/app/version")
        assert status == 200
        assert contagem["n"] == 2
        import hashlib
        assert _json_response((status, body, headers))["sha256"] == (
            hashlib.sha256(apk.read_bytes()).hexdigest()
        )

    def test_app_version_without_apk(self, serve, tmp_path: Path) -> None:
        """Sem APK publicado, o endpoint responde o básico (sem size/sha)."""
        srv = serve(None, config=self._cfg(tmp_path))
        status, body, headers = _request(srv.bound_port, "GET", "/app/version")
        data = _json_response((status, body, headers))
        assert status == 200 and data["ok"] is True
        assert "size" not in data and "sha256" not in data

    def test_app_version_public_under_auth_all(self, serve, tmp_path: Path) -> None:
        """auth_all (produção): o app consulta /app/version SEM credencial
        no boot — deve continuar 200 (mesma natureza do /site public).
        Bug que este teste fixa: no deploy real de 2026-09-27 a rota dava
        401 e a auto-atualização morria calada."""
        (tmp_path / "OmegaDrakon.apk").write_bytes(b"PK\x03\x04" + b"x" * 64)
        cfg = self._cfg(tmp_path, api_key="segredo123", auth_all=True)
        srv = serve(None, config=cfg)
        status, body, headers = _request(srv.bound_port, "GET", "/app/version")
        data = _json_response((status, body, headers))
        assert status == 200, (
            "/app/version deve ser público mesmo com auth_all — o app "
            "checa atualização antes de ter credencial\n" + body
        )
        assert data["ok"] is True
        assert data["version_code"] == _APP_VERSION_CODE
        # Com a chave continua 200 (contrato não muda para quem tem credencial).
        status, _, _ = _request(
            srv.bound_port,
            "GET",
            "/app/version",
            headers={"X-API-Key": "segredo123"},
        )
        assert status == 200


class TestAPISiteCache:
    """Cache da landing (site demorava para carregar às vezes — v1.7.0).

    HTML: ETag + max-age=60 com revalidação If-None-Match → 304 barato.
    APK: no-store (download sempre completo, sem cache parcial).
    """

    def test_html_etag_and_304(self, serve, tmp_path: Path) -> None:
        (tmp_path / "index.html").write_text("<h1>OD</h1>", encoding="utf-8")
        srv = serve(None, config=APIConfig(
            port=0, rate_limit_max=0, site_dir=str(tmp_path)
        ))
        port = srv.bound_port
        _, _, headers = _request(port, "GET", "/site")
        etag = headers.get("ETag", "")
        assert etag, "HTML sem ETag — navegador baixa a landing inteira de novo"
        assert headers.get("Cache-Control", "") == "max-age=60"
        status, _, _ = _request(
            port, "GET", "/site", headers={"If-None-Match": etag}
        )
        assert status == 304, "ETag válido deve dar 304 (landing abre na hora)"

    def test_html_etag_changes_when_file_changes(self, serve, tmp_path: Path) -> None:
        """Deploy novo (mtime/size mudam) → ETag nova → cliente rebaixa."""
        (tmp_path / "index.html").write_text("<h1>v1</h1>", encoding="utf-8")
        srv = serve(None, config=APIConfig(
            port=0, rate_limit_max=0, site_dir=str(tmp_path)
        ))
        port = srv.bound_port
        _, _, h1 = _request(port, "GET", "/site")
        etag1 = h1.get("ETag", "")
        # Depois de 60s o mtime fica idêntico → força uma diferença de tamanho.
        (tmp_path / "index.html").write_text(
            "<h1>v2 agora com conteudo maior</h1>", encoding="utf-8"
        )
        _, _, h2 = _request(port, "GET", "/site")
        assert h2.get("ETag", "") != etag1

    def test_apk_stays_no_store(self, serve, tmp_path: Path) -> None:
        """APK NÃO é cacheado: download de atualização sempre completo."""
        (tmp_path / "OmegaDrakon.apk").write_bytes(b"PK\x03\x04")
        srv = serve(None, config=APIConfig(
            port=0, rate_limit_max=0, site_dir=str(tmp_path)
        ))
        _, _, headers = _request(
            srv.bound_port, "GET", "/site/OmegaDrakon.apk"
        )
        assert headers.get("Cache-Control", "") == "no-store"


# ===========================================================================
# Auth — API Key via X-API-Key
# ===========================================================================

class TestAPIAuth:
    """Proteção dos endpoints operacionais (mesma semântica do legado)."""

    def test_protected_without_key_rejected(self, serve, tmp_path: Path) -> None:
        cfg = APIConfig(port=0, api_key="segredo123", rate_limit_max=0)
        srv = serve(make_orch(tmp_path), config=cfg)
        status, body, _ = _request(
            srv.bound_port, "POST", "/message",
            body={"user_id": "alex", "text": "oi"},
        )
        data = _json_response((status, body, _))
        assert status == 401 and data["error"] == "unauthorized"

    def test_wrong_key_rejected_correct_accepted(self, serve, tmp_path: Path) -> None:
        cfg = APIConfig(port=0, api_key="segredo123", rate_limit_max=0)
        srv = serve(make_orch(tmp_path), config=cfg)
        port = srv.bound_port
        status, _, _ = _request(port, "GET", "/llms", api_key="errada")
        assert status == 401
        status, body, _ = _request(port, "GET", "/llms", api_key="segredo123")
        assert status == 200
        data = _json_response((status, body, _))
        assert data["llms"] == [{"position": 0, "name": "echo",
                                 "kind": "RecordingProvider"}]

    def test_public_endpoints_need_no_key(self, serve, tmp_path: Path) -> None:
        cfg = APIConfig(port=0, api_key="segredo123", rate_limit_max=0)
        srv = serve(make_orch(tmp_path), config=cfg)
        status, _, _ = _request(srv.bound_port, "GET", "/health")
        assert status == 200

    def test_no_key_configured_means_open(self, serve, tmp_path: Path) -> None:
        # Auth desligada: config sem api_key (dev local explícito)
        srv = serve(make_orch(tmp_path), config=APIConfig(port=0, rate_limit_max=0))
        status, _, _ = _request(
            srv.bound_port, "POST", "/message",
            body={"user_id": "alex", "text": "oi"},
        )
        assert status == 200


# ===========================================================================
# Rate limit por IP
# ===========================================================================

class TestAPIRateLimit:
    """Janela deslizante por IP; config 0 desliga."""

    def test_429_after_limit(self, serve, tmp_path: Path) -> None:
        cfg = APIConfig(port=0, rate_limit_max=3, rate_window_s=60.0)
        srv = serve(make_orch(tmp_path), config=cfg)
        port = srv.bound_port
        for _ in range(3):
            assert _request(port, "GET", "/health")[0] == 200
        status, body, _ = _request(port, "GET", "/health")
        data = _json_response((status, body, _))
        assert status == 429
        assert data["error"] == "rate_limited"
        assert data["retry_after_s"] >= 1

    def test_navegar_nunca_cai_no_limiter(self, serve, tmp_path: Path) -> None:
        """Reporte do dono (17/10): páginas abrindo como rate_limited e
        precisando de F5 até a janela deslizar. Um abrir de /dashboard
        custa ~10 requests (HTML, ícones, auth, dados, chip do herói) —
        shells de página, assets do /site e /app/version NÃO consomem o
        orçamento; o limite segue firme no que faz trabalho de verdade
        (/health com probes ao vivo continua contado)."""
        cfg = APIConfig(port=0, rate_limit_max=3, rate_window_s=60.0)
        srv = serve(make_orch(tmp_path), config=cfg)
        port = srv.bound_port
        for _ in range(12):  # quatro "aberturas de página" completas
            assert _request(port, "GET", "/dashboard")[0] == 200
            assert _request(port, "GET", "/app/version")[0] == 200
            assert _request(port, "GET", "/site/index.html")[0] in (200, 404)
        # o que continua contado: /health (roda os checks ao vivo)
        for _ in range(3):
            assert _request(port, "GET", "/health")[0] == 200
        assert _request(port, "GET", "/health")[0] == 429

    def test_auth_me_nao_cai_no_limiter_e_painel_nao_pede_senha(
        self, serve, tmp_path: Path
    ) -> None:
        """27/12 (dono: *"o admin pedindo senha direto"* com "rate_limited"):
        o GET /auth/me é a verificação de sessão de TODA página; quando ele
        caía no 429, o whoAmI do /admin e do /dashboard achava que era falta
        de login e mandava para /chat (tela de senha). /auth/me fica isento;
        /health segue contado (contrato acima). O whoAmI só redireciona em
        401/403 e o chat traduz o código "rate_limited"."""
        from integrations.api import server as _server
        from integrations.api.auth import UserStore

        store = UserStore(Database(tmp_path / "roles.db"))
        store.register("dono", "dono@example.com", "senha-dono-123")
        cfg = APIConfig(port=0, rate_limit_max=3, rate_window_s=60.0,
                        user_store=store, owner_username="dono")
        srv = serve(make_orch(tmp_path), config=cfg)
        port = srv.bound_port
        for _ in range(10):
            assert _request(port, "GET", "/auth/me")[0] == 401  # sem token
        for _ in range(3):
            assert _request(port, "GET", "/health")[0] == 200
        assert _request(port, "GET", "/health")[0] == 429
        for pagina in (_server._ADMIN_PAGE_HTML, _server._DASHBOARD_PAGE_HTML):
            assert "if (resp.status === 401 || resp.status === 403)" in pagina
            assert 'if (!resp.ok) { location.href = "/chat"; return null; }' not in pagina
        chat = _server._CHAT_PAGE_HTML
        assert "function textoErro(msg)" in chat
        assert 'Muitas mensagens em pouco tempo' in chat
        assert "reject(new Error(frame.message || \"erro\"))" in chat

    def test_rate_limit_disabled(self, serve, tmp_path: Path) -> None:
        cfg = APIConfig(port=0, rate_limit_max=0)
        srv = serve(make_orch(tmp_path), config=cfg)
        port = srv.bound_port
        for _ in range(50):
            assert _request(port, "GET", "/health")[0] == 200

    def test_limits_are_per_server(self, serve, tmp_path: Path) -> None:
        # Buckets por instância: servidor sem limite não herda 429 do outro
        strict = serve(
            make_orch(tmp_path), config=APIConfig(port=0, rate_limit_max=2)
        )
        open_srv = serve(
            make_orch(tmp_path), config=APIConfig(port=0, rate_limit_max=0)
        )
        for _ in range(3):
            _request(strict.bound_port, "GET", "/health")
        assert _request(open_srv.bound_port, "GET", "/health")[0] == 200


# ===========================================================================
# POST /message — pipeline sobre o Orchestrator
# ===========================================================================

class TestAPIMessage:
    """Validação e roteamento do pipeline completo."""

    def _send(self, srv: APIServer, body: dict) -> dict:
        status, resp, _ = _request(
            srv.bound_port, "POST", "/message", body=body
        )
        data = _json_response((status, resp, _))
        return {**data, "_status": status}

    def test_missing_fields_rejected(self, serve, tmp_path: Path) -> None:
        srv = serve(make_orch(tmp_path))
        port = srv.bound_port
        assert _json_response(_request(port, "POST", "/message",
                                       body={"text": "oi"}))["error"] == \
            "user_id_obrigatorio"
        assert _json_response(_request(port, "POST", "/message",
                                       body={"user_id": "alex"}))["error"] == \
            "text_obrigatorio"

    def test_unknown_profile_rejected(self, serve, tmp_path: Path) -> None:
        srv = serve(make_orch(tmp_path))
        data = self._send(srv, {"user_id": "alex", "text": "oi",
                                "profile": "fantasma"})
        assert data["_status"] == 400
        assert "perfil_desconhecido" in data["error"]

    def test_message_runs_pipeline(self, serve, tmp_path: Path) -> None:
        srv = serve(make_orch(tmp_path))
        data = self._send(srv, {"user_id": "alex", "text": "pergunta única 1"})
        assert data["_status"] == 200
        assert data["ok"] is True
        assert data["route"] == "llm"
        assert data["message"] == "resposta-od"
        assert data["profile"] == DEFAULT_PROFILE  # padrão guardian
        assert "latency_ms" in data

    def test_message_alias_message_and_implicit_user_id(
        self, serve, tmp_path: Path
    ) -> None:
        """Compat v1.2.0 (app Android): {"message": ...} vira text e
        user_id ausente vira 'app'."""
        srv = serve(make_orch(tmp_path))
        data = self._send(srv, {"message": "pergunta única alias"})
        assert data["_status"] == 200
        assert data["message"] == "resposta-od"
        assert data["user_id"] == "app"

    def test_message_explicit_fields_win_over_alias(
        self, serve, tmp_path: Path
    ) -> None:
        """text/user_id explícitos têm precedência sobre o alias."""
        srv = serve(make_orch(tmp_path))
        data = self._send(
            srv,
            {"text": "pergunta única explícita", "message": "ignorado",
             "user_id": "alex"},
        )
        assert data["_status"] == 200
        assert data["message"] == "resposta-od"
        assert data["user_id"] == "alex"

    def test_second_identical_message_hits_cache(self, serve, tmp_path: Path) -> None:
        srv = serve(make_orch(tmp_path))
        first = self._send(srv, {"user_id": "alex", "text": "pergunta única 2"})
        second = self._send(srv, {"user_id": "alex", "text": "pergunta única 2"})
        assert first["route"] == "llm"
        assert second["route"] == "cache" and second["cached"] is True

    def test_profile_and_system_prompt_passed(self, serve, tmp_path: Path) -> None:
        srv = serve(make_orch(tmp_path))
        data = self._send(srv, {"user_id": "alex", "text": "pergunta única 3",
                                "profile": "luma"})
        assert data["_status"] == 200
        assert data["profile"] == "luma"
        history = srv.orchestrator.history
        assert history is not None
        assert history.get_history("alex", "luma")  # persistida sob luma

    def test_auto_profile_resolves_by_domain(self, serve, tmp_path: Path) -> None:
        """Modo auto: o perfil é detectado pelo DOMÍNIO do texto (Plêiade).
        Religião → nyx; texto sem domínio mapeado → guardian."""
        srv = serve(make_orch(tmp_path))
        data = self._send(srv, {"user_id": "alex", "text": "pergunta única 4",
                                "profile": "auto"})
        assert data["profile"] == DEFAULT_PROFILE  # sem domínio → guardian
        reli = self._send(srv, {"user_id": "alex",
                                "text": "explique a mitologia grega para mim 742",
                                "profile": "auto"})
        assert reli["_status"] == 200
        assert reli["profile"] == "nyx"

    def test_user_isolation_in_history(self, serve, tmp_path: Path) -> None:
        srv = serve(make_orch(tmp_path))
        self._send(srv, {"user_id": "alex", "text": "pergunta única 5"})
        self._send(srv, {"user_id": "bia", "text": "pergunta única 6"})
        history = srv.orchestrator.history
        assert history is not None
        assert history.get_history("alex", "guardian")
        assert history.get_history("bia", "guardian")


# ===========================================================================
# History e Memory (RAG)
# ===========================================================================

class TestAPIHumanLoopDecision:
    """POST /api/v1/chat/decision — aprovação de turno pausado."""

    @staticmethod
    def _post(srv: APIServer, body: dict) -> tuple[int, dict]:
        status, resp, _ = _request(
            srv.bound_port, "POST", "/api/v1/chat/decision", body=body
        )
        return status, json.loads(resp.decode("utf-8"))

    def test_validacao(self, serve, tmp_path: Path) -> None:
        srv = serve(make_orch(tmp_path))
        status, data = self._post(srv, {})
        assert status == 400 and data["error"] == "thread_id_obrigatorio"
        status, data = self._post(srv, {"thread_id": "x"})
        assert status == 400 and data["error"] == "decision_obrigatoria"
        status, data = self._post(
            srv, {"thread_id": "x", "decision": "talvez"}
        )
        assert status == 400 and "decision_invalida" in data["error"]

    def test_grafo_desligado_devolve_409(
        self, serve, tmp_path: Path, monkeypatch
    ) -> None:
        monkeypatch.delenv("OD_ORCHESTRATOR_GRAPH", raising=False)
        srv = serve(make_orch(tmp_path))
        status, data = self._post(
            srv, {"thread_id": "alex:s:1", "decision": "sim"}
        )
        assert status == 409 and "Grafo" in data["error"]

    def test_cancelar_turno_pausado(
        self, serve, tmp_path: Path, monkeypatch
    ) -> None:
        monkeypatch.setenv("OD_ORCHESTRATOR_GRAPH", "1")
        monkeypatch.setenv(
            "OD_GRAPH_CHECKPOINT_DB", str(tmp_path / "ck.db")
        )
        orch = make_orch(tmp_path)
        thread_id = "alex:api:prova"
        orch._obter_graph_saver().put(
            thread_id,
            3,
            {
                "user_id": "alex", "profile": "guardian",
                "session_id": "api:prova", "role": "admin",
                "text": "liga a luz", "system_prompt": "",
                "persist": False, "extra_history": None,
                "route": "llm", "message": "", "llm_used": "",
                "prompt": "", "terminal": False,
                "pending_human_input": {
                    "acao": "ha_device_control",
                    "params": {"entity_id": "switch.x", "on": True},
                },
                "steps": ["select_tools"],
            },
            ["human_loop"],
        )
        srv = serve(orch)

        status, data = self._post(
            srv, {"thread_id": thread_id, "decision": "nao"}
        )

        assert status == 200
        assert data["decision"] == "cancelar"
        assert "cancelada" in data["message"].lower()
        assert data["pending_human_input"] is None

    def test_aprovacao_expirada_nao_executa(
        self, serve, tmp_path: Path, monkeypatch
    ) -> None:
        """Passado o OD_HUMAN_APPROVAL_TTL, o "sim" atrasado não executa nada."""
        import time

        monkeypatch.setenv("OD_ORCHESTRATOR_GRAPH", "1")
        monkeypatch.setenv(
            "OD_GRAPH_CHECKPOINT_DB", str(tmp_path / "ck.db")
        )
        monkeypatch.setenv("OD_HUMAN_APPROVAL_TTL", "10")
        orch = make_orch(tmp_path)
        thread_id = "alex:api:expirada"
        orch._obter_graph_saver().put(
            thread_id,
            3,
            {
                "user_id": "alex", "profile": "guardian",
                "session_id": "api:expirada", "role": "admin",
                "text": "apaga o contrato", "system_prompt": "",
                "persist": False, "extra_history": None,
                "route": "llm", "message": "", "llm_used": "",
                "prompt": "", "terminal": False,
                "pending_human_input": {
                    "acao": "google_drive_delete",
                    "params": {"file_id": "x"},
                    "criado_em": time.time() - 3600,
                },
                "steps": ["select_tools"],
            },
            ["human_loop"],
        )
        srv = serve(orch)

        status, data = self._post(
            srv, {"thread_id": thread_id, "decision": "sim"}
        )

        assert status == 200
        assert data["route"] == "human_loop_expirado"
        assert "expirada" in data["message"].lower()
        assert data["pending_human_input"] is None

    def test_ttl_desligado_aceita_decisao_antiga(
        self, serve, tmp_path: Path, monkeypatch
    ) -> None:
        import time

        monkeypatch.setenv("OD_ORCHESTRATOR_GRAPH", "1")
        monkeypatch.setenv(
            "OD_GRAPH_CHECKPOINT_DB", str(tmp_path / "ck.db")
        )
        monkeypatch.setenv("OD_HUMAN_APPROVAL_TTL", "off")
        orch = make_orch(tmp_path)
        thread_id = "alex:api:sem-ttl"
        orch._obter_graph_saver().put(
            thread_id,
            3,
            {
                "user_id": "alex", "profile": "guardian",
                "session_id": "api:sem-ttl", "role": "admin",
                "text": "liga a luz", "system_prompt": "",
                "persist": False, "extra_history": None,
                "route": "llm", "message": "", "llm_used": "",
                "prompt": "", "terminal": False,
                "pending_human_input": {
                    "acao": "ha_device_control",
                    "params": {"entity_id": "switch.x", "on": True},
                    "criado_em": time.time() - 86400,
                },
                "steps": ["select_tools"],
            },
            ["human_loop"],
        )
        srv = serve(orch)

        status, data = self._post(
            srv, {"thread_id": thread_id, "decision": "nao"}
        )

        assert status == 200
        assert "cancelada" in data["message"].lower()


class TestAPIHistoryAndMemory:
    """DELETE /history/{uid}, stats e busca semântica (VectorStore)."""

    def _orchestrator(self, tmp_path: Path) -> Orchestrator:
        return make_orch(tmp_path)

    def test_history_stats_and_delete(self, serve, tmp_path: Path) -> None:
        srv = serve(self._orchestrator(tmp_path))
        port = srv.bound_port
        _request(port, "POST", "/message",
                 body={"user_id": "alex", "text": "pergunta única 7"})
        status, body, _ = _request(port, "GET", "/history/alex")
        data_get = _json_response((status, body, _))
        assert data_get["ok"] is True
        assert len(data_get["messages"]) >= 1
        assert any(m["content"] == "pergunta única 7" for m in data_get["messages"])
        status, body, _ = _request(port, "DELETE", "/history/alex")
        data = _json_response((status, body, _))
        assert data["ok"] is True and data["removed"] >= 1
        status, body, _ = _request(port, "GET", "/history/alex/stats")
        assert _json_response((status, body, _))["stats"]["messages"] == 0

    def test_history_unavailable_returns_501(self, serve, tmp_path: Path) -> None:
        orch = make_orch(tmp_path, history=False)
        srv = serve(orch)
        status, _, _ = _request(srv.bound_port, "DELETE", "/history/alex")
        assert status == 501

    def test_memory_search_returns_results(self, serve, tmp_path: Path) -> None:
        orch = self._orchestrator(tmp_path)
        vector = VectorStore(store_dir=tmp_path / "vec")
        vector.add("alex", "a capital do brasil é brasília")
        vector.add("alex", "omega drakon respira tecnologia")
        vector.add("bia", "documento de outro usuário")
        srv = serve(orch, vector=vector)
        status, body, _ = _request(
            srv.bound_port,
            "GET", "/memory/alex/search?q=capital&top_k=2",
        )
        data = _json_response((status, body, _))
        assert data["ok"] is True
        assert len(data["results"]) >= 1
        texts = [r["text"] for r in data["results"]]
        assert any("brasília" in t for t in texts)
        # Isolamento por namespace: nada do usuário 'bia'
        assert all("outro usuário" not in t for t in texts)
        # Score presente e tipado
        assert all(isinstance(r["score"], float) for r in data["results"])

    def test_memory_search_missing_q(self, serve, tmp_path: Path) -> None:
        vector = VectorStore(store_dir=tmp_path / "vec")
        srv = serve(make_orch(tmp_path), vector=vector)
        status, body, _ = _request(srv.bound_port, "GET", "/memory/alex/search")
        assert _json_response((status, body, _))["error"] == "q_obrigatorio"

    def test_memory_search_without_store_501(self, serve, tmp_path: Path) -> None:
        srv = serve(make_orch(tmp_path))
        status, _, _ = _request(
            srv.bound_port, "GET", "/memory/alex/search?q=oi"
        )
        assert status == 501

    def test_top_k_clamped(self, serve, tmp_path: Path) -> None:
        vector = VectorStore(store_dir=tmp_path / "vec", top_k=1)
        for i in range(5):
            vector.add("alex", f"documento número {i}")
        srv = serve(make_orch(tmp_path), vector=vector)
        from urllib.parse import quote

        status, body, _ = _request(
            srv.bound_port,
            "GET", f"/memory/alex/search?q={quote('número')}&top_k=999",
        )
        data = _json_response((status, body, _))
        assert len(data["results"]) <= 20
        assert len(data["results"]) >= 1


# ===========================================================================
# transcribe / tts (handlers plugáveis — STT/TTS reais são Fase 6)
# ===========================================================================

class TestAPIAudio:
    """501 sem handler; funcionais com handlers injetados."""

    def _cfg(self, *, stt=None, tts=None) -> APIConfig:
        return APIConfig(port=0, rate_limit_max=0, stt=stt, tts=tts)

    def test_transcribe_501_without_handler(self, serve, tmp_path: Path) -> None:
        srv = serve(make_orch(tmp_path))
        status, body, _ = _request(
            srv.bound_port, "POST", "/transcribe",
            body={"audio_b64": "eA=="},
        )
        data = _json_response((status, body, _))
        assert status == 501 and "6.3" in data["error"]

    def test_transcribe_with_handler(self, serve, tmp_path: Path) -> None:
        seen: list[bytes] = []

        def fake_stt(audio: bytes) -> str:
            seen.append(audio)
            return "transcrição do áudio"

        srv = serve(make_orch(tmp_path), config=self._cfg(stt=fake_stt))
        status, body, _ = _request(
            srv.bound_port, "POST", "/transcribe",
            body={"audio_b64": "T2xhISBtdW5kbyE="},
        )
        data = _json_response((status, body, _))
        assert data["ok"] is True
        assert data["text"] == "transcrição do áudio"
        assert seen == [b"Ola! mundo!"]

    def test_transcribe_invalid_base64(self, serve, tmp_path: Path) -> None:
        srv = serve(make_orch(tmp_path), config=self._cfg(stt=lambda b: "x"))
        status, body, _ = _request(
            srv.bound_port, "POST", "/transcribe",
            body={"audio_b64": "!!!não-base64!!!"},
        )
        assert _json_response((status, body, _))["error"] == "audio_b64_invalido"

    def test_tts_501_without_handler(self, serve, tmp_path: Path) -> None:
        srv = serve(make_orch(tmp_path))
        status, _, _ = _request(
            srv.bound_port, "POST", "/tts", body={"text": "oi"}
        )
        assert status == 501

    def test_tts_with_handler_roundtrip(self, serve, tmp_path: Path) -> None:
        import base64

        def fake_tts(text: str) -> bytes:
            return f"audio-para-{text}".encode()

        srv = serve(make_orch(tmp_path), config=self._cfg(tts=fake_tts))
        status, body, _ = _request(
            srv.bound_port, "POST", "/tts", body={"text": "bom dia"}
        )
        data = _json_response((status, body, _))
        assert data["ok"] is True
        assert data["bytes"] == len("audio-para-bom dia")
        assert base64.b64decode(data["audio_b64"]) == b"audio-para-bom dia"

    def test_tts_missing_text(self, serve, tmp_path: Path) -> None:
        srv = serve(make_orch(tmp_path), config=self._cfg(tts=lambda t: b"x"))
        status, body, _ = _request(srv.bound_port, "POST", "/tts", body={})
        assert _json_response((status, body, _))["error"] == "text_obrigatorio"


# ===========================================================================
# Rádio Nicky — webhook do AzuraCast (Etapa D, 27/10)
# ===========================================================================

class TestHomeboxIdentifica:
    """POST /homebox/identifica — foto → proposta (pendência nº 4, 08/12).

    O handler SÓ enxerga e guarda a foto: o Gemini é substituído por um
    dublê aqui (chave/rede não entram no teste), e o cadastro em si é a
    action homebox_criar (testada em tests/test_homebox_foto.py).
    """

    _JPEG = b"\xff\xd8\xff\xe0jpeg-payload"

    def _cfg(self) -> APIConfig:
        return APIConfig(port=0, rate_limit_max=0)

    def test_identifica_ok_devolve_token_e_proposta(
        self, serve, tmp_path: Path, monkeypatch
    ) -> None:
        import base64

        from core import vision_peca

        monkeypatch.setattr(vision_peca, "FOTO_DIR", tmp_path / "fotos")

        def falso_identificar(image_b64, mime="", **kw):
            return {
                "ok": True,
                "proposta": {"nome": "Furadeira", "tipo": "Ferramenta",
                             "fabricante": "Bosch", "modelo": "",
                             "descricao": "amarela", "confianca": 0.9},
                "modelo": "gemini-3-flash-preview",
                "latencia_s": 5.6,
            }

        monkeypatch.setattr(vision_peca, "identificar_peca", falso_identificar)
        srv = serve(make_orch(tmp_path), config=self._cfg())
        status, body, _ = _request(
            srv.bound_port, "POST", "/homebox/identifica",
            body={"image_b64": base64.b64encode(self._JPEG).decode(),
                  "mime": "image/jpeg"},
        )
        data = _json_response((status, body, _))
        assert status == 200 and data["ok"] is True
        assert len(data["foto_token"]) == 32
        assert data["proposta"]["nome"] == "Furadeira"
        assert data["ttl_s"] == 3600
        # a foto bruta ficou guardada para o 2º passo da action
        assert list((tmp_path / "fotos").glob(f"{data['foto_token']}.*"))

    def test_foto_ruim_e_400_tipado(self, serve, tmp_path: Path) -> None:
        srv = serve(make_orch(tmp_path), config=self._cfg())
        status, body, _ = _request(
            srv.bound_port, "POST", "/homebox/identifica",
            body={"image_b64": "!!!não-base64!!!"},
        )
        assert status == 400
        assert _json_response((status, body, _))["error"] == "base64_invalido"

    def test_visao_fora_e_502_sem_proposta_inventada(
        self, serve, tmp_path: Path, monkeypatch
    ) -> None:
        from core import vision_peca

        def caiu(image_b64, mime="", **kw):
            return {"ok": False, "error": "visao_indisponivel",
                    "message": "Sem resposta do Gemini."}

        monkeypatch.setattr(vision_peca, "identificar_peca", caiu)
        srv = serve(make_orch(tmp_path), config=self._cfg())
        status, body, _ = _request(
            srv.bound_port, "POST", "/homebox/identifica",
            body={"image_b64": "eA=="},
        )
        data = _json_response((status, body, _))
        assert status == 502 and data["error"] == "visao_indisponivel"
        assert "foto_token" not in data

    def test_cota_diaria_e_429_honesta(
        self, serve, tmp_path: Path, monkeypatch
    ) -> None:
        from core import vision_peca

        def sem_cota(image_b64, mime="", **kw):
            return {"ok": False, "error": "visao_http_429",
                    "message": "Gemini respondeu HTTP 429."}

        monkeypatch.setattr(vision_peca, "identificar_peca", sem_cota)
        srv = serve(make_orch(tmp_path), config=self._cfg())
        status, body, _ = _request(
            srv.bound_port, "POST", "/homebox/identifica",
            body={"image_b64": "eA=="},
        )
        assert status == 429
        assert _json_response((status, body, _))["error"] == "visao_http_429"


class TestAPIRadioWebhook:
    """Token no path é o gate; auth_all de produção não bloqueia."""

    TOKEN = "segredo-radio-123"

    def _cfg(self, **kwargs) -> APIConfig:
        kwargs.setdefault("radio_token", self.TOKEN)
        return APIConfig(port=0, rate_limit_max=0, **kwargs)

    def test_token_errado_404(self, serve, tmp_path: Path) -> None:
        """Token errado = a rota não existe (sem oracle de segredo)."""
        srv = serve(
            make_orch(tmp_path),
            config=self._cfg(radio=lambda d: {"status": "ok"}),
        )
        status, body, _ = _request(
            srv.bound_port, "POST", "/radio/webhook/errado", body={}
        )
        assert status == 404

    def test_sem_token_configurado_404(self, serve, tmp_path: Path) -> None:
        """OD_RADIO_TOKEN vazio = rádio desligada (rota responde 404)."""
        srv = serve(
            make_orch(tmp_path),
            config=self._cfg(radio_token="", radio=lambda d: {"status": "ok"}),
        )
        status, _, _ = _request(
            srv.bound_port, "POST", f"/radio/webhook/{self.TOKEN}", body={}
        )
        assert status == 404

    def test_sem_handler_503(self, serve, tmp_path: Path) -> None:
        """Token certo sem processador (banco/Piper ausente) → 503."""
        srv = serve(make_orch(tmp_path), config=self._cfg(radio=None))
        status, body, _ = _request(
            srv.bound_port, "POST", f"/radio/webhook/{self.TOKEN}", body={}
        )
        data = _json_response((status, body, _))
        assert status == 503 and data["error"] == "radio_indisponivel"

    def test_payload_vira_locucao(self, serve, tmp_path: Path) -> None:
        """Payload do Now Playing chega inteiro no processador."""
        seen: list[dict] = []

        def fake_radio(payload: dict) -> dict:
            seen.append(payload)
            return {"status": "ok", "frase": "boa noite, rádio"}

        srv = serve(make_orch(tmp_path), config=self._cfg(radio=fake_radio))
        payload = {"now_playing": {"song": {"artist": "Tim Maia"}}}
        status, body, _ = _request(
            srv.bound_port, "POST", f"/radio/webhook/{self.TOKEN}",
            body=payload,
        )
        data = _json_response((status, body, _))
        assert status == 200 and data["ok"] is True
        assert data["frase"] == "boa noite, rádio"
        assert seen == [payload]

    def test_processador_falhou_502(self, serve, tmp_path: Path) -> None:
        """Síntese/montagem falhou → 502 com o motivo (log do AzuraCast)."""
        srv = serve(
            make_orch(tmp_path),
            config=self._cfg(radio=lambda d: {"status": "erro",
                                              "message": "sintese_falhou"}),
        )
        status, body, _ = _request(
            srv.bound_port, "POST", f"/radio/webhook/{self.TOKEN}", body={}
        )
        data = _json_response((status, body, _))
        assert status == 502 and data["ok"] is False
        assert data["message"] == "sintese_falhou"

    def test_auth_all_nao_bloqueia(self, serve, tmp_path: Path) -> None:
        """Em produção auth_all=1: o POST sem X-API-Key não pode cair.

        O AzuraCast só manda JSON — por isso a rota está em
        AUTH_EXEMPT_PATHS e o gate é o token do path.
        """
        cfg = self._cfg(radio=lambda d: {"status": "ok"}, auth_all=True)
        cfg.api_key = "chave-de-producao"
        srv = serve(make_orch(tmp_path), config=cfg)
        status, _, _ = _request(
            srv.bound_port, "POST", f"/radio/webhook/{self.TOKEN}", body={}
        )
        assert status == 200


# ===========================================================================
# Comportamento HTTP (erros, CORS, método, corpo)
# ===========================================================================

class TestAPIHTTPBehaviour:
    """404/405/CORS/413/JSON inválido e ws/chat 501."""

    def test_ws_chat_501(self, serve, tmp_path: Path) -> None:
        srv = serve(make_orch(tmp_path))
        status, body, _ = _request(srv.bound_port, "GET", "/ws/chat")
        data = _json_response((status, body, _))
        assert status == 501 and "WebSocket" in data["error"]

    def test_unknown_path_404(self, serve, tmp_path: Path) -> None:
        srv = serve(make_orch(tmp_path))
        status, body, _ = _request(srv.bound_port, "GET", "/nao-existe")
        data = _json_response((status, body, _))
        assert status == 404 and data["error"] == "not_found"

    def test_wrong_method_405_with_allow(self, serve, tmp_path: Path) -> None:
        srv = serve(make_orch(tmp_path))
        status, body, headers = _request(srv.bound_port, "DELETE", "/message")
        data = _json_response((status, body, headers))
        assert status == 405
        assert data["error"] == "method_not_allowed"
        assert "POST" in data["allow"]

    def test_options_preflight_cors(self, serve, tmp_path: Path) -> None:
        srv = serve(make_orch(tmp_path))
        status, _, headers = _request(srv.bound_port, "OPTIONS", "/message")
        assert status == 204
        assert headers.get("Access-Control-Allow-Origin") == "*"
        assert "X-API-Key" in headers.get(
            "Access-Control-Allow-Headers", ""
        )

    def test_cors_header_on_json(self, serve, tmp_path: Path) -> None:
        srv = serve(make_orch(tmp_path))
        _, _, headers = _request(srv.bound_port, "GET", "/health")
        assert headers.get("Access-Control-Allow-Origin") == "*"

    def test_invalid_json_400(self, serve, tmp_path: Path) -> None:
        srv = serve(make_orch(tmp_path))
        status, body, _ = _request(
            srv.bound_port, "POST", "/message", raw_body=b"{json quebrado"
        )
        data = _json_response((status, body, _))
        assert status == 400 and "json_invalido" in data["error"]

    def test_body_too_large_413(self, serve, tmp_path: Path) -> None:
        cfg = APIConfig(port=0, rate_limit_max=0, max_body_bytes=64)
        srv = serve(make_orch(tmp_path), config=cfg)
        big = json.dumps({"user_id": "a", "text": "x" * 500}).encode()
        status, body, _ = _request(
            srv.bound_port, "POST", "/message", raw_body=big
        )
        assert _json_response((status, body, _))["error"] == "body_too_large"

    def test_dashboard_stats_shape(self, serve, tmp_path: Path) -> None:
        orch = make_orch(tmp_path)
        vector = VectorStore(store_dir=tmp_path / "vec")
        srv = serve(orch, vector=vector)
        status, body, _ = _request(srv.bound_port, "GET", "/dashboard/stats")
        data = _json_response((status, body, _))
        assert data["status"] == "up"
        assert "processed" in data and "avg_latency_ms" in data
        assert "cache" in data and "history" in data
        assert data["vector_store"] == {"docs": 0, "namespaces": []}


# ===========================================================================
# Orchestrator.providers (exposição usada por /llms)
# ===========================================================================

class TestOrchestratorProviders:
    """Propriedade pública adicionada ao Orchestrator para a API."""

    def test_providers_public_tuple(self) -> None:
        orch = Orchestrator(
            providers=[RecordingProvider("primeiro", reply="a")]
        )
        assert [p.name for p in orch.providers] == ["primeiro"]
        orch.add_provider(RecordingProvider("segundo", reply="b"))
        assert [p.name for p in orch.providers] == ["primeiro", "segundo"]

    def test_providers_readonly_snapshot(self) -> None:
        orch = Orchestrator(providers=[RecordingProvider("x", reply="a")])
        snapshot = orch.providers
        snapshot  # tuple — mutações não afetam o registrado
        assert orch.providers[0].name == "x"


# ===========================================================================
# auth_all — API key exigida em TODOS os endpoints (bind na LAN)
# ===========================================================================

class TestAuthAll:
    """Modo de segurança para bind exposto (0.0.0.0): chave em tudo."""

    def test_public_endpoints_require_key(self, serve, tmp_path) -> None:
        srv = serve(
            make_orch(tmp_path),
            config=APIConfig(
                port=0, api_key="segredo-lan", auth_all=True,
                rate_limit_max=0,
            ),
        )
        # Sem chave: dados/públicos negam (exceto / que é página pública
        # e redireciona 302 para /site quando o Accept é text/html)
        for path in ("/health", "/profiles", "/metrics"):
            status, _body, _h = _request(srv.bound_port, "GET", path)
            assert status == 401, path
        # / sem Accept:text/html sem chave → 200 (redirect 302 seguido
        # pelo opener, que chega em /site — página pública sem auth)
        status, _body, _h = _request(srv.bound_port, "GET", "/")
        assert status == 200
        # / com Accept:text/html sem chave → redirect 302 para /site
        # (verificado pelo redirect_no_follow abaixo)
        import urllib.request as _urllib_req
        import urllib.error as _urllib_err
        url = f"http://127.0.0.1:{srv.bound_port}/"
        req = _urllib_req.Request(url, method="GET")
        req.add_header("Accept", "text/html")
        # opener sem redirect handler: captura o 302 sem seguir
        opener = _urllib_req.build_opener(_NoRedirectHandler)
        try:
            with opener.open(req, timeout=10) as resp:
                loc = resp.headers.get("Location", "")
                assert resp.status == 302
        except _urllib_err.HTTPError as exc:
            loc = exc.headers.get("Location", "")
            assert exc.code == 302
        assert loc.endswith("/site")
        # Com chave: respondem
        for path in ("/health", "/metrics", "/profiles"):
            status, _body, _h = _request(
                srv.bound_port, "GET", path, api_key="segredo-lan"
            )
            assert status == 200, path

    def test_bearer_com_chave_do_servidor(self, serve, tmp_path) -> None:
        """OD_API_KEY no header Bearer autentica (scrape do Prometheus).

        O Prometheus roda em `network_mode: host` e raspa `/metrics` com
        `bearer_token_file` (30/11) — credencial igual à X-API-Key, só o
        header muda. Bearer que não é sessão nem chave continua 401.
        """
        srv = serve(
            make_orch(tmp_path),
            config=APIConfig(
                port=0, api_key="segredo-lan", auth_all=True,
                rate_limit_max=0,
            ),
        )
        # Sem credencial: 401 — a régua de antes não mudou
        status, _body, _h = _request(srv.bound_port, "GET", "/metrics")
        assert status == 401
        # Bearer com a chave do servidor: 200 com o texto das métricas
        status, body, _h = _request(
            srv.bound_port, "GET", "/metrics",
            headers={"Authorization": "Bearer segredo-lan"},
        )
        assert status == 200
        assert b"od_uptime_seconds" in body
        # Bearer errado: 401 — não vira fallback silencioso
        status, _body, _h = _request(
            srv.bound_port, "GET", "/metrics",
            headers={"Authorization": "Bearer errado"},
        )
        assert status == 401

    def test_page_shells_open_without_key_but_dataless(self, serve,
                                                       tmp_path) -> None:
        """Shells HTML (UI) carregam sem chave; dados continuam protegidos."""
        srv = serve(
            make_orch(tmp_path),
            config=APIConfig(
                port=0, api_key="segredo-lan", auth_all=True,
                rate_limit_max=0,
            ),
        )
        # Shell do chat carrega no navegador (sem header possível)
        status, body, _h = _request(srv.bound_port, "GET", "/chat")
        assert status == 200
        assert b"X-API-Key" in body and b"localStorage" in body
        # Shell do dashboard (2026-09-26: painel do usuário) carrega sem
        # chave e SEM dados — números só chegam via fetch autenticado.
        status, body, _h = _request(srv.bound_port, "GET", "/dashboard")
        assert status == 200
        assert b"Meu painel" in body
        assert b"<tbody" in body  # tabelas existem, VAZIAS no shell
        assert b"carregar" not in body and b"od_processed" not in body
        # Mas os DADOS seguem exigindo a chave
        status, _body, _h = _request(
            srv.bound_port, "GET", "/dashboard/stats"
        )
        assert status == 401

    def test_page_shells_closed_when_flag_false(self, serve, tmp_path) -> None:
        srv = serve(
            make_orch(tmp_path),
            config=APIConfig(
                port=0, api_key="segredo-lan", auth_all=True,
                page_shells_public=False, rate_limit_max=0,
            ),
        )
        status, _body, _h = _request(srv.bound_port, "GET", "/chat")
        assert status == 401

    def test_protected_endpoints_also_require_key(self, serve, tmp_path) -> None:
        srv = serve(
            make_orch(tmp_path),
            config=APIConfig(
                port=0, api_key="segredo-lan", auth_all=True,
                rate_limit_max=0,
            ),
        )
        status, _body, _h = _request(srv.bound_port, "GET", "/llms")
        assert status == 401
        status, _body, _h = _request(
            srv.bound_port, "GET", "/llms", api_key="segredo-lan"
        )
        assert status == 200

    def test_wrong_key_denied_everywhere(self, serve, tmp_path) -> None:
        srv = serve(
            make_orch(tmp_path),
            config=APIConfig(
                port=0, api_key="certa", auth_all=True, rate_limit_max=0
            ),
        )
        status, _body, _h = _request(
            srv.bound_port, "GET", "/health", api_key="errada"
        )
        assert status == 401

    def test_auth_all_without_key_denies_all(self, serve, tmp_path) -> None:
        srv = serve(
            make_orch(tmp_path),
            config=APIConfig(port=0, auth_all=True, rate_limit_max=0),
        )
        status, body, _h = _request(srv.bound_port, "GET", "/health")
        assert status == 401
        assert "sem chave" in body.decode("utf-8")

    def test_auth_all_off_keeps_public_open(self, serve, tmp_path) -> None:
        # Padrão: sem auth_all, públicos continuam abertos (dev/local)
        srv = serve(
            make_orch(tmp_path),
            config=APIConfig(
                port=0, api_key="segredo", auth_all=False,
                rate_limit_max=0,
            ),
        )
        status, _body, _h = _request(srv.bound_port, "GET", "/health")
        assert status == 200
        status, _body, _h = _request(srv.bound_port, "GET", "/llms")
        assert status == 401


# ===========================================================================
# POST /executa + GET /actions (v1.2.0 — app Android)
# ===========================================================================

class TestAPIAnonimo:
    """POST /anon/message — conversar sem conta, sem credencial e sem rastro."""

    @staticmethod
    def _serve(serve, tmp_path: Path):
        # auth_all ligado: mesmo assim o endpoint anônimo responde sem chave.
        return serve(
            make_orch(tmp_path),
            config=APIConfig(
                port=0, rate_limit_max=0, auth_all=True, api_key="s3cr3ta",
            ),
        )

    def test_conversa_sem_credencial(self, serve, tmp_path: Path) -> None:
        srv = self._serve(serve, tmp_path)
        status, body, _h = _request(
            srv.bound_port, "POST", "/anon/message",
            body={"message": "oi anônimo", "profile": "guardian"},
        )
        data = _json_response((status, body, _h))
        assert status == 200 and data["ok"] is True
        assert data["anonimo"] is True
        assert data["user_id"] == "anonimo"

    def test_nada_e_gravado_no_historico(self, serve, tmp_path: Path) -> None:
        srv = self._serve(serve, tmp_path)
        status, _body, _h = _request(
            srv.bound_port, "POST", "/anon/message",
            body={
                "message": "primeira mensagem anônima",
                "profile": "guardian",
                "history": [
                    {"role": "user", "content": "antes"},
                    {"role": "assistant", "content": "ok"},
                ],
            },
        )
        assert status == 200
        history = srv.orchestrator.history
        assert history is not None
        assert history.get_history("anonimo", "guardian") == []

    def test_texto_vazio_400(self, serve, tmp_path: Path) -> None:
        srv = self._serve(serve, tmp_path)
        status, body, _h = _request(
            srv.bound_port, "POST", "/anon/message", body={"message": "   "},
        )
        data = _json_response((status, body, _h))
        assert status == 400 and data["error"] == "text_obrigatorio"


class TestAPIActions:
    """Catálogo e execução de actions do ActionRegistry via API."""

    @staticmethod
    def _serve(serve, tmp_path: Path, *, with_registry: bool = True):
        registry = (
            build_registry(security=SecurityManager(mode="strict"))
            if with_registry else None
        )
        return serve(
            make_orch(tmp_path),
            config=APIConfig(
                port=0, rate_limit_max=0, action_registry=registry,
            ),
        )

    def test_actions_catalog_lists_registry(self, serve, tmp_path: Path) -> None:
        srv = self._serve(serve, tmp_path)
        status, body, _h = _request(srv.bound_port, "GET", "/actions")
        data = _json_response((status, body, _h))
        assert status == 200
        assert data["ok"] is True
        assert data["count"] >= 50  # catálogo completo (56)
        names = [a["name"] for a in data["actions"]]
        assert "system_info" in names
        for item in data["actions"]:
            assert item["risk"] in ("low", "medium", "high")
            assert "description" in item

    def test_actions_catalog_without_registry_503(
        self, serve, tmp_path: Path
    ) -> None:
        srv = self._serve(serve, tmp_path, with_registry=False)
        status, body, _h = _request(srv.bound_port, "GET", "/actions")
        data = _json_response((status, body, _h))
        assert status == 503
        assert data["error"] == "action_registry_indisponivel"

    def test_executa_runs_action(self, serve, tmp_path: Path) -> None:
        srv = self._serve(serve, tmp_path)
        status, body, _h = _request(
            srv.bound_port, "POST", "/executa",
            body={"action": "system_info"},
        )
        data = _json_response((status, body, _h))
        assert status == 200
        assert data["ok"] is True
        assert data["status"] == "ok"
        assert isinstance(data["data"], dict)

    def test_executa_unknown_action_404(self, serve, tmp_path: Path) -> None:
        srv = self._serve(serve, tmp_path)
        status, body, _h = _request(
            srv.bound_port, "POST", "/executa",
            body={"action": "nao_existe"},
        )
        data = _json_response((status, body, _h))
        assert status == 404
        assert "action_desconhecida" in data["error"]

    def test_executa_destructive_requires_confirm(
        self, serve, tmp_path: Path
    ) -> None:
        srv = self._serve(serve, tmp_path)
        status, body, _h = _request(
            srv.bound_port, "POST", "/executa",
            body={"action": "filesystem_write",
                  "params": {"path": "/tmp/od-x", "content": "1"}},
        )
        data = _json_response((status, body, _h))
        assert status == 422
        assert "confirmacao_obrigatoria" in data["error"]

    def test_executa_invalid_params_400(self, serve, tmp_path: Path) -> None:
        srv = self._serve(serve, tmp_path)
        status, body, _h = _request(
            srv.bound_port, "POST", "/executa",
            body={"action": "filesystem_info"},  # path obrigatório ausente
        )
        data = _json_response((status, body, _h))
        assert status == 400
        assert data["ok"] is False
        assert data["status"] == "invalid"

    def test_executa_requires_auth(self, serve, tmp_path: Path) -> None:
        srv = serve(
            make_orch(tmp_path),
            config=APIConfig(
                port=0, api_key="s3cr3ta", auth_all=True, rate_limit_max=0,
            ),
        )
        status, body, _h = _request(
            srv.bound_port, "POST", "/executa", body={"action": "system_info"}
        )
        assert status == 401
        assert "unauthorized" in body.decode("utf-8")


# ===========================================================================
# Push FCM (/push/*) — notificações no app Android
# ===========================================================================

class TestAPIPush:
    """Registro de dispositivos e envio de push pela API."""

    @staticmethod
    def _service(tmp_path: Path):
        """PushService com sender dublê (nada sai na rede)."""
        from core.push import DeviceRegistry, FcmSender, HttpResponse, PushService
        from tests.test_push import FakeTransport

        transport = FakeTransport(
            HttpResponse(200, {}, b'{"name":"projects/p/messages/1"}')
        )
        sender = FcmSender(project_id="nicky-e4f99", transport=transport)
        sender._credentials = type(
            "Cred", (), {"valid": True, "token": "tok", "refresh": lambda s, r: None}
        )()
        sender._credentials_error = None
        return PushService(
            DeviceRegistry(tmp_path / "devices.json"), sender, enabled=True
        )

    def test_register_persiste_token(self, serve, tmp_path: Path) -> None:
        push = self._service(tmp_path)
        srv = serve(
            make_orch(tmp_path),
            config=APIConfig(port=0, rate_limit_max=0, push=push),
        )

        status, body, _h = _request(
            srv.bound_port, "POST", "/push/register",
            body={"token": "token-do-redmi", "device": "Redmi Note 14"},
        )
        data = _json_response((status, body, _h))

        assert status == 200
        assert data["ok"] is True
        assert data["devices"] == 1
        assert "token-do-redmi" not in json.dumps(data)  # mascarado na resposta
        assert push.registry.tokens() == ["token-do-redmi"]

    def test_register_sem_token_400(self, serve, tmp_path: Path) -> None:
        srv = serve(
            make_orch(tmp_path),
            config=APIConfig(port=0, rate_limit_max=0, push=self._service(tmp_path)),
        )
        status, body, _h = _request(
            srv.bound_port, "POST", "/push/register", body={}
        )
        assert status == 400
        assert _json_response((status, body, _h))["error"] == "token_obrigatorio"

    def test_unregister_remove(self, serve, tmp_path: Path) -> None:
        push = self._service(tmp_path)
        push.register("t1")
        srv = serve(
            make_orch(tmp_path),
            config=APIConfig(port=0, rate_limit_max=0, push=push),
        )

        status, body, _h = _request(
            srv.bound_port, "POST", "/push/unregister", body={"token": "t1"}
        )
        data = _json_response((status, body, _h))
        assert status == 200 and data["removed"] is True
        assert push.registry.tokens() == []

    def test_devices_lista_sem_token_inteiro(self, serve, tmp_path: Path) -> None:
        push = self._service(tmp_path)
        push.register("token-bem-secreto-1234", device="Redmi")
        srv = serve(
            make_orch(tmp_path),
            config=APIConfig(port=0, rate_limit_max=0, push=push),
        )

        status, body, _h = _request(srv.bound_port, "GET", "/push/devices")
        data = _json_response((status, body, _h))

        assert status == 200
        assert data["devices"] == 1
        assert data["project_id"] == "nicky-e4f99"
        assert "token-bem-secreto-1234" not in body.decode("utf-8")

    def test_test_endpoint_envia(self, serve, tmp_path: Path) -> None:
        push = self._service(tmp_path)
        push.register("t1")
        srv = serve(
            make_orch(tmp_path),
            config=APIConfig(port=0, rate_limit_max=0, push=push),
        )

        status, body, _h = _request(
            srv.bound_port, "POST", "/push/test",
            body={"title": "Oi", "body": "teste"},
        )
        data = _json_response((status, body, _h))

        assert status == 200
        assert data["ok"] is True and data["sent"] == 1

    def test_test_endpoint_503_sem_credencial(self, serve, tmp_path: Path) -> None:
        from core.push import DeviceRegistry, FcmSender, PushService

        push = PushService(
            DeviceRegistry(tmp_path / "d.json"),
            FcmSender(credentials_file=tmp_path / "nao-existe.json"),
            enabled=True,
        )
        srv = serve(
            make_orch(tmp_path),
            config=APIConfig(port=0, rate_limit_max=0, push=push),
        )

        status, body, _h = _request(srv.bound_port, "POST", "/push/test", body={})
        data = _json_response((status, body, _h))
        assert status == 503
        assert "push_desligado" in data["error"]

    def test_push_indisponivel_503(self, serve, tmp_path: Path) -> None:
        """Sem PushService montado, os endpoints avisam em vez de estourar."""
        srv = serve(make_orch(tmp_path), config=APIConfig(port=0, rate_limit_max=0))

        for method, path in (
            ("POST", "/push/register"),
            ("POST", "/push/unregister"),
            ("POST", "/push/test"),
            ("GET", "/push/devices"),
        ):
            status, body, _h = _request(
                srv.bound_port, method, path, body={"token": "t"}
            )
            assert status == 503, path
            assert _json_response((status, body, _h))["error"] == "push_indisponivel"

    def test_push_requires_auth(self, serve, tmp_path: Path) -> None:
        srv = serve(
            make_orch(tmp_path),
            config=APIConfig(
                port=0, api_key="s3cr3ta", auth_all=True, rate_limit_max=0,
                push=self._service(tmp_path),
            ),
        )
        status, _body, _h = _request(
            srv.bound_port, "POST", "/push/register", body={"token": "t"}
        )
        assert status == 401


# ===========================================================================
# GET /supervision — observabilidade dos loops (2026-09-15)
# ===========================================================================

class TestAPISupervision:
    """/supervision expõe o estado dos loops supervisionados (X-API-Key)."""

    @pytest.fixture(autouse=True)
    def _registro_limpo(self):
        from core.supervision import get_supervision

        get_supervision().reset()
        yield
        get_supervision().reset()

    def test_sem_quedas(self, serve, tmp_path: Path) -> None:
        srv = serve(make_orch(tmp_path))
        status, body, _h = _request(srv.bound_port, "GET", "/supervision")
        data = _json_response((status, body, _h))
        assert status == 200
        assert data["ok"] is True
        assert data["status"] == "up"
        assert data["degraded"] == []
        assert data["restarts"] == 0
        assert data["loops"] == []
        assert data["window_s"] > 0
        assert isinstance(data["ts"], float)

    def test_loop_caido_degrada(self, serve, tmp_path: Path) -> None:
        from core.supervision import get_supervision

        registro = get_supervision()
        registro.record_drop(
            "telegram", kind="TimeoutError",
            detail="The read operation timed out",
        )
        registro.record_restart("telegram")
        srv = serve(make_orch(tmp_path))
        status, body, _h = _request(srv.bound_port, "GET", "/supervision")
        data = _json_response((status, body, _h))
        assert status == 200  # o core está de pé: degradado, não erro HTTP
        assert data["ok"] is False
        assert data["status"] == "degraded"
        assert data["degraded"] == ["telegram"]
        assert data["restarts"] == 1
        [loop] = data["loops"]
        assert loop["name"] == "telegram"
        assert loop["degraded"] is True
        assert loop["last_kind"] == "TimeoutError"
        assert loop["last_error"] == "The read operation timed out"
        assert loop["age_s"] is not None

    def test_requer_api_key(self, serve, tmp_path: Path) -> None:
        srv = serve(
            make_orch(tmp_path),
            config=APIConfig(
                port=0, api_key="s3cr3ta", auth_all=True, rate_limit_max=0
            ),
        )
        status, _body, _h = _request(srv.bound_port, "GET", "/supervision")
        assert status == 401
        status, body, _h = _request(
            srv.bound_port, "GET", "/supervision", api_key="s3cr3ta"
        )
        assert status == 200
        assert _json_response((status, body, _h))["ok"] is True


class TestHandleErrorDoServidor:
    """Desconexão de cliente não pode virar traceback no journal.

    Regressão do ruído observado em produção (2026-09-15 10:14:41): o
    `handle_error` herdado do socketserver imprime o traceback inteiro no
    stderr quando um cliente aborta a conexão no meio do request. O app
    Android perdendo rede faz isso, e no journal do systemd o traceback
    esconde erro de verdade.
    """

    def _log(self):
        from core.logger import get_logger

        return get_logger("omega.integrations.api")

    def test_override_substitui_o_do_socketserver(self, serve) -> None:
        import socketserver

        assert "handle_error" in APIServer.__dict__
        assert APIServer.handle_error is not socketserver.BaseServer.handle_error

    def test_desconexao_vira_debug_sem_traceback(self, serve, capfd) -> None:
        """Exercita o caminho real: socket abortado com RST durante o request.

        `capfd` (e não `capsys`) porque o logger escreve no stream que capturou
        na criação — só a captura por file descriptor enxerga os dois sinks.
        """
        import socket
        import struct
        import time

        srv = serve()
        log = self._log()
        nivel_antigo = log.level
        log.set_level("DEBUG")
        log.clear_records()
        try:
            sock = socket.create_connection(
                ("127.0.0.1", srv.bound_port), timeout=5
            )
            sock.sendall(b"GET /health HTTP/1.1\r\n")  # request incompleta
            # SO_LINGER zerado manda RST no close: aborta em vez de fechar.
            sock.setsockopt(
                socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0)
            )
            sock.close()

            # Espera o thread de request tratar a desconexão. Sem isso a
            # ausência de traceback passaria por acidente (nada processado).
            prazo = time.time() + 5
            registros: list = []
            while time.time() < prazo:
                registros = [
                    r for r in log.records
                    if r.message == "Cliente desconectou durante o request"
                ]
                if registros:
                    break
                time.sleep(0.05)
        finally:
            log.set_level(nivel_antigo)

        assert registros, "o handle_error não tratou a desconexão"
        [registro] = registros
        assert registro.level_name == "DEBUG"
        assert registro.context["peer"].startswith("127.0.0.1:")
        assert registro.context["error"] == "ConnectionResetError"
        assert "Traceback" not in capfd.readouterr().err

    def test_erro_que_nao_e_desconexao_continua_avisando(
        self, serve, capfd
    ) -> None:
        """O silenciamento é só para desconexão — defeito de verdade continua
        aparecendo (é o risco de tratar todo erro como ruído)."""
        srv = serve()
        log = self._log()
        log.clear_records()
        try:
            raise RuntimeError("falha interna")
        except RuntimeError:
            srv.handle_error(None, ("127.0.0.1", 43210))

        registros = [
            r for r in log.records
            if r.message == "Erro inesperado ao atender request"
        ]
        assert len(registros) == 1
        assert registros[0].level_name == "WARN"
        assert registros[0].context["error"] == "RuntimeError"


# ===========================================================================
# Cache são (2026-09-26) — falha nunca vira resposta permanente
# ===========================================================================

class TestCacheSanidade:
    """Respostas de falha NÃO entram no cache (problem 1 do dono)."""

    def test_falha_nao_e_cacheada(self, serve, tmp_path: Path) -> None:
        """Provider que devolve etiqueta de log [CRIT]: a 2ª chamada NÃO
        pode vir do cache — a falha não vira resposta permanente."""
        from core.orchestrator import _cacheable
        orch = make_orch(tmp_path)
        orch.providers[0].reply = "[NICKY][CRIT] Erro: Não foi possível carregar"
        srv = serve(orch)
        first = _json_response(_request(
            srv.bound_port, "POST", "/message",
            body={"user_id": "alex", "text": "pergunta falha única 1"},
        ))
        assert first["route"] == "llm"
        second = _json_response(_request(
            srv.bound_port, "POST", "/message",
            body={"user_id": "alex", "text": "pergunta falha única 1"},
        ))
        assert second["route"] != "cache", (
            "falha cacheada renasce a cada repetição (sem nexo para sempre)"
        )

    def test_resposta_normal_continua_cacheavel(self, serve, tmp_path: Path) -> None:
        srv = serve(make_orch(tmp_path))
        primeiro = _json_response(_request(
            srv.bound_port, "POST", "/message",
            body={"user_id": "alex", "text": "pergunta cacheável 926"},
        ))
        segundo = _json_response(_request(
            srv.bound_port, "POST", "/message",
            body={"user_id": "alex", "text": "pergunta cacheável 926"},
        ))
        assert primeiro["route"] == "llm"
        assert segundo["route"] == "cache" and segundo["cached"] is True

    def test_cacheable_rejeita_etiquetas_e_truncamento(self) -> None:
        from core.orchestrator import _cacheable
        for falha in (
            "[NICKY][CRIT] Erro: x", "[CRIT] y", "[WARN] z",
            "[NICKY][ONLINE] status", "[ONLINE][INFO] ok",
            "[NICKY][INFO] avisando", "[INFO] x",
            "Here's a thinking process to answer",
            "", "resposta cortada,",
        ):
            assert not _cacheable(falha), falha
        for boa in ("Resposta completa.", "Bom dia! Tudo bem?",
                    "Sou a Nicky Virthy."):
            assert _cacheable(boa), boa


# ===========================================================================
# Deleção de mensagem única + saneamento do cache (admin)
# ===========================================================================

class TestHistoryMessageDelete:
    """DELETE /history/{uid}/messages/{mid} — remoção cirúrgica.
    Usa SQLite (database=True): o id é a PK de conversation_messages,
    igual à produção (PostgreSQL)."""

    def test_apaga_uma_mensagem_e_preserva_o_resto(
        self, serve, tmp_path: Path
    ) -> None:
        orch = make_orch(tmp_path, database=True)
        srv = serve(orch)
        port = srv.bound_port
        orch.providers[0].reply = "resposta-do-turno-um"
        _request(port, "POST", "/message",
                 body={"user_id": "alex", "text": "turno um 926"})
        orch.providers[0].reply = "resposta-do-turno-dois"
        _request(port, "POST", "/message",
                 body={"user_id": "alex", "text": "turno dois 926"})
        hist = _json_response(_request(port, "GET", "/history/alex"))
        msgs = hist["messages"]
        assert len(msgs) == 4  # 2 turnos × (user+assistant)
        # Apaga a resposta do 1º turno (a 2ª mensagem, índice 1)
        alvo = msgs[1]
        assert "id" in alvo  # o id vem na resposta para o ✕ do chat
        status, body, _h = _request(
            port, "DELETE", f"/history/alex/messages/{alvo['id']}"
        )
        assert status == 200
        data = _json_response((status, body, _h))
        assert data["ok"] is True
        hist2 = _json_response(_request(port, "GET", "/history/alex"))
        conteudos = [m["content"] for m in hist2["messages"]]
        assert "resposta-do-turno-um" not in conteudos
        assert len(conteudos) == 3
        # O resto intacto
        for resto in (msgs[0], msgs[2], msgs[3]):
            assert resto["content"] in conteudos

    def test_mensagem_de_outro_balde_e_404(self, serve, tmp_path: Path) -> None:
        srv = serve(make_orch(tmp_path, database=True))
        port = srv.bound_port
        _request(port, "POST", "/message",
                 body={"user_id": "alex", "text": "minha msg 926"})
        hist = _json_response(_request(port, "GET", "/history/alex"))
        mid = hist["messages"][0]["id"]
        # bia não pode apagar mensagem de alex (404, não revela existência)
        status, body, _h = _request(
            port, "DELETE", f"/history/bia/messages/{mid}"
        )
        assert status == 404
        # id inexistente
        status2, _, _h2 = _request(
            port, "DELETE", "/history/alex/messages/999999"
        )
        assert status2 == 404

    def test_message_id_invalido_e_400(self, serve, tmp_path: Path) -> None:
        srv = serve(make_orch(tmp_path, database=True))
        status, body, _h = _request(
            srv.bound_port, "DELETE", "/history/alex/messages/abc"
        )
        assert status == 400
        assert _json_response((status, body, _h))["error"] == "message_id_invalido"

    def test_dono_apaga_no_proprio_balde(self, serve, tmp_path: Path) -> None:
        """Gate de dono: /history/{uid}/messages/{mid} segue o _check_owner."""
        srv = serve(make_orch(tmp_path, database=True))
        port = srv.bound_port
        _request(port, "POST", "/message",
                 body={"user_id": "alex", "text": "msg do alex 926"})
        hist = _json_response(_request(port, "GET", "/history/alex"))
        mid = hist["messages"][0]["id"]
        status, _, _h = _request(
            port, "DELETE", f"/history/alex/messages/{mid}",
            api_key="outra-chave",
        )
        # Sem auth_all, sem api_key configurada: qualquer um passa no gate
        # da rota, mas o balde de bia não tem essa mensagem (404).
        assert status in (200, 404)


class TestAdminCachePrune:
    """POST /admin/cache/prune — saneia entradas de falha do cache LLM."""

    def _seed_cache(self, tmp_path: Path) -> Orchestrator:
        orch = make_orch(tmp_path)
        orch.cache.set("pergunta falha A", "[NICKY][CRIT] Erro:Não carregou")
        orch.cache.set("pergunta boa B", "Resposta boa do guardião.")
        orch.cache.set("pergunta falha C", "resposta truncada,")
        return orch

    def test_dry_run_lista_sem_remover(self, serve, tmp_path: Path) -> None:
        srv = serve(self._seed_cache(tmp_path))
        status, body, _h = _request(
            srv.bound_port, "POST", "/admin/cache/prune",
            body={"dry_run": True},
        )
        assert status == 200
        data = _json_response((status, body, _h))
        assert data["ok"] is True and data["dry_run"] is True
        assert data["candidatas"] == 2
        assert data["removidas"] == 0
        motivos = " ".join(d["motivo"] for d in data["detalhes"])
        assert "etiqueta" in motivos or "truncada" in motivos

    def test_prune_remove_so_as_falhas(self, serve, tmp_path: Path) -> None:
        orch = self._seed_cache(tmp_path)
        srv = serve(orch)
        status, body, _h = _request(
            srv.bound_port, "POST", "/admin/cache/prune", body={}
        )
        assert status == 200
        data = _json_response((status, body, _h))
        assert data["candidatas"] == 2
        assert data["removidas"] == 2
        # A boa sobrevive; as falhas sumiram
        assert orch.cache.get("pergunta boa B") == "Resposta boa do guardião."
        assert orch.cache.get("pergunta falha A") is None
        assert orch.cache.get("pergunta falha C") is None

    def test_prune_com_keys_especificas(self, serve, tmp_path: Path) -> None:
        orch = self._seed_cache(tmp_path)
        srv = serve(orch)
        key_alvo = orch.cache.make_key("pergunta boa B")
        status, body, _h = _request(
            srv.bound_port, "POST", "/admin/cache/prune",
            body={"keys": [key_alvo]},
        )
        assert status == 200
        data = _json_response((status, body, _h))
        assert data["removidas"] == 1
        assert orch.cache.get("pergunta boa B") is None
        # As outras ficam
        assert orch.cache.get("pergunta falha A") is not None

    def test_prune_sem_cache_e_503(self, serve, tmp_path: Path) -> None:
        srv = serve(make_orch(tmp_path, cache=False))
        status, _, _h = _request(
            srv.bound_port, "POST", "/admin/cache/prune", body={}
        )
        assert status == 503

    def test_prune_keys_invalidas_e_400(self, serve, tmp_path: Path) -> None:
        srv = serve(self._seed_cache(tmp_path))
        status, body, _h = _request(
            srv.bound_port, "POST", "/admin/cache/prune",
            body={"keys": "não-sou-lista"},
        )
        assert status == 400



    def test_sem_papel_admin_e_403(self, serve, tmp_path: Path,
                                   monkeypatch) -> None:
        """O gate de verdade: conta comum (não-dono) → 403; dono → 200."""
        from integrations.api import server as api
        from integrations.api.auth import UserStore
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(
            api.subprocess, "Popen",
            lambda cmd, **kw: _FakeProcesso(9999),
        )
        (tmp_path / "txt.txt").write_text("ideia do dono", encoding="utf-8")
        db = Database(tmp_path / "roles.db")
        store = UserStore(db)
        store.register("comum", "comum@example.com", "senha-comum-123")
        store.register("dono", "dono@example.com", "senha-dono-123")
        cfg = APIConfig(
            port=0, rate_limit_max=0, user_store=store,
            owner_username="dono",
        )
        srv = serve(make_orch(tmp_path), config=cfg)
        _s, login_dono, _h = _request(
            srv.bound_port, "POST", "/auth/login",
            body={"username": "dono", "password": "senha-dono-123"},
        )
        _s, login_comum, _h = _request(
            srv.bound_port, "POST", "/auth/login",
            body={"username": "comum", "password": "senha-comum-123"},
        )
        assert _s == 200, login_comum
        token_dono = _json_response((_s, login_dono, _h))["token"]
        token_comum = _json_response((_s, login_comum, _h))["token"]
        # Dono (owner_username): 200 — a sessão sobe (Popen fakeado).
        status, _, _h = _request(
            srv.bound_port, "POST", "/admin/dev/sessao",
            body={"acao": "ativar"},
            headers={"Authorization": f"Bearer {token_dono}"},
        )
        assert status == 200
        # Usuário comum: 403 — o canal é do dono.
        status, _body, _h = _request(
            srv.bound_port, "POST", "/admin/dev/sessao",
            body={"acao": "parar"},
            headers={"Authorization": f"Bearer {token_comum}"},
        )
        assert status == 403
        db.close()

# ===========================================================================
# Sessão de desenvolvimento on-demand + caixa de autorização (2026-10-08)
# ===========================================================================

class _FakeProcesso:
    """Substituto de subprocess.Popen: só o pid interessa ao estado."""
    def __init__(self, pid: int = 4242) -> None:
        self.pid = pid


class TestSessaoDesenvolvimento:
    """POST/GET /admin/dev/sessao e GET/POST/DELETE /admin/dev/caixa —
    o botão ▶ Ativar desenvolvimento sobe `orquestrador.py --sessao`
    desanexado; a caixa media a autorização do dono durante a sessão."""

    def test_ativar_sem_ideia_e_400_sem_ideia(self, serve, tmp_path: Path,
                                              monkeypatch) -> None:
        """Sem ideia no txt.txt não há sessão que valha (400 sem_ideia)."""
        monkeypatch.chdir(tmp_path)
        srv = serve(make_orch(tmp_path))
        status, body, _h = _request(
            srv.bound_port, "POST", "/admin/dev/sessao",
            body={"acao": "ativar"},
        )
        assert status == 400
        assert _json_response((status, body, _h))["error"] == "sem_ideia"
        assert not (tmp_path / "data/dev_sessao.json").exists()

    def test_ativar_ideia_ja_implementada_e_409_sem_subir_sessao(
        self, serve, tmp_path: Path, monkeypatch
    ) -> None:
        """Passo 2 do canal (pedido do dono 08/10): ideia IGUAL a uma sessão
        já CONCLUÍDA → 409 `ja_implementado` com commit/data no corpo (o
        painel oferece limpar o txt.txt) e NENHUM processo criado."""
        from integrations.api import server as api
        from core.dev_canal import registrar_ideia

        chamadas = {"n": 0}

        def _nao_popen(cmd, **kwargs):
            chamadas["n"] += 1
            raise AssertionError("sessão não pode subir para ideia repetida")

        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(api.subprocess, "Popen", _nao_popen)
        registrar_ideia(
            "criar botão de tema",
            {"status": "concluido", "motivo": "implantado", "commit": "abc1234"},
            tmp_path / "data/dev_historico.json",
        )
        # mesma ideia com outra formatação — a normalização é que decide
        (tmp_path / "txt.txt").write_text(
            "  Criar BOTÃO de tema\r\n\r\n", encoding="utf-8"
        )
        srv = serve(make_orch(tmp_path))
        status, body, _h = _request(
            srv.bound_port, "POST", "/admin/dev/sessao",
            body={"acao": "ativar"},
        )
        assert status == 409
        data = _json_response((status, body, _h))
        assert data["ok"] is False
        assert data["error"] == "ja_implementado"
        assert data["commit"] == "abc1234"
        assert data["ts"].startswith("20")
        assert data["motivo"] == "implantado"
        assert chamadas["n"] == 0
        assert not (tmp_path / "data/dev_sessao.json").exists()

    def test_ativar_ideia_diferente_do_historico_sobe_normalmente(
        self, serve, tmp_path: Path, monkeypatch
    ) -> None:
        """Histórico bloqueia só a ideia IGUAL — o resto do txt.txt roda."""
        from integrations.api import server as api
        from core.dev_canal import registrar_ideia

        chamadas: dict = {}

        def _fake_popen(cmd, **kwargs):
            chamadas["desanexado"] = kwargs.get("start_new_session")
            return _FakeProcesso(5151)

        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(api.subprocess, "Popen", _fake_popen)
        registrar_ideia(
            "ideia já feita ontem",
            {"status": "concluido", "motivo": "implantado", "commit": "f00d00d"},
            tmp_path / "data/dev_historico.json",
        )
        (tmp_path / "txt.txt").write_text("outra ideia, bem diferente",
                                          encoding="utf-8")
        srv = serve(make_orch(tmp_path))
        status, body, _h = _request(
            srv.bound_port, "POST", "/admin/dev/sessao",
            body={"acao": "ativar", "cli": "opencode"},
        )
        assert status == 200
        assert _json_response((status, body, _h))["pid"] == 5151
        assert chamadas["desanexado"] is True

    def test_ativar_txt_so_com_espacos_e_400_sem_ideia(
        self, serve, tmp_path: Path, monkeypatch
    ) -> None:
        """Passo 1 do canal: txt.txt vazio → NÃO faz nada (sem Popen, sem
        estado). Só espaços é vazio para o canal."""
        from integrations.api import server as api

        monkeypatch.chdir(tmp_path)
        chamadas = {"n": 0}
        monkeypatch.setattr(
            api.subprocess, "Popen",
            lambda *a, **k: chamadas.__setitem__("n", chamadas["n"] + 1),
        )
        (tmp_path / "txt.txt").write_text("   \n\n  ", encoding="utf-8")
        srv = serve(make_orch(tmp_path))
        status, body, _h = _request(
            srv.bound_port, "POST", "/admin/dev/sessao",
            body={"acao": "ativar"},
        )
        assert status == 400
        assert _json_response((status, body, _h))["error"] == "sem_ideia"
        assert chamadas["n"] == 0
        assert not (tmp_path / "data/dev_sessao.json").exists()

    def test_ativar_com_ideia_sobe_a_sessao_desanexada(
        self, serve, tmp_path: Path, monkeypatch
    ) -> None:
        """Ativar spawna `orquestrador.py --sessao --cli X` com
        start_new_session (sobrevive a restart do od-core) e grava o estado."""
        from integrations.api import server as api
        chamadas: dict = {}

        def _fake_popen(cmd, **kwargs):
            chamadas["cmd"] = cmd
            chamadas["desanexado"] = kwargs.get("start_new_session")
            chamadas["cwd"] = kwargs.get("cwd")
            return _FakeProcesso(4343)

        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(api.subprocess, "Popen", _fake_popen)
        (tmp_path / "txt.txt").write_text(
            "crie o botão de tema no painel", encoding="utf-8"
        )
        srv = serve(make_orch(tmp_path))
        status, body, _h = _request(
            srv.bound_port, "POST", "/admin/dev/sessao",
            body={"acao": "ativar", "cli": "kilo"},
        )
        assert status == 200
        data = _json_response((status, body, _h))
        assert data["ok"] is True and data["pid"] == 4343
        assert data["cli"] == "kilo"
        assert "--sessao" in chamadas["cmd"]
        assert "orquestrador.py" in " ".join(chamadas["cmd"])
        assert chamadas["desanexado"] is True
        estado = json.loads(
            (tmp_path / "data/dev_sessao.json").read_text(encoding="utf-8")
        )
        assert estado["ativo"] is True and estado["status"] == "preparando"
        assert "botão de tema" in estado["ideia_preview"]

    def test_ativar_cli_invalida_e_400(self, serve, tmp_path: Path,
                                       monkeypatch) -> None:
        monkeypatch.chdir(tmp_path)
        (tmp_path / "txt.txt").write_text("ideia válida", encoding="utf-8")
        srv = serve(make_orch(tmp_path))
        status, body, _h = _request(
            srv.bound_port, "POST", "/admin/dev/sessao",
            body={"acao": "ativar", "cli": "gemini-pro-max"},
        )
        assert status == 400
        assert _json_response((status, body, _h))["error"] == "cli_invalida"

    def test_acao_invalida_e_400(self, serve, tmp_path: Path,
                                 monkeypatch) -> None:
        monkeypatch.chdir(tmp_path)
        srv = serve(make_orch(tmp_path))
        status, _, _h = _request(
            srv.bound_port, "POST", "/admin/dev/sessao",
            body={"acao": "reiniciar-servidor"},
        )
        assert status == 400
        status, _, _h = _request(srv.bound_port, "POST", "/admin/dev/sessao")
        assert status == 400  # sem body → objeto vazio → ação inválida
        status, _, _h = _request(
            srv.bound_port, "POST", "/admin/dev/sessao", body=["lista", "solta"]
        )
        assert status == 400  # body não-objeto

    def test_falha_ao_subir_o_processo_e_500(self, serve, tmp_path: Path,
                                             monkeypatch) -> None:
        """OSError do Popen vira 500 com erro claríssimo — não 200 mentindo."""
        from integrations.api import server as api

        def _popen_quebrado(cmd, **kwargs):
            raise OSError("sem permissão para forkar")

        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(api.subprocess, "Popen", _popen_quebrado)
        (tmp_path / "txt.txt").write_text("ideia", encoding="utf-8")
        srv = serve(make_orch(tmp_path))
        status, body, _h = _request(
            srv.bound_port, "POST", "/admin/dev/sessao", body={"acao": "ativar"}
        )
        assert status == 500
        assert _json_response((status, body, _h))["error"] == "falha_ao_iniciar_sessao"
        assert not (tmp_path / "data/dev_sessao.json").exists()

    def test_ativar_com_sessao_viva_e_409(self, serve, tmp_path: Path,
                                          monkeypatch) -> None:
        """Uma sessão por vez: estado ativo + processo vivo → 409."""
        from integrations.api import server as api
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(api, "_pid_sessao_vivo", lambda pid: True)
        (tmp_path / "txt.txt").write_text("outra ideia", encoding="utf-8")
        (tmp_path / "data").mkdir()
        (tmp_path / "data/dev_sessao.json").write_text(
            json.dumps({"ativo": True, "pid": 4343, "status": "executando"}),
            encoding="utf-8",
        )
        srv = serve(make_orch(tmp_path))
        status, body, _h = _request(
            srv.bound_port, "POST", "/admin/dev/sessao",
            body={"acao": "ativar"},
        )
        assert status == 409
        assert _json_response((status, body, _h))["error"] == "sessao_ativa"

    def test_parar_sem_sessao_e_409(self, serve, tmp_path: Path,
                                    monkeypatch) -> None:
        monkeypatch.chdir(tmp_path)
        srv = serve(make_orch(tmp_path))
        status, _, _h = _request(
            srv.bound_port, "POST", "/admin/dev/sessao", body={"acao": "parar"}
        )
        assert status == 409

    def test_parar_derruba_o_grupo_runner_cli(self, serve, tmp_path: Path,
                                              monkeypatch) -> None:
        """Parar manda SIGTERM no GRUPO (start_new_session → pgid == pid),
        para a CLI filha também morrer — e marca o estado como parado."""
        import signal as _signal
        from integrations.api import server as api
        monkeypatch.chdir(tmp_path)
        morte: dict = {}

        def _fake_killpg(pid, sinal):
            morte.update(pid=pid, sinal=sinal)

        monkeypatch.setattr(api, "_pid_sessao_vivo", lambda pid: True)
        monkeypatch.setattr(api.os, "killpg", _fake_killpg)
        (tmp_path / "data").mkdir()
        (tmp_path / "data/dev_sessao.json").write_text(
            json.dumps({"ativo": True, "pid": 4242, "status": "executando"}),
            encoding="utf-8",
        )
        srv = serve(make_orch(tmp_path))
        status, body, _h = _request(
            srv.bound_port, "POST", "/admin/dev/sessao", body={"acao": "parar"}
        )
        assert status == 200
        assert morte == {"pid": 4242, "sinal": _signal.SIGTERM}
        estado = json.loads(
            (tmp_path / "data/dev_sessao.json").read_text(encoding="utf-8")
        )
        assert estado["ativo"] is False and estado["status"] == "parado"
        assert estado["motivo"] == "parada_pelo_dono"

    def test_parar_com_killpg_barulhento_e_500(self, serve, tmp_path: Path,
                                               monkeypatch) -> None:
        from integrations.api import server as api

        def _killpg_quebrado(pid, sinal):
            raise OSError("process group sumiu")

        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(api, "_pid_sessao_vivo", lambda pid: True)
        monkeypatch.setattr(api.os, "killpg", _killpg_quebrado)
        (tmp_path / "data").mkdir()
        (tmp_path / "data/dev_sessao.json").write_text(
            json.dumps({"ativo": True, "pid": 4242, "status": "executando"}),
            encoding="utf-8",
        )
        srv = serve(make_orch(tmp_path))
        status, body, _h = _request(
            srv.bound_port, "POST", "/admin/dev/sessao", body={"acao": "parar"}
        )
        assert status == 500
        assert _json_response((status, body, _h))["error"] == "falha_ao_parar"

    def test_get_sem_estado_responde_parada(self, serve, tmp_path: Path,
                                            monkeypatch) -> None:
        monkeypatch.chdir(tmp_path)
        srv = serve(make_orch(tmp_path))
        status, body, _h = _request(srv.bound_port, "GET", "/admin/dev/sessao")
        assert status == 200
        data = _json_response((status, body, _h))
        assert data["ok"] is True
        assert data["ativo"] is False and data["status"] == "parada"
        assert data["caixa_pendente"] == 0
        assert "log_tail" in data

    def test_get_normaliza_sessao_com_processo_morto(
        self, serve, tmp_path: Path, monkeypatch
    ) -> None:
        """Crash/restart derruba o processo sem registrar: o painel NUNCA
        pode continuar mentindo 'executando' — o GET normaliza o estado."""
        monkeypatch.chdir(tmp_path)
        (tmp_path / "data").mkdir()
        (tmp_path / "data/dev_sessao.json").write_text(
            json.dumps({"ativo": True, "pid": 999_999, "status": "executando"}),
            encoding="utf-8",
        )
        srv = serve(make_orch(tmp_path))
        status, body, _h = _request(srv.bound_port, "GET", "/admin/dev/sessao")
        assert status == 200
        data = _json_response((status, body, _h))
        assert data["ativo"] is False
        assert data["status"] == "interrompida"
        assert data["motivo"] == "processo_ausente"
        estado = json.loads(
            (tmp_path / "data/dev_sessao.json").read_text(encoding="utf-8")
        )
        assert estado["ativo"] is False  # disco corrigido junto

    def test_caixa_roundtrip_resposta_do_dono(self, serve, tmp_path: Path,
                                              monkeypatch) -> None:
        """POST grava a resposta do dono, GET devolve, DELETE limpa."""
        monkeypatch.chdir(tmp_path)
        srv = serve(make_orch(tmp_path))
        status, body, _h = _request(srv.bound_port, "GET", "/admin/dev/caixa")
        data = _json_response((status, body, _h))
        assert status == 200 and data["total"] == 0 and data["pendentes"] == 0

        status, body, _h = _request(
            srv.bound_port, "POST", "/admin/dev/caixa",
            body={"texto": "pode seguir com o deploy de teste"},
        )
        data = _json_response((status, body, _h))
        assert data["ok"] is True and data["mensagem"]["de"] == "dono"
        assert data["mensagem"]["texto"] == "pode seguir com o deploy de teste"

        status, body, _h = _request(srv.bound_port, "GET", "/admin/dev/caixa")
        data = _json_response((status, body, _h))
        assert data["total"] == 1 and data["mensagens"][0]["de"] == "dono"

        status, _, _h = _request(
            srv.bound_port, "DELETE", "/admin/dev/caixa"
        )
        assert status == 200
        status, body, _h = _request(srv.bound_port, "GET", "/admin/dev/caixa")
        assert _json_response((status, body, _h))["total"] == 0

    def test_caixa_conta_autorizacoes_pendentes(self, serve, tmp_path: Path,
                                                monkeypatch) -> None:
        """Pergunta do sistema sem resposta conta como pendente; a
        respondida não — é assim que o painel acende o alerta."""
        monkeypatch.chdir(tmp_path)
        (tmp_path / "data").mkdir()
        (tmp_path / "data/dev_caixa.json").write_text(
            json.dumps([
                {"id": "1", "de": "sistema", "tipo": "pedir_autorizacao",
                 "texto": "posso subir o APK?", "respondida": False},
                {"id": "2", "de": "dono", "tipo": "resposta",
                 "texto": "não", "respondida": False},
                {"id": "3", "de": "sistema", "tipo": "pedir_autorizacao",
                 "texto": "reinício o od-core?", "respondida": True},
                {"id": "4", "de": "sistema", "tipo": "info",
                 "texto": "sessão iniciada", "respondida": False},
            ]),
            encoding="utf-8",
        )
        srv = serve(make_orch(tmp_path))
        status, body, _h = _request(srv.bound_port, "GET", "/admin/dev/caixa")
        data = _json_response((status, body, _h))
        assert data["total"] == 4 and data["pendentes"] == 1

    def test_caixa_validacoes_de_texto(self, serve, tmp_path: Path,
                                       monkeypatch) -> None:
        monkeypatch.chdir(tmp_path)
        srv = serve(make_orch(tmp_path))
        status, _, _h = _request(
            srv.bound_port, "POST", "/admin/dev/caixa", body={"texto": "   "}
        )
        assert status == 400
        status, _, _h = _request(
            srv.bound_port, "POST", "/admin/dev/caixa", body=["não", "é", "objeto"]
        )
        assert status == 400  # body não-objeto
        status, _, _h = _request(
            srv.bound_port, "POST", "/admin/dev/caixa",
            body={"texto": "x" * 4001},
        )
        assert status == 400

    def test_caixa_corta_historico_encorpado(self, serve, tmp_path: Path,
                                             monkeypatch) -> None:
        """Mais de 500 mensagens → só as 400 mais recentes ficam (o disco
        não vira depósito de conversa eterna)."""
        monkeypatch.chdir(tmp_path)
        (tmp_path / "data").mkdir()
        velhas = [
            {"id": str(i), "de": "sistema", "tipo": "info",
             "texto": f"msg {i}", "respondida": False}
            for i in range(501)
        ]
        (tmp_path / "data/dev_caixa.json").write_text(
            json.dumps(velhas), encoding="utf-8"
        )
        srv = serve(make_orch(tmp_path))
        status, body, _h = _request(
            srv.bound_port, "POST", "/admin/dev/caixa", body={"texto": "nova"}
        )
        assert status == 200
        # 400 velhas restantes + a nova
        assert _json_response((status, body, _h))["total"] == 401

    def test_painel_admin_tem_os_controles_da_sessao(
        self, serve, tmp_path: Path
    ) -> None:
        """Guarda do HTML: os ids que o JS do painel referencia existem —
        clique quebrado no ar é o bug de 2026-09-26 que a gente não repete."""
        srv = serve(make_orch(tmp_path))
        status, body, _h = _request(srv.bound_port, "GET", "/admin")
        assert status == 200
        html = body.decode("utf-8")
        for identificador in (
            "sess-ativar", "sess-parar", "sess-cli", "sess-estado",
            "sess-caixa", "sess-resposta", "sess-enviar", "sess-log",
            "sess-info", "sess-msg", "sess-limpar-caixa",
        ):
            assert f'id="{identificador}"' in html, identificador

    def test_painel_lista_as_clis_na_ordem_medida(
        self, serve, tmp_path: Path
    ) -> None:
        """19/11: o seletor de CLI mostra TODAS as CLIs, na ordem medida.

        Antes só havia auto/OpenCode/Kilo no HTML, escondendo as outras 11 da
        cascata e ignorando a reordenação (Kilo, Agy, …).
        """
        from integrations.api.server import APIHandler

        srv = serve(make_orch(tmp_path))
        status, body, _h = _request(srv.bound_port, "GET", "/admin")
        assert status == 200
        html = body.decode("utf-8")
        escolhas = [
            v for v in APIHandler.SESSAO_CLIS
            if f'<option value="{v}">' in html
        ]
        assert escolhas == list(APIHandler.SESSAO_CLIS)
        assert "__SESSAO_CLIS_OPCOES__" not in html

    def test_ordem_no_painel_canal_logo_abaixo_das_ideias(
        self, serve, tmp_path: Path
    ) -> None:
        """Decisão do dono (08/10): a seção 'Canal de desenvolvimento' fica
        LOGO ABAIXO de 'Ideias (txt.txt)' — ordem travada na suíte."""
        srv = serve(make_orch(tmp_path))
        status, body, _h = _request(srv.bound_port, "GET", "/admin")
        assert status == 200
        html = body.decode("utf-8")
        i_ideias = html.index("<h2>Ideias (txt.txt)</h2>")
        i_canal = html.index("<h2>Canal de desenvolvimento</h2>")
        i_limitacoes = html.index("<h2>Limitações (registro automático)</h2>")
        assert i_ideias < i_canal < i_limitacoes
        # a seção do canal inteira entre as duas, sem nada da fila antiga
        trecho = html[i_ideias:i_limitacoes]
        assert 'id="sess-ativar"' in trecho
        assert "Fila manual" not in trecho and "dev-texto" not in trecho


# ===========================================================================
# Canal de ideias do dono (txt.txt) + Casa de Limitações (v1.13.0)
# ===========================================================================

class TestAdminIdeias:
    """GET/PUT/DELETE /admin/ideias — o dono escreve ideias e pedidos de
    informação no txt.txt pelo painel (site/app), sem SSH."""

    def test_put_grava_e_get_le(self, serve, tmp_path: Path,
                                monkeypatch) -> None:
        monkeypatch.chdir(tmp_path)
        srv = serve(make_orch(tmp_path))
        status, body, _h = _request(
            srv.bound_port, "PUT", "/admin/ideias",
            body={"conteudo": "ideia: action de cotação do dólar"},
        )
        assert status == 200
        status, body, _h = _request(srv.bound_port, "GET", "/admin/ideias")
        assert status == 200
        data = _json_response((status, body, _h))
        assert data["ok"] is True
        assert "cotação do dólar" in data["conteudo"]
        assert (tmp_path / "txt.txt").read_text(encoding="utf-8") == (
            "ideia: action de cotação do dólar"
        )

    def test_put_vazio_e_valido(self, serve, tmp_path: Path,
                                monkeypatch) -> None:
        monkeypatch.chdir(tmp_path)
        srv = serve(make_orch(tmp_path))
        status, body, _h = _request(
            srv.bound_port, "PUT", "/admin/ideias", body={"conteudo": ""},
        )
        assert status == 200
        assert (tmp_path / "txt.txt").read_text(encoding="utf-8") == ""

    def test_put_muito_longo_400(self, serve, tmp_path: Path,
                                 monkeypatch) -> None:
        monkeypatch.chdir(tmp_path)
        srv = serve(make_orch(tmp_path))
        status, body, _h = _request(
            srv.bound_port, "PUT", "/admin/ideias",
            body={"conteudo": "x" * 20001},
        )
        assert status == 400

    def test_delete_zera_idempotente(self, serve, tmp_path: Path,
                                     monkeypatch) -> None:
        monkeypatch.chdir(tmp_path)
        srv = serve(make_orch(tmp_path))
        _request(srv.bound_port, "PUT", "/admin/ideias",
                 body={"conteudo": "algo"})
        for _ in range(2):  # idempotente
            status, body, _h = _request(
                srv.bound_port, "DELETE", "/admin/ideias")
            assert status == 200
        assert (tmp_path / "txt.txt").read_text(encoding="utf-8") == ""

    def test_sem_admin_401(self, serve, tmp_path: Path,
                           monkeypatch) -> None:
        monkeypatch.chdir(tmp_path)
        cfg = APIConfig(port=0, api_key="segredo123", rate_limit_max=0)
        srv = serve(make_orch(tmp_path), config=cfg)
        status, _, _h = _request(srv.bound_port, "GET", "/admin/ideias",
                                 api_key="errada")
        assert status == 401


class TestAdminLimitacoes:
    """GET/DELETE /admin/limitacoes — o que o sistema NÃO soube responder,
    registrado sozinho (Casa de Limitações, v1.13.0)."""

    def test_vazio_quando_nunca_registrou(self, serve, tmp_path: Path,
                                          monkeypatch) -> None:
        monkeypatch.chdir(tmp_path)
        srv = serve(make_orch(tmp_path))
        status, body, _h = _request(
            srv.bound_port, "GET", "/admin/limitacoes")
        assert status == 200
        data = _json_response((status, body, _h))
        assert data["ok"] is True and data["total"] == 0

    def test_entrada_registrada_aparece(self, serve, tmp_path: Path,
                                        monkeypatch) -> None:
        monkeypatch.chdir(tmp_path)
        from core.limitacoes import registrar_limitacao
        registrar_limitacao(
            "fallback_honesto_esgotado", "qual o valor do dólar"
        )
        srv = serve(make_orch(tmp_path))
        status, body, _h = _request(
            srv.bound_port, "GET", "/admin/limitacoes")
        data = _json_response((status, body, _h))
        assert data["total"] == 1
        e = data["entradas"][0]
        assert e["motivo"] == "fallback_honesto_esgotado"
        assert e["pergunta"] == "qual o valor do dólar"
        assert e["ts"]  # ISO presente

    def test_delete_limpa(self, serve, tmp_path: Path, monkeypatch) -> None:
        monkeypatch.chdir(tmp_path)
        from core.limitacoes import registrar_limitacao, limpar_limitacoes
        registrar_limitacao("action_degradada:weather_city", "clima em X")
        srv = serve(make_orch(tmp_path))
        status, body, _h = _request(
            srv.bound_port, "DELETE", "/admin/limitacoes")
        assert status == 200
        data = _json_response((status, body, _h))
        assert data["ok"] is True and data["total"] == 0
        limpar_limitacoes()  # higiene entre testes


class TestAdminVigia:
    """GET/POST /admin/vigia* (19/11) — o alerta "dispositivo desconhecido
    na rede" mandava responder sem dizer ONDE; o painel virou o canal.

    O inventário do vigia é isolado em tmp_path (o arquivo real de
    produção nunca é tocado por estes testes)."""

    @staticmethod
    def _isolado(
        tmp_path: Path, monkeypatch, pendentes: str = "[]",
        pendentes_seg: str = "[]",
    ):
        from tools.monitor import network_watchdog as vigia
        monkeypatch.setattr(vigia, "LOG_DIR", tmp_path)
        monkeypatch.setattr(
            vigia, "LOG_FILE", tmp_path / "network_watchdog.log")
        monkeypatch.setattr(
            vigia, "ESTADO_FILE", tmp_path / "network_watchdog_estado.json")
        (tmp_path / "network_watchdog_estado.json").write_text(json.dumps({
            "dispositivos": {"AA:BB:CC:DD:EE:FF": {
                "ip": "192.168.0.9", "nome": "Celular da Lu",
                "conhecido": False, "primeira_vez": "2026-11-16T18:09:50",
                "ultima_vez": "2026-11-19T10:33:50", "fabricante": "X",
                "nota": "",
            }},
            "pendentes_novos": json.loads(pendentes),
            "pendentes_seguranca": json.loads(pendentes_seg),
            "ciclos": 12,
            "ultima_varredura": {"ts": "2026-11-19T14:00:00"},
        }), encoding="utf-8")

    def test_sem_inventario_devolve_existe_falso(
        self, serve, tmp_path: Path, monkeypatch,
    ) -> None:
        from tools.monitor import network_watchdog as vigia
        monkeypatch.setattr(
            vigia, "ESTADO_FILE", tmp_path / "nao-existe.json")
        srv = serve(make_orch(tmp_path))
        status, body, _h = _request(srv.bound_port, "GET", "/admin/vigia")
        data = _json_response((status, body, _h))
        assert status == 200
        assert data["ok"] is True and data["existe"] is False
        assert data["pendentes"] == []
        assert data["pendentes_seguranca"] == []
        assert data["total_seguranca"] == 0

    def test_pendente_sai_numerado_com_status(
        self, serve, tmp_path: Path, monkeypatch,
    ) -> None:
        self._isolado(
            tmp_path, monkeypatch,
            '[{"mac": "AA:BB:CC:DD:EE:FF", "ip": "192.168.0.9",'
            ' "fabricante": "X", "desde": "2026-11-16T18:09:50"}]',
        )
        srv = serve(make_orch(tmp_path))
        status, body, _h = _request(srv.bound_port, "GET", "/admin/vigia")
        data = _json_response((status, body, _h))
        assert data["existe"] is True and data["total"] == 1
        p = data["pendentes"][0]
        assert p["n"] == 1                      # o dono responde o número
        assert p["mac"] == "AA:BB:CC:DD:EE:FF"
        assert p["nome"] == "Celular da Lu"     # projeção rica do vigia
        assert p["ultima_vez"] == "2026-11-19T10:33:50"
        assert p["conectado"] is False          # fora da rede agora
        assert data["ciclos"] == 12

    def test_rastreio_de_entradas_e_silencio_no_painel(
        self, serve, tmp_path: Path, monkeypatch,
    ) -> None:
        """19/12: entradas, hora da entrada, silêncio >24h e MAC
        aleatorizado chegam ao painel (merge sobre `resumo_pendentes`,
        sem tocar em actions.py). Datas relativas ao relógio de teste."""
        from datetime import datetime, timedelta, timezone

        fuso = timezone(timedelta(hours=-3))
        janela_nova = (datetime.now(fuso)
                       - timedelta(hours=2)).isoformat(timespec="seconds")
        janela_velha = (datetime.now(fuso)
                        - timedelta(days=6)).isoformat(timespec="seconds")
        self._isolado(
            tmp_path, monkeypatch,
            json.dumps([
                {"mac": "B2:D8:33:98:63:FF", "ip": "192.168.0.235",
                 "fabricante": "desconhecido", "desde": janela_velha,
                 "entradas": 3, "ultima_entrada": janela_nova},
                {"mac": "D6:15:EE:FF:76:B5", "ip": "192.168.0.171",
                 "fabricante": "desconhecido", "desde": janela_velha,
                 "entradas": 1, "ultima_entrada": janela_velha},
            ]),
        )
        srv = serve(make_orch(tmp_path))
        status, body, _h = _request(srv.bound_port, "GET", "/admin/vigia")
        data = _json_response((status, body, _h))
        assert status == 200 and data["total"] == 2
        ativo, velho = data["pendentes"]
        # voltou 3x e a janela atual tem 2 h → alertando
        assert ativo["entradas"] == 3
        assert ativo["ultima_entrada"] == janela_nova
        assert ativo["silenciado"] is False
        assert ativo["saiu_em"] is None
        assert ativo["aleatorizado"] is True    # B2 = bit local ligado
        # 6 dias na mesma janela → silenciado (some do Telegram)
        assert velho["silenciado"] is True
        assert velho["aleatorizado"] is True    # D6 = bit local ligado

    def test_conhecer_pelo_painel_encerra_a_pendencia(
        self, serve, tmp_path: Path, monkeypatch,
    ) -> None:
        from tools.monitor import network_watchdog as vigia
        self._isolado(
            tmp_path, monkeypatch,
            '[{"mac": "AA:BB:CC:DD:EE:FF", "ip": "192.168.0.9",'
            ' "fabricante": "X", "desde": "2026-11-16T18:09:50"}]',
        )
        monkeypatch.setattr(vigia, "vizinhos_sem_ping", lambda rede=None: {})
        srv = serve(make_orch(tmp_path))
        status, body, _h = _request(
            srv.bound_port, "POST", "/admin/vigia/conhecer",
            body={"alvo": "AA:BB:CC:DD:EE:FF", "nome": "Celular da Lu"},
        )
        data = _json_response((status, body, _h))
        assert status == 200 and data["ok"] is True
        assert data["reconhecido"] is True
        salvo = json.loads(
            (tmp_path / "network_watchdog_estado.json").read_text("utf-8"))
        assert salvo["pendentes_novos"] == []          # pendência encerrada
        assert salvo["dispositivos"]["AA:BB:CC:DD:EE:FF"]["conhecido"] is True

    def test_conhecer_sem_alvo_com_um_pendente_funciona(
        self, serve, tmp_path: Path, monkeypatch,
    ) -> None:
        """Botão do painel sem alvo = o único pendente (regra 14)."""
        from tools.monitor import network_watchdog as vigia
        self._isolado(
            tmp_path, monkeypatch,
            '[{"mac": "AA:BB:CC:DD:EE:FF", "ip": "192.168.0.9",'
            ' "fabricante": "X", "desde": "2026-11-16T18:09:50"}]',
        )
        monkeypatch.setattr(vigia, "vizinhos_sem_ping", lambda rede=None: {})
        srv = serve(make_orch(tmp_path))
        status, body, _h = _request(
            srv.bound_port, "POST", "/admin/vigia/conhecer", body={})
        data = _json_response((status, body, _h))
        assert status == 200 and data["ok"] is True
        assert data["mac"] == "AA:BB:CC:DD:EE:FF"

    def test_bloquear_sem_chrome_e_degradacao_honesta(
        self, serve, tmp_path: Path, monkeypatch,
    ) -> None:
        """Sem senha do roteador o handler devolve o rc=2 como está —
        nunca 200 fingindo que bloqueou."""
        from tools.monitor import network_watchdog as vigia
        self._isolado(
            tmp_path, monkeypatch,
            '[{"mac": "AA:BB:CC:DD:EE:FF", "ip": "192.168.0.9",'
            ' "fabricante": "X", "desde": "2026-11-16T18:09:50"}]',
        )
        monkeypatch.setattr(vigia, "bloquear", lambda mac: 2)
        srv = serve(make_orch(tmp_path))
        status, body, _h = _request(
            srv.bound_port, "POST", "/admin/vigia/bloquear",
            body={"alvo": "AA:BB:CC:DD:EE:FF"},
        )
        data = _json_response((status, body, _h))
        assert status == 200 and data["ok"] is False
        assert "ROUTER_ADMIN_PASSWORD" in str(data.get("error", ""))
        # a pendência NÃO foi encerrada por um bloqueio que não ocorreu
        salvo = json.loads(
            (tmp_path / "network_watchdog_estado.json").read_text("utf-8"))
        assert len(salvo["pendentes_novos"]) == 1

    def test_body_grande_e_400(self, serve, tmp_path: Path,
                               monkeypatch) -> None:
        srv = serve(make_orch(tmp_path))
        status, body, _h = _request(
            srv.bound_port, "POST", "/admin/vigia/conhecer",
            body={"alvo": "x" * 65},
        )
        assert status == 400

    def test_sem_admin_401(self, serve, tmp_path: Path) -> None:
        cfg = APIConfig(port=0, api_key="segredo123", rate_limit_max=0)
        srv = serve(make_orch(tmp_path), config=cfg)
        for metodo, rota in (("GET", "/admin/vigia"),
                             ("POST", "/admin/vigia/conhecer"),
                             ("POST", "/admin/vigia/bloquear")):
            status, _, _h = _request(srv.bound_port, metodo, rota,
                                     api_key="errada")
            assert status == 401, rota

    def test_secao_no_painel_com_botao_e_endpoints(
        self, tmp_path: Path,
    ) -> None:
        from integrations.api.server import _ADMIN_PAGE_HTML
        html = _ADMIN_PAGE_HTML
        assert "Vigia da Rede (dispositivo desconhecido)" in html
        for ident in ("vigia-lista", "vigia-resumo", "vigia-msg",
                      "vigia-refresh", "vigia-seg-box", "vigia-seg-texto"):
            assert f'id="{ident}"' in html, ident
        assert 'data-alvo="seguranca"' in html
        js = html[html.index("--- Vigia da Rede"):]
        assert 'fetch("/admin/vigia"' in js
        assert '"/admin/vigia/" + acao' in js      # conhecer | bloquear
        assert 'vigiaAcao("conhecer"' not in js    # dispatch por data-acao
        assert 'data-acao="conhecer"' in js
        assert 'data-acao="bloquear"' in js
        assert "vigiaLoad()" in html            # entra no carregarTudo

    def test_seguranca_sai_no_status_e_reconhece_pelo_painel(
        self, serve, tmp_path: Path, monkeypatch,
    ) -> None:
        from tools.monitor import network_watchdog as vigia
        self._isolado(
            tmp_path, monkeypatch,
            pendentes="[]",
            pendentes_seg='[{"origem": "sshd", "msg": "Failed password", '
                          '"ts_evento": "2026-12-02T14:37:55-03:00"}]',
        )
        monkeypatch.setattr(vigia, "vizinhos_sem_ping", lambda rede=None: {})
        srv = serve(make_orch(tmp_path))
        st, corpo, _h = _request(srv.bound_port, "GET", "/admin/vigia")
        dados = _json_response((st, corpo, _h))
        assert st == 200
        assert dados["total"] == 0
        assert dados["total_seguranca"] == 1
        assert dados["pendentes_seguranca"][0]["origem"] == "sshd"

        st2, corpo2, _h2 = _request(
            srv.bound_port, "POST", "/admin/vigia/conhecer",
            body={"alvo": "seguranca"},
        )
        res = _json_response((st2, corpo2, _h2))
        assert st2 == 200 and res["ok"] is True
        assert res["tipo"] == "seguranca"
        salvo = json.loads(
            (tmp_path / "network_watchdog_estado.json").read_text("utf-8"))
        assert salvo["pendentes_seguranca"] == []


class TestCantoresIndesejadosNaCuradoria:
    """Fila A2 (09/11): a lista de cantores indesejados, que até então só
    existia em arquivo + API, ganhou o atalho no painel /admin.
    31/12/2026 (135ª, ordem do dono: *"vamos para admin radio - acervo e
    cantores. essa pagina deve ser mesclada com curadoria, são o mesmo
    assunto"*): a antiga seção "Rádio — acervo e cantores" saiu do /admin e
    o atalho mora agora na página /radio-curadoria, junto com o resto da
    curadoria.

    Guardas: (a) a página usa os MESMOS endpoints de 05/11 — rota nova
    aqui seria fonte paralela; (b) o nome digitado pelo dono nunca vira
    HTML (createElement/textContent, sem `data-nome`); (c) a lista carrega
    junto com o resto da página.
    """

    @staticmethod
    def _pagina() -> str:
        from pathlib import Path

        raiz = Path(__file__).resolve().parents[1]
        return (raiz / "site_admin" / "radio-curadoria.html").read_text(
            encoding="utf-8")

    def _js_da_secao(self) -> str:
        html = self._pagina()
        inicio = html.index("// --- Cantores indesejados")
        fim = html.index("// --- Atualizador do acervo")
        return html[inicio:fim]

    def test_cantores_na_pagina_curadoria_usa_os_endpoints_existentes(self) -> None:
        from integrations.api.server import _ADMIN_PAGE_HTML

        html = self._pagina()
        assert "Cantores indesejados" in html
        for ident in ("crCantorNome", "crCantorAdd", "crCantorRefresh",
                      "crCantores", "crCantorPendentes", "crCantorArquivo"):
            assert f'id="{ident}"' in html, ident
        # Curadoria (17/11): excluir música e as duas listas de pares.
        for ident in ("crBusca", "crMusicas", "crBlqArtista", "crBlqTitulo",
                      "crBlqAdd", "crBloqueadas", "crExcArtista",
                      "crExcTitulo", "crExcAdd", "crExcecoes", "crDecisoes"):
            assert f'id="{ident}"' in html, ident

        js = self._js_da_secao()
        assert 'fetch("/api/radio/cantores"' in js
        assert 'method: "POST"' in js and 'method: "DELETE"' in js
        assert '"/admin/cantores"' not in html      # nenhuma rota inventada

        # entra no carregamento da página
        assert "crCarrega(\"\");" in html
        assert "cantoresCarrega();" in html

        # a antiga seção SAIU do /admin (mesclada, não duplicada)
        assert "Rádio — acervo e cantores" not in _ADMIN_PAGE_HTML
        assert 'id="cantor-nome"' not in _ADMIN_PAGE_HTML
        assert 'id="mus-busca"' not in _ADMIN_PAGE_HTML

    def test_nome_do_cantor_nao_vira_html(self) -> None:
        import re as _re

        js = self._js_da_secao()
        # o nome é escrito só via textContent (nunca em atributo nem HTML)
        assert "span.textContent = nome" in js
        assert "data-nome" not in js
        assert "data-i=" not in js
        # innerHTML só é usado para limpar (""), nunca com conteúdo/nome
        assert not _re.search(r'\.innerHTML\s*=(?!\s*"";)', js), (
            "cantores: innerHTML recebeu conteúdo — use textContent")


class TestMarketplaceLigadoNaAPI:
    """/admin/marketplace/* deixa de ser 503 permanente (achado 02/12).

    O campo `marketplace` nunca existiu em `APIConfig`: o serviço de 09/11
    era construído em lugar nenhum e toda rota caía no `getattr` → 503,
    tanto no site quanto no app. Estes testes fixam o contrato do repasse.
    """

    class _Servico:
        def buscar(self, categoria="", tag="", query=""):
            return []

        def categorias(self):
            return []

        def tags(self):
            return []

    def test_campo_existe_e_padrao_e_none(self) -> None:
        assert APIConfig(port=0).marketplace is None

    def test_catalogo_responde_200_com_servico_ligado(self, serve) -> None:
        cfg = APIConfig(port=0, rate_limit_max=0, api_key="segredo123",
                        marketplace=self._Servico())
        srv = serve(None, config=cfg)
        status, corpo, _ = _request(
            srv.bound_port, "GET", "/admin/marketplace/catalogo",
            api_key="segredo123",
        )
        dados = json.loads(corpo.decode("utf-8"))
        assert status == 200
        assert dados["ok"] is True
        assert dados["plugins"] == []

    def test_catalogo_abre_com_sessao_do_admin(self, serve,
                                               tmp_path: Path) -> None:
        """16/12: a página /marketplace agora envia o Bearer da sessão do
        login (od_session_token), não só X-API-Key. Com a sessão de admin,
        /admin/marketplace/catalogo abre (200) — era 401 e a página dizia
        "Erro ao carregar catálogo"."""
        from integrations.api.auth import UserStore
        db = Database(tmp_path / "roles.db")
        store = UserStore(db)
        store.register("dono", "dono@example.com", "senha-dono-123")
        cfg = APIConfig(port=0, rate_limit_max=0, user_store=store,
                        owner_username="dono",
                        site_dir=str(Path("site").resolve()),
                        marketplace=self._Servico())
        srv = serve(None, config=cfg)
        s, body, _ = _request(
            srv.bound_port, "POST", "/auth/login",
            body={"username": "dono", "password": "senha-dono-123"})
        assert s == 200, body
        token = _json_response((s, body, _))["token"]
        st, cat, _ = _request(
            srv.bound_port, "GET", "/admin/marketplace/catalogo",
            headers={"Authorization": "Bearer " + token})
        assert st == 200, cat[:300]
        dados = json.loads(cat.decode("utf-8"))
        assert dados["ok"] is True and dados["plugins"] == []

    def test_sem_servico_continua_503(self, serve) -> None:
        cfg = APIConfig(port=0, rate_limit_max=0, api_key="segredo123")
        srv = serve(None, config=cfg)
        status, corpo, _ = _request(
            srv.bound_port, "GET", "/admin/marketplace/catalogo",
            api_key="segredo123",
        )
        dados = json.loads(corpo.decode("utf-8"))
        assert status == 503
        assert dados["error"] == "marketplace_indisponivel"
