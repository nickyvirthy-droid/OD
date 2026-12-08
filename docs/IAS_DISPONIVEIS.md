# IAs disponíveis nesta máquina — inventário e medição

> **Antes de pesquisar IAs de novo, leia este documento.** Ele foi medido em
> **18/11/2026** e existe para não repetir a pesquisa (ordem do dono:
> *"sempre guarde essas informações para não ser preciso refazer essas
> pesquisas"*). Só reavalie quando: (a) entrar chave/crédito novo; (b) mudar o
> hardware; (c) um provedor mudar de comportamento (registre a data da nova
> medição numa seção no fim).

## 1. O que existe (inventário)

### Locais (sem custo, sem cota, offline)

| Item | O que é | Como usar | Situação |
|---|---|---|---|
| `od-llm.service` | `llama-server` em `127.0.0.1:8081`, modelo `qwen2.5-coder-3b-instruct-q4_k_m` | `POST /v1/chat/completions` (API OpenAI-compat) | ativo; é o LLM do OD (chat/persona) |
| `/home/alex/llama.cpp/models/gemma-4-E4B-it-Q4_K_M.gguf` | 4,9 GB | — | **não cabe** com latência útil em 8 GB (provado 01/10: ~5 tok/s e resposta vazia no limite do OD) |
| `qwen2.5-coder-7b-instruct-q4_k_m.gguf` | 4,7 GB | — | **medido em 12/11**: melhor qualidade (5/6 × 3/6), 3,7× mais lento — não promovido (ver §5) |
| `qwen2.5-3b-instruct-q4_k_m.gguf` | 2,1 GB | — | não servido (alternativa "generalista" ao coder de 3B) |
| `Qwen2.5-0.5B-Instruct` | 0,5 GB | — | não servido (tarefas triviais) |
| `whisper.cpp` (`ggml-base`) | transcrição de voz | `tools/audio/stt.py` | em uso no bot/action `stt_transcrever` |

### Online com chave no `.env`

| Chave | Provedor | Estado em 05/11/2026 | Observação |
|---|---|---|---|
| `GEMINI_API_KEY` | Google (Gemini) | **válida** (revalidada 09/11) | só funciona com a chave no **header** `x-goog-api-key`; com `?key=` dá `400 API_KEY_INVALID` na MESMA chave. Em 09/11 autenticou em `generateContent` e `/v1beta/models`. As **3 chaves** do console são do MESMO projeto (`gen-lang-client-0888452285`, nível gratuito): cota única — trocar de chave não aumenta nada |
| `GROQ_API_KEY` | Groq | **válida** | exige `User-Agent` de navegador (Cloudflare devolve 403 para o UA do Python) |
| `OPENAI_API_KEY` | OpenAI | **sem créditos** | `429 credit_balance_exhausted` |
| `OPENAI_API_KEY2` | OpenAI | **sem créditos** | idem |
| `HBOX_API_KEY` | Homebox | não é IA | inventário de bens |

O "cofre" (Vaultwarden) **só espelha o `.env`** via `vault_env_mirror.py`; não
há chave de IA adicional lá.

### CLIs de agente de código instalados

Estão em `/home/alex/.npm-global/bin`, em `/opt/omegadrakon/builders` e no
venv do OD. O menu `od` (`tools/od.sh`, doc em `docs/OD_MENU_CLIS.md`) abre
todas elas em janelas tmux persistentes.

| CLI | Caminho | Versão / estado | Uso em lote |
|---|---|---|---|
| `freebuff` | `/usr/local/bin/freebuff` | 0.2.36 | **só TUI interativo** (`login`/`doctor`); não aceita prompt via CLI/argumento; não serve como API — única das 14 FORA da cascata, e **só por modo** (régua do dono 18/11: cota nunca é motivo de exclusão) |
| `opencode` | `~/.npm-global/bin/opencode` → `@opencode/cli/bin/opencode.exe` | **2.3.2 (consertado 18/11)** | `opencode run --standalone --model <provider/modelo> "..."`; postinstall foi refeito e os pacotes de plataforma truncados, reinstalados; chave Google segue inválida; o modelo `opencode/nemotron-3-ultra-free` **sumiu do catálogo** e foi trocado por `opencode/deepseek-v4.1-flash-free` (provado 18/11, exit=0) |
| `kilo` / `kilocode` | `~/.npm-global/lib/node_modules/@kilocode/cli/bin/kilo` | 7.8.27 | `kilo run --auto "..."` **FUNCIONOU 18/11** (gerou `previsao_tempo.py` válido); **limite diário atingido após 1 uso**; pede login para modelos (`You need to sign in`); ids mudam (`kilo/~google/gemini-flash-latest` etc.) |
| `aider` | `OmegaDrakon/.venv/bin/aider` | 0.86.2 | precisa de modelo/credencial utilizável (OpenAI está sem créditos) |
| `agy` | `~/.local/bin/agy` | 1.5.9 | CLI de agente (TUI); modelo/credencial conforme configuração local |
| `openclaude` | `~/OpenClaude-Portable-main/start.sh` (menu) + `OmegaDrakon/tools/openclaude_headless.sh` (cascata) | engine 0.32.0 | `start.sh` é launcher de menu; o orquestrador usa o wrapper headless (`-p` = non-interactive + `--yolo`), provedor em `data/ai_settings.env` (NVIDIA NIM) |
| `openclaw` | `/opt/omegadrakon/builders/openclaw/bin/openclaw` | 2026.7.1-2 | `openclaw chat` (TUI) / `agent`; gateway próprio |
| `interpreter` | `/opt/omegadrakon/builders/open-interpreter/.venv/bin/interpreter` | 0.4.3 | `--stdin -y -pl` = prompt pelo stdin (entrada da cascata); sem isso, TUI |
| `claude` | `~/.npm-global/bin/claude` | **2.1.327 (instalado 18/11)** | TUI do Claude Code |
| `codex` | `~/.npm-global/bin/codex` | **0.170.0 (instalado 18/11)** | TUI do OpenAI Codex |
| `gemini` | `~/.npm-global/bin/gemini` | **0.68.0 (instalado 18/11)** | TUI do Gemini CLI |
| `qwen` | `~/.npm-global/bin/qwen` | **0.28.0 (instalado 18/11)** | TUI do Qwen Code |
| `crush` | `~/.npm-global/bin/crush` | **0.101.0 (instalado 18/11)** | TUI do Crush |
| `cline` | `~/.npm-global/bin/cline` | **3.0.74 (instalado 18/11)** | `cline PROMPT` posicional = one-shot (auto-approve default true) — entrada da cascata |

**Nenhuma CLI de código ausente:** `od doctor` fecha em 14/14. As CLIs npm
rodam com o Node 22.23.5 por usuário (`~/.local/opt/node`), porque o Node 18
do sistema não suporta Gemini/Codex/Claude; o Node do sistema não foi mexido.

> Conclusão: os CLIs são ferramentas de **código**, não motor de lote. Hoje
> nenhum deles está pronto para ser chamado dezenas de vezes por um pipeline.
> **freebuff e kilo têm limite diário baixo (1-5 req/dia)** — esgotados em
> 18/11; pela régua do dono isso **nunca** é motivo de exclusão da cascata
> (cota volta no outro dia).
>
> **Atualização 18/11 (ordem do dono — "usar todas as 14 IAs"):** o `--help`
> de cada uma foi medido (só help) e **13 das 14 têm modo não-interativo**
> e entraram na cascata do `orquestrador.py` (sessão de dev): OpenCode,
> Kilo, Gemini, Qwen, Claude, Crush, Agy, OpenClaw, Codex, Aider, Cline,
> OpenClaude e Interpreter. A única de fora é **freebuff** (só
> `login`/`doctor` — sem modo não-interativo, medido no `--help`).
>
> **Régua do dono (18/11, 2ª leva): COTA NUNCA É MOTIVO DE EXCLUSÃO** —
> "cota volta no outro dia… é para isso que existe esse número grande de
> IAs". Só a falta de modo não-interativo tira alguém da lista; foi o que
> corrigiu a 1ª leva (cline, openclaude e interpreter tinham ficado de
> fora misturando cota com modo e na verdade TODOS têm one-shot — provado
> com prompt real: cline posicional exit=1 no 429 da cota, interpreter
> `--stdin` exit=1 sem crédito, openclaude `-p --yolo` exit=0 criando
> arquivo). Contrato e flags: `tests/test_orquestrador.py::TestCascataOficial`.

## 2. Medição (o que decidiu a escolha)

Tarefa real do `musica.py`: mesmo `PROMPT_SISTEMA`, 3 faixas do acervo
(Marcio Couth — *Caminho no Deserto*; *Pais e Filhos*; medley da Morada).
Critérios: latência, aderência aos **8 campos** separados por `|` e acerto de
artista/gênero.

| Ordem | Provedor / modelo | Tempo | 8 campos | Acertos | Veredito |
|---|---|---|---|---|---|
| **1º** | `gemini-3-flash-preview` | 5,6 s | 3/3 | **3/3** | escolhido (padrão) |
| **2º** | groq `openai/gpt-oss-120b` | 3,4 s | 3/3 | **3/3** | reserva rápida |
| 3º | local `qwen2.5-coder-3b` | 31 s | 3/3 | 2/3 | último recurso |
| — | groq `qwen/qwen3.8-27b` | 1,3 s | 0/3 | 0/3 | descartado (ignora o formato) |
| — | OpenAI `gpt-5.4*` (2 chaves) | — | — | — | sem créditos |
| — | `opencode` / `kilo` (CLIs) | — | — | — | sem login/chave válida; pesados para lote |

## 2.1 Cascata de CLIs de código — ordem medida em 19/11/2026

Ordem do dono: *"a mais confiável no momento é freebuff, acho que ela deveria
ser a primeira. seguida por Kilo e AGY, depois poderia verificar todas e
colocar em ordem de melhor resultado para o pior"*.

Método: `tools/medir_cascata_ias.py` com o MESMO prompt curto em todas
("Responda apenas com a palavra: ok"), em diretório temporário, timeout 90 s;
JSON em `logs/medicao_cascata_ias.json`. **Limite:** mede disponibilidade e
latência de resposta, não qualidade de código (a escolha de modelo já foi
medida em §2).

| # | CLI | Resultado | Tempo | Observação |
|---|---|---|---|---|
| — | **Freebuff** | timeout | 20 s | **não pode ser automatizado (dois bloqueios medidos em 19/11):** (a) 0.2.36 só aceita `login`/`doctor` e prompt por stdin sobe a TUI; (b) sessão única — com outra instância viva a TUI responde *"Limited access without a subscription allows one session across CLI and Desktop… Enter: take over"*: automatizar **tomaria a sessão interativa** e derrubaria o trabalho em andamento (`~/.config/manicode/freebuff-live-<pid>.json`). Primeira escolha do dono para trabalho assistido — entra na frente no dia em que houver modo headless **e** sessões paralelas |
| 1 | Kilo | **ok** | 11,6 s | modelo corrigido: `kilo/nvidia/nemotron-3-super-120b-a12b:free` saiu do catálogo → `kilo/kilo-auto/free` |
| 2 | Agy | **ok** | 10,65 s | — |
| 3 | OpenClaude | **ok** | 3,3 s | NIM `nemotron-3-ultra-550b` (free) |
| 4 | Cline | **ok** | 6,6 s | one-shot posicional |
| 5 | Codex | falha | 0,29 s | sem auth (401 OpenAI); comando corrigido (`--approve-for-me` conflitava com `-s workspace-write`) |
| 6 | Qwen | falha | 1,48 s | sem `--auth-type` configurado |
| 7 | Gemini | falha | 2,26 s | `API_KEY_INVALID` (chave do `.env` recusada); `--skip-trust` novo remove o falso bloqueio de workspace não confiável |
| 8 | Claude | falha | 2,27 s | sem auth |
| 9 | OpenCode | falha | 3,42 s | limite de uso free (`deepseek-v4.1-flash-free`) |
| 10 | Crush | falha | 5,3 s | OpenAI sem crédito |
| 11 | OpenClaw | falha | 10,15 s | sem sessão/agente configurado |
| 12 | Interpreter | falha | 10,29 s | OpenAI sem crédito |
| 13 | Aider | timeout | 90 s | não terminou (espera de provedor) |

Regra da ordem: quem respondeu vem antes (menor tempo primeiro, exceto Kilo e
Agy, que o dono fixou no topo); falhas depois, por fail-fast. Aplicada em
`orquestrador.ORDEM_CLIS_2026_11_19` (fonte única) e espelhada em
`CLI_SESSAO_OPCOES` e `APIHandler.SESSAO_CLIS`.

## 3. Como está no código

`/home/alex/dados/musicas/musica.py` v1.10.0:

- `chamar_ia()` percorre a cadeia; falha de um provedor (429, 403, resposta
  vazia) passa para o próximo **sem backoff longo**;
- ordem padrão `gemini,groq,local`, configurável por `OD_IA_ORDEM`
  (ex.: `local,groq,gemini`);
- `chamar_gemini()` é o nome antigo mantido para os 4 pontos de chamada;
- variáveis: `GEMINI_MODEL`, `GROQ_MODEL`, `OD_GROQ_URL`, `OD_LLM_URL`,
  `OD_LLM_MODEL`.

## 3.1 Como está no core do OD (chat) — desde 11/11/2026

O chat do `od-core` passou a usar a **mesma ordem** do `musica.py`, com o
local por último:

- `OD_CHAT_PROVIDERS` (padrão `gemini,groq,local`) define a cadeia;
- `core/llm.py`: `GeminiProvider` (porta OpenAI-compatível, `Bearer`,
  `gemini-3-flash-preview`) e `GroqProvider` (`openai/gpt-oss-120b`, piso de
  2048 tokens); o `OpenAICompatProvider` local segue em
  `/v1/chat/completions`;
- provider sem chave sai da cadeia com `warn` no journal;
- **OpenAI fica fora**: as duas chaves do `.env` respondem `429 no credits
  remaining` (remensurado 11/11); incluí-la só gastaria uma tentativa por
  mensagem;
- o disjuntor por provider (R2) evita repetir um provedor que acabou de
  falhar: `429` do Gemini → Groq na mesma mensagem, sem esperar timeout.

**Medição de 11/11 (chat, 6 prompts iguais):** Gemini p50 ≈ 2,4 s (máx 3,1 s),
respostas completas; local p50 ≈ 7,7 s (máx 20,8 s), truncando e inventando;
Groq 0,48 s numa chamada curta. A cota gratuita do Gemini é apertada — em
rajada, `429` já na segunda chamada; por isso a cadeia (e não a promessa de
que a nuvem sempre responde) é o que sustenta o chat.

## 4. Pegadinhas que já custaram tempo (não redescobrir)

1. **Gemini**: `?key=` na URL → `400 API_KEY_INVALID` mesmo com chave boa;
   header `x-goog-api-key` é a forma certa. Mas `API_KEY_INVALID` **também**
   aparece em chave revogada: em 06/11 a mesma chave passou a dar 400 no
   header **e** no `/v1beta/models` (e a chave-lixo dá o mesmo texto). Regra:
   testar as duas formas **e** o `/v1beta/models`; 400 nos dois = chave morta.
2. **Groq**: UA padrão do Python → `403` imediato (Cloudflare). Use
   `User-Agent` de navegador; `gpt-oss` é modelo de raciocínio — com
   `max_tokens` curto o `content` volta **vazio** (use ≥2000).
3. **IDs de modelo mudam** (`opencode/nemotron-3-ultra-free` e
   `kilo/nvidia/nemotron-3-super-120b-a12b:free` morreram). Liste antes:
   `opencode models`, `kilo models`.
4. **`HBOX` não é IA** (é Homebox). O cofre não tem chaves extras de IA.
5. **`gemma-4-E4B` em 8 GB** não é opção: ram + latência inviáveis.
6. **Chave exportada no shell vence o `.env`**: `load_dotenv()` não sobrescreve
   variável já presente no ambiente. Em 09/11 um teste manual pegou uma
   `GEMINI_API_KEY` velha exportada na sessão e deu `400 API_KEY_INVALID` com
   a chave do `.env` **boa** — o serviço (`/proc/<pid>/environ`) estava com a
   chave certa o tempo todo. Em teste manual, passe o valor do `.env`
   explicitamente (`env=dict(os.environ, GEMINI_API_KEY=<do .env>)`).

## 5. Histórico de medições

| Data | O que mudou |
|---|---|
| 2026-12-08 | **Reteste do 7B (pendência nº 2): `Q3_K_M` + `-c 4096` passa no critério.** Mesmo método de 12/11 (system real 3.309 chars, 6 perguntas, `max_tokens=400`, flags do `od-llm`, máquina limpa com a migração pausada), três rodadas na mesma sessão: 3B **p50 44,00 s / 6,01 tok/s / 6/6**, 7B Q4_K_M `-c4096` **p50 73,94 s (1,68×) / 2,95 tok/s**, 7B **Q3_K_M `-c4096` p50 54,07 s (1,23×) / 3,09 tok/s** — critério combinado era "perto de 2×", **passou**; RAM livre **3,9 GiB** (Q4: 3,0; era esse o travamento de 12/11). Modelo novo `bartowski/…-Q3_K_M.gguf` 3,81 GB (repo oficial Qwen não tem Q3). Pegadinhas: (a) p50 entre dias **não** é comparável — meu script gerou 299 tok/resp contra ~121 de 12/11 (razões do mesmo dia sim); (b) critério de acertos reconstruído (script original era `/tmp`, não versionado); (c) **Q6 (água) recusada pelos dois 7B hoje** e acerta em 12/11 — enunciado/prompt maior pesando. **Produção segue no 3B; promoção é decisão do dono.** |
| 2026-11-19 (2ª medição) | **Freebuff: bloqueio duplo provado** — além de não ter modo não-interativo, a CLI permite **uma sessão** entre CLI e Desktop (mensagem "take over" na TUI com outra instância viva). Um wrapper headless por PTY chegou a enviar o prompt, mas pararia na sessão única: não entra na cascata. |
| 2026-11-19 | **Cascata reordenada por medição real** (`tools/medir_cascata_ias.py`, 13 CLIs): Kilo (modelo novo `kilo-auto/free`) e Agy no topo por ordem do dono, depois OpenClaude, Cline e as falhas por fail-fast. Freebuff segue **fora por modo** — e é a primeira assim que tiver headless. |
| 2026-11-18 (tarde, 2ª leva) | **Cascata 10 → 13 CLIs — cota deixa de ser motivo de exclusão** (régua do dono: "cota nunca é motivo de exclusão, a cota sempre acaba"). Cline (`cline PROMPT` posicional = one-shot), OpenClaude (engine headless via `tools/openclaude_headless.sh`, `-p --yolo` — **provado criando arquivo real**; modelo do app `deepseek-v3.1-terminus` está EOL no NIM → `nvidia/nemotron-3-ultra-550b`, 3,5s) e Interpreter (`--stdin -y -pl`, campo novo `prompt_via_stdin` no `CliSpec`) entraram no `CLIS` + `CLI_SESSAO_OPCOES` + `SESSAO_CLIS`. Só o **freebuff** continua fora (único sem modo não-interativo). |
| 2026-11-18 (tarde) | **Cascata do orquestrador: 2 → 10 CLIs** (ordem do dono — "utilização de todas as 14 IAs"). `--help` medido um a um (só help): 10 com modo não-interativo entraram no `orquestrador.CLIS` (+ `CLI_SESSAO_OPCOES` e `SESSAO_CLIS` do painel); 4 fora — **corrigido na 2ª leva logo acima**: cline/openclaude/interpreter TINHAM one-shot e entraram; freebuff continua por modo. Modelo do OpenCode `nemotron-3-ultra-free` confirmado **fora do catálogo** e trocado por `deepseek-v4.1-flash-free` (provado, exit=0). |
| 2026-11-18 | **O brief multi-IA é lido de fato?** Medido com OpenClaude (NIM, free) e o prompt REAL de sessão (`montar_prompt_sessao` + `brief_multi_ia.montar_brief`): prompt **5083 chars**, brief **2624** = **51,6% do prompt**. (a) só-leitura ("copie versão/HEAD/checkpoint/sincronizado do brief"): **4/4 campos corretos** em **7,8 s**, zero arquivo tocado; (b) com diff real ("crie `tools/PROVA_BRIEF.md` com 3 linhas do brief"): **3/3 corretos em 35,2 s**, **1 arquivo novo, nenhum existente alterado**. Conclusão: com o brief no prompt a CLI acerta 100% do estado sem inventar; o custo é ~2,6 k chars (metade do prompt) e a resposta inclui o bloco `[ANALISE]` do contrato. |
| 2026-11-18 | **Limites diários de CLIs atingidos**: freebuff (só TUI, sem API CLI), kilo (1 uso = limite diário excedido), opencode (postinstall falhou). Testado kilo run --auto → gerou previsao_tempo.py válido com AST. Orquestrador atualizado para usar Kilo (caminho absoluto) + llama-server local como fallback real. freebuff removido da cadeia (não suporta prompt via argumento). **No mesmo dia o opencode foi reinstalado (2.3.2), o menu virou `od` (antes `oc`), o Claude Code 2.1.327 foi instalado e depois Codex/Gemini/Qwen/Crush/Cline (14/14), com Node 22 por usuário** — ver `docs/OD_MENU_CLIS.md`. |
| 2026-11-05 | inventário inicial + benchmark (Gemini 3 Flash escolhido; Groq reserva; OpenAI sem créditos; CLIs sem login) |
| 2026-11-06 | `GEMINI_API_KEY` do `.env` passou a devolver `400 API_KEY_INVALID` com header e em `/v1beta/models` (3×) — chave revogada/expirada; Groq segue 200. Cadeia efetiva hoje: Groq → local. Nenhuma IA identifica artista só pelo título (Groq e local devolveram `Desconhecido` para "Tempo Perdido") |
| 2026-11-11 | **Chat do core na cadeia completa**: Gemini → Groq → local (`OD_CHAT_PROVIDERS`). Gemini p50 ≈ 2,4 s × local p50 ≈ 7,7 s nos mesmos 6 prompts; Groq 0,48 s; OpenAI segue sem créditos (429 nas duas chaves). Cota gratuita do Gemini estoura em rajada (429 na 2ª chamada). |
| 2026-11-12 | **7B × 3B no mesmo benchmark de chat** (system de 2.992 chars, 6 perguntas, `max_tokens=400`, mesmas flags do `od-llm`): 3B p50 **16,26 s** / pior 72,54 s / **3/6** acertos; 7B p50 **60,15 s** / pior 105,19 s / **5/6**. Manualmente: 7B acerta melhor Turing e água (o 3B mandou "ferver com álcool 70%" — perigoso); o 3B erra menos em Ada (o 7B inventou "Algoritmo da Damasciana"). Com o 7B no ar sobram **2,3 GB** disponíveis (swap já em 4,4 GB antes do teste) — o próprio unit documenta que o llama-server "derrete sob pressão de RAM". **Decisão: manter o 3B como padrão**; o 7B fica como opção de qualidade quando houver mais RAM (ou quant menor, ex. Q3_K_M, com `-c 4096`). |
| 2026-11-09 | **Chave volta a autenticar**: 3 chaves testadas, todas 200 em `generateContent` e `/v1beta/models` (inclusive a do `.env`). `OD_IA_ORDEM` restaurado para `gemini,groq,local`; no prompt real do pipeline o Gemini respondeu em **2,87 s**, sem fallback. O `400` de um teste manual era chave velha exportada no shell (pegadinha 6). Console do AI Studio: as 3 chaves pertencem ao **mesmo projeto** `gen-lang-client-0888452285` (nível gratuito) — cota compartilhada, rotação entre chaves sem ganho; para mais cota só outro projeto ou faturamento |
