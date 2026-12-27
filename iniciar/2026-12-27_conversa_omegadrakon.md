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
