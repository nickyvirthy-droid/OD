# ANÁLISE GERAL DO SISTEMA OMEGA DRAKON — 10/11/2026

> **Objetivo:** Identificar gargalos, modernizar arquitetura, incorporar estado-da-arte (2024-2025), tornar o sistema **mais rápido, mais inteligente, mais observável, mais resiliente**.
> **Metodologia:** Análise do código atual (60 módulos core/tools, ~18k LOC) + pesquisa de melhores práticas 2024-2025 (LangGraph, Mem0/Zep, OpenTelemetry, Harmonia/RAGO, semantic caching, checkpointing, human-in-the-loop).
> **Resultado:** TODO priorizado para execução incremental ("devagar").

---

## 1. RESUMO EXECUTIVO DO ESTADO ATUAL

| Dimensão | Estado Atual | Gap Principal |
|----------|--------------|---------------|
| **Orquestração** | `orchestrator.py` monolítico (2285 linhas), loop síncrono, sem checkpointing | Sem durabilidade, sem resumo pós-falha, sem paralelismo controlado |
| **Memória** | **F4 completo (fases 1–4):** grafo temporal de fatos/entidades em `data/memory.db` (substituição sem apagar), ações `salvar_fato`/`buscar_memoria`, captura automática no chat, bloco no prompt (recall 90% → 100% com vetor), consolidação semanal e expiração de efêmero; resultado semântico cacheado por consulta normalizada | Histórico de chat segue em 20 mensagens por perfil; a primeira consulta sem match lexical ainda paga ~0,4 s (repetição: ~0,7 ms) |
| **RAG** | Embedding local + busca vetorial simples, cache LLM básico | Sem semantic caching, sem hybrid search, sem otimização KV-cache, latência não medida |
| **Observabilidade** | **F2 entregue:** `core/telemetry.py` (OTel spans + métricas), log com `trace_id`/`span_id`, checks `telemetria` e `latencia` no `/health` | Sem coletor OTel/Grafana (infra) nem alertas — o código já exporta para o endpoint que for configurado |
| **Resiliência** | **R2 entregue:** `core/resilience.py` com disjuntor por provider de LLM e degradação via fallback | Sem task queue (R1) nem retry policy declarativo; bulkhead dispensado por falta de pool saturado medido |
| **Performance** | **F3 encerrado:** gargalos reais medidos e corrigidos (cache do APK, fila de listen); sonda contínua de p50/p95 | Sem async I/O — descartado com medição (thread-por-requisição); connection pooling sem demanda medida |
| **Segurança** | Security Layer (scope, permissions, approval) | Sem sandbox real para plugins, sem supply chain verification além Ed25519 |
| **Developer Experience** | Canal de dev on-demand, testes 4241 passed | Sem hot-reload de código, sem time-travel debugging, sem eval framework |

---

## 2. TODO PRIORIZADO (MATRIZ IMPACTO × ESFORÇO)

### 🔴 CRÍTICO — Fundação (fazer primeiro, habilita o resto)

| ID | Item | Esforço | Impacto | Referência |
|----|------|---------|---------|------------|
| **F1** | **Migrar orquestrador para grafo de execução (LangGraph-style)** | Alto | 🔥🔥🔥 | LangGraph blog 2024-2025: checkpointing, parallelization, streaming, human-in-the-loop, task queue, tracing nativo |
| **F2** | ~~Implementar OpenTelemetry distribuído (traces + metrics + logs correlacionados)~~ **ENTREGUE (10/11)**: SDK + spans + métricas + log correlacionado + check no `/health`; falta só o coletor/Grafana (infra) — ver §3 | Médio | 🔥🔥🔥 | python-observability.com, structlog + OTel + BatchSpanProcessor |
| **F3** | ~~Substituir I/O síncrono por async em todo o core~~ **ENCERRADO (10/11)** com escopo revisado por medição: o problema real era trabalho de CPU no handler e backlog de socket — ver §3 | Alto → Baixo | 🔥🔥 | `aiohttp`, `asyncpg`, `asyncio.to_thread` para bloqueantes |
| **F4** | **Memory Layer estruturada (Mem0/Zep-style: grafo temporal + consolidação)** — **fases 1–4 ENTREGUES (10/11)**: grafo temporal em SQLite, extração determinística, 2 actions, bloco de memória no prompt (recall@5 0% → 90%), consolidação semanal com expiração de efêmero e busca semântica sob demanda (**recall@5 9/10 → 10/10**, 0 falsos positivos) (§3) | Alto → Médio | 🔥🔥🔥 | Mem0 (arXiv 2504.19413), Zep (arXiv 2501.13956), LOCOMO/LongMemEval |

### 🟡 ALTO — Inteligência & Performance

| ID | Item | Esforço | Impacto | Referência |
|----|------|---------|---------|------------|
| **I1** | ~~Semantic Caching no RAG~~ **ENCERRADO (08/12): DESLIGADO por medição** — módulo em processo, sem Redis (nunca usou); paráfrases reais ficam abaixo de 0,95 e o cache exato já cobre a repetição (29–41 ms). Ver §4 | Médio | 🔥 | Vector DB optimization blog (60% latency reduction), RAGO/Harmonia |
| **I2** | **Hybrid Search (BM25 + dense + reranker) + metadata filtering** | Médio | 🔥🔥 | AWS Generative AI Atlas, RAG performance tuning |
| **I3** | **KV-Cache optimization para geração (prefix reuse, cross-layer sharing)** | Alto | 🔥 | CacheGen, FastCache, MiniCache (arXiv 2024-2025) |
| **I4** | **Query Routing / Classificação de intenção antes do RAG** | Baixo | 🔥🔥 | RAG in Production: router decide strategy per query type |
| **I5** | **Streaming de tokens (SSE/WebSocket) para chat** | Médio | 🔥🔥 | LangGraph 6 stream modes, perceived latency reduction |
| **I6** | **Batch/async embedding generation (sentence-transformers + ONNX)** | Médio | 🔥 | BGE embeddings faster than OpenAI, connection pooling |

### 🟢 MÉDIO — Resiliência & DX

| ID | Item | Esforço | Impacto | Referência |
|----|------|---------|---------|------------|
| **R1** | **Task Queue durável (Redis/RQ ou Celery) + RetryPolicy declarativo** | Médio | 🔥🔥 | LangGraph Platform, circuit breaker pattern |
| **R2** | ~~Circuit Breaker + Bulkhead + Graceful Degradation~~ **ENTREGUE (10/11)**: disjuntor por provider de LLM, degradação graciosa pelo fallback existente; bulkhead não aplicável hoje — ver §3 | Baixo | 🔥 | Resilience4j patterns, AWS Well-Architected |
| **R3** | **Hot-reload de ferramentas/plugins sem reiniciar od-core** | Médio | 🔥 | PluginManager já tem reload, integrar com watchdog |
| **R4** | **Time-travel debugging (checkpoint replay) para orquestrador** | Alto | 🔥 | LangGraph checkpointing + time travel |
| **R5** | **Eval Framework automatizado (LOCOMO/LongMemEval + custom)** | Médio | 🔥🔥 | Letta Leaderboard, Zep benchmarks, benchmarking contínuo |

### 🔵 BAIXO — Polimento & Futuro

| ID | Item | Esforço | Impacto |
|----|------|---------|---------|
| **P1** | Multi-tenancy real (isolamento por `OD_ACCOUNT_ALIASES` + vector DB namespaces) | Alto | 🔥 |
| **P2** | Plugin sandbox real (gVisor/Firecracker/WASM) | Muito Alto | 🔥 |
| **P3** | Auto-scaling horizontal (K8s HPA + metrics customizadas) | Alto | 🔥 |
| **P4** | Supply chain security (SBOM, cosign, SLSA) | Médio | 🔥 |
| **P5** | UI/UX: painel admin em React/Next.js (substituir HTML servido) | Alto | 🔥 |

### 📍 Revisão de 17/11/2026 — o que está aberto e a ordem das próximas entregas

> Pedido do dono: "Revisar as checkboxes abertas do TODO e priorizar as
> próximas entregas". Cada item foi conferido **no código e nos commits**, não
> de memória. Resultado da auditoria: **38 abertas** → **32 abertas / 78
> fechadas**; toda prioridade abaixo tem evidência (arquivo, commit ou
> medição) e nenhum item foi inventado.

**Higiene feita nesta revisão** (não são entregas novas — são dívidas de
registro):

1. Fechados com evidência: "fechar o lote de 13/11" (gate 4656 e commits de
   14/11), "remover a duplicata de `_task_queue_or_503` + teste da fila"
   (duplicata = 1, `tests/test_task_queue.py` 35 KB), "decisão do
   `semantic_cache=` no boot" (`f2c784a`, desligado por padrão),
   "`docs/ARCHITECTURE_v2.md`" (300 linhas, commit `93aadd7`) e "fila de
   download resumable" (`core/downloads.py` com `Range` + SSE, já usada pelo
   app).
2. Removida a **duplicata** de "Task Queue (Redis/RQ)" (existia em dois
   lugares do roadmap) e reescopada a que ficou.
3. Corrigido o texto órfão que sobrou embaixo do item de `web_search`.
4. Reescopado "enxugar o prompt do Gemini": a cota é por **requisição**
   (20/dia), não por byte — o item agora fala do ganho real (latência e
   contexto útil).

**Higiene de 28/11/2026** (auditoria pedida pelo dono, conferida no código):
**28 abertas → 24 abertas / 135 fechadas**. Quatro checkboxes estavam
contradizendo o próprio texto do documento e foram fechados:

- **Teste ZIM ↔ compose** — entregue em 18/11 (`tests/test_zim_compose.py`,
  **11 passed** em 28/11).
- **I2 Hybrid Search** — ligado em produção desde 25/11 (`OD_RAG_HIBRIDO`
  padrão `1`); o reranker neural ficou fora **por decisão medida (30/11: não
  plugar)** — a RAG tem reranker próprio (cosseno + overlap IDF).
- **R1 fila distribuída** — reescopado em 17/11; a fila própria em produção
  cobre o caso.
- **`llm_cache` de modelo local** — testado e descartado em 17/11.

Continuam abertos **12 itens** (modo colapso, aviso de retorno de energia,
`xdg-desktop-portal`, reranker neural, R5, crédito real do OpenAI, cache de
embedding, `upsc` e enxugar o prompt fechados em 30/11; **OTel/Grafana e
alertas fechados em 01/12** com a stack implantada e provada ao vivo):
**código não tem mais nada aberto** — o que resta é decisão do dono (I1,
quarentena de `revisar/`, app por papel, connection pools, VRAM no
comparador) e compra/físico (medidores de energia, mídia off-site, segundo nó,
reteste 7B, Homebox, WhatsApp Cloud API). O que se compra está em
**`/compras`** (regra 31: compra não é pendência).
**A lista viva das pendências abertas, em ordem de antiguidade, é
`docs/PENDENCIAS.md`** (regra 32) — esta seção guarda o histórico e o detalhe
técnico; o placar de abertas se lê lá, sem refazer `git blame`.

#### P0 — esta semana (barato, risco real, evidência na mão)

| # | Entrega | Por que agora | Esforço |
|---|---------|---------------|---------|
| 1 | ~~**Guarda do `llm_cache` para conversa comum**~~ **ENTREGUE 17/11 + 18/11** — `_resposta_do_cache()` valida na LEITURA e apaga a entrada envenenada (vira MISS); 18/11 ampliou o anti-falso-sucesso para rádio/volume/luzes: **3 entradas inventadas** no cache vivo recusadas, 0 legítimas | Hoje o cache pode devolver resposta **inventada** de conversa (o guarda só barra comando de action). É a classe de defeito que faz o OD "parecer menos inteligente" e agora fica gravada em cache. | Baixo–médio |
| 2 | ~~**Corpus de frases reais do dono**~~ **ENTREGUE 18/11** — `tests/test_corpus_frases_dono.py`, 32 testes, 13 frases verbatim com origem conferida | Os buracos de casamento só aparecem em uso (disco, papéis, rádio) e cada um custou um turno de conserto. Custo: nenhum — as frases já existem. | Baixo |
| 3 | ~~**Teste ZIM ↔ compose**~~ **ENTREGUE 18/11** — `tests/test_zim_compose.py` (11 testes) + `tools/checar_zim_compose.py` (guarda nas duas direções, rodável no CI). Acervo real: **14 ZIMs alinhados** com o `command`. | Um ZIM novo só entra na busca se alguém lembrar do `command`; 14 ZIMs/40,3 GB já hoje sem guarda. | Baixo |
| 4 | ~~**Espelho: `.gguf` 3B + binário do llama.cpp com MANIFEST**~~ **ENTREGUE 18/11** — `od-mirror/models/` + `od-mirror/runtimes/llama/`, MANIFEST 133 entradas (51 novas, 51/51 OK) e **prova real**: o `llama-server` do espelho subiu de `/tmp` sem `LD_LIBRARY_PATH`, carregou o `.gguf` do espelho e respondeu `/v1/models`. | O "offline" do OD dependia de `/home/alex/llama.cpp` sobreviver; o resto do espelho já está pronto em `od-mirror`. | Baixo |

#### P1 — próximas duas semanas (valor alto, escopo médio)

| # | Entrega | Por que agora | Esforço |
|---|---------|---------------|---------|
| 5 | ~~**Ligar o I2 (Hybrid Search) no RAG com medição antes/depois**~~ **ENTREGUE E LIGADO 25/11** — fiação de 18/11 + recalibração medida: nenhum par (score, overlap) do piso denso separa (os 2 falsos positivos são **as nossas transcrições** citando a pergunta do gate, comb 0,439/0,447 acima do relevante mais fraco 0,410), então entrou um piso **só-lexical** `PISO_SCORE_LEXICAL = 0,47` (pior irrelevante + 0,023), com o piso denso **intocado**. Gate nos dois modos: **8/8 relevantes · 0/8 irrelevantes · 6/6 paráfrases · 2/2 estruturais**; resgates reais mantidos (eval 0,636, Registro Mestre 0,628). `OD_RAG_HIBRIDO` agora **ON** por padrão; medidor reprodutível em `tools/recalibrar_piso_hibrido.py`. | Médio |
| 6 | ~~**Modo colapso declarado**~~ **ENTREGUE 21/11, FECHADO 30/11 com a prova que faltava** — `core/colapso.py`: declaração automática em 3 falhas de nuvem, declaração manual pela action `colapso`, estado persistido em `data/colapso.json`, check não-crítico `colapso` no `/health` e monitor que revoga o colapso automático quando a internet volta. **Buraco achado e corrigido em 30/11:** o aviso “⚡ modo colapso — respondendo só com a IA local” só era aplicado em `_finish` (porta REST); o streaming (WebSocket/app) entregava o frame `done` com o texto cru, então a UI token-a-token continuava mostrando a queda para o 3B **em silêncio** — justamente o defeito que o item existe para acabar. Agora `_declarar_colapso()` cobre as duas portas. **Prova viva 30/11:** ligar pela action → `/health` `degraded/ATIVO (manual)` e `/message` `route=fallback llm=gemma-local` com o prefixo, SSE `done.content` com o prefixo; desligar → `/health` `up/normal`, `route=llm llm_used=groq` sem prefixo. **Defeito colateral medido:** com o colapso real ligado a suíte quebrava (31 failed) porque lia o `data/colapso.json` do dono; fixture de isolamento no `tests/conftest.py` → **339 passed com o colapso real ligado**. Gate completo **6047 passed / 23 skipped / 0 failed**. | Médio |
| 7 | **Backup fora da máquina + teste de restauração real** — **restauração PROVADA 19/11** e **offsite PROVADO 25/11**: o dump do dia está, com sha256 idêntico (`3bfaff1c…`), no snapshot das duas HDs (Mídias e Arquivos) e dentro do tar enviado ao canal do Telegram; a **cópia do HD** restaura (14 tabelas/604 linhas, 0,17 s) e `tools/checar_offsite_pg.py` confere isso a qualquer momento. Pendente só a **mídia física fora do local** (pendrive/SSD criptografado = **compra**, `/compras` #3, regra 31). **19/12/2026: compra nº 3 FECHADA por decisão do dono** — o HD Backups (que já é usado) serve como mídia e a cópia fora da casa fica no Telegram; riscos aceitos: mesma casa e NTFS sem criptografia. | É o DoD do plano de continuidade: o dump do Postgres e o snapshot já existem, mas **nunca foram restaurados**. | Médio |
| 8 | **Comparador de modelos lado a lado + monitor de hardware** | Ideia do GSN Offline (17/11) e o dono já pediu para "usar a melhor IA": hoje a escolha é por log, não por comparação ao vivo. | Médio |

#### P2 — depende de decisão ou compra do dono

| # | Entrega | O que trava |
|---|---------|-------------|
| 9 | ~~**Nobreak 1200–1500 VA com USB**~~ **FECHADO 08/12** — o Attiv 1500 VA em uso fica (ordem do dono); o item vira **medidor de queda** — **compra, não pendência**: `/compras` #2 (só o que o inventário por foto mostrar que falta) + monitor no `readiness_report` | Compra futura do dono. `readiness_report` mede **6/9** e energia é o buraco nº 1 — sem saber da queda nada mais sobrevive ao apagão. |
| 10 | **Segundo nó na LAN / rádios LoRa** | Compra/arquitetura. Hoje o Telegram é o único canal externo. |
| 11 | **App por papel (abas escondidas por papel)** | Decisão do dono; recomendação escrita (1 app, recorte no `role`, aba "Casa" data-driven). |
| 12 | **OpenAI com crédito real** / **I1 definitivamente desligado** | Saldo do dono / decisão. I1: recomendação medida é manter desligado (0 acerto extra). |
| 13 | **Projeti** (lixo do `google-services.json`, APK órfão, ferramentas Windows, dados do Orion) | ~~Regra 7: apagar/mover é só com aprovação~~ **RESOLVIDO 15/12** — a pasta `Cod/` foi analisada, compactada (`~/pendentes_para_hd/Cod_Projeti_2026-12-15.7z`, 158 KiB) e podada (**~287 MB**): saíram os 4 portáteis Windows, o APK órfão de 51 MB e a extração do APK. O efetivo está **provado no banco** (`pessoas`, 92 registros = 92 matrículas do `.7z`, 0 diferença campo a campo). `Cod/` no `.gitignore`. Detalhe em §Projeti. |

#### P3 — infra e "quando houver demanda"

| # | Entrega | Nota |
|---|---------|------|
| 14 | OTel Collector + Grafana + alertas | SDK já exporta; falta só a infra e onde hospedar. |
| 15 | ~~**R5 Eval framework no CI**~~ **ENTREGUE 28/11** — `evals/locomo.py` + `evals/locomo_subset.jsonl` (3 conversas, **69 turnos**, **27 perguntas**) e `evals/benchmarks.py` juntando ao eval de respostas existente; baseline em `evals/baseline-locomo.json`, gate rodando no CI (`python -m evals.benchmarks`). Medido: **produção recall@5 93% / MRR 0,889 / 0 falsos positivos**; turnos recall@5 100%. `tests/test_eval_locomo.py`: 27 testes. | Ganha valor junto do item 5 (comparar antes/depois sem palpite). |
| 16 | ~~**RAG: cache de embedding de documento**~~ **ENTREGUE 28/11** — já existia (o store persiste `vector_json` e o `sync()` compara o sha), faltava prova e sobrava desperdício: `tests/test_rag.py::TestCacheDeEmbedding` (3 casos, contando chamadas do provider) prova que sync sem mudança e restart no mesmo diretório **não embedam nada** e só o chunk alterado reembeda. No caminho, 2 desperdícios corrigidos: `add_many` duplicado no `sync()` e `_listar_namespace()` pagando um embedding por sync (agora `VectorStore.list_docs()`). | Ganho local, sem risco. |
| 17 | Mapas: rótulos não-latinos e zoom 15 urbano | Rótulos não-latinos **embutidos 26/11** (hebraico, árabe, siríaco, devanagari, tailandês, vietnamita, pontuação; CJK/hangul não existem na fonte Protomaps). z15: só com demanda medida. |
| 18 | ~~IA local: reteste do 7B Q3_K_M / `-c 4096`~~ **MEDIDO 08/12** — `Q3_K_M` `-c4096` p50 **54,07 s = 1,23×** o do 3B (critério ≤2× **passou**; era 3,70× em 12/11), 3,9 GiB de RAM livre (Q4: 3,0). Q6 recusada pelos 7B. Produção segue no 3B; promoção é decisão do dono. | ~~Depende de RAM livre~~ — RAM decidida. |
| 19 | Espelho: restauração real (venv limpo + container) | **Feito 26/11** — venv limpo offline rodou o gate (5807/17/2) e o Postgres subiu do tar com `--network none`; MANIFEST 134/134. Ver `docs/ESPELHO_RESTAURACAO.md`. |
| 20 | NV (DAG/scheduler, security layer) e dados do Orion | Referência arquivada; **sem demanda medida** — não portar. |
| 21 | **Kaggle como máquina de treino** (2× T4 grátis, ~30 h/semana) — encoder multilíngue do RAG | **Guardado 15/12 a pedido do dono** (*"vamos implementar isso com mais tempo no futuro"*). Detalhe completo em §Kaggle. Bloqueio: conta Kaggle com telefone verificado + `kaggle.json` + OK de privacidade. |

---

## 3. DETALHAMENTO DOS ITENS CRÍTICOS

### F1 — Orquestrador como Grafo (LangGraph-style)
**Por que:** Orchestrator atual (2285 linhas) é um loop monolítico, sem checkpointing, sem paralelismo seguro, sem resumo pós-falha, sem human-in-the-loop.

**Arquitetura alvo:**
```python
# Estado compartilhado tipado
class OrchestratorState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]
    user_id: str
    session_id: str
    active_tools: list[str]
    pending_human_input: Optional[HumanInput]
    checkpoints: list[Checkpoint]

# Nós = unidades de trabalho atômicas
def node_intent_classification(state): ...
def node_tool_selection(state): ...
def node_tool_execution(state): ...
def node_response_generation(state): ...
def node_human_in_the_loop(state): ...

# Grafo com edges condicionais + paralelos
builder = StateGraph(OrchestratorState)
builder.add_node("classify", node_intent_classification)
builder.add_node("select_tools", node_tool_selection)
builder.add_node("execute_parallel", parallel_tool_execution)  # fan-out
builder.add_node("generate", node_response_generation)
builder.add_node("human_loop", node_human_in_the_loop)
builder.add_edge(START, "classify")
builder.add_conditional_edges("classify", route_by_intent)
builder.add_edge("execute_parallel", "generate")
builder.add_edge("generate", "human_loop")
builder.add_conditional_edges("human_loop", route_after_human)

# Checkpointing automático (MsgPack, encriptado opcional)
checkpointer = SqliteSaver("data/checkpoints.db")
graph = builder.compile(checkpointer=checkpointer)
```

**Benefícios mensuráveis:**
- Paralelização segura de tool calls independentes (até 3-5x speedup)
- Resumo exato do ponto de falha (checkpoint a cada nó)
- Human-in-the-loop nativo (aprovar/rejeitar/editar ação)
- Streaming nativo (tokens, node updates, custom events)
- Tracing automático (cada nó = span OTel)

### F2 — OpenTelemetry Completo
**Stack:** `opentelemetry-sdk` + `opentelemetry-instrument` + `structlog` + `prometheus-client` (multiprocess) + OTel Collector → Grafana (Tempo + Loki + Prometheus)

**Instrumentação mínima:**
```python
# core/telemetry.py
from opentelemetry import trace, metrics
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.asyncio import AsyncioInstrumentor
from opentelemetry.instrumentation.aiohttp_client import AioHttpClientInstrumentor
from opentelemetry.instrumentation.requests import RequestsInstrumentor

# Provider global
provider = TracerProvider(resource=Resource.create({
    "service.name": "omega-drakon",
    "service.version": "1.44.0",
    "deployment.environment": "production",
}))
provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
trace.set_tracer_provider(provider)

# Auto-instrumentação
AsyncioInstrumentor().instrument()
AioHttpClientInstrumentor().instrument()
RequestsInstrumentor().instrument()

# Structlog com trace correlation
import structlog
structlog.configure(
    processors=[
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.JSONRenderer(),
    ],
    wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
    context_class=dict,
    logger_factory=structlog.PrintLoggerFactory(),
)
logger = structlog.get_logger()

# Uso: logger.info("evento", trace_id=trace.get_current_span().get_span_context().trace_id)
```

#### F2 — FECHAMENTO (2026-11-10)

**Status: entregue a fatia de software; resta a infraestrutura** (coletor +
Grafana), que depende de decisão de hospedagem e não de código.

| Peça | O que entrou |
|---|---|
| `core/telemetry.py` | `configurar()` idempotente, `span()`, `cronometrar()`, `contar()`, `atribuir()`, `trace_id()`/`span_id()`, `status()`, `desligar()`. Providers no estado do módulo — os globais do OTel aceitam só a primeira configuração do processo, o que quebraria testes e hot-reload. |
| `core/logger.py` | `trace_id`/`span_id` do span ativo anexados à linha (texto ou JSON); nada inventado fora de span. |
| `integrations/api/server.py` | Span `http.request` + `od.http_request.seconds` + `od.http_requests` por chamada. |
| `memory/rag.py` | `RAGPipeline.consult` → span `rag.consult` + histograma `od.rag_retrieval.seconds`. |
| `runtime/launcher.py` | `telemetry.configurar()` no `main()` e check não-crítico `telemetria` (desligada = ok; SDK ausente = degraded). |
| `tests/test_telemetry.py` | +15 testes, incluindo exportador em memória e no-op sem SDK. |
| Commit / gate | `c65223e`; **4212 passed / 16 skipped / 0 falha** (189,29 s). |

**Desvios do plano original, com o motivo:**

| Plano | O que foi feito e por quê |
|---|---|
| `structlog` | Mantido o log NICKY (`core/logger.py`): já é JSON/texto estruturado e tem 4.200 testes em cima. Trocar a lib não daria observabilidade nova — a correlação foi feita no formato existente. |
| `opentelemetry-instrument` (auto) | Instrumentação manual nos 3 pontos que importam (HTTP, RAG, log). A auto-instrumentação de `requests`/`aiohttp`/`asyncio` pressupõe o stack async do F3, que foi descartado por medição. |
| `prometheus-client` multiprocess | Métricas via MeterProvider do próprio OTel; expor `/metrics` exigiria servidor separado ou promiscuidade na API. Fica junto com a decisão do coletor. |
| `opentelemetry-sdk` como dependência fixa | Import tardio + no-op: sem a dependência o core segue de pé, e o item é opcional em `requirements.txt`. |

**Falta (infra, não código):** OTel Collector configurado, dashboards
Tempo/Loki/Prometheus e os alertas de p95/error rate. Quando o coletor
existir, basta apontar `OD_OTEL_ENDPOINT` — nada de código muda.

**Métricas-chave (Prometheus):**
| Métrica | Tipo | Target |
|---------|------|--------|
| `orchestrator_cycle_duration_seconds` | Histogram | p95 < 2s |
| `rag_retrieval_latency_seconds` | Histogram | p95 < 500ms |
| `llm_generation_latency_seconds` | Histogram | p95 < 3s |
| `cache_hit_rate` | Gauge | > 30% |
| `active_sessions` | Gauge | — |
| `error_rate` | Counter | < 0.1% |

### F3 — Async I/O em Todo o Core

> **Auditoria de 2026-11-10 (antes de migrar):** o diagnóstico abaixo estava
> desatualizado. Medido no código e no serviço vivo:
>
> | Premissa | Realidade |
> |---|---|
> | `requests` bloqueante em `downloads.py` | Não existe: `downloads.py` usa `urllib` **dentro de um worker thread próprio** (fila + `Condition`); o loop nunca é tocado. |
> | `requests` bloqueante em `notifier.py` | Não existe: já usa `asyncio.to_thread` para `subprocess`. |
> | `requests` bloqueante em `auto_update.py` | Não existe: já é `asyncio`. `requests` segue no `requirements.txt` só para ferramentas locais. |
> | "bloquear o event loop" | Não há loop compartilhado: a API é `ThreadingHTTPServer` (thread por request) e cada handler faz seu `asyncio.run()`. I/O bloqueante atrasa **aquela** requisição, não o servidor. |
>
> Custo real medido: criar um loop novo por chamada = **~130 µs** (ruído frente
> a qualquer handler). O risco verdadeiro é **trabalho pesado dentro do
> handler** — e havia um: `/app/version` relia e re-hashava o APK de 72 MB a
> cada chamada. Linha de base (`tools/monitor/io_probe.py`, 8 threads):
> p50 **174,15 ms**, p95 183,19 ms, **20,0 req/s**; `/health` p50 7,75 ms.
> Depois do cache por (mtime, tamanho): p50 **0,81 ms**, p95 1,01 ms,
> **182,7 req/s** (215× e 9×).
>
> **Escopo revisado do F3:** em vez de trocar `requests`→`aiohttp` (não há o
> que trocar), caçar trabalho bloqueante/CPU no caminho de requisição com a
> sonda como régua, e só então decidir pooling/async onde houver ganho medido.
>
> **Fatia 2 (mesmo dia) — varredura dos suspeitos restantes:**
>
> | Alvo | Medido | Ação |
> |---|---|---|
> | `GET /site/` e `/site/logo.png` | p50 0,95 / 1,56 ms, mas **máx 1.031 ms** com 200 conexões | **Corrigido:** `request_queue_size` era o padrão do `socketserver` (**5**) — backlog de listen estourava e o kernel reenviava SYN. Subiu para 128: máx 1.031 → **20,16 ms**, vazão 186 → **995 req/s** (5,3×); com 400 conexões/32 threads, máx 35,93 ms e 1.127 req/s. |
> | `GET /health` (sem cache, TTL 8 s) | p50 **18,08 ms**, máx 46,44 ms para 26 checks | Sem ação — o cache de 8 s já protege os chips do herói e o limiter. |
> | `POST /auth/login` | **158,5 ms** por verificação (PBKDF2-SHA256, 260k iterações) | Sem ação — custo deliberado contra força-bruta, atrás do limiter de 30 req/min. Só trocar por Argon2id se um dia entrar dependência. |
>
> Nenhum dos três precisa de `async`: a API é thread-por-requisição e o custo
> real estava em configuração de socket e em trabalho de CPU no handler.

#### F3 — FECHAMENTO (2026-11-10)

**Status: encerrado.** O item foi executado como auditoria medida, não como
migração em massa, porque o diagnóstico original não sobreviveu à medição.
Entregas e seus números:

| # | Entrega | Antes → Depois (medido) | Commit |
|---|---|---|---|
| 1 | Cache de metadados do APK em `GET /app/version` (invalida por mtime+tamanho) | p50 **174,15 → 0,81 ms**; p95 183,19 → 1,01 ms; **20,0 → 182,7 req/s** (215× e 9×) | `8f6dae3` |
| 2 | `APIServer.request_queue_size` 5 → 128 (backlog de listen) | máx **1.031,64 → 20,16 ms**; **186,4 → 994,8 req/s** (5,3×); 400/32: 1.127 req/s | `4b39d65` |
| 3 | Sonda `io_probe` virou monitor periódico (timer 5 min) + check não-crítico `latencia` no `/health` | `/health` passou de 26 para **27 checks**, com p50/p95 ao vivo (`p50=8,03ms p95=44,58ms alvos=2 idade=134s`) | `0006eff` |
| 4 | Régua reutilizável `tools/monitor/io_probe.py` (série, concorrência, custo de `asyncio.run()`) | — | `8f6dae3`/`0006eff` |

**Descartes, com o número que os justificou:**

| Proposta original | Medição que a derrubou |
|---|---|
| `requests` → `aiohttp` em `auto_update`/`downloads`/`notifier` | Não há `requests` nesses módulos: `downloads` usa `urllib` em worker próprio, `notifier` já usa `asyncio.to_thread`, `auto_update` já é `asyncio`. |
| `sqlite3` → `aiosqlite` | SQLite é síncrono em thread de request/worker; não há loop compartilhado para bloquear. `aiosqlite` é só uma thread por baixo — custo sem ganho. |
| Loop compartilhado para a API | `asyncio.run()` novo custa **~130 µs**; tirar isso economizaria ruído e exigiria refatorar todos os handlers. |
| `subprocess.run` → `asyncio.subprocess` | Só rodam em contexto síncrono (timer/CLI) ou já em `to_thread`. |
| `/health` com TTL maior | Sem cache: **18,08 ms** para 26 checks; o TTL de 8 s já cobre os chips do painel. Ganho não paga a perda de frescor. |
| Afrouxar o login | **158,5 ms** de PBKDF2-SHA256 (260k iterações) é custo deliberado contra força-bruta, atrás do limiter de 30 req/min. |
| `sendfile`/async no `/site/*` | Vazão já em ~1.000 req/s após a fila de listen; o gargalo era o backlog, não o envio. |

**O que fica de herança:** a sonda como régua para qualquer mudança de
performance e o padrão "medir antes de migrar". Se um dia a API virar
ASGI/loop compartilhado (P5/React ou FastAPI), aí sim o pacote `async`
inteiro passa a fazer sentido — hoje não há item async pendente no core.

**Problemas originais (histórico):** `requests` bloqueante em `auto_update.py`, `downloads.py`, `integrations/notifier.py`; `subprocess.run` síncrono; `sqlite3` síncrono.

**Migração:**
```python
# ANTES (bloqueante)
import requests
resp = requests.post(url, json=data, timeout=10)

# DEPOIS (async)
import aiohttp
async with aiohttp.ClientSession() as session:
    async with session.post(url, json=data, timeout=aiohttp.ClientTimeout(total=10)) as resp:
        data = await resp.json()

# Subprocess → asyncio.subprocess
proc = await asyncio.create_subprocess_exec(
    "apt", "update", stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
)
stdout, stderr = await proc.communicate()

# SQLite → aiosqlite
import aiosqlite
async with aiosqlite.connect("data.db") as db:
    await db.execute("SELECT ...")
```

**Connection Pooling:**
```python
# aiohttp connector pool
connector = aiohttp.TCPConnector(limit=100, limit_per_host=20, ttl_dns_cache=300)
session = aiohttp.ClientSession(connector=connector)
```

### F4 — Memory Layer (Mem0/Zep)
**Arquitetura híbrida recomendada:**
```
┌─────────────────────────────────────────────────────────────┐
│                    MEMORY LAYER                              │
├─────────────────┬─────────────────────┬─────────────────────┤
│  CORE MEMORY    │  ARCHIVAL MEMORY    │  GRAPH MEMORY       │
│  (context window)│  (vector DB + TTL)  │  (temporal KG)      │
├─────────────────┼─────────────────────┼─────────────────────┤
│ - User profile  │ - Conversation      │ - Entities (pessoas,│
│ - Preferences   │   history (chunks)  │   lugares, projetos)│
│ - Active tasks  │ - Documents (RAG)   │ - Relations         │
│ - Session state │ - Tool outputs      │ - Temporal edges    │
└─────────────────┴─────────────────────┴─────────────────────┘
```

**Implementação prática (fase 1 — Zep-style simplificado):**
```python
# core/memory_layer.py
from dataclasses import dataclass
from datetime import datetime
from typing import Optional
import json

@dataclass
class MemoryNode:
    id: str
    type: str  # "entity" | "event" | "fact" | "preference"
    content: str
    metadata: dict
    created_at: datetime
    updated_at: datetime
    expires_at: Optional[datetime] = None

@dataclass
class MemoryEdge:
    source: str
    target: str
    relation: str  # "mentioned_in", "related_to", "prefers", "owns"
    weight: float = 1.0
    created_at: datetime = field(default_factory=datetime.now)

class MemoryGraph:
    def __init__(self, persist_path: Path):
        self.nodes: dict[str, MemoryNode] = {}
        self.edges: list[MemoryEdge] = []
        self.persist_path = persist_path
        self._load()

    def add_fact(self, user_id: str, fact: str, entities: list[str]) -> MemoryNode:
        # Extrai entidades com LLM leve (spaCy/GLiNER) ou regex
        # Cria nó + edges para entidades existentes
        pass

    def search(self, query: str, user_id: str, k: int = 10) -> list[MemoryNode]:
        # Hybrid: vector similarity (embeddings) + graph traversal
        # Filtra por user_id + TTL
        pass

    def consolidate(self) -> None:
        # Roda periodicamente: merge duplicatas, prune expirados, sumariza clusters
        pass
```

**Benchmarks alvo (LOCOMO/LongMemEval):**
| Métrica | Atual | Alvo (Zep/Mem0) |
|---------|-------|-----------------|
| Single-hop accuracy | ~60% | > 90% |
| Multi-hop accuracy | ~30% | > 70% |
| Temporal reasoning | ~20% | > 80% |
| Retrieval latency (p95) | ~2s | < 160ms |
| Context tokens/query | ~10k | < 5k |

#### F4 — FASE 1 ENTREGUE (2026-11-10)

**Status: fase 1 entregue.** O que faltava não era “mais histórico” (o
`memory/history.py` já guarda 20 mensagens por perfil), e sim **memória entre
sessões/perfis**: hoje, ao trocar de perfil ou passar de 20 mensagens, o
usuário volta a ser um desconhecido. A fase 1 resolve isso com um grafo
temporal barato e determinístico.

| Peça | O que entrou |
|---|---|
| `core/memory_layer.py` | `MemoryNode`/`MemoryEdge`/`MemoryGraph` em SQLite (`data/memory.db`, WAL). Fatos substituídos **não são apagados**: nasce a aresta `substitui` (novo → antigo) e o antigo sai das buscas, mas continua no histórico auditável. |
| Extração | 13 padrões PT-BR por regex (nome, cidade, aniversário, e-mail, telefone, trabalho, estudo, projeto, preferência, gosto, não gosto, “lembre que ...”, posse concreta). Sem LLM, sem embedding: 58–341 µs por mensagem. |
| Escopo | Todo nó tem `user_id` e **toda** leitura filtra por ele — memória de um usuário não aparece para outro, nem por busca vazia. |
| Actions | `salvar_fato` e `buscar_memoria` no catálogo (categoria `memoria`, 116 → **118** actions), liberadas para o papel `user` porque só tocam o próprio grafo. |
| Captura automática | `Orchestrator._post_process` → `_memorizar`: grava o que o usuário disse, sem ele pedir. Melhor esforço (falha nunca quebra a resposta) e desligável com `OD_MEMORY_AUTO=0`. |
| Testes | `tests/test_memory_layer.py` **+47** (extração, idempotência, substituição, histórico, isolamento por usuário, persistência, arquivo corrompido, teto de 500 fatos, busca, actions, orquestrador). |
| Custo medido | Extração p50 **114 µs** (34 chars) / 341 µs (131 chars); gravação idempotente **0,026 ms**; fato novo com aresta **0,76 ms**; busca **3,4 ms** com 200 fatos. Irrelevante ao lado de ~3 s do LLM. |

**Decisões e descartes da fase 1:**

| Alternativa | Por que não |
|---|---|
| Extração por LLM | Cada mensagem viraria uma chamada extra; regex cobre o que o dono realmente diz e é testável sem rede. LLM entra na fase 2 só para o que sobrar. |
| Embeddings/`sentence-transformers` | Dependência pesada e sem baseline de recall medido; a busca por termos + entidade já resolve “onde eu moro”. Fase 2. |
| Apagar fato antigo | Perde auditoria e a resposta “quando eu mudei de cidade?”. A aresta `substitui` dá as duas coisas. |
| Guardar memória no histórico de chat | É exatamente o que não escala (20 mensagens, por perfil). Grafo separado, escopo por usuário. |
| `aiosqlite` | F3 já mostrou que thread-por-requisição não ganha com async; SQLite com lock é o padrão do projeto. |

#### F4 — FASE 2 (injeção no prompt) ENTREGUE (2026-11-10)

**Status: injeção entregue e medida; embeddings e consolidação continuam na
fase 3.**

Até aqui a memória só era alcançável por action — o LLM não a via. Agora
`Orchestrator._build_prompt` chama `_bloco_memoria(user_id, text)`: busca os
fatos do usuário que casam com a mensagem (até `memoria_max_fatos=5`,
cortados em `memoria_max_chars=600`) e injeta um bloco **depois** do
system/data-hora e do bloco RAG — o prefixo cacheado do llama-server
sobrevive melhor, e o que o usuário contou sobre si é mais estável que o
texto recuperado.

**Ganho medido (10 fatos × 10 perguntas, `RecordingProvider`, sem LLM real):**

| Métrica | Sem injeção | Com injeção |
|---|---|---|
| Recall@5 do fato certo no prompt | **0/10 (0%)** | **9/10 (90%)** |
| Tamanho médio do prompt | 3.332 chars | 3.451 chars (**+3,6%**) |
| Custo da recuperação | — | p50 **0,205 ms** |

O único furo é `"tenho algum animal?"` → fato `"tem um cachorro chamado
Rex"`: igualdade semântica (animal ≈ cachorro) exige embedding, que é a
fase 3. Nada disso foi escondido no teste — `test_recall_do_bloco_injetado`
mede os 10 casos e exige ≥ 9, com o furo documentado no docstring.

**Salvaguardas:** desligável por `memoria_no_prompt=False`; usuário vazio ou
sem memória não recebe bloco (prompt idêntico ao da fase 1); erro de leitura
devolve bloco vazio e loga — memória nunca derruba o chat. A busca ganhou
radical leve PT-BR (`moro`/`mora`/`morar` → `mor`), senão "onde eu moro?"
não achava "mora em Curitiba".

#### F4 — FASE 3 (consolidação semanal + efêmero) ENTREGUE (2026-11-10)

**Status: consolidação entregue.** A memória agora tem prazo e faxina — sem
isso o grafo só crescia e "hoje estou cansado" ficaria verdadeiro para
sempre.

| Peça | O que entrou |
|---|---|
| **Efêmero** | Fato extraído com marcador de tempo relativo ("hoje", "amanhã", "no momento", "daqui a") nasce com `expira_em = agora + OD_MEMORY_EFEMERO_DIAS` (padrão **7**) e sai da busca ao vencer — a linha **continua no banco** para auditoria. |
| **`MemoryGraph.consolidar()`** | Duas operações idempotentes: (1) **dedupe** por conteúdo normalizado — fatos ativos com os mesmos tokens viram um só, o mais recente fica e os outros ganham aresta `substitui` (pega duplicado de caminhos diferentes: action com entidade fixa vs captura automática); (2) **expiração** dos efêmeros vencidos. Roda por usuário ou para todos. |
| **Leitura** | `ativos`, `buscar`, `stats` e o bloco do prompt ignoram fato vencido, então a expiração vale na hora, sem job de limpeza. |
| **`tools/monitor/memory_consolidate.py`** | CLI (`--user`, `--dry-run`, `--json`) que imprime antes/depois e é o que o timer executa. |
| **`systemd/od-memory-consolidate.{service,timer}`** | Oneshot semanal: `OnCalendar=Sun 04:20`, `Persistent=true` (roda na próxima subida se a máquina estava desligada). Instalado e habilitado em `~/.config/systemd/user/`. |
| **Testes** | `tests/test_memory_layer.py` **+11** (marcador efêmero, expiração saindo da busca sem apagar, fato expirado não bloqueia repetição, TTL por env, dedupe por entidades diferentes, idempotência, isolamento entre usuários, contagem de expirados, stats, CLI). |

**Decisão que mudou no meio do caminho:** o dedupe começou por
(user, tipo, entidade) — e isso nunca dispararia, porque `adicionar_fato` já
substitui fato novo da mesma entidade. Foi refeito para **conteúdo
normalizado**, que é exatamente o duplicado que dois caminhos diferentes
geram. Fica registrado porque o primeiro desenho teria virado código morto.

#### F4 — FASE 4 (busca semântica sob demanda) ENTREGUE (2026-11-10)

**Status: o furo de sinonímia fechou.** A busca por termos acertava 9/10; o
caso que sobrava ("tenho algum animal?" → "tem um cachorro chamado Rex")
precisa de vetor, não de regex.

| Peça | O que entrou |
|---|---|
| **`core/memory_embeddings.py`** | Provider opcional via `urllib` (sem SDK): Gemini `gemini-embedding-001` a 768 dims. `OD_MEMORY_EMBEDDING=auto` liga se houver `GEMINI_API_KEY`; `off` desliga; `gemini` força. Qualquer falha (sem chave, sem rede, 429, timeout de 3 s) devolve `None` e a busca lexical segue sozinha. |
| **Fallback, não substituto** | `buscar()` só chama embedding quando **nenhum** fato casa por termos. Acerto lexical continua em **0,26 ms**; só o caso sem match paga a API. `semantica=False` desliga por chamada. |
| **Cache de vetores** | Tabela `memory_vectors` no mesmo `memory.db`, com o nome do modelo na chave — trocar de modelo re-embeda em vez de misturar espaços vetoriais. Fatos são embedados em lote (1 chamada) na primeira busca sem match. |
| **Regra de aceitação** | Cosseno do Gemini já fica ~0,75 até em par sem relação, então limiar absoluto não decide: exige piso **0,78** (`OD_MEMORY_SEMANTICA_MIN`) **e** margem de **0,05** sobre a mediana dos fatos (`OD_MEMORY_SEMANTICA_MARGEM`). |
| **Cache de resultados (fase 4b)** | O resultado do fallback — inclusive o vazio — fica em cache pela consulta normalizada (caixa, acento e pontuação fora), TTL de 5 min (`OD_MEMORY_SEMANTICA_CACHE_S`, `0` desliga) e teto de 256 entradas. L1 em memória (LRU) e **L2 em SQLite** (`memory_semantic_cache`), sobrevivendo a restart. A chave (hash SHA-256 de consulta + modelo + assinatura `id`+`updated_at` dos fatos ativos) faz fato novo, substituído ou expirado invalidar sozinho; limpeza oportunista remove vencidos e excedentes. Falha do provider não cacheia o vazio. |
| **Testes** | `tests/test_memory_embeddings.py` **+28** (provider liga/desliga, falha de rede, texto vazio, cosseno, sinônimo entra, assunto aleatório rejeitado, hit lexical não paga embedding, cache de vetores, <3 fatos não chama API, isolamento, falha não quebra busca; cache de resultado: repetição, normalização, vazio, fato novo, fato substituído, desligável, TTL; persistência: sobrevive a restart, TTL em disco, invalidação por fato novo pós-restart, desligado não grava). `conftest` força `OD_MEMORY_EMBEDDING=off`: a suíte nunca fala com a rede. |

**Medido (provider real, 10 fatos × 10 perguntas + 10 perguntas fora):**
recall@5 **9/10 → 10/10**, falsos positivos **0/10**, margem in-domain
0,063–0,159 contra 0,010–0,041 fora de assunto (por isso 0,05). Custo: miss
semântico **431 ms p50** (embedding da consulta), primeira busca com vetores
frios de 10 fatos **1,27 s**, cache quente sem custo de fatos.

**Custo depois do cache de resultados (fase 4b, medido com o provider real):**
consulta repetida **439,8 ms → 0,67 ms**, variante de caixa/pontuação **0,70 ms**,
consulta fora de assunto repetida **0,33 ms** no embedder instrumentado.
Com a persistência: nova instância no mesmo banco (equivalente a restart)
responde em **1,19 ms** contra **1.326 ms** fria. O primeiro acerto semântico
continua pagando a consulta (~0,4 s); o cache só remove a repetição. Em
produção, consulta inédita no fio da conversa segue nesse custo — o que muda é
a segunda pergunta igual, inclusive depois de reiniciar o `od-core`.

**Trade-off declarado:** mensagem que não casa com nenhuma memória paga ~0,4 s
na **primeira** consulta daquele texto (dentro de 5 min); repetição custa
~1 ms. Quem não quiser nada disso, `OD_MEMORY_EMBEDDING=off` (ou
`semantica=False`) volta ao lexical puro sem tocar em nenhum outro caminho.

### R2 — Circuit Breaker (detalhe)

**Status: entregue** (commit `7d8b958`; `tests/test_resilience.py` +16; gate
**4226 passed / 16 skipped / 0 falha**).

O cenário: provider de LLM fora do ar fazia cada mensagem gastar o timeout
inteiro nele antes de cair para o próximo da cadeia.

| Peça | O que entrou |
|---|---|
| `core/resilience.py` | `CircuitBreaker` thread-safe (fechado → aberto → meia-aberto) com relógio injetável, `permitir()`/`registrar_sucesso()`/`registrar_falha()`/`executar()`/`status()`; registro global por nome e desligável por `OD_CIRCUIT_BREAKER=0`. |
| `core/llm.py` | Um disjuntor por provider (`llm:<nome>`): com o circuito aberto, `generate`/`generate_stream` recusam **sem tocar a rede** e `is_available()` não sonda. A recusa é `LLMError`, que a cadeia de fallback já conhece. |
| Parâmetros | `OD_CIRCUIT_FAILURES` (padrão 5) e `OD_CIRCUIT_RECOVERY_S` (padrão 30 s); passada a janela, uma tentativa libera (meia-aberta): sucesso fecha, falha reabre. |

**Descartes:**

| Plano | Motivo |
|---|---|
| `pybreaker` | A regra é 80 linhas de stdlib e precisa de relógio injetável para testar sem `sleep`; dependência não pagaria. |
| Bulkhead (limite de concorrência por recurso) | A API é thread-por-requisição com fila de listen de 128 e o limiter de 30 req/min já contém a entrada. Não há pool saturado medido para isolar. |
| Retry próprio dentro do breaker | Já existe cadeia de fallback no Orchestrator; dois mecanismos de retry multiplicariam tentativas. |
| Estado do disjuntor no Redis | Um processo só; estado local é coerente e não adiciona rede ao caminho de falha. Se I1/R1 trouxer Redis e mais workers, aí sim. |

**O que fica:** o circuito é por nome de provider e o registro é global —
openar um provider novo não exige tocar no `llm.py`. Ganho visível: no
circuito aberto, a resposta de fallback sai em milissegundos em vez de
esperar o timeout.

---

## 4. IMPLEMENTAÇÃO INCREMENTAL (ROADMAP 12 SEMANAS)

### Fila de prioridades combinada com o dono (26/11) — do primeiro ao último

Ordem de execução acordada: primeiro o que evita falha silenciosa ou some do
radar, depois o que precisa de execução real, por fim o que depende de decisão
do dono. Marcar aqui a medida que cada item fecha.

| # | Item | Estado |
|---|------|--------|
| 1 | Aviso de ciclo que morre antes do fim (`OnFailure`) | ✅ 26/11 02:2x |
| 2 | Verificador de units repo × systemd no `/health` | ✅ 26/11 02:3x |
| 3 | Relatório de simulação completa do ciclo (`--relatorio`) | ✅ 26/11 02:4x |
| 4 | Guarda de offsite junto do verificador semanal | ✅ 26/11 03:3x |
| 5 | Comparador de modelos lado a lado (P1 nº 8) | ✅ 26/11 08:5x — `/admin/comparador/*` + seção no painel; provado ao vivo em 3 modelos (0,56 s / 2,63 s / 18,6 s, parede = o mais lento) |
| 6 | NV: referência de DAG/scheduler + `SECURITY_LAYER_ARCHITECTURE.md` | ✅ 26/11 — `docs/NV_DAG_SCHEDULER_REFERENCE.md` (13/11) + `docs/SECURITY_LAYER_ARCHITECTURE.md` novo, com o mapeamento de cada camada no OD |
| 7 | Projeti: `google-services.json`, APK de 51 MB × backups, leitura do Orion | ✅ 26/11 — originais já fora do servidor (zip na HD); leitura do Orion documentada em `docs/PROJETI_REFERENCIA.md`; trilha de backups do APK medida, 1.47.0 arquivado e passo de `aapt` no checklist |
| 8 | Mapas offline (próximo do inventário) | ✅ 26/11 — 8 faixas de glifos não-latinos embutidas (+648 KB, 11 testes); CJK/hangul e z15 medidos e fechados por falta de demanda (`docs/MAPAS_OFFLINE.md`) |
| 9 | Modo colapso declarado | ✅ 21/11 (entregue) e **provado ao vivo 26/11**: ligar → groq/gemini bloqueados, resposta local com prefixo "⚡ modo colapso", `/health` degraded; desligar → up. 17 testes |
| 10 | Espelho com restauração real (precisa execução e prova) | ✅ 26/11 — venv limpo com os wheels do espelho (60 pacotes, 18 s, `PIP_NO_INDEX=1`) + **gate completo 5807/17/2 (as 2 falhas pré-existentes) em 249 s**; `postgres:16-alpine` carregado do tar e bootado com `--network none` (só `lo`), `pg_isready` + `select` OK; MANIFEST **134/134**. Achado corrigido: `requirements-dev.txt` não estava no espelho — copiado e registrado |
| 11 | Janela de aplicação do SO com prova de retorno | ✅ 26/11 02:36 — 67 pacotes + 51 firmwares aplicados 02:13, reboot feito 02:36, `od-pos-reboot` avisou no Telegram, kernel 6.8.0-151, `reboot pendente: não` |

**Fora da fila (decisão do dono):** quarentena do acervo (38 arquivos), app
por papel, energia/religar, backup fora da máquina, reteste de IA local,
ferramentas Windows no desktop, foto da peça → Homebox, ouvir a música, token
da Meta. **Infra externa:** OTel Collector/Grafana e alertas; connection pools
(sem demanda medida — fechar = decidir descartar).


### Semana 1-2: Fundação Observabilidade — **F2 ENTREGUE em 10/11**
- [x] F2: OTel SDK + spans + métricas + log correlacionado + check no `/health`
- [x] F2: `BatchSpanProcessor` com exportador OTLP/HTTP ou console (em `core/telemetry.py`)
- [x] OTel Collector config + Dashboards Grafana (Tempo/Loki/Prometheus) — **ENTREGUE E IMPLANTADO em 01/12**: 6 serviços de pé, collector em host net recebendo OTLP, traces reais no Tempo, logs `unit=od-core.service` no Loki, dashboard `od-visao-geral` provisionado. 23 testes em `tests/test_observabilidade.py`
- [x] Alertas: p95 latency, error rate, cache hit rate, disk/memory — **ENTREGUE em 01/12**: 6 regras `health=ok`, contact point Telegram válido, p95 real 23 ms, `system_*` via hostmetrics; 8 defeitos medidos corrigidos no caminho (ver CHANGELOG)

### Semana 3-4: Async I/O + Connection Pooling — **F3 ENCERRADO em 10/11**
- [x] F3: `requests` → `aiohttp` — **não aplicável**: não há `requests` nesses
      módulos (ver §3); substituído por auditoria medida
- [x] F3: `sqlite3` → `aiosqlite`, `subprocess` → `asyncio.subprocess` — **descartado**
      com medição (thread-por-requisição; `to_thread` onde já é async)
- [x] F3: ganhos reais encontrados e medidos: cache do APK em `/app/version`
      (215× no p50) e `request_queue_size` 5→128 (máx 1,03 s → 20 ms)
- [x] F3: monitor contínuo de p50/p95 (timer 5 min + check `latencia` no `/health`)
- [x] Connection pools globais (HTTP, DB, Redis) — **FECHADO 08/12 por
      medição.** (a) **DB: o pool já existe e está em uso** —
      `storage/database.py` tem `ConnectionPool` (SQLite) e
      `PostgresConnectionPool`, montado no launcher com `pool_size=5` e
      auto-cura desde 01/10; o boot loga `backend=postgres`. (b) **HTTP: não
      há cliente de alto volume** — 0 chamadas `requests.*` em produção (tudo
      em stdlib `urllib`), 6 respostas de LLM e 11 mensagens nas últimas 24 h;
      handshake TLS medido em **60–90 ms** (groq) e **130–210 ms** (Google) →
      keep-alive economizaria **< 2 s/dia**. O Telegram paga **0,6–1,8 s** por
      conexão nova, mas o aviso sai em thread fora do caminho da resposta.
      (c) **Redis: não existe** e o I1 foi encerrado desligado (08/12), então
      não há o que agrupar. **Critério de reabertura:** cliente HTTP com mais
      de ~100 chamadas/min, Redis em uso, ou o aviso do Telegram passar a
      atrasar algo que o dono percebe.

### Semana 5-6: Memory Layer (Fase 1) — **F4 FASE 1 ENTREGUE em 10/11**
- [x] F4: `core/memory_layer.py` com MemoryGraph em SQLite — **sem embeddings**
      na fase 1 (extração determinística + busca por termos)
- [x] F4: integração no Orchestrator (`salvar_fato`/`buscar_memoria` no catálogo
      + captura automática no `_post_process`)
- [x] F4 fase 2: injeção do bloco de memória no prompt — recall@5 de 0% para
      **90%**, +3,6% de prompt, 0,2 ms de recuperação
- [x] F4 fase 3: consolidação semanal (dedupe + expiração de efêmero) no
      timer `od-memory-consolidate`
- [x] F4 fase 4: busca semântica sob demanda (`core/memory_embeddings.py`,
      Gemini 768 dims, cache em SQLite) — recall@5 9/10 → **10/10**, 0 falsos
      positivos, +0,4 s só no caso sem match lexical
- [x] F4 fase 4b: cache do resultado semântico por consulta normalizada —
      repetição cai de ~440 ms para **0,7 ms**; invalidado por mudança nos fatos
- [x] F4 fase 4b (L2): cache persistido em `memory_semantic_cache` —
      repetição após restart do `od-core` em **1,2 ms** (antes: ~1,3 s fria)

### Semana 7-8: Orquestrador como Grafo
- [x] F1 fase 1: `OrchestratorState` (TypedDict + reducers) e motor de grafo
      próprio em `core/orchestrator_graph.py` (sem `langgraph` instalado)
- [x] F1 fase 1: nós atômicos (classify, select, execute, generate, human) com
      fan-out paralelo e teto `max_paralelo`
- [x] F1 fase 1: `SqliteSaver` (`od_graph_checkpoints`, checkpoint por
      superstep) + `astream()` com `resume`, `recursion_limit` e pausa humana
- [x] F1 fase 2: fatia 4.5–6.7 do `process()` (RAG, prompt, LLM, anti-recusa,
      anti-falso-sucesso) roda no grafo com `{"recursion_limit": 50}` atrás de
      `OD_ORCHESTRATOR_GRAPH=1`; falha do grafo cai no caminho direto
- [x] F1 fase 3: pipeline completo no grafo — etapas 1–4 (rate limit,
      datetime, quick, infra, intenções, cache) como nós terminais e etapa 8
      (cache + histórico) como nó final, comuns ao caminho direto
- [x] F1 fase 4: `thread_id` determinístico por sessão+mensagem (hash de
      texto/perfil/papel), `concluido` no checkpoint e retomada automática do
      turno interrompido após restart — sem repetir o LLM

#### Caixa de entrada `analise/` — análise completa de 08/12 (regra 22)
> 18 arquivos, 447 MB, o mais antigo de 23/04. A análise inteira está em
> `iniciar/2026-12-08_analise_caixa_entrada.md`. **Nada foi movido nem apagado**
> (regra 7: o destino do que é do dono só com a palavra dele).

- [x] **`analise/portas.txt` → `docs/PORTAS.md`** — **FEITO 08/12.** Era a
      **única** informação da caixa sem cópia no repo: das 32 portas citadas,
      **31 não estavam** no `CONTINUIDADE`. Documento criado com a data da
      medição (29/10), o que é LAN/local/tailnet e os dois pontos em aberto
      (go2rtc `18555` sem senha em todas as interfaces; `20220`/`8091`/`8445`
      em `0.0.0.0`).
- [x] **Regerar o inventário de portas medido** — **FEITO 08/12 10h24** (autor:
      Freebuff/Buffy; pedido do dono: *"12"*, na lista ordenada por antiguidade).
      `ss -tlnpH` (root), `ss -ulnp`, `docker ps`, `docker port`, `ufw status`
      e `nft list ruleset`. **267 sockets TCP** (eram 255), 200 deles a faixa
      `8600-8699` do AzuraCast. Novidades: **`3000` Grafana**, **`3100` Loki**,
      **`3200` Tempo**, **`9090` Prometheus (em `*`, sem autenticação)**, mais
      `14318`/`4317`/`4318`/`8888` da observabilidade. Saíram: **`49374`**
      (`opencode serve` não roda mais) e os efêmeros `37603`/`41377` do HA
      (hoje `43139`/`34731`). **O IP da máquina trocou de papel:** `.250` é
      hoje o Wi-Fi de reserva e o principal é **`.205`** (cabo) — é nele que o
      `tools-compose.yaml` publica as 9 ferramentas desde 21/10.
      **Correção da leitura de 29/10:** com o `ufw` em *deny incoming* e só
      `22`/`8000`/`8123` liberados, o que chega da LAN é o que o Docker publica
      (fura o filtro pela cadeia `DOCKER`/`FORWARD`); **`18555` (go2rtc) e
      `8001` (WebSocket) estão barrados** apesar de escutarem em `0.0.0.0` — o
      go2rtc segue sem senha, mas não está exposto hoje. Nada foi aberto,
      fechado ou reiniciado; o retrato de 29/10 ficou intacto e a medição nova
      foi **acrescentada** ao fim de `docs/PORTAS.md`.
- [x] **Chaves de API em claro em `analise/` (segurança)** — `new 1.txt`,
      `nvidia.txt` e `OpenClaude-Portable.txt` têm chaves **OpenRouter**
      (`sk-or-v1-…`) e **NVIDIA NIM** (`nvapi-…`) em texto puro, repetidas; o
      `.env` **não tem** nenhuma das duas (`grep -c` = 0). A pasta é
      **gitignored** e nunca foi commitada (0 arquivos versionados), então não
      houve vazamento em histórico — mas ficaram meses no disco solto. Decisão
      do dono: mover para `.env` (e/ou cofre), **rotacionar** nas duas
      consoles e apagar os `.txt`.
      **FEITO 10/12:** chaves recuperadas do snapshot `od-2026-12-10_0354` e gravadas no cofre (`CHAVE_NVIDIA_ANALISE_1/2` + `CHAVE_OPENROUTER_ANALISE_1`); os3 `.txt` apagados. **Rotacao ADIADA por decisao do dono em 10/12** (*"pode manter por agora, rotaciono se achar necessário"*).
- [x] **Documentos sigilosos fora do projeto** — `LAUDO IC JULIANA F DOS
      STOS.pdf` (laudo pericial IC/PC 45.234/2026) e `USL5JGT652G.pdf`
      (comprovante de rendimentos/IRRF da PMESP) não são insumo do sistema.
      Sugestão: `~/Arquivos/Documentos/`; nunca em `site/`, docs ou Git.
      **FEITO 10/12:** laudo + `converted.docx` (as4 páginas escaneadas do MESMO laudo) + comprovante IRRF compactados em `~/pendentes_para_hd/documentos_PM_analise_2026-12-10.zip` — destino final: pasta PM no HD externo (fora do projeto, nunca em `site/`, docs ou Git).
- [x] **Binários Windows (458 MB)** — Bambu Studio 429 MB (slicer da A1),
      instalador ADB, platform-tools, UAD (exe + fonte), XiaomiADB e
      OpenClaude Portable. O servidor é Linux e não tem `adb`/`fastboot`.
      Sugestão: `~/Arquivos/Tools/` ou descartar (downloads públicos).
      **FEITO 10/12:** apagados (Bambu Studio410 MB + ADB installer + platform-tools + UAD exe/fonte + XiaomiADB) — ~435 MB liberados; são downloads públicos.
- [x] **Pacote “Nicky Virthy” (8,8 MB)** — 15 `.docx` que **duplicam** os docs
      versionados, mais material de marca real (manual de identidade, templates,
      2 PNGs de 17/05). Sugestão: extrair só a marca para `docs/marca/` ou
      `site/` e descartar os `.docx`.
      **FEITO 10/12:** os6 itens únicos extraídos para `docs/marca/` (manual de identidade, templates oficiais, pacote de marca,2 PNGs e o PDF) + cópia compactada para o Backup Externo; zip original apagado.
- [x] **Sobras** — `converted.docx` (docx **vazio**, 1,4 MB),
      `Sem Parar.txt` (dicas de `screen`) e `Novo(a) Documento de Texto.txt`
      (recado de 17/10, v1.35.0 — hoje 1.48.1). Lixo, salvo o último como
      histórico.
      **FEITO 10/12:** `portas.txt` (origem do `docs/PORTAS.md`), `Novo(a) Documento de Texto.txt`, `Sem Parar.txt` e `OpenClaude-Portable-main.zip` em `~/pendentes_para_hd/sobras_analise_2026-12-10.zip`; `converted.docx` foi para o zip do PM. **Pasta `analise/` zerada** (18 arquivos /447 MB).
- [x] **Fan art Game of Thrones** (`WhatsApp Image …jpeg`) — arte-final boa,
      mas com **marca e personagens de terceiros**: fica como referência, não
      vai para `site/`.

      **FEITO 10/12:** movida para `/home/alex/Midia/3D/Laser/Projeti Artes/Game of Thrones/` (HD Midia montado) — não vai para `site/`, como previsto.
#### Backlog de sugestões de acompanhamento
> As 3 sugestões mostradas ao fim de cada turno são efêmeras: só a clicada vira
> **27/12/2026 — achado da sessão (regra 25, nasceu e fechou no mesmo turno):**
> - [x] **Token aleatório do pg_dump 16.10+ derrubava o dedupe do backup
>       diário** — `\restrict`/`\unrestrict` com token aleatório por execução
>       mudavam o sha256 do dump todo dia → backup diário sempre gravava
>       (~19 MB/dia; 80 → 157 MB em 4 dias). **Resolvido 27/12 (108ª):**
>       `_SemRestrict` em `runtime/pg_dump_diario.py` retira os meta-comandos
>       antes do gzip; prova real: 2 dumps seguidos com sha256 idêntico
>       `bb70c419e7850d46`; 99 passed. (Pendência nº 27/12 em `docs/CHANGELOG.md`.)
> pedido, as outras desaparecem do cliente. A partir de 10/11/2026, toda
> sugestão não escolhida é anotada aqui para não perder a melhoria.
>
> **31/12/2026 — dono (anotado para depois, regra 27):**
> - [ ] **Unir as partes em arquivo único** — obras divididas em `pt1..ptN`
>       (61 grupos, 251 arquivos: 38 em Documentarios, 21 em Filmes, 2 em
>       Nicoly) viram um só arquivo por obra depois que a migração
>       Temp→Mídia terminar; método previsto: `ffmpeg concat -c copy` (sem
>       perda), ordem numérica e duração conferida = soma das partes.
> - [ ] **Idioma da interface do Jellyfin** — dono notou pt-PT em vez de
>       pt-BR ("resolvo depois", 31/12) — não mexido.
>
> **Verificação nº 16 (pendência de 13/12, fechada 14/12):** não existe
> pipeline de código (`core/suggestions.py` nem similar — grep no repo);
> esta seção **é** o mecanismo (regra 21 do `iniciar/RULES.md`), versionada
> pelo git e apresentada a ele na leitura do TODO. Fila = a ordem da lista.
> **Em 19/12: 8 itens abertos** (eram 11 quando o contador foi escrito — o
> `ntfy` saiu em 19/12, os outros já estavam fechados por entrega; +1 em
> 19/12 11h: fonte do Pi).

- [ ] **Botão "Publicar plugin" na página `/marketplace`** — hoje publicar só
      dá por `POST /admin/marketplace/publicar` (manifest + assinatura Ed25519);
      o dono pediu só o exemplo (29/12). Resolve publicar pela tela, sem curl.
- [ ] **Fixar a chave pública Ed25519 do dono (allowlist de chaves)** — a
      assinatura hoje garante integridade, não autoria: a chave pública viaja
      no próprio item do catálogo, então qualquer par serve; o que barra
      terceiro é o gate de admin. Fixar a chave do dono faz a assinatura provar
      autoria também.
- [ ] **Botão "Testar" na página do plugin instalado (`POST /executa`)** —
      mostra o resultado da action na própria tela do Marketplace, sem precisar
      de rota/curl; o dono vê o efeito do exemplo sem sair da página.
- [ ] **Item "Documentos MD" no menu lateral (`site/admin.js`)** apontando para
      `/legado/docs` — hoje o visualizador só é alcançado pelo link dentro da
      página Legado; entra no menu só com aprovação do dono (ordem/cores do menu
      têm trava em teste).
- [ ] **Busca/filtro dentro do visualizador de MD** — `/legado/docs` só lista
      por pasta; buscar por palavra nos documentos (ou saltar por título) fica
      para depois; o renderer já gera `id` nos títulos.
- [ ] **Ler os .md externos de `/home/alex/Legado` pelo visualizador** — ficaram
      de fora de propósito (fora do repo e com tokens em texto puro nos docs
      antigos, aviso §5 do Legado); exigiria allowlist própria e revisão de
      segredos antes.
- [x] **Canal local de avisos (`ntfy`) como sink do notifier** — resolve o
      buraco do item 1 da lista de pendências: hoje o Telegram é o **único**
      canal e ele morre junto com a internet. **Prós:** entrega no celular
      dentro da LAN mesmo com a internet fora; o encaixe já existe (o
      `ProactiveNotifier` aceita N sinks, `integrations/notifier.py:1149`);
      imagem leve e custo zero; cobre aparelho da casa sem Tailscale.
      **Contras:** mais **um** container para manter (hoje são 18 rodando); sem
      auth, qualquer aparelho da LAN lê o tópico — precisa tópico secreto ou
      token (**resolvido 08/12: auth `deny-all` + token do `od-core`**);
      **não substitui o Telegram** (só vale dentro de casa); exige
      instalar o app ntfy no celular (ação do dono); se o servidor cair, o canal
      cai junto — isso é o canal local, **não** o "segundo nó".
      **FEITO 08/12 — marcado só em 19/12 (a marcação tinha ficado para
      trás):** `integrations/ntfy.py` (`publicar` + `montar_ntfy`), sink
      ligado no `runtime/launcher.py` (Telegram + ntfy + push nos mesmos
      alertas), container **`od-ntfy`** em `127.0.0.1:2586` + `192.168.0.205:2586`
      (`docker/ntfy-server.yml`, `auth-default-access: deny-all` + token
      `od-core` no `OD_NTFY_TOKEN`), `tests/test_ntfy.py` 14 passed —
      `docs/PENDENCIAS.md` nº 1 já registra a entrega. **Resta só a ação do
      dono:** instalar o app ntfy no celular dele.
- [ ] **PWA offline do site para uso na LAN** — abrir painel/inventário sem
      internet. **Prós:** service worker + cache resolvem assets; nenhuma
      dependência nova; útil quando o OD local está no ar e a internet não.
      **Contras (medidos na especificação):** service worker **só existe em
      contexto seguro** — em `http://192.168.0.205` o `navigator.serviceWorker`
      é **undefined** (HTTPS, `localhost` e `127.0.0.0/8` são as exceções);
      então na LAN por HTTP **não registra**, e exigiria Tailscale com HTTPS ou
      `mkcert` com a CA instalada no celular; dados dinâmicos (API) precisariam
      de cache com risco de mostrar dado velho; e há manutenção de versão do
      cache.
- [ ] **Separar as pendências por quem decide** — mostrar o que trava em
      decisão do dono × o que é trabalho da máquina. **Prós:** acelera a escolha
      do próximo item e deixa explícito onde eu não ando sozinho. **Contras:**
      não resolve pendência nenhuma por si; o `docs/PENDENCIAS.md` já tem a
      coluna "Tipo" (software / medição / decisão / credencial / segurança) —
      vira duplicação; o tempo gasto é de documentação, não de entrega.

- [ ] **Estacionar mais serviços quando o dono dispensar (pergunta dele
      11/12: "não deveriam estar adormecidos?")** — o mecanismo de 24 h já
      cobre `it-tools,cyberchef,flatnotes,stirling-pdf` (a partir de 11/12 ele
      **funciona de verdade** — 2 defeitos corrigidos). **Prós:** candidatos
      óbvios com sinal medido: `calibre-web` (166 MiB), `kiwix` (12 MiB),
      `filebrowser` (17 MiB) — uso esporádico dele; a pilha de observabilidade
      (`tempo+loki+grafana+otel+prometheus+promtail` = **~486 MiB**) só serve
      quando alguém olha; `homeassistant` (**341 MiB**) e `azuracast`
      (**330 MiB**, 10% de CPU) também pesam. **Contras:** `ntfy` dormindo =
      sem aviso, `homebox` = sem inventário, `vaultwarden` = sem senhas,
      observabilidade dormindo = sem métricas no período, HA dormindo =
      automações param, AzuraCast dormindo = **rádio sai do ar** — e religar
      depende do botão no `/admin` (ou do chat). Decisão de produto dele
      (regra 26); só o que ele dispensar entra em `CANDIDATOS_PADRAO`.

- [ ] **Site ainda confuso (dono, 12/12) — modo "uma página por vez"**
      **30/12 (128ª) — `/admin` em páginas (ordem do dono: *"quero a pagina
      admin. divida as secoes em paginas"*):** `/admin` virou o índice (herói
      + KPIs + menu das 18 seções) e cada seção vive em `/admin/secao/<slug>`
      (18 páginas; as seções seguem no DOM com `hidden` porque o JS único liga
      os ids de todas); slug inválido → 404. Guarda nova
      `test_admin_dividido_em_paginas_por_secao`; `test_api` 260 passed + 1
      pré-existente de od.css. Restart do od-core feito (PID 570877).
      **30/12 (129ª) — auditoria de cores do `/admin` (19 páginas, Chrome CDP):**
      5 desvios fora da paleta (links `#9e9eff`, `select`/`textarea` com cinza e
      branco puro do navegador) corrigidos no CSS do admin; depois, 13 cores
      computadas, 0 fora. Guarda do od.css consertada (aceita `var(--roxo-hover)`).
      `test_api` 261 passed / 0 failed. Restart do od-core (PID 614987).
      **30/12 (130ª) — tooltips nos 4 cards KPI do `/admin`:** `title` nativo nos
      cards Actions prontas, Stack Nômade, Checks de saúde e Uptime do núcleo
      (vale nas 19 páginas). **30/12 (131ª) — tooltips nos 17 cards da Visão do
      sistema:** cada card de `visaoCards` ganhou dica e o render de `#sys`
      inclui `title` (inclui snapshots de HD externo `hd_*`).
      **30/12 (132ª) — nomes das ferramentas padronizados:** padrão
      `Português (Ferramenta)` nas pílulas de Ferramentas estacionadas
      (`FerramentaNomad.rotulo` + `/api/nomad/estado`; estado do docker em PT)
      e no menu do painel (Inventário (HomeBox), Caderno (FlatNotes), Caixa
      (File Browser), Cofre (Vaultwarden), Dados (CyberChef), Rádio
      (AzuraCast)); `.od-rot` quebra em 2 linhas em vez de cortar com "…".
      Prova por Chrome CDP em `/admin/secao/estacionadas`; suíte focada 332
      passed; restart do od-core (PID 680827).
      **30/12 (133ª) — tooltips nos 4 cards de IAs no projeto:** `iaLoad()`
      agora passa `dica` ao `add()` e grava `title` nativo em Versão · build,
      Último registro, Árvore suja e Checkpoint. Prova por Chrome CDP em
      `/admin/secao/ias` (4/4 com `title`); guarda nova
      `test_cards_ias_tem_tooltip`; `pytest -k "admin or visao or ias"` 44
      passed; restart do od-core (PID 715738).
      **30/12 (134ª) — Canal de desenvolvimento sem scroll horizontal:**
      `main` do admin com `grid-template-columns: minmax(0, 1fr)` (o
      min-content dos `<pre>` alargava a página até 3829 px) e `pre` com
      `white-space: pre-wrap; overflow-wrap: anywhere`. Prova por Chrome CDP
      em 1360 e 800 (`docScrollWidth == clientWidth`, 0 culpados); guarda
      nova `test_canal_desenvolvimento_sem_scroll_horizontal`; `pytest -k
      \"admin or visao or paginas or style or cores\"` 55 passed; restart do
      od-core (PID 729042).
      **31/12 (135ª) — "Rádio — acervo e cantores" do /admin mesclada à
      Curadoria:** a seção saiu do `/admin` (17 seções) e Cantores
      indesejados + Atualizador do acervo entraram na página
      `/radio-curadoria` (DOM/textContent, sem style inline);
      `/admin/secao/radio` → 302 `/radio-curadoria`; `/api/radio/cantores`
      passou para `auth=False` + `AUTH_EXEMPT_PATHS` com gate
      `_exige_admin_do_acervo` (cookie da página; encontrado 401 no Chrome
      CDP). Provas: `tests/test_api.py` 263 passed, `test_radio*` 367
      passed, `test_radio_curadoria + test_acervo_atualizador` 71 passed;
      Chrome CDP com sessão do dono (Annita ✕ + estado do acervo real, sem
      scroll horizontal); restart do od-core (PID 1454344).
      (reabertura do item "Reorganizar o site" abaixo): *"ainda acho o
      site confuso, com muitas informações por página"* — medido: **3
      páginas = 64% do texto do site** (`historico` 2726 · `index` 1682 ·
      `avatares` 1647); ele marcou **"muitos blocos/seções"** + **"tudo
      junto (conteúdo que deveria ser página interna)"** e escolheu o
      fluxo: ele aponta → medição + proposta → ordem dele → reescrever →
      gate + registro. **ENTREGUE 12/12: a home** (4 grupos numerados +
      duplicidades retiradas frase a frase, prévia aprovada — CHANGELOG
      16ª) **e o menu lateral** (17ª+18ª: ordem nova — âncoras da
      home na ordem das seções do `index`, outras páginas abaixo; antes
      eram 17 itens em fila única com Loja/Marketplace cortando o bloco
      da home no meio — e no mesmo turno ele tirou os rótulos de grupo
      *"está pra mais, não precisa"*, ficou só a ordem). **ENTREGUE
      14/12 (ordem dele 13/12, bloco 11→17):** **outras páginas em A-Z**
      no `od-nav.js` (Avatares → Chat → Legado → Loja → Marketplace →
      ProtoMaps → Rádio Nicky → Verificar peça; âncoras da home antes
      na ordem do index, CTA `#download` por último — o exemplo de
      12/12 "loja/marketplace primeiro" foi superado pela ordem de
      13/12) com o contrato do teste atualizado; e **páginas órfãs
      medidas: 0 em 15** (7 no MENU, 5 `ecossistema-*` + `historico`
      pelo index, `radio-pro` pelo `radio.html` via `/radio-pro`) com a
      trava nova `test_nenhuma_pagina_orfa_todas_tem_entrada` — a
      alcance, não a MENU (o MENU segue curado com 7). **Falta:** a próxima página (candidatas medidas: `historico`
      2726, `avatares` 1647, `ecossistema-systems` 356, `radio-pro` 1333
      linhas) e a **fase 5** (`radio-pro` + 5 `ecossistema-*`), que
      continua **só com ordem dele** (regra 26). **Decisão do dono** —
      sem ordem não se reescreve página.
      **[x] `historico.html` ENTREGUE 15/12 (opção 1 escolhida por ele):**
      85 releases foram para **`site/releases.html`** (9 eras, 267 linhas);
      `historico.html` ficou com intro + 5 fases + predecessores + botão
      "Ver os 85 lançamentos →" (500 → 289 linhas, 2726 → 1158 palavras,
      texto 0 frase copiada). Citação `docs/ANALISE_AIML_NICKY.md` virou
      link para a cópia pública `site/analise_aiml_nicky.md` (sem caminhos
      do servidor — ordem dele). `index.html` aponta para `releases.html`.
      **2ª ordem do dono (15/12):** a análise AIML abre dentro do frame do
      site (menu à esquerda, página à direita): nova página
      `site/analise_aiml_nicky.html` no layout canônico (od.css + fontes +
      rodapé + menu) com o conteúdo renderizado; `historico.html` aponta
      para ela; `_serve_site_file` passou a mandar `charset=utf-8` em todo
      `text/*` (fim do `AnÃ¡lise`). test_api **234 passed**.
      Próxima página: **o dono aponta** (candidatas: `avatares` 1647 pal,
      `radio-pro` 1333 linhas, 5 `ecossistema-*`).
      **15/12 — `avatares` apontada pelo dono; proposta em números → ele pediu
      demonstração de cada opção e mandou retirar a seção Elencos:**
      prévias `site/preview-avatares-1.html` (duplicidade fora + `<details>` de
      criação/SVG; 1592 pal, ~1003 visíveis), `-2.html` (só a galeria; 415 pal,
      fichas em página própria) e `-3.html` (acordeão por perfil; 1523 pal,
      ~312 visíveis); `avatares.html` sem `<section id="elencos">` (314 → 293
      linhas, 1636 → 1570 pal visíveis;       `equipe-*.png` em disco). test_api
      **234 passed**. **15/12 — o dono recusou as 3 opções:** "não gostei de
      nenhum dos tres, mantem o atual. vou falar o que muda". As 3 prévias
      foram removidas; `avatares.html` fica como está (Elencos já fora) até
      ele dizer o que muda. **15/12 — primeira mudança pontual:** rótulo
      "Da conversa de criação" virou "Da Criação" nas 7 fichas de
      `avatares.html`; test_api **234 passed**.
      **16/12 — `radio-pro` apontada pelo dono (fase 5) com ordem
      explícita:** *"vamos para rádio-pro, somente melhoria das cores e a
      curadoria do acervo deve ficar em uma pagina separada acessível
      pelo menu adm"* → **ENTREGUE 16/12 (CHANGELOG 33ª):** curadoria +
      quarentena viraram `site_admin/radio-curadoria.html` (rota
      `/radio-curadoria` com gate de sessão + papel admin no handler;
      item 🎛️ "Curadoria" no menu adm ANTES do Admin), `radio-pro` ficou
      só com a área do ouvinte (1333 → 352 linhas) e as cores dos dois
      arquivos normalizadas para as variáveis do tema (o
      `var(--line,…)` apontava para variável inexistente; escopo
      `.od-area` com a receita azul aprovada em `avatares`). Testes:
      rádios 280 passed / 4 skipped, `test_api` 234 passed. **Fase 5
      restante: as 5 `ecossistema-*`** (geradas — ainda só com ordem
      dele, regra 26).
      **16/12 (fechamento, 2ª ordem do dia):** card "Tocando agora" ganhou
      cores para distinguir as linhas (*"próxima e ouvintes confunde com a
      curiosidade. coloque cores para distinguir"*) — curiosidade neutra
      (muted), **Próxima em Ciano Dados** (`--ciano` novo no od.css) e
      **ouvintes em Verde Sistema** (`--sucesso`), semântica fixa de
      `conhecimento/cores_sistema.md`; guarda
      `test_card_tocando_agora_distingue_as_linhas_por_cor`; suíte
      **6516 passed / 0 failed** (CHANGELOG 34ª).
      **16/12 (35ª, correção):** "não há Chrome" era **regressão** — o
      CHANGELOG de 02/12 já tinha corrigido; agora fixado em
      `conhecimento/navegador_chrome.md` (binário + receita headless com
      `--no-sandbox` + login via CDP) e `conhecimento/computador.md`
      (inventário da máquina: 3 discos, 2 a 84%, 19 containers Docker,
      serviços `od-core`/`od-llm`). Cores do card **provadas visualmente**
      (screenshot + pixels: ciano/verde/cinza distintos).
      **16/12 (36ª, ordem do dono):** menu do site em **A-Z** — a regra
      antiga "injetados antes do Chat" (12/12) foi **invalidada pela
      regra nova** (*"corrige para A-Z agora. regra antiga fica
      invalidada pela regra nova"*): Painel/Homebox/Curadoria entram na
      posição alfabética das páginas, **Admin continua último** (antes
      do CTA) e a barra lateral replica a MESMA ordem (`acessoBarra`
      novo); guarda `test_menu_injetados_em_az_e_admin_por_ultimo` +
      prova ao vivo (Chrome headless, sessão de dono). Suíte **6517
      passed / 0 failed**. **Próxima página da fase 5 (ordem do dono):
      `ecossistema-omega-drakon`.**
      **16/12 (37ª) — páginas do MENU em A-Z (ordem do dono: *"vamos
      primeiro resolver as paginas no menu"*): `Chat` ENTREGUE** — só fonte
      e cores (escolha dele): carrega a Inter (faltava) e troca
      `--user-bg: #1a3a7a`, `#000` e `#fff` pela paleta oficial (`var(--accent)`,
      `var(--bg)`, `var(--text)`); sem mudança de estrutura/JS; guarda nova
      `test_chat_carrega_inter_e_usa_so_a_paleta_oficial`, suíte **6518
      passed**, restart verde (MainPID 4173325). **Próximas do menu (A-Z):
      Legado, Loja, Marketplace, ProtoMaps, Rádio Nicky, Verificar peça.**
      **16/12 (38ª) — `Chat` vira página normal do site** (ordem do dono:
      *"o chat tem um menu diferente. quero o mesmo do site, ele é uma
      pagina normal"*): `_CHAT_PAGE_HTML` ganha o frame canônico — `od.css`
      + fontes do site antes do `<style>` próprio, nav do topo + `#navPanel`
      vazio, rodapé, ↑ e `od-nav.js` (mesmo menu A-Z e barra lateral com a
      rádio); app em `#chat-app` (62px da nav fixa) e rodapé abaixo;
      `site/admin.js` não monta 2ª barra/player quando o menu do site já
      está na página; guarda nova `test_chat_e_pagina_normal_com_o_mesmo_menu_do_site`,
      suíte **6519 passed**, restart verde (MainPID 7838). **Próximas do
      menu (A-Z): Legado, Loja, Marketplace, ProtoMaps, Rádio Nicky,
      Verificar peça.**
      **16/12 (39ª) — Legado administrativo + Inter no servidor** (ordens
      do dono: *"legado é administrativo e não público"*; *"fonte Inter…
      deve ficar dentro do servidor, não quero acesso externo"*):
      `legado.html` e `legado_consolidado.md` foram para `site_admin/`
      (antigos `/site/...` → 404); rotas `/legado` e `/legado/consolidado.md`
      com gate admin (anônimo → `/chat?next=/legado`, comum → `/site`);
      Legado saiu do MENU público e entra só no `acessoAdmin` em A-Z; app
      sem o card Legado. Inter em `site/fonts/inter/` (variable 400–700,
      latin+latin-ext) com `@font-face` no `od.css`; removido o link do
      Google para Inter no chat e no Legado. `test_api` **238 passed**;
      suíte 6519 passed + 1 intermitente (`test_auto_update` passou isolada);
      restart verde (MainPID 69343). **Próximas do menu (A-Z): Loja,
      Marketplace, ProtoMaps, Rádio Nicky, Verificar peça.**
      **16/12 (40ª) — Fontes todas no servidor (site offline) + bloco admin
      separado do público** (ordens do dono: *"traga todas as fontes
      externa para dentro. o site tambem deve funcionar offline"*;
      *"separe o publico do admin"*): Orbitron (latin, 500–800) e
      Montserrat (latin+latin-ext, 300–600) em `site/fonts/` com
      `@font-face` no `od.css`; removidos os `<link>` do Google Fonts de
      todas as páginas de `site/`, de `site_admin/` e do `/chat`; site
      renderiza sem nenhum pedido externo (bibliotecas e mapa já eram
      locais). No `od-nav.js`, `BLOCO_ADMIN` (Painel, Homebox, Curadoria,
      Legado, Admin) sai depois das páginas públicas e antes do CTA, em
      A-Z no bloco e Admin por último; públicas seguem A-Z. `test_api`
      **239 passed**; guarda nova `test_site_offline_fontes_e_recursos_dentro_do_servidor`,
      menu com `test_menu_bloco_admin_separado_do_publico`; Chrome em
      `/site/`: 0 pedidos externos, Orbitron/Montserrat carregadas do
      servidor. **Próximas do menu (A-Z): Loja, Marketplace, ProtoMaps,
      Rádio Nicky, Verificar peça.**
      **16/12 (41ª) — Loja apontada pelo dono** (*"proxima pagina loja.
      formate com as cores do sistema"*): `site/loja.html` recebeu a
      classe `.loja` e `site/od.css` o bloco `.loja` com a receita de
      avatares/rádio-pro (card com borda e filete em Azul Elétrico,
      títulos em Branco Técnico, ID e contagem em azul, pills Disponível
      verde / Vendida aviso / Com dono azul); só cor. **Causa do "Catálogo
      indisponível no momento"** medida e corrigida (regra 25): `GET
      /registry` dava 500 `ValueError` porque a peça PROD-PE-2026-0004 tem
      `collection = "OD"` (2 letras; regra exige 3–40) e
      `colecao_de_peca` levantava em `_normalizar_colecao`; agora devolve
      `None` para nome fora da regra (guarda
      `test_verify_public_tolera_colecao_fora_da_regra`). Prova no
      Postgres: 6 peças, 6 públicas. Suíte completa **6567 passed / 17
      skipped**; `test_registry` 75, `test_api` 240. Também corrigido
      no mesmo turno o layout: `#prateleira` externo tinha `grid g3` e
      deixava as seções em 3 colunas de ~338 px (cards de ~100 px) desde
      a Etapa 4 — agora só `.prateleira` (seções empilhadas, cards de
      338 px), guarda `test_container_da_loja_nao_e_grid`. **Próximas do
      menu (A-Z): Marketplace, ProtoMaps, Rádio Nicky, Verificar peça.**
      **16/12 (42ª) — Marketplace + cores do site inteiro** (ordens do
      dono: *"mesma coisa, ajustar cores"*, *"use todas as cores, as
      pricipais e as complementares"* e *"já pra evitar ficar falando isso
      todas as vezes, ja atualiza as cores do site inteiro. Todas as
      paginas"*): bloco `.marketplace` no `od.css` com Azul Elétrico,
      Vermelho Alerta (erro), Laranja (instalando), Verde (instalado),
      Âmbar (estrelas), Roxo (categoria IA), Ciano (versão/contagem/tags),
      Magenta (Desinstalar); `escapeHtml` quebrado do JS corrigido (a
      página ficava presa em "Carregando catálogo…"); vars
      `--accent/--ok/--err` trocadas pelas da paleta. No site inteiro:
      secundárias no `:root`, `.card` canônico azul em todas as páginas,
      `.kicker` azul, campos e botões no tema escuro; `protomaps` sem
      `--card/--text` inexistentes; `.busca` da verificação com a receita
      azul. `test_api` **243 passed**; suíte **6571 passed / 17 skipped**;
      guardas novas de var inexistente, cores no od.css e JS do
      marketplace. **Próximas do menu (A-Z): ProtoMaps, Rádio Nicky,
      Verificar peça.**
      **16/12 (43ª) — Marketplace movido para a área admin** (ordem do
      dono: *"se marketplace é admin, esta no local errado, transfira para
      a cessão admin"*): `site/marketplace.html` → `site_admin/
      marketplace.html` (noindex), rota `/marketplace` com gate de sessão
      + papel admin (anônimo → `/chat?next=/marketplace`; conta comum →
      `/site`; admin → página), `/site/marketplace.html` 404, link fora
      dos rodapés e do template do ecossistema; no `od-nav.js` saiu do
      MENU público e entrou no `BLOCO_ADMIN` (Curadoria → Homebox →
      Legado → Marketplace → Painel → Admin). Guarda nova
      `test_marketplace_e_administrativo_e_nao_publico`; `test_api`
      **244 passed**; suíte **6572 passed / 17 skipped**. **Próximas do
      menu (A-Z): ProtoMaps, Rádio Nicky, Verificar peça.**
      **16/12 (44ª) — Menu do site só público (admin no painel) + Bearer no Marketplace**
      (origem não identificada na árvore + validação/fechamento Antigravity CLI):
      `site/od-nav.js` deixa de injetar Homebox, Curadoria, Legado,
      Marketplace e Admin no menu do site (só públicas + Painel + CTA);
      `site/admin.js` (`lateralAdmin()`) concentra os 5 itens admin no menu
      do painel; `site_admin/marketplace.html` envia `Authorization: Bearer`
      (`od_session_token`) além de `X-API-Key` para evitar 401 no catálogo;
      guarda nova `test_catalogo_abre_com_sessao_do_admin`; `test_api` +
      `test_portal_ferramentas` **275 passed**; suíte **6573 passed / 17
      skipped**. **Próximas do menu (A-Z): ProtoMaps, Rádio Nicky, Verificar
      peça.**
      **16/12 (45ª) — ProtoMaps nas cores do sistema e controles escuros**
      (dono: *"protomaps"*; **Antigravity CLI — Gemini 4 Hydrogen**):
      `<body class="protomaps">` + bloco `.protomaps` no `od.css` (`.pm-intro`
      centralizado sob `<h1>`, `#map` com borda/brilho azul, controles MapLibre
      `+`/`-`/bússola/escala/atribuição no tema escuro em vez do branco padrão),
      *Controles e Informações* em `.card.pm-info`, `#modoMapa` semântico
      (`--sucesso` offline / `--ciano` online / `--erro`), e nota do card
      *Fontes de Tiles* atualizada para o `brasil.pmtiles` (2,9 GB) já ativo.
      Guarda nova `test_protomaps_usa_cores_e_controles_escuros`; Chrome
      headless conferido (`rgb(0, 212, 126)` offline, zero sobreposição);
      `test_api` + `test_mapa_glyphs` **257 passed**; suíte **6574 passed / 17
      skipped**. **Próximas do menu (A-Z): Rádio Nicky, Verificar peça.**
      **16/12 (46ª) — Rádio Nicky pública nas cores do sistema** (dono:
      *"ok, vamos a proxima pagina"* + *"coloque proxima em verde e ouvintes
      em laranja"*; **Antigravity CLI — Gemini 4 Hydrogen**): `<body
      class="radio-pub">` + bloco `.radio-pub` no `od.css`, remoção dos
      `style=` inline, `#agoraMusica` em `--branco`, curiosidade em
      `--texto-dim`, `#agoraProxima` em `--verde` (`#00D47E`), `#agoraOuvintes`
      em `--laranja` (`#FF6B00`), horários de *Últimas tocadas* em `--ciano`,
      e `#status` semântico (`is-tocando`/`is-retomar`/`is-erro`). Guarda nova
      `test_radio_publica_distingue_tocando_agora_e_status_por_cor`; Chrome
      headless conferido (`rgb(0, 212, 126)` / `rgb(255, 107, 0)`); `test_api`
      + `test_radio_pro` **308 passed**; suíte **6575 passed / 17 skipped**.
      **Próxima do menu (A-Z): Verificar peça.**
      **18/12 (47ª) — Verificação de autenticidade: fonte única no `od.css`**
      (**OpenCode (MiMo)**; última do menu público em A-Z, pendência nº 13):
      o `<style>` local inteiro saiu para o bloco `.verificacao` do `od.css`
      (+184 linhas, escopado para não vazar), `:root` local removido ( Verde/Âmbar/Vermelho já nascem no `:root` global), **9 `style=` inline →
      classes** (`.posse`, `.oculto`, `.passos`) e **12 pontos de
      `style.display` no JS → `classList`** — sobraram 0 `style=` e as duas
      regras exigidas pelas guardas continuam no HTML (`.wrap` max-width e
      `main.wrap` 130px). Guarda nova
      `test_verificacao_sem_style_inline_e_estilo_no_od_css`; `test_api`
      **248 passed**; suíte **6576 passed / 17 skipped** (coleta idêntica
      com e sem a mudança); Chrome headless em 3 estados (inicial idêntico,
      `?posse=` com borda verde e `?codigo=NV-SJ-2026-0001` com card real).
      **Menu público em A-Z completo — próxima só com ordem dele** (avatares
      aguardando ajustes; fase 5 com os 5 `ecossistema-*` sob ordem dele).
      **18/12 (48ª) — Fase 5 aberta: `ecossistema-omega-drakon`** (**OpenCode
      (MiMo)**, página escolhida por ele, diagnóstico mostrado antes e opção
      **B** escolhida na pergunta): 0 `style=` na página (já era toda do
      `od.css`), mas **gerador ≠ disco** — `tools/gerar_ecossistema.py`
      emitia os 3 links do Google Fonts que a 40ª tirou das páginas
      (regenerar quebrava o site offline sem teste que pegasse) → template
      limpo, `montar()` extraído e guarda `test_ecossistema_gerador_
      sincronizado_com_o_disco`; card `Ver o ecossistema` (span morto) virou
      `<a class="card" href="/site#ecossistema">` com `.seta`; seção final
      `.frentes` com **chips das 5 frentes** (antes 0 links entre irmãs),
      atual com `aria-current="page"` e reset `position: static` (o `nav`
      global da barra fixa capturava os chips — achado na prova ao vivo).
      Segunda guarda `test_ecossistema_frentes_se_interlinkam`; `test_api`
      **250 passed**; suíte **6578 passed / 17 skipped**; Chrome headless
      provou card e chips nas páginas `omega-drakon` e `systems`.
      **Fase 5 continua: faltam 4 `ecossistema-*` e `radio-pro`, só com
      ordem dele.**
      **18/12 (49ª) — `ecossistema-systems` completa com os 5 fatos da
      home** (**OpenCode (MiMo)**, dono: *"vamos ao proximo"*; diagnóstico
      mostrado antes, opção **A** escolhida): página saudável medida por
      inteiro (0 `style=`, classes no `od.css`, gerador sincronizado desde
      a 48ª, chips vivos; a "barra lateral" dos screenshots é o menu
      lateral oficial Órion, não defeito), mas a home linkava *"Conhecer o
      Systems por inteiro →"* e a página ficava **atrás da home em 5
      detalhes**: stack sem `Funnel + SSH`/`systemd --user`, card sem
      `132 Actions`, sem `/dashboard e /admin`, sem `odrunner` e intro sem
      "plataforma de IA pessoal". Os 5 entraram no corpo do gerador
      **redigidos com palavras próprias** (a guarda de frases compara
      sentença normalizada — `norm` remove pontuação, então cópia literal
      derrubava a trava); só a systems regenerou, as 4 irmãas byte-idênticas.
      Guarda nova `test_ecossistema_systems_com_os_fatos_da_home` (6
      marcadores); `test_api` **251 passed** (+1); suíte **6579 passed /
      17 skipped** (298,48 s); Chrome headless em 3 cortes (topo, meio,
      fundo). **Reconciliado no mesmo turno:** `avatares` — ajustes
      aplicados **15/12** (`f4c8b7d`, `7498d88`, `2de8d05`) e confirmados
      pelo dono 18/12 (*"avatares já foi mudado"*); notas
      "aguardando ajustes" corrigidas. **Fase 5 continua: faltam 3
      `ecossistema-*` (FAB, Living Systems, Nicoly Valentina) e
      `radio-pro`, só com ordem dele.**
      **18/12 (50ª) — `ecossistema-fab`: selo na intro + formato do ID**
      (**OpenCode (MiMo)**, dono: *"pode fazer"*; diagnóstico mostrado
      antes, opção **A** escolhida): página **completa nos processos**
      (diferente da systems — os 3 processos, selo/ID, estado e
      rastreabilidade já estavam lá; 0 `style=`, classes no `od.css`,
      gerador sincronizado, FAB destacada na nav). Só 2 pontuais: a home
      fechava *"termina gravado com selo OD"* (a página cortava no
      "gravado —") → intro com **"gravado com o selo OD"**; e o card
      Laser falava em "ID canônico" **sem dizer qual** → inciso
      **"— formato OD-[CATEGORIA]-[ANO]-[SEQ] —"** (só a marca-mãe e a
      home tinham o formato). Ambos redigidos sem cópia literal (artigo e
      inciso quebram a substring normalizada). Só a FAB regenerou;
      guarda nova `test_ecossistema_fab_com_os_detalhes_da_home` (2
      marcadores); `test_api` **252 passed** (+1); suíte **6580 passed /
      17 skipped** (287,70 s); Chrome headless em 2 cortes. **Fase 5
      continua: faltam 2 `ecossistema-*` (Living Systems, Nicoly
      Valentina) e `radio-pro`, só com ordem dele.**
      **18/12 — `ecossistema-living-systems` DIAGNOSTICADA SEM MUDANÇA**
      (não conta como parte — nada mudou no produto; opção A do dono):
      **0 lacunas de informação** — cotejo frase a frase dos 2 cards da
      home × página: h2 "Sistemas Vivos do Mundo Físico", intro com
      "paludários, dioramas e ecossistemas fechados monitorados", tagline
      "a expressão literal de 'tecnologia que respira'", "observa, reage
      e mantém algo vivo" (intro + card *Monitoramento* com "sondas da
      plataforma") e "deixa de ser metáfora" — tudo presente, nenhuma
      cópia literal (guarda verde). 0 `style=`, classes no `od.css`,
      gerador sincronizado, frente destacada na nav, Chrome em 2 cortes.
      Único pontual menor: a home a etiqueta "Próxima fase" (seção
      Produtos) e a página não espelha o rótulo — mas já diz mais
      ("quando a FAB estiver operacional"), sem ganho de informação.
      **Fila: `nicoly-valentina` (última das 5 frentes) e `radio-pro`.**
      **18/12 (51ª) — `ecossistema-nicoly-valentina` com o ID do primeiro
      ciclo: 5 frentes fechadas** (**OpenCode (MiMo)**, diagnóstico
      mostrado antes, opção **A** escolhida): página **mais rica que a
      home** (sigilo `OD // NV – SIGIL`, formato `NV-[COLEÇÃO]-[HASH]`,
      micro-gravação 2–5 mm, 3 coleções, link ao Registro Mestre); 0
      `style=`, gerador sincronizado, frente destacada na nav. **1 achado:**
      `NV-SJ-2026-0001` estava na home e na verificacao mas não na página —
      card Abissal ganhou a tag **`Em criação · NV-SJ-2026-0001`**
      (frase da home que contém o ID nasce colada ao card vizinho, não
      derruba a guarda). Nota de método: um "EM COMUM" do cotejo era
      artefato da segmentação da guarda (`→` não fecha sentença —
      comportamento desde 12/12). Guarda nova
      `test_ecossistema_nicoly_primeiro_ciclo_com_id`; `test_api`
      **253 passed** (+1); suíte **6581 passed / 17 skipped** (272,71 s);
      Chrome em 2 cortes. **As 5 frentes do ecossistema estão fechadas —
      da fase 5 só resta `radio-pro`.**
      **18/12 (52ª) — `radio-pro` com os style= enxugados: fase 5
      COMPLETA** (**OpenCode (MiMo)**, ordem *"agora"*, diagnóstico
      mostrado antes, opção **A** escolhida): conteúdo **completo, 0
      lacunas** (a home não menciona rádio — nada a espelhar); achado:
      **24 `style=` inline, o pior do site** → 19 presentacionais viraram
      classes no `od.css` (bloco `.od-*` na seção `.od-area`), 2
      `display:none` viraram atributo `hidden` (JS alterna `hidden`) e
      **os 3 de cor ficaram** (contrato da guarda de 16/12, que lê
      `color:var()` da linha do HTML). Guarda nova
      `test_area_do_ouvinte_so_tem_os_tres_style_de_cor` (trava em 3 e
      proíbe `style.display`); `test_radio_pro` **62 passed** (+1),
      `test_api` **253 passed**, suíte **6582 passed / 17 skipped**
      (269,19 s); Chrome com login (receita CDP, sessão emitida e
      apagada) em 2 cortes — sem letra (grade oculta) e com letra (grade
      em grid); corte da página antiga (stash) confirma que o menu
      lateral é pré-existente. **Restart nenhum. Fila da fase 5:
      COMPLETA — 5 frentes + radio-pro.**
      **19/12 (53ª) — Rádio: as duas páginas iguais — Próxima em verde
      e ouvintes em laranja** (**OpenCode (MiMo)**, ordem do dono de
      18/12): medida antes, a pública **já estava** verde/laranja
      (`.radio-pub`, guarda 16/12 no `test_api`) — só a `/radio-pro`
      mudou: Próxima `--ciano` → `--verde` (#00D47E), ouvintes
      `--sucesso` → `--laranja` (#FF6B00), mesmos tokens da pública.
      Guarda `test_card_tocando_agora_distingue_as_linhas_por_cor`
      atualizada para o novo contrato (muted, verde, laranja) + hex do
      manual; guarda da pública intacta. Guardas das duas páginas
      **3 + 2 passed**; suíte **6582 passed / 17 skipped** (276,73 s);
      Chrome com login nas duas páginas + conferência **por pixel**
      (verde/laranja nas linhas, ciano sumiu do card). **Restart nenhum
      nesta entrega** (o log do serviço registra restart próprio em
      18/12 15:42, pós-52ª).
      **19/12 (54ª) — Vigia da Rede: rastreio de entradas, silêncio de
      24h e aviso no reaparecimento** (**OpenCode (MiMo)**, ordem do dono
      de 19/12): pedido — *"saber mais sobre o dispositivo, rastrear as
      informações, saber hora que entrou na rede, quantas vezes, se
      passou de 24 horas deixar de alertar e avisar quando reaparecer"*.
      Medido antes: 4 pendentes reais — Samsung sumiu em 13/12 e ainda
      alertava; Galaxy-A07/A15 na rede desde 13/12 (o *"5 dias"*); os 3
      "desconhecidos" são **MAC aleatorizado** (bit local B2/D2/D6), não
      invasor. **Vigia:** `entradas` + `ultima_entrada` + `saiu_em`
      (saída confirmada = ausente do ARP **e** da UI >30 min —
      `OD_VIGIA_SAIDA_MIN`), volta → `entradas++` + janela nova + evento
      `dispositivo_reapareceu`, >24 h da entrada (`OD_VIGIA_JANELA_H`) →
      **`silenciado`**; `mac_aleatorizado()`. **Alerta:** linha com *"Nª
      entrada · entrou DD/MM HH:MM"*, *"🔇 silenciado >24h"* e *"MAC
      aleatorizado (celular)"*; `_check_network` filtra silenciados.
      **Painel:** coluna Entradas, status 🔇, *(MAC aleatorizado)*, JSON
      com merge sobre `resumo_pendentes` (**actions.py intacto** — outra
      sessão), ajuda nova; chat enriquece a linha. **15 guardas novas;
      suíte 6596 passed / 17 skipped / 0 failed** (295,83 s; a 1ª
      rodada teve 1 falha `getsource` por eu editar o `server.py`
      durante o run — re-rodada limpa zerou). **Produção:** timer já gravou o
      rastreio, `dispositivo_saiu` do Samsung às 03:25 e `silenciado:
      true` nos 4. **Prova visual:** Chrome + login (medido: painel pede
      Bearer do `localStorage.od_session_token`; só cookie → 401 →
      `/chat`) em `/admin` com texto da tabela conferido. **Restart
      od-core autorizado pelo dono (regra 7.3):** PID 2784908 → 3448951
      (03:46), NRestarts 0, `/health` ok, journal 0 erros — carregou
      junto o `actions.py` de outra sessão (**autorizado e disclosed**;
      não commitado).
      **24/12 (105ª) — Parte ADMINISTRATIVA do site (ordem dele: *"a parte
      comum ja foi feita, falta a parte adminstrativa"*; antes ele havia
      escolhido **B** — itens 9 e 13 mantidos abertos):**
      `site_admin/marketplace.html` (**57 `style=`**) e
      `site_admin/radio-curadoria.html` (**35 `style=` + ~47 escritos pelo
      JS**) viraram classes no `od.css` (blocos `.mp-*` e `.cr-*`,
      reaproveitando `.od-bloco`/`.od-nota`/`.od-status-menor`/
      `.od-busca-linha`/`.od-campo`); o JS passou a alternar
      `hidden`/`classList` (**0 `.style.`** — mesmo estado da 47ª/52ª);
      `google_apis`/`google_auth` ganharam `.logo` no estilo local.
      Achados do caminho: `.btn { display:inline-block }` (autor) vencia o
      `[hidden]` da UA e o `#qtBulk` oculto continuaria visível → regra
      global `[hidden] { display:none !important }` no fim do `od.css`;
      `.marketplace button.btn-*` (0,2,1) imporia padding 8/14 nos botões
      do card → `.marketplace button.mp-btn-mini` (mesmo peso, depois);
      receita CDP de 16/12 usava a tabela `users` — virou `pessoas`.
      Guarda nova **`test_paginas_admin_sem_style_inline`** (0 `style=` e 0
      `.style.` nas 5 páginas da admin); **suíte 6639 passed / 17 skipped /
      0 failed** (300,69 s); Chrome com login (sessão emitida e apagada) nas
      duas páginas: **0 atributo `style=`** no DOM, card da curadoria
      `display:block`, `#qtBulk`/`#qtPlayer` `hidden`, listas/chips/pills
      corretos; marketplace *"0 plugin(s) no catálogo"* (vazio real) com o
      estado vazio por `hidden`. **Restart nenhum** (estáticos).
      **25/12 (106ª) — Menu do painel reordenado + colorido (ordem dele:
      *"Rádio primeiro"* = o **botão** do player, não o link; correção no
      mesmo turno: *"coloque os tres principais no topo: Site, Admin e
      Painel"*; estilo **A — rótulo colorido**):** ordem canônica
      `MENU_ORDEM` (Site, Admin, Painel no topo + resto A-Z, até Rádio) e
      `CORES_MENU` (13 rótulos → 8 cores da paleta, **magenta de fora**)
      no `site/admin.js`, com inserção posicional `lateralInserir`
      (`data-ordem` + `insertBefore`) porque o menu nasce em 3 levas;
      `od.css` com as 8 classes `.od-cor-*` + `.od-rot` colorido + hover
      no `-soft` da mesma cor + `--branco-soft`; o espelho do painel
      (`_FORMATO_ORION_CSS` — as 3 páginas não carregam `od.css`)
      recebeu as MESMAS classes em hex canônico. Guarda nova
      **`test_menu_adm_ordem_e_cores_sem_style_inline`**; 2 guardas de
      string exata do `.od-rot` viraram regex com a cor; **suíte 6579
      passed / 24 skipped / 16 failed** (as 16 só em `test_notifier`,
      idênticas na árvore limpa `0de91ae` — pré-existentes); Chrome CDP
      em `/dashboard` (servidor novo em porta separada, sessão emitida e
      apagada): 13 itens na ordem exata, cor computada de cada rótulo,
      hovers corretos, 0 `style=` nos links. **Restart do od-core
      AUTORIZADO pelo dono (regra 7.3) e feito** — PID 2176439 → 3858834,
      journal limpo; prova de produção na porta 8000: ordem, cores e
      hover novos no `/dashboard` real.
      **25/12 (107ª) — Auditoria de cores do /dashboard + card do tempo
      (ordem dele: *"primeira pagina do adm, painel.me parece boa, só
      verificar as cores e se possível colocar o card do tempo ao lado do
      relógio"*; página = /dashboard, escolhida em A/B/C):** auditoria
      CDP (cor computada vs hexes do od.css): 14 cores **todas da
      paleta**, 0 `style=` com cor — **3 achados**: (1) **pílula
      DEGRADADO vermelha FALSA** (`/health` exige chave desde a Fase 5 e
      o `atualizar()` do dashboard buscava sem credencial → 401 → null;
      `/admin` funcionava porque usava `authHeaders()`), (2) `#9e9eff`
      na marca do menu (a `<a>` não tinha regra de cor em lugar nenhum →
      cor de link do navegador), (3) `#fff` nos ícones KPI (manual manda
      `#F2F2F2`). **Entregue:** `buscarJson("/health", true)` (Bearer da
      sessão — medido `ok:true, 37 checks`); card **Tempo** nos **dois
      heróis** (`odTempo`/`odTempoDet` entre Horário e Saúde) alimentado
      por `stats.clima` novo no `/dashboard/stats` = `_clima_da_casa()`
      (a **MESMA action `ha_weather`** do chat, HA local
      `weather.forecast_casa` = **33,8 °C / chuva / 56%**, cache 5 min,
      condição em pt-BR, degrada `ok=False` sem derrubar o stats);
      `.od-lateral-marca` com `color:` nos dois lados e `.od-kpi-ico`
      `#fff → var(--text)`. Guarda nova
      **`test_card_tempo_no_hero_e_health_autenticada`** + listas do herói
      estendidas; Chrome CDP em servidor novo (HA real + sessão
      apagada): ordem relógio→tempo→saúde, pílula `pill ok / ONLINE /
      rgb(0,212,126)`, `33,8°` + `Chuva · 56% umidade`, 0 `style=`
      (`dashboard-tempo.png`). **Restart do od-core AUTORIZADO pelo dono
      (regra 7.3) e feito** — PID 3858834 → 3924561, journal limpo;
      prova de produção na porta 8000: ordem relógio→tempo→saúde, pílula
      ONLINE verde, `33,8°` + `Chuva · 56% umidade`, Saúde `Tudo verde |
      37 checks · up` e KPI `37/37` (mortos antes), 0 `style=`.

- [x] **Reorganizar o site — "estou achando o site bem embaralhado"
      (dono, 11/12; comparação site × app entregue e ordem dele "Fases
      1+2+3 primeiro") — FEITO 11/12 (fases 1+2+3):** medido antes: **16
      páginas com 11 menus diferentes**, **4 órfãs** (`marketplace`,
      `legado`, `teste-tema`, `radio-pro` por nome), **4 rodapés / 3
      layouts / 3 títulos / 3 versões escritas à mão** (`v1.48.1` real ×
      `v1.44.0` no marketplace × `v1.32.0` no teste), `legado.html` com
      design system paralelo (fonte `Inter` não importada), **link morto**
      (`/site/legado_consolidado.md` não existe) e botão ↑ vencido por
      `display:none`, 0 × 58/59 atributos `style` inline (duas gerações),
      `radio-pro.html` = **1328 linhas = 25% do site**. A desordem estava
      *aceita* em teste (`test_api.py:2168` "os menus JÁ divergem" — virou
      trava). **Entregue:** (1) **menu único** — `od-nav.js` gera o painel
      do `MENU` canônico (17 itens), páginas com contêiner vazio; (2)
      **órfãs fechadas** — Marketplace e Legado no menu, `teste-tema.html`
      saiu de `site/` → `tests/fixtures/`; (3) **rodapé byte a byte único**
      (fonte no `RODAPE` do gerador), `<title>` com padrão único e badge
      de versão único. Guardas: `test_menu_unico_gerado_e_icones_cobrem_tudo`,
      `test_menu_canonico_preenche_o_painel_vazio`, `TestSiteUnificado`.
      **Restam (só com ordem dele): fase 4** — consertar `legado.html`
      (fonte, link morto, botão ↑, ganhar menu); **fase 5 (opcional)** —
      reduzir `radio-pro` e decidir as 5 `ecossistema-*`.
      **[x] Fase 4 ENTREGUE 12/12** (ordem *"faça o 4, consertar
      legado"*): `Inter` importada, `/site/legado_consolidado.md`
      criado (cópia byte a byte de `docs/LEGADO_CONSOLIDADO.md`), ↑
      canônico sem `display:none`, nav + rodapé canônicos — e um
      **defeito extra achado e corrigido**: a paleta tinha UMA porta de
      tema (claro explícito deixava texto invisível; escuro em aparelho
      claro mantinha fundo claro). Guardas novas: `TestLegadoFase4` +
      `test_links_internos_vivos` (o site todo sem link morto). Resta
      só a **fase 5 (opcional)**.
      **12/12 — dono: *"ainda acho o site confuso, com muitas informações
      por página"* → reaberto como modo novo (ordem dele: *"vou analisar
      uma página por vez"*).** Medição das 15 páginas (palavras/títulos):
      **`historico` 2726**, **`index` 1682 com 44 títulos** (mais sumário
      que home), **`avatares` 1647** = **64% de todo o texto do site
      (6055/9471)**; as outras 12 estão na faixa normal (85–356).
      O que incomoda ele (escolha dele): **muitos blocos/seções** +
      **tudo junto (conteúdo que deveria ser página própria)**. Fluxo:
      ele aponta a página → medição + proposta → ordem dele → reescrever
      (resumo curto no topo, detalhe recolhido), gate + registro por
      parte. **Fase 5 (`radio-pro` + 5 `ecossistema-*`) entra nesse
      mesmo fluxo.**
      **[x] 1ª página do modo ENTREGUE 12/12 — a `index.html` (pedido
      *"me mostra antes… não perder nenhuma informação, só melhor
      classificar e retirar as duplicidades"* → prévia
      `site/preview-index.html` **aprovada por ele** e publicada):**
      4 rótulos de grupo (`01 A Marca` / `02 O Sistema` / `03 A Prova` /
      `04 Pessoas & App` — a ordem já era a certa, faltava o rótulo; os 9
      `id` seguem, logo os 18 itens do menu valem) + duplicidades
      **medidas frase a frase** e retiradas (5 cards de `#sistemas` →
      `ecossistema-systems.html`; 7 frases das fichas → `avatares.html`;
      card do App em `#produtos` → `#download`; frase de `#sobre` →
      card 01 de `#marca`) + 7 fichas viraram retrato+nome+cargo
      clicáveis. **1682 → 1427 pal, 44 → 39 títulos, 184 → 133 blocos,
      455 → 376 linhas.** CSS novo no `od.css`: `.sec-grupo` e
      `.pleiade-rosto`. `test_api.py` 233 passed; ao vivo 200 com os 4
      rótulos; prévia removida (404). **Próxima página: ele aponta.**

- [x] **Tema do sistema: ESCURO FIXO em tudo, com as cores da
      documentação (dono, 12/12 + 14/12) — ENTREGUE 14/12 (CHANGELOG
      19ª):** pedidos dele: *"vamos manter a cor do sistema sem ficar
      mudando de claro para escuro"* + *"olhe a documentação do
      sistema, la tem as cores, o site não é confiavel"* + escopo
      **"tudo"** (site + painel). Fonte: manual de identidade §4-5
      (5 canônicas: Preto Profundo `#0A0A0A`, Azul Elétrico `#0088FF`,
      Cinza Grafite `#2C2C2C`, Branco Técnico `#F2F2F2`, Vermelho
      Alerta `#FF0000` — **sem paleta suave**) + `conhecimento/
      cores_sistema.md` (secundárias do nº 10 para status). **Saíram:**
      as 2 portas claras do `od.css` (já na árvore, origem não
      identificada de 12/12), `_TEMA_PAINEL_CSS/_VARS` + `#odTema` do
      painel (server.py/admin.js — estava **pela metade**: só o site
      tinha sido feito), e as cores fora da paleta em `loja`,
      `verificacao`, `radio-pro`, `protomaps` e no chip vivo do
      `od.css` (`#22C55E`/`#EF4444` — passaram batido em checagem
      minúscula; corrigido). `--sucesso` → Verde Sistema `#00D47E`
      (um verde só). **Trava:** `test_painel_sem_tema_claro_e_
      com_paleta_oficial` (fonte + 3 páginas servidas). **APP Flutter
      ENTREGUE 15/12** (ver abaixo) — o app também ficou escuro fixo.
      **14/12 — achado no caminho e corrigido (regra 25):**
      `test_resumo_semanal` era bomba de tempo (`avaliar_alertas` usava
      o relógio de parede e não `d["quando"]` da coleta; fixture fixa
      de 13/12 passou a acusar "migração parada há 14 h") — causa
      corrigida em `tools/resumo_semanal.py`, 13/13 do arquivo.

- [x] **APP Flutter: tema FIXO ESCURO com as 5 canônicas — ENTREGUE
      15/12 (CHANGELOG 23ª):** `app/lib/tema.dart` novo (`OdCores` com as
      5 canônicas + derivadas do `od.css`, e `temaOd()` = `ThemeData`
      escuro com `scaffoldBackgroundColor` `#0A0A0A`, `primary`
      `#0088FF`, `onSurface` `#F2F2F2`, `outline` `#2C2C2C`, `error`
      `#FF0000`); `main.dart` ficou com **um** `ThemeData` (sem
      `themeMode`/`ValueListenableBuilder`); card "Tema" saiu de
      Ajustes e `services/theme_service.dart` foi **removido** — o ciclo
      claro/escuro não existe mais no app. Travas: `app/test/
      theme_test.dart` (canônicas + `ThemeData` + Scaffold) e o teste de
      UI do card removido. `flutter analyze` **No issues found**;
      `flutter test` **298 passed / 2 skipped**. **APK:** RECOMPILADO E
      PUBLICADO 15/12 a pedido do dono (CHANGELOG 24ª) — bump de build
      `1.48.1+2092` → **`1.48.1+2093`** (pubspec, `_APP_VERSION_CODE`,
      card do site), 2 APKs conferidos por aapt em `site/`, par anterior
      em `backups/apk-v1.48.1-2092/`.

- [x] **Cache vazava resposta entre contas — CORRIGIDO 08/12 (nasceu do
      experimento do I1).** A chave do `LLMCache` e do `SemanticCache` era
      prompt + perfil, **sem o usuário**: como `guardian` é o perfil de todo
      mundo, duas contas que fizessem a mesma pergunta compartilhavam a
      resposta ("onde eu moro?" respondida por outra pessoa). Pior no
      semântico, cuja busca por similaridade filtrava só por perfil. Prova:
      `LLMCache.set/get` e `SemanticCache.set/get` devolveram "Recife" para a
      segunda conta. Correção: `user_id` entra na chave (exato) e vira campo
      `user` da entrada, filtrado na busca por similaridade; chamadas do
      orquestrador passam o usuário autenticado. Guardas novas:
      `test_cache_scoped_by_user`, `test_user_isolation`,
      `test_user_isolation_barra_similaridade_entre_contas`. Gate
      **6436 passed / 17 skipped / 0 failed**. Efeito colateral assumido: as
      entradas antigas do cache (sem usuário) viram MISS e são regravadas.

- [x] **Travamento de 07/12 — causa medida e corrigida (07/12, 4ª parte).**
      Heap de 8 GB do Gradle numa máquina de 7,7 GB + build do APK junto com a
      conversão de filmes + stack inteiro → `%iowait` 61%, journald morto por
      watchdog, 11 h sem log de usuário, reset duro. Corrigido: heap 2 GB +
      daemon com 10 min de idle, guarda de RAM e `trap` no `build_apk.sh`,
      ffmpeg em prioridade idle + espera por PSI, decodificação tolerante do
      journal (`discos_usb`) e `latencia` ignorando amostra do boot anterior.
      Prova: gate 6427 passed / cobertura 90,15%; rebuild com JVM em ~0,9 GB e
      memória de volta a 4,5 GB livres; `/health` up; zero `Check falhou`.
- [x] **Instalar `earlyoom` (FEITO 07/12, ordem do dono).** earlyoom 1.7-2
      instalado e versionado (`systemd/earlyoom.default` +
      `systemd/install-earlyoom.sh`): SIGTERM com RAM ≤ 8% e swap ≤ 20%
      (SIGKILL em 4%/10%), `--prefer llama-server` (religa com
      `systemctl --user start od-llm`) e `--avoid` para systemd, sshd, docker,
      containerd, postgres, mariadbd, tailscaled e python/python3 (cobre
      od-core/HA). Prova em `--dryrun`: escolheu o `llama-server` (PID 1204) e
      nenhum protegido; serviço `enabled`/`active` com args conferidos no
      `/proc`. Sem `-N` (a unit roda com `ProtectHome=true`) e sem `-p`
      (`DynamicUser` só tem CAP_KILL) — motivos nos comentários do arquivo.
- [x] **SMART medido (07/12, smartmontools 7.4 instalado).** `/dev/sda`
      (SSD interno MV256GB): **PASSED**, 0 realocados/pendentes/não-corrigíveis,
      40 °C, 6.158 h, log de erros vazio. Bridges USB `0bc2:2036`/`0bc2:2320`
      **não repassam SMART** (`-d sat/sat,12/sat,16/usbjmicron/usbsunplus/auto`
      → *unsupported field*; `sdc` em `-d scsi` diz *Available* mas `-s on`
      não habilita e não há atributos). Medição indireta: sdb ext4 `clean`
      433 GB escritos, leitura 121–128 MB/s; sdc `clean`, 1.947 GB escritos,
      leitura 39–41 MB/s.
- [x] **`e2fsck` da MIDIA executado (07/12) — filesystem limpo.** Backup
      verificado em `/var/backups/od-midia-2026-12-07` (5.404 músicas +
      277 arquivos 3D, `diff -r` idêntico), containers parados e HD
      desmontada. `e2fsck -f -n /dev/sdb1` → **`EXIT=0` em ~20 s, nenhum
      erro**, superbloco `clean` e `Last checked` inalterado: o `error -5` de
      06/12 **não deixou inconsistência de metadados** (falha transitória de
      I/O/transporte, na janela da troca de porta às 11:23). Nada a corrigir
      com `-y`. Remontado: 5.404/277/414 arquivos intactos, azuracast com 513
      faixas, `/health` ok (37 checks), zero erro novo de kernel.
      **Risco registrado:** 92 dos 414 filmes (68,4 GiB) não têm segunda
      cópia. **Decisão do dono (07/12, 20:25): não fazer esse backup** — os
      arquivos ficam como estão, sem cópia de segurança. Se o `badblocks`
      acusar setor ruim, a correção (`e2fsck -cc -y`) roda com esse risco
      aceito e explícito.
- [x] **`discos_usb` agora enxerga EIO de metadados (07/12).** Dos 112
      eventos reais do `sdb1` em 06/12, os padrões antigos viam só 14 — as 97
      linhas `EXT4-fs warning (device sdb1) ... error -5 reading directory
      block` e a `JBD2: I/O error when updating journal superblock` passavam
      invisíveis. Dois padrões novos em `core/saude_host.py` (`EXT4-fs
      warning|error (device sdX)` e `JBD2: I/O error|Detected IO errors`):
      replay do boot `-1` agora dá **105 eventos, nível crit**; boot atual,
      0 (sem falso positivo). Regressões em `tests/test_saude_host.py`;
      `od-core` reiniciado, `/health` 37 checks.
- [x] **`badblocks` somente leitura na MIDIA — CONCLUÍDO 07/12 ~22:11,
      nenhum setor defeituoso.** `nice 19` + `ionice idle`, `-b 4096`,
      log em `/var/log/badblocks-sdb1-2026-12-07.log`: `Pass completed,
      0 bad blocks found. (0/0/0 errors)`, **EXIT=0** — superfície inteira
      (244.189.952 blocos ≈ 931 GiB) lida sem um único defeito, a 129 MB/s.
      Isto fecha o `error -5` de 06/12 como falha transitória de
      transporte, não dano físico — o `e2fsck -cc -y` preventivo perdeu o
      motivo. **Defeito achado e corrigido (08/12):** o wrapper
      `/var/tmp/badblocks_midia.sh` usava `$TOKEN`/`$CHAT` sem carregar o
      `.env` e rodou como root, então o resumo no Telegram não saiu;
      reenviado pelo caminho normal (`message_id 5507`).
- [x] **HDs movidas para USB 3.0 — FEITO 07/12, ganho de 2,5× medido.** As
      duas HDs foram para as portas azuis traseiras (5.000 Mbps cada) e o
      WiFi + Bluetooth para a azul da frente (480/12 Mbps, que é o teto real
      deles). Leitura do Arquivos: **39-41 → 99,5 MB/s** (início) e
      99,4 MB/s no meio do disco, com `dd iflag=direct`. O teto agora é o
      HDD, não o link. Nomes mudaram (`sdc` → `sdd`): fstab/udev por UUID.
      O ato de puxar o cabo acendeu o `discos_usb` por 30 min (events de
      `device offline`/`Aborting journal`) — alerta correto do reparo.
- [x] **Migração de filmes retomada com as guardas novas — RODANDO desde
      08/12 08:03.** Faltavam 159 arquivos (147 reencode de 63 G + 12 remux
      de 14 G); religada como unidade transiente `od-migracao-filmes`
      (`systemd-run --user --collect`, `Linger=yes`, `Nice=10`, I/O idle),
      que **sobrevive ao fim da sessão** — o processo anterior morreu no
      travamento de 07/12 04:58. Prova: PID 899791, `A Vida é Bela.avi`
      convertido em 365 s e descanso de 120 min iniciado; 420 G livres no
      destino para 76 G de cópia. Acompanhamento em
      `data/migracao_filmes/log.txt`; `--apagar-fontes` só com ordem do dono.
- [x] **Rádio: ficar ligada ou porteiro dormir/acordar?** — **DECIDIDO
      28/11 pelo dono: "rádio ligada, deixe como está"**. Nada foi mexido
      (nem bitrate), e o "porteiro" sai do plano: a medição mostrou uso real
      em 15 de 22 dias e custo de 4,5 CPU-h/dia. O texto abaixo fica como
      registro da análise.
      (pergunta do dono 28/11, **premissa revista na mesma noite com medição**) —
      custo real: **4,5 CPU-h/dia** (~17 % de 1 núcleo, **4,3 % dos 4 núcleos**),
      **355,8 MiB**, e o log do Icecast mostra **15 de 22 dias com sessões**
      (8,65 GB servidos; 373 do próprio painel/chat via tailnet + 5 do celular
      na LAN). Ligar/desligar custa ~3 ordens de grandeza menos CPU que um dia
      tocando — o preço de dormir é indisponibilidade, não joule. **Recomendação:
      deixar ligada** (e, se o objetivo for CPU, baixar 192 → 128 kbps). O
      porteiro só faz sentido se a decisão for reduzir custo a qualquer preço;
      nesse caso: processo mínimo sempre no ar que sobe a estação sob clique do
      painel, espera o mount e redireciona, + timer que para após N min com 0
      ouvintes (aceitando partida fria no 1º ouvinte e link direto sem resposta).
      Detalhes em `docs/AUDITORIA_USO_STACK.md`.
- [x] **Estacionar as ferramentas ociosas (~415 MiB)** (sugestão de 28/11) —
      **FEITO 30/11, ordem do dono "pare só 3":** `stop` em `stirling-pdf`,
      `it-tools` e `cyberchef`; o `flatnotes` (o caderno) **ficou ligado** a
      pedido dele. Medido ao vivo: **236,7 MiB de RAM liberados** (232,9 + 1,8
      + 2,0; imagens e volumes intactos, disco não muda). `/health` →
      `degraded` só com os 3 checks `tool_*` (não-crítico) e `flatnotes`
      `up`; notifier avisa ~2 min depois (cooldown 1/h). Religar: botão no
      `/admin`, `nomad_tools_restart` no chat ou `compose start <serviço>`
      (comando no `txt.txt`) — ida e volta provadas ao vivo. Efeito colateral
      restante: `stirling_*` e as actions do it-tools/cyberchef do chat
      respondem erro tipado enquanto estiverem paradas (`flatnotes_*`
      continua no ar).
- [x] **Aprovar em lote as faixas filtradas** — **FEITO 29/11** (pedido do
      dono). `aprovar_faixas()` na biblioteca move N faixas com **um** sync do
      pipeline (o `_ressincronizar` reindexa o acervo inteiro — antes seria um
      por faixa), recusa por faixa sem derrubar as outras e devolve
      `aprovadas`/`recusadas` com motivo. `POST`
      `/api/radio/quarentena/aprovar-lote` (400 `nada_selecionado`,
      `lote_grande_demais`, `nenhuma_aprovada`) e, na página, select de gênero
      + "✓ Aprovar as N filtradas" **só com filtro ativo** (o clique nunca
      aprova a quarentena inteira). Prova viva: lote vazio → 400, id
      inexistente → 400 sem mover nada, quarentena intacta em 30.
      `tests/test_radio_quarentena.py` **96 passed**, `test_api` **215** (156
      rotas), gate completo **5990 / 20 skipped / 0 failed**; restart verde
      MainPID 639488.
- [x] **Gênero por faixa dentro do lote** (sugestão de 29/11) — **RESOLVIDO
      29/11 pela decisão do dono: gravar o TCON no lote inteiro, sem select por
      faixa.** A causa não era o lote: `_mover_para_acervo` só movia a pasta e
      **não gravava o gênero na tag** — medido no acervo real, **27 das 30**
      faixas da quarentena estavam sem TCON, então o `atualizar_acervo.py`
      reclassificaria todas para "Outros" no ciclo seguinte e desfaria a
      escolha. Agora `_gravar_tcon()` escreve o TCON na aprovação (individual e
      em lote, um gênero por lote, best-effort com `tcon=false` explícito) e a
      página avisa quando a tag não foi gravada. O select por faixa fica fora:
      com a tag certa, lote misto continua sendo caso de dois lotes, e a tela
      não ganha mais um controle por linha. `test_radio_quarentena.py` **100
      passed / 4 skipped** (contrato no gate) e **9 testes de escrita real**
      rodando com o `.venv` (mutagen).
- [x] **Confirmar o lote faixa a faixa na tela** (sugestão de 29/11) —
      **FEITO 29/11:** o `confirm()` mostra a contagem e, depois do retorno, a
      tela lista o que ficou: painel `#qtLoteRecusadas` com nome, motivo em
      português, destino quando houver e botão **✎ Corrigir** que abre o editor
      da própria faixa (`qtIrParaFaixa`, que sai do filtro ativo se preciso).
      Chamado nos dois caminhos (sucesso e `nenhuma_aprovada`). Autoria:
      **Freebuff (Buffy)** (código de 12:46 na árvore), validado, registrado e
      publicado pela sessão seguinte. Provas: `test_radio_quarentena` **105**,
      focados **367**, gate completo **6050 passed / 16 skipped / 0 failed**;
      `node --check` rc=0; prova viva: lote com id inexistente → 400
      `nenhuma_aprovada` listando `recusadas`, quarentena intacta em 30.
      Sem restart, sem bump.
- [x] **Ordenar a quarentena por tamanho** (sugestão de 29/11) — **FEITO
      29/11:** `?ordenar=tamanho` em `GET /api/radio/quarentena`, com a ordem
      **no servidor** para conviver com `?motivo=`, sobreviver a recarga e
      continuar certa se a lista passar do teto (500). `ORDENS` no
      `radio_quarentena.py` (Padrão / Maior primeiro), ordenação por
      `(-bytes, nome)`, resposta com `ordenar` + `ordens` e **400
      `ordenar_invalido`** em chave desconhecida (mesma régua do filtro). Na
      página: chips `#qtOrdens` com rótulos do servidor, `qtOrdenar` que não se
      apaga ao trocar de motivo e status “· maior primeiro”. Provas:
      `test_radio_quarentena` **114** (9 novos), focados **329**, gate
      completo **6059 passed / 16 skipped / 0 failed**; prova viva com restart
      verde (MainPID 821454, `/health up 34 checks`, journal 0): 11,1 · 10,2 ·
      7,8 · 6,7 MB, `bytes` decrescente, `parecida&ordenar` 23 de 30, `xyz` →
      400. Sem bump.
- [x] **Mostrar o aquecimento no check `latencia`** (sugestão de 29/11) —
      **FEITO 29/11:** o detalhe passou a ser `p50=… p95=… alvos=… idade=…
      · aquecimento N descartada(s), pior X,Xms (<alvo>)`, no `up` **e** no
      degradado “p95 acima” (onde a amostra fria do probe aparecia como
      lentidão). Números lidos do que a sonda já grava
      (`serie.aquecimento`/`aquecimento_ms`); JSON antigo sem o campo diz
      `0 descartada(s)`. Antes: `p50=12.25ms p95=14.91ms alvos=2 idade=54s`
      (sem nenhuma menção); depois: `… · aquecimento 2 descartada(s), pior
      52.8ms (health)`. `test_io_monitor` **24** (4 novos), gate completo
      **6063 passed / 16 skipped / 0 failed**; restart verde MainPID 851365,
      `/health up 34 checks`, journal 0. Sem bump.
- [x] **Filtro por motivo na quarentena** — **FEITO 29/11** (pedido do dono).
      `GET /api/radio/quarentena?motivo=` com chave derivada do que o pipeline
      fez (`duplicada`, `parecida`, `sem_original`, `qualidade`), contagem de
      todos os motivos na resposta e chips em `#qtFiltros` no `/radio-pro`
      (só com total > 0). Motivo inválido → 400 com a lista de válidos. Prova
      viva: 30 faixas = 5 duplicadas + 23 parecidas + 2 sem original + 0 de
      qualidade. `tests/test_radio_quarentena.py` **85 passed**, `test_api`
      **215**, gate completo **6020 / 16 skipped / 0 failed**; restart verde
      MainPID 581572.
- [x] **Brief multi-IA apontava um checkpoint de dois dias atrás** (achado
      30/11, na retomada "leia iniciar") — **CORRIGIDO 30/11.** Causa medida:
      `_checkpoint()` só aceitava entradas com `estado_encontrado`, mas os
      turnos recentes registram `estado_medido`/`estado`/`feito` — então o
      brief (que TODA CLI recebe como fonte de estado) mostrava
      `retomada_leitura_iniciar_2026_11_28` (28/11 15:29) com o `session.json`
      já em 29/11 13:52. Correção: `retratos = (estado_encontrado,
      estado_medido, estado, feito)` e, no "em aberto", queda para
      `proxima_sequencia` — no brief textual e no JSON do painel. Provas:
      `tests/test_multi_ia.py` **13 passed** (2 novos: seleção por
      `updated_at` e exibição do retrato/próximo item); o brief real passou de
      `retomada_leitura_iniciar_2026_11_28` para
      `aquecimento_visivel_no_health_2026_11_29`, com o próximo item na linha
      "em aberto".
- [x] **Rodar o atualizador do acervo pelo painel** (sugestão de 29/11) —
      **FEITO 30/11:** botão **▶ Atualizar acervo** na seção “Rádio — acervo e
      cantores” do `/admin`, com o estado do último ciclo (enriquecidas de
      pendentes, reclassificadas, sync da estação e letras achadas/tentadas).
      `GET`/`POST /api/radio/acervo/atualizar` (mesmo gate da curadoria; sem
      rota nova de página) e `integrations/acervo_atualizador.py`, que dispara
      `tools/atualizar_acervo.py` em **processo separado** (o enriquecimento
      no Gemini leva minutos — não prende a thread do painel) e grava o
      resultado em `data/acervo_atualizador.json`, então a tela sobrevive a
      restart. Segundo disparo concorrente → **409 `ja_em_execucao`**; processo
      que morre sem gravar o fim é fechado como
      `processo_encerrou_sem_resultado` (a tela nunca fica presa em "rodando").
      Provas: `tests/test_acervo_atualizador.py` (19) + `test_api` **235**
      juntos; **gate completo 6040 passed / 23 skipped / 0 failed** (287 s);
      restart verde MainPID 2108704, `/health up 34 checks`, journal `-p err`
      0. **Prova ao vivo pelo endpoint**: POST respondeu **202** com
      `pid 2109343`, o segundo POST **409**, e o ciclo terminou em **4 min 13 s**
      com `pendentes_antes 0` (0 enriquecidas, `gemini true`), `movidas 0/503`,
      `sync true` e letras **2 achadas de 40**. Sem bump.
- [x] **`/health` degraded por uma única amostra da sonda de IO** (achado 29/11,
      na retomada "leia iniciar") — **CORRIGIDO 29/11.** Causa medida: o alvo
      `health` é gravado com `--series 5` (p95 ≈ máximo) e a primeira amostra
      depois da rajada de 20 concorrentes do próprio probe pagava a fila do
      servidor stdlib (1914,4 ms). Correção: `tools/monitor/io_probe.py` com
      `--aquecimento` (padrão **1**) — as requisições de aquecimento são
      executadas e descartadas da medição, com as latências registradas em
      `aquecimento_ms`; `--aquecimento 0` mantém o comportamento antigo.
      Prova viva: aquecimento do `health` em **50,71 ms**, 5 amostras com p95
      **13,48 ms**, e `GET /health → ok=true · up · 34 checks`.
      `tests/test_io_monitor.py` **19 passed** (6 novos).
- [x] **Prova periódica dos suplentes** — **FEITO 28/11:**
      `tools/monitor/sonda_suplentes.py` prova o `llama-server` (`/v1/models`
      com modelo carregado; `--gerar` faz 1 token — 19 s a frio) e o `kiwix`
      (`/catalog/v2/entries` com ZIM no catálogo, não só a porta aberta); sai
      com código 1 e avisa no Telegram só na transição, com estado em
      `data/suplentes_state.json`. Unit `od-suplentes.service`/`.timer` (1 h)
      instalada e provada: `ExecMainStatus=0`, `✓ llama (2 ms)`,
      `✓ kiwix: 14 ZIM (2 ms)`. `tests/test_sonda_suplentes.py` (28 testes).
- [x] **`versionCode` divergente no APK arm64 da 1.45.1** (achado 28/11, na
      deduplicação dos APKs) — **RESOLVIDO 28/11.** Causa medida: 4082 = 2082 +
      1000×ABI (arm64 = 2); o arm64 foi gerado 05:18:39 e o completo 05:20:18,
      ordem inversa do `app/build_apk.sh`, ou seja o par saiu de um
      `flutter build apk --split-per-abi` **manual sem**
      `-Pforce-version-code-ignoring-abi=true`. Correção: `tools/verificar_apk_versao.py`
      (novo, 9 testes) lê o `pubspec`, roda `aapt dump badging` e falha com a
      dica do offset; o `app/build_apk.sh` chama o verificador **antes** de
      publicar em `site/`. Prova viva: site 1.47.0+2085 passa (exit 0); arm64
      da 1.45.1 contra pubspec 1.45.1+2082 sai `exit 1` com `diferença +2000`.
- [x] **Aviso de ciclo que morre antes do fim** — **FEITO 26/11 02:2x:**
      `OnFailure=od-os-updater-falha.service` nas duas units do ciclo;
      `core.os_updater.avisar_falha()` (`--avisar-falha`) manda no Telegram o
      estado/resultado do systemd, as 3 últimas seções e as 6 últimas linhas do
      journal, e devolve `ok=false` se o canal cair. Fica em `/etc/systemd/system`.
      4 casos novos em `test_os_updater` (61 no arquivo).
- [x] **Log do último ciclo no painel do atualizador de SO** (sugestão de
      26/11) — **FEITO 26/11 02:10:** tabela "Quando · Seção · Resultado ·
      Detalhe" com as 5 últimas seções (`apt_update`, `apt_upgrade`,
      `fwupdmgr`, `reboot`), mais recente primeiro, detalhe escapado; render
      na função pura `soSecoesHtml` testada no node. Prova viva: status 200 com
      5 seções, `/admin` com `id="so-secoes"`, journal `-p err` 0.
- [x] **Publicar build do app com o card do atualizador de SO** (sugestão de
      26/11) — **FEITO 26/11 01:20:** release **1.47.0 / 2085** publicado em
      `site/` (aapt confirma versionName/versionCode, `/app/version` anuncia o
      mesmo sha256); gate completo 5767 passed / 16 skipped / 0 falha.
- [x] **Instalar os timers/units restantes que só existem no repositório**
      — **FEITO 26/11 02:3x:** as 12 units de `systemd/` estão instaladas (system
      + user) e agora há o verificador: `core/systemd_units.py` compara
      `systemd/*.service|timer` com `systemctl list-unit-files` (system e user),
      com cache de 5 min, e o check **não-crítico** `units_instaladas` foi para o
      `/health` (`12 unit(s) do repo instaladas`). Sem `systemctl` o check diz
      "indisponível" em vez de acusar o dono. 6 casos em `tests/test_systemd_units.py`.
- [x] **Botão "Aplicar atualizações" no painel do SO** (sugestão de 26/11) —
      **FEITO 26/11 01:47:** seção "Atualizador de SO" no `/admin` com resumo ao
      vivo e botão com **dupla confirmação** (a segunda avisa o reboot em +5 min).
      A aplicação vai pela unit root `od-os-updater-forcar.service` via
      `sudo -n` restrito a esse comando (`/etc/sudoers.d/od-os-updater`,
      `visudo -c` OK); a rota responde 202 e as 3 rotas deixaram de dar 503.
      Prova viva: status 200 (67 pacotes/51 firmwares), dry-run 200, unit
      `inactive` (nada aplicado por mim). `tests/test_painel_os_updater.py` 9 casos.
- [x] **Relatório de simulação completa do ciclo do SO** — **FEITO 26/11:**
      `python -m core.os_updater --relatorio` roda o `dry_run` e imprime resumo
      legível (pacotes e firmwares **por nome**, reboot previsto, erros) usando
      estado temporário — a simulação não polui as seções do painel. 2 casos
      novos em `test_os_updater`.
- [x] **Janela de aplicação do SO com prova de retorno** (sugestão de 26/11) —
      **FEITO 26/11:** `tools/validar_pos_reboot.py` + `systemd/od-pos-reboot.service`
      (oneshot no boot) conferem uptime, `/health`, 5 serviços, 2 timers,
      `/var/run/reboot-required`, kernel e 5 checks obrigatórios, gravam
      `data/pos_reboot.json` e mandam o veredito no Telegram. **Prova no reboot
      real de 02:36:** unit `enabled`, rodou 20 s após o boot, esperou 6,1 s o
      `od-core`, 5/5 serviços e 2/2 timers `active`, kernel 6.8.0-151,
      `reboot pendente: não`, Telegram enviado, `exit=0`. `/health` depois:
      ok=true com 34 checks. 5 casos em `tests/test_validar_pos_reboot.py`.
- [x] **`/health`: container subindo vira `starting`, não falha** — **FEITO
      26/11:** `HealthMonitor` ganhou janela de boot (padrão 300 s no launcher,
      `OD_HEALTH_JANELA_BOOT_S=0` desliga): `tool_*`/`mqtt` falhando dentro dela
      saem com `status: "starting"`, `transitorio: true` e não derrubam o
      agregado (lista `transitorios` no `/health`); o notifier ignora esses
      itens. Falha real continua derrubando na hora. 10 casos novos; restart
      26/11 com MainPID 61637 e `-p err` 0.
- [x] **2 testes de `test_websocket` falham na suíte completa por ordem** —
      **FEITO 26/11: gate em 0.** Causa raiz medida com um plugin que comparava
      o ambiente antes/depois de cada teste: `test_producao_passa_a_guarda_no_main`
      (em `tests/test_verificar_restauracao_pg.py`) roda
      `runtime.verificar_restauracao_pg.main()` em processo e, sem `TELEGRAM_*`
      no ambiente, esse `main()` chama `load_dotenv(.env)` — derramando
      `OD_ORCHESTRATOR_GRAPH=1`, `OD_CHAT_PROVIDERS` e `OD_IA_ORDEM` no
      `os.environ` da suíte. Com o grafo ligado, `process_stream` sai pelo
      `_process_stream_grafo`, que rende o rate limit como `done` e a resposta
      em um token só: exatamente o que os 2 testes (caminho direto) negavam.
      Corrigido nos **testes**: `load_dotenv` neutralizado no teste vazador +
      fixture autouse `_runtime_sempre_limpo` no `tests/conftest.py` que apaga
      o trio a cada teste. Gate **5772 passed / 19 skipped / 0 falha** (antes
      5770/19/**2**) e **0 vazamentos** com o mesmo plugin. Ver
      `docs/CHANGELOG.md`.
- [x] **Caminho do grafo e caminho direto divergem no protocolo de streaming** —
      **FEITO 26/11:** `_process_stream_grafo` e o caminho direto de
      `process_stream` em `core/orchestrator.py` agora compartilham
      `_executar_stream_llm()` (async generator com `provider.generate_stream`,
      fallback para `_generate_one`, anti-recusa e anti-falso-sucesso) e
      `_estado_de_tool_results()`:
      (1) tokens reais do LLM são encaminhados por `asyncio.Queue` em tempo
      real (em vez de resposta inteira em um `token`);
      (2) `rate_limited` e `llm_unavailable` no grafo emitem `{"type": "error",
      "message": "rate_limited" | "providers_indisponiveis" | ...}` e chamam
      `_finish()`, casando com o `case 'error'` de `app/lib/services/od_ws.dart`;
      (3) encerradas a dupla contagem de `_metrics.llm`/`fallback` e a dupla
      chamada de `_post_process` no grafo, além da ausência de `_record_terminal`/
      `_finish` nas rotas terminais (`datetime`, `quick`, `cache`, `action_intent`).
      7 novos casos em `tests/test_orchestrator_graph_integration.py`
      (`TestStreamingGrafoParidade`) cobrem os dois caminhos (`0` e `1`).
- [x] **`xdg-desktop-portal[-gtk]` falhando na sessão do usuário** — **FEITO
      30/11** (ordem do dono: *"aplique o mask"*): `systemctl --user mask` nos
      dois units + `reset-failed` do estado antigo. **Gatilho medido:** não é um
      timer — é o **Chromium headless do `network-watchdog`** (playwright,
      `tools/monitor/vigia_rich.py`) que pede `org.freedesktop.portal.Desktop`
      via D-Bus a cada ~15 min; daí o ciclo. **Prova viva (31 min, 14:51→15:22):**
      `journalctl --user -p err` desde o mask → **`-- No entries --`**;
      `systemctl --user --failed` → **0 units**; `is-enabled` → `masked` nos
      dois, `is-active` → `inactive`. Os dois ciclos reais do Chromium
      (15:02 e 15:17) agora falham **na hora**, em **1 linha prio 6 (info)** —
      `Activation via systemd failed … is masked` — em vez dos 90 s de timeout
      com `Failed to start` em nível err. Reverter: `unmask` dos dois units.
      Achado na
      retomada de 26/11 11:0x: `journalctl --user -p err` mostra os dois units
      `Failed to start` a cada poucos minutos desde 10:32 (portal de desktop
      da sessão gráfica). **Fora do alcance do `od-core`** (unit dele com 0
      entradas de err e `/health` ok=true), mas é erro recorrente do sistema:
      investigar dependência do portal (flatpak/snap/portal sem desktop
      completo) e decidir se desabilita os units ou arruma a sessão.
      **Causa medida em 30/11:** a máquina é **headless** —
      `xdg-desktop-portal-gtk` morre com `cannot open display:` (exit 1) e o
      `xdg-desktop-portal` espera 25 s por cada backend (`StartServiceByName …
      Timeout`) até o systemd matar por timeout (90 s), em ciclo de ~14 min;
      **nenhum flatpak instalado** (`flatpak list --app` vazio), então nada do
      OD depende de portal. Correção proposta (barata, reversível):
      `systemctl --user mask xdg-desktop-portal{,-gtk}.service` — some o erro do
      journal e o ~1,5 min de CPU/espera por ciclo. **Não aplicado: é mudança de
      sessão, precisa do ok do dono** (se ele um dia usar flatpak ou diálogo
      gráfico, `unmask` desfaz).
- [x] **Pós-reboot: não soar alarme com container ainda subindo** — **FEITO
      26/11:** `tools/validar_pos_reboot.py` ganhou carência própria para os
      checks de container/broker (`tool_*`, `mqtt`): depois de o `od-core`
      responder, relê o `/health` a cada 5 s por até **60 s** e só então fecha o
      veredito; se subiram, o relatório diz `containers: subiram em ~Ns` e o
      boot fica **🟢**. Falha real (banco, orchestrator, backup…) continua
      alarmando **na hora**, sem carência, e container que não sobe no prazo
      vira pendência explícita (`containers/broker ainda falhando: …`).
      `TimeoutStartSec` da unit 300 → 360 s. 4 casos novos (9 no arquivo).
      Contexto original: no boot de
      26/11 a checagem rodou 22 s depois do uptime e reportou `/health
      degraded` com 6 checks falhando (`mqtt`, `tool_kiwix`, `tool_flatnotes`,
      `tool_stirling_pdf`, `tool_calibre_web`, `tool_homebox`); os containers
      subiram em seguida e tudo ficou `up`. Resolve: esperar os containers
      (ou marcar esses checks como transitórios na primeira janela) para o
      veredito do boot separar "ainda subindo" de "quebrou".
- [x] **Estado do atualizador de SO no `/health`** (sugestão de 26/11) —
      **FEITO 26/11:** check não-crítico `os_updater` via
      `register_os_updater_health()`; lê o JSON de estado + reboot e conta
      pacotes/firmwares com cache de 30 min (apt list = 0,55 s medidos).
      Falhas → `ok=false`; reboot pendente → `degraded` com motivo. Prova viva:
      `/health` 200 com 33 checks e `os_updater` em 3,7 ms
      (`pacotes=67 firmwares=51 falhas=0 reboot_pendente=sim
      kernel=6.8.0-147-generic`).
- [x] **Restart do `od-core` para ativar o reconhecimento de segurança pelo chat**
      (sugestão de 25/11) — **FEITO 25/11 14:27:** MainPID 1768401, `NRestarts=0`,
      `/health` ok com 32 checks, journal `-p err` 0; prova viva `POST /message`
      "reconhece a segurança" → `fastpath:network_conhecer` em **29,1 ms**
      ("nada a reconhecer", fila vazia). Lote afetado 444 passed antes do
      restart.
- [x] **Instalar e ativar o timer do `od-os-updater` nesta máquina** (achado de
      25/11, pedido do dono no `txt`) — **FEITO 26/11 com `sudo` liberado:**
      units copiadas, `daemon-reload`, `od-os-updater.timer` **enabled +
      active** (próxima execução domingo 29/11 ~03:16). A instalação revelou
      dois defeitos corrigidos no mesmo passo: (a) a unit como estava
      (`User=alex` + `ProtectSystem=strict`) não escrevia em
      `/var/lib/apt`, `/var/lib/dpkg`, `/var/cache/apt`, `/var/log/apt` nem
      `/var/lib/fwupd` — 5/5 FALHA medidos numa unidade transitória; passou a
      rodar como root com `PrivateTmp` e devolve o estado ao `alex` no fim;
      (b) o `main()` não passava o notificador, então o ciclo das 03:00 rodaria
      em silêncio — `notificar_telegram()` + `EnvironmentFile=.env` entraram e
      o canal foi provado nos dois contextos. A ativação disparou o serviço
      uma vez (`Persistent=true`): respondeu `acao: aguardar`, nada instalado,
      nenhum reboot agendado. Continua aberto só isto: **aplicar agora**
      (67 pacotes + 51 firmwares, agenda reboot +5 min) é decisão do dono.
- [x] **Rodar a guarda de offsite junto do verificador semanal** — **FEITO
      26/11 03:4x:** o runner do `od-pg-restore.timer` agora chama
      `tools/checar_offsite_pg.py --json` na mesma rodada do restore
      (`verificar_offsite()` em `runtime/verificar_restauracao_pg.py`) e avisa
      no Telegram só quando é **DIVERGÊNCIA** (sha256 diferente, truncado,
      ausente). HD desplugada / snapshot pendente (`aguardando`/`ausente`)
      continuam sem alarme — ficam registrados como `provado: false`. Falha
      do próprio checador (sem JSON, timeout) também é divergência. Prova
      viva: dump `od-2026-11-25_0250.sql.gz` com sha256 idêntico no canal e
      nas 2 HDs (`offsite_ok: true`, sem mensagem). 7 casos novos no arquivo.
- [x] **Comparador de modelos lado a lado (P1 nº 8)** — **FEITO 26/11:**
      `core/comparador_modelos.py` manda o MESMO prompt em 2–4 modelos da
      cadeia do chat em paralelo (`asyncio.gather`) e devolve resposta +
      latência medida por modelo; falha/timeout de um vira campo `erro` sem
      derrubar os outros (teto por modelo, 90 s padrão). Rotas
      `GET /admin/comparador/modelos` e `POST /admin/comparador/comparar`
      (admin), seção "Comparador de modelos" no painel com cartões lado a
      lado e render puro testado no node. 19 casos novos; prova viva com
      groq 564 ms / gemini 2.625 ms / gemma-local 18.585 ms e parede de
      18,6 s (= o mais lento, não a soma) — o paralelo é medido, não suposto.
- [x] **Fechar o offsite físico do backup** (sugestão de 25/11) — **FEITO 25/11:**
      o dump `od-2026-11-25_0250.sql.gz` está com sha256 idêntico (`3bfaff1c…`) no
      snapshot das **duas** HDs (`snapshot_od-2026-11-25_0346/0347`) e dentro do
      tar `od-2026-11-25_0301.tar.gz` que o canal do Telegram recebeu; a **cópia
      do HD restaura** (`testar_restauracao_pg.py`: 14 tabelas/604 linhas, 0,17 s)
      e a guarda `tools/checar_offsite_pg.py` (14 testes) confere isso por sha256
      — `OFFSITE OK`, exit 0. Resta a mídia física fora do local (dono).
- [x] **Recalibrar o piso do RAG híbrido para poder ligar o I2 com evidência**
      (sugestão de 25/11) — **FEITO 25/11:** `tools/recalibrar_piso_hibrido.py`
      provou que nenhum par (score, overlap) separa (os falsos positivos são as
      nossas transcrições citando a pergunta do gate; comb 0,439/0,447 >
      relevante mais fraco 0,410) e mediu o piso **só-lexical 0,47** (pior
      irrelevante 0,447 + 0,023). Gate nos dois modos **8/8 · 0/8 · 6/6 · 2/2**
      (`TestCalibracaoHibrida`), resgates reais intactos (eval 0,636) — I2
      **ligado por padrão**, piso denso intocado.
- [x] **Hook de pré-commit com a trava de reescrita maciça** — **FEITO 18/11:**
      `tools/trava_reescrita.py` virou a fonte única da régua (o orquestrador
      passou a delegar nele) e `tools/instalar_hooks.sh` instala o hook
      `pre-commit` (caminho absoluto da ferramenta, fallback relativo, escape
      `OD_TRAVA_OFF=1`/`--no-verify`). 13 testes, inclusive commit real
      bloqueado e commit normal passando. Instalado neste repositório.
- [x] **Painel/`/health`: “IA trabalhando agora” e lote órfão visível** —
      **FEITO 18/11** no `/admin`: seção “IAs no projeto” + rota owner-only
      `GET /admin/estado-ia` (versão/HEAD × origin, checkpoint vigente, árvore
      suja, idade do último registro e P0/P1). Registro parado há > 6 h com
      árvore suja aparece em vermelho — o lote órfão de 15:19 teria aparecido.
- [x] **Testar a cascata até concluir com CLI real** — **FEITO 18/11:**
      `executar_sessao` com as CLIs reais Interpreter → OpenClaude e
      `executar_cli` de verdade: Interpreter falhou em **11,4 s** (exit=1, sem
      saldo OpenAI) e OpenClaude respondeu **OK em 9,4 s**; estado final
      `concluido/implantado`, `cli_usada=OpenClaude`, **20,9 s** no total e
      árvore sem alteração feita pelas CLIs. Falta medir quanto do brief a CLI
      usa de fato (prompt real + diff) — checkbox abaixo.
- [x] **Medir quanto do brief a CLI realmente usa** — **FEITO 18/11:** OpenClaude
      com o prompt real: brief = **2624 chars de 5083 (51,6%)**; só-leitura
      **4/4 campos corretos em 7,8 s** e **0 arquivo tocado**; com diff real
      **3/3 corretos em 35,2 s**, **1 arquivo novo/0 existente alterado**.
      Resultado no histórico de `docs/IAS_DISPONIVEIS.md`.
- [x] **Reverter o lote órfão que regrediu o `orquestrador.py`** — **FEITO
      18/11** com a ordem do dono ("faça"): `git checkout -- orquestrador.py`
      (de volta a 1654 linhas) + `rm soma.py`; `tests/test_orquestrador.py`
      voltou a **116 passed**. A trava `_reescritas_em_massa` (regra 24) passa
      a impedir a repetição dentro do orquestrador.
- [x] **Acompanhar o download da playlist do Raul Seixas até o fim** —
      **FECHADO 21/11:** a unidade `od-radio-lista-raul` terminou em 18/11
      23:38 com **19/19 lotes `codigo=0`, 0 falha, acervo 502 (+5 no último)**
      (`logs/radio_link_lista_raul_seixas.log`). Conferência de hoje: **502
      mp3 em `acervo/` = 502 linhas no `acervo.db`**, **0 caminho ausente**,
      **0 duplicata exata** (sha256 de todas as 502), `.m3u` regerados e
      **AzuraCast 504 = 502 faixas + 2 locuções** (`/api/station/nicky/files`).
      Raul Seixas: **1 → 141 faixas** no acervo. Sobra só a pilha de
      quarentena do pipeline (número e composição **remedidos na API em
      29/11**: **30 faixas** = 23 parecidas, 5 cópias exatas, 2 sem original,
      0 por qualidade/duração — a contagem caiu porque o dono apagou a Maçã e
      aprovou 11 do Raul; o retrato antigo de 38 com 25 "Ao Vivo" ficou
      desatualizado). Por desenho o pipeline não apaga nem adivinha, então o
      que sobra é decisão do dono (checkbox abaixo).
- [x] **Dono decide a quarentena do acervo (30 faixas)** — `revisar/`:
      aceitar como faixa própria as "Ao Vivo" do Raul (são gravações
      distintas, hoje fora da rádio) ou manter fora; `revisar/duplicadas/`:
      as cópias exatas que o pipeline manda o dono limpar; `reprovadas/`:
      os arquivos <60 s ou de bitrate baixo. Nada é apagado sem ordem. O
      `/radio-pro` já permite ouvir, ✎ corrigir, 🗑 apagar, filtrar por
      motivo e **aprovar em lote** as filtradas.
      **ENCERRADO — dono disse "quarentena já acabei" (07/12) e a verificação
      confirmou:** `revisar/` com **0 arquivos** (só a subpasta `duplicadas/`
      vazia), `reprovadas/` **0**, `limpar/` **0**, `radio_apagar_depois.json`
      `[]` (resumo `total: 0`, último envio 06/12); **"Ao Vivo" do Raul
      aceitas — 16 no acervo** (62 faixas "Ao Vivo" no total, todas na
      rádio); acervo **513 MP3s**. Nada apagado, nada pendente.
- [x] **Auto-registro de restart do `od-core`** — **FEITO 21/11:**
      `core/registro_restart.py` roda no boot do modo `all` e acrescenta uma
      entrada em `iniciar/session.json` (chave `restarts_od_core`, últimos
      **30**): PID, commit, branch, horário, host, modo, usuário e motivo
      quando `OD_RESTART_MOTIVO` está definido. Escrita com `flock` no próprio
      arquivo (append-only, atômica), idempotente por PID, nunca derruba o
      boot e não sobrescreve JSON ilegível. `OD_REGISTRAR_RESTART=0` desliga.
      7 testes em `tests/test_registro_restart.py`.
- [x] **Limpar os resíduos do lote da madrugada de 18/11 (Cline)** — fechado
      em 18/11 ~10:50 com **ordem do dono** ("encerrou por falta de crédito,
      cota diária acabou"): removidos **171 `gerado_*.py`** (7 commitados +
      164 não-rastreados; conteúdo medido antes: só marcadores `pronto` /
      `[AUTORIZACAO]`, gerados 09:08–10:30) e **`teste_orquestrador.py`
      (raiz)** (158 linhas, 0 `test_*`). Árvore medida depois: **0 não
      rastreados**; gate completo = **5382 passed / 19 skipped / 0 falha**.
- [x] **App por papel: 1 app com abas escondidas vs vários apps** — ideia do
      dono (15/11): "o APP está ficando complicado para os usuários… um
      usuário comum não precisa da aba admin; um familiar seria bom ter uma
      aba de botões para ligar as luzes, outra coisa que o comum não pode
      ter; o admin terá tudo". Recomendação do agente: **um só app com abas
      por papel** — o recorte já é do servidor (`user` = só leitura;
      `familia` = herda + a única escrita do lar `ha_device_control`;
      `admin` = `*`; `/auth/me` já devolve `role`), separar em vários apps
      triplicaria build/versionamento/política 9/9 sem ganho de segurança;
      entrega nova: aba **"Casa"** com botões data-driven (luzes/tomadas via
      `ha_device_control`) e filtro de abas no `OdHome` por `role`.
      **ENTREGUE 07/12** — o dono reafirmou a escolha (*"decidimos que a
      melhor escolha era abas escondidas"*) e ordenou *"pode fazer"*.
      **Filtro no `OdHome`:** seleção por **chave estável** de aba (o
      `initialIndex` virou `initialTab` — índice quebra quando o recorte
      muda a ordem); papel lido no `GET /auth/me` no boot. **admin** vê as
      9 de sempre + **Casa** (10) · **família** Chat·Painel·Rádio·
      Verificar·**Casa**·Config · **user** Chat·Painel·Rádio·Verificar·
      Config · **sem sessão** (401/403 = modo avançado) só Chat·Config ·
      papel fora do mapa cai em `user` (mesmo fail-safe do `_role()` do
      servidor). Enquanto o `/auth/me` não responde (5xx/rede) mantém o
      recorte do admin: as abas são **UX**, o **gate continua sendo do
      servidor** — enxugar a barra do dono por um 500 na leitura seria
      pior que uma aba a mais que o servidor nega na hora.
      **Aba "Casa"** (`app/lib/screens/casa_screen.dart`): lista luzes e
      tomadas com `ha_lights` e liga/desliga com `ha_device_control`
      respeitando a **confirmação de 2 passos do próprio servidor**
      (1ª chamada devolve `needs_confirmation` → diálogo → 2ª com os
      MESMOS params executa; chave user+entidade+ação, TTL 120 s), com o
      `user_id` vindo do `/auth/me` e **releitura do estado real** depois
      de cada comando (o servidor é a fonte de verdade; cancelar não
      executa nada). **Prova:** `flutter analyze` **No issues found**;
      `flutter test` **293 passed / 2 skipped** (10 novos: 4 da Casa —
      lista, 2-passos, cancelar, HA fora do ar — + 6 das abas por papel);
      APK **1.48.0+2090** publicado em `site/` (`aapt dump badging`:
      versionCode **2090** nos dois APKs) com o par 2089 arquivado em
      `backups/apk-v1.48.0-2089/` (rollback). Gate do servidor: **6343
      passed / 24 skipped / 0 failed**.
- [x] **Rádio: excluir música e liberar músicas de cantores bloqueados**
      (pedidos 2 e 3 do `txt.txt`, 17/11) — **ENTREGUE 17/11:**
      `integrations/radio_cantores.py` (listas `data/musicas_bloqueadas.txt` e
      `data/cantores_excecoes.txt`, `excluir_musica_do_acervo`, `eh_excecao`,
      `indesejado()` consultando a exceção antes do bloqueio) **mais** as 6
      rotas (`GET /api/radio/musicas`, `POST …/excluir`, `POST|DELETE
      …/bloqueadas`, `POST|DELETE …/excecoes`), a seção "Rádio — acervo e
      cantores" no painel `/admin` e o card "Curadoria do acervo" no
      `/radio-pro` (só o dono vê; 403 para conta comum). Gate 5347 passed e
      sandbox contra o acervo real sem alterar nenhuma faixa.
      **Sobrou um passo:** o `radio_link.py` ainda não recusa o download de
      faixa bloqueada — hoje o bloqueio impede o retorno pelo painel/página,
      não o pedido por link do YouTube (checkbox abaixo).
- [x] **`radio_link.py`: bloqueio de música vale no pedido por link**
      — **ENTREGUE 17/11 (regra corrigida no mesmo dia):** em **lista**,
      `_bloqueada_no_link()` analisa antes do download (título "Artista -
      Título" + pistas de canal/uploader, sem caixa/acento e com sufixo) e
      `_baixar_resto()` filtra o resto; lista toda bloqueada vira `rejeitada /
      musica_bloqueada`. Pedido **avulso** de faixa bloqueada baixa e entra na
      janela de decisão — o único bloqueio de download é o limite de
      tamanho/duração.
- [x] **Janela de decisão de 24 h (cantor ou música bloqueada)** —
      **ENTREGUE 17/11:** ao entrar faixa de cantor bloqueado **ou** de música
      bloqueada, o dono é avisado e tem `HORAS_DECISAO` (24 h) para permitir;
      permitiu → fica e vira exceção; sem decisão → `limpar_tocados()` apaga
      ao vencer o prazo (tocar não apaga mais). API `POST
      /api/radio/musicas/decisao`, bloco no painel e no `/radio-pro`. Gate
      5370 passed; +14 testes.
- [x] **Resumo diário das apagadas pela janela** — **ENTREGUE 17/11:**
      `resumo_diario()` lista só `motivo_fim=prazo` das últimas 24 h;
      `enviar_resumo_se_devido()` manda uma vez por dia após
      `OD_RADIO_RESUMO_HORA` (9 h) pelo timer; gate 5388 passed.
- [x] **Timer próprio da janela de decisão** — **ENTREGUE 17/11:**
      loop `radio-decisoes` no launcher checa a cada 60 s
      (`OD_RADIO_DECISOES_INTERVALO_S`) e roda vencimentos/lembretes em
      `to_thread`; gate 5382 passed.
- [x] **Lembrete de push 2 h antes do prazo** — **ENTREGUE 17/11:**
      `limpar_tocados()` manda "Faltam 2 h para decidir — rádio" uma vez
      por faixa (`lembrete_em`, env `OD_CANTORES_HORAS_LEMBRETE`); gate
      5379 passed.
- [x] **Push FCM ao entrar na decisão de 24 h** — **ENTREGUE 17/11:**
      `registrar_para_apagar()` avisa no celular na primeira marcação
      (data `origem=radio-decisao`); subprocesso do link monta o
      serviço sozinho; gate 5375 passed.
- [x] **Decisões da rádio no app Android** — **ENTREGUE 17/11 (1.45.1+2082):**
      card "Decisões pendentes (24 h)" no Painel (só admin) com prazo,
      quem pediu e os botões Permitir / Apagar já; `flutter test` 237
      passed / 2 skipped, APK publicado em `site/`.
- [x] **Excluir do acervo não bloqueia** — **ENTREGUE 17/11:**
      `excluir_musica_do_acervo(bloquear=False)` e a rota de exclusão só
      gravam em `musicas_bloqueadas.txt` com `bloquear: true` explícito;
      apagar para depois baixar uma versão melhor voltou a ser possível.
- [x] **Fechar o lote órfão da árvore (17/11)** — **ENTREGUE 17/11:** gate
      completo **5319 passed / 16 skipped / 0 falha** (210,60 s, exit 0) e
      `flutter analyze` 0 issues + `flutter test` **228 passed / 2 skipped**
      (antes do lote eram 223); commits por assunto publicados em
      `origin/master` e `od-core` reiniciado com prova viva. O lote era
      `radio_cantores.py`, `server.py` (reboot via `updater._reboot()`),
      `supply_depot.py` (staging), `tasks_screen.dart` (`{}` válido),
      `test_task_queue.py` e **10 arquivos de cobertura** — autor de origem
      não identificada (regra 23), registro completo no CHANGELOG.
- [x] **Curadoria do acervo também no app Android** — **ENTREGUE 17/11
      (1.46.0+2083):** tela "Curadoria do acervo"
      (`app/lib/screens/curadoria_screen.dart`) aberta pelo card novo do
      Painel (só admin, via `Navigator.push` — sem nona aba): busca no acervo,
      selo `bloqueada`/`cantor bloqueado`, excluir (com e sem bloquear),
      bloquear/desbloquear e liberar/tirar exceção de cantor bloqueado, tudo
      nas rotas `/api/radio/musicas*`. `OdApi` ganhou `OdMusicaAcervo`,
      `OdParMusica`, `OdCuradoria` e 6 métodos. 20 testes novos de app;
      `flutter analyze` 0 issues e `flutter test` **257 passed / 2 skipped**;
      APK publicado em `site/`.
- [x] **`/radio-pro` volta a mostrar a curiosidade da música** — **ENTREGUE
      17/11:** `site/radio-pro.html` ganhou `<div id="agoraCurio">` no card
      "Tocando agora" e `desenhaAgora()` pinta `t.curiosidade` (vazio quando a
      faixa não tem, sem placeholder). Teste novo em `tests/test_radio_pro.py`
      (58 passed) e rádio completo 216 passed. Sem restart (o HTML é servido
      do disco a cada requisição). Pedido do dono no `txt.txt` (17/11).
      Diagnóstico medido antes da correção: `grep -i curiosidade
      site/radio-pro.html` = **0 ocorrências**, enquanto `GET /api/radio/agora`
      já devolvia `tocando.curiosidade` por `integrations/radio_agora.py::
      curiosidade_da_musica()` (lê o `acervo.db` em modo ro e filtra o
      placeholder "curiosidade pendente") — o dado existia na API e a página
      nova não o exibia.
- [x] **Letra com tradução lado a lado para música internacional** —
      **ENTREGUE 17/11:** `integrations/radio_traducao.py` traduz pela cadeia
      de LLM do OD (Gemini → Groq → local) com cache em
      `data/radio_traducao.json` chaveado por artista|título + hash da letra
      (letra em português vira `JA_PT` e não mostra coluna); rota nova
      `GET /api/radio/pro/traducao` (rotas 137 → 138) e o card "Letra" do
      `/radio-pro` em duas colunas (empilha no celular). 25 testes novos em
      `tests/test_radio_traducao.py`; prova viva com "The Sound of Silence"
      → "Olá, escuridão, minha velha amiga". Pedido do dono no `txt.txt`
      (17/11: "letra de musica internacional poderia ter uma lista paralela
      com a tradução").
- [x] **Comparador de modelos lado a lado** — ideia trazida do GSN Offline
      (17/11): mesmo prompt no Gemini, Groq e Local ao mesmo tempo. **ENTREGUE
      26/11** (fila item 5): `core/comparador_modelos.py`, `GET
      /admin/comparador/modelos` + `POST /admin/comparador/comparar` e seção no
      `/admin`; timeout e falha por modelo isolados; prova viva com groq
      564,5 ms / gemini 2.625,4 ms / gemma-local 18.584,5 ms. Sem persistir
      comparações.
- [x] **Monitor de hardware do comparador (CPU/RAM)** — **FEITO 26/11:**
      `_ColetorHardware` em `core/comparador_modelos.py` amostra
      `/proc/stat` + `/proc/meminfo` a cada 250 ms durante cada chamada; o
      resultado leva média/pico de CPU, RAM usada, `ram_delta_mb_pico` e
      porcentagem da RAM do servidor, e o cartão do painel mostra embaixo do
      nome. Prova viva: groq 441,8 ms · CPU 10,9% (pico 11,2%) · RAM +0 MB;
      gemini 1.017,4 ms · CPU 12,4% (pico 20,2%) · RAM +8,1 MB; numa segunda
      rodada com o local: CPU média 33,7–36,4%, pico 52–56%, RAM +55,9 MB.
      **Ressalva documentada:** as chamadas rodam em paralelo, então o número
      é do servidor inteiro (como a máquina é compartilhada com o od-core,
      ele não isola o modelo).
- [x] **VRAM por modelo no comparador** — **FECHADO 08/12: imensurável e
      irrelevante hoje.** Medido: não há `nvidia-smi` nem GPU dedicada
      (`lspci` = **Intel HD Graphics 530**, iGPU que usa a RAM do sistema —
      não existe contador de VRAM) e o `llama-server` roda **sem `-ngl`**
      (arg linha: `-m …qwen2.5-coder-3b…gguf --ctx-size 8192 -t 4`), ou seja,
      **0 camadas em GPU**. Não há VRAM para medir porque o modelo não usa.
      **Critério de reabertura:** entrar GPU dedicada e subir o llama com
      `-ngl > 0`; o lugar da coluna segue sendo o `_snapshot()`.
- [x] Task Queue: manter as tasks **concluídas visíveis** na API com retenção
      limitada — **ENTREGUE 14/11** (histórico em `completed/`, poda automática,
      `OD_TASK_QUEUE_KEEP_COMPLETED=200`)
- [x] Task Queue: expor `queue_depth`, `workers`, `dead_letter` e as métricas
      no `/health`/painel — **ENTREGUE 14/11: bloco `task_queue` no `GET
      /health` (fila, executando, workers, dead letter em disco, retenção
      `concluidas/keep` e contador `pruned`), fora do cache de 8 s, mais check
      `task_queue` não-crítico no HealthMonitor (degradado com workers parados
      ou dead letter); 5 testes novos em `tests/test_task_queue.py`**
- [x] Task Queue: avaliar ligar em produção com **1 worker** e medir o custo
      real (CPU/RAM) — **ENTREGUE 14/11: `OD_TASK_QUEUE_ENABLED=1` e
      `WORKERS=1` no `.env`; ocioso ligado 3,20% CPU / 231 MB vs 3,65% /
      226 MB desligado (+5,1 MB), rajada de 50 tasks 14% CPU / 68 ms por
      task, retry real com dead letter em 6 s, e action de LLM longa
      (105 s) custando 0,23% de core na fila — o custo é do modelo. A
      "por uma semana" virou contínuo: fila ligada desde 14/11**
- [x] Task Queue: mostrar o **histórico de concluídas no painel/app** — **ENTREGUE
      14/11: bloco "Tarefas (Task Queue)" no `/admin` e aba "Tarefas" no app,
      com status, tentativas, duração, resultado/erro, filtro, retry e apagar;
      Python 4678 e flutter 223 verdes**
- [x] App: **publicar o APK com a aba Tarefas** — **JÁ ENTREGUE; verificado e
      fechado em 14/11 ~17:50 a pedido do dono.** O item nasceu desatualizado:
      o release `a1f362a` (14/11 13:22) já tinha bump + `app/build_apk.sh` +
      publicação. Prova: os 2 APKs de `site/` (build 13:07) são
      **1.45.0+2081** (aapt2), a aba está **dentro do binário** (`Tarefas`×3,
      `listTasks`, `tasks_screen` em `libapp.so`), o `sha256` do
      `GET /app/version` bate com o arquivo, não há mudança em `app/` depois
      do build e `flutter analyze` 0 issues + 223 testes verdes reexecutados
      em 14/11.
- [x] Task Queue: **criar tarefa pelo painel/app** — **ENTREGUE 14/11:
      painel `/admin` (HTML/JS `tqCriar` + select de actions do catálogo +
      payload JSON + botão Enfileirar) + app aba Tarefas (botão ＋ chama
      `OdApi.createTask`) + endpoint `POST /admin/tasks` valida action/payload
      e responde 201 com task em `pending`; SSE `task_created` repete o id;
      fila desligada = 503 legível. Commit `da19eb3`, testes: task_queue 27
      + api 202 verdes**
- [x] App: usar **SSE** (`/admin/tasks/events`) na aba Tarefas em vez do polling
      de 5 s — **ENTREGUE 14/11:** `streamTasks()` + `OdTaskEvent` no `OdApi` +
      `TasksScreen` com `_assinar()`/`_sseCaiu()`/`_aplicar()` (mesmo contrato do
      Downloads); indicador `📡 ao vivo (SSE)` / `↻ consultando (5 s)`; fallback
      polling 5 s + reconexão 15 s; testes flutter 223 verdes. Painel `/admin`
      JÁ USAVA SSE (`tqSse` emite `task_created`/`task_started`/
      `task_completed`/`task_failed`/`task_retried`/`task_dead_letter`).
- [x] Task Queue: **filtro/paginação por data no histórico de concluídas** — **ENTREGUE
      14/11:** `list_tasks(sort_by_finished=True)` no `TaskQueue` + `?sort_by_finished=1`
      no `GET /admin/tasks` e SSE; app `TasksScreen` com toggle
      `Ordenar por conclusão` (ícone 🕒/⏱️) que recarrega a lista; concluídas/falhas/
      dead_letter ordenadas por `finished_ts` desc, pendentes/rodando por prioridade/
      `created_ts`. Testes: flutter 223 + Python 229 verdes. Commit `ce643a2`.
- [x] Task Queue: métricas de retenção no `/health` (quantas concluídas em
      disco, quantas podadas por ciclo) — **ENTREGUE 14/11 (§15): bloco
      `task_queue` traz `completed_on_disk/keep_completed` e o contador
      `pruned` acumulado, fora do cache de 8 s**
- [x] Detector de recusa "etiqueta de log" refazendo quase toda resposta do
      dono — **11 em 14/11** (5 em 13/11, 4 em 12/11; 7 seguidas às
      15:28–15:32), cada uma com 2 chamadas de LLM e 4–8 s: medir falso
      positivo do gatilho v1.15.0 (caça a etiqueta em qualquer posição) e
      relaxar (14/11, §18) — **ENTREGUE 14/11 (§20): etiqueta só NO INÍCIO
      refaz; no meio sem frase de recusa só limpa (`limpa_etiquetas_resposta`,
      7 pontos); em recusa a resposta fica crua p/ o cache banir; prompt
      proíbe a etiqueta na resposta — prova pós-restart com 0 refazs**
- [x] Query Router não persiste: load falhou (`Ran out of input` = pickle
      vazio), re-treina com **26 exemplos** e o save falhou
      (`cannot pickle '_thread.lock'`) → recomeça do zero a cada boot —
      consertar ou desligar (14/11, §18) — **ENTREGUE 14/11 (§20): causa
      raiz reproduzida (tokenizer era método vinculado → pickla o extrator
      com `threading.Lock`); `tokenizar_pt` de módulo + `_dump_atomic`;
      teste de persistência real (boot sem re-treinar) e prova viva
      `Query Router model loaded` sem bootstrap**
- [x] Autoconhecimento fastpath: pergunta sobre os **próprios papéis e
      capacidades do OD** deve responder do CÓDIGO
      (`core/security/permissions.py` / `capabilities.py`), não do LLM
      frio — em 14/11 15:42 o OD respondeu "operator/developer/auditor/
      service account/guest", papéis que **não existem**, e ainda declarou
      "Estado verificado" (14/11, §19) — **ENTREGUE 14/11 (§20): action
      `role_list` (126) + intenção com menção obrigatória ao OD + permissão
      user/familia; prova viva `fastpath:role_list` em 28,9 ms com os 5
      papéis reais**
- [x] F1: fazer o `execute_parallel` executar as actions reais do registry, com
      timeout por ferramenta (hoje o `process()` responde actions pelo fast
      path e o grafo só orquestra conversa) — **ENTREGUE 10/11: nós `select_tools` e `execute_parallel` no grafo usam `execute_action` do orchestrator**
- [x] F1: `RetryPolicy` por nó para falha transitória de LLM/action, sem
      reexecutar o pipeline inteiro — **ENTREGUE 10/11: políticas padrão + `OD_RETRY_<NÓ>` no motor do grafo; ver §21 da transcrição**
- [x] F1: consumir `pending_human_input` de verdade no chat (pausa + aprovação
      do dono) usando `retomar()`, hoje só testado no motor — **ENTREGUE 10/11: `retomar_turno_humano` no orchestrator + `_pending_human_loop` + `_handle_human_loop_decision` no Telegram bot; 11/11: duplicata que sombreava o método foi removida, a retomada roda `human_loop` + `post_process` e a **origem foi ligada** — `select_tools` pausa ações sensíveis (`OD_HUMAN_APPROVAL_ACTIONS`, padrão: escritas no Google) com `pending_human_input`, e o `sim` executa a action no resume; 4 testes em `test_orchestrator_graph_integration.py`. 11/11: `ha_device_control` e `google_calendar_create` foram unificados no mesmo human_loop (com alvo/`quando`), pulando a confirmação de 2 passos interna via contextvar — +3 testes**
- [x] RAG: avaliar cache de embedding de documento (evitar reembeddar o mesmo
      texto após restart) — **FEITO 28/11:** já existia (o store persiste
      `vector_json` e o `sync()` compara o sha do conteúdo), faltava PROVA e
      sobrava desperdício. Provado em `tests/test_rag.py::TestCacheDeEmbedding`
      (3 casos, contando chamadas do provider): sync sem mudança e **restart**
      com store novo no mesmo diretório não embedam nada; só o chunk alterado
      reembeda. Corrigidos no caminho dois desperdícios reais: **(a)** o bloco
      de `add_many` do `sync()` estava **duplicado** (gravava duas vezes por
      sync); **(b)** `_listar_namespace()` listava órfãos com
      `search(ns, "")`, pagando **um embedding por sync** — agora usa
      `VectorStore.list_docs()` (leitura pura, 2 testes em `test_vector.py`)
- [x] Rádio: testar de verdade pelo chat (entregue em 10/11, nunca exercitada
      no chat real) — **FEITO 11/11 14:20: "ligar a radio" → `route=action_intent`,
      `fastpath:radio_play`, 1,49 s, stream no ar (`status=tocando`)**
- [x] Rádio: **formatador próprio para `radio_play`/`radio_stop`** — **JÁ EXISTE:**
      `_formata_radio` (intents.py:1616) trata `radio_play`, `radio_stop`,
      `radio_volume`, `radio_status` com respostas PT-BR amigáveis (emoji,
      volume, PID, hint). O roteamento via `format_intent_result` já direciona
      para este formatador. Testado ao vivo 11/11.
- [x] Bluetooth: pareamento falha com `AuthenticationFailed` usando PIN `0000`
      (o adaptador recusa o PIN padrão; investigar e documentar o PIN real)
      — **INVESTIGADO E TESTADO 08/12: não é PIN, é o dongle.** O journal de
      10/11 mostrava agente ausente (`No agent available for request type 0`) e
      um agente Python quebrado (`RequestPinCode() missing 1 required positional
      argument: 'pin'`), mas a **prova real** foi feita hoje com o celular do
      dono (`3C:38:24:D2:45:4B` "Celular Alex", `LegacyPairing: yes`, classe de
      smartphone): `pair` com agente `KeyboardDisplay` registrado devolveu
      `AuthenticationFailed` em ~1 s, **sem nenhum prompt de PIN**, e o kernel
      registrou `Bluetooth: hci0: hardware error 0x2d` no mesmo segundo. Dongle
      `0a12:0001` clone, `bcdDevice=3164`, sem strings USB, **HCI 2.0** (sem
      SSP/BLE), sem A2DP/HFP e `pulseaudio` inativo. `Pairable` ligado só para o
      teste e devolvido a `off`; nada pareado. Procedimento e números em
      `docs/ARCHITECTURE_v2.md` §4.4.
      **Resolução (regra 31):** não é mais pendência — virou **compra**.
      `/compras` #1 (adaptador 4.0+/5.x, chip real); com este
      controlador nenhum PIN pareia.
      — **08/12: investigação fechada, premissa derrubada.** Não existe PIN do
      adaptador: o PIN é do **aparelho** e quem o informa ao BlueZ é um agente
      D-Bus. Journal de 10/11: `new_auth() No agent available for request type
      0` + `device_request_pin: Operation not permitted` (sem agente) e, às
      22:27, `Agent /test/agent replied with an error: TypeError:
      PairingAgent.RequestPinCode() missing 1 required positional argument:
      'pin'` (agente Python quebrado) → o `AuthenticationFailed` é consequência
      disso. Hardware medido: dongle `0a12:0001` clone, `hci0`
      `00:15:83:2D:51:89`, **HCI 2.0** (sem SSP/BLE), BlueZ 5.72,
      **`Pairable: no`** e sem UUID de A2DP/HFP, `pulseaudio` inativo. Regra de
      pareamento e limites do dongle em `docs/ARCHITECTURE_v2.md` §4.4.
      **O que falta é físico:** o teste com o celular na mão (`pairable on` +
      `agent KeyboardDisplay` + PIN do aparelho). Se falhar mesmo com agente, o
      limite é o controlador 2.0 — aí a saída é dongle 4.0+/5.x, não outro PIN.
- [x] Chat: o core só tinha `gemma-local` (qwen2.5-coder-3b) na cadeia de LLM
      — **ENTREGUE 11/11: cadeia `gemini,groq,local` via `OD_CHAT_PROVIDERS`,
      `GeminiProvider`/`GroqProvider` em `core/llm.py`; local por último**
- [x] Chat: enxugar o prompt/contexto para o Gemini caber na cota gratuita —
      **FECHADO 30/11 COM MEDIÇÃO: não há o que enxugar.** Premissa já revista em
      17/11 (a cota é por **requisição**, 20/dia, não por byte) e o ganho real
      virou latência. Medido agora no journal do `od-core`, **42 prompts reais**,
      só rotas com LLM: **min 3.139 · p50 5.036 · máx 6.565 chars** — ou seja
      ~780 a ~1.640 tokens contra a janela de **8.192** tokens que o
      `orcamento_janela` já usa (`janela_do_modelo`, histórico fatiado por turnos
      e por orçamento). E a latência não está no prompt: **groq 0,9 s** no turno
      real de 14:06 (6.417 chars); o **31 s** do local é geração do 3B, não
      leitura do contexto. Cortar texto daqui só tiraria guardas.
      **O que este item ACHOU e foi corrigido:** o bloco `Motor real` dizia que
      **toda** resposta vinha do Qwen local e mandava negar nuvem — verdade em
      01/10, mentira desde 14/11 (`groq,gemini,local`): o modelo repetia a
      história errada quando o Groq respondia. Reescrito em
      `agents/nicky_virthy/personality.py` para a verdade da cadeia (Groq/Gemini
      na nuvem, Qwen `llama-server` de reserva), mantendo **a proibição de
      inventar modelo** que os testes fixam (`test_motor_real_*`). System prompt
      **3.157 → 3.118 chars**; `test_personality` + `test_identity` **35
      passed**. Sem bump e sem restart.
- [x] Chat: incluir OpenAI na cadeia automaticamente quando as chaves tiverem
      saldo (hoje as duas dão `429 no credits remaining`; teste de crédito no boot)
      — **FEITO 28/11:** `runtime.launcher.openai_com_credito()` faz uma sonda
      de 1 token (`OD_OPENAI_CREDITO_TIMEOUT_S`, padrão 8 s) e só inclui o
      provider se a chamada voltar; 429, rede fora, timeout ou resposta vazia
      = fora da cadeia, com warn (nunca derruba o boot).
      `tests/test_launcher_openai_credito.py`: **8 testes** (sonda + cadeia)
- [x] Chat: cota do Groq visível/alertada no `/health` — **ENTREGUE 14/11:
      check não-crítico `llm_quota` no `/health` (30º check) lista TODOS os
      providers com `pct_used` e degrada quando algum passa de
      `OD_QUOTA_ALERTA_PCT` (padrão 80%) ou esgota; limite do Groq provisório
      500 ajustável sem código via `OD_QUOTA_GROQ_LIMIT` (quando um 429 real
      bloquear, ajustamos para o valor verdadeiro medido); prova viva no
      serviço reiniciado: `llm_quota: gemini 0% (0/20); groq 0% (0/500);
      openai 0% (0/100)`**
- [x] Pesquisa web: criar action de busca ("pesquise na internet …" hoje cai
      no LLM e ele recusa alegando não ter internet) — é a queixa literal do dono
      em 11/11: "não está pesquisando" — **ENTREGUE 14/11: `web_search`
      (DuckDuckGo lite) no catálogo E ligada à intenção do chat (`core/intents`
      reconhece pesquise/busque/procure + veículo + conector); prova viva
      1,05 s / 0,74 s com 5 resultados reais; sem fonte, degradação honesta**
- [x] Pesquisa web nos papéis `user`/`família` — **FEITO 14/11 (commit
      13ac90d): `web_search` na lista do papel user (família herda); prova viva
      com conta comum: 1,00 s no papel user e 0,68 s no família, resultados
      reais; `mapa_forca_consulta` segue só do dono**

> Turno de 11/11 14:25 (registro da regra 21): sugestões mostradas e não
> escolhidas → "colocar o Gemini como 1º provider do chat", "criar action de
> pesquisa web" e "formatador de radio_play/radio_stop" — todas já estão como
> checkbox acima; nenhuma perdida.

> Turno de 14/11 10:05 (registro da regra 21): sugestões mostradas e não
> escolhidas → "liberar a pesquisa para família/user" (feita neste turno),
> "provar account comum no chat" e "medir o acerto do cache exato" (checkbox
> do cache exato já aberto). Nenhuma perdida.

> Turno de 14/11 09:45 (registro da regra 21): sugestões mostradas e não
> escolhidas → "expor a pesquisa web para família/user" (checkbox novo de
> `web_search` nos papéis), "provar a fila com um job real" (checkbox da Task
> Queue) e "medir o acerto do LLMCache exato" (novo checkbox abaixo). Nenhuma
> perdida.

- [x] Cache exato: medir o hit rate do `LLMCache` no uso real — **MEDIDO
      14/11: 12/113 = 10,6% (30 dias; 13,6% nos últimos 7); cada hit custa
      10,4 ms contra 33,5 s do LLM (p50). Potencial do semântico no tráfego
      real: 0 acertos extras em 0,95, 0,90 e 0,85 (24 mensagens elegíveis;
      70% do tráfego é comando e nunca deve ser cacheado). Conclusão: manter o
      exato; semântico não paga o investimento com a amostra atual**

> Turno de 14/11 16:10 (registro da regra 21): sugestões mostradas e não
> escolhidas → "ligar a fila em produção com 1 worker", "criar tarefa pelo
> painel/app" e "SSE na aba Tarefas do app" — as três já têm checkbox neste
> backlog/bloco da fila. Nenhuma duplicada, nenhuma perdida.

> Turno de 14/11 09:15 (registro da regra 21): sugestões mostradas e não
> escolhidas → "ligar a `web_search` à intenção de pesquisa" (já no bloco do
> lote / checkbox de pesquisa web), "decidir e ligar o I1 medindo o impacto"
> (checkbox I1 da Semana 9-10) e "provar a Task Queue com um job real" (novo
> checkbox abaixo). Nenhuma perdida.

- [x] Task Queue: **ligar em produção** — **LIGADA em 14/11** com
      `OD_TASK_QUEUE_WORKERS=1`: custo medido com `/proc` (ocioso 3,20% CPU /
      231 MB; rajada de 50 tasks reais 14,03% CPU, +0,1 MB, 68 ms/task, p50 de
      execução 0,7 ms; retry real com dead letter em 6,01 s). Achado e
      corrigido no caminho: o `task_queue` nunca chegava ao `APIConfig`
      (503 permanente). 52 registros de teste removidos no fim. Custo com action
      de LLM longa (fila sandbox + llama-server real): task de 600 tokens levou
      105 s, com **312% de 1 core no llama-server** e **0,23% no processo da
      fila**; com 1 worker, task curta atrás de uma LLM de 14,9 s esperou
      14,5 s — action longa serializa a fila (avaliar 2 workers para LLM). O gate também
      acusou o pool do RAG no limite (alvo na 24ª posição): `TOP_K_CANDIDATOS`
      24 → **32**, medido com grid (600 células válidas, 8/8 + 8/8 + 6/6)
- [x] Task Queue: **task concluída some da API** (achado de 14/11) — **ENTREGUE
      14/11: histórico em `queue_dir/completed/`, visível no `GET`/lista, com
      `OD_TASK_QUEUE_KEEP_COMPLETED` (200) e poda automática das mais antigas;
      prova em sandbox e gate 4677**

> Turno de 14/11 08:30 (registro da regra 21): sugestões mostradas e não
> escolhidas → "fechar o lote pendente (gate, commits, push, restart)",
> "remover a duplicata de `_task_queue_or_503` e testar a Task Queue" e
> "ligar a `web_search` à intenção de pesquisa" — as três já estão no bloco
> "Lote de 13/11 fora do registro" e nos checkboxes de R1/pesquisa web.
> Nenhuma duplicada.

> Turno de 11/11 15:35 (registro da regra 21): o texto exato das 3 sugestões
> não foi persistido (são cartões efêmeros) — o que ficou registrado é o que o
> próprio turno declarou em aberto, virando os checkboxes abaixo.

- [x] Chat: **reservar 20 req/dia do Gemini** — **ENTREGUE 14/11:** `QuotaTracker`
      em `core/resilience.py` rastreia uso diário por provider (padrão: gemini=20,
      groq=1000, openai=100, demais=ilimitado); persiste em `data/llm_quota.json`;
      `_provider_tem_quota()` no Orchestrator pula provider sem cota antes de
      tentar; `record_usage()` registra sucesso; `reserve()` permite reservar
      para rotas prioritárias; providers desconhecidos têm cota ilimitada (não
      quebram testes). Commit `ddf7b88`.
- [x] Chat: expor o **status dos disjuntores** (aberto/fechado + reativação) no
      `/health` — **JÁ ENTREGUE:** check `circuit_breakers` no HealthMonitor
      (14/11, §15) mostra `llm:groq/gemini/gemma-local` com estado, falhas,
      limite e tempo de recuperação. Exemplo: `3 fechados — llm:groq:fechado
      (falhas=0/5,rec=30s); llm:gemini:fechado...` (não-crítico, degrada se
      algum aberto).
- [x] Chat: `llm_cache` ainda pode servir resposta inventada de **conversa
      comum** (o guarda atual só bloqueia comando de action) — **ENTREGUE 17/11:**
      `_resposta_do_cache()` valida na LEITURA com as guardas atuais e apaga a
      entrada inválida (vira MISS), no cache exato e no semântico; o aviso
      "⚠️ Não executei nada" saiu do cache; 7 testes novos
      (`TestCacheDeConversa`), gate verde, sem bump. Medido no cache vivo: 4 de
      144 entradas passaram a ser recusadas (1 invenção de agenda + 3 avisos).
- [x] Anti-falso-sucesso: `_FAKE_ACTION_RES` só cobria agenda/compromisso —
      **ENTREGUE 18/11:** conhecendo a saída real da rota de ação
      (`intents._formata_radio`: `📻 Rádio tocando (volume 50%).`,
      `🔊 Volume da rádio: 20%.`, `📻 Rádio parada.` — nunca "com sucesso"),
      a regex ganhou (a) participíos de mídia/casa na construção "… com
      sucesso" e (b) `volume definido/ajustado para N%`. Medido no cache vivo
      (145 entradas): **3 novas recusadas**, todas invenções de fato
      ("Radio ligada com sucesso", "Volume definido para 20%"); nenhuma
      resposta legítima da rota foi recusada (teste cobre os formatos reais).
      Fica de fora, por falta de evidência: afirmação de estado sem "com
      sucesso" ("Radio ligada.") — pode ser leitura verdadeira.
- [x] Chat: `llm_cache` não guarda resposta de modelo local — **testado e
      descartado em 17/11:** sem evidência de erro (as invenções reais foram
      de nuvem) e derruba o cache normal (`test_second_identical_message_hits_cache`).
      **DESCARTADO 28/11:** paredes de cache para modelo local prejudicam mais
      do que protegem; reabrir só com caso real de palpite do 3B cacheado.

> Turno de 12/11 09:35 (higiene de 11/11 publicada): sugestões mostradas e não
> escolhidas → "tapar os buracos de intenção" e "resolver o `Saída:
> desconhecido` do `radio_status`" entraram como checkbox abaixo; "implantar a
> stack OTel" já existe como item de infra na Semana 1-2 (não duplicado).

- [x] Intenções: tapar os buracos de casamento ("qual o uso de disco" → `None`,
      enquanto "quanto de espaço livre no disco" → `disk_usage`) — **FEITO 12/11:
      disco/memória/cpu aceitam uso/ocupa/cheio/disponível/quantos; e a action
      de disco deixou de ser NEGADA pelo escopo (`SCOPE_EXEMPT_ACTIONS`)**
- [x] Rádio: `radio_status` responde "Saída: desconhecido" — **JÁ CORRIGIDO:**
      `_formata_radio` (intents.py:1647-1659) só mostra "Saída:" se
      `volume_sink` existir no retorno da action; `radio_status` (actions.py:1738)
      só inclui `volume_sink` se `pactl get-sink-volume` funcionar — caso
      contrário omite a linha. Teste: `test_intents.py` cobre radio_status
      parado/tocando.

> Turno de 12/11 10:00 (intenções de disco/memória/cpu): sugestões não
> escolhidas → "auditar as demais actions contra o gate de escopo" e "corpus de
> frases reais do dono na suíte de intenções" entraram como checkbox abaixo;
> "sink do radio_status" já estava registrado, não duplicado.

- [x] Segurança: auditar as demais actions de leitura contra o gate de escopo —
      **FEITO 12/11: as 122 actions × 3 papéis; a do disco era a única negação
      indevida. `tests/test_scope_audit.py` virou rede de regressão**
- [x] Segurança: **política de `/tmp` e fechar o bypass** — **JÁ IMPLEMENTADO:**
      `caminho` e `origem` em `_PATH_PARAM_KEYS` (scope.py:81) + `/tmp` em
      `allowed_roots` por padrão no `ScopeEngine` (scope.py:145-148) quando
      usa raiz padrão do projeto. `stt_transcrever` e `filebrowser_envia` agora
      passam pelo gate de escopo; `/tmp` permitido automaticamente. Se caller
      passar `allowed_roots` explícito, `/tmp` NÃO é adicionado (política
      restritiva). Testes: `test_scope_audit.py` inclui as duas actions.
- [x] Intenções: **corpus com frases reais do dono** — **ENTREGUE 18/11:**
      `tests/test_corpus_frases_dono.py` (32 testes): 13 frases verbatim, cada
      uma com o arquivo de `iniciar/` onde está registrada (o próprio teste
      confere que a frase está lá — corpus não vira invenção), params
      semânticos (`city`, `moeda`, `volume`), 2 frases de conversa que o fast
      path não pode sequestrar e as etapas de `datetime`. Crescer = acrescentar
      a frase nova + a origem.

> Turno de 12/11 10:22 (auditoria de escopo): sugestões não escolhidas →
> "decidir a política de /tmp e fechar o bypass do escopo" virou checkbox
> abaixo; "sink do radio_status" e "cota/disjuntores no /health" já estavam
> registrados.

- [x] Segurança: **decidir a política de `/tmp` e fechar o bypass** — **DECIDIDO/
      IMPLEMENTADO 14/11:** `/tmp` permitido por padrão no `ScopeEngine` (raiz
      padrão do projeto); `caminho`/`origem` em `_PATH_PARAM_KEYS`. Se
      `allowed_roots` explícito, `/tmp` não é adicionado (restritivo). STT e
      FileBrowser funcionam com `/tmp` por padrão; política restritiva sob
      controle do caller.
- [x] Segurança: **documentar os tipos de usuário do sistema** (pendência
      nº 14 de 13/12) — **ENTREGUE 14/12: `docs/TIPOS_DE_USUARIO.md`.**
      Medido no código: **6 papéis** (`admin` dono/`OD_API_KEY`, `familia`,
      `user` default, `agent`, `router`, chat `anonymous`) em
      `core/security/permissions.py::DEFAULT_ROLE_PERMISSIONS` +
      resolvedor `_role()` (`server.py:6371`) + coluna `users.role`
      (`auth.py`, allowlist `("user","familia")`) + Security Layer em
      `mode="strict"` (`runtime/launcher.py:1274`). Os papéis que a
      pendência supôs e **não existem**: `guest`, `api`, `scheduler`,
      `radio_listener` (§6 do documento). Autoconhecimento: action
      `role_list`.

> Turno de 19/11 14:55 (retomada "leia iniciar", lote do Vigia da Rede):
> sugestões não escolhidas → as três abaixo (regra 21).

- [x] **Fechar o lote do Vigia da Rede que está na árvore** — **FEITO 19/11**
      com a ordem do dono ("assuma e feche"): diff revisado (papéis, formatadores,
      rotas com `_require_admin`, bloqueio como escrita sensível), CHANGELOG +
      este TODO + `iniciar/`, **gate completo 5510 passed / 19 skipped / 0
      falha**, commit e restart verde com prova viva (`/admin/vigia` 200,
      `/health` ok=true, fast path "reconhece o dispositivo" sem LLM). O alerta
      agora diz se o aparelho está conectado, quando foi visto e onde responder.
      Implementação de origem desconhecida (achada pronta na árvore); fechamento
      por Freebuff (Buffy).
- [x] **App reexibia notificação antiga ("Decisão de 24 h" de prazo vencido)** —
      **FEITO 19/11:** o servidor estava limpo (loja vazia, nenhum push do
      título desde 18/11); quem republicava era o app
      (`onMessageOpenedApp.listen(show)` e `getInitialMessage()` → `show`).
      Só o foreground (`onMessage`) exibe localmente agora; toque/abertura
      consomem o evento sem reexibir. `flutter analyze` 0 issues e
      `flutter test` **257 passed / 2 skipped**. Falta só o próximo APK.
- [x] **Cascata de CLIs em ordem de melhor resultado (ordem do dono 19/11)** —
      **FEITO 19/11:** `tools/medir_cascata_ias.py` mediu as 13 CLIs com o
      mesmo prompt (`logs/medicao_cascata_ias.json`): Kilo (modelo novo
      `kilo-auto/free`) e Agy no topo, depois OpenClaude, Cline e as falhas
      por fail-fast. Freebuff segue fora **por modo** (só `login`/`doctor`;
      TUI no stdin) e entra em 1º assim que tiver headless. Também corrigidos
      o conflito de flags do Codex e o `--skip-trust` do Gemini.
- [x] **Provar a restauração do backup do Postgres** — **FEITO 19/11:**
      `tools/testar_restauracao_pg.py` sobe um cluster temporário (sem
      superusuário, sem tocar no `od`), restaura o dump de 19/11 02:50 e compara
      as linhas com os blocos `COPY` do próprio dump: **14 tabelas, 589 linhas,
      0,17 s**;      `tests/test_restauracao_pg.py` 4 passed. O offsite físico
      continua pendente (é outra perna da entrega).
- [x] **Verificação semanal da restauração com aviso no Telegram** — **FEITO
      19/11:** `runtime/verificar_restauracao_pg.py` + `systemd/od-pg-restore.
      {service,timer}` (domingo 03:30, `Persistent`), silêncio no sucesso e
      aviso com a saída do restore na falha; estado em
      `data/pg_restore_verificacao.json`. Prova viva: unit **success/0** em
      3,5 s, 14 tabelas/589 linhas, 0 temporário residual; 6 testes novos.
- [x] **Vigia da Rede na aba do app (Flutter)** — **FEITO 19/11:** card do
      Vigia no Painel (admin-only, best-effort) com os pendentes e os botões
      **Reconhecer** e **Bloquear** na própria tela do alerta; usa as MESMAS
      rotas `/admin/vigia*` do painel/chat (`_require_admin`), bloqueio com
      diálogo de confirmação e recarga do card após a ação. Modelo mostra
      estado (conectado/fora/sem informação), "visto há…" e desde quando está
      pendente. `flutter analyze` 0 issues, `flutter test` **264 passed /
      2 skipped** (7 novos em `app/test/vigia_rede_test.dart`), gate Python
      **5523 passed**. APK **1.46.1+2084** gerado e publicado em 19/11 e
      **instalado pelo dono em 21/11** — lote encerrado.
- [x] **P1 nº 6 — modo colapso declarado** — **FEITO 21/11:** última P1
      aberta da revisão de 17/11. `core/colapso.py` conta falhas seguidas de
      nuvem (3 por padrão) e declara o colapso; o orquestrador tira a nuvem da
      cadeia nos dois caminhos (normal e streaming), a resposta ganha o prefixo
      "⚡ modo colapso — respondendo só com a IA local" e o `/health` degrada com
      o motivo. Declaração manual (`colapso acao=ligar`) sobrevive à volta da
      nuvem; a automática é revogada após 2 sondas TCP OK. Action `colapso`
      (catálogo 131 → 132); 17 testes novos em `tests/test_colapso.py`.

- [x] **Homebox em uso: inventário físico real** — **FEITO 21/11** (pedido do
      dono: *"o que temos guarde no homebox"*): o cliente ganhou `local`,
      `fabricante`, `modelo`, `serie` (local vira entidade de tipo Location;
      modelo/série pelo PUT completo) e a action nova `homebox_locais`
      (catálogo **129**). Cadastradas **9 peças em 2 locais**:
      **Nicky — Servidor** (OptiPlex 3040 i5-6500, SSD 256 GB, dois Seagate
      Expansion 1 TB por série, Raspberry Pi 4, ESP-01S+DHT22) e
      **Energia — Fase 1** (Felicity FLA12100 comprada, Attiv 1500 VA BI por
      série, PWM 30 A), com as regras de ouro do plano solar nas notas. Fonte
      do plano: `txt.txt` (21/11) + medição da máquina (`hostnamectl`,
      `lsblk`, `lscpu`, `free`).
- [x] **Preço da Bambu Lab A1 e pastas de `analise/` compactadas** — **FEITO
      04/12** (autor: Freebuff/Buffy; pedido: *"Hoje no mercado livre o valor da
      bambu lab a1 combo é de 4306... depois compacte as pastas de dentro de
      analise para eu arquivar na hd externa"*). Homebox: item `Impressora 3D
      Bambu Lab A1 Combo` com `purchasePrice` **0 → 4.306** (referência
      Mercado Livre em 04/12/2026) e nota corrigida; inventário segue 20 itens
      e o total vai de **R$ 3.842 → R$ 8.148**. Compactação: `zip` não existe
      na máquina, então `zipfile` do Python gerou 6 `.zip` em `analise/`
      (`Bateria LiFePo`, `Conversa Meta`, `HDs`, `Impressora Bambu Lab A1`,
      `No Break`, `Servidor Dell`) — **230 entradas, 261.777.058 B (~249,6
      MiB)**, todos verificados com `testzip()`; compressão baixa (~2%) por
      ser quase tudo JPEG/MP4. Pastas originais intactas (regra 22), nada
      apagado: os zips estão prontos para o dono copiar para a HD externa.
- [x] **HD externa recém-conectada diagnosticada** — **FEITO 04/12** (autor:
      Freebuff/Buffy; pedido: *"acabei de conectar a hd externa. analise ela
      agora"*). HD `sdd` ("Generic External" USB) = **APPLE HDD TOSHIBA
      MK5065GSXF**, 500 GB, 5400 rpm, serial `23COCOEHT`; particão única NTFS
      `/dev/sdd5`, rótulo **Projeti**. **Não monta:** `ntfs3` → `failed to read
      volume at offset 0x0`; `ntfs-3g` → `Failed to read of MFT, mft=6 ... I/O
      error`; kernel → `Aborted Command` / `Data phase error` / `UNC at LBA
      6293577`. Região **2.811–3.300 MiB** (área da `$MFT`) com **395 de 501**
      blocos ilegíveis e, após o primeiro erro, o drive para de responder em
      qualquer LBA até ciclo de força. SMART `PASSED` com `Current_Pending_Sector
      = 36` e `ATA Error Count = 940`. Leitura feita **somente-leitura** em
      container Docker com `ntfs-3g` (imagem auxiliar removida); **nada escrito,
      copiado ou apagado**. Consequência: a HD **não serve** para arquivar os 6
      zips (261.777.058 B) — usar `sdb1` (MIDIA, ~753 GB livres) ou recuperar o
      disco com `ddrescue` + `chkdsk /f`.
- [x] **6 zips de `analise/` arquivados na HD MIDIA** — **FEITO 04/12** (autor:
      Freebuff/Buffy; pedido: *"Copie os 6 zips de analise/ para a HD MIDIA
      (sdb1) e verifique a integridade no destino"*). Destino
      `/home/alex/dados/arquivo_analise_2026-12-04` (sdb1 `MIDIA`): **6 arquivos /
      261.777.058 B (249,7 MiB) / 230 entradas**, copiados com `rsync -a`. Depois
      de `sync`: SHA-256 origem = destino nos 6, `testzip()` ok nos 6 e 230
      entradas conferidas — **TUDO OK**. Originais mantidos em `analise/`
      (regra 22). A HD Projeti ficou fora por defeito de leitura.
- [x] **Pastas originais de `analise/` apagadas** — **FEITO 04/12** (autor:
      Freebuff/Buffy; pedido: *"Apague as pastas originais de analise/ agora que
      os zips estão arquivados e verificados na MIDIA"*). Antes de apagar, o
      destino foi reconferido (6/6 SHA-256 iguais, `testzip()` ok, 230 entradas).
      Removidas as 6 pastas com `rm -rf`: **267.070.606 B (~254,7 MiB)**. Agora
      `analise/` tem **só os 6 zips** (261.777.058 B / 249,7 MiB). Remoção
      irreversível, autorizada pelo dono; a cópia verificada está na MIDIA.
- [x] **`analise/` esvaziada — arquivo só na MIDIA** — **FEITO 04/12** (autor:
      Freebuff/Buffy; pedido: *"Remova os 6 zips de analise/ também, deixando a
      pasta vazia e o arquivo só na MIDIA"*). Antes de remover, comparação zip a
      zip com a MIDIA: SHA-256 igual nos 6, `testzip()` ok, mesmas entradas.
      Removidos 261.777.058 B (249,7 MiB) de `analise/`, que agora está **vazia**;
      os 6 zips existem **só** em `/home/alex/dados/arquivo_analise_2026-12-04`.
      Remoção irreversível, autorizada pelo dono.
- [x] **Saúde das HDs conferida e 2ª cópia dos zips** — **FEITO 04/12** (autor:
      Freebuff/Buffy; pedido: *"prossiga"*). `sdb1` (MIDIA) e `sdc1` (Arquivos):
      ext4 **clean**, sem erro de FS, 753 GB e 96 GB livres, `dmesg` sem erro para
      os dois. **SMART indisponível** nas duas (bridge USB Seagate não repassa ATA;
      só com SATA). Criada a 2ª cópia em `/mnt/Arquivos/arquivo_analise_2026-12-04`:
      SHA-256 MIDIA == ARQUIVOS nos 6, `testzip()` ok, 261.777.058 B de cada lado,
      230 entradas — **TUDO OK**. `analise/` segue vazia.
- [x] **HD Projeti relida na porta USB nova** — **FEITO 04/12** (autor:
      Freebuff/Buffy; pedido: *"troquei a porta usb da hd"*). Mesmo `sdd`
      (APPLE HDD TOSHIBA MK5065GSXF, serial `23COCOEHT`, `sdd5` NTFS
      **Projeti**, início no setor 2.111). **SMART voltou a funcionar** com
      `-d sat`: `PASSED`, `Current_Pending_Sector` **42**,
      `Reallocated_Sector_Ct` 0, `UDMA_CRC` 4, 35 °C, `ATA Error Count
      951→960` — o erro novo (`UNC at LBA 6.359.114`) corresponde a **3.104,0
      MiB** da partição. `ntfs-3g -o ro` **ainda não monta** (`mft=6`,
      `FILE_Bitmap`). Leitura: **133–147 MiB** com 15 falhas em 200 MiB; a
      varredura grossa falha em cascata a partir de **3,0 GiB**, mas **com
      pausa de 12 s** após cada erro a faixa **3.000–3.600 MiB** só falhou em
      **3.072 / 3.100 / 3.104** e a segunda passada em 3.072–3.116 MiB deu
      **9 ok / 3 falhas** — dano **esparso**, não uma faixa de dezenas de GiB.
      Velocidade: 26 MB/s (1 MiB isolado), 8,8–22,4 MB/s (sequencial).
      **Nada escrito, copiado ou apagado.** Próximo: autorizar `ddrescue` para
      imagem em `/home/alex/dados` (≈466 GB, 8–15 h) ou `chkdsk /f`/SATA.
- [x] **Nova HD externa "Oficina" analisada** — **FEITO 04/12** (autor:
      Freebuff/Buffy; pedido: *"pronto, outra HD agora"*). `sdd` = Seagate
      **ST9160314AS** (160 GB, serial `6VCL0TAM`, bridge ASMedia ASM1153E),
      `sdd1` NTFS **Oficina** (`782CDBA82CDB6024`). Monta em `-o ro`: 149 G,
      **85,7 G usados (58%)**. SMART `PASSED` **mas desgastado**:
      `Reallocated` **292**, `Pending` **21**, `Offline_Uncorrectable` **21**,
      `Reported_Uncorrect` **12.189**, `ATA Error Count` 12.619, **10.160 h**,
      `Load_Cycle` **169.118**. Varredura de **150 amostras: 0 falhas**.
      Conteúdo: **66.345 arquivos / 85,4 GiB** — `SO` 35,55 GiB (VMs e ISOs),
      `Programas` 22,61 GiB, `Servidor` 14,20 GiB, `Local` 13,07 GiB.
      `Oficina.txt` é índice `dir /s /b` de 24/03/2025 (defasado).
      **Nada escrito, copiado ou apagado.** **Pendência:** 3 `ntfs-3g` órfãos
      em estado D (montagem dupla) seguram o lock do volume — só saem com
      reboot; inventário feito com `ntfsls`/`ntfscat`. Sugestão: copiar os
      85,7 GB para a MIDIA; não usar como cópia única.
- [x] **Inventário, próximo passo:** acrescentar o que entra da Fase Nicky
      (cabos 16 mm/fusível/terminais em dez/26, inversor 12 V→127 V 600 W em
      jan/27, painel 100 W DIY em fev/27) e a casa 24 V quando forem
      comprados — hoje o Homebox só guarda o que o dono já tem.
      **VIRou COMPRA 24/12** (regra 31; opção A escolhida pelo dono):
      plano datado movido para `/compras` #6–9 (datas planejadas em
      21/11, confirmar com ele) e **gatilho exato** — quando a peça chegar:
      (1) `homebox_criar` no local **Energia** (tags `energia`/`solar`,
      tipo/ficha com modelo e série); (2) atualizar a linha em
      `/compras` com data/modelo/valor (⚪); (3) nada de pré-cadastrar
      peça que ainda não existe (inventário = só o que o dono tem).
      **01/01/2027:** o plano da Fase Nicky agora está consolidado em
      `conhecimento/planos/ENERGIA_OFFGRID_SERVIDOR.md` (planejamento mora
      em `conhecimento/planos/`, regra 34).
- [x] **Compras de `analise/` catalogadas no Homebox** — **FEITO 04/12**
      (autor: Freebuff/Buffy; pedido: *"leia tudo que esta para analise...
      guarde essas informações no homebox"*). Análise medida: **230 arquivos /
      256 MB** (225 imagens, 2 zip, 2 txt, 1 mp4) em 6 pastas; lidos os 2
      transcritos do WhatsApp com a Meta AI, os 9 prints do Mercado Livre e as
      fotos de etiqueta/produto. Compras confirmadas: **Dell OptiPlex 3040 SFF**
      (R$ 2.099, 19/03/2026), **Felicity FLA12100** (R$ 1.699, NF 57180,
      24/11/2026), **Bambu Lab A1 Combo** (série 03900D5C1505432, NF 10216,
      05/03/2026, preço não consta), **Attiv 1500 VA** (já cadastrado) e **12
      unidades de armazenamento** (2 Seagate Expansion 1 TB + 10 HDs antigos de
      20–500 GB). Homebox **9 → 20 itens**, 10 locais, 15 → 18 tags, total
      **R$ 1.743 → R$ 3.842**; 11 criados, 4 atualizados sem duplicar, nada
      apagado. As 134 capturas de `Conversa Meta` são anexos do chat (compras
      consideradas, config do Meta/WhatsApp, terminal, conta de luz), não
      inventário; os 3 prints do Attiv 1200 VA são referência de preço. Ficou
      de fora: cases externos (GY 2,5" e Satellite 3,5") e peças impressas
      (Medalha/Crâmio) — não são compras; entram se o dono quiser. **Segurança:**
      a pasta tem login do Facebook com campo de senha, conta de energia com
      endereço/CPF, NF com CNPJ e IDs do app Meta — nada foi copiado para
      arquivo rastreado, Telegram ou Homebox; o destino dos arquivos é decisão
      do dono (regra 7).
- [x] **Alerta de memória sob pressão e de disco USB caindo no `/health` e no
      Telegram** (nasceu do travamento de 02/12) — **FEITO 02/12** (autor:
      Freebuff/Buffy): `core/saude_host.py` lê `/proc/meminfo` + PSI e o
      journal do boot atual (`journalctl -k`, janela de 30 min, cache 60 s);
      checks `memoria`/`discos_usb` no `/health` e sondas
      `memoria:pressao`/`disco:usb:<dev>` no notifier. Limiares: RAM
      disponível < 8%/4%, PSI avg10 >= 25%/50%, swap >= 85%/95%. Prova:
      **23/23** no teste novo, gate **6213 passed / 17 skipped / 0 failed**,
      leitura real verde (51% RAM, 26% swap, PSI 0%). Resolve o ponto cego do
      sdc caindo 3× sem ninguém saber e da memória apertada antes do
      congelamento.
- [ ] **Jellyfin: servidor de vídeos da casa** (ordem do dono 07/12: *"vamos
      montar o Jellyfin, mas não agora, coloque no TODO"*) — montar serviço
      `od-jellyfin` no `docker/tools-compose.yaml` (porta 8096 medida livre),
      volumes `:ro` das pastas de vídeo (leitura só — nada escreve no disco
      do dono), metadados/capas em `/home/alex/omegadrakon-tools/jellyfin`
      (fora do HD Arquivos, que está em 92%) e `/dev/dri` mapeado para VAAPI
      na Intel HD 530 do i5-6500 (QuickSync: `/dev/dri` com `card1` +
      `renderD128` medidos em 07/12). **Bibliotecas a definir com o dono**
      antes de montar (ele vai explicar melhor a organização): duas pastas
      `Filmes` — `Midia/Filmes` 69 G (89 vídeos: Brasil/Chaplin/Mazzaropi/
      Sagas) e `Arquivos/Temp/Filmes` 454 G (339 vídeos: Clássicos/DC/
      Marvel/Mazzaropi/Sagas, com Mazzaropi e Sagas nos DOIS lugares) —,
      `Temp/Series` 239 G, `Temp/Documentarios` 11 G, `Temp/Shows` 7,5 G +
      `Temp/Clipes` 7,1 G e o pessoal `Temp/Nicoly` 31 G + `Temp/Alex` 1,7 G.
      Pontos medidos a considerar: 8 GB RAM (4,1 livres — 1 transcode de
      cada vez), i5-6500 de 4 núcleos, `h264`/`hevc` em todos os 89+339
      vídeos dos dois Filmes (24 HEVC direto no cliente moderno), nomes de
      arquivo com ano já no padrão do scraper (`Joker (2019).mkv`).
      **[x] Filmes 100% transformados (verificação nº 17 de 13/12, fechada
      14/12):** `tools/migrar_filmes.py --dry-run` → *"pendentes agora: 0
      (feitos: 481)"*; fonte só com os 481 marcadores `.migrado`; unidade
      `od-migracao-filmes` encerrou em 11/12 21:19. O pipeline real é
      `tools/migrar_filmes.py` (não `core/media_processor.py` — não
      existe). Só falta o dono definir as bibliotecas (item acima).
      **[~] Resto de Temp para Mídia (15/12/2026):** ordem do dono
      (*"do mesmo jeito que fez com os filmes"*). `tools/migrar_temp.py`
      criado (mesmo pipeline; 1395 arquivos: mover 201 = 101 G · remux 475
      = 108 G · reencode 696 = 87 G · lado a lado 23; 0 quebrados);
      unidade transiente `od-migracao-temp` rodando desde 05:05:39 (PID
      2215640, fase mover), estado em `data/migracao_temp/`. Fontes viram
      `.migrado`; `--apagar-fontes` só com ordem do dono.
      **[~] 31/12/2026 — medido: a migração parou no boot de 27/12 03:26
      (unidade transiente encerrada); 1245 prontos, 150 pendentes (149
      reencode = 31 G + 1 remux). Retomada às 03h45 com a mesma unidade
      (PID 1490281, ritmo de 30 min); 2 origens corrompidas até 03h48
      (`Clipes/.../Rihanna ft. Calvin Harris - We Found Love.mp4`, 139 KB,
      h264 inválido; `Series/Agente 86/Temporada 03/S03Ep22 - Operação
      ridiculo.mp4`, VP8 com `File ended prematurely`, 21,1 s lidos de
      1.463 s) — preservadas, não bloqueiam o resto.**
      **[~] 31/12/2026 — configuração feita (ordem do dono, bibliotecas
      aprovadas):** wizard concluído pela API (pt-BR/BR, `StartupWizardCompleted=true`)
      e 7 bibliotecas criadas (`POST /Library/VirtualFolders`): Filmes
      (`movies`), Séries (`tvshows`), Documentários (`movies`), Shows
      (`musicvideos`), Clipes (`musicvideos`), Infantil (Nicoly) (`movies`),
      Pessoal (Alex) (`homevideos`) — usuário/senha padrão da OD (regra 28,
      valores não escritos). Scan da biblioteca rodando em segundo plano
      (~86% às 04h22; 208 Movie parciais às 04h23). Conferência do dono:
      http://192.168.0.205:8096.
      **[~] 31/12/2026 — acesso externo e menu (ordem do dono: "não estou
      em casa, liberece acesso externo, crie link no menu"):** Jellyfin
      publicado pelo Funnel do Tailscale na porta 10000
      (`tailscale funnel --bg --https=10000 http://127.0.0.1:8096`) →
      https://nicky-server.tail1b1f51.ts.net:10000 (HTTPS; 443 e
      8443/8446 intactas). Provas: `/System/Info/Public` 200 por busca
      externa (Jellyfin 12.4.0, wizard true), `/web/` 200, login pela URL
      pública 200 admin=true e WebSocket público abriu com `Authorization`.
      Item `Mídia (Jellyfin)` (🎬) no menu do painel entre `Marketplace` e
      `Rádio (AzuraCast)`, cor `azul`, em `NOVA_ABA`; 5 testes focados
      passaram.
      **[~] Serviço instalado (24/12, ordem do dono *"apenas instale o
      jelly"*):** `od-jellyfin` no ar pelo `docker/tools-compose.yaml`
      (imagem pinada `jellyfin/jellyfin:12.4` — versão 12.4.0 medida no
      log; boot limpo em 8,7 s, health **`healthy`**, HTTP **302 → `web/`**
      nos binds `127.0.0.1` e `192.168.0.205:8096`, `/dev/dri` com
      `card1`+`renderD128` **dentro** do container (VAAPI ok), ffmpeg 8.1.3
      com `h264_vaapi`/`hevc_vaapi`, mem 2 g, volumes **`:ro`** de
      `/media/midia` (Midia) e `/media/temp` (resto de Temp) — nada escreve
      no disco do dono, config em `omegadrakon-tools/jellyfin`; 177 testes
      do compose verdes). **Ainda falta (nº 8 segue aberto):** o dono
      definir as bibliotecas e rodar o wizard inicial em `:8096`.
      **[~] 31/12/2026 — dono conferiu o acesso externo e confirmou que
      funciona.** Resta a migração Temp→Mídia terminar (147 pendentes, ~3–4
      dias) e **unir os pedaços de vídeo** (61 grupos / 251 arquivos `ptN` /
      20,5 GB — Documentários, Filmes e Nicoly; `ffmpeg concat -c copy`, sem
      reencode) depois da migração — ordem dele: *"quero juntar"* (veio do
      nº 7 em 31/12).
      **[~] 01/01/2027 — nº 8 foi para o FIM da fila (ordem do dono:
      "número 8 também depende do término da migração, vai para o fim"):
      migração medida no turno — 1312 feitos / 83 pendentes (82 reencode
      20 G + 1 remux), unidade `od-migracao-temp` ativa desde 31/12 03h45,
      ritmo ~1 arquivo/30 min → ~2 dias.**

- [ ] **Canal "sem internet" DENTRO do APK (ideia do dono, 08/12 —
      *"quem sabe no futuro adicionamos essa função sem internet no apk pra não
      precisar de vários programas"*)** — o app passaria a receber os alertas da
      LAN sem depender do app ntfy separado. Hoje o APK **já** recebe via FCM
      (`core/push.py`, provado: `Push enviado enviados=1 falhas=0`) e o ntfy é
      a via que sobrevive à queda do link (od-core → container → LAN → celular);
      o que se discute é embutir essa via no OD. **Possibilidades a medir
      quando for discutido:** (a) WebSocket persistente do app contra o
      `od-core` + foreground service (custo: bateria/restrições do Android 12+,
      e não avisa se o `od-core` estiver morto); (b) **UnifiedPush** — o próprio
      ntfy é distribuidor, o APK recebe push do sistema sem FCM (mantém
      dependência de um app distribuidor, mas ele é único e genérico);
      (c) polling agressivo em background (Android adormece a janela).
      **Prós:** um app só, canal offline sem instalar nada extra. **Contras:**
      tudo exige isenção de bateria igual à do ntfy hoje, e nenhum dos caminhos
      cobre "servidor desligado" (continua sendo o item nº 1 da lista — segundo
      nó).       **Estado:** ideia anotada a pedido do dono; discutir as
      possibilidades antes de qualquer implementação.

- [x] **Vigia no segundo nó (Raspberry Pi 3B): primeiro serviço do cartão
      novo** — **ENTREGUE 20/12 (70ª parte):** `od-vigia.service` no Pi
      (`/opt/od-vigia/vigia.py`, fonte em `tools/monitor/vigia_pi.py`, unit
      `tools/monitor/od-vigia.service`); testa `http://192.168.0.205:8000/` a
      cada 60 s, avisa por Telegram e ntfy após 3 falhas seguidas (repete a
      cada 30 min) e avisa na volta; 6 testes em `tests/test_vigia_pi.py`.
      Antes: instalar o serviço pequeno que checa
      o servidor e avisa pelo `ntfy`/Telegram quando ele cai. **Prós:** fecha
      a parte "segundo nó de verdade" da pendência nº 1; o Pi já está com
      o SO novo gravado; base de leitura em
      `data/legado_cartao_drakon_2026-12-19/home_alex/RaspController/monitoring_v12.py`.
      **Contras:** depende do Pi entrar na rede (ethernet, `ssh od@<ip>`) e
      de um mínimo de configuração (ntfy/Telegram no nó); fica na mesma casa,
      então não cobre falta de luz. **Estado:** aberto; espera o Pi na rede.
- [ ] **Chave SSH no Pi e desligar senha no SSH** — depois do primeiro boot,
      colocar a chave pública do dono em `~od/.ssh/authorized_keys` e só então
      (decisão dele) desligar `PasswordAuthentication`. **Prós:** o cartão
      antigo não tinha chave; reduz força-bruta e evita depender da senha
      padrão OD. **Contras:** perda da chave exige acesso físico/monitor;
      precisa do dono gerar/enviar a chave. **Estado:** aberto; espera o Pi na
      rede.

### Continuidade (plano de 12/11 — `docs/CONTINUIDADE.md`)

> A `readiness_report` mediu **6/9**: reprovam energia, conhecimento e
> comunicação. Estas são as tarefas que fecham os buracos, em ordem de risco.

- [x] Medir a prontidão no sistema (`readiness_report` + `docs/CONTINUIDADE.md`)
- [x] **Auto-atualização verificada + CI do GitHub consertado** (pendência
      nº 15 de 13/12, medição 14/12): `core/auto_update.py` **OK** (alvo
      `indice-rag`, 0 falhas, janela noturna — `data/auto_update_estado.json`);
      `core/os_updater.py` **OK em dry-run** (`OSUpdater(dry_run=True)` em
      `server.py:10575`, 6 sucessos — `data/os_updater_estado.json`; não há
      `docker compose pull` no repo, só texto da pendência). **CI vermelho
      desde ≥10/12** (30+ runs): 10 testes / **7 causas** corrigidas em 14/12
      (sklearn sem `n_jobs`, `ffmpeg` ausente, cwd inexistente no CI, dump
      validado antes do pg, root-check antes do `ensure_runtime`, `agora`
      injetável no `decidir_ate`, `.apk` gitignored) + teste novo de
      `coletar()` p/ cobertura ≥90%. **FECHADO: run #1006 SUCCESS** no
      commit `8896d54` (job "pytest + compileall + cobertura") — CI verde
      em 15/12 depois de 30+ runs vermelhos.
- [x] **Energia:** nobreak 1200–1500 VA **com USB** (shutdown gracioso) — é a
      compra nº 1; sem ela nenhum outro ganho sobrevive ao apagão.
      **21/11 — o que já existe (lido de `analise/No Break/`):** há um
      **Intelbras Attiv 1500 VA Bivolt** em uso (etiqueta HS BI.A0008555344,
      fabricado 26/11/25, 1500 VA / 750 W, 2 baterias 12 V 7 Ah, 8 tomadas).
      Ele **não tem porta USB/serial** — a linha Attiv não comunica, o software
      de gerenciamento da Intelbras só vale para as linhas com USB —, então
      `upsc`/shutdown gracioso **não é possível com ele**. O datasheet ainda
      desaconselha fontes com PFC ativo, que é o caso de servidor: o Attiv
      segura a queda e o religamento, mas não substitui a compra do USB.
      Os prints de 11/04 mostram o Attiv 1200 VA como referência de preço
      (R$ 792–860).
      **08/12 — ordem do dono:** *"já tenho um nobreak, não acho que deveria
      comprar outro; existem sensores externos que podem fazer o serviço?"*.
      A compra de outro nobreak **deixa de ser o caminho**; o que falta é
      **saber que a rede caiu** (e por quanto tempo) para desligar o servidor
      antes da bateria acabar. Medido hoje: `lsusb` **não tem** nenhum
      dispositivo HID de nobreak e o NUT **não está instalado** — não há o que
      ler no Attiv. Falta o dono informar o **modelo exato** do nobreak em uso
      (etiqueta) para fechar as opções de sensor.
      **08/12 — o nobreak é a única tomada da casa que segura tudo:** o dono
      informou que ele tem **só as tomadas traseiras e um botão vermelho** e
      que **servidor, roteador e AP** estão nele. Isso derruba a inferência
      por perda de gateway e enfraquece a inferência por ARP: com o AP no
      nobreak, celular/tablet continuam na rede durante o apagão. Além disso,
      o **vigia de `core/energia.py` (21/11) não fecharia o caso**: `ler_arp()`
      lê `/proc/net/arp` inteiro e hoje conta **23 âncoras, 11 delas containers**
      nas bridges `172.19.x`/`172.20.x` — containers não morrem no apagão, então
      o quórum de 0,6 exigiria 14 ausências e só existem ~12 dispositivos reais
      (`data/energia_estado.json`: normal, 23/23 presentes, `desligar=true`).
      Fichas de hardware (nobreak, servidor, roteador, AP) agora no Homebox com
      campos estruturados — `Tomadas=8`, `Monitorável=false`, `Alimentado por`.
      Próximo passo técnico: filtrar âncoras para a LAN (fora das bridges) e
      escolher testemunhas de **parede** (impressora/TV/PC de mesa), ou sensor
      externo numa tomada fora do nobreak — a decidir com o dono.
      **FECHADO 08/12 (ordem do dono): "vamos fechar o nobreak como concluído".**
      O **Intelbras Attiv 1500 VA Bivolt** em uso **fica** — não se compra
      outro nobreak. O que sobra é **saber que a energia caiu**, e isso passou a
      ser **compra futura de medidores**, registrada em
      `docs/CONTINUIDADE.md` §4: sensor de tomada Wi-Fi/Zigbee (~R$ 40–150) ou
      Shelly EM com alicate (~R$ 250–350). **Não comprar agora:** o dono disse
      que *"acho que já tenho as peças"* na oficina e o inventário por foto
      (APK → Homebox, §9) vai dizer o que existe; a compra é só do que faltar,
      decidida quando o cadastro fechar. O vigia de `core/energia.py` continua
      **como está** (defeito dos containers acima) até essa decisão.
- [ ] **Comunicação:** segundo nó na LAN (ntfy/Matrix local + PWA offline) ou
      2 rádios LoRa Meshtastic — hoje o Telegram é o único canal externo
      — **08/12 (regra 31):** a parte que se **compra** (2 rádios LoRa) está em
      `/compras` #4, **condicionada** à escolha do dono; o segundo nó na
      LAN é software/custo zero e segue como pendência.
      **08/12 — CANAL LOCAL ENTREGUE (o Telegram deixou de ser o único):**
      `integrations/ntfy.py` (`publicar` + `montar_ntfy`), sink ligado em
      `build_notifier` (mesmos alertas do Telegram, `OD_NTFY_URL` vazio mantém
      tudo como era), container **`od-ntfy`** (ntfy v2.38.4) em
      `127.0.0.1:2586` + `192.168.0.205:2586`, config em
      `docker/ntfy-server.yml`, tópico aleatório no `.env`. Prova: 13 testes em
      `tests/test_ntfy.py`, `/v1/health` 200 nas duas rotas e publicação +
      leitura de volta pelo sink real.
      **08/12 15h0x — TRANCADO COM AUTH:** `auth-file` + `auth-default-access:
      deny-all` + `enable-login`; usuário `alex` (admin, senha no `.env`) e
      token `od-core` (`OD_NTFY_TOKEN`) que o sink manda em `Bearer`. Anônimo
      → **403** na publicação e na leitura; token → 200; `-u alex:senha` → 200.
      Prova de ponta a ponta: `od-core` reiniciado (MainPID 1325452,
      `NRestarts=0`, `/health` 200) e o alerta real de `restart` chegou no
      tópico com a auth ligada. App instalado no celular do dono (08/12).
      **O que AINDA falta neste item:** (a) **segundo nó de verdade** — avisar
      quando o *servidor* cair exige um vigia em outro aparelho (o container
      mora no servidor). **19/12/2026: cartão do Raspberry Pi 3B preparado**
      — imagem Raspberry Pi OS Lite 64-bit (build 2026-12-18, sha256 conferido)
      em `data/pi/` + `tools/preparar_cartao_pi.py` (grava, liga SSH, cria o
      usuário `od`); o Pi recebe o SO padrão e não fica travado num serviço
      só (`docs/SEGUNDO_NO.md`). **19/12 (10h40): cartão antigo analisado**
      (dados preservados em `data/legado_cartao_drakon_2026-12-19/`, fora do
      Git; análise em `docs/CARTAO_DRAKON_ANTIGO.md`), **defeito do
      `--gravar` corrigido** (stdin engolido pelo `sudo -S`) e **cartão
      gravado e conferido** (Debian 13 trixie arm64, `ssh` + `userconf.txt`
      com usuário `od`). **19/12 11h: dono ligou o Pi com o cartão novo e a
      fonte SEMP 5 V 2,2 A** (foto da etiqueta analisada; preservada em
      `data/pi/fonte_rasp_2026-12-19.pdf`; `docs/SEGUNDO_NO.md` §Fonte) —
      busca na LAN (arp-scan nas duas interfaces, `nmap -sn`, ARP/DHCP por
      45 s, IPv6) não achou MAC Raspberry (`b8:27:eb`); aguardando o dono
      conferir cabo/LEDs. Fonte 2,2 A fica abaixo dos 2,5 A recomendados:
      medir `vcgencmd get_throttled` no primeiro acesso; (b) **PWA offline** — bloqueado na prática: service
      worker só registra em contexto seguro e `http://192.168.0.205` não é
      (exigiria Tailscale HTTPS ou `mkcert`).

      **SEGUNDO NÓ + PWA ENTREGUES E PROVADOS EM CAMPO
      22/12 (101ª, CHANGELOG 1.49.31):** (a) `od-vigia.service` no Pi
      avisando queda do **servidor** — teste real: `od-core` parado
      16:12:29 → `falhas=1/2` → **alerta 16:14:58** (`telegram=ok`) →
      religado 16:15:59 → aviso de volta; **queda 3min30s**, jornada
      ok→falhas→alerta→volta provada (o item "Vigia no segundo nó"
      abaixo ficou com isso); (b) **PWA offline** — HTTPS já existia
      (Tailscale Funnel `…ts.net` → 8000, cert público; mkcert não
      usado de propósito: exigiria CA em cada aparelho) e as peças
      **não existiam** (0 manifest, 0 service worker): criados
      `site/manifest.json`, `icon-192/512`, `site/sw.js` (cache
      `od-pwa-v1`, escopo `/site/`) e registro no `od-nav.js` só em
      contexto seguro; prova viva em Chromium headless: SW
      **activated** + **página recarregada do cache com a rede morta**.
      Resta do item original: rádio LoRa → `/compras` #4
      (compra condicionada); chave SSH do Pi é item próprio abaixo.
      **Estado: FECHADO 22/12.**
- [x] **Acervo:** baixar ~25 GB de ZIMs (Wikipédia PT completa, WikiMed,
      WikiHow, iFixit/Appropedia) — **FEITO 12/11: 14 ZIMs, 40,3 GB (25,3 GiB
      quentes no SSD + 15,0 GiB frios no HD USB); Kiwix recriado com os 14 caminhos e
      `readiness_report` somando os dois diretórios**
- [x] **Mapas offline:** extrair o recorte regional em `.pmtiles` (Brasil:
      1–3 GB, medir antes) e colocar em `site/maps/brasil.pmtiles` — **FEITO
      12/11: 2,9 GB, zoom 0–14, bbox do Brasil; libs e glifos latinos em
      `site/vendor/`, detecção por Range (HEAD responde 501). Fora do git.**
- [x] **Mapas offline (próximo)** — **FEITO 26/11:** 8 faixas de glifos
      embutidas (+648 KB): hebraico, árabe, siríaco, devanagari, tailandês,
      vietnamita (latim ext. add.), pontuação geral e pontuação CJK. A amostra
      de 200 MB dos tiles (25.675 tiles) provou os scripts presentes; CJK e
      hangul **não existem** na fonte Noto Sans Regular da Protomaps (PBF de
      29 B) e precisariam de outra fontstack — documentado, sem demanda.
      Zoom 15: o arquivo é z0–14 e acima disso o MapLibre faz overzoom; ir a
      15 exige nova extração (~4× os tiles do último zoom, ordem de +2,5–3 GB)
      e não há uso medido. Números, limites e critério para reabrir em
      `docs/MAPAS_OFFLINE.md`; `tests/test_mapa_glyphs.py` 11 casos.
- [x] **Backup fora da máquina:** SSD/pendrive criptografado com snapshot do
      Postgres + `data/` + cofre exportado; testar a restauração
      — **08/12: virou COMPRA (regra 31), não pendência.** A parte de software
      está pronta e provada (restauração do dump 19/11, offsite via HD/Telegram
      25/11, `tools/checar_offsite_pg.py` conferindo); o que falta é **mídia
      física fora do local** → `/compras` #3. **19/12/2026: fechada** — HD Backups = mídia, cópia fora da casa pelo Telegram; riscos aceitos (mesma casa, sem criptografia).
- [x] **Backup do Postgres (dump automático):** hoje **nenhum** `pg_dump`
      roda em lugar algum — medido 13/11: sem crontab/timer, o tar diário
      cobre `.env` + `data/` (SQLite) e o snapshot das HDs não inclui
      `/var/lib/postgresql`; o único dump era manual (16/10). Criar job
      diário `pg_dump` para `backups/auto/` com retenção + offsite
      (enquanto isso há um dump pontual de 13/11 — 32 KB, 14 tabelas —
      que viajou para a HD do dono junto com o resto de `backups/`)
      — **FEITO 13/11 e VERIFICADO VIVO em 14/11: `runtime/pg_dump_diario.py`
      + `systemd/od-pg-dump.{service,timer}` (02:50, 10 min antes do tar);
      timer instalado e rodando: dumps de 13/11 17:32/17:33 e 14/11 02:50 em
      `data/pg_dumps/` (33 KB, 14 tabelas), journal `OD // PG DUMP OK`.**
      **Falta:** commit do código da unit (hoje está só na árvore)
- [x] **Modo colapso declarado:** trocar para a cadeia local e avisar no chat/UI
      quando a nuvem falhar N vezes (ou por ordem do dono) — **FEITO 21/11**
      (`core/colapso.py`, action `colapso`, prefixo no chat, check no `/health`);
      **provado ao vivo 26/11**: com o colapso ligado, groq e gemini foram
      bloqueados no journal e a resposta veio de `gemma-local` com o prefixo
      "⚡ modo colapso — respondendo só com a IA local"; `/health` degraded com
      "ATIVO (manual)"; ao desligar, voltou a `up`. **Limite:** não há card
      próprio no painel — o estado aparece no check `colapso` do `/health`.
- [x] **IA local melhor:** medir Qwen2.5-7B q4_K_M contra o 3B atual (mesmo
      benchmark de 11/11) e só então trocar — **MEDIDO 12/11: 7B 5/6 × 3B 3/6,
      mas 60,15 s × 16,26 s de p50 e só 2,3 GB livres com ele no ar. NÃO trocado;
      números em `docs/IAS_DISPONIVEIS.md` §5**
- [x] **IA local (reteste):** 7B em quant menor (Q3_K_M) ou `-c 4096` quando
      houver mais RAM; repetir este mesmo benchmark e só promover se o p50
      ficar perto de 2× o do 3B — **MEDIDO 08/12 (nº 2 da lista): três rodadas
      na mesma sessão com o script recriado — 3B p50 44,00 s · 7B Q4 `-c4096`
      p50 73,94 s (1,68×) · 7B Q3_K_M `-c4096` p50 54,07 s (1,23× ✅) · RAM
      livre 3,9 GiB (Q4: 3,0) · 6/6 vs 5/6. Critério combinado PASSOU; modelo
      `Q3_K_M` (3,81 GB, bartowski) baixado. Números e pegadinhas (razão entre
      dias não comparável; Q6 recusada pelos 7B) em `docs/IAS_DISPONIVEIS.md`
      §5 e CHANGELOG 9ª parte. **Produção segue no 3B — promover é decisão
      do dono.**
- [x] **Espelho de pacotes:** `pip download` + `docker save` das 11 imagens
      — **FEITO 12/11: `/home/alex/dados/od-mirror`, 3,3 GB (47 wheels +
      12 imagens + README/MANIFEST com sha256); pip offline validado com
      `--no-index --dry-run`**
- [x] **Espelho (restauração real):** criar um venv limpo e subir um container
      a partir de `od-mirror` sem rede — **FEITO 26/11:** venv em `/tmp` com
      `PIP_NO_INDEX=1` (60 pacotes, 18 s) rodou o gate completo nele
      (**5807 passed / 17 skipped / 2 failed** — as 2 de `test_websocket.py`
      que já falham no HEAD) e o `postgres:16-alpine` saiu do tar espelhado e
      respondeu `pg_isready`/`select` com `--network none` (só `lo`).
      MANIFEST **134/134 OK**. Achado: `requirements-dev.txt` era citado no
      README mas **não estava** no espelho — copiado, no MANIFEST e README
      atualizado. Dossiê: `docs/ESPELHO_RESTAURACAO.md`
- [x] **Espelho (modelos):** `.gguf` do 3B + runtime do llama.cpp no acervo —
      **FEITO 18/11:** `models/qwen2.5-coder-3b-instruct-q4_k_m.gguf` (2,0 GB,
      sha256 idêntico ao original) + `runtimes/llama/` (build 10786, 41 MB,
      **com as `.so`**), MANIFEST 133 entradas (51 novas, 51/51 conferidas).
      Prova real: servidor **do espelho** rodou de `/tmp` com
      `LD_LIBRARY_PATH` limpo, carregou o `.gguf` do espelho e respondeu
      `/v1/models`. Espelho agora 5,7 GB; README com "Restaurar o LLM local".
- [x] **Fila de download resumable** de acervo (padrão NOMAD, progresso por
      SSE) — **JÁ EXISTE desde a Parte D:** `core/downloads.py` retoma com
      `Range: bytes=N-` a partir do `.part`, confere sha256 e publica por SSE
      (`/admin/downloads/events`); é o que alimenta a aba **Downloads** do app
      e a auto-atualização do APK.

> Turno de 12/11 10:35 (plano de continuidade): as sugestões não escolhidas
> (baixar o acervo, modo colapso e medir o 7B) já estão como checkbox acima —
> nenhuma duplicada.

> Turno de 12/11 13:05 (acervo/mapa): sugestões não escolhidas → "baixar o
> .pmtiles do Brasil" já é o checkbox de mapas offline; "monitor de UPS" e
> "teste que amarra o compose ao readiness" entraram abaixo.

- [x] **Energia: vigia de queda por inferência** — **FEITO 21/11:** o Attiv
      1500 VA não tem USB, então a queda é deduzida pelo sumiço simultâneo
      dos aparelhos da LAN (`/proc/net/arp`): 15 âncoras reais, quorum de 60%,
      3 ciclos para suspeita, 3 min para confirmar e 8 min de carência com
      aviso no Telegram antes do desligamento; `energia_status` e
      `energia_cancelar` no catálogo (129 → 131) e check `energia` no
      `/health`. Testes: 21 em `tests/test_energia.py`.
- [x] **Energia: liberar o desligamento (uma vez, com sudo)** — **FEITO
      21/11:** regra instalada em `/etc/polkit-1/rules.d/49-od-energia.rules`
      (com o `SUDO_PASSWORD` do `.env`) e
      `pkcheck org.freedesktop.login1.power-off` → **rc=0**. Depois do restart
      o `energia_status` mostra `autorizado: true` e o desligamento gracioso
      passa a valer de verdade.
- [x] **Energia:** monitor de UPS no `readiness_report` — ler `upsc`/`/sys`
      quando um no-break com USB entrar (o Attiv atual nunca vai aparecer);
      a telemetria real da Fase Nicky é o **BMS RS485/CAN da Felicity**
      (precisa de adaptador USB-RS485). — **CÓDIGO PRONTO 28/11:**
      `_upsc_status()` lê `upsc -l` + `upsc <nome>` e o readiness mostra
      `status`, `carga` e `autonomia` em minutos; sem binário/NUT/energia ele
      devolve `None` e o relatório segue igual (8/9 hoje). Falta **só o
      hardware**: `tests/test_readiness.py::TestUpscDoNoBreak` (5 testes)
- [x] **Acervo:** teste que compara os ZIMs listados em
      `docker/tools-compose.yaml` com os arquivos presentes nos dois diretórios
      — hoje um ZIM novo só entra na busca se alguém lembrar do `command`.
      **FECHADO 28/11:** já entregue em 18/11 — `tests/test_zim_compose.py`
      (**11 passed** em 28/11) + `tools/checar_zim_compose.py`, guarda nas duas
      direções, 14 ZIMs alinhados; o checkbox tinha ficado aberto por engano.

### Análise de `analise/` — NV e Projeti (13/11, regra 22)

> Análise completa das duas pastas que restaram em `analise/` após a limpeza
> dos relatórios. Inventário medido, serventia, duplicação vs. Legado/OD,
> pros/contras e destinos. Itens que pedem ação ficam aqui.

**`analise/NV/` — 1,2 GB, 19.915 arquivos: o projeto predecessor Nicky
Virthy Runtime, 11 versões (v0.1.0 → v1.9.X).** É o que gerou o esqueleto
do OD (tool runtime, security layer, workflows — linha do tempo do Legado,
§2). Comparação medida: o `Legado/NV/docs/` (84 KB) tem os docs **canônicos
mais novos** (v1.11.0-security-enforcement, homologação de agosto); o
`analise/NV` tem os mesmos docs em versões antigas (v1.7.0) **mais o código
das 11 versões, que não existe em mais lugar nenhum**.

- [x] **NV → referência de DAG/scheduler para o grafo** — **FEITO 13/11 e
      confirmado 26/11:** o
      `nested-workflows.tar.gz` (v1.9.2) traz `dag_engine.py` (347 linhas,
      execução em grafo com paralelismo), `scheduler_engine.py` (413 linhas,
      cron/interval com persistência) e **8 testes** de scheduler — o
      `core/workflows.py` atual do OD é só sequencial. Candidato a inspirar
      a Semana 9-10/R1 quando um workflow real do OD precisar de
      dependência entre passos ou agendamento interno (hoje os timers
      systemd cobrem). **Não portar agora: sem demanda medida.**
- [x] **NV → decidir destino dos 1,2 GB:** **DECIDIDO/EXECUTADO 13/11
      (opção b, ordem sua):** zipado em `backups/analise_NV_20261113.zip`
      (822 MB, 19.915 entradas, testzip OK) e levado para a sua HD; a
      `analise/` foi esvaziada. O código das 11 versões agora existe **só
      na HD** — o que este TODO precisa daqui ficou em `data/refs_todo/NV/`
      (`nested-workflows.tar.gz`, bootstrap v1.9.2 e
      `SECURITY_LAYER_ARCHITECTURE.md`). Docs duplicados com o Legado não
      foram tocados (mapa: camadas geológicas).
- [x] **NV → `SECURITY_LAYER_ARCHITECTURE.md` (v1.7.0)** — **FEITO 26/11:**
      resumo executivo da security layer (fluxo Action→SecurityManager→Policy→
      Permission→Scope→Approval→Execute→Audit) no original, camada por
      camada apontando o código vivo do OD (`core/security/policy.py`,
      `permissions.py`, `scope.py`, `approval.py`, `audit.py`, `models.py`,
      `manager.py`), a tabela de diferenças (papéis, policies em código em vez
      de YAML, `CheckResult`/`SecurityDecision` em vez de exceção, auditoria
      antes do handler, modos de enforcement) e as 4 lacunas reais (policies
      só por código; nomes ponto × underscore; `dump()` não exposto; aprovação
      humana desligada). Doc novo: `docs/SECURITY_LAYER_ARCHITECTURE.md`.
      Nenhum código portado — a decisão de 13/11 continua: referência de
      intenção, não incorporação.

**`analise/Projeti/` — 235 MB, 953 arquivos: material de trabalho seu
(PMESP — 42.BPM/I) + ferramentas Windows.** Notebooks `pyautogui` que
automatizam o preenchimento do mapa de força no site Orion
(`orion.intranet.policiamilitar.sp.gov.br`) — 124 chamadas de `pyautogui`
no `mapa.ipynb`. Dados de 2024 (turnos de julho/setembro).

- [x] **Projeti → automatizar o mapa de força como action do OD (ou
      referência)** — **DECIDIDO 26/11: referência, não portar**
      (`docs/PROJETI_REFERENCIA.md` §3: tabulação cega é frágil e o ganho
      não foi medido; se um dia, fonte autorizada + somente leitura +
      fixtures sintéticas). Os notebooks são RPA puro (abrir site, tabular,
      inserir data/turno). O OD já tem a action engine, o CoderEngine
      sandbox e o RAG — um fluxo "cadastrar turno no Orion" poderia virar
      action/workflow. **Uso hoje: referência de padrão RPA** (o jeito
      `pyautogui` tabula é frágil; se algum dia automatizar de verdade, o
      caminho é API/scraping autorizado, não tabulação cega). Nota: os
      arquivos contêm **dados pessoais de policiais** (nomes, matrículas,
      viaturas) — não publicar em lugar nenhum, não entrar no git. Refs
      extraídas 13/11 (só no gitignored) em `data/refs_todo/Projeti/Cod/`:
      5 notebooks + `efetivo.txt`/`Mapa*` (266 KB no total da extração).
- [x] **Projeti → instalar as ferramentas Windows no desktop** —
      **RESOLVIDO 26/11:** os `.exe` (`FileZillaPortable`, `PuTTYPortable`,
      `MQTT-Explorer-0.4.0-beta.6.exe`, `tailscale-setup-1.92.5.exe`) só
      existem no zip da HD do dono desde a limpeza de 13/11; instalar é
      trazer de lá. O desktop Windows (`desktop-4icaj6f`) está ativo na
      tailnet. Nada pendente no servidor.
- [x] **Projeti → `google-services.json` é IDÊNTICO ao do app** —
      **FECHADO 26/11:** era byte a byte igual (sha256 `5e64634c…`, projeto
      `nicky-e4f99`, `com.omegadrakon.nicky`) e a cópia de Projeti saiu do
      servidor no zip de 13/11; a oficial em `app/android/app/` foi conferida
      hoje com o mesmo sha256. Nada a apagar. O `app.txt` (export do console
      Firebase) também está só no zip — referência, não fonte.
- [x] **Projeti → `OmegaDrakon.apk` (51 MB) não bate com nenhum backup** —
      **FECHADO 26/11:** o órfão (sha256 `b845c044…`) está só no zip da HD e
      segue sem versão conhecida (rodar `aapt dump badging` ao abrir o zip).
      A conferência da trilha `backups/apk-*` com `aapt` achou furo real:
      `apk-v1.44.0-2080/` guarda **1.45.0/2081** (duplicado de
      `apk-v1.45.0-2081/`), 1.44.0 não existe arquivado e faltavam
      1.46.0/1.46.1/1.47.0; o 1.47.0/2085 foi arquivado e conferido hoje, e
      o passo entrou no checklist (§5 item 9 de `docs/VERSIONAMENTO.md`).
      Detalhe em `docs/PROJETI_REFERENCIA.md` §4. Renomear/apagar pasta de
      backup continua sendo ação do dono.
- [x] **Projeti → dados do Orion viram action de leitura (opcional)** —
      **DOCUMENTADO 26/11, sem action:** o formato real está em
      `docs/PROJETI_REFERENCIA.md` §2 — 14 colunas da escala
      (`inicio,final,cmd,municipio,setor,sub,local,vtr,escala,mod,re,func,
      re2,func2`), blocos por unidade no `MapaForcaTudo.txt`, e as duas
      armadilhas medidas (CSV com o cabeçalho inteiro entre aspas; CRLF e
      linha em branco no `Mapa.txt`). Exemplos sintéticos, nunca dado real.
      Continua sem demanda; fontes em `data/refs_todo/Projeti/Cod/`.

- [x] **Projeti → a pasta `Cod/` extraída no servidor foi podada (ordem do
      dono 15/12: *"analise Cod, veja o que pode ser incorporado, compacte
      o que for para guardar e apague o que pode ser baixado"*)** — medido:
      235 MB / 953 arquivos (o `Cod-*.zip` da HD re-extraído em 14/12 15:39
      por outra ferramenta, + 52 MB de um `AndroidManifest.xml/` que uma
      extração do APK deixou às 02:59). **Incorporado:** nada novo — as 10
      referências úteis já estavam byte a byte em `data/refs_todo/Projeti/Cod/`
      (conferido com `cmp` nos 10) e o formato do Orion já documentado em
      `docs/PROJETI_REFERENCIA.md` §2; o `google-services.json` é idêntico ao
      do app. **Guardado:** `~/pendentes_para_hd/Cod_Projeti_2026-12-15.7z`
      (158 KiB, 13 arquivos: notebooks, `Mapa*`, `efetivo.txt`, `app.txt`,
      `google-services.json`, `42bpmi.png`; `chmod 600`, `7z t` OK).
      **Apagado (re-baixável/reconstruível):** `FileZillaPortable` + installer
      (24 MB), `PuTTYPortable` + installer, `MQTT-Explorer` (72 MB),
      `tailscale-setup` (1,4 MB), `OmegaDrakon.apk` órfão de 51 MB (o site já
      serve 1.48.1+2092) e a extração do APK — **~287 MB liberados**.
      `Cod/` entrou no `.gitignore` para outra ferramenta não versionar dado
      pessoal se recriar a pasta.

### Caixa de 14/12 — chaves MEGA incorporadas e o que ficou só na HD (regra 22)

> A caixa inteira (5,8 GiB / 9.377 arqs) foi copiada para a HD `Backups`
> (`Servidor/analise_2026-12-14`), conferida **item a item** (bytes e
> arquivos) e depois **zerada**, como manda a regra do dono de 14/12
> ("a pasta analise sempre termina vazia"). Registro completo em
> `iniciar/2026-12-14_conversa_omegadrakon.md` §4 e §5.

- [x] **3 chaves de recuperação MEGA → `.env` + cofre** — **FEITO 14/12:**
      `MEGA_CHAVE_RECUPERACAO_ALEXPROJETI` / `_NICKYVIRTHY` / `_PROJETIYAHOO`
      (22 caracteres cada) na allowlist do `vault_env_mirror.py`; espelho
      rodado, 3/3 `gravado+conferiu`. Os `.txt` da caixa saíram com a
      limpeza.
- [ ] **201 músicas do `Nicky Musicas.7z` fora da rádio (~1,88 GB)** — 85
      dos 286 mp3 já estão no AzuraCast por nome normalizado; as 201 que
      sobram (compilações longas, orações, sermões) **existem agora só na
      cópia da HD**. Subir alguma é decisão do dono (pedido dele antes de a
      HD ser reaproveitada).
- [ ] **19 APKs antigos (`v1.0.0` → `v1.20.2`, ~1,3 GB)** — só existem no
      zip da HD; a trilha `backups/apk-*` do projeto começa depois. Publicar
      no histórico do site é decisão do dono.
- [x] **AIML (tar de 289 MB) → fora do RAG** — **CONFIRMADO 14/12** pelo
      dono; `docs/ANALISE_AIML_NICKY.md` §4 atualizado. Nada entra no
      conhecimento.

### Kaggle — a máquina de treino grátis (guardado 15/12, ordem do dono)

> **Estado:** *documentado e guardado, sem implementação* — ordem do dono
> (15/12): *"guarde essas informações no TODO, vamos implementar isso com
> mais tempo no futuro"*. Nada foi executado e nada depende disso hoje.

**O que é (medido na documentação oficial, dez/2026):**

| Item | Kaggle Notebooks |
|---|---|
| GPU | **2× T4 (16 GB VRAM cada)** — o P100 foi aposentado em 15/09/2026 |
| Cota | **~30 h/semana** por conta (flutua; reinicia semanalmente) |
| Sessão | **12 h** (GPU/CPU) · **9 h** no TPU |
| RAM / CPU por sessão | 29 GB / 4 núcleos |
| Disco salvo | 20 GB em `/kaggle/working` |
| TPU | 20 h/semana (v5e-8) |
| Exigência | **telefone verificado** (GPU e internet) |
| Dataset privado | até ~200 GB |

**Por que interessa (medido na nossa máquina, 15/12):** **sem GPU**,
i5-6500 (4 threads), **7 GB de RAM**, 38 GB livres. Aqui a gente *mede*;
não dá para *treinar*. É o buraco que o Kaggle cobre.

**Onde o ganho é maior, com número na mão:**

1. **RAG (maior ganho).** O store real tem **2.754 documentos** e o
   provider é **hash bag-of-words de 256 dimensões**
   (`ProviderSemStopwords(HashEmbeddingProvider())`) — **não é
   semântico**: "carro" não acha "veículo", paráfrase só casa por palavra
   repetida. O `all-MiniLM-L6-v2` está no cache (97 MB) e **nunca entrou
   no store** — e é modelo **inglês**. Gate atual: **27 perguntas,
   recall@5 = 93%, MRR = 0,889** (`evals/baseline-locomo.json`).
   Kaggle serve para (a) **escolher o encoder** num bench de 6–8
   candidatos multilíngues (e5-small, bge-m3…), (b) **fine-tunar** com
   *hard negatives* do nosso corpus (4–6 h de T4) e (c) devolver só o
   modelo (100–500 MB), que roda na CPU daqui — reindexar os 2.754 docs
   leva ~2 min.
2. **Roteador de intenção.** TF-IDF + `LogisticRegression` (GPU não
   acelera sklearn), mas o dataset real **não existe**:
   `data/query_router/training.jsonl` não foi gravado (só `model.pkl` de
   32 KB) e há **350 mensagens** em `conversation_messages` + 165 em
   `llm_cache`. O encoder do item 1 vira feature aqui de graça.
3. **Avaliação maior.** 27 perguntas = **3,7 p.p. por pergunta** — o
   ganho vira ruído. Com LLM pequeno na GPU dá para gerar 300+ perguntas
   sobre a documentação **pública** do repo e varrer modelos/parâmetros
   em paralelo.
4. **Voz.** Hoje `whisper.cpp` + Piper (binários). Kaggle mede **WER e
   velocidade** de tiny→large-v3-turbo em português e diz qual `.bin`
   baixar para o 4-core — ganho **sem treinar nada**.

**Plano (gate: só troca com ganho medido):**

| Fase | O que | Onde roda | Tempo |
|---|---|---|---|
| 1 | Bench de encoders no eval de 27 perguntas + as 22 do `tools/medir_rag_hibrido.py` | Kaggle GPU | 1 dia |
| 2 | Fine-tune contrastivo com hard negatives → reindexar 2.754 docs aqui e medir antes/depois | T4, 4–6 h | 2–3 dias |
| 3 | Eval de 300 perguntas (LLM na GPU) para o ganho ser estatisticamente real | T4 | 2 dias |
| 4 | (opcional) Bench de Whisper PT-BR para escolher o modelo da voz | T4 | meio dia |

**Critério de aceite:** recall@5 **> 93%** e MRR **> 0,889**, ganho
mínimo **5 p.p.** e **nenhum falso positivo novo** — senão não entra no
CI.

**O que falta do dono (bloqueio):**
- [ ] conta **Kaggle** com **telefone verificado** (sem isso a GPU não liga);
- [ ] token **`kaggle.json`** — guardar em `~/.kaggle` com `chmod 600`, fora do git;
- [ ] **OK de privacidade**: dataset privado com **só** o corpus técnico
      (2.754 docs do repo + perguntas), **sem** a tabela `pessoas` e
      **sem** conversas (regra 16).

**O que NÃO fazer:** servir modelo de lá (sessão morre em 12 h, cota
30 h/semana, IP novo a cada vez); treinar LLM do zero; subir dado
pessoal.

### Lote de 13/11 fora do registro (levantado na retomada de 14/11)

> Trabalho feito depois do checkpoint das 14:45 de 13/11: 8 modificados
> (+716/−27) + 8 novos, **sem commit, sem registro e sem gate**. Detalhe em
> `iniciar/2026-11-14_conversa_omegadrakon.md` §1. Só o `pg_dump` está vivo.

- [x] Fechar o lote: gate completo, commits por assunto, push e restart verde
      com prova viva — **FECHADO 14/11:** gate **4656 passed / 16 skipped / 0
      falha**, commits por assunto (`f9949b2`, `8229a5d`, `81ea83f`, `93aadd7`,
      `85b2177` + docs), `origin/master` atualizado e `od-core` reiniciado com
      prova viva (MainPID 2424782, `/health` 28 itens, journal sem erro).
- [x] R1: remover a duplicata de `_task_queue_or_503` e cobrir a Task Queue com
      teste próprio — **FEITO 14/11:** `grep -c 'def _task_queue_or_503'` = 1 e
      `tests/test_task_queue.py` existe (35 KB, 28 testes: prioridade,
      persistência, retry→dead letter, SSE, rotas e snapshot da fila).
- [x] Resolver a decisão do `semantic_cache=` no boot — **DECIDIDO 14/11
      (commit `f2c784a`):** o launcher só monta o cache com
      `OD_SEMANTIC_CACHE_ENABLED=1`; padrão **desligado** e o boot loga
      `Semantic Cache desligado`. Ligar continua sendo decisão do dono (item
      I1 abaixo).

### Semana 9-10: RAG Otimizado
- [x] I1: Semantic Cache (Redis + embedding similarity ≥0.95) — **módulo e
      testes PRONTOS (conferido 13/11): `memory/semantic_cache.py`,
      threshold 0.95 (`OD_SEMANTIC_CACHE_THRESHOLD`), em processo (sem
      Redis); `tests/test_semantic_cache.py`. FALTA LIGAR: nenhum ponto da
      produção passa `semantic_cache=` — o orquestrador roda com `None`.
      Ligar é decisão do dono (risco: servir resposta parecida na ≥0.95)** —
      **MEDIDO 14/11 (decisão recomendada: DESLIGADO):** com MiniLM local,
      só "quem foi Alan Turing" × "…?" passa de 0,95 (0,979); "uso de disco" ×
      "uso do disco" fica em 0,921 e "python" × "python 3.13" em 0,913 —
      abaixo do corte. Baixar para 0,85–0,90 acertaria mais, mas "liga a luz
      da cozinha" × "… da sala" = 0,887 acenderia o cômodo errado. Custo do
      embedding ~17 ms/mensagem. Fica desligado até decisão; para ganhar
      latência o `LLMCache` exato já resolve. **17/11: recomendação mantida —
      desligado (0 acerto adicional no tráfego real medido)**
      **ENCERRADO 08/12 (ordem do dono: "instala o redis, se não melhorar
      nada desliga") — resultado medido: DESLIGADO, e o Redis não foi
      instalado porque o módulo NÃO o usa** (0 menções a `redis` em
      `memory/semantic_cache.py`; a persistência é JSON em
      `data/semantic_cache/` — o próprio texto acima já dizia "em processo
      (sem Redis)"). Medição do dia: embedding em regime **8 ms**; paráfrases
      reais ficam ABAIXO do corte ("me diga quem descobriu o brasil" 0,9404 ·
      "quem foi que descobriu o brasil" 0,9252 · "me explica por que o céu é
      azul" 0,9357) e só a quase-igual casa ("quem descobriu o Brasil mesmo"
      0,9656); entidade diferente (previsão SP × Rio) 0,8621 e assunto
      diferente 0,46–0,49. Prova e2e: 1º LLM 1642 ms · repetição exata 29 ms
      (cache exato, que já existia) · hit semântico 48 ms · paráfrase 0,9404
      pagou 12.473 ms de LLM. Ou seja: **o cache exato já entrega o ganho** e
      o semântico só acrescenta risco. Fica no repo, ligável por
      `OD_SEMANTIC_CACHE_ENABLED=1` (avaliar de novo se o provider de
      embedding mudar para um modelo de frase mais moderno).
- [x] I2: Hybrid Search (BM25 via `rank-bm25` + dense + cross-encoder
      reranker) — **módulo e testes PRONTOS (conferido 13/11):
      `core/hybrid_search.py` (BM25Index + `cross-encoder/ms-marco-MiniLM-L-6-v2`);
      `tests/test_hybrid_search.py`. FALTA LIGAR: a `memory/rag.py` de
      produção não o usa** — **FECHADO 28/11:** está ligado em produção desde
      25/11 (`OD_RAG_HIBRIDO` padrão `1`, `memory/rag.py:676` monta o
      `BM25Index`; gate 8/8 · 0/8 · 6/6 · 2/2). Única parte que segue fora: o
      `CrossEncoderReranker` neural (`core/hybrid_search.py:296`) não está
      plugado — a RAG usa reranker próprio (cosseno + overlap IDF), decisão
      registrada no §4. **Medido em 30/11 (para decidir se vale plugar):**
      `sentence_transformers` **não está instalado** e o cross-encoder
      `ms-marco-MiniLM-L-6-v2` **não está em cache** (só o `all-MiniLM-L6-v2`,
      do cache do I1) — plugar = dependência pesada + download; e o gate da RAG
      híbrida já está **8/8 relevantes · 0/8 irrelevantes · 6/6 paráfrases ·
      2/2 estruturais**, sem erro para o reranker neural corrigir. Não há ganho
      medível a comprar: a decisão de manter o reranker próprio continua de pé.
      **FECHADO 30/11 (decisão do dono, com a medição na mão): NÃO PLUGAR.**
      O `CrossEncoderReranker` neural fica no módulo, testado e desligado; a RAG
      segue com o reranker próprio (cosseno + overlap IDF). Reabrir só se o gate
      acusar um erro de ordenação que o reranker próprio não consiga separar —
      e aí primeiro medir o cross-encoder no gate, não instalar por instalar.
- [x] I4: Query Router (classificador leve → estratégia: direct, rag, tool,
      hybrid) — **ENTREGUE (conferido 13/11): `core/query_router.py`,
      integrado na etapa de intenções e no grafo (CHANGELOG com prova
      viva); `tests/test_query_router.py`**
- [x] I5: Streaming SSE para chat (`text/event-stream`) — **ENTREGUE
      (conferido 13/11): `GET /api/v1/chat/stream` (SSE) +
      `process_stream_sse()`; `tests/test_sse.py`; prova viva no CHANGELOG**

### Semana 11-12: Resiliência + Eval
- [x] R1: Task Queue **durável em Redis/RQ (ou Celery)** — **reescopado 17/11:**
      a fila própria já está **em produção desde 14/11** (`core/task_queue.py`
      com `RetryPolicy`, backoff, dead letter, persistência JSON, poda de
      concluídas, rotas `/admin/tasks*`, SSE e aba no app; 1 worker, custo
      medido de +5,1 MB e 0,23% de core por task de LLM). O que sobra do item
      original é só **fila distribuída/multi-processo** — desnecessária para
      este servidor enquanto houver um processo. Reabrir se aparecer segundo
      nó ou volume que a fila de arquivo não dê conta. **FECHADO 28/11:**
      fila própria em produção cobre o caso; nenhuma fila distribuída a fazer.
- [x] R2: Circuit Breaker em chamadas externas — feito sem `pybreaker`, por
      provider de LLM (`core/resilience.py`); bulkhead dispensado (ver §3)
- [x] R5: Eval Framework (LOCOMO subset + custom benchmarks) rodando no CI —
      **ENTREGUE 28/11:** `evals/locomo.py` + `evals/locomo_subset.jsonl`
      (3 conversas, **69 turnos**, **27 perguntas**: single-hop, multi-hop,
      temporal e adversarial) e `evals/benchmarks.py`, que junta isso ao eval
      de respostas já existente. Medido: **produção recall@5 93% / MRR 0,889 /
      0 falsos positivos**; **turnos recall@5 100%**. Gate = piso publicado +
      baseline (`evals/baseline-locomo.json`) e roda no CI (`python -m
      evals.benchmarks`). Dois furos reais apareceram na primeira medição:
      **(1)** posses se substituem entre si ("tenho um gato" some quando
      depois entra "tenho uma bicicleta", mesma entidade `possui`); **(2)**
      radical `prefir-` da pergunta não casa com `prefer-` do fato. Ambos
      ficam no exame (falha visível) até consertar. `tests/test_eval_locomo.py`:
      **27 testes**
- [x] Documentação de arquitetura atualizada (`docs/ARCHITECTURE_v2.md`) —
      **FEITO 13/11:** arquivo com 300 linhas (grafo, memória, fila, segurança,
      observabilidade) publicado em `origin/master` no lote `93aadd7`.

- [x] **Snapshot HD (hd_arquivos) falhou por ilegível novo entre a varredura
      e o rsync — CORRIGIDO 15/12 (nasceu do achado do /health após o deploy
      do APK).** Medido: às 03:51 o `meta.json` do WAL do Tempo (uid 10001,
      `0600`, nome do tenant trocando a cada rotação) nasceu depois da
      varredura `_achar_ilegiveis`; o rsync devolveu rc=23 `Permission
      denied` e derrubou o snapshot inteiro (o agendado das 04:03 já
      funcionou porque o arquivo entrou no recibo — 14 ilegíveis). Correção
      em `core/hd_backup.py`: rc=23 com `send_files failed to open ...
      Permission denied` do remetente entra no recibo e o rsync repete (até
      2 vezes); qualquer outro rc=23 continua falhando. `tests/test_hd_
      backup.py` 55 → **57 passed** (+2: corrida com fake rsync e rc=23 que
      não é ilegível). `.tmp_` órfão de 16G da rodada falha removido
      (Arquivos 65G livres). Restart verde do `od-core` aplica a correção.

---

## 5. MÉTRICAS DE SUCESSO (KPIs)

| KPI | Baseline (atual) | Target (12 sem) | Medição |
|-----|------------------|-----------------|---------|
| **Orchestrator p95 latency** | ~3-5s | < 1.5s | OTel histogram |
| **RAG retrieval p95** | ~1.5s | < 400ms | OTel histogram |
| **Cache hit rate (RAG)** | ~15% | > 40% | Prometheus gauge |
| **Memory recall (LOCOMO)** | ~60% | > 85% | Eval framework |
| **Error rate** | ~0.5% | < 0.1% | Counter |
| **Cold start (import do core)** | ~2.3s | < 800ms | `python -X importtime -c "import core"` |
| **Duração da suíte de testes** | 190s | < 120s | `pytest -q` |
| **Duração do hot-reload de ferramentas** | N/A | < 2s | Teste manual |

---

## 6. RECURSOS NECESSÁRIOS

| Recurso | Estimativa | Notas |
|---------|------------|-------|
| **Tempo desenvolvedor** | 12 semanas (1 dev full-time) | Pode ser paralelizado em 2-3 tracks |
| **Infra observabilidade** | Grafana Cloud (free tier) ou self-hosted | ~$0-50/mês |
| **Redis** | Já existe (cache LLM) | Upgrade para Redis Stack (RediSearch + JSON) |
| **Vector DB** | Chroma/FAISS local | Considerar Qdrant ou Milvus se escalar |
| **LLM para eval** | GPT-4o-mini / Gemini 2.5 Flash | ~$5-10/mês para eval contínuo |

---

## 7. RISCOS E MITIGAÇÕES

| Risco | Probabilidade | Impacto | Mitigação |
|-------|---------------|---------|-----------|
| Migração orquestrador quebra fluxos existentes | Alta | Alto | Feature flag: `ORCHESTRATOR_V2=1`, rodar em shadow mode 2 semanas |
| OTel adiciona overhead de latência | Baixa | Médio | `BatchSpanProcessor` + `max_queue_size=2048`, sampling 10% em produção |
| Memory graph cresce sem controle | Média | Médio | TTL padrão 90d, consolidação semanal, `max_nodes=100k` por user |
| Async migration introduz race conditions | Média | Alto | Testes de carga (locust) + property-based testing (hypothesis) |
| Eval framework não correlaciona com UX real | Média | Médio | Incluir feedback do dono (thumbs up/down no chat) como sinal |

---

## 8. PRÓXIMOS PASSOS IMEDIATOS (ESTA SEMANA)

> **Revisado em 07/12 (Freebuff/Buffy).** A lista de 10/11 estava defasada:
> dois itens já estavam entregues sem marcação e um terceiro virou
> desnecessário por medição. Estado real abaixo; a fila viva do dia está no
> fim da seção.

1. ~~Criar branch `feat/arch-v2`~~ — trabalho segue em `master` com gate verde por item
2. ~~Implementar F2 (OTel)~~ — **entregue em 10/11** (`core/telemetry.py`); resta infra do coletor
3. ~~Adicionar `pyproject.toml` dependências~~ — **RESOLVIDO, e não do jeito previsto (verificado 07/12):** `pyproject.toml` existe desde 13/11 e declara `opentelemetry-sdk` + exporter OTLP (linhas 30-31). `rank-bm25` **não é necessário**: o I2 ligado em 25/11 usa o BM25 próprio de `memory/rag.py`. `redis` não está instalado e não tem uso. **Resta real (resolvida em 07/12):** `sentence-transformers` estava instalado no `.venv` mas não declarado. **Correção do diagnóstico:** ele não é dependência do projetos — `core/embeddings.py` o importa dentro do provider local, com fallback, e os testes falseiam o módulo. O certo era um **extra opcional**, criado como `local-embeddings` (fora de `full`, porque puxa `torch` de ~1,2 GB).
4. ~~Criar `docs/ARCHITECTURE_v2.md`~~ — **existe desde 06/12** (18 KB, 7 seções, 125 actions). **Resta:** os diagramas são ASCII em bloco de código, não Mermaid (0 ocorrências de `mermaid` no arquivo).
5. ~~**Agendar sync semanal** com dono para revisar progresso e ajustar prioridades~~ — **ENTREGUE 08/12 a pedido do dono ("domingo às 20h")**: `tools/resumo_semanal.py` monta o retrato do estado real (versão/commit e árvore, `od-core` + `/health`, migração de filmes, HDs, commits da semana, pendências abertas no TODO e o próximo da fila) e manda no Telegram via `od-sync-semanal.service`, disparado por `od-sync-semanal.timer` (`OnCalendar=Sun *-*-* 20:00:00`, `Persistent=true`, sem `Requires=` para não rodar no boot). Prova viva: execução manual 08/12 09:25, `Result=success`, `telegram=ok`. **Ajustado a pedido do dono no mesmo dia:** agora **só avisa quando há algo fora do normal** (`avaliar_alertas`: commit não publicado, árvore suja, `od-core` parado ou `/health` ≠ `up`, disco < 10% ou 10 G, migração 6 h sem registro, destino < 20 G); semana sã fica em silêncio no Telegram e o retrato completo vai para o journal. **13** testes em `tests/test_resumo_semanal.py`.
6. ~~**Bluetooth pairing:** celular emparelha mas falha na autenticação (PIN 0000) — agent D-Bus registra mas `AuthenticationFailed`; tentar outro dia com `bluetoothctl --agent` ou `bluez-test-device`. **Depende do celular na mão.**~~ **RESOLVIDO 08/12:** testado com o celular do dono — falha **antes** do PIN (`AuthenticationFailed` em ~1 s, sem prompt, + `hci0: hardware error 0x2d`), então o limite é o dongle HCI 2.0. Virou **compra** em `/compras` #1.

### Fila viva em 07/12 (na ordem em que deve ser feita)

1. ~~**`badblocks` da MIDIA**~~ — **CONCLUÍDO 07/12 22:11: 0 setores ruins** (ver §4).
2. ~~**Mover o cabo do HD Arquivos para porta USB 3.0**~~ — **FEITO 07/12: 39,4 → 99,5 MB/s** (2,5×, as duas HDs nas azuis traseiras).
3. ~~**Retomar a migração dos filmes**~~ — **RODANDO desde 08/12** como `od-migracao-filmes` (158 pendentes em 09:05); o descanso caiu de 2 h para **30 min** a pedido do dono (08/12), com o gasto de CPU limitado por nice/ionice + PSI.
4. **Jellyfin** — **bloqueado em decisão do dono** (organização das bibliotecas); ele mesmo pediu "não agora".
5. **Stirling-pdf no auto-estacionar** — precisa ligar o access log do Jetty, o que exige **recriar o container** (estado externo, só com ordem).
6. ~~**Declarar `sentence-transformers`** no `pyproject.toml`/`requirements.txt`~~ — **FEITO 07/12 como extra opcional, não dependência dura.** Verificado que `core/embeddings.py` importa o pacote **dentro do provider local** (linha 87), com fallback quando falta, e que `tests/test_embed_hybrid_cobertura.py` **falseia o módulo** — então ele nunca foi requisito de instalação. Declarar como dependência normal puxaria **`torch` (~1,2 GB)** para todo mundo, inclusive quem só usa o provider remoto. Criado o extra `local-embeddings` no `pyproject.toml`, fora do `full` de propósito.
7. **I1 Semantic Cache** — módulo e testes prontos, mas **sem Redis instalado e sem demanda medida**; não acender por si.

Itens de compra/hardware (medidores de energia — o nobreak foi fechado em 08/12 —, 2º nó de comunicação, backup fora da máquina) **saíram desta fila**: desde 08/12 vivem em **`/compras`** (regra 31), como compra e não como pendência. A fila da máquina não tem item de compra.

---

## 9. IDEIAS DO DONO — `txt.txt` de 21/11/2026

Anotadas como vieram, sem inventar escopo; a ordem e o tamanho ficam com o
dono. O que já existe e o que falta está em cada item.

- [x] **APK: foto da peça → identificar → cadastrar no Homebox.**
      Escopo: tirar foto pelo app, mandar para o OD, a visão propor
      nome/tipo/marca e o cadastro cair no Homebox com a foto anexada.
      Já existe: `tools/vision/` (detector de faces — serve de base, não de
      identificador de peça), action `homebox_criar` com local/fabricante/
      modelo/série e `registry` com foto. Falta: modelo de reconhecimento de
      peça (ou consulta à cadeia de LLM com visão), confirmação do dono antes
      de gravar e o vínculo foto ↔ entidade do Homebox.
      **FASE A (servidor) ENTREGUE 08/12** — desenho aprovado pelo dono:
      `core/vision_peca.py` (Gemini vision, JSON estruturado, foto em
      `data/homebox_fotos` com TTL 1 h), rota `POST /homebox/identifica`
      (admin, devolve proposta + `foto_token`, nunca grava), anexo via
      `HomeboxClient.anexar_arquivo()` (multipart do swagger, rota até então
      sem uso) e `homebox_criar` com `foto_token` em **2 passos** (Padrão B:
      1ª chamada só confirma, repetição idêntica cria + anexa; sem token o
      comportamento antigo fica intocado). Gate 6478 passed (+45), prova viva
      200 em 6,4 s ("Martelo demolidor", confiança 0,8) — detalhe no
      CHANGELOG 10ª parte.
      **FECHADO 10/12 — FASE B (APK) ENTREGUE E PUBLICADA** a pedido do
      dono ("assim já entra em produção"): `image_picker` (câmera/galeria,
      1600 px/q85, permissão de câmera em runtime), `OdApi.identificarPeca`
      + `OdApi.criarPecaComFoto` (2 passos, params idênticos), tela
      `FotoPecaScreen` (foto → proposta **editável** → confirmação →
      resultado com `foto_anexada` ou falha honesta) com entry na aba
      Verificar; seletor de foto injetável nos testes. Flutter **305
      passed / 2 skipped** (+12), gate Python 6478/0, build `1.48.1+2092`
      publicado em `site/` (versionCode conferido por aapt, `/app/version`
      servindo 2092) — detalhe no CHANGELOG 11ª parte. **Validação no
      celular do dono** é o passo restante (instalar por cima e rodar o
      fluxo).
- [x] **Abrir o Homebox pelo site.** — **FEITO 30/11.** Decisão: **link
      direto na LAN**, não túnel. Motivo medido: o Homebox é um SPA Nuxt de
      raiz (HTML pede `/_nuxt/…`, API em `/api/v1`) e sob subcaminho não
      carrega — em `:8443/homebox` a página responde 200 mas o asset de raiz
      dá 404 (Vaultwarden) e só `/homebox/_nuxt/…` responde; por isso ele
      **não** entra no portário `/f/*`. Implementação: `GET /homebox` no
      od-core com o MESMO portão do portário (`_portal_admin`), atrás de
      `AUTH_EXEMPT_PATHS` (navegador não manda header); anônimo → 302 para o
      login com `?next=/homebox`, conta comum → 403, dono → 302 para
      `http://192.168.0.205:8470/` (endereço só no servidor,
      `OD_HOMEB_LAN_URL` sobrescreve — o JS/HTML público não ganha IP da
      casa). No site, o item 📦 Homebox entra no ⋮ e na barra lateral
      **só** com `role=admin` do `/auth/me` (a mesma resposta do tema/Admin),
      antes do Admin. Provas: `test_portal_ferramentas` +5, rotas 159→160,
      harness de node do menu (dono vê nos dois, anônimo não), gate completo
      **6045 passed / 23 skipped / 0 failed** e restart verde com os 302
      conferidos ao vivo. Limite honesto: fora da rede de casa o link não
      abre (o Funnel não expõe 8470); expor na tailnet exigiria proxy com
      base URL — pauta separada, se o dono quiser.
- [x] **Ouvir a música antes de decidir o que fazer com ela.** — **FEITO
      28/11:** pré-escuta no `/radio-pro` (card "Quarentena — ouça antes de
      decidir", só para o dono): `GET /api/radio/quarentena` lista as faixas
      com o motivo de cada uma e `.../audio?id=` serve o MP3 com Range.
      `integrations/radio_quarentena.py` só lê — identificador relativo,
      extensão de áudio e `resolve()` + `is_relative_to()`; `revisar/../…` e
      caminho absoluto dão 404. Medido no acervo real: **38 faixas** (35 em
      `revisar/`, 3 em `reprovadas/`). Nada é movido/apagado: aprovar ou
      reprovar continua sendo ordem do dono. `tests/test_radio_quarentena.py`
      (28 testes). **29/11:** ativa no ar e agora com as decisões — mostra até 3
      parecidas do acervo ao lado (régua do dedupe), ✎ corrige artista/título
      (renomeia e grava TPE1/TIT2) e 🗑 apaga com `confirmar=true`; lote para
      os "Desconhecido". A Maçã foi apagada e 11 faixas viraram Raul Seixas a
      pedido; quarentena em 37 (34 + 3).
- [x] **Apagar ou trocar a curiosidade da música (29/11).** — **FEITO 29/11.**
      `integrations/radio_cantores.py`: `definir_curiosidade()` reescreve e
      `apagar_curiosidade()` apaga e **pede outra ao gerador na hora** (reusa
      `enriquecer_pendentes_em_lotes`, o mesmo do pipeline; sem Gemini cai no
      `enriquecer_fallback`). Grava os dois lugares juntos: tag `TIT3` (escrita
      em processo — o `.venv` do `od-core` tem mutagen 1.48.1; quem não tem é o
      `python3` do sistema) e a coluna `curiosidade` do `acervo.db`. Texto normalizado, teto de 400
      caracteres; faixa fora do acervo/arquivo sumido é recusada sem tocar em
      nada. Placeholder "curiosidade pendente" **não** conta como gerada
      (`gerou=false`, `placeholder=true`) — não se esconde a falha do Gemini.
      Rota `POST /api/radio/musicas/curiosidade` (gate do dono, 157 rotas; 400
      `caminho_obrigatorio`/`texto_obrigatorio`, 404 `musica_nao_encontrada`) e
      no `/radio-pro` o botão `✎ Curiosidade` (ou `＋` quando não há): o campo
      abre com o texto atual, texto novo reescreve, **vazio apaga e pede outra**
      com confirmação. Prova viva: catálogo real devolve `curiosidade` (118
      caracteres na 1ª faixa), os 4 códigos de erro conferidos na API,
      `_escrever_tit3` e a geração provados numa **cópia** em `/tmp` (nada do
      acervo editado). `test_radio_curadoria.py` **53 testes**, focados 445;
      gate completo **6000 passed / 20 skipped / 0 failed**; restart verde
      MainPID **711528**. Sem bump (`1.47.0+2085`).
- [x] **Religar quando a energia volta.** — **LADO DO OD FECHADO 30/11.**
      O aviso já existia desde 21/11 e foi conferido ponta a ponta:
      `core/queda_energia.py` (`detectar_queda`/`resumo_queda`) + sonda
      `restart` do notifier — boot recente cujo journal anterior não termina em
      `Journal stopped` vira mensagem **"Sistema voltou após queda de energia —
      ficou fora cerca de X"** no Telegram **e** push, uma vez por boot
      (`tests/test_notifier.py::test_alerta_de_boot_anuncia_queda_de_energia`,
      `tests/test_queda_energia.py`). O outro lado — **o OD voltar sozinho** —
      não era verificado por ninguém: se o linger ou uma unidade caem, quem
      avisa é justamente o serviço que não subiu, e o silêncio parece normal.
      Agora é medido: `core/boot_idempotente.py` (ler `Linger`, `is-enabled` das
      unidades essenciais; só LÊ, nunca muda nada) + check não-crítico `boot`
      no `/health` com cache de 5 min — provado ao vivo: `35 checks`, `boot: up —
      tudo volta no boot (linger=yes · od-core.service=enabled ·
      od-llm.service=enabled)`; containers do stack todos `unless-stopped`.
      `tests/test_boot_idempotente.py` **11 testes** (linger desligado e unidade
      `disabled` reprovam; leitura impossível não reprova por achismo).
      **Fica só o que é físico:** conferir `AC Recovery = Power On` na BIOS do
      OptiPlex — sem isso não há software que religue a máquina (passo
      documentado em `docs/CONTINUIDADE.md`). Gate **6058 passed / 23 skipped /
      0 failed**.
- [ ] **Conexão com a Meta (WhatsApp Cloud API).** Preparada em 21/11:
      `integrations/meta.py` + rotas `GET/POST /webhook/meta` (verificação
      `hub.challenge`, assinatura `X-Hub-Signature-256`, texto → orquestrador
      → resposta pelo Graph API). App **criado pelo dono em 10/12**
      (App ID 1909348087168551). **IMPLANTADO 01/01/2027:** os 3 valores
      chegaram no `txt.txt` e `tools/meta_configurar.py --de-txt --aplicar`
      gravou no `.env`, reiniciou o `od-core` e provou — Graph **200**
      (número `+1 555-171-2495` Test Number), health **200** (achado:
      `/health` exige `X-API-Key` com `auth_all` ligado por padrão — sonda
      da ferramenta corrigida), log `Webhook da Meta (WhatsApp) plugado`,
      `POST` 503→**403**; E2E assinado com o app secret → **200** (errado →
      403); challenge pelo Funnel **200**; token USER de 60 dias (expira
      02/03/2027). **AO VIVO 14h05–14h16:** 3 mensagens recebidas
      (`meta:5518996066271`) e 3 respostas geradas; Graph aceitou todos os
      envios (200 + wamid). **Dono conferiu no painel: precisou cadastrar
      a empresa na Meta e aguarda aprovação (~2 dias)** — por ordem dele o
      nº 5 **voltou para o fim da fila** até poder ser concluído.
      **Falta (painel da Meta do dono, 2 cliques):** apontar o
      webhook para `https://nicky-server.tail1b1f51.ts.net/webhook/meta` +
      verify token → *Verify and save* → assinar **messages** → teste de
      mensagem. Relatório técnico exato (linguagem, portas, rotas, auth,
      Funnel, Homebox) + **`docs/META_CONEXAO.md` §9** (estado, fluxo e
      prova da implantação).
- [x] **Reexecutar o espelho de segredos do cofre** (sugestão de 30/11,
      escolhida) — **FEITO 30/11:** escrita **28/28 gravados+conferem** (cofre
      com 30 itens) e `--check` independente **28/28, rc=0**. No caminho, o
      aviso do próprio espelho achou **7 segredos vivos do `.env` fora da
      allowlist** (FlatNotes x2, rádio, AzuraCast, Grafana, Meta verify, sudo)
      — entraram e agora têm cópia no cofre. `test_vault_env_mirror`: 7 passed.
- [x] **Perguntar ao OD ao vivo qual modelo respondeu** (sugestão de 30/11, não
      escolhida) — **FEITO 02/12, e a prova reprovou o prompt:** a primeira
      pergunta real voltou `llm_used=groq` com a resposta *"O modelo Gemini da
      cadeia Omega Drakon está respondendo"* — o modelo **adivinhava** o elo,
      porque o prompt pedia "diga qual da cadeia respondeu", algo que ele não
      vê. Corrigido em `agents/nicky_virthy/personality.py`: agora o prompt
      diz que o elo é visível só para o runtime e manda apontar o campo
      `llm_used` (e o `/capabilities`), proibindo afirmar provedor específico.
      Prova viva depois do restart (MainPID 837799): a mesma pergunta voltou
      *"A cadeia de resposta é Groq → Gemini → Qwen local. O modelo efetivo
      está indicado no campo llm_used da resposta."* com `llm_used=groq` e
      `cached=false`. Guarda: `test_motor_nao_pede_para_adivinhar_o_elo` nos
      3 papéis. Gasta 1 requisição da cota (foram 2: a que reprovou e a que
      provou).
- [x] **Botão de religar ferramenta estacionada no `/admin`** (sugestão de
      30/11 da conversa sobre estacionar, escolhida pelo dono — *"ja ia mesmo
      pedir o botão"*) — **FEITO 30/11:** seção "Ferramentas estacionadas" no
      painel com chips verde/âmbar e botão **Religar** por ferramenta parada
      (`GET /api/nomad/estado` cruza container + sonda; `POST
      /api/nomad/religar` roda `compose start` com argv fixo, 400 em serviço
      desconhecido **sem tocar no docker**). `tests/test_nomad_religar.py`
      **17**, rotas 160 → 162, gate **6120 / 16 / 0**, restart verde MainPID
      2577520 e ida-e-volta provada ao vivo (religou `it-tools` e voltou a
      estacionar). Resolve: dono sem terminal religa em 1 clique.
- [x] **Desligar sozinho após X horas sem uso** (pedido do dono 30/11, logo
      após o botão de religar — *"religar… ela volta a desligar depois de um
      tempo sem usar, 24 horas?"*) — **FEITO 02/12, com 24 h (número fechado
      pelo dono):** `tools/monitor/ociosidade.py` + `od-ociosidade.timer`
      (15 min) lêem o log, descartam as nossas sondas de 10 s, e após 24 h
      sem uso rodam `docker compose stop` (argv fixo, só serviço do catálogo).
      Religar/reboot recomeça a contagem; log ilegível nunca para nada.
      Sinal medido: `it-tools`/`cyberchef` gravam UA (separável), `flatnotes`
      grava caminho/método sem UA e `stirling-pdf` **nada** — por isso o
      padrão era `it-tools,cyberchef`. **Atualizado 02/12:** o caderno entrou
      por ordem do dono (*"coloque o caderno também, se ele ficar mais de 24
      horas sem uso"*) — padrão agora `it-tools,cyberchef,flatnotes`; abrir
      uma nota gera linha fora de `GET /` e conta como uso, então uso
      frequente nunca chega no limite. Prova:
      `tests/test_ociosidade.py` **29 passed**, timer instalado com primeiro
      ciclo no journal e `/health` mostrando `estacionada` com agregado `up`.
      No ensaio real o script estacionou as duas por falso ocioso (usava o
      `StartedAt` de 37 h sem ler o log) — corrigido com regressão e as duas
      religadas no mesmo turno.
- [x] **/health e Telegram não gritam com ferramenta estacionada de propósito**
      (pedido do dono 30/11 — *"um jeito do health não ficar me incomodando…
      foi eu quem pediu, então está OK"*) — **FEITO 02/12:**
      `core/nomad_tools.py` consulta o `compose ps -a` **só quando a sonda
      HTTP falha** (cache TTL 10 s) e container em `exited` vira
      `estacionada` (`ESTADOS_ESTACIONADA`), com `ok=True` no `/health` e
      detalhe "estacionada de propósito (container exited)"; crash não conta
      (o `unless-stopped` religa) e docker indisponível = `desconhecido`
      (nunca finge estacionada). `resumo()` ganhou `estacionadas` (fora da
      conta de `up`/`fora`) e o card do painel mostra "6/9 +3 estacionada(s)".
      Prova: `tests/test_nomad_tools.py` **118 passed** (9 novos), gate
      completo e `/health` `up` com as 3 paradas. Resolve: sinal honesto sem
      alarme permanente para parada permanente (antes: `/health`
      `ok=false · degraded` e "Ferramenta fora" no Telegram ~2 min depois).

- [x] **Stirling-pdf entra no auto-estacionar quando tiver sinal de uso**
      (achado 02/12, regra 27: anotado no fim, não na frente) — **FEITO
      11/12, pendência nº 6 fechada (ordem do dono "numero 6 mesmo,
      stirling"):** o access log do Jetty está **ligado no compose**
      (`SERVER_JETTY_ACCESSLOG_ENABLED` + `FILENAME=/logs/access.log` +
      formato com User-Agent) e `stirling-pdf` entrou em `CANDIDATOS_PADRAO`
      (hoje `it-tools,cyberchef,flatnotes,stirling-pdf`). Três pegadinhas
      medidas na sandbox antes de recriar o container: (a) sem `filename` o
      Spring 4 manda para `System.err`, misturando com o ruído de aplicação;
      (b) Jetty 12.1 recusa `%b`/`%h` (`Unsupported code %b`); (c) sem
      `%{User-Agent}i` a sonda do OD contaria como uso. **No caminho, 2
      defeitos medidos no próprio auto-estacionar (regra 25):** o `min(último
      uso, start)` fazia a janela voltar até o start a cada ciclo e as
      **linhas de boot** do container viravam "uso" para sempre (journal
      marcava `uso` a cada 15 min — **nada estacionava em produção**); e o
      **healthcheck do próprio Stirling** (`curl localhost:8080/api/v1/info/
      status`, 30 s, vindo de `::1`) cairia no access log — origem interna
      agora filtrada. Provas: `test_ociosidade.py` **40 passed** (31 → +9),
      ensaio ao vivo `estacionada=True` + `Exited (0)` e religado `healthy`.
      Resolve: parar o maior consumidor (~880 MiB) sem precisar de fé.

- [x] **Primeira mensagem após restart levava ~20 s** (achado 02/12 no item
      "perguntar ao vivo qual modelo respondeu") — **FEITO 02/12:** o provedor
      não era o culpado (Groq com o system prompt real: **0,76 s**; mensagens
      quentes: 0,85–1,96 s). O log mostrou o carregamento *dentro do request*:
      `Embedding provider initialized` → `Local embedding model loaded` (6 s) e
      a **1ª** classificação do Query Router (**8,1 s**; a 2ª 0,02 s). Novo
      `core/query_router.aquecer()` chamado no boot por
      `runtime/launcher._aquecer_llm_em_background()` (thread, uma vez, sem
      LLM, falha só loga). Prova: aquecimento **10,56 s** no boot e primeira
      mensagem depois do restart em **915 ms** (antes **20.747 ms** — ~22×).
      Gate 6140 / 24 / 0; `/health up`.
- [x] **App com todas as opções do site** (pedido do dono 02/12, anotado no fim
      pela regra 27) — *"se conseguir colocar todas as opções do site do app
      fica excelente"*, dito no contexto da quarentena (ele vai ouvir faixa a
      faixa, e o PC que está usando tem problema de som). Resolve:
      decidir a tela de cada opção e levar o que falta para o app, sem
      duplicar lógica no servidor.
      **DECISÃO DO DONO 07/12: deixe marcado (ficará aberto de propósito)** —
      *"vou atualizar o site quando essas opções forem todas resolvidas"*.
      Ou seja: o item NÃO é para fechar agora; quando ele atualizar o site,
      a lista de opções muda e aí sim se leva o que faltar para o app.
      Os 3 sub-itens abaixo já estão entregues e não se reabrem.
      **24/12 (103ª): gap medido (site × app) e opção A do estudo
      executada** — a **Loja** (criada no site em 16/12, depois da decisão
      de 07/12) e o **início da landing** entraram no app pela seção "Loja
      e início do site" do `conteudo_screen.dart` (padrão webview, página
      viva), bump **1.49.32+2099** publicado. **Item segue ABERTO** (ordem
      dele de 07/12): faltam o mapa nativo MapLibre (*"se o dono quiser"*)
      e as próximas páginas que ele criar no site — a webview acompanha sem
      rework.
      **24/12 (estudo §7): o dono confirmou o mapa nativo** — *"não uso
      muito os mapas, mas ter um melhor é sempre bom"* → **MapLibre como
      tela Flutter vai para o FIM DA FILA** (regra 27); até lá o ProtoMaps
      offline via webview continua valendo. **31/12: a união dos pedaços de
      vídeo saiu deste item e passou ao nº 8 (Jellyfin/mídias), após o dono
      apontar que 7 e 8 se sobrepunham — o app não muda por ela.**
      **31/12 (144ª, opção A escolhida pelo dono — "a"): a Área do ouvinte
      do site (`/radio-pro`) entrou no app, nativa, na terceira aba
      "Ouvinte" da tela Rádio** (`app/lib/screens/radio_ouvinte_tab.dart`):
      tocando agora, letra do ar, Traduzir letra
      (`GET /api/radio/pro/traducao`), pedir música do catálogo (busca
      `?q=`) ou por link do YouTube com recado (`POST /api/radio/pro/pedido`)
      e "Seus últimos pedidos"; sem sessão o 401 manda entrar pela aba
      Config. Prova: `flutter analyze` limpo; `flutter test
      test/radio_ouvinte_test.dart test/radio_screen_test.dart` = 13 passed.
      Bump **1.49.33+2100** publicado (APK em `site/`). **Item segue ABERTO**
      só pelo mapa nativo MapLibre (fim da fila) e próximas páginas do site.
      **31/12 (145ª, ordem do dono "então conclua o 7, crie o mapa nativo"):
      o mapa nativo MapLibre entrou no app** — `app/lib/screens/mapa_screen.dart`
      (`maplibre_gl 0.28.2`, MapLibre Native 13.7.1) + `GET /api/mapa/estilo`
      no servidor (estilo escuro do site com URLs absolutas; `offline` via
      `pmtiles://` do Brasil, `online` raster OSM). ProtoMaps saiu da webview
      no Conteúdo. Prova: `flutter analyze` limpo; 9 passed no app; 7 passed
      em `tests/test_mapa_estilo.py`; bump **1.49.34+2101** publicado.
      **Nº 7 FECHADO (31/12, 145ª):** todos os sub-itens estão no app.
      **31/12 (146ª, correção do dono): coordenada da casa no mapa estava
      errada** — o site (`protomaps.html`, `CASA`) e o app (`mapa_screen.dart`,
      `kCasaLatLng`) usavam `-21.8713, -51.8505` (o comentário dizia "HA").
      Corrigido para **-21.869759, -51.851196** — Rua General Osório, 640,
      Vila Carmem, CEP 19407-018, entre Operários e São Bento (CNEFE 2022 do
      IBGE). Bump **1.49.35+2102** publicado. O **Home Assistant** também
      estava com o ponto errado (`-21.8712863, -51.8505497`, origem do
      `CASA` antigo) e foi corrigido pelo WebSocket (`config/core/update`)
      para `-21.869759, -51.851196` — `GET /api/config` ao vivo confirma.
  - [x] **Rádio (Ao vivo + Quarentena) — FEITO 02/12:** aba nova no app
        (`app/lib/screens/radio_screen.dart`, entre Painel e Verificar; nav
        8 → 9 abas). Ao vivo: player do stream (`:8600/radio.mp3` em HTTP,
        `/radio.mp3` em HTTPS) + `GET /api/radio/agora`, atualizando a cada
        15 s. Quarentena: pré-escuta por faixa (baixa com credencial e toca
        dos bytes — a lib de áudio não manda header), chips de motivo com a
        contagem real, "Maiores primeiro", **aprovar** com gênero,
        **corrigir** artista/título e **apagar** com confirmação. Prova:
        `flutter analyze` limpo, **6/6** no teste novo, suíte do app
        **273 passed / 2 skipped / 0 failed**. **APK 1.47.1+2086 gerado e
        publicado** (`site/OmegaDrakon*.apk`, `aapt` conferindo os dois): a
        aba chega ao celular instalando por cima ou pelo atualizador do app.
        Faltou só o dono instalar.
  - [x] **Marketplace — FEITO 02/12:** tela no app empurrada pelo card do
        Painel, com busca, filtros (categoria/tag), instalar/desinstalar,
        detalhes com avaliações e envio de 1–5 estrelas. Achado no caminho
        (regra 25): **todas as rotas `/admin/marketplace/*` respondiam 503**
        porque `APIConfig` não tinha o campo `marketplace` — o serviço nunca
        era construído; corrigido no servidor com 3 testes novos. Prova:
        `app/test/marketplace_screen_test.dart` **6/6**, app **279/2/0**,
        Python **6145/24/0**, APK **1.47.2+2087** publicado. O catálogo real
        está vazio (nenhum plugin assinado publicado).
  - [x] **Páginas de conteúdo — FEITO 02/12:** `conteudo_screen.dart` com
        Legado, Ecossistema (Marca Mãe, Systems, Living Systems, Nicoly
        Valentina, FAB), Avatares da Plêiade, Histórico e ProtoMaps; card
        "Conteúdo do site" no fim do Painel. Decisão de 19/10 (sem webview)
        **revista a pedido do dono**: a leitura agora é in-app
        (`pagina_site_screen.dart`, `webview_flutter 4.14.1`), com "Abrir no
        navegador" no menu. Prova: **2/2** no teste novo, app **283/2/0**;
        bump **1.47.3+2088** com o APK **já publicado** em `site/`
        (`verificar_apk_versao.py`: OK; build de 03/12 21:32) — falta o dono
        instalar por cima. O mapa nativo com MapLibre fica para o fim, se o
        dono quiser.
- [x] **MIDIA (HD "Filmes") na USB frontal desconecta ao religar** —
      **CAUSA MEDIDA 06/12 + DEFESA IMPLEMENTADA** (autor: Freebuff/Buffy). O
      `TERM` **não** veio do disco nem de timeout: foi um **stop job do
      systemd**, que a unit `systemd-fsck@.service` recebe por
      `BindsTo=<by-uuid>.device` quando o link do device sai do ar; com
      `recovering journal` em andamento o `blkid` deixa de ler o superbloco, o
      udev remove o `/dev/disk/by-uuid/…` e a unit é parada — assinatura
      idêntica ao bug aberto **systemd#43695** (relato equivalente em
      home-assistant/supervisor#7374: `recovering journal` → `status=15/TERM`
      → `Stopped`, sem `Stopping`, sem OOM, sem timeout). Confirmado por
      medição nos boots: -4 (06/11), -3 (26/11) e -2 (02/12) fizeram
      `MIDIA: clean` em <1 s e nunca caíram; no boot -1 (04/12) o replay
      levou >7 s e a unit morreu em `Failed with result 'signal'`.
      **Defesa implementada:** `tools/validar_pos_reboot.py` agora confere as
      duas HDs do fstab e **remonta** a que ficou de fora
      (`systemctl start <unit>` + espera), reportando no Telegram e em
      `data/pos_reboot.json` — antes o fsck morto deixava `/home/alex/dados`
      vazio e ninguém era avisado. **Prova:** `tests/test_validar_pos_reboot.py`
      **27 passed** (3 testes novos: remontou / disco ausente / vira problema)
      e execução real no host `HDs: dados=montado, Arquivos=montado`.
      **Parte 2 autorizada e feita (06/12):** o dono liberou
      (*"a parte 2 se já puder fazer está liberado também"*). Medido que drop-in
      com `BindsTo=` vazio **não** remove a dependência herdada (systemd 255
      mescla por arquivo); o caminho é override da unit inteira: novo
      `systemd/systemd-fsck@.service` (fábrica sem `BindsTo=`) +
      `systemd/install-fsck-override.sh`, instalado em `/etc/systemd/system/` e
      provado — `systemd-fsck@…f2c818bc… sem BindsTo | infinity shutdown.target`
      (instância da Arquivos também limpa; `systemd-analyze verify` sem erro).
      Guarda: `tests/test_systemd_units.py` **8 passed**.
      **Continua com o dono:** só o físico — passar a MIDIA para a USB traseira
      (HD desmontada e liberada em 06/12, cabo seguro).

- [x] **`runtime/setup/setup-server.sh` ainda assume `/dev/sdb1`** (achado
      06/12, ao voltar a MIDIA como `sdb` em vez de `sdc`): o instalador
      antigo faz `mount /dev/sdb1 /home/alex/dados`, `mkfs.ext4 /dev/sdb1` e
      grava a linha do fstab pelo caminho de device. Nome de device muda com
      a ordem de plug — o fstab e as regras udev já usam UUID, o script
      ficou para trás (e o `grep -q '/dev/sdb1'` no fstab acrescentaria linha
      duplicada, já que hoje a entrada é por UUID). Resolve: trocar por
      `UUID=` (ou `by-uuid`), tornar a checagem idempotente e ajustar
      `tests/test_setup_script.py`. Não corrigido em 06/12 por ser instalador
      de máquina nova (não roda no servidor em operação) e por exigir teste
      real para não piorar o que hoje funciona.
      **CORRIGIDO — verificado 07/12:** as duas partes do plano já estavam
      no ar pelas sessões da tarde de 06/12 e o checkbox ficou aberto por
      descuido. `76a21fb` (12:52) converteu para **UUID com auto-descoberta**
      (`findmnt -no UUID`), checagem **idempotente** (`grep -c
      "^UUID=$UUID_DADOS"`) e `mkfs` só com `OD_DADOS_FORMATAR=1`; `cf0a687`
      (16:28) levou `MONTAGEM` para **`/home/alex/Midia`** (o
      `/home/alex/dados` nem existe mais). **Prova:** `grep -rn 'sdb1'
      runtime/` = **0 ocorrências**; `tests/test_setup_script.py` **13
      passed** (asserts `"/dev/sdb1" not in script`, `UUID=$UUID_DADOS
      $MONTAGEM` e idempotência no ar).
- [x] **Verificação do backup externo comparar de verdade** — **FEITO 06/12**
      (autor: Freebuff/Buffy; pedido do dono: *"traga o script para dentro do
      repositorio, nada deve ficar fora do controle de OD"*). O `du -sb` saiu:
      `tools/verificar_backup_externo.py` conta **arquivos comuns + soma do
      `st_size`** dos dois lados (a mesma grandeza em ext4 e NTFS), lê o
      manifesto `backup_externo/pares.txt` (mesma lista que o rsync copia) e
      devolve 0/1/2. Veredito com dente: divergência **remove o `.concluido`**
      e escreve `DIVERGENCIA.txt` na HD (o próximo boot refaz a cópia);
      `rsync` com rc fora de 0/24 também derruba o veredito. **Prova real**
      (`--verificar` contra o backup de 04/12, com a HD ligada): 3D, zim e
      llama **ok byte a byte**; `opencode` e `OpenClaude-data` **viva**
      (fontes crescem — medido 9 arquivos novos de 04/12 22:23 em diante);
      `OmegaDrakon-backups` **sobra** (cópia fria sem `--delete` preserva o que
      saiu da origem) → `veredito: OK`, exit 0. **18 testes** novos/ajustados.
      No caminho, dois defeitos reais pegos pelo teste: mount FUSE morto era
      lido como "0 arquivos" (virou `OSError`/exit 2) e o default do manifesto
      estourava `IndexError` dentro do container (`/verificar.py`).

      **Consolidação feita:** `backup_externo/` no repo (`backup_externo.sh`,
      `pares.txt`, `Dockerfile`, `instalar.sh`, `od_autostart.sh`, `README.md`);
      imagem reconstruída do repo e container recriado; cron `@reboot` aponta
      para o repo; os três arquivos órfãos de `/home/alex/backup_externo/`
      foram **removidos** (só o `logs/` fica lá, é onde o container escreve).
- [x] **`od-io-probe` falha intermitente com `PermissionError` no `.tmp`** —
      **CAUSA MEDIDA E CORRIGIDA 06/12** (autor: Freebuff/Buffy). Não era
      permissão de arquivo: a sonda estava instalada **duas vezes** —
      `/etc/systemd/system/od-io-probe.service` **e**
      `~/.config/systemd/user/od-io-probe.service` (arquivos byte-idênticos,
      `diff` rc=0). Os dois timers disparavam a cada 5 min e escreviam no
      **mesmo** `data/io_monitor.json.tmp`; quando um abria o temporizador que
      o outro acabara de criar (`root:root`), levava `EACCES` — daí ser
      intermitente e cair sempre no 2º `ExecStart`. Correção: timer de usuário
      `disable --now`, units de usuário removidas e `daemon-reload`; saiu o
      `Requires=` do timer (mesmo defeito do `od-suplentes`, 04/12) e a unit
      do sistema foi reinstalada sem ele. **Prova:** dois `systemctl start
      od-io-probe.service` seguidos, **rc=0** nos dois, nenhum `.tmp` sobrando
      e `Finished` no journal. Guarda: `tests/test_systemd_units.py` **9
      passed** (dois timers corrigidos sem `Requires=`).
      **Fica no backlog:** os outros 5 timers (`od-pg-dump`, `od-os-updater`,
      `od-ociosidade`, `od-memory-consolidate`, `od-pg-restore`) ainda usam
      `Requires=` — mesmo padrão, fora do escopo deste lote.
- [ ] **Fonte do Pi 3B: medir subtensão e, se preciso, trocar por 5 V ≥ 2,5 A**
      — resolve a margem curta da fonte SEMP 5 V 2,2 A (11 W) contra os
      2,5 A (12,75 W) recomendados. **Prós:** mede-se no primeiro acesso com
      `vcgencmd get_throttled` (0x0 = ok; bit 0/16 = subtensão agora/já
      ocorreu) e `dmesg | grep -i voltage`; fonte oficial ou 5 V 3 A com cabo
      curto elimina reinícios sob carga. **Contras:** compra nova só se a
      medição mostrar problema; a fonte atual deve bastar para o Pi sozinho
      (rede + SSH + vigia). **Estado:** aberto; espera o Pi na rede.
- [ ] **Primeiro boot do Pi na rede: encontrar o Pi e fazer o `ssh od@<ip>`**
      — resolve a busca na LAN que ainda não achou MAC Raspberry (`b8:27:eb`)
      (arp-scan nas duas interfaces, `nmap -sn`, ARP/DHCP por 45 s, IPv6).
      **Prós:** fecha o primeiro boot; depois vêm `apt full-upgrade`,
      `vcgencmd get_throttled`, nome estável, vigia e chave SSH. **Contras:**
      depende de o dono conferir cabo Ethernet nos dois lados, LEDs e
      encaixe do cartão (não testável do servidor). **Estado:** aberto;
      aguardando o dono.

### Versão 14 `Omega Drakon` — popular com as 13 versões + bíblias físicas (guardado 20/12, ordem do dono)

> Dono (20/12): *"as faltas da 14 é justamente onde vai me ajudar. vou
> popular com os dados das outras 13 e mais as informações das minhas
> bíblias"*; *"guarde no TODO e vamos para o próximo"*. Mapa completo em
> `docs/BANCOS_RASP_TABELAS.md` §5, §11 e §12. **As 13 versões não são
> tocadas** (decisão do dono, 20/12); só a 14 será completada.

- [ ] **Texto da versão 14**: hoje 0 versículos. Escolher a versão base
      dentre as 13 e tratar o que as outras têm: 24.504 linhas com tags HTML,
      10.433 com quebra de linha, 24.586 com espaço nas bordas, 8 referências
      ausentes em algumas versões e 794 vazios (alerta do que evitar). As 2
      duplicatas da Basic English não serão tocadas. Avaliar índice único em
      (versão, livro, capítulo, versículo) para a 14.
- [ ] **Campos de livro (76 livros)**: autores reais em `biblia.autor` (hoje
      1 linha "Desconhecido" usada por todos) e os 4 campos de pesquisa
      (`liv_data`, `liv_assunto`, `liv_tema`, `liv_proposito`) hoje vazios em
      65 de 76.
- [ ] **Estudo**: `biblia.estudo` tem 39 linhas só de Gênesis 1–18 e
      `est_estudo` vazio em todas; falta o texto de estudo de todos os
      livros.
- [ ] **Estrutura nova** (não existe no banco): índice temático por assunto,
      índice doutrinário, notas de rodapé e comentário por versículo — o site
      PHP antigo previa `titulo`, `assunto`, `estudo` e `capver` por
      versículo, mas essas tabelas não foram importadas.
- [ ] **Entrada dos dados das bíblias físicas**: o dono vai mandar as
      informações; definir o formato (texto, planilha ou fotos) antes de
      importar.

### Estação meteorológica — recriar do zero no futuro (guardado 20/12, ordem do dono)

> Dono (20/12): *"estação está desativado no momento, coloque no TODO para
> recriar no futuro e jogue esse banco no backup, quando criarmos outro vamos
> iniciar do zero com os campos certos"*. O schema `estacao` (tabela `dados`,
> 14.497 linhas, sensor `Uno`, 22/11/2023 a 18/03/2024) foi **retirado do
> banco** e está em
> `data/legado_cartao_drakon_2026-12-19/bancos_retirados/estacao_2026-12-20.sql.gz`
> (fora do Git; 14.497 linhas no dump conferidas).

- [ ] **Recriar a estação meteorológica do zero**, quando o dono quiser,
      com os campos certos desde o início: desenhar a tabela nova (sugestão:
      id, data/hora com fuso, sensor com identificador, temperatura em °C,
      umidade em %, com chave e índice; as colunas em Fahrenheit e o índice
      térmico calculado podem ficar fora ou ser derivados). Calibrar/conferir
      a posição do sensor (os dados antigos tinham 18–49 °C e 21–39 % de
      umidade). Nada migrado: começa vazia.
      **[~] 01/01/2027 — INICIADA (Freebuff/Buffy):** ordem do dono *"pode
      iniciar criando com os dados da internet e no futuro vamos adicionado
      os sensores esp. tudo guardado no banco de dados do sistema"* e *"temos
      o Home Assistant no sistema, porque pede informação de outra fonte"*.
      Fonte = Home Assistant (`weather.forecast_casa`); tabela
      `public.estacao_leituras` no PostgreSQL do sistema (id, ts timestamptz,
      sensor, origem internet/esp, temperatura_c, umidade_pct, vento_kmh,
      chuva_mm, pressao_hpa, codigo_tempo, condicao, fonte, criado_em;
      UNIQUE (sensor, ts) + índice em ts); coleta horária em
      `tools/estacao_coletar.py` + `od-estacao-coletar.timer`; porta de
      entrada ESP pronta (`registrar_leitura_esp`, origem='esp'). **01/01/2027
      (mesmo dia):** coleta passou a **10 min** e grava **só quando a leitura
      muda**; card do tempo de `/dashboard` e `/admin` virou link para
      `/estacao` (dados + 4 gráficos SVG + tabela recente; API
      `/api/estacao/dados` com sessão). Detalhe em
      `docs/ESTACAO_METEOROLOGICA.md`. **01/01/2027 (noite, Freebuff/Buffy):**
      planejamento de construção dos sensores em
      `conhecimento/planos/ESTACAO_METEOROLOGICA_CONSTRUCAO.md` (mapa mental,
      BOM conferido no Homebox, guia de montagem, pinos, fases); itens que
      faltam na lista `/compras` categoria `estação meteorológica` (#8–#16:
      BME280, jumpers/resistores, PETG branco, caixa IP65, fonte USB, DHT22
      avulso opcional, anemômetro+catavento, pluviômetro, BH1750). **Falta:**
      sensores ESP (hardware do dono).

### Medir velocidade da internet — possibilidade futura (guardado 20/12, ordem do dono)

> Dono (20/12): a tabela antiga `computador.internet` (2021) era de medição da
> internet; *"acho que já faz essas medições e controle. se não existir
> coloque como possibilidade futura"* e *"mande para backup"*. **Conferido no
> código: o sistema NÃO mede velocidade da internet** —
> `tools/monitor/network_watchdog.py` só faz inventário/detecção na LAN
> (ARP/ping) e `tools/monitor/sonda_suplentes.py` mede latência de serviços
> locais (llama-server/kiwix), não download/upload/perda. O schema
> `computador` foi retirado para backup
> (`data/legado_cartao_drakon_2026-12-19/bancos_retirados/computador_2026-12-20.sql.gz`,
> 2.457 linhas conferidas).

- [ ] **Possibilidade futura: medir velocidade da internet** (download, upload,
      ping e perda), se o dono quiser. Sugestão: rodar `speedtest` (ou
      equivalente) por timer (ex.: de hora em hora) e gravar em tabela própria
      com os campos certos (id, data/hora com fuso, download em Mbps, upload
      em Mbps, ping em ms, perda em %, provedor/servidor; chave e índice).
      Não começar sem ordem do dono.

### Cadastro de veículos — terminar depois (guardado 20/12, ordem do dono)

> Dono (20/12): *"essas duas tabelas pode colocar em backup, veiculos estava
> montando para os meus carros, vamos terminar ela depois"*. Os schemas
> `usuario` (2 tabelas, 2 linhas de teste) e `veiculo` (7 tabelas **sempre
> vazias**) foram **retirados do banco** e estão em
> `data/legado_cartao_drakon_2026-12-19/bancos_retirados/usuario_veiculo_2026-12-20.sql.gz`
> (fora do Git; 2 linhas no dump conferidas). O `veiculo` era **dele**: ele
> estava montando o cadastro para os **seus carros** e não chegou a gravar
> nada.

- [ ] **Terminar o cadastro de veículos dos carros do dono** (pendência
      nº 23 em `docs/PENDENCIAS.md`). Antes de recriar, acertar o que a
      análise da 90ª achou: (a) **PK e índices** — o schema original não
      tinha chave nenhuma (nem `primary` no dump); (b) **chave de ligação**
      `veiculo_id` nas 6 filhas (`revisao`, `pneus`, `bateria`, `motor`,
      `acidente`, `opcionais`) com FK de verdade; (c) **domínios que
      faltam** em `auxiliar` — `combustivel`, `marca`, `modelo`,
      `especietipo` não têm tabela (só `cor` → `auxiliar.cores`); (d)
      `opcionais` com 32 colunas `smallint` em uma linha só — considerar
      transformar em tabela de pares (veiculo, opcional) ou JSON. Os campos
      do cadastro original estão no dump (placa, chassi, renavam, km,
      câmbio, portas…). Nada migrado: começa do zero. **Não começar sem
      ordem do dono.**

### `usuario` — sem tarefa

> As 2 tabelas `ALEX PROJETI_*` eram teste (2 linhas, conteúdo descartável)
> no modelo antigo de tabela-por-pessoa; foram para o mesmo dump do
> `veiculo`. Se o modelo de lista por usuário voltar, o certo hoje é coluna
> `user_id`, não tabela com nome de gente (90ª parte).

---

> **Nota:** Este TODO é vivo. Itens podem ser reordenados, divididos ou descartados conforme aprendizado durante a execução. A filosofia é **"entregar valor incremental a cada 2 semanas"** — não reescrita big-bang.
