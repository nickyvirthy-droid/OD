# Conversa Omega Drakon — 12/12/2026

> Sessão de continuação (regra 3).
> Autor: **OpenCode (MiMo)** — MiMo-V2.6-Flash Free.

## 1. "o que falta agora" — lista viva entregue (13:3x)

Pedido do dono: **"o que falta agora"**. Lida a lista canônica
`docs/PENDENCIAS.md` (regra 32) e o backlog do TODO — resposta no chat:

| # | Pendência | Quem decide |
|---|---|---|
| 3 | Inventário no Homebox (Fase Nicky) | dono cadastra quando a compra chegar |
| 7 | App com todas as opções do site | dono diz o que falta (comparação no chat) |
| 8 | Jellyfin — bibliotecas | dono define |
| 1 | Comunicação: segundo nó + PWA | fim da fila (ordem dele 10/12) |
| 5 | WhatsApp/Meta | fim da fila — senha do Facebook |

Fora da lista: **fases 4 e 5 do site** (só com ordem — regra 26), backlog
(estacionar mais serviços, PWA offline, canal "sem internet" no APK) e a
rotação das 3 chaves já no cofre (passo dele).

## 2. "faça o 4, consertar legado" — fase 4 executada

Pedido do dono: **"faça o 4, consetar legado"** — ordem explícita para a
**fase 4** da reorganização do site.

### Defeitos do `legado.html` (medidos na comparação de 11/12)

1. **Fonte `Inter` usada no `body` mas nunca importada** — caía no system
   font de quem não tem a fonte.
2. **Link morto** `/site/legado_consolidado.md` — nasceu morto no commit
   `a622a90` (o link entrou no HTML; o arquivo, nunca — medido: era o
   **único** link interno morto do site inteiro).
3. **Botão ↑ morto** — `display:none` inline que vencia a classe
   `.visivel` que o `od-nav.js` aplica ao rolar; o círculo nunca aparecia.
4. **Única página sem menu** — sem o contêiner `navPanel` (fase 1) e com
   rodapé/cabeçalho próprios (fase 3).

### Defeito extra achado no caminho (regra 25)

A paleta do legado tinha **UMA porta de tema** (só o `@media` do
aparelho). Com o botão de tema que o `od-nav.js` injeta: escolha
**clara** em aparelho escuro → `:root[data-theme="light"]` do od.css
pintava o fundo claro mas `--text` (var própria da página, sem porta)
continuava claro → **texto invisível**; escolha **escura** em aparelho
claro → o `@media` da página seguia vencendo → fundo claro com tema
escolhido. Corrigido: `--text` → `--texto` (o od.css já o tema nas
três portas) e os extras `--ok`/`--err` nas duas portas claras
(`:root:not([data-theme="dark"])` + `:root[data-theme="light"]`, os
mesmos seletores do od.css).

### O que foi feito

- **`site/legado.html` reescrito** (conteúdo intacto): nav + contêiner
  vazio do menu canônico (byte a byte do `NAV` do gerador), rodapé
  canônico byte a byte (`RODAPE`), `<main class="wrap">` com
  `main.wrap { padding: 130px 24px 70px }` (mesma trava das páginas
  verificação/loja), `Inter` importada do Google Fonts, ↑ canônico do
  od.css (sem `display:none`), `<title>` já no padrão, `meta
  description` nova. Saíram: cabeçalho próprio, rodapé próprio, reset
  `*` duplicado, regra `footer` morta e `.badge.warn` (usava
  `var(--warn)`, que não existe em lugar nenhum — classe sem uso).
- **`site/legado_consolidado.md` criado** = cópia byte a byte de
  `docs/LEGADO_CONSOLIDADO.md` (docs é a fonte; a cópia em site/ existe
  só para o link do rodapé/conteúdo servir — conferida por `cmp`).
- **Testes (`tests/test_api.py`):**
  - `test_menu_unico_gerado_e_icones_cobrem_tudo` — o `continue` do
    legado virou exigência: **todas** as 15 páginas têm contêiner vazio;
  - `test_rodape_identico_em_todas_as_paginas` — exceção do legado
    **removida** (agora é o mesmo bloco byte a byte);
  - nova classe **`TestLegadoFase4`** (4 travas: Inter importada,
    markdown vivo + cópia fiel, ↑ canônico sem `display:none`, portas de
    tema);
  - novo **`test_links_internos_vivos`** em `TestSiteUnificado` (varre
    href/src `/site/*` de todas as páginas — o defeito nasce morto de
    novo e a trava cai).

### Provas

- `test_api.py`: **233 passed** (16 na rodada focada da fase 4).
- **Ao vivo (`:8000`, lê o repo direto):** `/site/legado.html` → **200**
  com os 4 marcadores (contêiner vazio, rodapé canônico, `family=Inter`,
  link do markdown) e **1** `toTop`; `/site/legado_consolidado.md` →
  **200 `text/markdown`** com o conteúdo certo.
- Gate completo: ver CHANGELOG 15ª parte.

### Registro

CHANGELOG 15ª parte (sem bump), TODO backlog (fase 4 `[x]`; resta só a
fase 5 opcional), ATRIBUICOES, session.json, esta transcrição, Telegram.

## 3. "ainda acho o site confuso" — modo página a página + home enxaguada (13h4x–14h)

Pedido do dono: **"ainda acho o site confuso, com muitas informações por
página"**. Medição das 15 páginas (palavras/títulos): `historico` **2726**,
`index` **1682 com 44 títulos**, `avatares` **1647** = **64% de todo o
texto do site**; as outras 12 entre 85 e 356.

Perguntado o que incomoda, ele marcou: **"muitos blocos e seções"** +
**"tudo junto (páginas internas)"** — e escolheu o fluxo: **"vou analisar
uma página por vez"**.

### Como ele vê (correção minha)

Disse: *"você sabe que não enxergo como você. pra mim a primeira coisa que
aparece é um menu lateral esquerdo, uma barra fixa superior e a primeira
página que acredito ser a index"* → medido: em tela ≥1024px o site tem
**lateral fixa de 236px com ~20 itens** (formato Órion dele, injetada pelo
od-nav.js) + **barra superior de 62px** (marca + tema) + **index**. Duas
coisas que eu não tinha visto assim: são **dois menus visíveis ao mesmo
tempo** e a home é a primeira tela dele.

### Index — prévia aprovada antes de publicar

Pedido: *"me mostra antes como fica, não é para perder nenhuma informação,
ela só precisa ser melhor classificada e retirar as duplicidades"*.

- **Prévia** `site/preview-index.html` publicada em `:8000`, com o
  `index.html` original intacto; ele **aprovou** no menu de opções.
- **Classificação:** 4 rótulos de grupo — `01 · A Marca`, `02 · O Sistema`
  (ecossistema, plataforma, produtos), `03 · A Prova` (autenticidade,
  histórico), `04 · Pessoas & App` (plêiade, download). **A ordem das 9
  seções já era a certa — faltava o rótulo.** Os 9 `id` permanecem, então
  os 18 itens do menu canônico seguem válidos.
- **Duplicidades retiradas, frase a frase** (cada saída com destino
  medido): 5 cards de `#sistemas` → `ecossistema-systems.html` (100%);
  7 frases das fichas da Plêiade → `avatares.html` (nome, cargo e frase
  dos 7); card grande do App em `#produtos` → `#download` (mesmos fatos);
  frase de `#sobre` → card 01 de `#marca` (idêntica palavra por palavra).
- **Rostos:** as 7 fichas viraram retrato + nome + cargo clicáveis
  (`.pleiade-rosto`, 4×2, 8ª célula "Fichas completas →").
- **Ficou o único:** intro da plataforma, `132 Actions` (guarda de número
  único), Auto-Reparo, Control Bridge, stack, note da Plêiade.

### Provas

- Prévia aprovada **antes** da publicação; `index.html` escrito só depois.
- `test_api.py`: **233 passed** com a home nova (rodapé/menu/versão/
  toTop/links vivos — travas da fase 4 cobrindo a home).
- Ao vivo: `/site/index.html` **200** com os 4 rótulos e 8 rostos;
  prévia removida (**404** conferido).
- Gate completo: ver CHANGELOG 16ª parte.
- **Correção:** a fase 4 estava registrada mas **não commitada** — o
  commit saiu nesta rodada (`04e8d93`), junto com o push.

### Registro

CHANGELOG 16ª parte (sem bump), TODO (modo página a página + home
fechada), ATRIBUICOES, session.json, esta transcrição, Telegram.

## 4. Menu lateral: âncoras da home na ordem, outras páginas abaixo (14h4x)

Pedido: *"o menu lateral quero uma organização melhor. os links da pagina
principal devem ficar na ordem. exemplo: site#marca,
site#ecossistema....autenticidade e historico... loja e markeplace são
outra pagina, vão para baixo."*

### Como estava (medido)

O MENU canônico (`site/od-nav.js` — fonte única do painel ⋮ **e** da
barra lateral) tinha **17 itens em fila única, sem rótulo nenhum**, com
as âncoras da home **intercaladas** com outras páginas:

`Marca → Ecossistema → Sistemas → Produtos → Autenticidade → **Loja →
Marketplace** → Histórico → ProtoMaps → Rádio → Verificar peça → Legado →
**Plêiade** → Avatares → **Sobre** → Chat → Baixar APK`

### Como ficou

- **Dois grupos com rótulo**, mesmos 17 itens (nenhum entrou, nenhum
  saiu): **`Página principal`** (âncoras na ordem das `<section>` do
  `index.html`: marca, ecossistema, sistemas, produtos, autenticidade,
  histórico, plêiade, sobre) e **`Outras páginas`** (loja, marketplace,
  protomaps, rádio, verificação, legado, avatares, chat). CTA "Baixar
  APK" segue por último.
- Os rótulos aparecem **nos dois menus** (painel ⋮ e barra lateral,
  clonados junto dos links) e **somem na barra recolhida** (mesmo
  contrato do `.od-rot`).
- Arquivos: `site/od-nav.js` (array `MENU` com `grupo` + reordenação;
  `menuMontar()` cria o `span.grupo`; `lateralMontar()` percorre os
  filhos do wrap para clonar rótulo e link juntos) e `site/od.css`
  (`.od-lateral-links .grupo`, recolhida, `.nav-panel .grupo:first-child`).

### Provas

- `tests/test_api.py` **237 passed** (+1 novo
  `test_menu_ordenado_pagina_principal_depois_outras` — a ordem é lida do
  `index.html`, não decorada; +2 ampliados, incluindo o harness do node
  que agora devolve `rotulos_menu`/`rotulos_barra`).
- Gate completo: **6548 passed / 17 skipped / 0 failed (266,92 s)**.
- Ao vivo (`:8000`): `od-nav.js` **200** com os 2 grupos, `od.css` **200**
  com as 3 regras novas.

### Registro

CHANGELOG 17ª parte (sem bump), ATRIBUICOES, session.json, esta
transcrição, Telegram.

## 5. Menu lateral: rótulos tirados, ordem mantida (15h)

Pedido: *"perfeito. agora vamos resolver as coisas uma por vez, como
sempre faço, menu lateral, o texto pagina principal e outras paginas esta
pra mais, não precisa."*

- **Saiu:** os rótulos `Página principal` e `Outras páginas` — do menu
  lateral, do painel ⋮ e do CSS deles.
- **Ficou:** a ordem inteira da 17ª parte (17 itens; âncoras da home
  primeiro, na ordem das seções do `index.html`; outras páginas abaixo;
  CTA por último).
- **Arquivos:** `site/od-nav.js` (campo `grupo` + `span.grupo` fora;
  `lateralMontar()` volta a clonar só os links; comentário do MENU
  reescrito) · `site/od.css` (**volta byte a byte** ao estado anterior à
  17ª parte). `.nav-panel .grupo` é anterior e de outra superfície — não
  mexido. O `.sec-grupo` dos 4 grupos da **home** continua: o pedido foi
  do menu.

### Provas

- `tests/test_api.py` **237 passed** — 3 travas **invertidas** para o
  "não pode existir": `grupo` ausente do array · `grupo:`/`span.grupo`/
  `.od-lateral-links .grupo` fora do JS e do CSS · harness do node com
  `rotulos_menu`/`rotulos_barra` **`[]`** (DOM real dos dois menus).
- Gate completo: **6548 passed / 17 skipped / 0 failed (278,14 s)**.
- Ao vivo (`:8000`): `od-nav.js` **200** sem `grupo:`; `od.css` **200**
  sem a regra da barra.

### Registro

CHANGELOG 18ª parte (sem bump), ATRIBUICOES, session.json, esta
transcrição, Telegram.
