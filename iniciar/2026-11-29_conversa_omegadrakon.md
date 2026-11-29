# Conversa OmegaDrakon — 29/11/2026

> Transcrição do dia (regra 4 de `iniciar/RULES.md`). O estado operacional
> canônico continua em `iniciar/session.json`; aqui fica o relato do que foi
> dito, decidido e entregue em cada turno.

---

## §1 — Lote herdado da madrugada/manhã (04:15–06:20), autor Freebuff (Buffy)

Registrado nos checkpoints de `session.json`; resumo para o dia não nascer
órfão:

| Hora | Entrega | Commit |
|---|---|---|
| 04:15 | Pré-escuta da quarentena no `/radio-pro` provada ao vivo (38 faixas) e sonda horária dos suplentes | `4ad9093`, `d2bcbba` |
| 05:16 | Decisões na quarentena (editar/renomear, apagar) e piso do RAG corrigido (2 falhas antigas; regra medida de termo único) | `63e3d56` |
| 05:24 | Ouvir a versão do acervo e aprovar faixa (move para `acervo/<gênero>/` e ressincroniza) | `610a8c2` |
| 05:42 | Três faixas curtas viram vinheta (playlist `vinhetas`, fora do `acervo.db`) + 2 bugs de sync corrigidos | `8bc8a79` |
| 06:15 | `tools/atualizar_acervo.py`: reclassifica e completa; 503 faixas, 0 sem gênero ou curiosidade | `352c868` |

Estado ao fim do lote: `HEAD == origin/master == 352c868`, árvore limpa,
`od-core` reiniciado às 05:34:22 (MainPID 311529), quarentena 31.

---

## §2 — Retomada "leia iniciar" (09:05), autor Freebuff (Buffy)

**Pedido do dono:** *"leia iniciar"*.

### O que foi lido

`iniciar/RULES.md`, `iniciar/README.md`, `iniciar/ATRIBUICOES.md`, o topo e o
fim de `iniciar/session.json` (checkpoints de 28/11 22:30 e de 29/11 até 06:20),
`txt.txt` (5 recados de 29/11) e os últimos commits.

### Estado medido (`date -Is` = 2026-11-29T09:05:42-03:00)

- **Código:** `HEAD == origin/master == 352c868`, árvore limpa, `1.47.0+2085`.
- **Serviço:** `od-core` **active**, MainPID **311529**, desde 29/11 05:34:22,
  `NRestarts=0`; `journal -p err` **0** linhas em 3 h.
- **Quarentena:** `GET /api/radio/quarentena` → **30** (era 31 às 06:20) — o
  dono seguiu decidindo pelo painel.
- **TODO:** **21 abertos / 142 fechados**.
- **Timers:** `od-io-probe` última 09:05:34 (success), próxima 09:10:34;
  `od-suplentes` última 08:44:23, próxima 09:44:23.

### Achado — `/health` dizia `degraded` sem lentidão real

`GET /health` devolvia `ok=false`, `status=degraded`, 34 checks,
`transitorios=[]`. O **único** item fora de `up` era `latencia`:
`p95 acima de 250ms — site p95=10.6ms; health p95=1914.4ms`.

Causa **medida**, não suposta:

1. `systemd/od-io-probe.service` grava o alvo `health` com `--series 5` — com
   cinco amostras o p95 é praticamente o **máximo**, então uma amostra decide
   o veredito do agregado.
2. A amostra de 1914 ms é a **primeira** do ciclo, logo depois da rajada de 20
   requisições concorrentes do próprio probe (`--rotulo site --concurrentes 20
   --threads 8`) contra o mesmo servidor stdlib.
3. Medição manual no mesmo instante: **11 chamadas entre 4 e 27 ms**
   (`/site/index.html` em ~1 ms).

Conclusão: o sistema está saudável; a métrica é que é frágil. Virou checkbox
aberto no §4 do `docs/ANALISE_SISTEMA_TODO.md`, com as três opções de correção
(a decidir): subir `--series` do alvo `health`, rodar `health` antes de `site`
ou descartar a primeira amostra de aquecimento.

### O que foi feito

Somente leitura (`git`, `systemctl`, `curl`, `journalctl`,
`data/io_monitor.json`) e registro: `session.json`, esta transcrição,
`ATRIBUICOES.md`, checkbox no TODO e `txt.txt`. **Nenhum** restart, bump,
container parado ou arquivo do dono tocado.

### Próximo passo

O dono continuar a triagem das **30** restantes da quarentena; decidir se
corrige a sonda de latência (item novo do TODO §4).

---

## §3 — Sonda de IO com aquecimento (09:2x), autor Freebuff (Buffy)

**Pedidos do dono:** *"Corrija a sonda de IO para o `/health` parar de ficar
degraded por uma única amostra de aquecimento"* e, durante o trabalho:
*"toda vez que encontrar um erro corrija. se isso não for regra agora passa a
ser"*.

### Causa medida

O timer roda o alvo `site` (20 concorrentes, 8 threads) **antes** do `health` no
mesmo serviço e no mesmo `ThreadingHTTPServer`. A **primeira** chamada ao
`/health` seguinte paga a fila daquela rajada; com `--series 5` o p95 é
praticamente o máximo, então aquela amostra fria decidia o veredito do
agregado — 1914,4 ms contra 4–27 ms nas seguintes.

### Correção

`tools/monitor/io_probe.py`: `serie()` ganhou `aquecimento` e o CLI
`--aquecimento N` (**padrão 1**). As requisições de aquecimento são executadas
e **descartadas** da medição; as latências descartadas ficam no JSON
(`aquecimento`, `aquecimento_ms`), para a quantidade ser verificável e não
suposta. `--aquecimento 0` restaura o comportamento antigo.

### Prova viva

Rodando os mesmos comandos da unit:

- `site`: série n=20 p50 1,02 ms / p95 1,18 ms; aquecimento descartado 29,34 ms;
  concorrente 20 → p95 13,6 ms, 816,8 req/s.
- `health`: aquecimento descartado **50,71 ms**; série n=5 p50 **12,81 ms** /
  p95 **13,48 ms**.
- `GET /health` → **`ok=true · status=up`, 34 checks**, `transitorios=[]` e
  `latencia` = `up` (`p50=12,81ms p95=13,48ms alvos=2`).
- `tests/test_io_monitor.py` → **19 passed** (6 casos novos em
  `TestAquecimento`).
- **Gate completo (1ª rodada):** **6005 passed / 16 skipped / 2 failed** —
  `TestMainDaSonda` contava exatamente `--series + --concurrentes` chamadas e
  não sabia da amostra de aquecimento. Corrigido o teste (não o código): conta
  3 e 6 chamadas e confere `aquecimento == 1` e a linha
  `aquecimento 1 descartada(s)` na saída humana.
- **Gate completo (final):** **6007 passed / 16 skipped / 0 failed** (271 s).

Sem restart (o check `latencia` lê o JSON a cada chamada) e sem bump:
`1.47.0+2085`.

**Confirmado no ciclo de produção** (`od-io-probe.timer`, 09:20:38): `site`
aquecimento **28,61 ms** descartado; `health` aquecimento **32,31 ms**
descartado, 5 amostras com p95 **15,12 ms**; `GET /health → ok=true · up`, 34
checks, `latencia` = `up` (`p50=14,38ms p95=15,12ms`).

### Regra nova (ordem do dono)

`iniciar/RULES.md` — **regra 25, "Erro encontrado é erro corrigido"**: medir a
causa, corrigir a causa, validar com prova, registrar (CHANGELOG, TODO,
`iniciar/`, Telegram) e publicar. Continuam exigindo ordem explícita: o que
depende de decisão/compra/credencial do dono, arquivo dele e estado
externo/serviço. E nunca se "corrige" enfraquecendo teste ou escondendo falha.

---

## §4 — Filtro por motivo na quarentena (09:4x), autor Freebuff (Buffy)

**Pedido do dono:** *"Implemente o filtro por motivo na quarentena do
/radio-pro"* (era a sugestão de 29/11 já registrada no backlog).

### O que foi feito

- **Chave derivada do que o pipeline fez**, não etiqueta digitada:
  `duplicada` (`revisar/duplicadas/`), `parecida` (`revisar/` solta **com**
  original no acervo), `sem_original` (`revisar/` solta **sem** nada parecido) e
  `qualidade` (`reprovadas/`). A ordem é deliberada: cópia exata também tem
  parecida de razão 1,0, mas o primeiro rótulo é `duplicada`; e reprovada por
  qualidade não vira "sem original".
- **API:** `GET /api/radio/quarentena?motivo=<chave>`; a resposta traz
  `motivos` (contagem de todos — os chips precisam do número real), `filtro`,
  `total` (quarentena inteira) e `total_filtrado`. Chave desconhecida → **400**
  com `validos`.
- **Página:** chips em `#qtFiltros` (só motivos com total > 0), clique refaz a
  consulta no servidor e o status vira "5 de 30 · filtro: Cópia exata".

### Prova viva (após restart)

| Filtro | Faixas |
|---|---|
| todas | **30** |
| duplicada | **5** |
| parecida | **23** |
| sem_original | **2** |
| qualidade | **0** |

`?motivo=xyz` → **400** `motivo_invalido` com os válidos. Página servida com
os chips. Testes: `test_radio_quarentena.py` **85 passed**, `test_api.py`
**215 passed**, gate completo **6020 passed / 16 skipped / 0 failed**.

**Restart verde** (regra 7.3): MainPID **581572**, `NRestarts=0`, `/health`
`ok=true · up · 34 checks`, journal `-p err` 0. Sem bump (`1.47.0+2085`).

---

Segunda ordem no mesmo turno — **regra 26, "Autonomia no que não precisa de
supervisor"**: *"o que pode ser atualizado sem a necessidade do supervisor pode
ser implementado, só avise o que foi feito"*. Sem dependência externa,
implementa-se e avisa-se; só compra/credencial/conta, decisão de produto ou
identidade do dono, arquivo dele fora do repositório, estado externo
(deploy/restart não verde, containers, serviço de terceiro), exposição à
internet e reescrita em massa de arquivo rastreado continuam pedindo ordem.

## 11:0x — Aprovar em lote as faixas de um filtro (pedido do dono)

Dono: *"Permita aprovar em lote as faixas de um filtro da quarentena"*. É a
sugestão que estava aberta no TODO §4 desde o filtro por motivo.

### O que foi feito

- **Um sync por lote, não por faixa.** `integrations/radio_quarentena.py`
  separou `_mover_para_acervo()` (resolve, valida, move) de
  `_sincronizar_acervo()` (o `_ressincronizar` do pipeline), porque o sync
  reindexa o acervo **inteiro** e chama o AzuraCast: 23 faixas = 23
  reindexações antes, 1 agora. `aprovar_faixa()` continua com o mesmo
  contrato de retorno; `aprovar_faixas()` é a porta do lote.
- **Recusa isolada.** Cada faixa passa pelas mesmas regras do ✓ individual
  (nome atual, artista obrigatório, destino não sobrescrito). Faixa sem
  artista **fica** na quarentena e vem em `recusadas` com `id` + `motivo`;
  as outras entram. IDs repetidos contam uma vez, teto de 200
  (`LIMITE_LOTE`), e sem nenhuma aprovada o sync nem roda.
- **API:** `POST /api/radio/quarentena/aprovar-lote` `{ids, genero}` → 200 com
  `movidas`/`aprovadas`/`recusadas`/`sync`; **400** em `nada_selecionado`,
  `lote_grande_demais` e `nenhuma_aprovada` (nesse caso o corpo traz
  `ok=false` **e** as `recusadas`, para a tela dizer o porquê). 156 rotas.
- **Página:** com filtro ativo aparece um select de gênero + botão
  "✓ Aprovar as N filtradas" na linha dos chips. Só **com filtro** — o clique
  nunca significa "aprovar a quarentena toda" —, com confirmação mostrando a
  contagem, e o retorno informa quantas entraram, quantas foram recusadas e
  quantas dessas precisam do ✎.

### Prova viva (após restart)

| Chamada | Resultado |
|---|---|
| `POST` `{"ids": []}` | **400** `nada_selecionado` |
| `POST` id inexistente | **400** `nenhuma_aprovada` + `faixa_nao_encontrada` |
| `GET /api/radio/quarentena` | **30** faixas (nada do dono foi movido) |

`od-core` MainPID **639488**, `NRestarts=0`, `/health` `ok=true · up · 34
checks`, journal `-p err` **0**. O `mqtt` apareceu `degraded` nos primeiros
segundos do boot (broker ainda subindo) e voltou a `up` em ~25 s — registrado
aqui para não parecer falha da entrega.

Testes: `tests/test_radio_quarentena.py` **96 passed** (12 novos),
`tests/test_api.py` **215 passed** (156 rotas) e gate completo **5990 passed /
20 skipped / 0 failed** (267 s). Sem bump (`1.47.0+2085`).

---

## 11:11 — O DONO PEDE O MAPA DO QUE FALTA (TODO + CADERNO)

**Pedido verbatim:** *"o que falta. liste tambem do caderno"*.

**Leitura feita na fonte (nada de memória):** `docs/ANALISE_SISTEMA_TODO.md`
(arquivo + backlog de sugestões do §4) e as **11 notas do FlatNotes** lidas pela
API (`GET /api/notes/{título}`, leitura pura, `auth_type: none` no container de
hoje). Contagem de caixas por nota: TODO 3 **17 abertas**, TODO 5 **2**, TODO 6
**12** (é o checklist de release, não pendência), TODO 1/1b/2/4/7 zeradas.

**Estado da quarentena remedido na API:** **30 faixas** — 23 parecidas, 5
duplicadas, 2 sem original, 0 de qualidade. O TODO dizia 38 com 25 "Ao Vivo";
linha corrigida (§4, regra 25). Nada foi movido.

**Itens do caderno que o código já desmente** (achado do levantamento, anotado
para o dono decidir se quer as caixas fechadas): import/export de catálogo
**tem rota** (`GET/POST /admin/ferramentas/import`); Ed25519, templates, teste
unitário gerado e staging existem **só como biblioteca** em
`tools/supply_depot.py` (sem rota/painel); "Hybrid search nativo" foi entregue
pelo I2 em 25/11. As demais seguem abertas de verdade.

---

## 11:40 — CURIOSIDADE DA MÚSICA: REESCREVER OU APAGAR (1º DA LISTA)

**Pedido:** *"vamos para o primeiro da lista. qual é?"* — o primeiro era a
ordem de 29/11: **apagar ou reescrever a curiosidade de uma faixa; se apagar, o
sistema gera outra**. No meio do turno veio a ordem de processo: *"toda vez que
termina uma implementação, você sugere mais três… preciso que siga uma sequência
e as novidades vai colocando no final"* → virou a **regra 27**.

**Entregue:** `integrations/radio_cantores.py` com `definir_curiosidade()` e
`apagar_curiosidade()` — esta última apaga a tag/banco e chama
`enriquecer_pendentes_em_lotes` (o gerador do pipeline) no venv do acervo. A tag
é escrita em processo: o `.venv` do od-core tem mutagen 1.48.1 — a medição
inicial olhou o `python3` do sistema, que não tem, e foi corrigida. Tudo que é recusado (faixa
desconhecida, fora do acervo, arquivo ausente, texto >400) é recusado **sem
gravar nada**. O placeholder "curiosidade pendente" não conta como gerada.

**API:** `POST /api/radio/musicas/curiosidade` (gate do dono, 157 rotas); o
catálogo passou a devolver `curiosidade` e ganhou fallback de SELECT para
`acervo.db` antigo — sem isso o catálogo inteiro esvaziava com uma coluna
faltando (achado do teste, corrigido na causa).

**Página:** botão `✎ Curiosidade` na curadoria do `/radio-pro`; abre com o texto
atual, vazio apaga e pede outra ao gerador (com confirmação).

**Provas:** tag e geração testadas numa **cópia em `/tmp`** (round-trip do TIT3
conferido; nada do acervo editado), catálogo real devolve 118 caracteres,
4 códigos de erro conferidos na API viva. `test_radio_curadoria.py` **53
passed**, focados **445**, gate **6000 / 20 skipped / 0 failed**; restart verde
MainPID **711528**. Sem bump (`1.47.0+2085`).

---

## 12:05 — APROVAÇÃO GRAVA O GÊNERO NO TCON (item seguinte da lista)

**Pedido:** seguir a sequência. Antes de implementar, o dono pediu prós e
contras ("precisa me falar os pros e contras da atualização para eu decidir se
implementa, exclui ou manda para o final da lista") e escolheu **"só gravar
TCON (lote com um gênero)"**; também pediu para eu **sempre sugerir a melhor
opção** nos pontos de decisão.

**Causa medida antes:** `_mover_para_acervo` só movia a pasta. No acervo real,
**27 das 30** faixas da quarentena não têm TCON — e o `atualizar_acervo.py`
reclassifica pelo TCON, então a escolha do dono voltaria para "Outros" no ciclo
seguinte. O select por faixa, sozinho, seria cosmético.

**Entregue:** `_gravar_tcon()` no `radio_quarentena.py`, na aprovação individual
e no lote; `tcon=false` explícito quando a tag falha (movimentação continua) e
aviso na página. A decisão está registrada no TODO §4 (item resolvido sem o
select por faixa).

**Correção de premissa (regra 25):** o venv do `od-core` **tem** mutagen
(1.48.1); a medição anterior pegou o `python3` do sistema. `_escrever_tit3`
passou a escrever em processo; o venv do acervo ficou só para o gerador.

**Provas:** TCON escrito e lido num MP3 real; 9 testes de escrita real com o
`.venv`; gate **6004 passed / 23 skipped / 0 failed**; restart verde MainPID
**741891**, `/health ok · up · 34 checks`; quarentena intacta em 30.

---

## §7 — Retomada "leia iniciar" + continuidade do Freebuff (13:1x), autor OpenCode (MiMo)

**Pedido do dono:** *"leia iniciar"*, seguido de *"quem estava trabalhando em OD
era o freebuff"*.

### Estado medido na entrada (`date -Is` = 2026-11-29T12:55/12:57)

`HEAD == origin/master == 2d83882`, `1.47.0+2085`; `od-core` active MainPID
**741891** (desde 12:16), `/health → ok=true · up · 34 checks`; quarentena
**30** (5 duplicada, 23 parecida, 2 sem original, 0 qualidade); TODO **23
abertos / 148 fechados**.

### Achado: árvore suja com trabalho do Freebuff

Dois arquivos alterados às **12:46** e sem registro em `iniciar/`:
`site/radio-pro.html` e `tests/test_radio_quarentena.py`. É o próximo item da
sequência (regra 27): **"Confirmar o lote faixa a faixa na tela"**. Pelo
informe do dono, a autoria é do **Freebuff (Buffy)** — que saiu antes de fechar
— e não "origem desconhecida"; registrado assim e **continuado de onde ele
parou** (regra 24), sem reverter nada.

O que ele deixou pronto: painel `#qtLoteRecusadas` (nome, motivo em português,
destino e botão **✎ Corrigir** para cada recusada), `qtPintaRecusadas()` nos dois
caminhos da resposta, `qtIrParaFaixa(id)` que sai do filtro ativo se preciso,
`linha.dataset.id` e o teste `test_pagina_lista_as_recusadas_do_lote`.

### Validação e fechamento

- `test_radio_quarentena.py` **105 passed**; focados (`+ test_api` +
  `test_radio_curadoria`) **367 passed**; **gate completo 6050 passed / 16
  skipped / 0 failed** (290 s); `node --check` **rc=0**.
- Prova viva sem tocar no acervo: `POST …/aprovar-lote` com id inexistente →
  **400 `nenhuma_aprovada`** com `recusadas[{id, motivo}]`; quarentena seguiu em
  **30**; a página servida contém o painel.
- **Sem restart e sem bump** (`1.47.0+2085`): só mudou HTML estático.
- Registros: `docs/CHANGELOG.md`, TODO §4 (fechado), `iniciar/session.json`,
  `iniciar/ATRIBUICOES.md` e `txt.txt` + Telegram.

### Próximo da sequência

`§4`: **(1) Ordenar a quarentena por tamanho** → (2) mostrar o aquecimento no
check `latencia` → (3) botão do atualizador do acervo no painel.

---

## §8 — Ordenar a quarentena por tamanho (13:4x), autor OpenCode (MiMo)

Segui a sequência (regra 27): **“Ordenar a quarentena por tamanho”**.

### Recomendação dada ao dono antes de implementar

Colocar a ordenação **no servidor** (`?ordenar=tamanho`), não só na tela: ela
convive com `?motivo=`, sobrevive a recarga e continua certa se a lista um dia
passar do teto (`LIMITE_FAIXAS = 500`); a página só pinta os chips. Chave
desconhecida **recusa em 400** — parâmetro ignorado em silêncio mostraria a
lista “ordenada” sem estar.

### O que foi feito

- `radio_quarentena.py`: `ORDENS` (`""` → “Padrão”, `tamanho` → “Maior
  primeiro”), validação de `ordenar`, sort por `(-bytes, nome)` sobre a lista já
  filtrada e resposta com `ordenar` + `ordens`.
- `server.py`: `GET /api/radio/quarentena` lê `?ordenar=` (sem rota nova).
- `radio-pro.html`: `var qtOrdenar`, `#qtOrdens`, `qtPintaOrdens(d)` com
  rótulos do servidor, `qtCarrega()` montando `?motivo=` + `?ordenar=` e status
  “· maior primeiro”; o estado **não se apaga** ao trocar de motivo.

### Provas

- `test_radio_quarentena.py` **114 passed** (9 novos), `test_api` **215**,
  focados **329**; **gate completo 6059 passed / 16 skipped / 0 failed** (270 s);
  `node --check` **rc=0**.
- **Restart verde (regra 7.3):** MainPID **821454**, `NRestarts=0`,
  `/health ok=true · up · 34 checks`, `transitorios=[]`, journal `-p err` **0**.
- **Ao vivo no acervo:** padrão 30 faixas em ordem de pasta/nome (top3 3,4 /
  6,7 / 10,2 MB) → `?ordenar=tamanho` **11,1 · 10,2 · 7,8 · 6,7 · 6,7 MB** com
  `bytes` decrescente `True`; `?motivo=parecida&ordenar=tamanho` → **23 de 30**;
  `?ordenar=xyz` → **400 `ordenar_invalido`** com `validos=[tamanho]`; página
  servida com os controles. Quarentena intacta em **30**. Sem bump
  (`1.47.0+2085`).

### Próximo da sequência

`§4`: **(2) mostrar o aquecimento no check `latencia`** → (3) botão do
atualizador do acervo no painel.

---

## §9 — Aquecimento visível no check `latencia` (13:4x–13:52), autor OpenCode (MiMo)

**Pedido:** seguir a sequência (regra 27) — item *"Mostrar o aquecimento no
check `latencia`"*.

### O que muda

O `/health` dizia só o p50/p95 e uma amostra fria do próprio probe (a mesma
que causou o `degraded` às 09:05) aparecia como lentidão do sistema, sem como
separar artefato de medição de problema real.

`runtime/launcher.py::check_latencia` passou a acrescentar ao detalhe
`· aquecimento N descartada(s), pior X,Xms (<alvo>)` — **no `up` e no
degradado “p95 acima”**. Os números vêm do que a sonda **já grava**
(`serie.aquecimento`, `serie.aquecimento_ms`, criados no `--aquecimento` de
29/11 de manhã): nenhuma medição nova. JSON gravado por sonda antiga (sem o
campo) também responde: `0 descartada(s)`.

### Provas

- `tests/test_io_monitor.py` **24 passed** (4 novos: contagem, zero explícito,
  soma entre alvos com o pior nomeado e presença no degradado).
- **Gate completo 6063 passed / 16 skipped / 0 failed** (261 s).
- **Antes × depois, mesmo sistema:**
  - antes: `p50=12.25ms p95=14.91ms alvos=2 idade=54s`;
  - depois: `p50=6.25ms p95=7.09ms alvos=2 idade=21s · aquecimento 2
    descartada(s), pior 52.8ms (health)` (JSON real: site 1 [28,52], health 1
    [52,65]).
- **Restart verde (regra 7.3):** MainPID **851365**, `NRestarts=0`,
  `/health ok=true · up · 34 checks`, `transitorios=[]`, journal `-p err`
  **0**. Sem bump (`1.47.0+2085`).

### Próximo da sequência

`§4`: **(3) rodar o atualizador do acervo pelo painel**
(`tools/atualizar_acervo.py` ainda é só linha de comando).
