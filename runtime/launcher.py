"""
OMEGA DRAKON • RUNTIME
Tecnologia que respira.
Módulo: runtime/launcher.py
Descrição: Launcher do sistema REAL — monta o Orchestrator com o provider
           LLM local (OpenAICompatProvider -> llama-server) e memórias em
           disco, e sobe os serviços: API REST (porta 8000) e Telegram Bot
           (polling com o token de .env).

Uso:
    .venv/bin/python -m runtime.launcher api       # sobe a API REST
    .venv/bin/python -m runtime.launcher telegram  # sobe o bot do Telegram
    .venv/bin/python -m runtime.launcher mqtt      # sobe a ponte MQTT
    .venv/bin/python -m runtime.launcher recovery  # ciclo percepção + auto-reparo
    .venv/bin/python -m runtime.launcher all       # api + bot + mqtt + recovery
    .venv/bin/python -m runtime.launcher capabilities  # manifesto JSON e sai

Configuração (variáveis de ambiente / .env no raiz do repo):
    TELEGRAM_BOT_TOKEN  Token do bot PRINCIPAL — a Nicky, conversa e
                        comandos (obrigatório p/ telegram).
    OD_TELEGRAM_ADMINS  IDs admin separados por vírgula (comandos admin).
    OD_TELEGRAM_USUARIOS_TOKEN  Bot de ALERTAS DE USUÁRIOS (@Nexus_Nicky_
                        bot): 💬 chat das peças, 🔑 registro de posse.
                        Vazio = cai no chat (a Nicky).
    OD_TELEGRAM_MONITOR_TOKEN  Bot de MONITORAMENTO (@nicky_monitor_bot):
                        notifier (saúde/restart/disco/stack), presença,
                        face e resumo do orquestrador. Vazio = cai no chat.
    OD_TELEGRAM_USUARIOS_CHAT / OD_TELEGRAM_MONITOR_CHAT  Chat por papel
                        (default OD_TELEGRAM_ADMINS).
    OD_LLM_URL          Endpoint OpenAI-compat (default 127.0.0.1:8081).
    OD_LLM_TIMEOUT_S    Timeout por chamada LLM (default 240).
    OD_API_PORT         Porta da API REST (default 8000).
    OD_API_HOST         Bind da API (default 0.0.0.0 — LAN/site; use
                        127.0.0.1 para só local).
    OD_API_KEY          Chave X-API-Key da API (endpoints protegidos).
    OD_API_AUTH_ALL     "0" libera os endpoints públicos sem chave
                        (default 1 — chave exigida em TODOS os endpoints).
    OD_MQTT_ENABLED     "0" desliga a ponte MQTT no modo all (default 1).
    OD_MQTT_HOST/PORT   Broker Mosquitto (default 127.0.0.1:1883).
    OD_MQTT_CLIENT_ID   Identificador no broker (default od-core).
    OD_MQTT_USERNAME    Usuário do broker (vazio = anônimo).
    OD_MQTT_PASSWORD    Senha do broker (vazia = sem senha). Rotação
                        2026-09-30: senha alucinada vazou no cache LLM
                        (§12.1) e o broker aceitava anônimo — agora auth
                        obrigatória no mosquitto + credencial aqui.
    OD_MQTT_SUBSCRIBE   Filtros de entrada, vírgula (default "od/in/#").
    OD_PRESENCE_ENABLED "0" desliga o Presence Monitor (default 1).
    OD_HA_CREDENTIALS   Caminho das credenciais do HA (default
                        config/iot_credentials.json).
    OD_PRESENCE_POLL_S  Intervalo do poll de presença (default 30).
    OD_VISION_ENABLED   "1" liga o Face Detector (webcam) no modo all
                        (default 0 — câmera só quando ativado).
    OD_VISION_DEVICE    Dispositivo da webcam (default /dev/video0).
    OD_VISION_POLL_S    Intervalo de captura (default 5).
    OD_VOICE_STT        "0" desliga a transcrição de voz recebida
                        (whisper.cpp) no bot E na API /transcribe (default 1).
    OD_VOICE_TTS        "0" desliga a resposta por voz (Piper) no bot E na
                        API /tts (default 1).
    OD_VOICE_PROFILE    Voz do TTS (default dii; "regulus" = faber).
    OD_AUDIT_FILE       Trilha de auditoria JSONL (Fase 7.1, default
                        logs/audit.jsonl na raiz do repo).
    OD_SELF_REPAIR_ENABLED "0" desliga o RecoveryLoop (percepção + auto-reparo;
                        default 1).
    OD_RECOVERY_INTERVAL_S Intervalo do ciclo de auto-recuperação em segundos
                        (default 300 — 5min, espelho do main_cycle do Nexus).
    OD_NOTIFIER_ENABLED "0" desliga o ProactiveNotifier (alertas proativos;
                        default 1).
    OD_DB_URL           DSN PostgreSQL (postgres://user:pass@host:port/db)
                        — ativa o backend PostgreSQL da Database Layer                         (driver pg8000). Sem a var, usa SQLite
                        (data/od.db). Provisione com
                        `sudo bash runtime/install_postgres.sh`.
Interface Viva: Nicky Virthy
Arquiteto: Alex Projeti
"""

from __future__ import annotations

import asyncio
import json
import os
import pathlib
import sys
import tempfile
import threading
import time
from typing import Any, Awaitable, Callable, Optional

from core.event_bus import EventBus
from core.identity import parse_aliases
from core.logger import get_logger
from core.supervision import SupervisionRegistry, get_supervision

__signature__ = "OD // CORE"

log = get_logger("omega.runtime.launcher")

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
ENV_PATH = REPO_ROOT / ".env"
DATA_DIR = REPO_ROOT / "data"


def load_env(path: pathlib.Path = ENV_PATH) -> dict[str, str]:
    """Carrega variáveis do .env (stdlib — sem python-dotenv)."""
    data: dict[str, str] = {}
    if not path.exists():
        return data
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        data[key.strip()] = value.strip().strip('"').strip("'")
    return data


# Snapshot do ambiente, congelado na PRIMEIRA chamada de env() e nunca
# mais relido (dívida técnica §4, documentada 23/10): .env é sobrescrito
# pelo environ no momento do boot, e mudanças posteriores em os.environ
# NÃO aparecem aqui. Consequência prática para testes: monkeypatch.setenv
# não basta depois da primeira leitura — patcheie o próprio cache:
#   monkeypatch.setattr(launcher, "_ENV_CACHE", dict(launcher._ENV_CACHE or {}))
# (padrão já usado em tests/test_voice_api.py, test_telegram_bots.py,
# test_nomad_tools.py e test_launcher_health_external.py).
_ENV_CACHE: Optional[dict[str, str]] = None


def env(name: str, default: str = "") -> str:
    """Valor de ambiente: os.environ primeiro, .env depois (via _ENV_CACHE).

    Lê o SNAPSHOT `_ENV_CACHE` (populado uma vez no boot, ver comentário
    acima) — não relê os.environ a cada chamada.
    """
    global _ENV_CACHE
    if _ENV_CACHE is None:
        _ENV_CACHE = dict(os.environ)
        _ENV_CACHE.update(load_env())
    return _ENV_CACHE.get(name, default)


def build_audit_system() -> Any:
    """Audit System real (Fase 7.1): trilha persistente JSONL."""
    from observability.audit import AuditSystem

    configured = env("OD_AUDIT_FILE", "")
    file_path = (
        pathlib.Path(configured)
        if configured
        else REPO_ROOT / "logs" / "audit.jsonl"
    )
    return AuditSystem(file_path=file_path)


def build_rag() -> Optional[Any]:
    """Pipeline RAG (Parte B — NOMAD): corpus interno + retrieval no prompt.

    Indexa docs/ + knowledge/ (todo interno — o papel user/anônimo não
    recebe bloco nenhum, a visibilidade é por chunk), sincroniza de forma
    idempotente a cada boot e calibra a janela de tokens pelo modelo
    servido (OD_LLM_MODEL). Desde a v1.36.1 a sincronização roda em
    BACKGROUND: o índice persistido é carregado (store.load) e o boot
    segue — a re-sincronia completa em paralelo; consultas antes do fim
    degradam para "" (sem retrieval), como já era sem corpus.
    OD_RAG_SYNC_BACKGROUND=0 volta ao comportamento síncrono (testes).
    OD_RAG_ENABLED=0 desliga; falha degrada com None (o pipeline segue
    sem retrieval, nunca derruba o core).
    """
    if env("OD_RAG_ENABLED", "1") == "0":
        return None
    try:
        from memory.rag import (
            TOP_K_CANDIDATOS,
            RAGPipeline,
            fontes_padrao,
            janela_do_modelo,
        )
        from memory.vector import HashEmbeddingProvider, VectorStore
        from memory.rag import ProviderSemStopwords

        store = VectorStore(
            store_dir=DATA_DIR / "vector_memory",
            provider=ProviderSemStopwords(HashEmbeddingProvider()),
            # Coerente com o RAG: a medição de 14/11 achou o alvo do "projeto
            # nômade" na 26ª posição; 24 era o valor antigo e o deixava fora
            # do pool em produção.
            top_k=TOP_K_CANDIDATOS,
        )
        carregados = store.load()
        modelo = env("OD_LLM_MODEL", "qwen2.5-coder-3b")
        pipeline = RAGPipeline(
            store,
            fontes=fontes_padrao(REPO_ROOT),
            janela=janela_do_modelo(modelo),
            tokens_resposta=int(env("OD_LLM_MAX_TOKENS", "512")),
        )
        if env("OD_RAG_SYNC_BACKGROUND", "1") == "0":
            stats = pipeline.sync()
            log.info(
                "RAG ligado (Parte B NOMAD)",
                modelo=modelo,
                janela=janela_do_modelo(modelo),
                chunks=stats["chunks"],
                novos=stats["novos"],
                atualizados=stats["atualizados"],
                iguais=stats["iguais"],
                removidos=stats["removidos"],
            )
        else:
            # v1.36.1: sync em paralelo — a re-sincronia de 442 chunks de
            # 17/10 custou ~179s de boot esperando no caminho crítico.
            pipeline.sync_em_background()
            log.info(
                "RAG ligado (Parte B NOMAD) | sync em background",
                modelo=modelo,
                janela=janela_do_modelo(modelo),
                chunks_carregados=carregados,
            )
        return pipeline
    except Exception as exc:
        log.warn("RAG desabilitado", error=f"{type(exc).__name__}: {exc}")
        return None


def build_enciclopedia() -> Optional[Any]:
    """Enciclopédia (Kiwix) — etapa 4.6 do orquestrador (parking lot §5).

    Wikipédia offline no prompt: em pergunta de FATO ela é a primeira
    fonte (régua do dono, 26/10); fora disso só quando o RAG local não
    acha nada — uma fonte por prompt.
    OD_KIWIX_CHAT=0 desliga. Lazy por desenho: o cliente Kiwix nasce na
    1ª consulta — kiwix-serve fora do ar degrada o bloco para "", nunca
    o boot do od-core.
    """
    if env("OD_KIWIX_CHAT", "1") == "0":
        return None
    try:
        from memory.enciclopedia import Enciclopedia

        enciclopedia = Enciclopedia()
        log.info("Enciclopédia Kiwix ligada (etapa 4.6)")
        return enciclopedia
    except Exception as exc:
        log.warn("Enciclopédia desabilitada", error=f"{type(exc).__name__}: {exc}")
        return None


def openai_com_credito(provider: Any, *, timeout: float | None = None) -> bool:
    """Testa se a chave OpenAI tem CRÉDITO de verdade (1 request mínimo).

    Existir chave não é ter saldo: as duas chaves do dono já responderam
    `429 no credits remaining` (medido 11/11/2026), e o provider entrava na
    cadeia assim mesmo — cada mensagem pagava uma tentativa perdida antes de
    cair para o próximo provider.

    A sonda é um turno de 1 token. Qualquer falha (429, rede fora, timeout,
    chave inválida) devolve `False`: em boot, provider que não prova crédito
    fica FORA da cadeia — o custo é logado, nunca um boot quebrado.

    Args:
        provider: instância de `OpenAIProvider` já configurada.
        timeout: segundos da sonda (`OD_OPENAI_CREDITO_TIMEOUT_S`, padrão 8).
    """
    import asyncio

    from core.llm import IM_END, IM_START

    limite = float(
        timeout if timeout is not None
        else env("OD_OPENAI_CREDITO_TIMEOUT_S", "8")
    )
    prompt = f"{IM_START}user\nping{IM_END}\n{IM_START}assistant\n"
    try:
        resposta = asyncio.run(provider.generate(prompt, timeout=limite))
    except Exception as exc:  # noqa: BLE001 — sonda nunca derruba o boot
        log.warn(
            "OpenAI sem credito comprovado — fora da cadeia",
            error=f"{type(exc).__name__}: {exc}"[:200],
        )
        return False
    if resposta is None:
        log.warn("OpenAI sem credito comprovado — resposta vazia")
        return False
    log.info("OpenAI com credito comprovado", amostra=str(resposta)[:40])
    return True


def build_llm_providers() -> list[Any]:
    """Cadeia de LLM do chat, na ordem de tentativa (regra 19).

    Padrão `gemini,groq,local` (ordem medida em docs/IAS_DISPONIVEIS.md):
    Gemini primeiro (modelo do dono), Groq como segunda nuvem e o
    llama-server local por ÚLTIMO — é o "sem internet" do dono, não a
    primeira escolha. OpenAI entra na cadeia quando há crédito
    (OD_OPENAI_AUTO=1 testa no boot) ou quando explícito em
    `OD_CHAT_PROVIDERS`.

    `OD_CHAT_PROVIDERS` (lista separada por vírgula) troca a ordem;
    `local` sozinho reproduz o comportamento anterior a 11/11. Valor
    desconhecido é ignorado com warn; se nada sobrar, entra o local.
    """
    from core.llm import GeminiProvider, GroqProvider, OpenAICompatProvider, OpenAIProvider

    llm_timeout = float(env("OD_LLM_TIMEOUT_S", "240"))
    max_tokens = int(env("OD_LLM_MAX_TOKENS", "512"))
    ordem = [
        parte.strip().lower()
        for parte in env("OD_CHAT_PROVIDERS", "gemini,groq,local").split(",")
        if parte.strip()
    ]
    providers: list[Any] = []
    for nome in ordem:
        if nome in ("gemini", "gemini-online", "online"):
            gemini = GeminiProvider(
                model=env("OD_GEMINI_MODEL", "gemini-3-flash-preview"),
                api_key=env("GEMINI_API_KEY", ""),
                timeout=float(env("OD_GEMINI_TIMEOUT_S", "30")),
                max_tokens=max_tokens,
            )
            if not gemini.configurado:
                log.warn("Gemini sem GEMINI_API_KEY — fora da cadeia do chat")
                continue
            providers.append(gemini)
        elif nome in ("groq",):
            groq = GroqProvider(
                model=env("OD_GROQ_MODEL", "openai/gpt-oss-120b"),
                api_key=env("GROQ_API_KEY", ""),
                base_url=env("OD_GROQ_URL", "https://api.groq.com/openai/v1"),
                timeout=float(env("OD_GROQ_TIMEOUT_S", "45")),
                max_tokens=max_tokens,
            )
            if not groq.configurado:
                log.warn("Groq sem GROQ_API_KEY — fora da cadeia do chat")
                continue
            providers.append(groq)
        elif nome in ("openai",):
            openai = OpenAIProvider(
                model=env("OD_OPENAI_MODEL", "gpt-4o-mini"),
                api_key=env("OPENAI_API_KEY", ""),
                base_url=env("OD_OPENAI_URL", "https://api.openai.com/v1"),
                timeout=float(env("OD_OPENAI_TIMEOUT_S", "60")),
                max_tokens=max_tokens,
            )
            if not openai.configurado:
                log.warn("OpenAI sem OPENAI_API_KEY — fora da cadeia do chat")
                continue
            providers.append(openai)
        elif nome in ("local", "gemma-local", "llama"):
            providers.append(
                OpenAICompatProvider(
                    name="gemma-local",
                    base_url=env("OD_LLM_URL", "http://127.0.0.1:8081"),
                    timeout=llm_timeout,
                    max_tokens=max_tokens,
                )
            )
        else:
            log.warn("Provider de chat desconhecido ignorado", provider=nome)

    # OpenAI automático no boot (OD_OPENAI_AUTO=1): testa CRÉDITO de verdade,
    # não só a existência da chave — as duas chaves do dono já devolveram
    # `429 no credits remaining` (medido 11/11) e mesmo assim o provider
    # entrava na cadeia, gastando uma tentativa por mensagem.
    if env("OD_OPENAI_AUTO", "0") != "0" and "openai" not in ordem:
        if env("OPENAI_API_KEY", "").strip():
            openai = OpenAIProvider(
                model=env("OD_OPENAI_MODEL", "gpt-4o-mini"),
                api_key=env("OPENAI_API_KEY", ""),
                base_url=env("OD_OPENAI_URL", "https://api.openai.com/v1"),
                timeout=float(env("OD_OPENAI_TIMEOUT_S", "60")),
                max_tokens=max_tokens,
            )
            if openai.configurado and openai_com_credito(openai):
                providers.append(openai)
                log.info("OpenAI incluído automaticamente (OD_OPENAI_AUTO=1)")
            elif openai.configurado:
                log.warn("OpenAI fora da cadeia: teste de credito reprovou (ver .env/anterior no log)")

    if not providers:
        log.warn("Nenhum provider válido em OD_CHAT_PROVIDERS — usando o local")
        providers.append(
            OpenAICompatProvider(
                name="gemma-local",
                base_url=env("OD_LLM_URL", "http://127.0.0.1:8081"),
                timeout=llm_timeout,
                max_tokens=max_tokens,
            )
        )
    log.info(
        "Cadeia de LLM do chat montada",
        ordem=[p.name for p in providers],
    )
    return providers


def build_orchestrator(database: Any = None) -> Any:
    """Orchestrator real: LLM (nuvem + local) + memórias persistentes em data/."""
    from core.orchestrator import Orchestrator, OrchestratorConfig
    from memory.cache import LLMCache
    from memory.history import ConversationHistory
    from memory.semantic_cache import SemanticCache

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    llm_timeout = float(env("OD_LLM_TIMEOUT_S", "240"))
    providers = build_llm_providers()
    provider = providers[-1]  # reserva (local) — identidade do log de boot
    # Identidade da Interface Viva injetada por padrão (agents/personality)
    from agents.nicky_virthy.personality import (
        DEFAULT_PROFILE,
        get_system_prompt,
    )

    profile = env("OD_PROFILE", DEFAULT_PROFILE)
    # Mémoria: Database quando disponível, senão JSON (fallback)
    db_kwargs = {"database": database} if database is not None else {}
    # Parte B (NOMAD): retrieval no prompt + orçamento de tokens por modelo.
    # O orçamento só liga quando há RAG — sem ele, o comportamento do
    # histórico é exatamente o de antes (limite por turnos).
    rag = build_rag()
    # Etapa 4.6 (24/10): Wikipédia offline via Kiwix — 1ª fonte em
    # pergunta de fato, fallback do RAG fora disso (uma fonte por prompt).
    enciclopedia = build_enciclopedia()
    from memory.rag import janela_do_modelo

    # Semantic Cache (I1) — DESLIGADO por padrão (OD_SEMANTIC_CACHE_ENABLED=1).
    # A decisão de ligar é do dono (TODO §Semana 9-10): na similaridade ≥ 0.95
    # uma pergunta parecida pode receber a resposta da anterior, e isso muda o
    # comportamento do chat. O código fica pronto; quem liga é o `.env`.
    semantic_cache = None
    if env("OD_SEMANTIC_CACHE_ENABLED", "0") not in ("0", "", "false"):
        semantic_cache = SemanticCache(
            cache_dir=DATA_DIR / "semantic_cache",
            profile=profile,
            max_entries=int(env("OD_SEMANTIC_CACHE_MAX_ENTRIES", "5000")),
            ttl_seconds=float(env("OD_SEMANTIC_CACHE_TTL", "86400")),
            similarity_threshold=float(env("OD_SEMANTIC_CACHE_THRESHOLD", "0.95")),
            llm_cache=None,  # pode injetar LLMCache se quiser fallback exato
        )
        loaded = semantic_cache.load()
        log.info(
            "Semantic Cache montado",
            entries=loaded,
            threshold=float(env("OD_SEMANTIC_CACHE_THRESHOLD", "0.95")),
            max_entries=int(env("OD_SEMANTIC_CACHE_MAX_ENTRIES", "5000")),
        )
    else:
        log.info("Semantic Cache desligado (OD_SEMANTIC_CACHE_ENABLED=0)")

    orchestrator = Orchestrator(
        providers=providers,
        history=ConversationHistory(
            base_dir=DATA_DIR / "conversations", **db_kwargs
        ),
        cache=LLMCache(
            cache_dir=DATA_DIR / "llm_cache",
            profile=profile,
            max_entries=int(env("OD_CACHE_ENTRIES", "2000")),
            **db_kwargs,
        ),
        semantic_cache=semantic_cache,
        rag=rag,
        enciclopedia=enciclopedia,
        config=OrchestratorConfig(
            llm_timeout_s=llm_timeout,
            default_system_prompt=get_system_prompt(profile),
            orcamento_janela=(
                janela_do_modelo(env("OD_LLM_MODEL", "qwen2.5-coder-3b"))
                if rag is not None
                else 0
            ),
            orcamento_resposta=int(env("OD_LLM_MAX_TOKENS", "512")),
        ),
    )
    log.info(
        "Orchestrator real montado",
        llm=[p.name for p in providers],
        url=provider.base_url,
        history=str(DATA_DIR / "conversations"),
        backend="db" if database else "json",
        rag=rag.dump() if rag is not None else "desligado",
        enciclopedia="ligada" if enciclopedia is not None else "desligada",
        semantic_cache=(
            semantic_cache.stats() if semantic_cache is not None else "desligado"
        ),
    )
    return orchestrator


def build_push() -> Any:
    """Push FCM (core/push.py): registro de dispositivos + envio ao celular.

    Dormente por padrão: sem a service account (OD_FCM_CREDENTIALS ou
    config/firebase-service-account.json) o serviço sobe desligado — o
    registro de tokens continua funcionando, o envio é que não sai.
    OD_PUSH_ENABLED=0 desliga de vez. Ver docs/FIREBASE_SETUP.md.
    """
    from core.push import build_push_service, configure_push

    service = build_push_service(DATA_DIR)
    configure_push(service)
    return service


def build_user_store(database: Any) -> Optional[Any]:
    """UserStore (auth de usuários) — habilitado quando há Database.

    Compartilhado entre a API REST e o WebSocket: mesmas sessões e mesmas API
    keys nos dois transportes (o streaming precisa resolver a identidade igual
    ao POST /message). OD_AUTH_ENABLED=0 desliga.
    """
    if database is None or env("OD_AUTH_ENABLED", "1") == "0":
        return None
    try:
        from integrations.api.auth import UserStore

        store = UserStore(database)
        log.info("Auth de usuários habilitado")
        return store
    except Exception as exc:
        log.warn("Auth desabilitado", error=str(exc))
        return None


def build_registry(database: Any) -> Optional[Any]:
    """RegistryStore (Registro Mestre de peças) — habilitado com Database.

    Item 2 da pauta (2026-10-09): banco de todas as peças físicas com
    consulta pública de autenticidade. Sem Database degrada com None
    (a rota /registry/{codigo} responde 503).
    """
    if database is None:
        return None
    try:
        from core.registry import RegistryStore

        store = RegistryStore(database, photo_dir=DATA_DIR / "registry_photos")
        # Migração do ID antigo (OD-PROD-…) para o formato unificado —
        # idempotente; loga os pares para prova viva.
        migrados = store.migrar_ids_legados()
        if migrados:
            log.info("Registro Mestre: IDs migrados para o formato unificado",
                     total=len(migrados),
                     exemplo=f"{migrados[0][0]} -> {migrados[0][1]}")
        # Ciclo fechado da frente NV (16/10): toda coleção citada por
        # peça NV vira entidade ABERTA (idempotente) — peças anteriores
        # a esta frente não ficam órfãs; o dono encerra o ciclo quando
        # quiser fechar de verdade.
        criadas = store.criar_colecoes_de_pecas()
        if criadas:
            log.info("Coleções NV abertas a partir das peças existentes",
                     total=len(criadas), exemplo=criadas[0])
        log.info("Registro Mestre de peças habilitado")
        return store
    except Exception as exc:
        log.warn("Registro Mestre desabilitado", error=str(exc))
        return None


def build_download_queue() -> Optional[Any]:
    """Fila de downloads resumable (Parte D do NOMAD, 2026-10-14).

    Worker em thread própria dentro do processo da API: retomada por
    Range, retry com backoff, dedup e estado em
    data/downloads_fila.json — o que estava em voo volta para a fila no
    boot. Falha ao subir = fila None (rotas respondem 503); o resto do
    sistema nunca cai junto com um extra.
    """
    try:
        from core.downloads import DownloadQueue

        fila = DownloadQueue(
            max_tentativas=int(env("OD_DOWNLOADS_TENTATIVAS", "5")),
        )
        fila.start()
        log.info("Fila de downloads no ar", raiz=str(fila.raiz),
                 tentativas=fila.max_tentativas)
        return fila
    except Exception as exc:
        log.warn("Fila de downloads desabilitada", error=str(exc))
        return None


def build_task_queue(action_registry: Any = None) -> Optional[Any]:
    """Task Queue (R1) — fila de tarefas assíncronas com RetryPolicy.

    Habilitada via OD_TASK_QUEUE_ENABLED=1. Workers processam tasks
    enfileiradas via ActionRegistry com retry exponencial + jitter.
    Dead letter para tasks que esgotam retries.
    Persistência em data/task_queue/ (JSON) — recupera após restart.
    """
    try:
        from core.task_queue import build_task_queue as _build_task_queue

        queue = _build_task_queue(action_registry)
        if queue is not None:
            log.info("TaskQueue (R1) construído", workers=queue._workers)
        return queue
    except Exception as exc:
        log.warn("TaskQueue (R1) desabilitado", error=str(exc))
        return None


def build_auto_update(
    orchestrator: Any = None, fila: Any = None, health: Any = None,
    push: Any = None,
) -> Optional[Any]:
    """Auto-update de modelos/conteúdo (Parte E do NOMAD, 2026-10-14).

    Ciclo supervisionado com as camadas do Nômade: janela noturna,
    cool-off ancorado em "primeiro visto", só minor/patch, cap de bytes,
    auto-disable após 3 falhas duras e pre-flight de disco/sha/URL. O
    avaliar() é puro (o dry-run do painel usa o MESMO caminho); a
    execução é contida: download na fila da Parte D (retomada/sha de
    graça), re-sync do índice RAG idempotente, arquivo final staged em
    data/downloads (troca de modelo em uso é decisão do dono).

    Falha ao construir = None (o core segue sem auto-update — nunca
    derruba o processo por um extra). OD_UPDATE_ENABLED=0 desliga.
    `push` (PushService): aviso "auto-update aplicado" no celular do
    dono (TODO §3.8, 2026-10-16) — best-effort, nunca derruba o ciclo.
    Telegram: o mesmo aviso (aplicado/auto-desligado/rollback) vai pelo
    bot de monitoramento (TODO §3.2, 2026-11-09) — best-effort; sink
    ausente apenas silencia esse canal.
    """
    try:
        from core.auto_update import AutoUpdateService, ConfigUpdate

        cfg = ConfigUpdate.de_env(env)
        if not cfg.habilitado:
            return None

        rag = getattr(orchestrator, "rag", None) if orchestrator else None
        raiz = (fila.raiz if fila is not None
                else DATA_DIR / "downloads")
        # Sink do Telegram: um token ausente/erro de construção degrada
        # para None (nunca derruba o auto-update nem o core).
        try:
            telegram = build_telegram_sink("monitor")
        except Exception as exc:  # pragma: no cover — config do bot
            telegram = None
            log.warn("Auto-update: Telegram indisponível", error=str(exc))
        svc = AutoUpdateService(
            cfg=cfg,
            estado_path=DATA_DIR / "auto_update_estado.json",
            manifesto_path=DATA_DIR / "auto_update_alvos.json",
            raiz_downloads=raiz,
            repo_root=REPO_ROOT,
            rag_sync_fn=(rag.sync if rag is not None else None),
            fila=fila,
            push=push,
            telegram=telegram,
        )
        svc.start()   # consumidor dos eventos da fila (sucesso/falha)
        # Manifesto editável do dono: nasce com o exemplo (só se não existe
        # — uma edição sua nunca é sobrescrita) para o fluxo ser descobrível.
        try:
            if not svc.manifesto_path.exists():
                from core.auto_update import MANIFESTO_EXEMPLO
                svc.manifesto_path.parent.mkdir(parents=True, exist_ok=True)
                svc.manifesto_path.write_text(
                    json.dumps(MANIFESTO_EXEMPLO, ensure_ascii=False,
                               indent=2),
                    encoding="utf-8",
                )
                log.info("Manifesto de auto-update criado",
                         arquivo=str(svc.manifesto_path))
        except Exception as exc:
            log.warn("Manifesto de auto-update não criado", error=str(exc))
        if health is not None:
            health.register("auto_update", svc.health_check, critical=False)
        log.info("Auto-update no ar (Parte E NOMAD)",
                 janela=cfg.janela, cooloff_h=cfg.cooloff_s / 3600.0,
                 cap_mb=cfg.cap_bytes // 1024 ** 2,
                 max_falhas=cfg.max_falhas,
                 intervalo_min=cfg.intervalo_s / 60.0,
                 rag=("ligado" if rag is not None else "ausente"),
                 telegram=("ligado" if telegram is not None else "ausente"))
        return svc
    except Exception as exc:
        log.warn("Auto-update desabilitado", error=str(exc))
        return None


def build_backups(push: Any = None) -> list[Any]:
    """Backups automáticos (TODO §3.6, 2026-10-16) — um por PERFIL.

    Ordem do dono: perfil `estado` (diário, 03:00) com `.env` + `data/`
    SEM `captures/` e SEM `vector_memory/`; perfil `capturas` (semanal,
    04:00) com as fotos/vídeos JUNTO — os dois LOCAIS (`backups/auto/` e
    `backups/auto-capturas/`), porque ele transfere para o HD externo. O
    snapshot é UM `.tar.gz` (fácil de copiar), gravado atômico (tmp →
    `os.replace`), `0600` porque leva o `.env` dentro.

    Catch-up em ambos: servidor desligado no horário/dia ⇒ o primeiro tick
    depois roda. Falha avisa no celular (best-effort, 1 push a cada 6 h) e
    cada perfil tem check não-crítico próprio no /health. `OD_BACKUP=0` e
    `OD_BACKUP_CAPTURAS=0` desligam cada um (loop/check/bloco somem).

    Em 17/10 entrou o terceiro tipo na mesma lista: o **snapshot de HD**
    (core/hd_backup.py) — um serviço POR HD externo (Mídias e Arquivos),
    interface par-a-par com o `BackupService`. Por isso ele vem daqui:
    loops, bloco `backup` do /dashboard/stats e checks do /health são
    genéricos na lista e vêm de graça. `OD_HD_SNAPSHOT=0` desliga só ele.
    """
    try:
        from core.backup import build_services

        servicos = build_services(repo_root=REPO_ROOT, env=env, push=push)
        if not servicos:
            log.info("Backups desligados (OD_BACKUP=0 e OD_BACKUP_CAPTURAS=0)")
        try:
            from core.hd_backup import build_hd_services

            servicos += build_hd_services(
                repo_root=REPO_ROOT, env=env, push=push
            )
        except Exception as exc:
            log.warn("Snapshots de HD desabilitados", error=str(exc))
        for svc in servicos:
            cfg = svc.cfg
            log.info(
                "Backup no ar (TODO §3.6)",
                perfil=cfg.nome,
                rotulo=cfg.rotulo,
                hora=cfg.hora,
                cadencia_dias=cfg.cadencia_dias,
                raiz=str(cfg.raiz),
                prefixo=cfg.prefixo,
                diarios=cfg.diarios,
                semanais=cfg.semanais,
                excluidos=",".join(cfg.excluidos),
                intervalo_min=round(cfg.intervalo_s / 60.0, 1),
            )
        return servicos
    except Exception as exc:
        log.warn("Backups automáticos desabilitados", error=str(exc))
        return []


async def _run_backup_forever(svc: Any) -> None:
    """Loop do backup (um por perfil): decisão a cada intervalo.

    O `tick()` avalia barato (config + estado + espaço em disco) e só
    empacota quando é hora; o empacotamento roda em `to_thread` — montar
    o tar é I/O (316 MB no perfil das capturas) e não pode prender o
    event loop dos outros loops. Exceção é contida no `_supervise`; um
    ciclo ruim não mata o loop.
    """
    while True:
        try:
            resultado = await asyncio.to_thread(svc.tick)
            if resultado.executado:
                log.info("Ciclo de backup encerrado",
                         perfil=svc.cfg.nome, ok=resultado.ok,
                         arquivo=resultado.arquivo, erro=resultado.erro)
        except asyncio.CancelledError:  # pragma: no cover — shutdown
            raise
        except Exception as exc:  # um ciclo ruim não mata o loop
            log.error("Ciclo de backup falhou", error=str(exc))
        await asyncio.sleep(svc.cfg.intervalo_s)


def build_offsite(push: Any = None) -> Optional[Any]:
    """Off-site pelo canal PRIVADO do Telegram (core/offsite.py, 20/10).

    Os backups já são criados localmente (perfis estado/capturas); este
    serviço ENVIA os artefatos para o canal privado — as 2 HDs externas
    ficam na mesma casa, o canal é o que sobrevive a incêndio/roubo/
    alagamento. Custo R$0.

    Fora por construção quando falta config: `OD_OFFSITE=0` desliga, e
    sem `OD_OFFSITE_CHAT` (id do canal, tipo -100…) o serviço não
    constrói — configuração ausente não grita, só fica fora (mesma
    política do backup local). Token padrão = o do bot de monitoramento
    (o bot do sistema).
    """
    try:
        from core.offsite import build_service

        svc = build_service(env, push=push)
        if svc is None:
            return None
        log.info("Off-site no ar (canal privado do Telegram)",
                 canal=svc.cfg.chat_id,
                 diario=str(svc.cfg.dir_diario),
                 capturas=str(svc.cfg.dir_capturas),
                 fatia_mb=svc.cfg.fatia_max // 1024 ** 2,
                 intervalo_min=round(svc.cfg.intervalo_s / 60.0, 1),
                 idade_ok_h=round(svc.cfg.idade_ok_s / 3600.0, 1))
        return svc
    except Exception as exc:
        log.warn("Off-site desabilitado", error=str(exc))
        return None


async def _run_offsite_forever(svc: Any) -> None:
    """Loop do off-site: envio a cada intervalo, em thread.

    O `tick()` faz hash dos artefatos e sobe arquivos de até ~316 MB
    (fatiados em ≤ 48 MB) — I/O de rede pesado não pode prender o event
    loop (Telegram/WebSocket dividem o mesmo loop). Exceção é contida no
    `_supervise`; um ciclo ruim não mata o loop.
    """
    while True:
        try:
            resultado = await asyncio.to_thread(svc.tick)
            for enviado in resultado.get("enviados", []):
                log.info("Off-site enviado", artefato=enviado)
        except asyncio.CancelledError:  # pragma: no cover — shutdown
            raise
        except Exception as exc:  # um ciclo ruim não mata o loop
            log.error("Ciclo de off-site falhou", error=str(exc))
        await asyncio.sleep(svc.cfg.intervalo_s)


def build_quinzenal(push: Any = None) -> Optional[Any]:
    """Backup quinzenal para o canal (core/offsite_quinzenal.py, 04/12).

    Ordem do dono: "o que vai para o telegram pode ser um completo e 3
    complementares apenas com aquilo que for diferente, assim cobrimos
    dois meses se sobrecarregar o sistema" — 1 completa + 3
    complementares a cada 8 semanas, saindo do MESMO snapshot diário da
    HD (`OD_HD_ALVOS`). A completa mede 10,77 GB / 215 partes e o número
    é confirmado com o dono antes do primeiro envio (ordem dele).

    Fora por construção quando falta config: `OD_QUINZENAL=0` desliga,
    e sem `OD_OFFSITE_CHAT`/token o serviço não constrói — mesma
    política do off-site: configuração ausente não grita, só fica fora.
    """
    try:
        from core.offsite_quinzenal import build_service

        svc = build_service(env, push=push)
        if svc is None:
            return None
        log.info("Backup quinzenal no ar (1 completa + 3 complementares)",
                 canal=svc.cfg.chat_id,
                 snapshots=str(svc.cfg.snapshots),
                 staging=str(svc.cfg.staging),
                 cadencia_dias=svc.cfg.cadencia_dias,
                 ciclo=svc.cfg.ciclo_max,
                 fatia_mb=svc.cfg.fatia_max // 1024 ** 2,
                 hora=svc.cfg.hora)
        return svc
    except Exception as exc:
        log.warn("Backup quinzenal desabilitado", error=str(exc))
        return None


async def _run_quinzenal_forever(svc: Any) -> None:
    """Loop do quinzenal: tick a cada intervalo, em thread.

    O `tick()` pode montar um tar de 15 GB e subir 215 partes de 48 MB
    — I/O de disco e de rede pesado não pode prender o event loop
    (Telegram/WebSocket dividem o mesmo loop). O envio é retomável
    (progresso por parte no estado), então um restart no meio do upload
    não recomeça do zero. Exceção é contida no `_supervise`.
    """
    while True:
        try:
            resultado = await asyncio.to_thread(svc.tick)
            for enviado in resultado.get("enviados", []):
                log.info("Backup quinzenal enviado", artefato=enviado)
            for erro in resultado.get("erros", []):
                log.warn("Backup quinzenal com erro", erro=erro)
        except asyncio.CancelledError:  # pragma: no cover — shutdown
            raise
        except Exception as exc:  # um ciclo ruim não mata o loop
            log.error("Ciclo do quinzenal falhou", error=str(exc))
        await asyncio.sleep(svc.cfg.intervalo_s)


async def _run_auto_update_forever(svc: Any) -> None:
    """Loop do auto-update: um tick por intervalo, nunca quente.

    Cada tick é um `tick()` completo (avalia + executa + persiste) — e
    roda em thread (to_thread) porque o re-sync do RAG pode embutir
    chunks novos: I/O pesado não pode prender o event loop dos outros
    loops (Telegram/WebSocket dividem o mesmo loop). O janela/cool-off
    fazem o resto: fora da hora é avaliação barata; dentro, o que passou
    vai para a fila. Exceção é contida no _supervise.
    """
    while True:
        try:
            await asyncio.to_thread(svc.tick)
        except asyncio.CancelledError:  # pragma: no cover — shutdown
            raise
        except Exception as exc:  # um ciclo ruim não mata o loop
            log.error("Ciclo de auto-update falhou", error=str(exc))
        await asyncio.sleep(svc.cfg.intervalo_s)


def build_chat_notify() -> Optional[Any]:
    """Aviso de sala de bate-papo das peças → Telegram do dono (1.23.0).

    A API REST é síncrona (thread do http.server); o sink do Telegram é
    async no loop principal — o wrapper agenda a corrente com
    run_coroutine_threadsafe. Falha de envio nunca propaga (a mensagem
    da sala já foi gravada; o aviso é cortesia).
    """
    notify = build_telegram_sink("usuarios")  # Nexus anuncia a sala
    if notify is None:
        return None
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:  # pragma: no cover — fora do loop
        return None

    def sync_notify(text: str) -> None:
        try:
            asyncio.run_coroutine_threadsafe(notify(text), loop)
        except Exception:  # pragma: no cover
            log.debug("chat_notify não agendado")

    return sync_notify


def build_voice_handlers() -> tuple[Any, Any]:
    """Adaptadores SYNC de voz para a API REST (/transcribe e /tts).

    v1.17.3: o REST nunca teve os motores plugados — /transcribe e /tts
    respondiam 501 no ar; só o Telegram falava. Os handlers do APIServer são
    sync (BaseHTTPRequestHandler), então cada adaptador roda o motor async
    (WhisperSTT/PiperTTS) num event loop próprio por chamada — 1 thread por
    request, padrão do ThreadingHTTPServer.

    Retorna (stt, tts); um dos dois pode ser None quando o binário não existe
    ou OD_VOICE_STT/OD_VOICE_TTS=0 — a rota correspondente segue 501.
    """
    stt = tts = None
    loop_runner = asyncio.run

    # O binário Piper precisa das libs próprias (libespeak-ng, libpiper_phonemize,
    # libonnxruntime) que NÃO estão no loader path do sistema: sem
    # LD_LIBRARY_PATH ele morre com exit 127 — causa silenciosa de síntese
    # vazia. O deploy em /opt/omegadrakon/voice/piper traz as libs junto; o
    # diretório do próprio binário e o paralelo em /opt são os candidatos.
    # FORÇA o caminho correto (testes podem poluir o env com valor vazio/errado).
    lib_dir = None
    for candidato in (
        "/opt/omegadrakon/voice/piper",  # deploy real tem as libs
        str(REPO_ROOT / "voice" / "tts"),  # fallback repo
    ):
        if pathlib.Path(candidato, "libpiper_phonemize.so.1").is_file():
            lib_dir = candidato
            break
    if lib_dir:
        os.environ["LD_LIBRARY_PATH"] = lib_dir

    if env("OD_VOICE_STT", "1") != "0":
        from tools.audio import WhisperSTT

        whisper = WhisperSTT()
        if whisper.available:

            def _stt_handler(audio: bytes) -> Optional[str]:
                """bytes de áudio → texto (whisper.cpp via ffmpeg)."""
                with tempfile.TemporaryDirectory(prefix="od_api_stt_") as tmp_dir:
                    audio_path = pathlib.Path(tmp_dir) / "voz.webm"
                    audio_path.write_bytes(audio)
                    return loop_runner(whisper.transcribe(audio_path))

            stt = _stt_handler
            log.info("Voz STT habilitada na API (whisper.cpp)")
        else:
            log.warn("Voz STT indisponível na API — whisper.cpp ausente")

    if env("OD_VOICE_TTS", "1") != "0":
        from tools.audio import PiperTTS

        piper = PiperTTS()
        if piper.available:
            profile = env("OD_VOICE_PROFILE", "default")

            def _tts_handler(text: str) -> Optional[bytes]:
                """texto → bytes WAV (Piper, voz do perfil)."""
                return loop_runner(piper.synthesize(text, profile=profile))

            tts = _tts_handler
            log.info("Voz TTS habilitada na API (Piper)", voice=profile)
        else:
            log.warn("Voz TTS indisponível na API — Piper ausente")

    return stt, tts


def build_radio_handler(database: Any) -> tuple[Any, str]:
    """Webhook do locutor da rádio Nicky (Etapa D, 27/10).

    O AzuraCast dispara quando a música muda; aqui a fala é montada
    (integrations/radio_webhook.py: frases do banco + notícia G1 +
    hora + clima do legado) e o MP3 sai com a pele de locução (Piper +
    ffmpeg, tools/audio/tts.py). O arquivo é gravado num diretório que
    o AzuraCast enxerga — bind-mount do compose em /home/alex/azuracast.

    Retorna (handler, token):
      * handler: callable síncrono (payload Now Playing) -> {"status"};
        None = rádio desligada (sem banco, sem Piper ou OD_RADIO=0) —
        a rota continua registrada e responde 503.
      * token: segredo do path /radio/webhook/{token} (OD_RADIO_TOKEN);
        vazio = rádio desligada (o handler responde 404, como se a rota
        não existisse).
    """
    token = env("OD_RADIO_TOKEN", "")
    if not token:
        log.warn("Rádio sem OD_RADIO_TOKEN — webhook desligado")
        return None, ""
    if env("OD_RADIO", "1") == "0":
        log.info("Rádio desligada por OD_RADIO=0")
        return None, ""
    if database is None:
        log.warn("Rádio sem banco de frases — webhook desligado")
        return None, ""

    from integrations.radio import garantir_frases
    from integrations.radio_webhook import processar
    from tools.audio import PiperTTS

    # As frases do legado vivem no banco do OD: garante na subida (mesma
    # chamada idempotente do runtime/setup_frases_radio.py).
    try:
        garantir_frases(database)
    except Exception as exc:  # pragma: no cover — banco cai no boot
        log.warn("Frases da rádio não puderam ser garantidas", error=str(exc))

    piper = PiperTTS()
    if not piper.locucao_disponivel:
        log.warn("Rádio sem Piper/ffmpeg — webhook desligado")
        return None, ""

    destino = env(
        "OD_RADIO_ARQUIVO",
        "/home/alex/azuracast/locucoes/anuncio_musica.mp3",
    )
    voz = env("OD_RADIO_VOZ", "dii_pt-BR")

    def _radio(payload: dict) -> dict:
        # Item 1 (01/11): registra a troca no tocadas.txt ANTES da fala —
        # o histórico da página sobrevive mesmo se o Piper falhar.
        # registrar_tocada nunca lança (defesa dentro dela).
        try:
            from integrations.radio_agora import registrar_tocada
            registrar_tocada(payload)
        except Exception as exc:  # pragma: no cover
            log.warn("tocadas.txt pulado", error=str(exc))
        # Cantores indesejados (05/11): a cada troca de faixa, o que já
        # tocou sai do acervo. Só roda quando há algo marcado.
        try:
            from integrations import radio_cantores
            if radio_cantores.pendentes():
                radio_cantores.limpar_tocados()
        except Exception as exc:  # pragma: no cover
            log.warn("limpeza de cantores indesejados pulada", error=str(exc))
        return processar(payload, tts=piper, db=database,
                         destino=destino, voz=voz)

    log.info("Webhook da rádio plugado", voz=voz, destino=destino)
    return _radio, token


def build_api_server(
    orchestrator: Any, metrics: Any = None, health: Any = None,
    action_registry: Any = None, push: Any = None, database: Any = None,
    user_store: Any = None, registry: Any = None, chat_notify: Any = None,
    vector: Any = None, downloads: Any = None, auto_update: Any = None,
    supply_depot: Any = None, nomad_tools: Any = None, notifier: Any = None,
    backups: Any = None, offsite: Any = None, task_queue: Any = None,
    marketplace: Any = None,
):
    """APIServer (integrations/api) sobre o Orchestrator real."""
    from integrations.api import APIConfig, APIServer

    api_key = env("OD_API_KEY", "")
    host = env("OD_API_HOST", "0.0.0.0")  # LAN (site 192.168.0.250:8000)
    port = int(env("OD_API_PORT", "8000"))

    # UserStore (auth de usuários) — habilitado quando há database
    if user_store is None:
        user_store = build_user_store(database)

    # VectorStore do RAG (Parte B) — o MESMO store do prompt alimenta
    # GET /memory/{uid}/search (antes respondia 501: store nunca conectado).
    if vector is None and orchestrator is not None:
        rag = getattr(orchestrator, "rag", None)
        if rag is not None:
            vector = rag.store

    # Voz (v1.17.3): motores reais na API — /transcribe e /tts deixam de
    # ser 501 quando os binários da Fase 6 existem (mesmos do Telegram).
    voice_stt, voice_tts = build_voice_handlers()

    # Rádio Nicky (Etapa D, 27/10): webhook do AzuraCast → locução.
    radio_handler, radio_token = build_radio_handler(database)

    # WhatsApp Cloud API (Meta, 21/11): só monta com as 3 credenciais no
    # .env; sem elas as rotas /webhook/meta respondem 503 e nada muda.
    from integrations.meta import config_do_ambiente as _meta_cfg
    from integrations.meta import construir_handler as _meta_handler

    meta_cfg = _meta_cfg()
    meta_handler = (
        _meta_handler(orchestrator) if meta_cfg.configurado() else None
    )
    if meta_handler is not None:
        log.info("Webhook da Meta (WhatsApp) plugado")

    # Marketplace de plugins (02/12): o serviço existia desde 09/11 mas nunca
    # era construído nem repassado — `APIConfig` não tinha o campo, então
    # TODAS as rotas /admin/marketplace/* respondiam 503 (site e app sem
    # catálogo). Instalado aqui com o mesmo Supply Depot; catálogo vazio é
    # resposta honesta ("nenhum plugin publicado"), não erro.
    if marketplace is None:
        try:
            from core.marketplace import MarketplaceService

            marketplace = MarketplaceService(supply_depot=supply_depot)
            log.info("Marketplace ativo", plugins=len(marketplace.buscar()))
        except Exception as exc:  # nunca derruba o boot da API
            log.warn("Marketplace indisponível", erro=str(exc))
            marketplace = None

    # auth_all: bind exposto na LAN exige X-API-Key em TODOS os endpoints
    server = APIServer(
        orchestrator,
        config=APIConfig(
            host=host,
            port=port,
            api_key=api_key,
            auth_all=env("OD_API_AUTH_ALL", "1") != "0",
            metrics=metrics,  # Fase 7.2: /metrics renderiza o coletor
            health=health,  # Fase 7.3: /health responde o agregado
            action_registry=action_registry,  # v1.2.0: /executa + /actions
            push=push,  # v1.3.0: /push/* (app Android)
            user_store=user_store,  # auth de usuários (registro/login/sessão)
            registry=registry,  # Registro Mestre de peças (item 2 pauta)
            chat_notify=chat_notify,  # sala das peças → Telegram do dono
            downloads=downloads,  # Parte D: fila de downloads resumable
            auto_update=auto_update,  # Parte E: auto-update de conteúdo
            supply_depot=supply_depot,  # Parte F: catálogo de ferramentas
            nomad_tools=nomad_tools,  # DECISÃO FINAL: saúde das 8 no stats
            notifier=notifier,  # métricas do notifier no Status (2026-10-16)
            backups=backups,  # TODO §3.6: perfis do backup automático
            offsite=offsite,  # off-site: canal privado do Telegram
            public_url=env(  # Etapa 4: base do QR de posse no cartão
                "OD_PUBLIC_URL", "https://nicky-server.tail1b1f51.ts.net"
            ),
            stt=voice_stt,  # v1.17.3: /transcribe real (whisper.cpp)
            tts=voice_tts,  # v1.17.3: /tts real (Piper)
            radio=radio_handler,  # Etapa D: locutor da rádio (AzuraCast)
            radio_token=radio_token,  # segredo do path /radio/webhook/{token}
            meta=meta_handler,  # WhatsApp Cloud API (21/11)
            meta_verify_token=meta_cfg.verify_token,
            meta_app_secret=meta_cfg.app_secret,
            # Freio contra força bruta no login (LoginGuard)
            login_max_attempts=int(env("OD_LOGIN_MAX_ATTEMPTS", "5")),
            login_window_s=float(env("OD_LOGIN_WINDOW_S", "300")),
            login_lockout_s=float(env("OD_LOGIN_LOCKOUT_S", "900")),
            # Alias de transporte legado → conta do dono (core/identity.py):
            # o app manda `user_id: "app"` fixo; apontar para a conta faz a
            # conversa do celular cair no histórico do dono.
            account_aliases=parse_aliases(env("OD_ACCOUNT_ALIASES", "")),
            # Conta do dono: a OD_API_KEY é a chave dele (o dono pode tudo,
            # com confirmação nas destrutivas).
            owner_username=env("OD_OWNER_USERNAME", "alex"),
            # Task Queue (R1): sem este repasse a fila era CONSTRUÍDA e
            # iniciada no boot, mas as rotas /admin/tasks ficavam em 503
            # para sempre (o parâmetro chegava e morria na assinatura).
            task_queue=task_queue,
            # Marketplace (02/12): mesmo caso do task_queue — serviço sem
            # repasse = 503 permanente nas rotas /admin/marketplace/*.
            marketplace=marketplace,
            # Estação meteorológica (01/01/2027): banco do sistema para a
            # página/API ler `estacao_leituras`.
            database=database,
        ),
        vector=vector,  # Parte B: /memory/{uid}/search com store real
    )
    return server


def build_ws_server(orchestrator: Any, user_store: Any = None) -> Optional[Any]:
    """WebSocket server para streaming token-a-token (v1.3.0).

    Roda em porta separada (OD_WS_PORT, padrão 8001) e compartilha
    o Orchestrator e o UserStore com a API REST.
    """
    # Verificar se streaming está habilitado
    if env("OD_WS_ENABLED", "1") == "0":
        return None

    api_key = env("OD_API_KEY", "")
    port = int(env("OD_WS_PORT", "8001"))
    api_keys = {api_key} if api_key else set()

    from integrations.api.ws_server import WebSocketServer

    server = WebSocketServer(
        orchestrator,
        port=port,
        api_keys=api_keys,
        user_store=user_store,  # sessão/API key de usuário também autenticam
        # Mesmo mapa do REST: o streaming do app cai no balde da conta.
        account_aliases=parse_aliases(env("OD_ACCOUNT_ALIASES", "")),
        # Mesma conta do dono do REST: define quem fala como admin no stream.
        owner_username=env("OD_OWNER_USERNAME", "alex"),
    )
    log.info(
        "WebSocket server configurado",
        port=port,
        auth="usuário+sessão" if user_store is not None else "OD_API_KEY",
    )
    return server


def build_database() -> Any:
    """Database Layer real (Fase 7.5): PostgreSQL (OD_DB_URL) ou SQLite.

    - `OD_DB_URL=postgres://user:pass@host:port/db` → backend PostgreSQL       (driver pg8000, Python puro);
    - sem OD_DB_URL → SQLite em data/od.db (comportamento legado).

    Conecta as actions de banco do catálogo (database_tables/schema/query)
    via configure_database().
    """
    from storage import Database
    from tools.actions import configure_database

    dsn = env("OD_DB_URL", "")
    if dsn:
        db = Database(pool_size=5, dsn=dsn)
        display = _mask_dsn(dsn)
    else:
        db = Database(REPO_ROOT / "data" / "od.db", pool_size=5)
        display = db.path
    configure_database(db)
    # path no log SEM credenciais (senha nunca vai para journald/syslog)
    log.info("Database Layer ativo", backend=db.backend, path=display)
    return db


def build_plugins() -> Any:
    """Plugin System real (Fase 7.4): carrega plugins de plugins/.

    Actions vão para um ActionRegistry e workflows para um WorkflowEngine
    (permission plugin.<nome> — gate do Security Layer na execução).
    """
    from core.workflows import WorkflowEngine
    from plugins import PluginManager
    from tools.registry import ActionRegistry

    registry = ActionRegistry()
    engine = WorkflowEngine()
    manager = PluginManager(
        root=REPO_ROOT / "plugins",
        registry=registry,
        workflow_engine=engine,
    )
    loaded = manager.load_all()
    log.info(
        "Plugin System ativo",
        plugins=loaded,
        root=str(manager.root),
    )
    return manager


def build_action_registry() -> Any:
    """Action Registry com as 56 actions do catálogo.

    Este registry é usado pelo Telegram Bot para executar actions via
    comando /executa (admin_only). As actions são registradas com
    permission própria (gate do Security Layer na execução).

    Retorna um ActionRegistry populado com todas as actions.
    """
    from core.security import SecurityManager
    from tools.actions import build_registry
    from tools.registry import ActionRegistry

    security = SecurityManager(mode="strict")
    registry = build_registry(security=security)
    # Home Assistant (v1.8.0): injeta o cliente HA nas actions iot_* — o
    # HA está no ar (health "HA alcançável") e as conversas mostravam o
    # LLM alucinando clima que o weather.* do HA sabe de verdade. Sem
    # credenciais, as actions degradam (ok=False) e o chat cai no LLM.
    try:
        from integrations.homeassistant import HAClient, HACredentials

        creds_path = REPO_ROOT / env(
            "OD_HA_CREDENTIALS", "config/iot_credentials.json"
        )
        if creds_path.exists():
            from tools.actions.actions import configure_ha_client

            client = HAClient(HACredentials.from_file(str(creds_path)))
            configure_ha_client(client)
            # Resolução de alvo do controle de luzes ('liga a luz da
            # cozinha' → switch.luz_cozinha_...): as entidades ficam em
            # memória no import; comandos revalidam o estado na execução.
            try:
                from core.intents import configure_ha_entities

                configure_ha_entities(client.list_states())
            except Exception as exc:  # pragma: no cover
                log.warn("Resolução de alvo de luzes sem entidades", error=str(exc))
            log.info("Actions iot_* ligadas ao Home Assistant")
    except Exception as exc:  # pragma: no cover — degrada sem HA
        log.warn("Actions iot_* sem Home Assistant", error=str(exc))
    # Google Workspace: injeta o GoogleClient nas actions google_*
    # — SOMENTE LEITURA. Sem credenciais/token, as actions degradam com
    # ok=False (o chat responde que o Google não está configurado) e nada
    # mais quebra; `runtime/google_auth.py` faz a autorização.
    try:
        from integrations.google import build_google_client

        google_creds = REPO_ROOT / env(
            "OD_GOOGLE_CREDENTIALS", "config/google_credentials.json"
        )
        google_token = REPO_ROOT / env(
            "OD_GOOGLE_TOKEN", "data/google_token.json"
        )
        if google_creds.exists():
            from tools.actions.actions import configure_google_client

            google_client = build_google_client(
                str(google_creds), str(google_token)
            )
            configure_google_client(google_client)
            log.info(
                "Actions google_* ligadas ao Google Workspace",
                autorizado=google_client.authorized,
            )
    except Exception as exc:  # pragma: no cover — degrada sem Google
        log.warn("Actions google_* sem credenciais do Google", error=str(exc))
    log.info(
        "Action Registry ativo",
        actions=registry.metrics.actions,
        security=True,
    )
    return registry


def build_health(
    orchestrator: Any = None,
    audit: Any = None,
    metrics: Any = None,
    database: Any = None,
) -> Any:
    """HealthMonitor real (Fase 7.3): checks dos componentes do od-core.

    Orchestrator e LLM são críticos (derrubam o status para down);
    Audit, Metrics, Database, Home Assistant e MQTT degradam
    (não-críticos). HA e MQTT são checks EXTERNOS (v1.0.0, item 1.4):
    começam como "não configurado (ok)" e são substituídos pelos checks
    reais via register_external_health_checks() quando os componentes
    existem no runtime.
    """
    from observability.health import JANELA_BOOT_PADRAO_S, HealthMonitor

    # Janela (padrão 5 min) em que `tool_*`/`mqtt` falhando são "starting": no
    # boot os containers sobem depois do od-core. `OD_HEALTH_JANELA_BOOT_S=0`
    # desliga (volta a marcar degradado na primeira leitura).
    try:
        _janela_boot = float(
            os.environ.get("OD_HEALTH_JANELA_BOOT_S", JANELA_BOOT_PADRAO_S)
        )
    except ValueError:
        _janela_boot = JANELA_BOOT_PADRAO_S
    monitor = HealthMonitor(boot_window_s=max(0.0, _janela_boot))

    def _check_orchestrator(mon: Any) -> dict[str, Any]:
        if orchestrator is None:
            return {"ok": False, "status": "down", "detail": "sem orchestrator"}
        return {"ok": True, "status": "up", "detail": "orchestrator conectado"}

    def _check_llm(mon: Any) -> dict[str, Any]:
        if orchestrator is None:
            return {"ok": True, "status": "up", "detail": "LLM não avaliável"}
        available = []
        for provider in orchestrator.providers:
            probe = getattr(provider, "is_available", None)
            try:
                if probe is None or probe():
                    available.append(
                        getattr(provider, "name", "") or type(provider).__name__
                    )
            except Exception:  # pragma: no cover — sonda quebrou
                continue
        if available:
            return {
                "ok": True,
                "status": "up",
                "detail": f"{len(available)} provider(s): {', '.join(available)}",
            }
        return {"ok": False, "status": "down", "detail": "nenhum provider de LLM disponível"}

    def _check_audit(mon: Any) -> dict[str, Any]:
        if audit is None:
            return {"ok": True, "status": "up", "detail": "audit ausente (ok)"}
        h = audit.health()
        ok = bool(h.get("ok"))
        return {
            "ok": ok,
            "status": "up" if ok else "down",
            "detail": f"trilha {h.get('file')}",
        }

    def _check_metrics(mon: Any) -> dict[str, Any]:
        if metrics is None:
            return {"ok": True, "status": "up", "detail": "metrics ausente (ok)"}
        h = metrics.health()
        return {"ok": bool(h.get("ok")), "status": "up", "detail": f"{h.get('metrics')} métricas"}

    def _check_database(mon: Any) -> dict[str, Any]:
        if database is None:
            return {"ok": True, "status": "up", "detail": "database ausente (ok)"}
        h = database.health()
        return {
            "ok": bool(h.get("ok")),
            "status": "up" if h.get("ok") else "down",
            "detail": f"{h.get('tables')} tabelas",
        }

    def _check_homeassistant_placeholder(mon: Any) -> dict[str, Any]:
        """Placeholder até o PresenceMonitor (cliente HA) ser construído."""
        return {"ok": True, "status": "up", "detail": "homeassistant não configurado (ok)"}

    def _check_mqtt_placeholder(mon: Any) -> dict[str, Any]:
        """Placeholder até a ponte MQTT ser construída."""
        return {"ok": True, "status": "up", "detail": "mqtt não configurado (ok)"}

    def _check_telemetria(mon: Any) -> dict[str, Any]:
        """Telemetria (F2): desligada é ok; ligada sem SDK é degradação."""
        from core import telemetry

        s = telemetry.status()
        if s["ligado"]:
            destino = s["endpoint"] or "sem exportador"
            return {
                "ok": True,
                "status": "up",
                "detail": f"servico={s['servico']} destino={destino} amostra={s['amostra']}",
            }
        if s["sdk_disponivel"]:
            return {"ok": True, "status": "up", "detail": "desligada por configuração (ok)"}
        return {
            "ok": False,
            "status": "degraded",
            "detail": s["erro"] or "sdk ausente",
        }

    def _check_loops(mon: Any) -> dict[str, Any]:
        """Loops do núcleo (2026-09-15): queda recente degrada o /health.

        Cada loop do modo all é supervisionado (não pode derrubar o core);
        este check é o que torna a queda visível em vez de silenciosa.
        """
        return get_supervision().health()

    monitor.register("orchestrator", _check_orchestrator, critical=True)
    monitor.register("llm", _check_llm, critical=True)
    monitor.register("audit", _check_audit, critical=False)
    monitor.register("metrics", _check_metrics, critical=False)
    monitor.register("database", _check_database, critical=False)
    # Checks externos não-críticos (v1.0.0 item 1.4) — sempre presentes;
    # o estado real entra quando o componente existe (register substitui).
    monitor.register("homeassistant", _check_homeassistant_placeholder, critical=False)
    monitor.register("mqtt", _check_mqtt_placeholder, critical=False)
    monitor.register("loops", _check_loops, critical=False)
    monitor.register("telemetria", _check_telemetria, critical=False)
    monitor.register("latencia", check_latencia, critical=False)
    monitor.register("circuit_breakers", _check_circuit_breakers, critical=False)
    monitor.register("llm_quota", _check_llm_quota, critical=False)
    return monitor


def register_task_queue_health(monitor: Any, task_queue: Any) -> None:
    """Check `task_queue` (14/11): fila, workers, dead letter e retenção.

    Não-crítico: fila quebrada degrada o /health, não derruba o core (a
    mesma regra dos outros componentes operacionais). O resumo vai no
    `detail`; os números estruturados o /health monta direto do snapshot.
    """

    def _check_task_queue(mon: Any) -> dict[str, Any]:
        try:
            s = task_queue.snapshot()
        except Exception as exc:  # fila quebrada não pode derrubar o monitor
            return {
                "ok": False,
                "status": "degraded",
                "detail": f"fila ilegível: {type(exc).__name__}",
            }
        detalhe = (
            f"workers={s['workers']} fila={s['queue_depth']} "
            f"executando={s['running_tasks']} dead_letter={s['dead_letter']} "
            f"concluidas={s['completed_on_disk']}/{s['keep_completed']} "
            f"podadas={s['pruned']}"
        )
        if not s["running"]:
            return {"ok": False, "status": "degraded", "detail": "workers parados — " + detalhe}
        if s["dead_letter"]:
            return {
                "ok": True,
                "status": "degraded",
                "detail": f"{s['dead_letter']} task(s) em dead letter — {detalhe}",
            }
        return {"ok": True, "status": "up", "detail": detalhe}

    monitor.register("task_queue", _check_task_queue, critical=False)


def register_os_updater_health(monitor: Any) -> None:
    """Check `os_updater` (26/11): reboot pendente, pacotes e falhas do ciclo.

    Não-crítico, como os outros componentes operacionais: sistema com reboot
    pendente degrada o /health, não derruba o core. Lê só o JSON de estado e
    o flag de reboot; a contagem de pacotes tem cache de 30 min em
    `core.os_updater.resumo_health` (apt list custa ~0,55 s).
    """

    # Aquece a contagem no boot (thread própria): a primeira abertura do
    # painel já encontra os números, sem pagar apt dentro de uma requisição.
    try:
        from core.os_updater import aquecer_sondagem

        aquecer_sondagem()
    except Exception as exc:  # sonda é enfeite; o check não pode sumir por ela
        log.warn("Não foi possível aquecer a sondagem do SO", erro=str(exc)[:120])

    def _check_os_updater(mon: Any) -> dict[str, Any]:
        try:
            from core.os_updater import resumo_health

            s = resumo_health()
        except Exception as exc:  # atualizador quebrado não derruba o monitor
            return {
                "ok": False,
                "status": "degraded",
                "detail": f"estado do atualizador ilegível: {type(exc).__name__}",
            }
        pacotes = "?" if s["upgradable"] is None else s["upgradable"]
        firmwares = "?" if s["firmware_upgrades"] is None else s["firmware_upgrades"]
        detalhe = (
            f"pacotes={pacotes} firmwares={firmwares} "
            f"falhas={s['falhas_consecutivas']} "
            f"reboot_pendente={'sim' if s['precisa_reboot'] else 'nao'} "
            f"kernel={s['kernel'] or '?'}"
        )
        if s["falhas_consecutivas"]:
            return {
                "ok": False,
                "status": "degraded",
                "detail": f"{s['falhas_consecutivas']} ciclo(s) com falha — " + detalhe,
            }
        if s["precisa_reboot"]:
            return {
                "ok": True,
                "status": "degraded",
                "detail": "reboot pendente — " + detalhe,
            }
        return {"ok": True, "status": "up", "detail": detalhe}

    monitor.register("os_updater", _check_os_updater, critical=False)


def register_units_health(monitor: Any) -> None:
    """Check `units_instaladas` (26/11): unit no repo que o systemd não vê.

    Nasceu de dois casos reais no mesmo dia (`od-os-updater`, `od-io-probe`
    `not-found` com a unit versionada): o sintoma aparecia longe da causa.
    Não-crítico — a unit faltando degrada o `/health`, não derruba o core.
    """

    def _check_units(mon: Any) -> dict[str, Any]:
        try:
            from core.systemd_units import verificar

            r = verificar()
        except Exception as exc:  # verificador quebrado não derruba o monitor
            return {
                "ok": False,
                "status": "degraded",
                "detail": f"verificação de units falhou: {type(exc).__name__}",
            }
        if r.get("erro"):
            return {"ok": False, "status": "degraded", "detail": r["erro"]}
        if r["faltando"]:
            return {
                "ok": False,
                "status": "degraded",
                "detail": (
                    f"{len(r['faltando'])} de {r['total']} unit(s) do repo não "
                    f"instalada(s): {', '.join(r['faltando'])}"
                ),
            }
        return {
            "ok": True,
            "status": "up",
            "detail": f"{r['total']} unit(s) do repo instaladas",
        }

    monitor.register("units_instaladas", _check_units, critical=False)


def register_host_health(monitor: Any) -> None:
    """Checks `memoria` e `discos_usb` (02/12): saúde física do host.

    Nasceu do travamento de 02/12: pressão de memória às 14:18 e o disco
    sdc caindo três vezes (10:36/10:44/10:47, journal do ext4 abortado).
    Nada disso aparecia no `/health` nem no Telegram. As leituras e os
    limiares vivem em `core/saude_host.py` (stdlib, testável); aqui é só a
    ponte para o monitor. Não-crítico: disco/memória em apuros degrada o
    `/health`, mas não derruba o core.
    """

    def _check_memoria(mon: Any) -> dict[str, Any]:
        try:
            from core.saude_host import resumo_memoria

            r = resumo_memoria()
        except Exception as exc:  # sonda quebrada não derruba o monitor
            return {
                "ok": True,
                "status": "up",
                "detail": f"memória não avaliável (ok): {type(exc).__name__}",
            }
        return {
            "ok": bool(r["ok"]),
            "status": "up" if r["ok"] else "degraded",
            "detail": r["detail"],
        }

    def _check_discos_usb(mon: Any) -> dict[str, Any]:
        try:
            from core.saude_host import resumo_discos

            r = resumo_discos()
        except Exception as exc:  # sonda quebrada não derruba o monitor
            return {
                "ok": True,
                "status": "up",
                "detail": f"discos USB não avaliáveis (ok): {type(exc).__name__}",
            }
        return {
            "ok": bool(r["ok"]),
            "status": "up" if r["ok"] else "degraded",
            "detail": r["detail"],
        }

    monitor.register("memoria", _check_memoria, critical=False)
    monitor.register("discos_usb", _check_discos_usb, critical=False)


def _check_circuit_breakers(mon: Any) -> dict[str, Any]:
    """Check dos circuit breakers: lista todos e avisa se algum está aberto."""
    from core.resilience import status_breakers

    breakers = status_breakers()
    if not breakers:
        return {"ok": True, "status": "up", "detail": "nenhum circuito registrado"}
    abertos = [b for b in breakers if b.get("estado") == "aberto"]
    meio_abertos = [b for b in breakers if b.get("estado") == "meia_aberto"]
    detalhes = []
    for b in breakers:
        estado = b.get("estado", "?")
        nome = b.get("nome", "?")
        falhas = b.get("falhas", 0)
        limite = b.get("falhas_limite", 0)
        recuperacao = b.get("recuperacao_s", 0)
        detalhes.append(f"{nome}:{estado}(falhas={falhas}/{limite},rec={recuperacao:.0f}s)")
    if abertos:
        return {
            "ok": False,
            "status": "degraded",
            "detail": f"{len(abertos)} aberto(s) — {'; '.join(detalhes)}",
        }
    if meio_abertos:
        return {
            "ok": True,
            "status": "up",
            "detail": f"{len(meio_abertos)} meia-abertos — {'; '.join(detalhes)}",
        }
    return {"ok": True, "status": "up", "detail": f"{len(breakers)} fechados — {'; '.join(detalhes)}"}


def _check_llm_quota(mon: Any) -> dict[str, Any]:
    """Check `llm_quota` (14/11): cota diária dos providers de LLM no /health.

    Não-crítico: cota no talo degrada o /health, não derruba o core — o
    orchestrator já cai para o próximo provider da cadeia. O que este check
    resolve é a falha silenciosa: sem ele, quando a cota do Groq estoura,
    a resposta cai no 3B local sem ninguém saber por quê.

    Regras:
      * sempre lista TODOS os providers com uso/limite e pct;
      * qualquer provider acima de `OD_QUOTA_ALERTA_PCT` (padrão 80%) —
        degraded, destacando quem passou;
      * provider esgotado (available == 0 com limite conhecido) também
        degrada, mesmo abaixo do alerta se o limite for baixo.
    """
    from core.resilience import status_quota

    try:
        alerta_pct = float(os.environ.get("OD_QUOTA_ALERTA_PCT", "80"))
    except ValueError:
        alerta_pct = 80.0
    try:
        quotas = status_quota()
    except Exception as exc:
        return {"ok": True, "status": "up", "detail": f"cota indisponível: {type(exc).__name__}"}
    if not quotas:
        return {"ok": True, "status": "up", "detail": "nenhum provider registrado"}
    detalhes = []
    acima = []
    esgotados = []
    for q in quotas:
        nome = q.get("provider", "?")
        usado = q.get("used", 0)
        limite = q.get("limit", 0)
        pct = q.get("pct_used", 0.0)
        detalhes.append(f"{nome}: {pct}% ({usado}/{limite})")
        if q.get("exhausted"):
            esgotados.append(f"{nome}: ESGOTADA ({usado}/{limite})")
        elif pct >= alerta_pct:
            acima.append(f"{nome}: {pct}% da cota ({usado}/{limite})")
    if esgotados or acima:
        partes = esgotados + acima
        return {
            "ok": False,
            "status": "degraded",
            "detail": f"alerta de cota (>= {alerta_pct:.0f}%) — {'; '.join(partes)} | todos: {'; '.join(detalhes)}",
        }
    return {"ok": True, "status": "up", "detail": "; ".join(detalhes)}


def _uptime_s() -> float:
    """Segundos desde o boot (0 se /proc/uptime não puder ser lido)."""
    try:
        return float(pathlib.Path("/proc/uptime").read_text().split()[0])
    except (OSError, ValueError, IndexError):
        return 0.0


def check_latencia(mon: Any) -> dict[str, Any]:
    """Check `latencia`: lê o p50/p95 que a sonda periódica gravou (F3).

    `tools/monitor/io_probe.py` roda pelo timer `od-io-probe` e grava
    `data/io_monitor.json` (a mesma sonda usada nas medições de 10/11).
    Regras:
      * arquivo ausente — up, "sonda ainda não rodou" (não degrada um
        sistema recém-instalado antes do primeiro disparo do timer);
      * arquivo velho além de `OD_IO_MONITOR_MAX_IDADE_S` — degraded (o
        timer parou: a métrica não vale mais);
      * p95 do pior alvo acima de `OD_IO_MONITOR_P95_MS` — degraded.
    Nunca é crítico: é sinal de desempenho, não de disponibilidade.
    """
    caminho = pathlib.Path(
        os.environ.get("OD_IO_MONITOR_PATH", "")
        or pathlib.Path(__file__).resolve().parents[1] / "data" / "io_monitor.json"
    )
    try:
        idade_max = float(os.environ.get("OD_IO_MONITOR_MAX_IDADE_S", "900"))
        p95_limite = float(os.environ.get("OD_IO_MONITOR_P95_MS", "250"))
    except ValueError:
        idade_max, p95_limite = 900.0, 250.0
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"ok": True, "status": "up", "detail": "sonda ainda não rodou"}
    except (OSError, ValueError) as exc:
        return {
            "ok": False,
            "status": "degraded",
            "detail": f"sonda ilegível: {type(exc).__name__}",
        }
    alvos = dados.get("alvos") if isinstance(dados, dict) else None
    if not isinstance(alvos, dict) or not alvos:
        return {"ok": False, "status": "degraded", "detail": "sonda sem alvos"}
    idade = max(0.0, time.time() - float(dados.get("ts") or 0))
    # Amostra de um boot ANTERIOR não é "sonda parada": logo após reiniciar o
    # arquivo ainda é o do boot passado e o timer só roda ~5 min depois. Sem
    # esta checagem, todo boot acendia `/health` degraded no check `latencia`
    # (medido em 07/12/2026 com 7 s de uptime) e o od-pos-reboot acusava
    # pendência falsa por causa disso.
    if idade > _uptime_s():
        return {
            "ok": True,
            "status": "up",
            "detail": "sonda ainda não rodou neste boot",
        }
    piores: list[str] = []
    pior_p95 = 0.0
    pior_p50 = 0.0
    for nome, alvo in alvos.items():
        serie = (alvo or {}).get("serie") or {}
        try:
            p95 = float(serie.get("p95_ms") or 0)
            p50 = float(serie.get("p50_ms") or 0)
        except (TypeError, ValueError):
            continue
        if p95 > pior_p95:
            pior_p95, pior_p50 = p95, p50
        piores.append(f"{nome} p95={p95:.1f}ms")
    # Aquecimento descartado pela sonda (29/11): o `/health` dizia só o p95 e
    # uma amostra fria do probe podia parecer lentidão do sistema. Mostrar
    # quantas saíram da conta e qual foi a pior deixa visível qual parte do
    # número é artefato de medição — e "0 descartada(s)" também informa.
    aq_total = 0
    aq_pior = 0.0
    aq_pior_nome = ""
    for nome, alvo in alvos.items():
        serie = (alvo or {}).get("serie") or {}
        try:
            n_aq = int(serie.get("aquecimento") or 0)
        except (TypeError, ValueError):
            n_aq = 0
        if n_aq <= 0:
            continue
        aq_total += n_aq
        valores = serie.get("aquecimento_ms") or []
        if not isinstance(valores, list):
            continue
        for bruto in valores:
            try:
                ms = float(bruto)
            except (TypeError, ValueError):
                continue
            if ms > aq_pior:
                aq_pior, aq_pior_nome = ms, nome
    aq_txt = f"aquecimento {aq_total} descartada(s)"
    if aq_total:
        aq_txt += f", pior {aq_pior:.1f}ms ({aq_pior_nome})"
    resumo = (
        f"p50={pior_p50:.2f}ms p95={pior_p95:.2f}ms "
        f"alvos={len(alvos)} idade={int(idade)}s · {aq_txt}"
    )
    if idade > idade_max:
        return {
            "ok": False,
            "status": "degraded",
            "detail": f"sonda parada há {int(idade)}s (> {int(idade_max)}s) — {resumo}",
        }
    if pior_p95 > p95_limite:
        return {
            "ok": False,
            "status": "degraded",
            "detail": (f"p95 acima de {p95_limite:.0f}ms — {'; '.join(piores)}"
                       f" · {aq_txt}"),
        }
    return {"ok": True, "status": "up", "detail": resumo}


def _homeassistant_check(presence: Any) -> Any:
    """Check externo do Home Assistant: delega ao health() do monitor real.

    presence.health() expõe ok/connected/detail a partir da última leitura
    do HA (PresenceMonitor marca _reachable True/False em cada poll).
    """

    def check(mon: Any) -> dict[str, Any]:
        try:
            h = presence.health()
        except Exception as exc:  # pragma: no cover — presença quebrada
            return {"ok": False, "status": "down", "detail": f"check quebrado: {type(exc).__name__}"}
        ok = bool(h.get("ok", True))
        detail = str(h.get("detail") or ("HA ok" if ok else "HA inacessível"))
        return {"ok": ok, "status": "up" if ok else "degraded", "detail": detail}

    return check


def _mqtt_check(bridge: Any) -> Any:
    """Check externo do MQTT/Mosquitto: delega ao health() da ponte real.

    MQTTBridge.health() reporta ok = conectado ao broker.
    """

    def check(mon: Any) -> dict[str, Any]:
        try:
            h = bridge.health()
        except Exception as exc:  # pragma: no cover — ponte quebrada
            return {"ok": False, "status": "down", "detail": f"check quebrado: {type(exc).__name__}"}
        ok = bool(h.get("ok") or h.get("connected"))
        host = h.get("host", "?")
        return {
            "ok": ok,
            "status": "up" if ok else "degraded",
            "detail": f"broker {host} " + ("conectado" if ok else "sem conexão"),
        }

    return check


def register_external_health_checks(
    health: Any,
    *,
    homeassistant: Any = None,
    mqtt: Any = None,
) -> None:
    """Registra (ou substitui) os checks externos não-críticos no monitor.

    v1.0.0 item 1.4: HA (via PresenceMonitor) e MQTT/Mosquitto (via ponte)
    entram no /health assim que os componentes existem no runtime. Quando o
    componente é None, o placeholder (ok) do build_health permanece.
    """
    if health is None:
        return
    if homeassistant is not None:
        health.register(
            "homeassistant", _homeassistant_check(homeassistant), critical=False
        )
    if mqtt is not None:
        health.register("mqtt", _mqtt_check(mqtt), critical=False)


def register_nomad_health_checks(health: Any) -> Any:
    """Registra as 8 ferramentas do stack Nômade no /health (não-crítico).

    A DECISÃO FINAL 12/10 pedia "integrar healthchecks dos tools no
    /health do OD" — antes desta peça as 9 eram invisíveis (Stirling PDF
    1.917 restarts em crash loop sem ninguém saber). Cada ferramenta vira
    um check `tool_<nome>` (core/nomad_tools.py); nenhuma é crítica: uma
    ferramenta fora degrada o /health em vez de derrubá-lo. Devolve o
    monitor (para o notifier) ou None quando desligado (OD_NOMAD_TOOLS=0).
    """
    if health is None:
        return None
    if env("OD_NOMAD_TOOLS", "1") == "0":
        log.info("Ferramentas Nômades fora do /health (OD_NOMAD_TOOLS=0)")
        return None
    from core.nomad_tools import monitor_padrao

    monitor = monitor_padrao()
    registrados = monitor.registrar_no_health(health)
    log.info(
        "Ferramentas Nômades no /health (DECISÃO FINAL)",
        ferramentas=len(registrados),
    )
    return monitor


def ligar_metricas_auto_update(metrics: Any, auto_update: Any) -> bool:
    """Põe o auto-update como fonte viva do coletor (TODO §3.2).

    O `/metrics` passa a expor os contadores do ciclo
    (`od_auto_update_tick_total`, `..._aplicado_total`, `..._falha_total`
    e os demais) sem abrir o painel. A ligação é **tardia** de propósito:
    o coletor nasce em `build_metrics` (o `/health` depende dele) e o
    serviço de auto-update só existe depois. Best-effort: sem coletor ou
    sem serviço (desligado por env), o boot segue igual e devolve False.
    """
    if metrics is None or auto_update is None:
        return False
    try:
        metrics.add_source(auto_update.prometheus_lines)
    except Exception as exc:  # pragma: no cover — coletor exótico
        log.warn("Métricas do auto-update não ligadas", error=str(exc))
        return False
    log.info("Métricas do auto-update no /metrics (TODO §3.2)")
    return True


def build_metrics(orchestrator: Any = None, audit: Any = None) -> Any:
    """Metrics Collector real (Fase 7.2): fontes vivas do od-core.

    Uptime, Orchestrator e Audit System expõem seus snapshots via sources;
    a API REST adiciona os contadores od_api_* (config.metrics).
    """
    from observability.metrics import MetricsCollector

    collector = MetricsCollector()
    started = time.time()

    def _uptime_source() -> list[str]:
        return [f"od_uptime_seconds {int(time.time() - started)}"]

    def _orchestrator_source() -> list[str]:
        if orchestrator is None:
            return []
        m = orchestrator.metrics.snapshot()
        lines = [
            "# TYPE od_processed_total counter",
            f"od_processed_total {m['processed']}",
            f"od_llm_total {m['llm']}",
            f"od_fallback_total {m['fallback']}",
            f"od_cache_hits_total {m['cache_hits']}",
            f"od_quick_total {m['quick']}",
            f"od_datetime_total {m['datetime']}",
            f"od_rate_limited_total {m['rate_limited']}",
            f"od_errors_total {m['errors']}",
        ]
        return lines

    def _audit_source() -> list[str]:
        if audit is None:
            return []
        m = audit.metrics.snapshot()
        return [
            "# TYPE od_audit_total counter",
            f"od_audit_total {m['total']}",
            f"od_audit_persisted_total {m['persisted']}",
            f"od_audit_allowed_total {m['allowed']}",
            f"od_audit_denied_total {m['denied']}",
            f"od_audit_failed_total {m['failed']}",
            f"od_audit_errors_total {m['errors']}",
        ]

    collector.add_source(_uptime_source)
    collector.add_source(_orchestrator_source)
    collector.add_source(_audit_source)
    return collector


def build_telegram_bot(
    orchestrator: Any,
    action_registry: Any = None,
    auto_extension: Any = None,
    user_store: Any = None,
):
    """TelegramBot real (HTTPTransport) sobre o Orchestrator.

    Voz (v0.21.0): se os binários reais da Fase 6 existirem, o bot
    transcreve áudios recebidos (whisper.cpp) e responde por voz (Piper)
    — controlado por OD_VOICE_STT / OD_VOICE_TTS.
    Auto Extension (v0.27.4): quando disponível, expõe /gerar no bot.
    """
    from integrations.telegram import HTTPTransport, TelegramBot

    token = env("TELEGRAM_BOT_TOKEN", "")
    if not token:
        raise SystemExit(
            "TELEGRAM_BOT_TOKEN ausente — configure o .env (veja runtime/launcher.py)"
        )
    admins = _admin_ids()
    transport = HTTPTransport(token, timeout=30.0)
    offset_file = env("OD_TELEGRAM_OFFSET_FILE", "")

    stt = tts = None
    if env("OD_VOICE_STT", "1") != "0":
        from integrations.telegram.voice import TelegramVoiceSTT
        from tools.audio import WhisperSTT

        whisper = WhisperSTT()
        if whisper.available:
            stt = TelegramVoiceSTT(whisper)
            log.info("Voz STT habilitada (whisper.cpp)")
        else:
            log.warn("Voz STT indisponível — whisper.cpp ausente")
    if env("OD_VOICE_TTS", "1") != "0":
        from integrations.telegram.voice import TelegramVoiceTTS
        from tools.audio import PiperTTS

        piper = PiperTTS()
        if piper.available:
            profile = env("OD_VOICE_PROFILE", "default")
            tts = TelegramVoiceTTS(piper, profile=profile)
            log.info("Voz TTS habilitada (Piper)", voice=profile)
        else:
            log.warn("Voz TTS indisponível — Piper ausente")

    bot = TelegramBot(
        transport,
        orchestrator,
        admin_ids=admins,
        stt=stt,
        tts=tts,
        offset_file=(
            offset_file or str(DATA_DIR / "telegram_offset.json")
        ),
        action_registry=action_registry,
        auto_extension=auto_extension,
        # Mesmo mapa do REST/WS: o chat do Telegram cai no balde da conta.
        account_aliases=parse_aliases(env("OD_ACCOUNT_ALIASES", "")),
        # UserStore: /entrar vincula o chat a uma conta (histórico contínuo).
        user_store=user_store,
    )
    return bot


def build_presence_monitor() -> Any:
    """PresenceMonitor (Fase 6.2) sobre o Home Assistant real.

    Lê as credenciais de config/iot_credentials.json (token do HA),
    monitora person.*/device_tracker.* e notifica o admin no Telegram
    quando alguém chega ou sai de casa. Retorna None sem credenciais.
    """
    from integrations.homeassistant import (
        HACredentials,
        HAClient,
        PresenceConfig,
        PresenceMonitor,
    )

    creds_path = env("OD_HA_CREDENTIALS", "config/iot_credentials.json")
    path = REPO_ROOT / creds_path
    if not path.exists():
        log.warn("Presence desativado — sem credenciais HA", path=str(path))
        return None
    try:
        creds = HACredentials.from_file(path)
    except Exception as exc:  # pragma: no cover — arquivo corrompido
        log.warn("Presence desativado — credenciais HA inválidas", error=str(exc))
        return None
    client = HAClient(creds)
    monitor = PresenceMonitor(
        client,
        config=PresenceConfig(
            poll_interval_s=float(env("OD_PRESENCE_POLL_S", "30")),
            state_file=str(DATA_DIR / "presence_state.json"),
        ),
    )
    return monitor


def build_face_detector() -> Optional[Any]:
    """FaceDetector real (Fase 6.1) sobre a webcam do servidor.

    Retorna None se o OpenCV não estiver disponível ou a webcam não abrir.
    Notifica o admin no Telegram quando uma presença facial é confirmada
    (buffer 3 detecções consecutivas — sem alarme falso de sombra).
    """
    from tools.vision import CV2_AVAILABLE, FaceConfig, FaceDetector

    if not CV2_AVAILABLE:
        log.warn("Vision desativado — OpenCV ausente")
        return None
    detector = FaceDetector(
        config=FaceConfig(
            device=env("OD_VISION_DEVICE", "/dev/video0"),
            poll_interval_s=float(env("OD_VISION_POLL_S", "5.0")),
            captures_dir=str(DATA_DIR / "captures"),
        )
    )
    if detector._cascade is None:
        log.warn("Vision desativado — Haar Cascade indisponível")
        return None
    return detector


def build_mqtt_bridge(event_bus: Any):
    """MQTTBridge real sobre o broker Mosquitto (env OD_MQTT_*)."""
    from integrations.mqtt import MQTTBridge, MQTTClient, MQTTConfig

    client = MQTTClient(
        env("OD_MQTT_HOST", "127.0.0.1"),
        int(env("OD_MQTT_PORT", "1883")),
        client_id=env("OD_MQTT_CLIENT_ID", "od-core"),
        username=env("OD_MQTT_USERNAME", "") or None,
        password=env("OD_MQTT_PASSWORD", "") or None,
        keepalive=30,
    )
    bridge = MQTTBridge(
        client,
        event_bus=event_bus,
        config=MQTTConfig(poll_timeout_s=0.5, reconnect_delay_s=5.0),
    )
    # Tópicos de entrada (mensagens → Event Bus como mqtt.message)
    topics = [
        t.strip()
        for t in env("OD_MQTT_SUBSCRIBE", "od/in/#").split(",")
        if t.strip()
    ]
    bridge.subscribe(topics)
    return bridge


async def _run_api_forever(
    orchestrator: Any, metrics: Any = None, health: Any = None,
    action_registry: Any = None, push: Any = None, database: Any = None,
    downloads: Any = None, auto_update: Any = None, supply_depot: Any = None,
    nomad_tools: Any = None, notifier: Any = None, backups: Any = None,
    offsite: Any = None,
) -> None:
    # Um único UserStore para REST e WebSocket: mesma sessão vale nos dois.
    user_store = build_user_store(database)
    # Registro Mestre de peças (item 2 da pauta) — banco + consulta pública.
    registry = build_registry(database)
    # Avisos da sala de bate-papo das peças ao dono no Telegram (1.23.0).
    chat_notify = build_chat_notify()
    # Fila de downloads resumable (Parte D do NOMAD) — worker próprio.
    # No modo all ela vem de fora compartilhada com o auto-update (Parte E).
    downloads = downloads if downloads is not None else build_download_queue()
    # Task Queue (R1) — fila de tarefas assíncronas com RetryPolicy.
    # Habilitada via OD_TASK_QUEUE_ENABLED=1. Inicia workers se disponível.
    task_queue = build_task_queue(action_registry)
    if task_queue is not None:
        await task_queue.start()
        # Métricas da fila no /health (14/11): só é possível registrar o
        # check AQUI — a fila nasce depois do build_health() (que roda no
        # main) e antes do build_api_server().
        if health is not None:
            register_task_queue_health(health, task_queue)
    # Atualizador de SO no /health (26/11): reboot pendente, pacotes e falhas.
    # Não depende da fila e não roda apt fora do cache — pode ser registrado aqui.
    if health is not None:
        register_os_updater_health(health)
        # Units do repo × systemd (26/11): timer esquecido vira check visível.
        register_units_health(health)
        # Saúde física do host (02/12): pressão de memória e disco USB caindo.
        register_host_health(health)
    # Conecta o ActionRegistry ao Orchestrador TAMBÉM no caminho da API:
    # sem isto o fast path de intenções (Etapa 3.5) fica desligado no chat —
    # "qual o ip do servidor?" caía no LLM em vez da action real (v1.6.1).
    # Antes o connect era feito só no loop do Telegram.
    if action_registry is not None:
        orchestrator.set_action_registry(action_registry)
        log.info("ActionRegistry conectado ao Orchestrator (API)")
    server = build_api_server(
        orchestrator, metrics=metrics, health=health,
        action_registry=action_registry, push=push, database=database,
        user_store=user_store, registry=registry, chat_notify=chat_notify,
        downloads=downloads, auto_update=auto_update,
        supply_depot=supply_depot,  # Parte F: Supply Depot no painel
        nomad_tools=nomad_tools,  # DECISÃO FINAL: saúde das 8 no stats
        notifier=notifier,  # métricas do notifier no /dashboard/stats
        backups=backups,  # TODO §3.6: um bloco por perfil no stats
        offsite=offsite,  # off-site: bloco no stats (canal privado)
        task_queue=task_queue,
    )
    server.serve_background()
    log.info("API REST no ar", port=server.bound_port)

    # WebSocket server para streaming (v1.3.0). Opcional por natureza: se não
    # subir (porta ocupada, websockets ausente), a falha fica contida aqui — o
    # REST e o resto do núcleo NÃO podem cair por causa de um extra de chat.
    ws_server = None
    try:
        ws_server = build_ws_server(orchestrator, user_store=user_store)
        if ws_server:
            ws_server.start()
    except Exception as exc:
        log.warn(
            "WebSocket server não subiu — seguindo sem streaming",
            error=f"{type(exc).__name__}: {exc}",
        )
        ws_server = None

    try:
        while True:
            await asyncio.sleep(3600)
    except asyncio.CancelledError:  # pragma: no cover
        server.stop()
        if downloads is not None:
            downloads.stop()   # o estado é gravado; o boot re-enfileira
        if ws_server:
            ws_server.stop()


async def _run_telegram_forever(
    orchestrator: Any,
    action_registry: Any = None,
    auto_extension: Any = None,
    database: Any = None,
) -> None:
    bot = build_telegram_bot(
        orchestrator,
        action_registry=action_registry,
        auto_extension=auto_extension,
        user_store=build_user_store(database),
    )
    log.info("Telegram bot iniciando polling...", admins=len(bot.admin_ids))
    await bot.run(interval=1.0)
    # Conecta ActionRegistry ao Orchestrator para execução de ações
    if action_registry is not None:
        orchestrator.set_action_registry(action_registry)
        log.info("ActionRegistry conectado ao Orchestrator")


def build_supply_depot(action_registry: Any, health: Any = None) -> Optional[Any]:
    """Supply Depot (Parte F do NOMAD, 2026-10-15).

    Catálogo persistente de ferramentas/skills do orquestrador, estilo
    catálogo do Nômade: pré-voo antes de instalar/atualizar (conflito de
    nome, versão semver com downgrade bloqueado, tamanho/disco), backup +
    rollback de cada versão e customização do dono que sobrevive a
    atualização. No boot, `carregar()` restaura tudo no ActionRegistry —
    a ferramenta gerada pelo /gerar não some mais quando o core reinicia.

    Falha ao construir = None (o core segue sem depot — nunca derruba o
    processo por um extra). OD_SUPPLY_DEPOT=0 desliga.
    """
    if action_registry is None:
        return None
    if env("OD_SUPPLY_DEPOT", "1") == "0":
        return None
    try:
        from tools.supply_depot import SupplyDepot

        depot = SupplyDepot(
            registry=action_registry,
            catalogo_path=DATA_DIR / "ferramentas_catalogo.json",
            codigos_dir=DATA_DIR / "ferramentas",
            backup_dir=DATA_DIR / "ferramentas_backup",
            raiz=DATA_DIR,
        )
        estado = depot.carregar()
        if health is not None:
            health.register("supply_depot", depot.health_check, critical=False)
        log.info("Supply Depot no ar (Parte F NOMAD)",
                 carregadas=estado["carregadas"], erros=estado["erros"],
                 catalogo=depot.resumo()["total"])
        return depot
    except Exception as exc:
        log.warn("Supply Depot desabilitado", error=str(exc))
        return None


def build_auto_extension(
    orchestrator: Any, action_registry: Any, depot: Any = None,
) -> Optional[Any]:
    """Auto Extension (Fase 6.6): gera ferramentas via LLM no registry.

    Usa o primeiro provider LLM do Orchestrator (generate/prompt, timeout)
    e registra no ActionRegistry com permission auto_extension.generated
    (Security Layer media toda execução). Exposto no bot via /gerar.

    Com o Supply Depot (Parte F), o /gerar passa a: pré-voar ANTES do LLM
    (conflito honesto, sem custo de token) e persistir a ferramenta gerada
    em disco (sobrevive a restart, atualizável com rollback).
    """
    if action_registry is None or orchestrator is None:
        return None
    from core.security import SecurityManager
    from tools.auto_extension import AutoExtension

    providers = list(getattr(orchestrator, "providers", None) or [])
    if not providers:
        return None
    return AutoExtension(
        llm=providers[0],
        registry=action_registry,
        security=SecurityManager(mode="strict"),
        depot=depot,
    )


def build_recovery(
    audit: Any = None,
    health: Any = None,
) -> Optional[Any]:
    """RecoveryLoop (v0.27.4): percepção periódica + auto-reparo.

    Fecha o loop de auto-recuperação: Telemetry.collect() periódica alimenta
    o check "perception" do Health Monitor; SelfRepairEngine repara .py
    quebrados mediado pelo Coder Engine. OD_SELF_REPAIR_ENABLED=0 desliga.
    """
    from core.coder import CoderEngine
    from core.recovery import RecoveryLoop
    from core.self_repair import SelfRepairEngine
    from tools.telemetry import Telemetry

    if env("OD_SELF_REPAIR_ENABLED", "1") == "0":
        return None
    coder = CoderEngine(root=REPO_ROOT)
    repair = SelfRepairEngine(coder=coder)
    loop = RecoveryLoop(
        root=REPO_ROOT,
        telemetry=Telemetry(),
        repair=repair,
        audit=audit,
        interval_s=float(env("OD_RECOVERY_INTERVAL_S", "300")),
    )
    if health is not None:
        health.register("perception", loop.perception_check, critical=False)
    return loop


def build_notifier(
    orchestrator: Any,
    *,
    sink: Any = None,
    event_bus: Any = None,
    push: Any = None,
    nomad_tools: Any = None,
    health: Any = None,
) -> Optional[Any]:
    """ProactiveNotifier (Fase 5.3): alertas proativos com sinks plugáveis.

    Sondas padrão (orchestrator/llm/disco/restart) com anti-spam (1/hora) e
    estado persistido em data/notifier_state.json. OD_NOTIFIER_ENABLED=0
    desliga.

    Sinks: Telegram (texto ao admin), **ntfy local na LAN** (08/12: o canal
    que continua entregando com a internet fora; `OD_NTFY_URL` vazio deixa
    tudo como era) e push FCM (alerta no app — o mesmo texto vira notificação
    no celular; push desligado não é erro).

    `nomad_tools` (monitor das 8 ferramentas do stack Nômade, ligado no
    main via register_nomad_health_checks) adiciona a sonda `tool:<nome>`
    — ferramenta fora por 120s+ vira alerta no Telegram.

    Observabilidade/Alertas (TODO §3.6, 2026-10-16) — duas pontes novas:
      * `health`: o HealthMonitor do /health entra no notifier →
        degraded/down vira mensagem pro dono (OD_NOTIFIER_HEALTH=0 desliga);
      * NRestarts do systemd → queda anormal do od-core vira mensagem
        (OD_NOTIFIER_NRESTARTS=0 desliga; só liga com INVOCATION_ID —
        dentro de serviço systemd — ou OD_SERVICE_UNIT explícito).
    O limiar de disco passa a ser configurável: OD_DISK_THRESHOLD_PERCENT
    (padrão 85, o do legado).
    """
    from integrations.notifier import (
        DEFAULT_DISK_THRESHOLD_PERCENT,
        NotifierConfig,
        ProactiveNotifier,
        nrestarts_do_systemd,
    )
    from integrations.ntfy import montar_ntfy

    if env("OD_NOTIFIER_ENABLED", "1") == "0":
        return None
    sinks = [s for s in (sink, montar_ntfy(env),
                         push.sink() if push is not None else None)
             if s is not None]
    config = NotifierConfig(
        state_file=DATA_DIR / "notifier_state.json",
        disk_threshold_percent=float(
            env("OD_DISK_THRESHOLD_PERCENT",
                str(DEFAULT_DISK_THRESHOLD_PERCENT))
        ),
    )
    health_monitor = health if env("OD_NOTIFIER_HEALTH", "1") != "0" else None
    unidade = env("OD_SERVICE_UNIT", "od-core.service")
    em_systemd = bool(os.environ.get("INVOCATION_ID")) or bool(
        env("OD_SERVICE_UNIT", "")
    )
    nrestarts_fn = None
    if env("OD_NOTIFIER_NRESTARTS", "1") != "0" and em_systemd:
        from functools import partial

        nrestarts_fn = partial(nrestarts_do_systemd, unidade)
    return ProactiveNotifier(
        orchestrator,
        config=config,
        sinks=sinks,
        event_bus=event_bus,
        nomad_tools=nomad_tools,
        health_monitor=health_monitor,
        nrestarts_fn=nrestarts_fn,
        unidade=unidade,
    )


async def _run_colapso_forever(monitor: Any, *, ciclos: Optional[int] = None) -> None:
    """Loop do modo colapso: sonda internet e revoga o colapso automático."""
    import asyncio as _asyncio

    intervalo = float(getattr(monitor.cfg, "intervalo_s", 30.0))
    voltas = 0
    while True:
        try:
            monitor.tick()
        except Exception as exc:
            log.error("Monitor de colapso falhou no ciclo", error=str(exc))
        voltas += 1
        if ciclos is not None and voltas >= ciclos:
            return
        await _asyncio.sleep(intervalo)


def _check_colapso(_: Any) -> dict[str, Any]:
    """Check não-crítico: colapso ativo = degradado (nuvem fora)."""
    from core import colapso as colapso_mod

    dados = colapso_mod.estado()
    ativo_ = bool(dados.get("ativo"))
    detalhe = (
        f"ATIVO ({dados.get('origem') or '?'}) — {dados.get('motivo') or 'sem motivo'}"
        if ativo_ else "normal (nuvem disponível)"
    )
    return {
        "ok": not ativo_,
        "status": "degraded" if ativo_ else "up",
        "detail": detalhe,
    }


async def _run_energia_forever(vigia_: Any, *, ciclos: Optional[int] = None) -> None:
    """Loop do vigia de energia (tick a cada ``intervalo_s``).

    Qualquer erro vira log: vigilância com defeito não pode derrubar o núcleo.
    ``ciclos`` existe para o teste rodar um número fixo de voltas.
    """
    import asyncio as _asyncio

    intervalo = float(getattr(vigia_.cfg, "intervalo_s", 20.0))
    voltas = 0
    while True:
        try:
            vigia_.tick()
        except Exception as exc:
            log.error("Vigia de energia falhou no ciclo", error=str(exc))
        voltas += 1
        if ciclos is not None and voltas >= ciclos:
            return
        await _asyncio.sleep(intervalo)


def _check_energia(_: Any) -> dict[str, Any]:
    """Check não-crítico do /health: estado do vigia + permissão de desligar."""
    from core import energia as energia_mod

    dados = energia_mod.estado_atual()
    estado = str(dados.get("estado", "normal"))
    autorizacao = dados.get("autorizado") or {}
    ok = estado == "normal"
    detalhe = (
        f"{estado} · âncoras={dados.get('ancoras', 0)} · "
        f"faltando={len(dados.get('faltando') or [])}"
    )
    if not (autorizacao.get("autorizado") if isinstance(autorizacao, dict) else False):
        detalhe += " · SEM permissão de desligar (polkit)"
    return {"ok": ok, "status": "up" if ok else "degraded", "detail": detalhe}


_BOOT_CACHE: dict[str, Any] = {"em": 0.0, "dados": None}
_BOOT_TTL_S = 300.0


def _check_boot(_: Any) -> dict[str, Any]:
    """Check não-crítico: o OD volta sozinho depois de um apagão?

    Verifica linger do usuário + unidades essenciais habilitadas
    (`core/boot_idempotente.py`). Sem linger, as unidades `--user` só sobem
    com alguém logado — e depois de um apagão não há ninguém logado, então o
    OD ficaria fora sem ninguém para avisar. Cache de 5 min: são dois
    comandos de leitura, mas /health é chamado em rajada.
    """
    import time as _time

    from core import boot_idempotente

    agora = _time.monotonic()
    if _BOOT_CACHE["dados"] is None or agora - float(_BOOT_CACHE["em"]) > _BOOT_TTL_S:
        _BOOT_CACHE["dados"] = boot_idempotente.verificar()
        _BOOT_CACHE["em"] = agora
    dados = _BOOT_CACHE["dados"] or {}
    ok = bool(dados.get("ok"))
    return {
        "ok": ok,
        "status": "up" if ok else "degraded",
        "detail": str(dados.get("detalhe") or ""),
    }


async def _run_recovery_forever(loop: Any) -> None:
    """Ciclo de auto-recuperação: percepção + auto-reparo periódico."""
    log.info(
        "RecoveryLoop iniciando ciclo periódico...",
        interval_s=loop.interval_s,
    )
    await loop.run()


async def _run_radio_decisoes_forever(
    intervalo_s: float = 60.0,
    *,
    api: Any = None,
    dormir: Optional[Callable[[float], Any]] = None,
    ciclos: Optional[int] = None,
) -> None:
    """Timer da janela de decisão da rádio: lembretes e vencimentos.

    Antes (17/11) isso só andava no webhook, a cada troca de faixa — rádio
    parada significava lembrete sem sair e faixa vencida esperando. Aqui o
    relógio é próprio: a cada `intervalo_s` (padrão 60 s) checa se há algo
    pendente e roda `limpar_tocados()` (idempotente — o webhook continua
    chamando para responder rápido na troca de faixa).

    `api`, `dormir` e `ciclos` existem para o teste rodar sem rede/sem
    espera; em produção o módulo real é usado e o laço é infinito. Qualquer
    erro vira log: a janela não pode derrubar o núcleo.
    """
    import asyncio as _asyncio

    if api is None:
        from integrations import radio_cantores as api
    dormir = dormir or _asyncio.sleep
    log.info("Timer da janela de decisão da rádio iniciando...",
             interval_s=intervalo_s)
    rodadas = 0
    while True:
        try:
            # `to_thread`: o push é HTTP síncrono (até ~10 s por aparelho) e
            # não pode travar o event loop da API/Telegram.
            if await _asyncio.to_thread(api.pendentes):
                resumo = await _asyncio.to_thread(api.limpar_tocados)
                if resumo.get("apagadas") or resumo.get("lembretes"):
                    log.info(
                        "janela de decisao da radio checada",
                        apagadas=resumo.get("apagadas"),
                        lembretes=resumo.get("lembretes"),
                        restantes=resumo.get("restantes"),
                    )
            # Resumo diário das faixas que a janela apagou sozinha: uma vez
            # por dia, depois da HORA_RESUMO; sem apagadas, o dia é marcado
            # em silêncio.
            await _asyncio.to_thread(api.enviar_resumo_se_devido)
        except Exception as exc:      # janela é aviso, não portão
            log.warn("checagem da janela de decisao falhou",
                     error=f"{type(exc).__name__}")
        rodadas += 1
        if ciclos is not None and rodadas >= ciclos:
            return
        await dormir(intervalo_s)


async def _run_mqtt_forever(bridge: Any) -> None:
    """Loop da ponte MQTT (reconecta sozinha se o broker cair)."""
    log.info("Ponte MQTT iniciando loop...")
    await bridge.run()


# Três bots do dono (divisão dele em 20/10): um bot por papel. O vazio
# de um papel cai no bot de chat — degradação honesta: um bot fora
# nunca cala o sistema.
PAPEIS_BOT: dict[str, tuple[str, str]] = {
    # @Nicky_Virthy_bot — conversa, comandos do dono
    "chat": ("TELEGRAM_BOT_TOKEN", "OD_TELEGRAM_ADMINS"),
    # @Nexus_Nicky_bot — alertas de usuários pedindo informação
    # (💬 chat das peças, 🔑 registro de posse)
    "usuarios": ("OD_TELEGRAM_USUARIOS_TOKEN", "OD_TELEGRAM_USUARIOS_CHAT"),
    # @nicky_monitor_bot — monitoramento e alertas do sistema
    # (notifier, presença, face, orquestrador)
    "monitor": ("OD_TELEGRAM_MONITOR_TOKEN", "OD_TELEGRAM_MONITOR_CHAT"),
}


def _chat_ids(chave: str) -> set[int]:
    return {
        int(part)
        for part in env(chave, "").split(",")
        if part.strip().isdigit()
    }


def _admin_ids() -> set[int]:
    return _chat_ids("OD_TELEGRAM_ADMINS")


def build_telegram_sink(papel: str = "chat") -> Optional[Any]:
    """Sink de notificação no Telegram do dono — um bot por papel.

    Divisão do dono (20/10), 3 bots, 3 papéis:

      * ``chat`` — a Nicky (@Nicky_Virthy_bot): conversa, comandos;
      * ``usuarios`` — @Nexus_Nicky_bot: alertas de usuários pedindo
        informação (💬 chat das peças, 🔑 registro de posse);
      * ``monitor`` — @nicky_monitor_bot: monitoramento/alertas do
        sistema (notifier, presença, face, resumo do orquestrador).

    Cada papel tem token e chat próprios (``OD_TELEGRAM_<PAPEL>_TOKEN`` /
    ``OD_TELEGRAM_<PAPEL>_CHAT``) e, quando vazios, **cai no bot de
    chat** — um token ausente degrada, não silencia.
    """
    from integrations.telegram import HTTPTransport

    token_env, chat_env = PAPEIS_BOT.get(papel, PAPEIS_BOT["chat"])
    token = env(token_env, "") or env("TELEGRAM_BOT_TOKEN", "")
    chats = sorted(_chat_ids(chat_env)) or sorted(_admin_ids())
    if not token or not chats:
        return None
    transport = HTTPTransport(token, timeout=20.0)
    chat_id = chats[0]

    async def notify(text: str) -> None:
        await transport.send_message(chat_id, text)

    return notify


async def _send_presence_welcome(sink: Any) -> None:
    """Aviso único de ativação do presence (persistido — sem spam)."""
    flag = DATA_DIR / "presence_welcome_sent.flag"
    if flag.exists():
        return
    try:
        await sink(
            "🟢 Monitor de presença ativo — agora acompanho o Home "
            "Assistant e aviso quando você chegar ou sair de casa."
        )
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        flag.write_text("1", encoding="utf-8")
    except Exception as exc:  # pragma: no cover — rede falhou
        log.warn("Aviso de ativação não enviado", error=str(exc))


async def _run_vision_forever(event_bus: Any, detector: Any) -> None:
    """Loop do Face Detector (webcam) com notificação de presença.

    Usa o MESMO Event Bus do núcleo (barramento único — presença/MQTT/
    visão compartilham o bus). Correção v0.28.1: a chamada passava 2 args
    e a assinatura aceitava 1 — crash no startup do modo all quando a
    webcam está habilitada (OD_VISION_ENABLED=1).

    Correção (2026-09-14): o Event Bus entrega o `Event` ao handler (o payload
    fica em `event.data`) — o handler antigo chamava `.get()` direto no
    Event e caía em `AttributeError: 'Event' object has no attribute 'get'`
    a cada `face.presence`, esgotando as 3 tentativas e indo para dead
    letter (visível no journal do od-core até 2026-09-14).
    """
    sink = build_telegram_sink("monitor")
    notified = False

    async def on_change(event: Any) -> None:
        """Presença facial confirmada → aviso único no Telegram."""
        nonlocal notified
        data = getattr(event, "data", None) or {}
        if not isinstance(data, dict) or not data.get("confirmed"):
            return
        if sink is not None and not notified:
            await sink(
                "👤 Presença facial detectada na câmera do servidor "
                "(alguém está na frente)."
            )
            notified = True

    from tools.vision import FACE_TOPIC

    event_bus.subscribe_handler(FACE_TOPIC, on_change)
    detector.event_bus = event_bus
    log.info("Face Detector iniciando captura da webcam...")
    await detector.run()


async def _run_presence_forever(monitor: Any) -> None:
    """Loop do Presence Monitor (poll no HA + notificação Telegram)."""
    sink = build_telegram_sink("monitor")
    if sink is not None:
        from integrations.homeassistant import PresenceMonitor

        async def notify(change: Any) -> None:
            await sink(PresenceMonitor.format_change(change))

        monitor.add_sink(notify)
        await _send_presence_welcome(sink)
    log.info("Presence Monitor iniciando poll no HA...")
    await monitor.run()


async def _aquecer_llm_em_background() -> None:
    """Aquece o caminho quente do chat no boot (medido 02/12).

    A PRIMEIRA mensagem depois de cada restart levava ~20 s: o modelo do
    `sentence-transformers` e a primeira classificação do Query Router eram
    carregados dentro do request (log: "Embedding provider initialized" /
    "Local embedding model loaded" entre o pedido e a resposta). As
    mensagens seguintes levavam 0,9–2,0 s. Aqui o mesmo trabalho roda fora
    do request, em thread, sem chamar LLM nenhum (não gasta cota).

    Nunca levanta: aquecimento é enfeite de latência, não pode derrubar o boot
    nem virar queda no registro de supervisão.
    """
    try:
        from core.query_router import aquecer

        custo = await asyncio.to_thread(aquecer)
        log.info("Pipeline do chat aquecido", custo_s=round(custo, 2))
    except Exception as exc:  # pragma: no cover — depende do ambiente
        log.warn(
            "Não foi possível aquecer o pipeline do chat",
            erro=f"{type(exc).__name__}: {exc}"[:160],
        )


async def _supervise(
    name: str,
    factory: Callable[[], Awaitable[None]],
    *,
    restart: bool = True,
    delay_s: float = 5.0,
    registry: Optional[SupervisionRegistry] = None,
) -> None:
    """Roda um loop do núcleo isolado: a morte dele não derruba o processo.

    O `asyncio.gather(*tasks)` do modo all propaga qualquer exceção de
    qualquer task — foi por isso que um timeout de rede do Telegram derrubou o
    core INTEIRO 89 vezes entre 2026-09-13 e 2026-09-15 (o systemd reiniciava
    o serviço a cada queda, ~10 s fora do ar). Aqui a exceção fica contida, é
    registrada e, se o loop for reiniciável, ele volta com espera; os outros
    loops nunca param.

    Cada queda entra no registro de supervisão (core/supervision.py), que
    alimenta o check "loops" do /health e o alerta do notifier.

    Args:
        name:     Rótulo do loop no log (api, telegram, mqtt, presence...).
        restart:  False para loops que não podem ser recriados — a API sobe o
                  servidor HTTP no primeiro build, então recriá-la conflita
                  na porta.
        delay_s:  Espera antes de reiniciar (evita laço quente).
        registry: Registro de supervisão (default: o do processo).
    """
    supervision = registry if registry is not None else get_supervision()
    while True:
        try:
            await factory()
        except asyncio.CancelledError:  # pragma: no cover — shutdown normal
            raise
        except Exception as exc:  # pragma: no cover — loop quebrou
            queda = supervision.record_drop(
                name, kind=type(exc).__name__, detail=str(exc)
            )
            log.error(
                "Loop do núcleo caiu",
                loop=name, error=type(exc).__name__, detail=str(exc),
                quedas=queda.failures,
            )
        else:  # pragma: no cover — loop retornou sozinho
            supervision.record_drop(
                name, kind="Returned", detail="loop retornou sozinho"
            )
            log.warn("Loop do núcleo retornou", loop=name)
        if not restart:
            return
        restarts = supervision.record_restart(name)
        log.warn(
            "Loop do núcleo reiniciando", loop=name,
            delay_s=delay_s, reinicios=restarts,
        )
        await asyncio.sleep(delay_s)


def _mask_dsn(dsn: str) -> str:
    """Mascara a senha de um DSN para logs (nunca expor credencial)."""
    try:
        import urllib.parse

        parsed = urllib.parse.urlparse(dsn)
        host = parsed.hostname or ""
        port = parsed.port or ""
        db = (parsed.path or "/").lstrip("/")
        user = urllib.parse.unquote(parsed.username or "")
        auth = f"{user}@" if user else ""
        return f"postgres://{auth}{host}:{port}/{db}"
    except Exception:  # pragma: no cover — fallback genérico
        return "postgres://<dsn>"


def _build_event_bus() -> EventBus:
    """Cria o EventBus único usado em todos os modos (exceto modo dedicado)."""
    return EventBus()


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"
    # Modo de introspecção: imprime o manifesto de capacidades e sai.
    if mode == "capabilities":
        from core.capabilities import render_json
        print(render_json())
        return 0
    # Auto-registro do restart (regra 4): o serviço anota sozinho PID, commit
    # e horário no `iniciar/session.json` — não depende de quem reiniciou
    # lembrar. Nunca derruba o boot; só o modo `all` (o serviço) registra.
    if mode == "all" and env("OD_REGISTRAR_RESTART", "1") != "0":
        try:
            from core.registro_restart import registrar_restart

            registrar_restart()
        except Exception as exc:
            log.warn("Auto-registro do restart falhou", error=str(exc))
    # Observabilidade (F2, 10/11/2026): OTel opcional e de import tardio.
    # Sem OD_OTEL_ENDPOINT nada sai pela rede; com span ativo, cada linha do
    # log NICKY carrega trace_id/span_id e casa com o trace no coletor.
    from core import telemetry

    telemetry.configurar()
    _tel = telemetry.status()
    log.info(
        "Telemetria",
        ligado=_tel["ligado"],
        servico=_tel["servico"],
        endpoint=_tel["endpoint"] or "-",
    )
    # Database Layer é montada PRIMEIRO (v1.0.0 item 1.2 — memória usa DB)
    database = build_database()
    orchestrator = build_orchestrator(database=database)
    audit = build_audit_system()
    audit.record(
        source="launcher",
        action="system.startup",
        outcome="info",
        detail=f"od-core no ar (modo {mode}).",
        data={"mode": mode, "pid": os.getpid()},
    )
    log.info(
        "Audit System ativo",
        file=str(audit.file_path) if audit.file_path else "(memória)",
    )
    metrics = build_metrics(orchestrator=orchestrator, audit=audit)
    log.info(
        "Metrics Collector ativo",
        sources=metrics.health()["sources"],
    )
    health = build_health(
        orchestrator=orchestrator,
        audit=audit,
        metrics=metrics,
        database=database,
    )
    log.info(
        "Health Monitor ativo",
        components=len(health.components),
    )
    # Plugin System: acessível via plugins.registry e plugins.engine
    # (Fase 7.4) — carrega plugins de plugins/ com actions e workflows.
    plugins = build_plugins()
    # Action Registry: o catálogo de 56 actions está disponível para
    # execução via Telegram Bot (/executa) e Orchestrator.
    action_registry = build_action_registry()
    # Supply Depot (Parte F do NOMAD): catálogo persistente de ferramentas
    # com pré-voo/rollback — restaura no boot ANTES do auto-extension.
    supply_depot = build_supply_depot(action_registry, health=health)
    # Auto Extension (v0.27.4): gera ferramentas via LLM (/gerar no bot).
    auto_extension = build_auto_extension(
        orchestrator, action_registry, depot=supply_depot,
    )
    # RecoveryLoop (v0.27.4): fecha o loop — percepção + auto-reparo.
    recovery = build_recovery(audit, health)
    mqtt_enabled = env("OD_MQTT_ENABLED", "1") != "0"
    presence_enabled = env("OD_PRESENCE_ENABLED", "1") != "0"
    presence_monitor = build_presence_monitor() if presence_enabled else None
    vision_enabled = env("OD_VISION_ENABLED", "0") != "0"
    face_detector = build_face_detector() if vision_enabled else None
    # Checks externos (v1.0.0 item 1.4): presence monitor pronto no main
    register_external_health_checks(health, homeassistant=presence_monitor)
    # Ferramentas Nômades (DECISÃO FINAL): as 8 do compose entram no
    # /health (tool_kiwix, tool_stirling_pdf...) e no notifier.
    nomad_tools_monitor = register_nomad_health_checks(health)
    # Push FCM: registro de dispositivos + alertas no celular (v1.3.0).
    push = build_push()
    # Fila de downloads (Parte D) compartilhada: API REST + auto-update.
    downloads = build_download_queue()
    # Auto-update de modelos/conteúdo (Parte E do NOMAD).
    auto_update = build_auto_update(
        orchestrator, fila=downloads, health=health,
        push=push,  # aviso FCM "auto-update aplicado" (TODO §3.8)
    )
    # Métricas Prometheus do auto-update (TODO §3.2): o serviço entra como
    # fonte viva do coletor DEPOIS de montado (o coletor existe antes
    # dele — build_metrics roda cedo, o health depende dele).
    ligar_metricas_auto_update(metrics, auto_update)
    # Backups automáticos (TODO §3.6): perfil do estado (diário, 03:00) e
    # perfil das capturas (semanal, 04:00) — cada um com check não-crítico
    # próprio no /health.
    backups = build_backups(push=push)
    for _svc_backup in backups:
        _svc_backup.registrar_no_health(health)
    # Off-site pelo canal privado do Telegram (20/10): envia os tars
    # locais para fora de casa — check não-crítico no /health (fora por
    # construção se faltar OD_OFFSITE_CHAT).
    offsite = build_offsite(push=push)
    if offsite is not None:
        offsite.registrar_no_health(health)
    # Backup quinzenal para o canal (ordem do dono 04/12/2026): 1 completa
    # + 3 complementares a cada 8 semanas, do mesmo snapshot da HD. Check
    # não-crítico no /health (fora por construção sem OD_OFFSITE_CHAT).
    quinzenal = build_quinzenal(push=push)
    if quinzenal is not None:
        quinzenal.registrar_no_health(health)

    async def _all() -> None:
        # Event Bus único da entrega (bridge MQTT ↔ núcleo)
        event_bus = EventBus()
        # Cada loop vai supervisionado: um que cai sozinho não pode levar o
        # core junto (o gather propaga a exceção de qualquer task).
        tasks = [
            _supervise("api", lambda: _run_api_forever(
                orchestrator, metrics, health,
                action_registry=action_registry, push=push, database=database,
                downloads=downloads, auto_update=auto_update,
                supply_depot=supply_depot,  # Parte F: Supply Depot
                nomad_tools=nomad_tools_monitor,  # DECISÃO FINAL: 9 tools
                # métricas no Status — fechamento tardio: o notifier é
                # construído logo abaixo, ainda ANTES do gather invocar
                # esta factory.
                notifier=notifier,
                backups=backups,  # TODO §3.6: bloco por perfil no stats
                offsite=offsite,  # off-site: bloco no stats
            ), restart=False),
            _supervise("telegram", lambda: _run_telegram_forever(
                orchestrator,
                action_registry=action_registry,
                auto_extension=auto_extension,
                database=database,
            )),
        ]
        if auto_update is not None:
            tasks.append(_supervise(
                "auto-update", lambda: _run_auto_update_forever(auto_update),
            ))
            log.info("Loop de auto-update habilitado (Parte E NOMAD)")
        for _svc_backup in backups:
            tasks.append(_supervise(
                f"backup-{_svc_backup.cfg.nome}",
                lambda svc=_svc_backup: _run_backup_forever(svc),
            ))
            log.info("Loop de backup habilitado (TODO §3.6)",
                     perfil=_svc_backup.cfg.nome)
        if offsite is not None:
            tasks.append(_supervise(
                "offsite", lambda: _run_offsite_forever(offsite),
            ))
            log.info("Loop de off-site habilitado (canal privado Telegram)")
        if quinzenal is not None:
            tasks.append(_supervise(
                "quinzenal", lambda: _run_quinzenal_forever(quinzenal),
            ))
            log.info("Loop do backup quinzenal habilitado "
                     "(1 completa + 3 complementares)")
        if recovery is not None:
            tasks.append(
                _supervise("recovery", lambda: _run_recovery_forever(recovery))
            )
            log.info("RecoveryLoop habilitado (percepção + auto-reparo)")
        # Janela de decisão da rádio (17/11): lembrete de 2 h e vencimento
        # deixam de depender da troca de faixa. OD_RADIO_DECISOES_TIMER=0
        # desliga o timer (o webhook continua checando na troca).
        if env("OD_RADIO_DECISOES_TIMER", "1") != "0":
            _intervalo_decisoes = float(
                env("OD_RADIO_DECISOES_INTERVALO_S", "60"))
            tasks.append(_supervise(
                "radio-decisoes",
                lambda: _run_radio_decisoes_forever(_intervalo_decisoes),
            ))
            log.info("Timer da janela de decisão da rádio habilitado",
                     intervalo_s=_intervalo_decisoes)
        notifier = build_notifier(
            orchestrator,
            sink=build_telegram_sink("monitor"),
            event_bus=event_bus,
            push=push,
            nomad_tools=nomad_tools_monitor,
            health=health,
        )
        if notifier is not None:
            notifier.start()
            log.info(
                "ProactiveNotifier habilitado (alertas proativos)",
                health_ponte=notifier.health_monitor is not None,
                nrestarts=notifier.nrestarts_fn is not None,
                disco_pct=notifier.config.disk_threshold_percent,
            )
        if mqtt_enabled:
            bridge = build_mqtt_bridge(event_bus)
            register_external_health_checks(
                health, homeassistant=presence_monitor, mqtt=bridge
            )
            tasks.append(
                _supervise("mqtt", lambda: _run_mqtt_forever(bridge))
            )
            log.info("Ponte MQTT habilitada (od-core)")
        if presence_monitor is not None:
            tasks.append(
                _supervise(
                    "presence", lambda: _run_presence_forever(presence_monitor)
                )
            )
            log.info("Presence Monitor habilitado (od-core)")
        if face_detector is not None:
            tasks.append(
                _supervise(
                    "vision", lambda: _run_vision_forever(event_bus, face_detector)
                )
            )
            log.info("Face Detector habilitado (od-core)")
        # Modo colapso declarado (P1 nº 6): quando a nuvem falha de vez, a
        # cadeia vira local e a resposta DIZ isso; a internet é sondada para
        # revogar o colapso automático quando ela volta.
        from core import colapso as colapso_mod

        monitor_colapso = colapso_mod.MonitorColapso(
            sink=build_telegram_sink("monitor")
        )
        health.register("colapso", _check_colapso, critical=False)
        # O que precisa voltar sozinho depois do apagão (linger + unidades).
        health.register("boot", _check_boot, critical=False)
        tasks.append(_supervise(
            "colapso", lambda: _run_colapso_forever(monitor_colapso)
        ))
        log.info("Monitor de modo colapso habilitado",
                 falhas=monitor_colapso.cfg.falhas_para_declarar)
        # Vigia de energia (21/11): sem USB no no-break, a queda é inferida
        # pelo sumiço simultâneo dos aparelhos da rede. O aviso sai ANTES de
        # qualquer desligamento e a carência permite cancelar.
        if env("OD_ENERGIA_ENABLED", "1") != "0":
            from core import energia as energia_mod

            vigia_energia = energia_mod.VigiaEnergia(
                sink=build_telegram_sink("monitor")
            )
            energia_mod.configurar(vigia_energia)
            health.register("energia", _check_energia, critical=False)
            tasks.append(_supervise(
                "energia", lambda: _run_energia_forever(vigia_energia)
            ))
            log.info(
                "Vigia de energia habilitado (inferência por ARP)",
                intervalo_s=vigia_energia.cfg.intervalo_s,
                carencia_s=vigia_energia.cfg.carencia_s,
                desligar=vigia_energia.cfg.desligar,
            )
        # Aquecimento do caminho quente do chat (02/12): a primeira mensagem
        # depois de cada restart pagava ~20 s (modelo de embedding + primeira
        # classificação do roteador DENTRO do request). Roda em paralelo, uma
        # vez; mensagem quente medida em 0,9–2,0 s.
        tasks.append(_aquecer_llm_em_background())
        await asyncio.gather(*tasks)

    if mode == "api":
        asyncio.run(_run_api_forever(
            orchestrator, metrics, health,
            action_registry=action_registry, push=push,
        ))
    elif mode == "telegram":
        asyncio.run(_run_telegram_forever(
            orchestrator, action_registry=action_registry, database=database
        ))
    elif mode == "mqtt":
        bridge = build_mqtt_bridge(EventBus())
        register_external_health_checks(health, mqtt=bridge)
        asyncio.run(_run_mqtt_forever(bridge))
    elif mode == "recovery":
        loop = recovery or build_recovery(audit, health)
        if loop is None:
            print("recovery indisponível (OD_SELF_REPAIR_ENABLED=0)")
            return 2
        asyncio.run(_run_recovery_forever(loop))
    elif mode == "presence":
        monitor = presence_monitor or build_presence_monitor()
        if monitor is None:
            print("presence indisponível — credenciais HA ausentes")
            return 2
        register_external_health_checks(health, homeassistant=monitor)
        asyncio.run(_run_presence_forever(monitor))
    elif mode == "vision":
        detector = face_detector or build_face_detector()
        if detector is None:
            print("vision indisponível — OpenCV ou webcam ausente")
            return 2
        asyncio.run(_run_vision_forever(_build_event_bus(), detector))
    elif mode == "all":
        asyncio.run(_all())
    else:
        print(
            f"modo desconhecido: {mode!r} "
            "(api|telegram|mqtt|presence|vision|recovery|all|capabilities)"
        )
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
