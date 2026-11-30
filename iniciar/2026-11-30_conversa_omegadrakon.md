# Conversa OmegaDrakon — 30/11/2026

> Transcrição do dia (regra 4 de `iniciar/RULES.md`). O estado operacional
> canônico continua em `iniciar/session.json`; aqui fica o relato do que foi
> dito, decidido e entregue em cada turno.

---

## §1 — Retomada "leia iniciar" e conserto do checkpoint vigente (10:35–10:45), autor Freebuff (Buffy)

**Pedido do dono:** *"leia iniciar"*.

### O que foi lido

`iniciar/RULES.md`, `iniciar/README.md`, o topo de `iniciar/session.json`
(entradas de 29/11), `iniciar/2026-11-29_conversa_omegadrakon.md` (§1–§9),
`txt.txt` (recado de 29/11 13:55) e o brief multi-IA.

### Estado medido (`date -Is` = 2026-11-30T10:35:21-03:00)

- **Código:** `HEAD == origin/master == 212a58b`, árvore limpa, `1.47.0+2085`.
- **Serviço:** `od-core` **active**, MainPID **851365**, desde 29/11 13:48:58,
  `NRestarts=0`; `GET /health` → `ok=true · up · 34 checks`,
  `transitorios=[]`.
- **Quarentena:** **30** (5 duplicada, 23 parecida, 2 sem original, 0
  qualidade) — igual ao fecho de 29/11.
- **TODO:** **21 abertos / 150 fechados** (agora 151 fechados com este item).
- **Timers:** `od-io-probe` última 10:35:10 (próxima 10:40:10); `od-suplentes`
  última 09:51:53 (próxima 10:51:53).

### Achado — o brief multi-IA apontava um checkpoint de dois dias atrás

`python3 tools/brief_multi_ia.py` imprimia:

```
Checkpoint vigente (iniciar/session.json): retomada_leitura_iniciar_2026_11_28
  pedido: Dono (28/11 15:29): 'leia iniciar' ...
  em aberto:
```

…mas o `session.json` já estava em **29/11 13:52**. Como o brief é o que o
`orquestrador.py` injeta no prompt de **toda CLI da cascata** (regra 24a), a
próxima IA começaria com o retrato errado e sem próximo passo.

**Causa medida:** `_checkpoint()` só aceitava entradas com
`estado_encontrado` (as retomadas). Os turnos de entrega gravam
`estado_medido`/`estado`/`feito` + `proxima_sequencia`, então ficavam de fora da
escolha e o `max()` caía numa retomada antiga; a linha "em aberto" também saía
vazia porque essas entradas não têm `em_aberto`/`pendente`.

### Correção (regra 25: causa, não sintoma)

- `retratos = (estado_encontrado, estado_medido, estado, feito)` para escolher a
  entrada mais recente por `updated_at`;
- retrato exibido cai do `estado_encontrado` para `estado_medido`/`estado`/
  `feito`, e "em aberto" cai para `proxima_sequencia` — no `montar_brief()` e no
  `estado_para_painel()` (o painel `/admin` tinha o mesmo campo vazio).

### Provas

- `tests/test_multi_ia.py` **13 passed** (2 novos: entrega recente com
  `estado_medido` vence a retomada antiga; o brief mostra `RETRATO-XYZ` e
  `em aberto: PROXIMO-XYZ`).
- Brief real agora: `aquecimento_visivel_no_health_2026_11_29` (29/11 13:52) com
  `em aberto: §4: Rodar o atualizador do acervo pelo painel`.
- **Sem bump (`1.47.0+2085`) e sem restart** — tool de desenvolvimento, fora do
  processo do `od-core`.

### Próximo da sequência

`§4`: **rodar o atualizador do acervo pelo painel** (`tools/atualizar_acervo.py`
ainda é só linha de comando). Depois o backlog: link do Homebox no site, enxugar
o prompt com medição, aviso de retorno de energia, reranker neural.

---

## §2 — Atualizador do acervo no painel `/admin` (10:55–11:15), autor Freebuff (Buffy)

**Pedido do dono:** *"Implemente o botão do atualizador do acervo no painel
/admin"* — item (3) da sequência do TODO §4 (regra 27).

### Desenho

O `tools/atualizar_acervo.py` leva **minutos** (Gemini enriquece as pendentes,
depois reclassifica, ressincroniza a estação e aquece letras). Rodar isso dentro
do `od-core` prenderia a thread que atende o painel — então o handler só faz o
`Popen` e devolve **202**; quem trabalha é
`python -m integrations.acervo_atualizador --executar`, um processo separado.

- `integrations/acervo_atualizador.py` (novo): `iniciar()` recusa segundo
  disparo (`ja_em_execucao`), grava `data/acervo_atualizador.json` (ignorado
  pelo git, como o `dev_sessao.json` — a tela sobrevive a restart) e `estado()`
  fecha como `processo_encerrou_sem_resultado` o processo que sumir sem gravar o
  fim, para a página não ficar presa em "rodando".
- `integrations/api/server.py`: `GET`/`POST /api/radio/acervo/atualizar`
  (`auth=False` + `AUTH_EXEMPT_PATHS`, gate `_exige_admin_do_acervo` — a página
  opera por cookie) e a seção **"Atualizador do acervo"** no `/admin`, com botão,
  mensagem e acompanhamento a cada 5 s enquanto `ativo` for true.
- `tests/test_acervo_atualizador.py` (novo, **19**) e `test_api` com a tabela de
  rotas de **157 → 159**.

### Provas

- `test_acervo_atualizador` + `test_api` → **235 passed**; **gate completo 6040
  passed / 23 skipped / 0 failed** (287 s).
- **Restart verde (regra 7.3):** MainPID **2108704**, `NRestarts=0`,
  `/health ok=true · up · 34 checks`, `transitorios=[]`, journal `-p err` **0**.
- **Ao vivo pelo endpoint:** `GET` estado → `ativo=false`; sem chave → **401**;
  painel servido contém o botão. `POST` → **202** com `pid 2109343`; segundo
  `POST` concorrente → **409**; o ciclo terminou em **4 min 13 s** com
  `pendentes_antes 0` / `enriquecidas 0` / `gemini true`, `movidas 0` de **503**
  faixas, `sync true` e letras **2 achadas de 40**. Sem bump (`1.47.0+2085`).

### Próximo da sequência

Backlog na ordem: ~~link/atalho do Homebox no site~~ (feito no §3) → enxugar o
prompt do chat com medição antes/depois → aviso de retorno de energia →
reranker neural.

## §3 — Homebox pelo site e a verdade dos números (11:35–12:05), autor Freebuff (Buffy)

**Dono:** `continue` — o próximo item da sequência do TODO §4 (regra 27), depois
do atualizador do acervo entregue no §2.

### 1. Decisão antes do código (medida, não palpite)

O item pedia *"decidir se é link direto na LAN ou túnel"*. Medi o caminho do
túnel antes de escrever qualquer linha:

| Sonda (30/11) | Resultado |
|---|---|
| `https://…ts.net:8443/homebox/` | **200** (a página sai) |
| `https://…ts.net:8443/_nuxt/DlJAeCLt.js` (como o HTML pede) | **404** — cai no Vaultwarden |
| `https://…ts.net:8443/homebox/_nuxt/DlJAeCLt.js` | **200** |

O Homebox é um **SPA Nuxt de raiz**: o HTML pede `/_nuxt/…` absoluto e a API vive
em `/api/v1`. Sob subcaminho a UI não carrega — e é por isso que ele nunca
entrou no portário `/f/*` (junto com Livros/Kiwix/Stirling). Decisão: **link
direto na LAN**, sem proxy.

### 2. O atalho

| Peça | O que faz |
|---|---|
| `GET /homebox` (server.py) | `auth=False` + `AUTH_EXEMPT_PATHS`, gate `_portal_admin` (o MESMO do portário: sessão + papel admin, API key ou chave de operador). Anônimo → `302 /chat?next=/homebox`; conta comum → `403`; dono → `302` para o container, com `Cache-Control: no-store`. |
| `HOMEB_LAN_URL` | `http://192.168.0.205:8470/` (sobrescrevível por `OD_HOMEB_LAN_URL`). Fica **só no servidor**: o JS/HTML público não carrega IP da rede de casa — mesma régua que tirou as páginas do Google do `/site` em 10/10. Quem chega por `127.0.0.1`/`localhost`/LAN continua no mesmo host. |
| `site/od-nav.js` | `acessoHomebox()` dentro de `acessoAdmin()`: o item **📦 Homebox** entra no ⋮ e na barra lateral **só** com `role=admin` do `/auth/me` (a resposta que já alimenta tema e Admin — zero chamada nova), antes do Admin, que segue por último. `ICONES['/homebox'] = 📦`. |

### 3. Erro encontrado no caminho (regra 25): o site mentia números

O `index.html` dizia **116** actions no topo e **78** no card da seção Sistemas;
o `/actions` real responde **132**. E dizia **3.527** testes com o gate em
**6.068**. Corrigido: **132** nos dois lugares, **6.068** testes, e a guarda do
`test_api` passou a exigir que o card diga o MESMO número do topo — dois números
para a mesma verdade não voltam.

### 4. Provas

- `tests/test_portal_ferramentas.py` **+5**: sem credencial (302 com o `next`),
  conta comum (403 `acesso_negado`), dono (302 LAN + `no-store`), `Host` de
  origem + `OD_HOMEB_LAN_URL`, e o JS público sem `8470`/IP com o link só para o
  dono.
- `tests/test_api.py`: `len(ROUTES)` **159 → 160**, `/homebox` nas listas
  `expected`/`public`, e o harness de node do menu agora exige `/homebox` nos
  DOIS menus para o dono (ícone 📦, antes do Admin) e **ausente** para o anônimo
  com **0** chamadas.
- **Gate completo: 6045 passed / 23 skipped / 0 failed** (275 s).
- **Restart verde:** MainPID **2248667**, `NRestarts=0`,
  `/health ok=true up · 34 checks`, `transitorios=[]`, journal `-p err` **0**
  (a primeira sonda logo após o restart ainda disse `degraded` com 34 checks e
  voltou a `up` em ~26 s — aquecimento, sem `transitorios`).
- **Volta do login:** o `/chat` passou a devolver `?next=/homebox` depois do
  login (antes só aceitava `/f/*`), nas duas portas (login manual e auto-login)
  — travado no teste.
- **Ao vivo:** anônimo → `302 /chat?next=/homebox`; chave de operador →
  `302 http://127.0.0.1:8470/` (localhost) e `302 http://192.168.0.205:8470/`
  (Host da LAN e da tailnet); `od-homebox Up 4 days (healthy)` e
  `192.168.0.205:8470 → 200`; `/site` serve **132 · 6.068 · 9** e
  `<h3>132 Actions</h3>`; `/site/od-nav.js` sai com `acessoHomebox`.
- **Limite honesto:** o menu não foi visto em navegador (máquina sem Chrome) —
  a prova do item é o harness de node; e fora da rede de casa o link não abre
  (o Funnel não expõe 8470). Expor na tailnet exigiria proxy com base URL do
  SPA: pauta separada, só com ordem do dono.

### Próximo da sequência

Backlog na ordem: enxugar o prompt do chat com medição antes/depois → aviso de
retorno de energia → reranker neural.

---

## 4. Fechamento do modo colapso declarado (P1 nº 6) — 30/11/2026

**Pedido do dono:** *"Feche o modo colapso declarado (P1 nº 6) com prova no chat
e no /health"* — item seguinte da fila, depois do Homebox.

### O que já existia (e por que o item não estava fechado)

`core/colapso.py` entrou em **21/11** (`0cb19f5`): declaração automática após 3
falhas de nuvem, declaração manual pela action `colapso`, estado persistido em
`data/colapso.json`, check `colapso` no `/health` e monitor que revoga o colapso
automático quando a internet volta. Os 17 testes passavam. Faltava a prova viva —
e a prova viva achou metade faltando.

### O buraco

O aviso `⚡ modo colapso — respondendo só com a IA local` era inserido **só em
`_finish()`**, que serve a porta REST (`/message`). No streaming
(`process_stream` → WebSocket/app), o frame `done` saía com `full_response` cru.
Como o app usa o `content` do `done` como texto final (`od_ws.dart`, caso
`'done'`), a UI token a token continuava mostrando a queda para o 3B **em
silêncio** — exatamente o defeito que o item existe para acabar.

### Correção

`Orchestrator._declarar_colapso(message, route)` (static) centraliza a regra:
só em `ROUTE_LLM`/`ROUTE_FALLBACK`, só com colapso ativo, idempotente. Chamado
pelo `_finish` e pelas três saídas de LLM do streaming (grafo, direto e o
`token` de fallback quando nenhum token foi emitido). Fastpath/intent/cache/
datetime seguem sem prefixo — ali não houve LLM para degradar.

### Defeito colateral medido

Com o colapso **real** ligado (operação rotineira do dono), a suíte quebrava:
**31 failed** em `test_api`/`test_websocket`, porque os testes liam o
`data/colapso.json` de produção e toda resposta ganhava o prefixo. Fixture
autouse `_colapso_isolado` no `tests/conftest.py` (mesmo padrão da cota de LLM e
da memória longa): `ARQUIVO` em `tmp_path` + `resetar()` por teste. Provado:
**339 passed com o colapso real ligado**, contra 31 failed antes.

### Prova viva (serviço reiniciado)

- MainPID **2295381**, `NRestarts=0`, `/health ok=true · 34 checks`,
  `transitorios=[]`.
- `colapso ligar` pela action → `/health`:
  `colapso: degraded — ATIVO (manual) — declarado pelo dono`.
- `/message` → `route=fallback`, `llm_used=gemma-local`, primeira linha
  `⚡ modo colapso — respondendo só com a IA local`.
- `/api/v1/chat/stream` (SSE) com o colapso ligado → `done.content` começando
  com o mesmo prefixo (é o caminho que estava silencioso).
- `colapso desligar` → `/health` `colapso: up — normal (nuvem disponível)`;
  SSE → `route=llm`, `llm_used=groq`, conteúdo sem prefixo.

### Números

- `tests/test_colapso.py`: 17 → **19 testes** (2 novos de streaming).
- Gate completo: **6047 passed / 23 skipped / 0 failed** (287 s; antes 6045).
- Sem bump: nada muda para o app além do texto da resposta.

### Próximo da sequência

**Aviso de retorno de energia** (TODO §9, linha 1993): boot idempotente +
mensagem no Telegram quando o host volta. A parte da BIOS (`AC Recovery = Power
On`) é do dono. Depois: reranker neural. Enxugar o prompt foi para o **fim** da
fila em 30/11 (ganho medido ~500 tokens, risco alto no prompt de
persona/vedação).

---

## 5. Retorno de energia: o OD volta sozinho? — 30/11/2026

**Pedido do dono:** *"continue a implementar tudo que consegue sem mim"* — item
seguinte da fila (TODO §9, "Religar quando a energia volta").

### O que já existia

O **aviso** de retorno entrou em 21/11 e foi conferido ponta a ponta:
`core/queda_energia.py` compara o boot atual com o anterior — boot recente cujo
journal anterior não termina em `Journal stopped` = queda sem despedida — e o
notifier transforma isso em **"Sistema voltou após queda de energia — ficou fora
cerca de X"** no Telegram e no push, uma vez por boot. Coberto por
`test_notifier.py::test_alerta_de_boot_anuncia_queda_de_energia` e por
`tests/test_queda_energia.py`.

### O que faltava (e ninguém media)

A outra metade: **o OD volta sozinho depois do boot?** Se o linger do usuário cai
ou uma unidade fica `disabled`, as unidades `--user` só sobem com alguém logado —
e depois de um apagão não há ninguém logado. Pior: quem deveria avisar é
exatamente o serviço que não subiu, então o silêncio parece normal.

### O que entrou

- `core/boot_idempotente.py`: lê `loginctl show-user <user> -p Linger` e
  `systemctl --user is-enabled` de `od-core`/`od-llm`. Só LÊ — não habilita,
  não desabilita, não reinicia. Falha de leitura = "não foi possível ler"
  (nunca reprovação por achismo, nunca exceção).
- Check não-crítico `boot` no `/health`, com cache de 5 min.
- `tests/test_boot_idempotente.py` **11 testes** (executor injetado).

### Prova viva

- MainPID **2319599**, `NRestarts=0`, `/health ok=true · 35 checks`,
  `transitorios=[]`.
- `boot: up — tudo volta no boot (linger=yes · od-core.service=enabled ·
  od-llm.service=enabled)`.
- Containers do stack: todos `unless-stopped` (voltam com o Docker).
- Gate completo: **6058 passed / 23 skipped / 0 failed** (274 s).

### Limite honesto e pendência do dono

Queda de energia **real** não foi simulada: a máquina está 107 h no ar e cortar
energia é ação do dono. O que está provado é o detector (por teste, com durações
reais) e o estado de boot (por leitura ao vivo). Falta só o físico: conferir
`AC Recovery = Power On` na BIOS do OptiPlex — sem isso nada religa a máquina
sozinha.

### Próximo da sequência

**Reranker neural** — o último item de código aberto. Enxugar o prompt segue no
fim da fila. Depois daí só resta decisão/compra do dono ou infra externa.

---

## 6. Varredura do resto da fila (o que dá para fazer sem o dono) — 30/11/2026

Depois de colapso e energia, os itens de **código** que sobravam foram medidos
antes de mexer:

- **Reranker neural** (I2): `sentence_transformers` não está instalado e o
  cross-encoder `ms-marco-MiniLM-L-6-v2` não está em cache — só existe o
  `all-MiniLM-L6-v2` do I1. Plugar custaria dependência pesada + download para
  um gate que **já está 8/8 · 0/8 · 6/6 · 2/2**, sem erro para corrigir. Decisão
  de manter o reranker próprio (cosseno + overlap IDF) segue de pé; fica
  registrado no TODO com os números.
- **`xdg-desktop-portal`**: causa encontrada — máquina **headless**,
  `portal-gtk` morre com `cannot open display:` e o portal espera 25 s por
  backend até o timeout de 90 s, em ciclo de ~14 min; **zero flatpaks
  instalados**, então nada do OD depende dele. Correção proposta:
  `systemctl --user mask xdg-desktop-portal{,-gtk}.service` (reversível com
  `unmask`). **Não aplicada** — é mudança de sessão, precisa do ok do dono.
- **Estacionar as ferramentas ociosas (~415 MiB)**: depende de `stop` em
  `stirling-pdf` (396,6 MiB, 96% do total), `flatnotes`, `it-tools` e
  `cyberchef` — derruba as 3 actions `flatnotes_*` até um `compose start`.
  Não aplicado: parar serviço é ordem do dono (regra 7).
- **Enxugar o prompt**: segue no **fim** da fila por decisão de 30/11 (ganho
  medido ~500 tokens, risco no prompt de persona/vedação).
- **Connection pools, VRAM no comparador, OTel/Grafana**: sem demanda medida ou
  infra externa — decisão do dono.

Ou seja: a fila de código está **esgotada**; o que resta precisa de uma linha
do dono (mask do portal, estacionar containers, BIOS, compras) ou de decisão
registrada.

---

## 7. Portal de desktop mascarado — 30/11/2026 (15:22)

Ordem do dono: *"aplique o mask do xdg-desktop-portal e do portal-gtk e
confirme que o journal para de acusar erro"*.

**Gatilho medido (o que faltava no §6):** não é timer nenhum. Quem pede
`org.freedesktop.portal.Desktop` ao D-Bus de sessão a cada ~15 min é o
**Chromium headless do `network-watchdog`** (playwright,
`tools/monitor/vigia_rich.py`), que sobe a cada ciclo e consulta o portal. Num
host **headless**, o backend GTK morre com `cannot open display:` (exit 1) e o
portal principal espera 25 s por cada um dos 3 backends até o systemd matar por
timeout (90 s) — daí o `Failed to start` em nível err nos dois units, em ciclo de
~14 min. Zero flatpaks instalados; nada do OD depende do portal.

**Aplicado (sessão do usuário, fora do repo):**

```
systemctl --user mask xdg-desktop-portal.service xdg-desktop-portal-gtk.service
systemctl --user reset-failed xdg-desktop-portal.service xdg-desktop-portal-gtk.service
```

**Prova viva, janela de 31 min (14:51 → 15:22):**

| Verificação | Resultado |
|---|---|
| `journalctl --user -p err --since "14:51"` | **`-- No entries --`** |
| `systemctl --user --failed` | **0 units** |
| `is-enabled` dos dois | `masked` / `masked` |
| `is-active` dos dois | `inactive` / `inactive` |
| Ciclos reais do Chromium (15:02 e 15:17) | falham **na hora**, **1 linha prio 6 (info)**: `Activation via systemd failed … is masked` |

Ou seja: os 90 s de espera e o erro em nível err acabaram; sobra uma linha
**informativa** por ciclo, do próprio `dbus-daemon`, dizendo que a unidade está
mascarada. Reverter (se um dia entrar flatpak ou diálogo gráfico):
`systemctl --user unmask xdg-desktop-portal{,-gtk}.service`.

**Registro:** sem bump SemVer e sem restart do `od-core` — nada do app mudou.
TODO: abertos **17 → 16**.

---

## 8. Reranker neural: fechado sem plugar — 30/11/2026

Ordem do dono: *"marque o reranker neural como fechado (não plugar, medido) no
TODO e registre a decisão"*.

Era a última ponta de **código** aberta da fila (I2, parte neural). O
`CrossEncoderReranker` (`core/hybrid_search.py:296`) já existia e estava testado,
mas nunca foi plugado: a RAG usa o reranker próprio (cosseno + overlap IDF).

**A medição que decide (30/11):**

- `sentence_transformers` **não está instalado** e o cross-encoder
  `cross-encoder/ms-marco-MiniLM-L-6-v2` **não está no cache** do HuggingFace (só
  o `all-MiniLM-L6-v2`, do I1) → plugar = dependência pesada + download novo;
- o gate da RAG híbrida já está **8/8 relevantes · 0/8 irrelevantes · 6/6
  paráfrases · 2/2 estruturais** — não existe erro de ordenação que o
  cross-encoder neural possa corrigir hoje.

**Decisão: NÃO PLUGAR, fechado.** O módulo e os testes ficam como estão,
desligados. **Critério de reabertura:** só se o gate acusar um erro de ordenação
que o reranker próprio não separe — e, nesse caso, medir o cross-encoder **no
gate antes** de instalar.

**Registro:** sem bump SemVer e sem restart do `od-core` (nada do app mudou).
TODO: abertos **16 → 15**; a fila de **código** fica só com *enxugar o prompt*,
que segue no **fim** por decisão de 30/11.

---

## 9. Higiene da tabela P3 do TODO — 30/11/2026

Pedido do dono: *"Corrija a tabela P3 do TODO marcando R5 e cache de embedding
como entregues"*. Os dois estavam `[x]` no detalhamento (linhas do §R5 e do
§RAG), mas a tabela-resumo P3 ainda os listava como pendentes — conferido no
código/CHANGELOG antes de mexer:

- **#15 R5 Eval framework no CI** — entregue 28/11: `evals/locomo.py` +
  `evals/locomo_subset.jsonl` (3 conversas, 69 turnos, 27 perguntas),
  `evals/benchmarks.py`, baseline `evals/baseline-locomo.json`, gate no CI;
  medido recall@5 93% / MRR 0,889 / 0 falsos positivos; 27 testes.
- **#16 RAG cache de embedding de documento** — entregue 28/11: já existia
  (store persiste `vector_json`, `sync()` compara o sha), provado em
  `tests/test_rag.py::TestCacheDeEmbedding` (3 casos contando chamadas do
  provider), com 2 desperdícios corrigidos (`add_many` duplicado e
  `_listar_namespace()` pagando embedding por sync).

Nada de código mudou: só os títulos das duas linhas da tabela P3, no mesmo
formato das outras entregues (~~riscado~~ + **ENTREGUE data** + prova). Sem bump
e sem restart.

## 10. Credencial padrão da OD e Homebox na conta certa — 30/11/2026 (16:12)

Pedido do dono (enviado no meio do turno do "próximo"): *"leia txt e guarde o
email e senha. esse é o padrão de OD, toda vez que algum sistema interno pedir
email e senha é esse que deve usar. já troque o do homebox por ele"*.

**O que o `txt.txt` trazia:** o par entregue pelo dono (e-mail + senha), agora a
credencial padrão. Ele foi guardado com nome próprio no `.env` **não rastreado**
(`OD_EMAIL_PADRAO`, `OD_SENHA_PADRAO`) — o valor não aparece em arquivo nenhum
do repositório, só no espelho do cofre. A regra virou a **28** de
`iniciar/RULES.md`.

**Homebox — o achado:** o login da conta do sistema **não funcionava**.
`POST /api/v1/users/login` com `HBOX_API_EMAIL`/`HBOX_API_PASSWORD` do `.env`
devolvia **401**: desde 17/10 o `.env` nunca casou com o hash do banco (o mesmo
defeito registrado na rotação daquele dia) e o que autenticava era só a API key.
Ou seja, "trocar no `.env`" sozinho não trocaria nada.

**O que foi feito (na conta real, não só no arquivo):**

1. Backup consistente antes: `sqlite3 .backup` →
   `/tmp/hb_pre_credenciais.db` (311 KB).
2. `users` do SQLite do container: e-mail novo + hash **argon2id
   m=65536,t=3,p=2**, 16 bytes de sal, 32 de hash — a mesma régua do hash
   antigo (conferido antes).
3. `PRAGMA wal_checkpoint(TRUNCATE)` para o `-wal` não reverter a troca.
4. `.env`: `HBOX_API_EMAIL`/`HBOX_API_PASSWORD` alinhados ao par padrão; bloco
   novo de credencial padrão no topo.
5. `vault_env_mirror.py`: as duas chaves na allowlist + pareamento
   `OD_SENHA_PADRAO → OD_EMAIL_PADRAO`.

**Prova viva:**

| Verificação | Antes | Depois |
|---|---|---|
| Login com o par novo | 401 | **200** (token + 4 cookies) |
| Login com o e-mail antigo | — | **401** |
| `GET /users/self` | — | `"email":"nickyvirthy@gmail.com"` |
| API key (`/api/v1/entities`) | 200 | **200 · 9 entidades** |

Nada do inventário precisou de ajuste: a API key não é invalidada pela troca de
senha. Sem bump e sem restart (o `od-core` não lê e-mail/senha do Homebox em
runtime; a API key é a mesma). `tests/test_vault_env_mirror.py` +
`tests/test_vault.py`: **7 passed**.

**Limite honesto:** o espelho do cofre não foi reexecutado nesta janela
(`vault_env_mirror.py --check` passou de 60 s e foi interrompido); as duas
chaves entram na próxima execução, que lê a allowlist.

**Próximo da fila:** enxugar o prompt/contexto (fim da fila por decisão de
30/11) — a medição começou: o system prompt tem 3.157 chars e os prompts reais
no journal têm 4.629 e 6.417 chars.

## 11. Enxugar o prompt: fechado por medição — 30/11/2026 (16:35)

Item *"Chat: enxugar o prompt/contexto"*, o último de código da fila. A premissa
já tinha sido revista em 17/11 (a cota do Gemini é por **requisição**, não por
byte), então o ganho possível seria latência. Medi antes de mexer, no journal
do `od-core`, **42 prompts reais** de rotas com LLM:

| métrica | valor |
|---|---|
| mínimo | 3.139 chars |
| p50 | 5.036 chars |
| máximo | 6.565 chars |
| estimativa de tokens (÷4) | ~780 a ~1.640 |
| janela que o `orcamento_janela` já aplica | **8.192** tokens |
| latência real (groq, 6.417 chars) | **0,9 s** |
| latência do local | 31 s — **geração** do 3B, não leitura do contexto |

Ou seja: o prompt ocupa 10–20 % da janela, o histórico já é fatiado por turnos e
por orçamento, e na nuvem a resposta chega em menos de 1 s. **Não há latência a
ganhar cortando texto** (o que existe para cortar são guardas: Google, limites,
capacidades inexistentes, bloco de voz do perfil). Item fechado como
*"não há o que enxugar"*, com o número na mão.

**O achado que o item rendeu:** o bloco `Motor real` do system prompt dizia que
**todas** as respostas vinham do Qwen local e mandava negar nuvem. Verdade em
01/10 (só existia o local), **mentira desde 14/11** (`groq,gemini,local`) — todo
turno respondido pelo Groq carregava a instrução de negar o próprio Groq.
Reescrito:

> Motor: as respostas saem da cadeia do Omega Drakon — Groq e Gemini na nuvem,
> com o Qwen (qwen2.5-coder-3b) no llama-server local de reserva. Nunca afirme
> ser GPT/OpenAI, Claude ou outro produto: perguntado sobre o modelo, diga qual
> da cadeia respondeu, sem inventar.

System prompt **3.157 → 3.118 chars**. As guardas continuam fixadas por teste
(`test_motor_real_*` exige `qwen`, `llama-server` e `Nunca afirme ser`): nenhum
teste foi afrouxado. `test_personality` + `test_identity` + `test_orquestrador` +
`test_multi_ia`: **164 passed**. Sem bump.

**Próximo:** fila de código **zerada** (abertos 15 → 14, todos dependentes do
dono). O primeiro da lista que não depende de terceiros é *estacionar as
ferramentas ociosas* (~415 MiB), que precisa do ok dele para parar os containers.

**Deploy validado (regra 7.3):** gate completo **6103 passed / 16 skipped / 0
failed** (346,7 s, rc=0); commit `ae3b7ce` publicado (`HEAD == origin/master`);
`systemctl --user restart od-core` verde — MainPID **2450227**, `NRestarts=0`,
`/health` **up, 35 checks**, journal `-p err` **0** (o `degraded` que apareceu 8 s
após o boot era transitório e sumiu sozinho). O `registro_restart` gravou a
entrada com commit `ae3b7ce` em `iniciar/session.json`.

## 12. Espelho do cofre reexecutado — 30/11/2026 (17:05)

Pedido do dono: *"Reexecutar o espelho de segredos do cofre com as chaves
novas"*. Rodei primeiro em modo **`--check`** (só leitura) para ver o estado real
antes de gravar — o espelho leva ~6 min, uma chamada `bw` por item:

| chave | antes |
|---|---|
| 18 segredos antigos | conferiam |
| `HBOX_API_PASSWORD` | **DIVERGENTE** (é a senha nova) |
| `OD_EMAIL_PADRAO` / `OD_SENHA_PADRAO` | **item_nao_encontrado** |

**Achado no caminho:** o próprio aviso do espelho acusou **7 segredos vivos no
`.env` fora da allowlist** — nunca tinham cópia no cofre, existiam só naquele
arquivo: `FLATNOTES_PASSWORD`, `FLATNOTES_SECRET_KEY`, `OD_RADIO_TOKEN`,
`AZURACAST_API_KEY`, `GRAFANA_ADMIN_PASSWORD`, `OD_META_VERIFY_TOKEN` e
`SUDO_PASSWORD`. Entraram em `CREDENCIAIS` com nota (allowlist **21 → 28**).

**Execução:** escrita completa → **28/28 gravados+conferem**, cofre com **30
itens**. **Confirmação independente:** `--check` novo → **28/28 conferem, rc=0**.
`tests/test_vault_env_mirror.py`: **7 passed**. Sem bump e sem restart (nada do
app mudou).

**Limite:** o espelho mantém itens antigos que não estão na allowlist
(`FlatNotes — caderno`, `Home Assistant HA`) — ele grava e confere o que está na
lista, não apaga nada. Remover/renomear é decisão do dono.

---

## 13. Retomada "leia iniciar" (17:34–17:40), autor OpenCode (MiMo)

**Pedido do dono:** *"leia iniciar"* — retomada pelo checkpoint (regra 24a).

### Estado medido (`date -Is` = 2026-11-30T17:34:08-03:00)

- **Código:** `HEAD == origin/master == 811c2cd` ("Anota no TODO o espelho
  concluído…", 16:55), árvore **limpa**, `1.47.0+2085`.
- **Serviço:** `od-core` **active**, MainPID **2450227**, desde 30/11 16:26:54
  (o restart verde do deploy `ae3b7ce`), `NRestarts=0`; `GET /health` →
  `ok=true · up · 35 checks`, `transitorios=[]`.
- **Journal:** `journalctl -p err --since 16:26` → **`-- No entries --`**.
- **Quarentena:** **30** faixas (inalterada).
- **TODO:** **17 abertos / 157 fechados**.
- **Timers:** `od-io-probe` última 17:29:21 (próxima 17:34:21);
  `od-suplentes` última 16:53:23 (próxima 17:53:23).
- **`txt.txt`:** sem recado novo do dono — só os três registros desta data.
- **Brief multi-IA** (`tools/brief_multi_ia.py`): bate com o `session.json`
  (checkpoint = `espelho_cofre_reexecutado_2026_11_30`, 30/11 17:05).

### Onde a sessão está

Fila de **código zerada** (regra 27). Últimas entregas de 30/11: colapso
fechado com prova viva, retorno de energia (boot idempotente), reranker fechado
sem plugar, higiene da tabela P3, credencial padrão da OD + Homebox na conta
certa, enxugar o prompt fechado por medição, espelho do cofre 28/28.

O que **resta depende do dono**: estacionar containers (~415 MiB), BIOS
`AC Recovery = Power On`, nobreak com USB, mídia off-site, PIN do Bluetooth,
quarentena de `revisar/` (30 faixas), app por papel, WhatsApp Cloud API (criar
app no Meta), OTel/Grafana, I1 semantic cache, VRAM no comparador — e a
sugestão não escolhida de 30/11 *"perguntar ao OD ao vivo qual modelo
respondeu"* (gasta 1 requisição da cota).

### Nada executado

Somente leitura (`git`, `systemctl`, `curl`, `journalctl`, contagem do TODO).
Nenhum restart, nenhum bump, nenhum container parado, nenhum arquivo do dono
tocado. Registro: `session.json` (entrada nova) e esta transcrição.

---

## 14. "Quando for usar o que devo fazer?" — religação das ferramentas (17:45–17:55), autor OpenCode (MiMo)

**Pedido do dono:** pergunta de continuação do item *estacionar as ferramentas
ociosas* — como reativar na hora de usar.

### O que foi medido (antes de responder)

- **`restart: unless-stopped`** nos 5 candidatos (`docker inspect`): parado à
  mão fica parado, inclusive após reboot; **nenhuma automação** do OD chama
  `compose up` (varridos `systemd/`, `tools/`, `runtime/`).
- As actions **já existem** no catálogo (`tools/actions/actions.py:4876-4884`):
  `nomad_tools_restart <serviço>` (roda `compose restart`), `nomad_tools_status`
  (`compose ps`) e `nomad_tools_up` (`compose up -d`, sobe **todos**). Nenhuma
  está em `ACOES_SENSIVEIS_PADRAO` (`core/orchestrator.py`) → **sem aprovação**.
- **Prova em sandbox (regra 10):** compose próprio em `/tmp/opencode/od_probe`,
  container `od_probe_restart` com imagem local — `up` → `running`; `stop` →
  `exited`; **`docker compose restart` → `Restarting → Started`, estado
  `running`**. Ou seja, a action **reativa** um estacionado. Sandbox removido
  (`docker rm -f` + `compose down`), zero resíduo.
- **Portas dos 4** (para o aviso de acesso): todos no LAN `192.168.0.205`
  (`:8400` stirling, `:8200` flatnotes, `:8430` it-tools, `:8100` cyberchef) —
  parados, dão conexão recusada.

### Resposta entregue (3 caminhos)

1. **Chat com o OD:** "sobe o stirling-pdf" → `nomad_tools_restart` (sem
   aprovação, provado no sandbox); `nomad_tools_status` vê quem está no ar.
2. **Terminal:** `docker compose -f /home/alex/OmegaDrakon/docker/tools-compose.yaml start stirling-pdf`
   (`start` sobe parados; imagens e notas intactas).
3. **Pedir no chat** para a sessão religar.

### Registros

- `txt.txt`: bloco "COMO RELIGAR UMA FERRAMENTA ESTACIONADA" com os 3
  caminhos (regra 14 — sem copiar/colar do chat).
- TODO: checkbox **no fim** do backlog — *botão de religar no `/admin`*
  (sugestão não escolhida, regras 21/27).
- Nada foi estacionado ainda: a ordem de parar containers continua com o
  dono (regra 7). Sem bump, sem restart.

---

## 15. "Pare só 3" + botão de religar entregues (18:00–18:40), autor OpenCode (MiMo)

**Pedido do dono:** *"ja ia mesmo pedir o botão, vlw. pare só 3"* — estacionar
`stirling-pdf`, `it-tools` e `cyberchef` (o `flatnotes`, o caderno, **fica**) e
implementar o botão de religar no `/admin`.

### 1. Estacionado (ordem do dono, ao vivo)

| Antes | Depois |
|---|---|
| stirling-pdf 232,9 MiB · it-tools 1,8 · cyberchef 2,0 (rodando) | **0 B nos três — 236,7 MiB liberados** |
| flatnotes 12,7 MiB | **flatnotes 12,7 MiB (ligado, como pedido)** |

`/health` → `ok=false · degraded` **só** com `tool_stirling_pdf`,
`tool_it_tools`, `tool_cyberchef` (não-crítico, nada caiu para `down`; o
`mqtt` que apareceu no boot voltou a `up` sozinho). O notifier manda o alerta
"Ferramenta fora" ~2 min depois (cooldown 1/h por ferramenta) — é o monitor
sendo honesto. Disco **não** mudou (imagens e volumes intactos).

### 2. Botão de religar (mesma entrega)

- `core/nomad_tools.py`: `COMPOSE_FILE`, `estados_containers()` — lê
  `compose ps -a`, `docker` fora = `desconhecido`, serviço nunca criado =
  `ausente` (**nunca finge que estacionou**) — e `religar()` = `compose start`
  com **argv fixo, sem shell**: serviço fora do compose é recusado **antes de
  tocar no docker**.
- `integrations/api/server.py`: `GET /api/nomad/estado` (cruza o estado do
  **container** com a sonda HTTP do monitor — ferramenta respondendo mal não
  vira botão de religar à toa) e `POST /api/nomad/religar`, com o portão de
  três portas do resto do painel; seção **"Ferramentas estacionadas"** no
  `/admin` (chips verde/âmbar + **Religar** por parada) e o JS
  `nomadCarregar`/`nomadReligar`.
- `tests/test_nomad_religar.py` (**17**, novo) e `test_api` rotas
  **160 → 162** nas listas `expected`/`public`.

### 3. Provas

- Gate completo: **6120 passed / 16 skipped / 0 failed** (287 s, rc=0).
- Restart verde (regra 7.3): MainPID **2577520**, `NRestarts=0`, journal
  `-p err` **0**.
- Ao vivo: `GET /api/nomad/estado` → `estacionadas: [it-tools, stirling-pdf,
  cyberchef]`, kiwix/flatnotes `running` com sonda `ok`; **401** sem chave;
  **400** em `servico=xyz`; `POST religar it-tools` → **200** e container
  `running` (7,8 MiB) — **re-estacionado em seguida**, então a ida e a volta
  estão provadas e o estado final é o pedido: **3 parados**.
- `/admin` servido contém `nomad-lista` / `nomad-refresh` / `nomadReligar`.

### Registros

CHANGELOG, TODO (2 checkboxes fechados: estacionar e o botão — o botão
entrou aberto hoje e saiu fechado: abertos **18 → 16**, fechados **157 →
159**), `ATRIBUICOES.md`, `session.json`, esta transcrição, `txt.txt` e
Telegram. Sem bump (`1.47.0+2085`).

---

## 16. Pergunta sobre desligar por inatividade + 2 itens anotados (18:45–18:55), autor OpenCode (MiMo)

**Pergunta do dono:** *"se eu religar uma ferramenta, ela volta a desligar
depois de um tempo sem usar, exemplo 24 horas? Me diga o acontece agora?"*
Depois: *"isso anote, e também um jeito do health não ficar me incomodando,
tipo ferramenta fora, mas foi eu quem pediu então está OK"*.

### Resposta medida (nada por palpite)

**Não existe desligamento por inatividade em lugar nenhum.** Checagens:
crontab do usuário vazio; `/etc/cron.d` e `/etc/cron.daily` sem docker (só
`e2scrub`/`sysstat`); timers systemd só `od-io-probe`, `od-os-updater`,
`od-suplentes`, `od-pg-dump`… nenhum para container; nenhuma variável
`IDLE`/`INATIV`/`AUTO_STOP` no `.env` nem no compose; actions de parada
(`nomad_tools_down`) são manuais via chat. Política `restart: unless-stopped`
só religa em crash. **Religou → fica até você parar** (botão no `/admin`,
"para o stirling" no chat ou `compose stop`); após reboot as 3 estacionadas
ficam paradas e a que você religou e estava no ar volta sozinha.

### 2 itens novos no TODO (abertos, backlog)

1. **Desligar sozinho após X horas sem uso** — relógio de ociosidade (ex.: 24 h
   sem requisição → `compose stop`), mantendo o botão de religar.
2. **/health e Telegram não gritam com ferramenta estacionada de propósito** —
   hoje parar as 3 deixa `/health degraded` + alerta "Ferramenta fora" ~2 min
   depois (cooldown 1/h); ideia: container `exited` por decisão do dono (o
   `compose ps -a` distingue; crash não conta — o `unless-stopped` religa)
   conta como **estacionada**: não vira degraded nem alerta; religou, volta a
   ser vigiada.

Contadores do TODO: **16 → 18 abertos**, 159 fechados. Só anotação — sem
bump, sem restart, gate não precisou rodar. Registros: `session.json`,
`txt.txt` e Telegram.
