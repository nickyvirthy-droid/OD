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
