# Conversa com o Omega Drakon — 27/12/2026

> Registro da sessão (regras 3/4/23 de `iniciar/RULES.md`).

## §1 — Retomada "leia iniciar": estado verde e backup diário conferido (Freebuff/Buffy, 09h)

**Pedido:** o dono escreveu *"leia iniciar"* (regra 3). Sem pedido de mudança.

**Estado medido:**

- Versão **1.49.32**; **HEAD == `origin/master` == `1159ddd`**, árvore **limpa**
  (o último commit é o fechamento de 26/12).
- `od-core`, `od-llm`, `od-migracao-temp` e `od-vigia-do-pi` **active**;
  **0 units failed**.
- `/health` com `X-API-Key` → **200, `ok:true`, `status:up`**.
- Discos: principal **60%** (90G livres), **Arquivos 47%** (463G livres);
  a HD de mídia está montada em `/home/alex/Midia`.
- `/home/alex/analise` **vazia** (regra 22).
- `docs/PENDENCIAS.md`: **9 abertas**.
- `txt.txt` sem pedido novo (última linha = backups de 26/12 22h20).

**Próximo passo do checkpoint anterior — CONFIRMADO:** o primeiro backup
diário depois do redirecionamento gravou na HD Arquivos:
`/home/alex/Arquivos/backups/auto/od-2026-12-27_0304.tar.gz`
(**157 MB, 03:04 de 27/12**). A lista do tar abre (`tar tzf` →
`.env`, `data/...`). `auto-capturas/` segue vazio até o semanal de domingo
04:00 (próximo 03/01).

**Nada alterado** em código: só leitura, medição e registro.

**Registro:** `iniciar/session.json` (`retomada_2026_12_27`),
`iniciar/ATRIBUICOES.md`, esta transcrição.

## §2 — Reboot 03h26, off-site de 4 partes e dedupe do backup diário restaurado (Freebuff/Buffy, 03h50)

**Pedidos do dono:** *"acabei de receber uma mensagem de off-site divergente"*
e *"backup diario esta seguindo a regra de só gravar se houver alterações?"*.

**Medido:**
- Reboot 03:26 (kernel 6.8.0-155 → 163, auto-update); `od-core` PID 1172
  às 03:27:30, tudo ativo, `/health` 200/ok/up.
- Off-site: `od-2026-12-27_0304.tar.gz` enviado uma vez às 03:28:21 em
  **4 partes** (catch-up do loop); sha do estado == sha do arquivo.
- Dumps 26/12 × 27/12: **idênticos** exceto o token aleatório
  `\restrict`/`\unrestrict` do pg_dump 16.10+ → o dedupe "diário só se
  mudou" nunca disparava; o tar crescia ~19 MB/dia (80 → 157 MB).

**Corrigido (regra 25):** `_SemRestrict` em `runtime/pg_dump_diario.py`
+ 3 testes em `tests/test_pg_dump_diario.py`. 99 passed; prova real sha256
`bb70c419e7850d46` em 2 execuções seguidas.

**Trabalho parcial de origem desconhecida na árvore:** `site/admin.js`
(menu adm em nova aba), `tests/test_api.py` (guarda) e reformat de
`iniciar/session.json` — não revertido nem commitado; registrado em
`iniciar/ATRIBUICOES.md`.

## §3 — Correção: links internos do menu voltam à mesma aba; avaliar um por vez (Freebuff/Buffy, 04h05)

**Pedido do dono:** *"você cometeu alguns erros no link. site, admim,
painel, chat, curadoria, legado e marketplace não são externos. melhor
avaliar um por vez"*.

**Feito:** revertido ao HEAD `547f485` o trabalho da 108ª (não commitado)
que punha `target="_blank"` + `rel="noopener"` nos 13 links do menu do
painel — `site/admin.js` e `tests/test_api.py` voltaram ao estado anterior
(mesma aba). Os 7 links internos apontados pelo dono (Site, Admin, Painel,
Chat, Curadoria, Legado, Marketplace) abrem na mesma aba como antes.

**Decisão registrada:** link do menu só abre em outra aba depois de
**avaliado um por vez** pelo dono. Os outros 6 (Homebox, Caderno, Caixa,
Cofre, CyberChef, Rádio) ficam como estavam (mesma aba) até a ordem dele.

**Prova:** `tests/test_api.py -k "menu or Menu"` = **27 passed**;
`git status` limpo. Sem bump, sem restart (estáticos; a mudança errada
nunca foi commitada).

**Registro:** `docs/CHANGELOG.md` (109ª), `iniciar/session.json`
(`reversao_menu_links_aba_2026_12_27`), `iniciar/ATRIBUICOES.md`,
esta transcrição, `txt.txt`, Telegram.

## §4 — Só o link Rádio abre em outra aba (Freebuff/Buffy, 04h15)

**Decisão do dono (avaliado um por vez):** *"Sim, Rádio em outra aba"*.

**Feito:** `site/admin.js` (`lateralFerramentas`) — só o item **Rádio** (o
único link do menu que aponta para outro host,
`nicky-server.tail1b1f51.ts.net:8446`, na tailnet) recebe
`target="_blank"` + `rel="noopener"`; os outros 12 links seguem na mesma
aba. Guarda em `tests/test_api.py` (`test_menu_adm_ordem_e_cores_sem_style_inline`):
1 só `target="_blank"`/`rel="noopener"` no trecho do menu e a condição
`fs[i].rot === "Rádio"`.

**Achado no caminho:** a 1ª tentativa usou um campo `novaAba: true` no
item e quebrou `test_icone_do_painel_igual_ao_do_site` (o regex do teste
exige `ico: "..." }` fechando o objeto) — corrigido com a condição por `rot`.

**Prova:** `tests/test_api.py -k "menu or Menu"` = **27 passed**;
`node --check site/admin.js` ok. Sem bump, sem restart (estático).

**Registro:** `docs/CHANGELOG.md` (110ª), `iniciar/session.json`
(`menu_radio_nova_aba_2026_12_27`), `iniciar/ATRIBUICOES.md`, esta
transcrição, `txt.txt`, Telegram.

## §5 — Homebox também em outra aba; mapa `NOVA_ABA` (Freebuff/Buffy, 04h25)

**Decisão do dono (avaliado um por vez):** *"Sim, Homebox em outra aba"*.

**Feito:** `site/admin.js` — mapa **`NOVA_ABA = { "Homebox": true, "Rádio": true }`**
+ helper `abrirEmOutraAba(a, rot)`, chamado nas duas levas (`lateralAdmin` e
`lateralFerramentas`). Só Homebox e Rádio abrem em outra aba; os outros 11
links seguem na mesma aba. Guarda em `tests/test_api.py`: 1 só
`target="_blank"`/`rel="noopener"` no trecho do menu e o mapa `NOVA_ABA` exato.

**Prova:** `tests/test_api.py -k "menu or Menu"` = **27 passed**;
`node --check site/admin.js` ok. Sem bump, sem restart (estático).

**Registro:** `docs/CHANGELOG.md` (111ª), `iniciar/session.json`
(`menu_homebox_nova_aba_2026_12_27`), `iniciar/ATRIBUICOES.md`, esta
transcrição, `txt.txt`, Telegram.

## §6 — Caderno também em outra aba (Freebuff/Buffy, 04h35)

**Decisão do dono (avaliado um por vez):** *"Sim, Caderno em outra aba"*.

**Feito:** `site/admin.js` — `NOVA_ABA = { "Caderno": true, "Homebox": true,
"Rádio": true }`. Só esses 3 links do menu abrem em outra aba; os outros 10
seguem na mesma aba. Guarda em `tests/test_api.py` (mapa `NOVA_ABA` exato).

**Prova:** `tests/test_api.py -k "menu or Menu"` = **27 passed**;
`node --check site/admin.js` ok. Sem bump, sem restart (estático).

**Registro:** `docs/CHANGELOG.md` (112ª), `iniciar/session.json`
(`menu_caderno_nova_aba_2026_12_27`), `iniciar/ATRIBUICOES.md`, esta
transcrição, `txt.txt`, Telegram.

## §7 — Caixa também em outra aba (Freebuff/Buffy, 04h45)

**Decisão do dono (avaliado um por vez):** *"Sim, Caixa em outra aba"*.

**Feito:** `site/admin.js` — `NOVA_ABA = { "Caderno": true, "Caixa": true,
"Homebox": true, "Rádio": true }`. Só esses 4 links do menu abrem em outra
aba; os outros 9 seguem na mesma aba. Guarda em `tests/test_api.py` (mapa
`NOVA_ABA` exato).

**Prova:** `tests/test_api.py -k "menu or Menu"` = **27 passed**;
`node --check site/admin.js` ok. Sem bump, sem restart (estático).

**Registro:** `docs/CHANGELOG.md` (113ª), `iniciar/session.json`
(`menu_caixa_nova_aba_2026_12_27`), `iniciar/ATRIBUICOES.md`, esta
transcrição, `txt.txt`, Telegram.

## §8 — Cofre também em outra aba (Freebuff/Buffy, 04h50)

**Decisão do dono (avaliado um por vez):** *"Sim, Cofre em outra aba"*.

**Feito:** `site/admin.js` — `NOVA_ABA = { "Caderno": true, "Caixa": true,
"Cofre": true, "Homebox": true, "Rádio": true }`. Só esses 5 links do menu
abrem em outra aba; os outros 8 seguem na mesma aba. Guarda em
`tests/test_api.py` (mapa `NOVA_ABA` exato).

**Prova:** `tests/test_api.py -k "menu or Menu"` = **27 passed**;
`node --check site/admin.js` ok. Sem bump, sem restart (estático).

**Registro:** `docs/CHANGELOG.md` (114ª), `iniciar/session.json`
(`menu_cofre_nova_aba_2026_12_27`), `iniciar/ATRIBUICOES.md`, esta
transcrição, `txt.txt`, Telegram.

## §9 — CyberChef também em outra aba; avaliação dos 13 links concluída (Freebuff/Buffy, 04h55)

**Decisão do dono (avaliado um por vez):** *"Sim, CyberChef em outra aba"*.

**Feito:** `site/admin.js` — `NOVA_ABA = { "Caderno": true, "Caixa": true,
"Cofre": true, "CyberChef": true, "Homebox": true, "Rádio": true }`.

**Resultado final (13 links do menu do painel):**
- **outra aba (6):** Caderno, Caixa, Cofre, CyberChef, Homebox, Rádio.
- **mesma aba (7):** Site, Admin, Painel, Chat, Curadoria, Legado, Marketplace.

**Prova:** `tests/test_api.py -k "menu or Menu"` = **27 passed**;
`node --check site/admin.js` ok. Sem bump, sem restart (estático).

**Registro:** `docs/CHANGELOG.md` (115ª), `iniciar/session.json`
(`menu_cyberchef_nova_aba_2026_12_27`), `iniciar/ATRIBUICOES.md`, esta
transcrição, `txt.txt`, Telegram. Avaliação encerrada.

## §10 — Página Curadoria usa o mesmo menu do painel (Freebuff/Buffy, 04h41)

**Pedido do dono:** *"pagina curadoria. o menu deve ser o adm, esta trocando
pelo padrão"* + *"não é para criar um novo menu, é paa usar o mesmo do
painel"*.

**Causa medida:** `site_admin/radio-curadoria.html` carregava
`/site/od-nav.js` e tinha `nav-toggle`/`navPanel` — o menu ⋮ padrão do site
(Marca, Ecossistema, ..., Loja, ProtoMaps, Rádio Nicky, Verificar peça). O
menu adm é o do PAINEL, montado por `site/admin.js`.

**Feito:** a página passou a carregar o **mesmo `site/admin.js` do painel**
(nenhum menu novo); `nav-toggle`, `navPanel` e o od-nav.js saíram; a `<nav>`
do topo ficou só com a marca; o botão "voltar ao topo" ganhou o handler na
própria página, com a classe `.visivel` do od.css.

**Guarda:** `tests/test_radio_curadoria.py::test_pagina_tem_a_curadoria`
exige `src="/site/admin.js"` e proíbe `od-nav.js` e `id="navPanel"`.

**Prova:** `tests/test_radio_curadoria.py` + `tests/test_api.py`
(menu/admin/css/offline) = **81 passed**. Sem bump, sem restart (estático).

**Não feito:** as outras páginas admin (marketplace, legado, google_*)
seguem com od-nav.js até ordem do dono.

**Registro:** `docs/CHANGELOG.md` (116ª), `iniciar/session.json`
(`curadoria_menu_do_painel_2026_12_27`), `iniciar/ATRIBUICOES.md`, esta
transcrição, `txt.txt`, Telegram.

## §11 — Marketplace e Legado usam o mesmo menu do painel (Freebuff/Buffy, 05h25)

**Pedido do dono:** *"quais duas paginas do google, onde estão que não vejo
[…]. mas sil pode trocar a mo Marketplace e legado"*.

**Páginas do Google (resposta):** `site_admin/google_apis.html` e
`site_admin/google_auth.html`, em `/admin/google/apis` e `/admin/google/auth`
— os links ficam no /admin ("⚙️ Habilitar as 3 APIs" e "🔑 Autorizar o
Google"). São páginas internas; por isso não aparecem no site.

**Feito:** `site_admin/marketplace.html` e `site_admin/legado.html` passaram
a carregar o **mesmo `site/admin.js` do painel** (como a Curadoria);
`nav-toggle`, `navPanel` e o od-nav.js saíram; a `<nav>` do topo ficou só
com a marca; o botão "voltar ao topo" ganhou handler na página (classe
`.visivel`); no Marketplace o chip de versão (`odSiteVer`) lê `/app/version`.

**Guarda:** testes do legado e do marketplace no `tests/test_api.py` exigem
`src="/site/admin.js"` e proíbem `od-nav.js` e `id="navPanel"`.

**Prova:** `tests/test_api.py -k "legado or marketplace or Legado or
Marketplace or menu or Menu"` = **41 passed**; `node --check` do JS inline do
legado ok. Sem bump, sem restart (estático).

## §12 — "rate_limited" + painel pedindo senha: causa e correção (Freebuff/Buffy, 05h25)

**Queixa do dono:** *"está difícil trabalhar com a mensagem de rate_limited e
o admin pedindo senha direto"*.

**Causa medida (sandbox com `rate_limit_max=30`):**
- o `/admin` gasta ~8-10 requests contados por abertura (/auth/me, /health,
  /supervision, /dashboard/stats, /actions ×2, /api/radio/cantores,
  /api/radio/musicas, /api/nomad/estado, /registry/collections);
- 3 aberturas em 60 s estouravam o limite. O 429 vinha no `/auth/me` e o
  `whoAmI()` do /admin e do /dashboard tratava `!resp.ok` como falta de
  login → `location.href = "/chat"` (tela de senha);
- o `POST /auth/login` também é contado: com o bucket cheio respondia 429
  `rate_limited`, que o chat mostrava cru.

**Corrigido:**
1. `GET /auth/me` isento do rate limit HTTP (verificação de sessão de toda
   página; sem token é 401, não é força bruta).
2. `whoAmI()` do /admin e do /dashboard só redireciona ao /chat em 401/403;
   em 429/5xx avisa e tenta de novo.
3. rate limit HTTP default **30 → 120/min** por IP; `DEFAULT_RATE_LIMIT_MAX`
   do chat **10 → 30/min** por usuário.
4. o chat traduz o código `rate_limited` para "Muitas mensagens em pouco
   tempo. Aguarde um instante." (login e bolha) e não repete pelo REST uma
   mensagem já barrada pelo limiter.

**Prova:** `tests/test_api.py` (RateLimit/chat/admin/legado/marketplace/menu/
dashboard) = **78 passed**; `test_radio_curadoria` +
`test_orchestrator` + `test_websocket[rate]` + `test_orchestrator_graph_integration[rate]`
= verde; `test_orchestrator.py` inteiro = **77 passed** (o `test_dump`
esperava o default antigo 10 e foi atualizado para 30); `node --check` nos 3
blocos de JS ok.

**Registro:** `docs/CHANGELOG.md` (117ª e 118ª), `iniciar/session.json`
(`marketplace_legado_menu_e_rate_limit_2026_12_27`), `iniciar/ATRIBUICOES.md`,
esta transcrição, `txt.txt`, Telegram.

## §13 — Restart do od-core pós-correção do rate limit (Freebuff/Buffy, 05h31)

**Autor:** Freebuff (Buffy). Validação verde: `test_api.py` +
`test_radio_curadoria.py` + `test_orchestrator.py` = **387 passed**;
HEAD == origin/master == `3d769d8`.

**Deploy (regra 7.3):** `systemctl --user restart od-core` — PID **1172 →
140360**, `NRestarts=0`, active/running; `/health` (X-API-Key) **200,
ok=true, status=up, 37 checks**; `/app/version` **1.49.32/2099**; journal
desde o restart **0** `[ERROR]`/Traceback.

**Prova viva:** 150 `GET /auth/me` → **150×401, zero 429**; `/admin` servindo
o `whoAmI` novo (só 401/403 redireciona) e `/chat` com `textoErro`.

**Registro:** `iniciar/session.json` (campo `deploy`),
`iniciar/ATRIBUICOES.md`, esta transcrição, `txt.txt`, Telegram.

## §14 — Marca da barra lateral com tamanho fixo nas páginas admin (Freebuff/Buffy, 05h40)

**Dono:** *"depois verifico isso, não estou em casa e elas não abrem fora.
o menu ficou certo mas a imagem ficou enorme"*.

**Causa:** o `admin.js` monta a marca da barra lateral com
`/site/simbolo_minimo.png` (192×192). O espelho do painel
(`_FORMATO_ORION_CSS`) limita a 30×30, mas o `site/od.css` (usado em
Curadoria, Marketplace e Legado) só tinha a cor — sem `.od-lateral-marca img`.
A imagem aparecia em tamanho natural.

**Correção:** `site/od.css` ganhou `.od-lateral-marca { display: grid;
place-items: center; }` + `.od-lateral-marca img { width: 30px; height: 30px; }`.
Estático: vale sem restart. O teste do espelho (test_api.py) agora exige a
regra nos dois lados.

**Prova:** `tests/test_api.py -k "marca or espelho or menu or dashboard or
legado or marketplace or offline"` = **42 passed**. Não abri navegador;
recarregar com Ctrl+F5 para conferir.

**Registro:** CHANGELOG 119ª, session `marca_barra`, ATRIBUICOES, esta
transcrição, txt.txt, Telegram. As duas páginas Google ficam para quando o
dono estiver em casa.

## §15 — Cores da Curadoria: botões `.btn` e pílulas `.pill` fora do tema escuro (Freebuff/Buffy, 05h50)

**Dono:** *"agora verifique as cores da página curadoria"*.

**Verificado:** a página não tem cor fixa — só `var(--…)` do `site/od.css`
(5 canônicas + derivadas). Contraste WCAG medido: texto 16-17,6:1, muted
7,0-7,4:1, azul 5,1-5,4:1, erro 4,5-4,7:1, aviso 10,3-10,9:1, sucesso
9,2-9,6:1; preto sobre azul (botão primário) 5,6:1.

**Dois problemas reais:**
1. a Curadoria usa `<button class="btn">` (4 no HTML + ~15 no JS) e o
   `od.css` só tinha `button.btn-primary` e `button.btn-ghost` — os botões
   saíam com o visual padrão do navegador (cinza claro, texto preto) no
   tema escuro;
2. `.pill` (pílulas das bloqueadas/exceções) só existia no CSS do painel
   (`_FORMATO_ORION_CSS`), não no `od.css` — as pílulas saíam sem forma.

**Corrigido:** no `od.css`: `button.btn` (mesmo desenho do ghost),
`button.btn.danger` (Magenta), `button.btn:disabled`, `.pill` (espelho do
painel) e `.cr-pill-x` (✕ da pílula). Na Curadoria: destrutivos com
`btn danger` (🚫 Excluir, ✕ Apagar já, 🗑) e o ✕ da pílula com `cr-pill-x`.

**Guarda:** `tests/test_radio_curadoria.py::test_pagina_tem_a_curadoria`
exige zero cor fixa na página, as regras `button.btn`, `button.btn.danger`,
`.pill` e `.cr-pill-x` no `od.css`, e os `danger`/`cr-pill-x` na página.

**Prova:** `test_radio_curadoria.py` = **51 passed**; `test_api.py -k
"marca or espelho or menu or curadoria or offline or legado or marketplace"`
= **39 passed**; `style_inline` = **3 passed**; `node --check` do JS inline
ok. Estático: sem restart. Não abri navegador; conferir com Ctrl+F5.

**Registro:** CHANGELOG 120ª, `iniciar/session.json` (`cores_curadoria`),
`iniciar/ATRIBUICOES.md`, esta transcrição, `txt.txt`, Telegram.

## §16 — Cores do Legado: card na receita canônica e badge com prefixo próprio (Freebuff/Buffy, 06h02)

**Dono:** *"faça o mesmo com legado"* (a mesma verificação de cores da
Curadoria).

**Verificado:** zero cor fixa na página (só `var(--…)`); os aliases
`--accent`/`--ok`/`--err` apontam para `--azul`/`--sucesso`/`--erro`;
contraste WCAG medido: texto 16,2-17,7:1, muted 7,0-7,4:1, azul 5,1-5,4:1,
aviso 8,7:1, sucesso 9,2:1; links e `code` já usam `--azul` (regra global
`a { color: var(--azul) }` do `od.css`).

**Divergências reais corrigidas:**
1. o `.card` local sobrescrevia o `.card` do `od.css` com fundo `--bg3` e
   borda cinza — fora da receita canônica do site (gradiente suave + borda
   e filete azul + hover azul). A regra local agora só cuida do espaçamento
   (`padding: 14px 16px; margin: 8px 0`) e herda a receita;
2. o `.badge` local colidia com o `.badge` global (que tem
   `letter-spacing: .18em`, `text-transform: uppercase` e
   `margin-bottom: 20px`) — virou `.lg-badge`/`.lg-badge.ok` no CSS e nos
   4 `<span>` da página.

**Guarda:** `tests/test_api.py::TestLegadoFase4::test_paleta_sistema_sem_override_de_tema`
exige zero hex/rgba/hsla, os três aliases com as canônicas, o `.card`
local sem `background`/`border`, `lg-badge` no HTML/CSS e `var(--azul)` no
`.card` do `od.css`.

**Prova:** `test_api.py -k "Legado or legado or paleta or menu or marca or
espelho or offline or marketplace or curadoria"` = **42 passed**;
`test_radio_curadoria.py` = **51 passed**. Estático: sem restart. Não abri
navegador; conferir com Ctrl+F5.

**Registro:** CHANGELOG 121ª, `iniciar/session.json` (`cores_legado`),
`iniciar/ATRIBUICOES.md`, esta transcrição, `txt.txt`, Telegram.

## §17 — Cores do Marketplace: contraste do roxo da categoria e `.row`/`.v` sem regra (Freebuff/Buffy, 06h14)

**Dono:** *"verifique marketplace"* (mesma verificação de cores da Curadoria
e do Legado).

**Verificado:** a página não tem cor fixa no HTML/JS; as cores vivem no bloco
`.marketplace` do `od.css` e vêm das variáveis do sistema. Contraste medido
no card (topo #091722): branco 16,2:1, texto-dim 9,7:1, azul 5,2:1, ciano
7,5:1 (6,2 sobre ciano-soft), sucesso 7,5:1, aviso 10,5:1, erro 4,5:1,
magenta 5,1:1, laranja 6,4:1.

**Corrigido:**
1. o texto da categoria IA/experimental (`.mp-cat`) usava `--roxo` (#8B5CF6)
   sobre `--roxo-soft`: **3,81:1**, abaixo de 4,5:1 — passa a usar
   `--roxo-hover` (#A78BFA, o mesmo Roxo do manual): **5,93:1**;
2. o HTML usa `class="row"` (filtros e formulário de avaliação) e `.row` só
   existia no CSS do painel — as linhas ficavam empilhadas; espelhado no
   `od.css` (`display:flex; gap:10px; align-items:end; flex-wrap:wrap`);
3. `#mpModalAutor` tem `class="v"` e `.v` não tinha regra — ganhou
   `.marketplace .v { font-weight: 600; color: var(--branco); }`.

**Guarda:** `tests/test_api.py::TestLojaPorSecoes::test_js_inline_do_marketplace_compila`
exige zero hex/rgba/hsla, `color: var(--roxo-hover)` (e não `var(--roxo)`) na
regra do `.mp-cat`, `\n.row {` e `.marketplace .v {` no `od.css`.

**Prova:** `test_api.py -k "marketplace or Marketplace or Loja or legado or
paleta or menu or marca or espelho or offline or curadoria"` = **49 passed**;
`test_radio_curadoria.py` = **51 passed**. Estático: sem restart. Não abri
navegador; conferir com Ctrl+F5.

**Registro:** CHANGELOG 122ª, `iniciar/session.json` (`cores_marketplace`),
`iniciar/ATRIBUICOES.md`, esta transcrição, `txt.txt`, Telegram.

## §18 — Explicação do Marketplace enviada no Telegram (Freebuff/Buffy, 06h25)

**Dono:** *"explique melhor o que seria o marketplace, como posso usar e porque
tem 0 plugins, eu quem devo criar esse plugin, trazer de outro programa, me
responda no telegram"*.

**Enviado no Telegram (e registrado no `txt.txt`):**
- **O que é:** loja de plugins interna do próprio servidor (não é da internet).
  Plugin = manifesto JSON com id, nome, versão, descrição, autor, categoria,
  tags, código Python (uma função `funcao`), permissão e assinatura Ed25519.
  Instalado, vira uma ferramenta (action) que o assistente pode chamar.
- **Por que 0:** o catálogo (`data/marketplace_catalogo.json`) nunca foi povoado;
  confirmado em produção: `GET /admin/marketplace/stats` → catálogo 0,
  instalados 0; `/catalogo` → `plugins: []`. Não é erro.
- **Quem cria / trazer de outro programa:** o conteúdo tem que ser criado
  (por ele ou por alguém). Não dá para copiar de outro programa sem adaptar:
  precisa ser Python, uma função só, imports da allowlist do auto_extension
  (`math`, `json`, `re`, `datetime`, `time`, `collections`, `urllib.parse`…).
- **Publicar:** exige assinatura Ed25519 + chave pública; a página `/marketplace`
  só tem buscar/filtrar/instalar/desinstalar/avaliar — **não há botão de publicar**;
  publicar é só pela rota de admin `POST /admin/marketplace/publicar`. O app
  (`marketplace_screen.dart`) só lista/instala ("publicar continua sendo ato do
  dono no painel").
- **Oferta:** preparar um plugin de exemplo (calculadora) + botão "Publicar
  plugin" na página, se o dono mandar.
