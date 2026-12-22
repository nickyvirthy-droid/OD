"""
OMEGA DRAKON • CORE
Tecnologia que respira.
Módulo: core/capabilities.py
Descrição: Manifesto de capacidades do OmegaDrakon — inventário estruturado
           de TODAS as capacidades do sistema (core, memória, orquestração,
           execução, integrações, sensorial, observabilidade e runtime), com
           status de ativação no runtime (active/available/partial/dormant),
           origem legada, fase do roadmap e caminho do código.

           O manifesto é a resposta a "o que o sistema consegue fazer?" —
           consultável por:
             - CLI:    .venv/bin/python runtime/launcher.py capabilities
             - API:    GET /capabilities (X-API-Key)
             - Bot:    /capacidades (admin)
             - Código: from core.capabilities import capabilities_manifest

           Status:
             - active    → ligado no od-core em produção (launcher modo "all")
             - available → implementado + testado, utilizável, sem auto-start
             - partial   → parcialmente exposto (ex.: face detection off por
                           default)
             - dormant   → implementado + testado, MAS sem trigger no runtime
                           (nenhum dormente desde v0.27.4 — loop fechado)
Interface Viva: Nicky Virthy
Arquiteto: Alex Projeti

Baseado em:
  - docs/ROADMAP_ABSORCAO.md (37/37 capacidades, Fases 1–7)
  - docs/CAPACIDADES.md (visão humana)
  - docs/ACTIONS_CORRESPONDENCIA.md (catálogo de 56 actions NV → OD)
"""

from __future__ import annotations

import json
import os
import pathlib
from datetime import datetime, timezone
from typing import Any, Optional

__signature__ = "OD // CORE"

# Raiz do repositório (core/capabilities.py → core/ → raiz).
_REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
_ENV_PATH = _REPO_ROOT / ".env"


def _env_file_value(name: str, path: pathlib.Path = _ENV_PATH) -> Optional[str]:
    """Lê um valor do `.env` da raiz (stdlib — sem python-dotenv)."""
    if not path.exists():
        return None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        if key.strip() == name:
            return value.strip().strip('"').strip("'")
    return None


# Versão atual do sistema.
#
# Regra de trabalho: a versão do sistema é mantida em OD_VERSION no `.env`
# (raiz do projeto). Quando a versão mudar, atualize OD_VERSION no `.env`.
# Qualquer lugar que exponha a versão (API, capabilities, bot, CLI) lê esse
# valor em runtime, para que uma única atualização no `.env` refletir em todo
# o sistema.
#
# Resolução (nesta ordem): os.environ → OD_VERSION do `.env` → fallback
# congelado em disco (usado só em ambiente sem .env, ex: CI isolado).
# O `.env` é lido aqui porque nem todo entrypoint passa pelo carregador do
# launcher (ex: uvicorn subindo a API direto) — sem isso a versão do `.env`
# não chegaria ao manifesto.
#
# O fallback congelado é POLÍTICA, não descuido (dívida técnica §4,
# fechada 23/10): a política §5.2 de docs/VERSIONAMENTO.md manda o
# literal acompanhar a versão vigente em cada bump, e a guarda
# tests/test_version_policy.py::test_fallback_congelado_e_a_versao_vigente
# derruba a suíte quando o literal fica velho — sem essa trava o CI
# (checkout limpo, sem .env) validaria uma versão fantasma.
OD_VERSION = (
    os.environ.get("OD_VERSION")
    or _env_file_value("OD_VERSION")
    or "1.49.30"
)

# Status válidos.
ACTIVE = "active"
AVAILABLE = "available"
PARTIAL = "partial"
DORMANT = "dormant"

# ---------------------------------------------------------------------------
# Inventário de capacidades
# ---------------------------------------------------------------------------

# Campos: id, name, category, description, source, phase, status, path
# category: core | memory | orchestration | execution | integrations |
#           sensorial | observability | runtime
CAPABILITIES: list[dict[str, str]] = [
    # --- CORE (Fase 1) ------------------------------------------------------
    {
        "id": "config-manager",
        "name": "Config Manager (YAML + env)",
        "category": "core",
        "description": "Configuração centralizada com defaults, YAML e vars OD_*.",
        "source": "Nicky",
        "phase": "Fase 1.1",
        "status": ACTIVE,
        "path": "configs/manager.py",
    },
    {
        "id": "security-layer",
        "name": "Security Layer (policy→permission→scope→approval→audit)",
        "category": "core",
        "description": "Gate de TODA execução/ação; modos compatibility/soft/strict.",
        "source": "NV",
        "phase": "Fase 1.2",
        "status": ACTIVE,
        "path": "core/security/",
    },
    {
        "id": "logger",
        "name": "Logger NICKY (logs estruturados)",
        "category": "core",
        "description": "Protocolo [NICKY][INFO|WARN|CRIT|ONLINE] chave=valor.",
        "source": "NV",
        "phase": "Fase 1.3",
        "status": ACTIVE,
        "path": "core/logger.py",
    },
    {
        "id": "event-bus",
        "name": "Event Bus (pub/sub async)",
        "category": "core",
        "description": "Barramento de eventos (mqtt.message, presence.changed, audit.record...).",
        "source": "Nicky",
        "phase": "Fase 1",
        "status": ACTIVE,
        "path": "core/event_bus.py",
    },
    {
        "id": "state-manager",
        "name": "State Manager",
        "category": "core",
        "description": "Estado tipado do núcleo.",
        "source": "Nicky",
        "phase": "Fase 1",
        "status": ACTIVE,
        "path": "core/state.py",
    },
    {
        "id": "message-router",
        "name": "Message Router",
        "category": "core",
        "description": "Roteamento de mensagens entre camadas.",
        "source": "Nicky",
        "phase": "Fase 1",
        "status": ACTIVE,
        "path": "core/router.py",
    },
    # --- MEMÓRIA (Fase 2) ---------------------------------------------------
    {
        "id": "history",
        "name": "Conversation History (ChatML)",
        "category": "memory",
        "description": "Histórico por usuário/perfil em JSON.",
        "source": "Nicky",
        "phase": "Fase 2.1",
        "status": ACTIVE,
        "path": "memory/history.py",
    },
    {
        "id": "cache",
        "name": "Cache LLM (SHA-256 + deduplicação)",
        "category": "memory",
        "description": "Cache de respostas por hash normalizado + perfil.",
        "source": "Nicky",
        "phase": "Fase 2.2",
        "status": ACTIVE,
        "path": "memory/cache.py",
    },
    {
        "id": "quick-responses",
        "name": "Quick Responses (AIML legado)",
        "category": "memory",
        "description": "Respostas instantâneas sem LLM (etapa 3 do pipeline).",
        "source": "Nicky",
        "phase": "Fase 2.3",
        "status": ACTIVE,
        "path": "memory/quick_responses.py",
    },
    {
        "id": "vector-rag",
        "name": "Vector Memory / RAG",
        "category": "memory",
        "description": "Memória vetorial com provider plugável (stdlib).",
        "source": "Nicky",
        "phase": "Fase 2.4",
        "status": ACTIVE,
        "path": "memory/vector.py",
    },
    {
        "id": "context",
        "name": "Context Manager (anti-estouro de tokens)",
        "category": "memory",
        "description": "Truncamento inteligente do histórico para o LLM.",
        "source": "Nexus",
        "phase": "Fase 2.5",
        "status": ACTIVE,
        "path": "memory/context.py",
    },
    # --- ORQUESTRAÇÃO (Fase 3) ----------------------------------------------
    {
        "id": "workflows",
        "name": "Workflow Engine (branching/nested/retries/timeouts)",
        "category": "orchestration",
        "description": "Pipeline orquestrado de steps; registrado via build_plugins.",
        "source": "NV",
        "phase": "Fase 3.1",
        "status": AVAILABLE,
        "path": "core/workflows.py",
    },
    {
        "id": "tool-loader",
        "name": "Tool Loader (plugins dinâmicos)",
        "category": "orchestration",
        "description": "Carregamento dinâmico de ferramentas/plugins.",
        "source": "Nexus",
        "phase": "Fase 3.2",
        "status": AVAILABLE,
        "path": "tools/loader.py",
    },
    {
        "id": "action-registry",
        "name": "Action Registry (56 actions, gate Security Layer)",
        "category": "orchestration",
        "description": "Registro tipado de actions com execução validada.",
        "source": "NV",
        "phase": "Fase 3.3",
        "status": ACTIVE,
        "path": "tools/registry.py",
    },
    {
        "id": "orchestrator",
        "name": "Orchestrator (pipeline 8 etapas + execute_action)",
        "category": "orchestration",
        "description": "rate limit → datetime → quick → cache → history → LLM → fallback → pós; executa ações via ActionRegistry com gate de role.",
        "source": "Nicky",
        "phase": "Fase 3.4 / Pós-Fase 7",
        "status": ACTIVE,
        "path": "core/orchestrator.py",
    },
    # --- EXECUÇÃO (Fase 4 + 6.6) --------------------------------------------
    {
        "id": "actions-catalog",
        "name": "Catálogo de 56 Actions (sistema/processo/docker/serviços/arquivos/git/db/introspecção)",
        "category": "execution",
        "description": "Ações operacionais executáveis via /executa e Orchestrator.execute_action.",
        "source": "NV",
        "phase": "Fase 4.4",
        "status": ACTIVE,
        "path": "tools/actions/",
    },
    {
        "id": "coder-engine",
        "name": "Coder Engine (sandbox→testes→backup→promoção)",
        "category": "execution",
        "description": "Modificação segura de código com rollback. ATIVO via RecoveryLoop (auto-reparo); /codigo no bot segue somente leitura (status/arvore).",
        "source": "NV",
        "phase": "Fase 4.1",
        "status": ACTIVE,
        "path": "core/coder.py",
    },
    {
        "id": "self-repair",
        "name": "Self Repair (detectar→gerar→reparar→verificar→rollback)",
        "category": "execution",
        "description": "Auto-correção mediada pelo Coder Engine. ATIVO no runtime via RecoveryLoop (ciclo periódico, v0.27.4).",
        "source": "Nexus",
        "phase": "Fase 4.2",
        "status": ACTIVE,
        "path": "core/self_repair.py",
    },
    {
        "id": "perception",
        "name": "Perception Syncer (telemetria CPU/RAM/disco/rede/portas/docker/processos)",
        "category": "execution",
        "description": "Análise do ambiente via /proc. ATIVO no runtime: Telemetry.collect() periódica alimenta o check 'perception' do Health Monitor (v0.27.4).",
        "source": "Nexus",
        "phase": "Fase 4.3",
        "status": ACTIVE,
        "path": "tools/telemetry.py",
    },
    {
        "id": "auto-extension",
        "name": "Auto Extension (geração de ferramentas via LLM)",
        "category": "execution",
        "description": "Gera código de ferramentas, valida (compile + allowlist) e registra com permission mediada. ATIVO: trigger exposto via /gerar no bot (v0.27.4).",
        "source": "Nexus",
        "phase": "Fase 6.6",
        "status": ACTIVE,
        "path": "tools/auto_extension/",
    },
    {
        "id": "recovery-loop",
        "name": "RecoveryLoop (percepção + auto-reparo cíclico)",
        "category": "execution",
        "description": "Ciclo periódico que fecha o loop de auto-recuperação: coleta telemetria → check 'perception' no health → varre .py e repara via Self Repair mediado pelo Coder (OD_RECOVERY_INTERVAL_S, default 300s).",
        "source": "OD",
        "phase": "v0.27.4",
        "status": ACTIVE,
        "path": "core/recovery.py",
    },
    {
        "id": "plugin-system",
        "name": "Plugin System (hot-reload, 3 contratos)",
        "category": "execution",
        "description": "Carrega plugins de plugins/ (hoje 0 plugins reais).",
        "source": "NV",
        "phase": "Fase 7.4",
        "status": ACTIVE,
        "path": "plugins/",
    },
    {
        "id": "nomad-tools",
        "name": "Ferramentas Nômade (9 containers Docker + actions de gestão)",
        "category": "execution",
        "description": "Kiwix, Stirling PDF, CyberChef, IT Tools, FlatNotes, File Browser, Calibre Web, Homebox, Vaultwarden (Homebox reativado em 17/10/2026, v1.38.0 — inventário do dono; monitorado pelo od-core desde o v1.39.0). Gerenciadas via actions nomad_tools_* (compose up/down/status/logs/restart, tailscale serve, ZIM download, Vaultwarden setup). Compose em docker/tools-compose.yaml (a2bba40). Acesso via Tailscale (nada exposto à internet).",
        "source": "Project NOMAD (Apache-2.0)",
        "phase": "v1.24.x",
        "status": AVAILABLE,
        "path": "docker/tools-compose.yaml",
    },
    {
        "id": "vault-cofre",
        "name": "Cofre do sistema (Vaultwarden via bw)",
        "category": "integrations",
        "description": "1ª das ferramentas interligadas (decisão do dono, 17/10): o sistema lê e escreve segredos no Vaultwarden self-hosted pelas actions vault_status/vault_list/vault_get/vault_set (categoria vault, só admin). Conta de SERVIÇO separada (OD_VAULT_EMAIL, criada pelo fluxo de registro com crypto oficial) — a conta e a master do dono NUNCA são usadas pelo sistema; master só no .env (nem argv, nem log); sessão destravada em memória; lista devolve só títulos e segredo só em vault_get. CLI bw pinado **2026.10.0 + Node 22** (OD_BW_BIN + wrapper com dispositivo próprio — o pin nasceu em 17/10 quando os 2026.x não decifravam as cifras do Vaultwarden 1.36; a 2026.10.0 foi medida ao vivo em 24/10 contra a 1.37.4 e migrou com E2E verde; Node 22 segue obrigatório). LAZY por desenho: cofre fora do ar degrada a ação, nunca o boot do od-core.",
        "source": "OD",
        "phase": "v1.35.0",
        "status": ACTIVE,
        "path": "integrations/vault.py",
    },
    {
        "id": "stirling-pdf",
        "name": "Stirling PDF (pipeline de documentos via API)",
        "category": "integrations",
        "description": "2ª das ferramentas interligadas (ordem aprovada pelo dono, 17/10: Vaultwarden → Stirling → Kiwix): o sistema opera o Stirling self-hosted (container od-stirling-pdf, s-pdf 2.13.1, escuta só em 127.0.0.1:8400, sem login) pelas actions stirling_status/stirling_merge/stirling_split/stirling_compress (categoria stirling, só admin). API v1 apurada ao vivo (OpenAPI em /v1/api-docs, 255 rotas; contratos de merge/split/compress verificados com chamada real ANTES de codificar), multipart montado com stdlib (zero dependência nova), campos obrigatórios da API sempre enviados por nós, saída gravada só após validação de mágica (%PDF ou PK zip) e proteção de saída existente (substituir=True — nada apagado por acidente). LAZY por desenho: ferramenta fora do ar degrada a ação, nunca o boot do od-core.",
        "source": "OD (Stirling-PDF upstream, MIT)",
        "phase": "v1.36.0",
        "status": ACTIVE,
        "path": "integrations/stirling.py",
    },
    {
        "id": "kiwix-offline",
        "name": "Kiwix (Wikipédia offline via API local)",
        "category": "integrations",
        "description": "3ª das ferramentas interligadas (ordem aprovada pelo dono, 17/10: Vaultwarden → Stirling → Kiwix — 'fase 3 aprovada'): o sistema CONSULTA a Wikipédia offline (container od-kiwix, kiwix-serve 3.8.1, wikipedia_en_all_mini 12,5 GB / ~18,1 M de artigos, escuta só em 127.0.0.1:8090, ZIM montado :ro — somente leitura) pelas actions kiwix_status/kiwix_busca/kiwix_leitura (categoria kiwix, só admin). Contratos apurados ao vivo ANTES de codificar (17/10): /catalog/v2/entries (feed Atom/OPDS com um entry por ZIM), /search?pattern (HTML com título+caminho+trecho+palavras por hit), /content/<zim>/<path> (200 = HTML do artigo, 404 = inexistente) — a API do kiwix-serve 3.8 é HTML/XML puro, sem JSON (apurado: /suggestions devolveu vazio e /search ignorou Accept json). Texto extraído com html.parser stdlib (zero dependência nova), truncamento declarado (truncado=True), busca vazia é resposta honesta e não erro. LAZY por desenho: ferramenta fora do ar degrada a ação, nunca o boot do od-core.",
        "source": "OD (kiwix-serve upstream, GPL-3.0)",
        "phase": "v1.37.0",
        "status": ACTIVE,
        "path": "integrations/kiwix.py",
    },
    {
        "id": "homebox-inventario",
        "name": "Homebox (inventário de ferramentas e peças do dono)",
        "category": "integrations",
        "description": "4ª e última das ferramentas interligadas, com uso DEFINIDO pelo dono (17/10: 'me ajudar a cadastrar as ferramentas e peças que possuo... sabendo disso, sugerir montagens dizendo as peças que possuo e as que preciso'): o sistema CONSULTA e CADASTRA no Homebox self-hosted (container od-homebox, sysadminsmedia/homebox 0.26.2, escuta só em 127.0.0.1:8470, banco preservado do desligamento de 17/10) pelas actions homebox_status/homebox_busca/homebox_listar/homebox_detalhar/homebox_criar/homebox_atualizar (categoria homebox, só admin). NENHUMA ação apaga — só lê e cadastra (régua do dono). Contrato apurado ao vivo ANTES de codificar (17/10) — swagger do próprio container (/swagger/doc.json, 67 rotas): /v1/entities é o inventário (NÃO /items), envelope paginado, PATCH parcial de verdade (quantity) e PUT que SUBSTITUI o objeto (notas/descrição/preço passam por GET+merge+PUT); achados de auth: session token NÃO vale como Bearer (cookie hb.auth.token) e a API key estática vale EXATAMENTE como Bearer (caminho do sistema, sem expiração). Tipo/tag inexistentes são criados com DECLARAÇÃO na resposta (tipo_criado/tags_criadas). LAZY por desenho: ferramenta fora do ar degrada a ação, nunca o boot do od-core.",
        "source": "OD (homebox fork sysadminsmedia, AGPL-3.0)",
        "phase": "v1.38.0",
        "status": ACTIVE,
        "path": "integrations/homebox.py",
    },
    {
        "id": "flatnotes-caderno",
        "name": "FlatNotes (caderno de notas markdown do dono)",
        "category": "integrations",
        "description": "5ª ferramenta interligada, com pedido direto do dono (18/10: 'ligar' — 1ª da análise de FlatNotes/File Browser/Calibre): o sistema ANOTA e CONSULTA o caderno self-hosted (container od-flatnotes, flatnotes 5.5.5, escuta só em 127.0.0.1:8200, auth=none — só Tailscale, nunca no Funnel) pelas actions flatnotes_status/flatnotes_anota/flatnotes_busca (categoria flatnotes, só admin). Contratos apurados ao vivo ANTES de codificar (18/10 — openapi.json do próprio container + round-trip real: criar→repetir→buscar→ler→apagar a nota de teste): POST /api/notes devolve Note{title,content,lastModified}; POST repetido = 409 (flatnotes_ja_existe honesto — sobrescrever só com flag explícita via PATCH e declarado na resposta); GET /api/search?term= devolve score + destaques HTML limpos para texto (regex+unescape, zero dependência nova); term=* lista tudo (contagem do status); [] é resposta honesta. Notas = arquivos .md numa pasta plana (sem banco, sem cárcere de dados) — a pasta omegadrakon-tools/flatnotes já entra nos snapshots das 2 HDs (fonte desde a v1.39.3). NENHUMA action apaga: o DELETE da API fica fora do catálogo (régua do dono). LAZY por desenho: ferramenta fora do ar degrada a ação, nunca o boot do od-core.",
        "source": "OD (flatnotes upstream, MIT)",
        "phase": "v1.40.0",
        "status": ACTIVE,
        "path": "integrations/flatnotes.py",
    },
    {
        "id": "filebrowser-caixa",
        "name": "File Browser (caixa de arquivos do dono)",
        "category": "integrations",
        "description": "6ª ferramenta interligada, com pedido direto do dono (18/10: 'Liga' — 2ª da análise de FlatNotes/File Browser/Calibre): o sistema DEIXA ARQUIVOS e LISTA a caixa self-hosted (container od-filebrowser, File Browser 2.63.23 PINADO no compose, escuta só em 127.0.0.1:8410, serve SÓ a pasta omegadrakon-tools/filebrowser/files) pelas actions filebrowser_status/filebrowser_lista/filebrowser_envia (categoria filebrowser, só admin). Contrato apurado ao vivo ANTES de codificar (18/10 — fonte oficial http/*.go da tag 2.63.23 + round-trip real: login→listar→subir→conflito→sobrescrever→baixar→apagar as pastas de teste): login POST /api/login devolve JWT cru (403 = credencial rejeitada, os.ErrPermission); upload = corpo CRU octet-stream (multipart guardava o envelope inteiro: 272 B contra 67 B — provado ao vivo); repetido sem ?override=true = 409 (filebrowser_ja_existe honesto — substituir é flag explícita e DECLARADA via conferência da pasta-pai, só metadados); GET /health público, versão no window.FileBrowser do HTML, /api/usage = disco em bytes; pasta inexistente = 404, arquivo no caminho = info SEM items (parametro_invalido honesto); JWT 2h cacheado com folga de 120s; senha OD_FILEBROWSER_PASSWORD no .env + cofre (rotacionada em 18/10 — o admin/admin nunca chegou a funcionar). Caixa em UID 1000 (= dono) e já coberta pelos snapshots das 2 HDs. NENHUMA action apaga: o DELETE da API fica fora do catálogo (régua do dono). LAZY por desenho: ferramenta fora do ar degrada a ação, nunca o boot do od-core.",
        "source": "OD (filebrowser upstream, MIT)",
        "phase": "v1.41.0",
        "status": ACTIVE,
        "path": "integrations/filebrowser.py",
    },
    {
        "id": "calibre-biblioteca",
        "name": "Calibre Web (biblioteca de e-books do dono)",
        "category": "integrations",
        "description": "3ª da análise \"uma por vez\" (FlatNotes/File Browser/Calibre — ordem e escolha do dono em 19/10: \"configurar e interligar\"; os livros estavam no Google Drive dele): o sistema ESPELHA a pasta \"Biblioteca\" do Drive (732 itens / 1,83 GB medidos recursivamente) em core/biblioteca_drive.py, monta a biblioteca real com calibredb (calibre 9.16 — achado: o próprio dono instalou em 08/10) e o Calibre Web (container od-calibre-web, escuta 127.0.0.1:8420 + 100.77.67.53:8420 da tailnet) serve /books e /opds/ pelas actions calibre_resync/calibre_status/calibre_busca (categoria calibre, só admin). Contrato apurado ao vivo ANTES de codificar (19/10 — fonte cps/opds.py do próprio container + sonda real: /opds/ com 15 seções, /opds/search/<termo> devolve todos os matches numa página, download em /opds/download/<id>/<fmt>/, Basic Auth obrigatório, 401 = credencial recusada, feed fora de Atom vira opds_xml_invalido). ACHADO que mudou o desenho: o dedup por título do calibre (--automerge ignore) escondeu 156 arquivos de conteúdo DIFERENTE (título embutido do PDF colidindo com livro já cadastrado — provado ao vivo) — então o contrato é LEDGER nosso (.calibre_ledger.json, caminho→tamanho) para resync idempotente e -d --automerge new_record para colisão de título vir registro PRÓPRIO; prova final da entrega: 729/729 arquivos com conteúdo na biblioteca, 693 livros, 0 pendentes e reimportação devolvendo novos=0. Usuário admin com senha de 32 caracteres trocada pela API do próprio Calibre (cumprindo a política dele — especial obrigatório; a admin123 morreu, provada por hash). NENHUMA action apaga (régua do dono); escrita/upload só pela UI com CSRF. LAZY por desenho: ferramenta fora do ar degrada a ação, nunca o boot do od-core.",
        "source": "OD (calibre-web upstream, GPL-3.0)",
        "phase": "v1.43.0",
        "status": ACTIVE,
        "path": "integrations/calibre.py",
    },
    {
        "id": "saude-reference",
        "name": "Referência Médica (ações saude_*)",
        "category": "execution",
        "description": "Referência de saúde 100% determinística (Parte C do NOMAD): saude_condicao (cuidados caseiros/naturais curados — CDC, NIH/NCCIH, MedlinePlus, domínio público), saude_interacoes e saude_medicamento (bula oficial FDA via openFDA). Curadoria versionada em tools/saude/collections; disclaimer obrigatório em toda resposta (SAUDE_AVISO); conteúdo médico autoral vedado; nunca degrada para o LLM.",
        "source": "Project NOMAD (Apache-2.0) — conteúdo CDC/NIH/NCCIH/FDA (domínio público)",
        "phase": "v1.25.x",
        "status": AVAILABLE,
        "path": "tools/saude/",
    },
    # --- INTEGRAÇÕES (Fase 5 + runtime) --------------------------------------
    {
        "id": "telegram-bot",
        "name": "Telegram Bot (@Nicky_Virthy_bot)",
        "category": "integrations",
        "description": "13 comandos do legado + voz (STT/TTS) + /executa (actions) + /capacidades.",
        "source": "Nicky",
        "phase": "Fase 5.1",
        "status": ACTIVE,
        "path": "integrations/telegram/",
    },
    {
        "id": "api-rest",
        "name": "API REST (porta 8000, X-API-Key)",
        "category": "integrations",
        "description": "Endpoints /message, /health, /metrics, /llms, /capabilities, history, RAG... (WebSocket /ws/chat = 501 registrado).",
        "source": "Nicky",
        "phase": "Fase 5.2",
        "status": ACTIVE,
        "path": "integrations/api/",
    },
    {
        "id": "notifier",
        "name": "ProactiveNotifier (health + alertas anti-spam)",
        "category": "integrations",
        "description": "Sondas (LLM offline, disco, restart) com cooldown 1/hora. ATIVO no launcher com sink Telegram e estado persistido (v0.27.4).",
        "source": "Nicky",
        "phase": "Fase 5.3",
        "status": ACTIVE,
        "path": "integrations/notifier.py",
    },
    {
        "id": "iot-manager",
        "name": "IoT Manager (Home Assistant)",
        "category": "integrations",
        "description": "Leitura/controle de entidades HA (taxonomia ambiental, gate de segurança). Cliente disponível; presença já usa o HA.",
        "source": "Nexus",
        "phase": "Fase 5.4",
        "status": AVAILABLE,
        "path": "integrations/homeassistant/",
    },
    {
        "id": "google-workspace",
        "name": "Google Workspace (Drive/Agenda/Gmail — leitura)",
        "category": "integrations",
        "description": "OAuth 2.0 + REST em stdlib puro: leitura de arquivos do Drive, próximos eventos da Agenda e mensagens do Gmail. Código pronto; dormente até a credencial do dono (config/google_credentials.json + runtime/google_auth.py). Escrita entra em 2º lote.",
        "source": "OD",
        "phase": "Fase 5.6",
        "status": PARTIAL,
        "path": "integrations/google/",
    },
    {
        "id": "mqtt-bridge",
        "name": "MQTT Bridge (Mosquitto 127.0.0.1:1883)",
        "category": "integrations",
        "description": "Wire protocol MQTT 3.1.1 stdlib; assina od/in/# e roteia ao Event Bus.",
        "source": "Nexus",
        "phase": "Fase 5.5",
        "status": ACTIVE,
        "path": "integrations/mqtt/",
    },
    {
        "id": "push-fcm",
        "name": "Push FCM (alertas no app Android)",
        "category": "integrations",
        "description": "Registro dos tokens dos aparelhos (data/push_devices.json) e envio via FCM HTTP v1 (service account). Ligado no launcher e no ProactiveNotifier; envio dormente até a credencial existir (OD_FCM_CREDENTIALS).",
        "source": "OD",
        "phase": "v1.2.0",
        "status": PARTIAL,
        "path": "core/push.py",
    },
    {
        "id": "control-bridge",
        "name": "Control Bridge (127.0.0.1:8765, usuário odrunner)",
        "category": "integrations",
        "description": "Ponte local de execução restrita (allowlist + escopo + auditoria). Serviço systemd ATIVO; sem cliente interno no OD ainda.",
        "source": "OD",
        "phase": "Runtime",
        "status": ACTIVE,
        "path": "runtime/control_bridge/",
    },
    # --- SENSORIAL (Fase 6) --------------------------------------------------
    {
        "id": "face-detection",
        "name": "Face Detection (webcam + OpenCV)",
        "category": "sensorial",
        "description": "Haar + CLAHE + buffer de confirmação. Off por default (OD_VISION_ENABLED=0).",
        "source": "Nicky",
        "phase": "Fase 6.1",
        "status": PARTIAL,
        "path": "tools/vision/face_detector.py",
    },
    {
        "id": "presence-monitor",
        "name": "Presence Monitor (HA person/device_tracker)",
        "category": "sensorial",
        "description": "Detecta chegada/saída e notifica o admin no Telegram.",
        "source": "Nicky",
        "phase": "Fase 6.2",
        "status": ACTIVE,
        "path": "integrations/homeassistant/presence.py",
    },
    {
        "id": "stt",
        "name": "STT (whisper.cpp)",
        "category": "sensorial",
        "description": "Transcrição de voz no bot; ativo quando os binários existem (auto-detectado).",
        "source": "Nicky",
        "phase": "Fase 6.3",
        "status": AVAILABLE,
        "path": "tools/audio/stt.py",
    },
    {
        "id": "tts",
        "name": "TTS (Piper, vozes por perfil)",
        "category": "sensorial",
        "description": "Respostas por voz no bot; ativo quando os binários existem.",
        "source": "Nicky",
        "phase": "Fase 6.4",
        "status": AVAILABLE,
        "path": "tools/audio/tts.py",
    },
    {
        "id": "profiles",
        "name": "Profile Manager (7 perfis + detecção automática)",
        "category": "sensorial",
        "description": "guardian/regulus/luma/vox/athenae/nyx/nexus com detecção por domínio.",
        "source": "Nicky",
        "phase": "Fase 6.5",
        "status": ACTIVE,
        "path": "agents/profiles.py",
    },
    {
        "id": "llm-provider",
        "name": "LLM local (qwen2.5-coder-3b via llama-server 127.0.0.1:8081)",
        "category": "sensorial",
        "description": "OpenAICompatProvider (stdlib) com identidade Nicky Virthy.",
        "source": "Nexus",
        "phase": "v0.16.0",
        "status": ACTIVE,
        "path": "core/llm.py",
    },
    # --- OBSERVABILIDADE (Fase 7) ---------------------------------------------
    {
        "id": "audit",
        "name": "Audit System (JSONL persistente, rotação)",
        "category": "observability",
        "description": "Toda decisão de segurança registrada (allowed/denied).",
        "source": "Nexus",
        "phase": "Fase 7.1",
        "status": ACTIVE,
        "path": "observability/audit.py",
    },
    {
        "id": "metrics",
        "name": "Metrics Collector (Prometheus text format)",
        "category": "observability",
        "description": ("Métricas od_* + fontes vivas (orchestrator/audit/uptime "
                        "e auto-update desde 16/10: od_auto_update_*); GET /metrics."),
        "source": "Nicky",
        "phase": "Fase 7.2",
        "status": ACTIVE,
        "path": "observability/metrics.py",
    },
    {
        "id": "health",
        "name": "Health Check por componente (up/degraded/down)",
        "category": "observability",
        "description": "Checks críticos (orchestrator/llm) e não-críticos (audit/metrics/database).",
        "source": "NV",
        "phase": "Fase 7.3",
        "status": ACTIVE,
        "path": "observability/health.py",
    },
    {
        "id": "database-layer",
        "name": "Database Layer (SQLite stdlib, pool + transações + Repository)",
        "category": "observability",
        "description": "data/od.db com pool por fila, transações com afinidade e CRUD genérico.",
        "source": "NV",
        "phase": "Fase 7.5",
        "status": ACTIVE,
        "path": "storage/database.py",
    },
    # --- RUNTIME -------------------------------------------------------------
    {
        "id": "launcher",
        "name": "Launcher (modos api|telegram|mqtt|presence|vision|all|capabilities)",
        "category": "runtime",
        "description": "Sobe o od-core com Audit/Metrics/Health/DB/Plugins/ActionRegistry; systemd od-core + od-llm ativos.",
        "source": "OD",
        "phase": "Runtime",
        "status": ACTIVE,
        "path": "runtime/launcher.py",
    },
    {
        "id": "systemd",
        "name": "Serviços systemd (od-core, od-llm, od-control-bridge)",
        "category": "runtime",
        "description": "Auto-start no boot (units de usuário + unit de sistema da Bridge).",
        "source": "OD",
        "phase": "Runtime",
        "status": ACTIVE,
        "path": "runtime/systemd/",
    },
    {
        "id": "download-queue",
        "name": "Fila de downloads resumable (Parte D do NOMAD)",
        "category": "runtime",
        "description": "Worker próprio com retomada por Range (.part), retry com backoff exponencial, dedup por URL+destino, cancelamento preservando o parcial e estado que re-enfileira o que estava em voo no boot (core/downloads.py). Progresso ao vivo por SSE (GET /admin/downloads/events) no painel /admin e no app; resumo no /dashboard/stats.",
        "source": "Project NOMAD (Apache-2.0)",
        "phase": "v1.27.x",
        "status": ACTIVE,
        "path": "core/downloads.py",
    },
    {
        "id": "content-auto-update",
        "name": "Auto-update de modelos/conteúdo (Parte E do NOMAD)",
        "category": "runtime",
        "description": "Ciclo supervisionado com as camadas do Nômade: janela noturna (OD_UPDATE_JANELA), cool-off ancorado em 'primeiro visto', só minor/patch, cap de bytes por ciclo, auto-disable após 3 falhas duras (skip não conta) e pre-flight de disco/sha/URL. O avaliar() é puro — dry-run no painel (POST /admin/auto-update/dry-run) usa o MESMO caminho do ciclo. Aplicado ao índice RAG (re-sync quando docs/ ou knowledge/ mudam) e ao manifesto editável data/auto_update_alvos.json (modelos/vozes: url + sha256 + versão, download pela fila da Parte D).",
        "source": "Project NOMAD (Apache-2.0)",
        "phase": "v1.28.x",
        "status": ACTIVE,
        "path": "core/auto_update.py",
    },
    {
        "id": "tool-supply-depot",
        "name": "Supply Depot — registro de ferramentas/skills (Parte F do NOMAD)",
        "category": "runtime",
        "description": "Catálogo persistente de ferramentas do orquestrador (tools/supply_depot.py) com as três peças do catálogo do Nômade: pré-voo antes de instalar/atualizar — CONFLITO (nome de outra fonte recusa), VERSÃO (semver: igual é sem_acao, menor é downgrade bloqueado, major só com confirmação) e TAMANHO (limite do auto-extension + disco com margem 1,1) —, ROLLBACK de cada versão (backup em data/ferramentas_backup/ + histórico limitado a 5, restaura arquivo+catálogo+action) e CUSTOMIZAÇÃO do dono (PUT /admin/ferramentas/{id}) que sobrevive a atualização e a rollback. O /gerar do Auto Extension passa a pré-voar ANTES de gastar LLM (conflito honesto, sem registro silencioso pulado) e a persistir em data/ferramentas/ — restaurado no boot pelo carregar(). Rotas: GET/POST /admin/ferramentas, PUT/DELETE /admin/ferramentas/{id}, POST /admin/ferramentas/{id}/rollback; seção no painel /admin e bloco no /dashboard/stats.",
        "source": "Project NOMAD (Apache-2.0)",
        "phase": "v1.29.x",
        "status": ACTIVE,
        "path": "tools/supply_depot.py",
    },
]

# ---------------------------------------------------------------------------
# Consultas
# ---------------------------------------------------------------------------

VALID_STATUSES = frozenset({ACTIVE, AVAILABLE, PARTIAL, DORMANT})

_CATEGORY_LABELS: dict[str, str] = {
    "core": "Core",
    "memory": "Memória",
    "orchestration": "Orquestração",
    "execution": "Execução",
    "integrations": "Integrações",
    "sensorial": "Sensorial",
    "observability": "Observabilidade",
    "runtime": "Runtime",
}

_STATUS_LABELS: dict[str, str] = {
    ACTIVE: "🟢 ativa no runtime",
    AVAILABLE: "🟡 disponível (sem auto-start)",
    PARTIAL: "🟠 parcialmente exposta",
    DORMANT: "⚪ dormente (implementada, sem trigger)",
}


def _actions_summary() -> dict[str, Any]:
    """Resumo do catálogo de actions (56) com categorias — leitura lazily
    para evitar ciclos de import; degrada para contagem estática."""
    try:
        from tools.actions import ACTIONS_COUNT, CATEGORIES
        categories = dict(CATEGORIES)
    except Exception:  # pragma: no cover — ambiente sem catálogo
        return {"count": 56, "categories": {}, "note": "catálogo indisponível"}
    return {"count": int(ACTIONS_COUNT), "categories": categories}


def capabilities_manifest(now: Optional[datetime] = None) -> dict[str, Any]:
    """Manifesto completo das capacidades do sistema (JSON-serializável)."""
    if now is None:
        now = datetime.now(timezone.utc)
    by_status: dict[str, int] = {}
    by_category: dict[str, int] = {}
    for cap in CAPABILITIES:
        by_status[cap["status"]] = by_status.get(cap["status"], 0) + 1
        by_category[cap["category"]] = by_category.get(cap["category"], 0) + 1
    actions = _actions_summary()
    dormant = sorted(
        c["id"] for c in CAPABILITIES if c["status"] == DORMANT
    )
    return {
        "system": "Omega Drakon",
        "version": OD_VERSION,
        "generated_at": now.isoformat(),
        "roadmap": {
            "capacities": "37/37",
            "phases": "Fases 1–7 concluídas (2026-09-04)",
            "status_geral": "implementado; loop de auto-recuperação ATIVO (v0.27.4)",
        },
        "counts": {
            "capabilities": len(CAPABILITIES),
            "by_status": by_status,
            "by_category": by_category,
            "actions": actions["count"],
        },
        "actions": actions,
        "capabilities": [dict(c) for c in CAPABILITIES],
        "dormant": dormant,
        "integrations": {
            "api": "http://0.0.0.0:8000 (X-API-Key)",
            "telegram": "@Nicky_Virthy_bot",
            "llm": "127.0.0.1:8081 (gemma-4-E4B, OpenAI-compat)",
            "mqtt": "127.0.0.1:1883 (Mosquitto)",
            "home_assistant": "http://<host>:8123",
            "control_bridge": "http://127.0.0.1:8765",
            "push": "FCM (Firebase nicky-e4f99) — /push/register",
        },
        "runtime": {
            "modes": ["api", "telegram", "mqtt", "presence", "vision", "recovery", "all", "capabilities"],
            "services": ["od-core.service", "od-llm.service", "od-control-bridge.service"],
            "vision": "off por default (OD_VISION_ENABLED=0)",
            "plugins": "0 plugins reais (sistema pronto para receber)",
            "auto_recovery": {
                "interval_s": 300,
                "env": "OD_SELF_REPAIR_ENABLED / OD_RECOVERY_INTERVAL_S / OD_NOTIFIER_ENABLED",
            },
        },
        "auto_recovery": {
            "loop_fechado": True,
            "dormentes": dormant,
            "ciclo": "RecoveryLoop (v0.27.4): percepção periódica (Telemetry) → check perception no Health Monitor → auto-reparo (SelfRepair via Coder) → verificação/rollback; Auto Extension exposta via /gerar; ProactiveNotifier com sink Telegram ativo",
            "conservador": "correções apenas determinísticas (ex: AddMissingColon) mediadas pelo Coder (sandbox→testes→backup→promoção); falhas nunca derrubam o ciclo",
            "para_desligar": "OD_SELF_REPAIR_ENABLED=0 / OD_NOTIFIER_ENABLED=0 no .env",
        },
    }


def render_text() -> str:
    """Resumo legível (Telegram/CLI) das capacidades do sistema."""
    m = capabilities_manifest()
    counts = m["counts"]
    lines = [
        f"*OMEGA DRAKON — Capacidades* (v{m['version']})",
        "",
        f"Roadmap: {m['roadmap']['capacities']} capacidades · "
        f"{counts['actions']} actions · {counts['capabilities']} componentes",
        "",
        "*Por categoria:*",
    ]
    for cat in ("core", "memory", "orchestration", "execution",
                "integrations", "sensorial", "observability", "runtime"):
        n = counts["by_category"].get(cat, 0)
        lines.append(f"  • {_CATEGORY_LABELS.get(cat, cat)}: {n}")
    lines.append("")
    lines.append("*Por status:*")
    for status in (ACTIVE, AVAILABLE, PARTIAL, DORMANT):
        n = counts["by_status"].get(status, 0)
        lines.append(f"  {_STATUS_LABELS.get(status, status)}: {n}")
    if m["dormant"]:
        lines.append("")
        lines.append("*Dormentes (auto-recuperação sem trigger):* "
                     + ", ".join(m["dormant"]))
        lines.append("  → o loop de auto-recuperação NÃO está fechado no runtime")
    lines.append("")
    lines.append("Consulte: `GET /capabilities` (X-API-Key) · "
                 "`python runtime/launcher.py capabilities` · "
                 "`docs/CAPACIDADES.md`")
    return "\n".join(lines)


def render_json(indent: int = 2) -> str:
    """Manifesto em JSON (para CLI/consumo externo)."""
    return json.dumps(capabilities_manifest(), indent=indent, ensure_ascii=False)


__all__ = [
    "ACTIVE",
    "AVAILABLE",
    "PARTIAL",
    "DORMANT",
    "OD_VERSION",
    "CAPABILITIES",
    "capabilities_manifest",
    "render_text",
    "render_json",
]