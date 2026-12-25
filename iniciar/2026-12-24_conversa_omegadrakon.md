# Conversa com o Omega Drakon — 24/12/2026

> Registro da sessão (regras 3/4/23 de `iniciar/RULES.md`).

## §1 — Retomada "leia iniciar": estado verde medido (09h05)

**Pedido do dono:** *"leia iniciar"* — retomada pelo checkpoint, sem pedido
de mudança (regra 3). Autor: **OpenCode (MiMo)**. Nenhuma mudança de
código — leitura, medição e registro.

**Lido (`iniciar/`):** `README.md`, `RULES.md` (33 regras),
`session.json` (checkpoint vigente: `pwa_offline_e_teste_de_queda_2026_12_22`,
101ª parte), transcrição de 19/12 (até a 101ª) e `ATRIBUICOES.md`.

**Estado medido:**

| Item | Valor |
|---|---|
| Versão | 1.49.31 |
| Git | HEAD == `origin/master` == `114cdbf`, **árvore limpa** |
| Serviços | `od-core`, `od-llm`, `od-migracao-temp`, `od-vigia-do-pi` **active**; **0 units failed** |
| Vigia no Pi | `od-vigia` **active/enabled** (`ssh od@192.168.0.210`) |
| `/health` | **200 · `status=up` · `ok=true` · 37 checks · 0 não-up** |
| `analise/` | **vazia** (regra 22) |
| `txt.txt` | sem pedido novo do dono (última linha = 101ª de 22/12) |
| Pendências | **10 abertas** (`docs/PENDENCIAS.md`) |

**Últimas entregas:** 101ª (PWA offline via Tailscale Funnel + teste de
queda em campo, nº 1 fechada) e 100ª (`privilegio` domínio 0–9 + FK
`responsavel`), ambas de OpenCode (MiMo), 22/12.

**Registros:** `iniciar/session.json` (`retomada_2026_12_24`),
`iniciar/ATRIBUICOES.md`, esta transcrição.

**Estado:** pronto; próximo passo só com ordem do dono (regra 26).

---

## §2 — Estudo do nº 3 (Inventário/Homebox — Fase Nicky): pros, contras e A/B/C (09h40)

**Pedido do dono:** *"vamos ao proximo item, como sempre vamos estudar os
pros e contras e a possibilidade de implementação imediata, adiar ou
cancelar"*. Item da fila: **nº 3 — Inventário, próximo passo** (entrou
21/11). Autor: **OpenCode (MiMo)**. Nada alterado — só estudo.

**Medido antes de propor:**

| Fato | Valor |
|---|---|
| Homebox | v0.26.2 **saudável** · **29 itens · 10 locais · 19 tags · R$ 8.148** |
| Itens da Fase Nicky no Homebox | **0** (cabo 16 mm/fusível/terminais, inversor 12 V→127 V 600 W, painel 100 W DIY, casa 24 V — nada comprado/registrado) |
| `docs/COMPRAS.md` | 5 linhas, **nenhuma** com esses itens — regra 31 nunca aplicada a este plano |
| Plano datado | vive **só** na linha do TODO §Inventário (21/11): cabos **dez/26**, inversor **jan/27**, painel **fev/27** |
| Histórico | 10/12 repactuada (dono cadastra quando a compra chegar); 15/12 dono: *"nada a fazer (cadastra no Homebox quando as peças chegarem)"*; fluxo padrão exercitado 04/12 (11 itens numa sessão) |

**Pros e contras das três saídas:**

- **A) Implementação imediata** (só docs, risco zero): mover o plano datado
  para `docs/COMPRAS.md` (4 itens 🟡 "planejado 21/11 — confirmar") +
  transformar o nº 3 em **gatilho com procedimento exato** (compra chegou →
  `homebox_criar` no local *Energia* + tags → atualizar COMPRAS → fechar).
  ✅ regra 31 consistente, nada se perde se a sessão cair, próxima IA
  cadastra em 1 turno. ❌ plano pode estar desatualizado (marcar "confirmar");
  **não** pré-cadastrar no Homebox (violaria "só guarda o que o dono já tem"
  e poluiria 29 itens / R$ 8.148).
- **B) Adiar:** manter o gatilho natural como está. ✅ zero trabalho. ❌
  COMPRAS.md segue sem esses itens (brecha na regra 31) e o cabo de **dezeste
  mês** segue esquecido só numa linha do TODO.
- **C) Cancelar:** fechar o nº 3 como "rotina padrão já exercitada 04/12".
  ✅ tira um item da fila. ❌ perde o lembrete das datas — **só fecha junto
  com a A**, senão o plano sai de lugar nenhum canônico.

**Recomendação:** **A**, fechando o nº 3 como *"virou compra — regra 31"*.

**Registros:** `iniciar/session.json`
(`estudo_n3_inventario_fase_nicky_2026_12_24`), `iniciar/ATRIBUICOES.md`,
esta transcrição.

---

## §3 — nº 3 fechado: plano da Fase Nicky virou compra (102ª parte, 10h05)

**Pedido do dono:** escolheu **"A: implementar agora"** no estudo da §2.
Autor: **OpenCode (MiMo)**.

**Feito (só docs, sem bump, Homebox intocado):**
1. **`docs/COMPRAS.md` #6–9 (novo):** cabos 16 mm/fusível/terminais
   (**dez/26**), inversor 12 V→127 V 600 W (**jan/27**), painel 100 W DIY
   (**fev/27**) e materiais da casa 24 V (sem data) — todas 🟡 *planejado*,
   com nota de que **as datas foram planejadas em 21/11 e confirmar com o
   dono**; lembrete de que o cadastro no Homebox só acontece **quando a
   peça chegar**.
2. **`docs/PENDENCIAS.md`:** nº 3 removido das abertas (**10 → 9**), linha
   nova em "Fechadas recentemente" e nota *"→ VIRou COMPRA em 24/12"* no
   bloco de ordem.
3. **`docs/ANALISE_SISTEMA_TODO.md`:** checkbox do Inventário **fechado**
   com o **gatilho exato**: compra chegou → `homebox_criar` no local
   *Energia* (tags `energia`/`solar`) → atualizar COMPRAS com data/modelo/
   valor → fechar a linha; **sem pré-cadastrar peça inexistente**.
4. **`docs/CHANGELOG.md`:** [1.49.31] **102ª parte** (sem bump).

**Defeito corrigido no caminho (regra 25):** as linhas **19/20/21** do
`PENDENCIAS.md` estavam **órfãs** depois da tabela "Fechadas" (sem
cabeçalho — entraram assim em 20/12); movidas para a tabela "Abertas".
Conferido: **9 linhas em Abertas, 0 órfãs**.

**Validação:** `test_version_policy` + `test_historico_cobre_todos_os_releases`
+ `test_docs_de_versao_completos_e_irmaos` → **11 passed**. Homebox medido:
29 itens / R$ 8.148 **intacto**.

**Registros:** CHANGELOG 102ª, `iniciar/session.json`
(`n3_fase_nicky_virou_compra_2026_12_24`), `iniciar/ATRIBUICOES.md`,
esta transcrição, `txt.txt`, Telegram.

**Estado:** nº 3 **fechado**; fila segue no nº 7 (app — espera o dono
dizer o que falta) (regra 27).

---

## §4 — Estudo do nº 7 (App com todas as opções do site): A/B/C (10h35)

**Pedido do dono:** *"prossiga"* — próximo da fila. Autor: **OpenCode
(MiMo)**. Só estudo; nada alterado.

**Medido (site × app):** opções públicas do site (MENU do `od-nav.js`)
contra as 10 abas/telas do app. **Coberto:** Chat, Rádio, Verificar peça
(abas); Avatares, Histórico, ProtoMaps e os 5 `ecossistema-*` (Conteúdo via
webview); Baixar APK (atualizador); Marketplace e Curadoria (telas).
**Gap medido:** **(1) Loja** (`/site/loja.html`, pública, criada **16/12** —
depois da sua decisão de 07/12) — **0 ocorrências** de "loja" em `app/lib`;
**(2) âncoras da landing** (Marca, Produtos, Autenticidade, Sobre) não
abrem no app; **(3) mapa nativo MapLibre** — *"fica para o fim, se o dono
quiser"* (nota do próprio item).

**Contexto decisivo:** sua decisão **07/12** — *"deixe marcado (ficará
aberto de propósito); vou atualizar o site quando essas opções forem todas
resolvidas"*. Desde então o site mudou (Loja 16/12, menu A-Z 13/12,
ProtoMaps/radio-pro 16/12).

**A) Implementar agora** — Loja + landing pelo padrão **já usado**
(webview = página viva, **sem rework** quando o site mudar; sem duplicar
lógica no servidor). Custo: Dart + `flutter analyze/test` + APK `+2099` +
publicação. **B) Adiar** — esperar sua próxima atualização do site (zero
trabalho; Loja fica fora até você agir). **C) Cancelar** — contradiz sua
ordem de 07/12.

**Recomendação:** **A**, mantendo o item aberto para o resto.

**Registros:** `iniciar/session.json` (`estudo_n7_app_opcoes_site_2026_12_24`),
`iniciar/ATRIBUICOES.md`, esta transcrição.

---

## §5 — nº 7: Loja e início do site levados ao app (103ª parte, 11h20)

**Pedido do dono:** escolheu **"A: implementar agora"** no estudo da §4.
Autor: **OpenCode (MiMo)**.

**Feito:**
1. **`app/lib/screens/conteudo_screen.dart`** — nova seção **"Loja e
   início do site"**: **Loja — Peças Omega Drakon** (`loja.html`) e
   **Início do site** (`index.html`), pelo **padrão webview já usado** —
   página **viva** do site (mudar o site não reabre trabalho; sem duplicar
   lógica no servidor).
2. **Teste novo** em `conteudo_screen_test.dart`: tocar na Loja monta
   `{base}/site/loja.html`.
3. **Bump `1.49.31+2098` → `1.49.32+2099`:** `.env`,
   `core/capabilities.py`, `app/pubspec.yaml`, `server.py`
   (`_APP_VERSION_CODE`), `site/index.html` (badge + 118 lançamentos +
   versionCode), `site/releases.html` (118 contagens, **Era 10 = 33
   releases**, entrada 1.49.32), `site/historico.html` (118),
   `CHANGELOG` [1.49.32] 103ª e `README_VERSAO` (espelho).
4. **APK:** `build_apk.sh` → 2 APKs **1.49.32+2099** conferidos por
   `aapt` e publicados em `site/`.
5. **nº 7 segue ABERTO** (ordem de 07/12): TODO e `PENDENCIAS.md`
   atualizados com o que falta (mapa nativo MapLibre se você quiser +
   próximas páginas do site).

**Defeito corrigido na hora (regra 25):** a 1ª rodada da suíte falhou em
`test_changelog_secoes_em_ordem_cronologica` — a entrada 102ª `[1.49.31]`
havia ficado **acima** da nova `[1.49.32]`; seções reposicionadas (103ª no
topo).

**Provas:** `flutter analyze` limpo · `flutter test` **299 passed / 2
skipped / 0 failed** · **suíte Python completa: 6638 passed / 17 skipped /
0 falhas** · `aapt` dos 2 APKs conferindo.

**Registros:** CHANGELOG/README_VERSAO [1.49.32], TODO §9 (nota no nº 7),
`PENDENCIAS.md` (linha do nº 7; abertas segue 9), `iniciar/session.json`
(`n7_loja_e_inicio_no_app_2026_12_24`), `iniciar/ATRIBUICOES.md`, esta
transcrição, `txt.txt`, Telegram.

**Estado:** entregue; próximo da fila: **nº 8 (Jellyfin — espera você
definir as bibliotecas)** (regra 27).

---

## §6 — Medição: conversão de vídeos (Jellyfin) + explicação do mapa (10h00)

**Pedido do dono:** *"para instalar o jellyfin preciso saber se a transformação
dos videos foi concluida. quanto ao mapa me explique melhor"*. Autor:
**OpenCode (MiMo)**. Só medição; nada alterado.

**Conversão (`tools/migrar_temp.py --dry-run` + log + processo):**
- **Filmes: 100%** (481 prontos; fechado 11/12, conferido 14/12).
- **Temp resto** (Séries, Documentários, Shows, Clipes, Nicoly, Alex):
  **1126 feitos / 269 pendentes** (268 reencode = 56 GB + 1 remux) → **81%**.
- Processo (pid 2215640, 9 dias) **ok**: dormindo no descanso de 30 min
  (`hrtimer_nanosleep`), último `OK [reencode]` **09:41**. Ritmo: ~33 min/
  arquivo → **previsão de término ~30/12**.

**Mapa:** hoje = página `protomaps.html` (MapLibre GL JS, recorte Brasil
2,9 GB `.pmtiles`, offline) aberta na **webview** do app. **Nativa** = tela
Flutter com o motor MapLibre dentro do app: mais fluida e integrada, mas
exige dependência nova, código/testes/APK e gerenciar os tiles — duplica o
que a página já faz, por isso ficou *"para o fim, se o dono quiser"*.

**Registros:** `iniciar/session.json`
(`medicao_conversao_videos_e_mapa_2026_12_24`), `iniciar/ATRIBUICOES.md`,
esta transcrição.

---

## §7 — Estudo: juntar pedaços de vídeos + decisão do mapa (10h30)

**Pedido do dono:** *"os documentarios possuem filmes que vieram partidos em
pedaços, quero juntar esses pedaços em um unico arquivo, isso vai mudar algo
se instalar o jelly agora? Nao uso muito os mapas, mas ter um melhor e sempre
bom"*. Autor: **OpenCode (MiMo)**. Só estudo/medição.

**Medido:** **61 grupos / 251 pedaços / 20,5 GB** no Midia — Documentários
39 grupos (181 pedaços, 3,2 GB), Filmes 20 grupos, Nicoly 2. Todos mkv +
h264/aac uniformes → **`ffmpeg concat -c copy`** (sem reencode, perda zero,
minutos). **Achado:** *Area 51* **sem o pt2** (não existe na fonte). Espaço:
28,5 GB livres — as juntadas cabem (sobra ~8 GB); apagar pedaços verificados
libera tudo, **só com ordem dele**.

**Jellyfin:** **não muda nada** instalar agora — pedaços aparecem como itens
separados e depois da junção um refresh unifica; nada é reinstalado.

**Opções:** **A)** juntar **agora** antes do Jellyfin (biblioteca nasce
limpa) · **B)** Jellyfin primeiro, juntar em seguida · **C)** adiar.
**Recomendação: A.**

**Mapa (decisão dele):** confirma o **mapa nativo (MapLibre)**, **para o fim
da fila** (regra 27); nada muda agora.

**Registros:** `iniciar/session.json`
(`estudo_juntar_pedacos_e_mapa_2026_12_24`), `iniciar/ATRIBUICOES.md`,
esta transcrição.

---

## §8 — nº 8: Jellyfin instalado (`od-jellyfin` :8096) (104ª parte, 16h10)

**Pedido do dono:** *"apenas instale o jelly"* — após **B (Jellyfin
primeiro)** no estudo da §7 e a ordem *"não mexa com os arquivos ainda"*.
Autor: **OpenCode (MiMo)**.

**Feito:** serviço **`jellyfin`** (17) no `docker/tools-compose.yaml` —
imagem pinada **`jellyfin/jellyfin:12.4`** (12.4.0), binds `127.0.0.1` +
`192.168.0.205:8096`, volumes **`:ro`** `/media/midia` + `/media/temp`
(**nada escreve no disco dele**), config em `omegadrakon-tools/jellyfin`
(fora do HD Arquivos), `/dev/dri` (**VAAPI** Intel HD 530), `mem 2g`,
`restart: unless-stopped`.

**Prova:** boot **8,7 s** → `healthy`; **302 → `web/`** nos dois binds;
`card1`+`renderD128` no container; ffmpeg 8.1.3 com `h264_vaapi`; **177
testes** do compose **passed**.

**Achado:** `docker run … id` na imagem **sobe o próprio servidor** —
container órfão de 2h40 removido antes do `up` real.

**Não feito:** arquivos **intactos**; bibliotecas **não criadas** (bloqueio
do nº 8 = dele) e wizard inicial não rodado (dele, no navegador).

**Registros:** CHANGELOG [1.49.32] **104ª** (sem bump), TODO §9 (nota `[~]`),
`PENDENCIAS.md` (nº 8 segue aberto), `iniciar/session.json`
(`n8_jellyfin_instalado_2026_12_24`), `iniciar/ATRIBUICOES.md`, esta
transcrição, `txt.txt`, Telegram.

**Estado:** serviço no ar; **nº 8 segue aberto** (wizard + bibliotecas).
Próximo da fila: nº 9/13 (páginas — espera ordem dele) (regra 27).

---

## §9 — Estudo do nº 9/13 ("uma página por vez"): A/B/C (16h40)

**Pedido do dono:** *"ok.prossiga"* — próximo da fila. Autor: **OpenCode
(MiMo)**. Só estudo/medição.

**Medido:** o **plano original foi entregue por inteiro** (home, menu +
A-Z, historico, avatares com ajustes confirmados, loja, marketplace,
ProtoMaps, Rádio pública, Verificar peça, Chat, Legado, as 5
`ecossistema-*` e radio-pro — **fase 5 completa em 18/12**); **0 órfãs**;
suíte **verde hoje (6638 passed)**. Peso atual: 15 páginas / 9451
palavras — só `releases` (2054, arquivo), `avatares` (1524, *"mantem o
atual"*), `index` (1426, prévia aprovada) e `historico` (1194, entregue)
passam de 1000; **o resto < 400**. Não sobrou candidata pesada.

**A) Fechar nº 9 e nº 13** (condição real; reabre com medição nova se ele
ainda achar confuso) · **B) Mantê-los abertos** esperando ele apontar a
próxima · **C) Atacar as pesadas** — ❌ contra ordens dele (index aprovado,
avatares *"mantem"*, releases = arquivo).

**Recomendação: A.**

**Registros:** `iniciar/session.json`
(`estudo_n9_13_proxima_pagina_2026_12_24`), `iniciar/ATRIBUICOES.md`,
esta transcrição.

---

## §10 — Decisão B nos nº 9/13 + ordem do dono: falta a parte administrativa (17h15)

**Decisão do dono:** **B — esperar ele apontar** (itens 9 e 13 **mantidos
abertos**, fluxo original; nota gravada nas linhas do `PENDENCIAS.md`).

**Apontação dele (a ordem que o fluxo esperava):** *"a parte comum ja foi
feita, falta a parte adminstrativa"* → medição do `site_admin/`:

| Página | Palavras | `style=` | Sistema visual |
|---|---|---|---|
| `marketplace.html` | 84 | **57** | ✅ od.css |
| `radio-curadoria.html` | 207 (1062 lin) | **35** | ✅ od.css |
| `legado.html` | 660 | 0 | ✅ (39ª) |
| `google_apis.html` / `google_auth.html` (10/10) | 135 / 261 | 1 / 1 | ❌ sem od.css |

**92 `style=` inline** somam as duas páginas de conteúdo; as duas `google_*`
são funcionais (OAuth, `/admin/google/*`) e nunca ganharam o frame.

**A) Implementar agora** (converter para classes no `od.css` + frame mínimo
nas `google_*` + guarda `test_paginas_admin_sem_style_inline` + suíte; sem
bump) · **B) Adiar** · **C) Cancelar** (❌ contra a frase dele).

**Recomendação: A.**

**Registros:** `iniciar/session.json`
(`estudo_parte_administrativa_2026_12_24` +
`decisao_n9_13_mantem_abertos_2026_12_24`), `iniciar/ATRIBUICOES.md`,
esta transcrição.

---

## §11 — nº 9/13: parte ADMINISTRATIVA entregue (105ª parte, 17h45)

**Pedido do dono:** *"a parte comum ja foi feita, falta a parte
adminstrativa"* → pergunta respondida com **A (implementar agora)**.
Autor: **OpenCode (MiMo)**.

**Feito:** `marketplace.html` (**57 `style=`**) e `radio-curadoria.html`
(**35 `style=` + ~47 `.style.` do JS**) → classes no `od.css` (blocos
**`.mp-*`** e **`.cr-*`**, reaproveitando `.od-bloco`/`.od-nota`/
`.od-status-menor`/`.od-busca-linha`/`.od-campo`); JS com **0 `.style.`**
(display por `hidden`, toast por classe); `google_*` com `.logo` no
estilo local. `od.css` ganhou **`[hidden] { display: none !important }`**
(o `.btn{display:inline-block}` autor vencia a UA — `#qtBulk` oculto
ficaria visível) e `.marketplace button.mp-btn-mini` (peso 0,2,1 para o
padding 6/12 não perder).

**Prova:** guarda nova **`test_paginas_admin_sem_style_inline`**; **suíte
6639 passed / 17 skipped / 0 failed** (300,69 s); Chrome com login (CDP,
sessão emitida e apagada): **0 `style=`** no DOM, card da curadoria
`display:block`, `#qtBulk`/`#qtPlayer` `hidden`, listas/chips/pills
corretos; marketplace *"0 plugin(s) no catálogo"* (vazio real) com o
estado vazio via `hidden`.

**Achados:** receita CDP antiga usava `users` → cadastro virou
`pessoas`; marketplace exige Bearer do `localStorage.od_session_token`;
`.row` não existe no `od.css` (filtro sempre empilhou — preservado).

**Registros:** CHANGELOG [1.49.32] **105ª** (sem bump), TODO (nota 105ª),
`PENDENCIAS.md` (linhas 9 e 13), `iniciar/session.json`
(`entrega_parte_administrativa_2026_12_24`), `iniciar/ATRIBUICOES.md`,
esta transcrição, `txt.txt`, Telegram.

**Estado:** entrega fechada; **nº 9/13 seguem abertos** (decisão **B** —
ele aponta a próxima). Restart nenhum (estáticos).

## §12 — Ordem do dono: menu adm do painel (ordem + cores) e opção A (18h10)

**Pedido do dono (logo após a 105ª):** redesenhar/reordenar o **menu adm**
do painel com as cores do sistema — primeira ordem: *"Rádio primeiro, Site
segundo, o resto em A-Z"*. Autor: **OpenCode (MiMo)**.

**Medição:** o menu nasce em **três levas** no `site/admin.js` —
`lateralMontar` (base: Painel, Chat, Site; sempre),
`lateralAdmin` (Homebox, Curadoria, Legado, Marketplace, Admin; só com o
papel) e `lateralFerramentas` (Caderno, CyberChef, Caixa, Cofre, Rádio;
só com o papel) — a ordem final era a da **ordem de montagem**, com as
ferramentas sempre no fim. Estilo único `--texto` + hover azul. **Nenhuma
trava de ordem** (os testes só cobiam href) → reordenar é seguro com
guarda nova. As 3 páginas do painel **não carregam `od.css`**: o CSS é o
espelho `_FORMATO_ORION_CSS` no `server.py`.

**Mapeamento de cores proposto (A/B/C):** Rádio=Laranja, Site=Azul,
Admin=Vermelho, Caderno=Branco, Caixa=Ciano, Chat=Azul, Cofre=Verde,
Curadoria=Roxo, CyberChef=Roxo, Homebox=Ciano, Legado=Âmbar,
Marketplace=Laranja, Painel=Verde; **Magenta excluída** (semântica =
destrutiva, `conhecimento/cores_sistema.md` — nenhum item qualifica).

**Decisão do dono: opção A — "Rótulo colorido"** (rótulo de cada item na
cor da sua paleta + hover com fundo `-soft` da mesma cor).

**Estado:** medição fechada, opção A escolhida — implementação no turno
seguinte (25/12).
