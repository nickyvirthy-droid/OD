# Conversa com o Omega Drakon — 31/12/2026

> Registro da sessão (regras 3/4/23 de `iniciar/RULES.md`).

## §1 — Retomada "leia iniciar": estado verde, sem pedido novo (Freebuff/Buffy, 02h45)

**Pedido:** o dono escreveu *"leia iniciar"* (regra 3). Sem pedido de mudança.

**Estado medido:**

- Versão **1.49.32**; **HEAD == `origin/master` == `0c4c3fd`**, árvore **limpa**.
- `od-core`, `od-llm`, `od-azura-proxy` e `od-vigia-do-pi` **active**.
- Discos: principal **59%** (92G livres), **Arquivos 46%** (475G livres),
  **Mídia 89%** (99G livres, montada em `/home/alex/Midia`).
- `/home/alex/analise` **vazia** (regra 22).
- `docs/PENDENCIAS.md`: **9 abertas**.
- `txt.txt` **vazio** (0 bytes, mtime 30/12 16h03 — o dono apagou depois de
  ler, como diz a regra 20); **sem pedido novo do dono**.

**Últimas entregas (30/12):** 134ª Canal de desenvolvimento sem scroll
horizontal (14h40), 133ª tooltips (`title`) nos 4 cards de "IAs no projeto"
(14h30), 132ª nomes padronizados "Português (Ferramenta)" (14h15).

**Próxima da sequência:** nº 9/13 "Site ainda confuso — modo uma página por
vez" (espera o dono apontar a próxima página); depois nº 8 Jellyfin (wizard
e bibliotecas são do dono), nº 7 App; fim da fila: nº 5 WhatsApp, 18 Kaggle,
19 Versão 14, 20 Estação meteorológica, 21 Velocidade da internet.

**Nada alterado** em código: só leitura, medição e registro.

**Registro:** `iniciar/session.json` (`retomada_2026_12_31`),
`iniciar/ATRIBUICOES.md`, esta transcrição.

## §2 — "Rádio — acervo e cantores" do /admin mesclada à página Curadoria (Freebuff/Buffy, 03h20)

**Pedido:** *"certo, vamos para admin radio - acervo e cantores. essa pagina
 deve ser mesclada com curadoria, são o mesmo assunto"*.

### O que mudou

- **Saiu do `/admin`:** a seção **Rádio — acervo e cantores** (18ª seção do
  `_ADMIN_PAGE_HTML`), o JS dela (cantores, curadoria, acervo) e a entrada em
  `_ADMIN_SECOES` — o `/admin` passou de 18 para **17 seções**.
- **Entrou na página `/radio-curadoria`** (`site_admin/radio-curadoria.html`):
  - **Cantores indesejados** (inline: `crCantorNome`, `crCantorAdd`,
    `crCantorRefresh`, `crCantores`, `crCantorPendentes`, `crCantorArquivo`) —
    incluir/remover, marcadas para apagar depois de tocar, arquivo cru.
  - **Atualizador do acervo** (`crAcervoAtualizar`, `crAcervoRefresh`,
    `crAcervoMsg`, `crAcervoEstado`) — ▶ Atualizar acervo, estado do último
    ciclo, polling de 5 s enquanto ativo.
  - Mesmos endpoints de antes (`/api/radio/cantores`,
    `/api/radio/acervo/atualizar`). JS novo só com DOM
    (`createElement`/`textContent`), sem `style=`/`.style.` (guarda do
    `test_paginas_admin_sem_style_inline`); CSS novo no `od.css`:
    `.cr-secao`, `.cr-input-largo`, `.cr-tabela`, `.cr-pre`,
    `.cr-acervo-linha`. A curadoria (busca, excluir, bloqueadas, exceções,
    decisões) e a quarentena já estavam na página desde 16/12.
- **Link antigo:** `GET /admin/secao/radio` → **302** `/radio-curadoria`.
- **Aviso do Telegram** (`integrations/radio_cantores.py`): "Permita em
  /admin → Curadoria (/radio-curadoria)".

### Erro encontrado e corrigido no mesmo turno (regra 25)

1ª prova visual mostrou "Cantores indesejados" preso em "carregando…" e
fetch de `/api/radio/cantores` → **401**: a rota era `auth=True` no dispatch
(só `X-API-Key`/Bearer) e a página opera por cookie `od_sessao`. As 3 rotas
passaram a `auth=False` + `AUTH_EXEMPT_PATHS` e o gate é do handler
(`_exige_admin_do_acervo`), como o resto da curadoria; anônimo continua
401 e conta comum 403 (testes de rotas atualizados: `cantores` em
`public`, fora de `auth`).

### Provas

- `pytest tests/test_radio_curadoria.py tests/test_acervo_atualizador.py`
  **71 passed**; `pytest tests/test_radio_cantores.py tests/test_radio_curadoria.py
  tests/test_api.py` **345 passed** (263 no test_api); `pytest
  tests/test_radio*.py` (6 arquivos) **367 passed**; `node --check` do JS
  inline OK; `style=`/`.style.` ausentes.
- Restart do `od-core` (PID 1454344, active, NRestarts=0): `/health` 200;
  `/admin` com 17 links de seção e 0 "Rádio — acervo"; `/admin/secao/radio`
  → 302 `/radio-curadoria`; `/admin/secao/contas` 200; `/radio-curadoria`
  anônimo → 302 login; journal 0 erros.
- Chrome CDP (sessão do dono emitida e apagada) em `/radio-curadoria`:
  card visível, 6 títulos incluindo "Cantores indesejados" e "Atualizador
  do acervo"; cantores pintados (`Annita ✕`); estado do acervo real
  (último ciclo 30/11 11:07:33); `docScrollWidth == clientWidth`
  (1345 == 1345); capturas `/tmp/curadoria_135.png` e
  `/tmp/curadoria_135_blocos.png` conferidas.
- Guardas: `test_admin_dividido_em_paginas_por_secao` (17 seções + 302 do
  slug `radio`), `TestCantoresIndesejadosNaCuradoria` (página nova,
  `textContent`, innerHTML só para limpar),
  `test_curadoria_vive_so_na_pagina_propria`,
  `test_pagina_curadoria_tem_o_botao`.

**Registro:** `docs/CHANGELOG.md` (135ª, sem bump), `docs/PENDENCIAS.md`,
`docs/ANALISE_SISTEMA_TODO.md` §9, `iniciar/session.json`
(`radio_acervo_cantores_mesclado_na_curadoria_2026_12_31`),
`iniciar/ATRIBUICOES.md`, esta transcrição, `txt.txt`, Telegram.

## §3 — Fechamento do item da 135ª confirmado pelo dono (Freebuff/Buffy, 04h10)

**Pedido:** o dono perguntou *"ferramentas (Supply Depot) explique como funciona"*
e *"como funciona, como usar"*; a resposta foi só explicação (o módulo
`tools/supply_depot.py`, a página `/admin/secao/ferramentas`, o pré-voo, o
rollback, a customização preservada, export/import e o `/gerar`). Depois ele
disse: *"ok. acho que fechamos esse item"*.

**Feito:** fechamento registrado. Nada alterado em código. Item da 135ª
(mescla "Rádio — acervo e cantores" na página Curadoria) marcado como
**fechado pelo dono em 31/12/2026**.

**Registro:** `iniciar/session.json` (`fechamento_item_radio_curadoria_2026_12_31`),
`iniciar/ATRIBUICOES.md`, `docs/PENDENCIAS.md` (nº 9/13), esta transcrição,
`txt.txt`, Telegram.

**Próximo da sequência:** nº 9/13 (uma página por vez — espera o dono apontar
a página); depois nº 8 Jellyfin e nº 7 App.

## §4 — Jellyfin: estado dos vídeos medido; migração Temp→Mídia retomada (Freebuff/Buffy, 03h55)

**Pedido:** dono: *"913 todos já foram, vamos ao jellyfin, todos os videos já
estão ok?"*.

**Medido:**
- `od-jellyfin` Up 4 dias (`healthy`), HTTP 200 em `:8096`, mas
  `IsStartupWizardCompleted=false` e sem bibliotecas — falta o dono rodar o
  wizard e definir as bibliotecas.
- Vídeos: **1245 prontos** (`data/migracao_temp/state.json`); a unidade
  `od-migracao-temp` foi encerrada pelo boot de 27/12 03:26 e deixou **150
  pendentes** (149 reencode = 31 G + 1 remux). Em `/home/alex/Midia`:
  1763 `.mkv` + 29 `.mp4` (570 Filmes, 770 Series, 200 Documentarios,
  211 Clipes, 27 Nicoly, 9 Alex, 5 Shows).
- 2 origens corrompidas (até 03h48): `Clipes/Clipes/Internacionais/Rihanna
  ft. Calvin Harris - We Found Love.mp4` (139 KB, header 275,4 s, h264
  inválido) e `Series/Agente 86/Temporada 03/S03Ep22 - Operação ridiculo.mp4`
  (VP8 com `File ended prematurely`; o reencode leu 21,1 s de 1.463 s).
  As duas preservadas; o job segue (descanso de 30 min após cada tentativa).

**Feito:** retomada a unidade transiente `od-migracao-temp` às 03h45
(mesmo comando, Nice=10, I/O idle, ritmo de 30 min no reencode); dry-run
03h43: 150 pendentes (feitos 1245), 99 G livres para 31 G. Reencode rodando
(PID 1490281) — termina em ~3–4 dias.

**Proposta de bibliotecas (decisão do dono):** Filmes (`/media/midia/Filmes`),
Séries (`/media/midia/Series`), Documentários (`/media/midia/Documentarios`),
Shows (`/media/midia/Shows`), Clipes (`/media/midia/Clipes`), Infantil
(Nicoly) (`/media/midia/Nicoly`), Pessoal (Alex) (`/media/midia/Alex`).

**Registro:** `docs/CHANGELOG.md` (136ª, sem bump), `docs/PENDENCIAS.md`
(nº 8), `docs/ANALISE_SISTEMA_TODO.md` §9, `iniciar/session.json`
(`jellyfin_migracao_temp_retomada_2026_12_31`), `iniciar/ATRIBUICOES.md`,
esta transcrição, `txt.txt`, Telegram.

## §5 — Jellyfin: wizard concluído e 7 bibliotecas criadas (Freebuff/Buffy, 04h35)

**Pedido:** dono: *"divisão ok. pode fazer a configuração a senha e usuário
são os padrões"*.

**Feito:** wizard concluído pela API (`:8096`, Jellyfin 12.4.0): `POST
/Startup/Configuration` (pt-BR/BR/pt), `POST /Startup/User` com o par padrão
da OD (`OD_EMAIL_PADRAO`/`OD_SENHA_PADRAO` do `.env`, regra 28 — valores não
escritos em arquivo rastreado), `POST /Startup/RemoteAccess`
(true/false), `POST /Startup/Complete` — todos 204. `StartupWizardCompleted
=true`; `AuthenticateByName` 200 e `GET /Users/Me` admin=true.

**7 bibliotecas** (`POST /Library/VirtualFolders`): Filmes (`movies`),
Séries (`tvshows`), Documentários (`movies`), Shows (`musicvideos`),
Clipes (`musicvideos`), Infantil (Nicoly) (`movies`), Pessoal (Alex)
(`homevideos`) — todas a partir de `/media/midia`.

**Provas:** `GET /Library/VirtualFolders` = 7; pela LAN
(`http://192.168.0.205:8096`): `/System/Info/Public` 200 (wizard true),
`/Users/Me` 200 admin, `/Library/VirtualFolders` 7, `/Items` 200 (208 Movie
parciais às 04h23). `Scan Media Library` rodando em segundo plano (~86% às
04h22; extração de capa via ffmpeg dos 1.770 vídeos) — termina sozinho.

**Registro:** `docs/CHANGELOG.md` (137ª, sem bump), `docs/PENDENCIAS.md`
(nº 8), `docs/ANALISE_SISTEMA_TODO.md` §9, `iniciar/session.json`
(`jellyfin_configurado_2026_12_31`), `iniciar/ATRIBUICOES.md`, esta
transcrição, `txt.txt`, Telegram.

## §6 — Jellyfin: acesso externo pelo Funnel (porta 10000) e link no menu do painel (Freebuff/Buffy, 08h05)

**Pedido:** dono: *"não estou em casa, liberece acesso externo, crie link no menu"*.

**Acesso externo:** `tailscale funnel --bg --https=10000 http://127.0.0.1:8096`
→ `https://nicky-server.tail1b1f51.ts.net:10000` (HTTPS do Tailscale). A 443
pública (`/`, `/ws`, `/radio.mp3`) e as 8443/8446 (tailnet only) ficaram
intactas; o Jellyfin continua em `:8096` na LAN/loopback.

**Provas:** `GET /System/Info/Public` 200 pela busca externa (Jellyfin 12.4.0,
wizard true); `/` 302 → `/web/` 200; `POST /Users/AuthenticateByName` pela URL
pública 200 (admin=true); WebSocket `wss://...:10000/socket` abriu com
`Authorization`. Achado: `/socket` com `api_key` na query dá 403 ("Token is
required") igual no local e no público — exigência do Jellyfin 12.4, não do
Funnel; com o header abre nos dois.

**Menu do painel (`site/admin.js`):** item `Mídia (Jellyfin)` (🎬) na ordem
A-Z entre `Marketplace` e `Rádio (AzuraCast)` (cor `azul`), em `NOVA_ABA`
(abre em outra aba), href `https://nicky-server.tail1b1f51.ts.net:10000`.
Fica no menu do painel (item de dono; o menu do site não anuncia ferramenta
de dono — divisão de 16/12).

**Validação:** `node --check site/admin.js` OK; `tests/test_api.py -k
"menu_adm_ordem or painel_igual_ao_do_site or painel_servido_com_icones or
js_do_site_compila"` = 5 passed; `GET /site/admin.js` (local e Funnel) já
contém o item (servido do disco) — sem restart.

**Registro:** `docs/CHANGELOG.md` (138ª, sem bump), `docs/PENDENCIAS.md`
(nº 8), `docs/ANALISE_SISTEMA_TODO.md` §9, `docs/ACESSO_EXTERNO.md`,
`iniciar/session.json` (`jellyfin_acesso_externo_menu_2026_12_31`),
`iniciar/ATRIBUICOES.md`, esta transcrição, `txt.txt`, Telegram.

## §7 — Dono: mídias terminam primeiro, depois unir as partes; idioma pt-PT fica para depois (Freebuff/Buffy, 05h05)

**Dono (31/12):** *"parece que está como português de Portugal, mas isso
resolvo depois, as mídias ainda precisam terminar e depois ainda vamos unir
as partes em arquivos únicos"*.

**Medido:** `od-migracao-temp.service` ativo (PID 1490281, desde 03h45);
1248 prontos, **147 pendentes** (146 reencode + 1 remux), 0 quebrados novos;
ritmo de ~33 min por reencode (30 min de descanso) → ~3,3 dias.

**Partes mapeadas:** 61 obras divididas em 2+ partes (`pt1`, `pt2`...): 251
arquivos, todas já em `Midia` — 38 grupos em `Documentarios`, 21 em
`Filmes`, 2 em `Nicoly`. A união fica para depois da migração: método
previsto `ffmpeg concat -c copy` (sem perda), ordem numérica e duração
conferida = soma das partes.

**Idioma do Jellyfin:** dono disse que resolve depois — nada mexido.

**Registro:** `iniciar/session.json`
(`plano_dono_midias_uniao_partes_2026_12_31`), `docs/ANALISE_SISTEMA_TODO.md`
§4 (duas linhas no backlog), esta transcrição, `txt.txt`.

## §8 — Dono: 9 e 13 concluídos; 7 e 8 se sobrepunham; 8 conferido e funcionando (Freebuff/Buffy, 05h16)

**Dono (31/12):** *"9 e 13 já concluídos, 7 parece ter opções idênticas com 8.
8 já acessei o site e disse que funciona"*.

**Feito:** `docs/PENDENCIAS.md` — 9 e 13 saíram de "Abertas" e entraram em
"Fechadas recentemente" (fechados pelo dono 31/12); abertas **9 → 7**. O
nº 7 ficou só com o App (mapa MapLibre no fim da fila + próximas páginas do
site). O sub-item "unir as partes `ptN`" saiu do 7 e passou ao **nº 8**
(é mídia, não app — era a sobreposição que o dono viu). O nº 8 registra a
conferência do dono no acesso externo; resta a migração Temp→Mídia terminar
(147 pendentes, ~3–4 dias) e unir os 251 arquivos `ptN` (61 obras) com
`ffmpeg concat -c copy`. `docs/ANALISE_SISTEMA_TODO.md` §9 sincronizado
(itens 7 e 8). Sem bump de versão.

**Registro:** `iniciar/session.json` (`pendencias_revisadas_dono_2026_12_31`),
`iniciar/ATRIBUICOES.md`, esta transcrição, `txt.txt`.

## §9 — Estudo do nº 7 (App com todas as opções do site): estado atual, site × app (Freebuff/Buffy, 05h24)

**Dono (31/12):** *"vamos analisar o 7"*. Só análise; nada alterado.

**Medido:** páginas do site (`site/*.html`, `site_admin/*.html`) e menu do
painel (`site/admin.js`) contra as 10 abas e telas empurradas do app
(`app/lib/main.dart`, `conteudo_screen.dart`, `dashboard_screen.dart`,
`radio_screen.dart`).

**Coberto no app:** Chat, Rádio (ao vivo + quarentena), Verificar peça,
Painel, Ações, Status, Downloads, Tarefas, Casa, Config (recorte por papel);
Conteúdo do site (5 `ecossistema-*`, Avatares, Histórico, ProtoMaps, Loja,
Início do site — webview); Marketplace e Curadoria (telas). `releases.html`
e `analise_aiml_nicky.html` são subpáginas linkadas dentro de
`historico.html`/`index.html` e abrem na mesma leitura (webview).

**Gap real hoje:** **Área do ouvinte** (`/radio-pro`): letra da música,
tradução e **pedir música** (`/api/radio/pro/dados`, `/api/radio/pro/pedido`)
— o app não tem letra nem pedido (só ao vivo e quarentena). **Mapa nativo
MapLibre** segue no fim da fila (ordem dele 24/12; ProtoMaps via webview
continua valendo). Páginas de admin (`legado`, `google_apis`, `google_auth`)
são de dono — Legado saiu do app em 16/12; ferramentas do menu do painel
(Jellyfin, AzuraCast, HomeBox, FlatNotes, File Browser, Vaultwarden,
CyberChef) são ferramentas de dono, fora do escopo do app.

**Opções:** A) levar a Área do ouvinte ao app agora; B) manter o 7 só
esperando o mapa MapLibre e páginas novas do site; C) fechar o 7 e deixar o
mapa no backlog. Recomendação: A para a letra/pedido; mapa no fim da fila.

**Registro:** `iniciar/session.json`
(`estudo_n7_app_opcoes_site_estado_2026_12_31`), `iniciar/ATRIBUICOES.md`,
esta transcrição, `txt.txt`.


---

## 31/12/2026 (18h33) — Área do ouvinte no app (opção A do nº 7) + bump 1.49.33+2100 (144ª parte)

**Autor:** Freebuff (Buffy). Dono: *"a"* (escolha da opção A do estudo do nº 7).

- **Feito:** aba **Ouvinte** na tela Rádio do app, nativa — letra da música do ar,
  tradução sob demanda (`GET /api/radio/pro/traducao`), pedido de música do
  catálogo (busca `?q=`) ou por link do YouTube com recado
  (`POST /api/radio/pro/pedido`) e "Seus últimos pedidos". Sem sessão (401),
  a aba avisa para entrar pela conta na aba Config.
- **Bump 1.49.33+2100:** `.env`, `core/capabilities.py`, `app/pubspec.yaml`,
  `integrations/api/server.py`, `site/index.html`, `site/releases.html`,
  `site/historico.html`, `docs/CHANGELOG.md`, `docs/README_VERSAO.md`.
  APK 1.49.32 movido para `backups/apk-v1.49.32-2099/`.
- **Validação:** `flutter analyze` limpo; **13 passed** nos testes do app
  (`radio_ouvinte_test.dart` novo + `radio_screen_test.dart`); **15 passed**
  nas guardas de versão/histórico; APK gerado por `app/build_apk.sh`
  (precisa de `JAVA_HOME=/home/alex/jdk` — sem ele o Gradle falha).
- **Arquivos:** novos `app/lib/screens/radio_ouvinte_tab.dart` e
  `app/test/radio_ouvinte_test.dart`; modificados os listados no CHANGELOG.
- **Próximo:** dono instalar o APK novo e conferir a aba Ouvinte no celular.
  Nº 7 segue aberto só com o mapa nativo MapLibre no fim da fila.


---

## 31/12/2026 (19h34) — Mapa nativo MapLibre no app — fecha o nº 7 + bump 1.49.34+2101 (145ª parte)

**Autor:** Freebuff (Buffy). Dono: *"então conclua o 7, crie o mapa nativo"*.

- **Feito:** mapa **nativo** MapLibre no app (`app/lib/screens/mapa_screen.dart`, novo,
  com `maplibre_gl 0.28.2` — MapLibre Native 13.7.1) e o endpoint
  `GET /api/mapa/estilo` no servidor: devolve `{ok, modo, fonte, estilo}` com o
  mesmo estilo escuro do `site/protomaps.html` e URLs absolutas do host
  (`Host` + `X-Forwarded-Proto`); **offline** com o `site/maps/brasil.pmtiles`
  via `pmtiles://` (suportado pelo MapLibre Native desde o Android 11.8) e
  glifos locais em `/site/vendor/fonts`; **online** raster OSM sem o arquivo.
- **App:** `MapLibreMap` com o estilo do servidor, câmera inicial do site
  (casa z11 no offline; Brasil z4 no online), marcador azul "Casa", chip do
  modo, botões "Voltar à casa", zoom +/−, "Abrir no navegador"
  (`/site/protomaps.html`) e "Recarregar"; erro com "Tentar de novo".
  O item ProtoMaps do Conteúdo abriu a tela nativa (não a webview).
- **Build:** `maplibre_gl` exige **JDK 21** — Temurin 21.0.13.1 instalado em
  `/home/alex/jdk21` (o projeto usa Temurin 17 em `/home/alex/jdk`).
- **Bump 1.49.34+2101:** `.env`, `core/capabilities.py`, `app/pubspec.yaml`,
  `integrations/api/server.py` (`_APP_VERSION_CODE = 2101`), `site/index.html`,
  `site/releases.html`, `site/historico.html` (120 lançamentos; Era 10 = 35),
  `docs/CHANGELOG.md`, `docs/README_VERSAO.md`. APK 1.49.33 movido para
  `backups/apk-v1.49.33-2100/`.
- **Validação:** `flutter analyze` limpo; **9 passed** em
  `mapa_screen_test.dart` + `conteudo_screen_test.dart`; **7 passed** em
  `tests/test_mapa_estilo.py`; **40 passed** nas guardas de rotas, versão,
  histórico e protomaps do `test_api.py`.
- **Nº 7 FECHADO** (abertas: 6). Próximo: dono instalar o APK 1.49.34+2101 e
  conferir o mapa nativo em Painel → Conteúdo do site → ProtoMaps.

---

## 31/12/2026 (20h18) — Endereço da casa corrigido no mapa + bump 1.49.35+2102 (146ª parte)

**Autor:** Freebuff (Buffy). Dono: *"da onde ele esta pegando o endereço da
minha casa. esta errado. é general osorio 640, fica entre as ruas operarios e
são bento"* + CEP 19407-018.

- **Origem do valor errado:** `site/protomaps.html` tinha
  `const CASA = [-51.8505, -21.8713]; // localização real da casa (HA)` e o
  app copiava o mesmo ponto em `kCasaLatLng`
  (`app/lib/screens/mapa_screen.dart`). Fica ~165 m a sudoeste do endereço
  certo. O `.env` só tem `HA_URL` (sem token), então a configuração do Home
  Assistant não foi lida — se ele ainda estiver com o ponto antigo, corrigir
  em Configurações → Sistema → Geral.
- **Coordenada certa:** **-21.869759, -51.851196** — Rua General Osório, 640,
  Vila Carmem, Presidente Venceslau/SP, CEP 19407-018, entre as ruas
  Operários e São Bento. Medida no CNEFE do Censo 2022 do IBGE (endereço
  "RUA GENERAL OSORIO, 640", CEP 19407018); confere com o OpenStreetMap
  (~31 m da esquina com Operários, ~54 m da esquina com São Bento) e com o
  vizinho nº 690 (Bar dos Amigos, ~16 m a nordeste).
- **Correção:** `site/protomaps.html` (`CASA = [-51.851196, -21.869759]`) e
  `app/lib/screens/mapa_screen.dart` (`LatLng(-21.869759, -51.851196)`).
- **Bump 1.49.35+2102 (PATCH):** `.env`, `core/capabilities.py`,
  `app/pubspec.yaml`, `integrations/api/server.py` (`_APP_VERSION_CODE = 2102`),
  `site/index.html`, `site/releases.html` (121 lançamentos, Era 10 = 36),
  `site/historico.html`, `docs/CHANGELOG.md`, `docs/README_VERSAO.md`,
  `docs/ANALISE_SISTEMA_TODO.md`. APK 1.49.34+2101 em
  `backups/apk-v1.49.34-2101/`; APK 1.49.35+2102 (JDK 21) em `site/`.
- **Validação:** `flutter analyze` limpo; 9 passed no app; 16 passed em
  `test_version_policy.py` + `test_mapa_estilo.py`; guarda de histórico
  passed; `aapt` = 1.49.35+2102 nos dois APKs; `od-core` reiniciado
  (MainPID 2486898, active, NRestarts=0, journal 0 erros); `/app/version` =
  1.49.35 / 2102 / sha256 `339246b2…`.
- **Home Assistant corrigido (20h23):** o HA estava com o ponto errado
  (`latitude -21.8712863, longitude -51.8505497`; lido com
  `config/iot_credentials.json` via `GET /api/config` em
  `http://192.168.0.205:8123`) — era a origem do `CASA` antigo. Corrigido
  pelo WebSocket API do HA (`config/core/update`) para
  `-21.869759, -51.851196`; o `GET /api/config` ao vivo confirma
  `Casa -21.869759 -51.851196`.
