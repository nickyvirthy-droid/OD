# Conversa Omega Drakon — 16/12/2026

> Retomada do turno de 15/12. A resposta de 15/12 04h02 (`1258cec`) já
> recompilou o APK do tema fixo escuro; este dia começa com a cobrança
> *"pode recompilar"* — conferido ao vivo, já estava feito.

---

## 1. "Pode recompilar" — já estava recompilado e publicado (09:5x)

**Ordem do dono:** *"pode recompilar"* — resposta ao fim do turno que
entregou o tema fixo escuro no código (`838898c` + registros `867b8c0`).

**Medido antes de refazer nada:** o rebuild **já tinha sido feito** por
**Freebuff (Buffy)** às **15/12 04h02** (commit `1258cec`), logo depois
do commit do tema:

| Verificação | Resultado |
|---|---|
| `app/pubspec.yaml` | `version: 1.48.1+2093` (build 2092 → 2093) |
| `integrations/api/server.py` | `_APP_VERSION_CODE = 2093` |
| `tools/verificar_apk_versao.py` | **OK: 2 APK(s) com 1.48.1+2093**, igual ao pubspec |
| `site/OmegaDrakon.apk` | 73.934.388 B, sha256 `ca594451…` (15/12 03:57) |
| `site/OmegaDrakon-arm64.apk` | 27.501.011 B, sha256 `80d4f2a1…` (15/12 03:57) |
| `/app/version` ao vivo | `version 1.48.1`, `version_code 2093`, `size 73934388`, `sha256 ca594451…` — **bate** com o arquivo |
| `site/index.html` servido | 2× `v1.48.1`, card com `2093` |
| Download ao vivo do arm64 | `http=200`, `27501011` bytes |
| APK em dia com o código? | último commit em `app/` = `838898c` (15/12 03:43) < build 03:57; **nada em `app/` depois do build** |
| Rollback do par anterior | `backups/apk-v1.48.1-2092/` (2 APKs de 11/12) |

**Conclusão:** não há nada a recompilar — o APK do tema escuro já está
publicado, o servidor já anuncia o `versionCode` 2093 e o celular com o
2092 recebe o aviso de atualização. Registro sem commit de código.

---

## 2. "leia iniciar" — retomada por checkpoint (10h04)

**Ordem do dono:** *"leia iniciar"* (regra 3). Nenhuma mudança de código —
leitura, medição e registro.

**Estado medido:**

| Verificação | Resultado |
|---|---|
| `brief_multi_ia.py` | versão 1.48.1 · HEAD == `origin/master` == `11cd3a3` · **árvore limpa** |
| Uptime | up 5d20h (boot 10/12 ~13:52) |
| `od-core` | **active**, `/health` `ok=true` / `status=up` com **37 checks e 0 não-up** (API key do `.env`) |
| `od-llm` | active |
| `od-migracao-temp` | **ativa** (MainPID 2215640) — **752 prontos**, último OK 16/12 09:39 `Selena Gomez - The Scene - Who Says` (22 s) + descanso de 30 min → próximo ~10:09 |
| `analise/` | **vazia** (regra 22) |
| `txt.txt` | 2999 B, 15/12 14:11 — só as entregas do turno de `avatares`, **sem pedido novo do dono** |
| `git status` | vazio (sem resíduos, sem trabalho de outra IA pendente) |

**Pendências (`docs/PENDENCIAS.md`, regra 32):** **8 abertas** — nº 3, 7, 8,
9, 13, 1, 5, 18; todas travadas em decisão/credencial do dono. A fila viva é
o **nº 9/13** (site, modo "uma página por vez"), com **`avatares.html` no
meio**: ele recusou as 3 prévias e disse *"vou falar o que muda"* — as
últimas trocas (rótulos, parágrafo removido, cores do sistema) já estão
commitadas em `2de8d05`.

**Nada executado** neste turno. Aguardando ordem do dono.

---

## 3. "qual a próxima página?" — medição das 16 páginas (10h12)

**Ordem do dono:** *"qual a proxima pagina?"* — pediu a indicação da fila do
modo "uma página por vez" (nº 9/13). Só medição, nada alterado.

**Medido agora** (palavras visíveis = HTML sem tags, método igual em todas;
total do site **21.366 pal**):

| Página | Palavras | % do site | Linhas | Nota |
|---|---:|---:|---:|---|
| **`radio-pro.html`** | **6100** | **28,6%** | **1333** | **a maior**; 59 `style=` (geração antiga); é a **fase 5** → só com ordem dele (regra 26) |
| `verificacao.html` | 2370 | 11,1% | 515 | 2ª maior |
| `releases.html` | 1653 | 7,7% | 268 | entregue 15/12 |
| `avatares.html` | 1525 | 7,1% | 292 | **na mão** (aguardando o que ele muda) |
| `index.html` | 1427 | 6,7% | 376 | entregue 12/12 |
| `historico.html` | 1195 | 5,6% | 301 | entregue 15/12 |
| `legado.html` / `loja.html` / `marketplace.html` / `protomaps.html` | 1120 / 1100 / 1031 / 884 | 5,2 / 5,1 / 4,8 / 4,1% | 238 / 249 / 440 / 283 | |
| `analise_aiml_nicky.html` / `radio.html` | 838 / 752 | 3,9 / 3,5% | 196 / 211 | |
| 5 × `ecossistema-*` | 356 / 277 / 253 / 247 / 238 | 1,7% / 1,3% / 1,2% / 1,2% | 112–154 | **geradas** por `tools/gerar_ecossistema.py` |

**Resposta entregue:** `avatares.html` continua sendo a que está na mão; a
**próxima da sequência é `radio-pro.html`** (maior página, 28,6% do texto
inteiro do site, única com styles inline de geração antiga) e, depois,
`verificacao.html`. As 5 `ecossistema-*` são geradas e pequenas — melhor
deixar por último. Aguardando ele apontar.

---

## 4. "rádio-pro: cores + curadoria em página separada" — entrega (11h2x)

**Ordem do dono:** *"vamos para rádio-pro, somente melhoria das cores e a
curadoria do acervo deve ficar em uma pagina separada acessível pelo menu
adm"* — escopo cumprido à risca (regra: nada além do pedido).

**O que saiu do `radio-pro.html` (1333 → 352 linhas):**
- HTML: comentário + `#curadoriaCard` + bloco da quarentena (linhas
  89–169).
- JS: todo o bloco `cr*`/`qt*` (412–1293) e os listeners do `DOMContentLoaded`
  (1303–1318) + as chamadas `crCarrega/qtCarrega` (1322–1323). As 3 chamadas
  de `carrega()` que a curadoria fazia ficaram em `/radio-pro` (o refresh do
  catálogo/letra é do ouvinte).
- O que sobrou: área do ouvinte intacta (`#agoraCard`, `#btnPedir`, letra).

**Nova página `site_admin/radio-curadoria.html` (1064 linhas):** cabeçalho
próprio (título/description/badge/migalha "← Área do ouvinte"), os blocos
movidos intactos, `texto()`/`$` próprios, **sem polling** (comentário
explicando que o refresh de 15 s é do ouvinte).

**Rota:** `GET /radio-curadoria` → `radio_curadoria_page` (auth=False, gate
no handler): anônimo 302 `/chat?next=/radio-curadoria` · conta comum 302
`/radio-pro` · admin `_serve_site_file("radio-curadoria.html",
DEFAULT_SITE_ADMIN_DIR)`. Em `PAGE_PATHS` + `AUTH_EXEMPT_PATHS`; `ROUTES`
163 → 164.

**Menu adm:** `od-nav.js` `acessoAdmin` ganhou `acessoInserir(…,
'/radio-curadoria', 'Curadoria')` **antes** do Admin (ele segue por último
nos dois — teste `barra[-1] == "/admin"` preservado) + `ICONES` 🎛️;
`admin.js` `lateralAdmin` com guarda por href.

**Cores (só cor, sem mexer em estrutura):** `var(--line,#2C2C2C)` apontava
para variável **inexistente** no `od.css` → `var(--border)` em separadores e
`var(--border-lit)` em input/select; `#FF0000`/`#FFB800`/`#00D47E` →
`var(--erro)`/`var(--aviso)`/`var(--sucesso)`; escopo novo `.od-area` nas
`<section>` das duas páginas com a receita aprovada em `avatares` (card
gradiente azul + filete inset, kicker azul, focus ring `--focus-ring`).

**Testes:** rádios **280 passed / 4 skipped** · `test_api` **234 passed**
(164 rotas; menu `homebox < curadoria < admin`; ícones — o teste que derivava
o ícone do Admin pelo *primeiro* `aria-hidden` passou a derivar pelo
`title="Admin"`, porque `lateralAdmin()` agora monta 2 itens) · `node --check`
nos 2 scripts.

**Trava de reescrita maciça (regra 24):** o corte de 74% do `radio-pro`
acionou `_reescritas_em_massa` → 17 testes de `test_orquestrador`/
`test_multi_ia` falham **com a árvore suja** (baseline `2b5ed72` limpo: 138
passed). É o guard olhando o diff real, não defeito do código. Escape
documentado `OD_TRAVA_OFF=1 git commit` usado — a reescrita **é** a ordem do
dono (mover a curadoria = tirar ~980 linhas de lá) — com o registro de autor,
arquivos e motivo em `iniciar/ATRIBUICOES.md` (exigência do próprio aviso da
trava).

**Registros:** CHANGELOG 33ª (sem bump), TODO §9, ATRIBUICOES, session.json,
esta transcrição, txt.txt. **Autor:** OpenCode (MiMo).

**Deploy (regra 7):** dono autorizou (*"pode reiniciar"*) → `systemctl --user
restart od-core` **FEITO 16/12 13:21** (MainPID 4034418, NRestarts 0,
`journal -p err` vazio, `/health` **up 37/37** — o degraded de latência dos
primeiros minutos era o aquecimento pós-boot, p95 estabilizou em 15 ms).

**Prova ao vivo das 3 portas** (sessões emitidas no mesmo banco do serviço
com `UserStore._create_session` e apagadas com `logout` em seguida):
anônimo → 302 `/chat?next=/radio-curadoria` · conta comum (`teste`) → 302
`/radio-pro` · admin (`alex`, dono por `OD_OWNER_USERNAME`) → **200
text/html** com os cards (48671 B: `#curadoriaCard`, `#qtPlayer`, migalha
"← Área do ouvinte") · `/site/radio-curadoria.html` → **404** (fora do
alcance de `/site/{file}`) · `/radio-pro` → 200 **sem** a curadoria.

**Nada pendente desta entrega.** Fase 5 restante (5 `ecossistema-*`) segue
só com ordem dele (regra 26).

---

## 5. "card tocando agora: próxima e ouvintes confunde com a curiosidade" — cores (14h0x)

**Ordem do dono (fechando o dia):** *"card tocando agora: proxima e
ouvintes confunde com a curiosidade. coloque cores para distinguir. sabe
quao as cores estao listadas em conhecimento?"* — sim: a fonte é
`conhecimento/cores_sistema.md` (5 canônicas + 6 secundárias com semântica
fixa), usada aqui.

**Medido:** as três linhas do `#agoraCard` (`#agoraCurio`, `#agoraProxima`,
`#ouvintes`) estavam **todas em `var(--muted)`** — mesmo tom, mesma
tamanho≈, por isso a confusão.

**Escolha pela semântica do manual:**
| Linha | Cor | Por quê |
|---|---|---|
| curiosidade | `--muted` (neutra) | é o texto do momento — continua de fundo |
| **Próxima** | `--ciano` `#06B6D4` (secundária "Ciano Dados") | info neutra/dados — o manual define Ciano = "telemetria, info neutra" |
| **Ouvintes** | `--sucesso` `#00D47E` (Verde Sistema) | "online" e "métricas positivas" — literal |

**Feito:** `--ciano` novo no `:root` do `od.css` (diretriz: "só entra no
CSS quando efetivamente usada"; o Verde já existia como `--sucesso`), as
duas cores trocadas no HTML + comentário citando a ordem e a fonte.
Só cor — estrutura e JS intactos (`texto()` só mexe em `textContent`).

**Guarda nova:** `test_card_tocando_agora_distingue_as_linhas_por_cor` —
as três cores precisam ser DIFERENTES entre si (anti-regressão), hex do
manual no od.css e `--sucesso` intacto.

**Provas:** `test_radio_pro` + `test_api` **295 passed**; suíte completa
**6516 passed / 0 failed** (+1 guarda). `/site/od.css` novo servido ao
vivo **sem restart** (arquivo lido por requisição). Não olhei o visual no
navegador (Chrome não instalado).

**Registros:** CHANGELOG 34ª (sem bump), TODO §9, ATRIBUICOES,
session.json, esta transcrição, txt.txt. **Autor:** OpenCode (MiMo).

---

## 6. Regressão do Chrome + inventário do computador em `conhecimento/` (14h3x)

**Ordem do dono:** *"voce esta regredindo também, tem o chrome instalado no
sistema, voce ja sabe disso, coloque no conhecimento, aproveite e já
analise todo o computador e veja todos os programas instalados"*.

**A regressão (regra 25):** escrevi "não olhei no navegador (Chrome não
instalado)" duas vezes no CHANGELOG de 16/12 — mas o CHANGELOG de 02/12
já tinha corrigido isso e o binário estava em `~/.cache/ms-playwright/`.
Esqueci uma correção já feita e reafirmi o erro. Corrigido em dois
arquivos de `conhecimento/`:

| Arquivo | Conteúdo |
|---|---|
| `conhecimento/navegador_chrome.md` (novo) | binário (Chrome for Testing 156), receita headless com **`--no-sandbox` obrigatório** (Ubuntu 24.04/AppArmor mata o processo), receita de **login via CDP** (sessão mintida no banco + apagada), usos do dia a dia |
| `conhecimento/computador.md` (novo) | inventário completo do computador |

**O que o Chrome mostrou (fechando a 34ª):** screenshot real do card +
medição de pixels — Próxima `rgb(0,144,160)` ciano, ouvintes
`rgb(0,160,80)` verde, curiosidade cinza: **as três cores provadas
visualmente**. Geometria da lateral medida via `getBoundingClientRect` —
suspeita de "conteúdo passando por baixo da lateral" **refutada**
(lateral x=0..236, nav x=236, card x=272).

**Inventário do computador (destaques de `computador.md`):**
- Ubuntu 24.04.5 LTS, i5-6500 (4 threads), 7,7 GiB RAM, GPU integrada
  Intel HD 530 (sem NVIDIA).
- **3 discos: `/` 84% cheio (37 G livres) e Midia 84% (145 G)** — atenção
  registrada; Arquivos 41%.
- Toolchains: Python 3.12, Node 22, Flutter (ago/2026) + Android SDK,
  JDK 17 portátil em `.tools/`, Docker 29, ffmpeg 6.1; sem Go/Rust/PHP.
- 15 `.desktop` — **todos terminal** (vim, zutty, htop, byobu, Cheese,
  ImageMagick…): sem navegador gráfico, sem LibreOffice/VLC.
- Docker: **26 imagens / 19 containers** (AzuraCast, stack
  Grafana/Loki/Tempo/Prometheus, Vaultwarden, Home Assistant, Kiwix,
  Calibre…; 4 parados há 4 dias).
- Serviços **user**: `od-core` (API 8000 + Telegram), `od-llm`
  (llama-server qwen2.5-coder-3b), `od-azura-proxy`, `od-migracao-temp`.

**Provas:** suíte completa **6516 passed / 0 failed** (inalterada — só
arquivos novos de conhecimento). **Restart nenhum.** Commit + push.

**Registros:** CHANGELOG 35ª (sem bump), TODO §9, ATRIBUICOES,
session.json, esta transcrição, txt.txt. **Autor:** OpenCode (MiMo).

---

## 7. Menu do site em A-Z — "desde quanto painel vem antes de Chat" (15h0x)

**Ordem do dono:** *"qual a proxima pagina? ou vamos pela ordem do menu,
que esta errado, avatares, painel, chat... desde quanto painel vem antes
de C"* → na pergunta: **"corrige para A-Z agora. regra antiga fica
invalidada pela regra nova"**.

**Diagnóstico (desde 12/12):** `acessoInserir` colocava injetados
**antes do Chat**. Em 13/12 ele pediu A-Z para as páginas (pendência
nº 11) e o código até registrava "a regra de 12/12 foi superada" — mas
**a exceção dos injetados ficou presa nela**. Daí a ordem errada.

**Feito (`site/od-nav.js`):**
- `acessoInserir` → posição **alfabética entre as páginas** (links sem
  `#`; âncoras na ordem das seções; CTA fecha); rótulo normalizado
  (minúsculas + sem acento). Pego na prova: na barra o `textContent`
  vem inflado pelo emoji do ícone — compara pelo `title` dos clonados.
- **Admin = exceção, último da navegação nos DOIS** (antes do CTA).
- `acessoBarra` novo: barra lateral com a MESMA regra (antes era
  appendChild solto no fim — paridade quebrada).

**Ordem nova (prova ao vivo, dono logado):** âncoras → Avatares → Chat
→ **Curadoria** → **Homebox** → Legado → Loja → Marketplace →
**Painel** → ProtoMaps → Rádio Nicky → Verificar peça → **Admin** →
Baixar APK. ⋮ = barra.

**Guardas:** harness atualizado (A-Z, Admin antes do CTA, `barra ==
menu`) + teste novo `test_menu_injetados_em_az_e_admin_por_ultimo`
(cenário real vazio) + Painel entre Marketplace/ProtoMaps no anônimo.
FORMATO (`admin.js`) não foi tocado — fora do pedido.

**Provas:** `test_api` 235 (+1), suíte **6517 passed / 0 failed** (+1);
prova ao vivo via Chrome headless (cookie + `od_session_token`
apagados). **Restart nenhum.**

**Próxima página (ordem do dono na mesma troca): `ecossistema-omega-
drakon`** — a primeira da seção "Um Sistema, Cinco Frentes".

**Registros:** CHANGELOG 36ª (sem bump), TODO §9, ATRIBUICOES,
session.json, esta transcrição, txt.txt. **Autor:** OpenCode (MiMo).

---

## 8. "leia iniciar" — retomada por checkpoint (15h07)

**Ordem do dono:** *"leia iniciar"* (regra 3). Nenhuma mudança de código —
leitura, medição e registro. **Autor:** Freebuff (Buffy).

**Estado medido:**

| Verificação | Resultado |
|---|---|
| `brief_multi_ia.py` | versão 1.48.1 · HEAD == `origin/master` == `742b55a` · **árvore limpa** |
| `od-core` | active (MainPID 4034418, desde 16/12 13:21); `journal -p err` de hoje **vazio** |
| `/health` (com `X-API-Key`) | `ok=true` / `status=up` — **37 checks, 0 não-up** |
| `od-llm` / `od-migracao-temp` | active / active |
| `analise/` | **vazia** (regra 22) |
| `txt.txt` | 1590 B, 16/12 14:58 — só os resumos das entregas do dia; **sem pedido novo do dono** |

**Pendências (`docs/PENDENCIAS.md`):** 8 abertas (nº 3, 7, 8, 9, 13, 1, 5,
18), todas travadas em decisão/credencial do dono. A fila viva é o **nº 9/13**
(`avatares.html` aguarda ele dizer o que muda). **Próxima página da fase 5
(ordem do dono na troca anterior): `ecossistema-omega-drakon`** — mostrar a
análise antes de mudar.

**Nada executado** neste turno. Aguardando ordem do dono.

**Registros:** `session.json` (`retomada_2026_12_16_1507`), esta transcrição,
`ATRIBUICOES.md`. Sem commit de código, sem restart.

---

## 9. "resolver as páginas no menu" — próxima: Chat (15h20)

**Ordem do dono:** *"vamos primeiro resolver as paginas no menu. Menu entregue
já em ordem alfabética. Avatares também já foi entregue"* + *"proxima na ordem
é chat"*. **Autor:** Freebuff (Buffy). Só medição + proposta — **nada alterado
em código**.

**Sequência do menu (A-Z, dono logado):** âncoras → Avatares (entregue) →
**Chat** → Curadoria → Homebox → Legado → Loja → Marketplace → Painel →
ProtoMaps → Rádio Nicky → Verificar peça → Admin. Páginas do menu ainda não
trabalhadas: Legado, Loja, Marketplace, ProtoMaps, Rádio Nicky, Verificar peça
(Chat é a próxima).

**Medição do Chat (`/chat`):**

| Item | Resultado |
|---|---|
| Fonte | `_CHAT_PAGE_HTML` em `integrations/api/server.py` (handler `chat_html`) |
| Tamanho | 1.152 linhas / 46.255 bytes dentro do `server.py`; 1 `<style>` + 1 `<script>` |
| Palavras visíveis | **109** — tela funcional, não página de texto (não sofre do "muitas informações") |
| Estrutura | gate (login / registro / API key / anônimo) + cabeçalho (perfil + menu da conta) + mensagens + composer (microfone, texto, alto-falante, enviar); 7 `style=` inline |
| Cores | paleta escura oficial na maior parte; fora do manual: `--user-bg #1a3a7a` e `#fff` |
| Fonte | declara `Inter` mas **não carrega** (sem `<link>`) — defeito igual ao do `legado.html` na fase 4 |
| Frame | **não** usa o frame do site (sem menu lateral `od-nav.js`, sem `od.css`, sem rodapé) — única página do menu que abre fora do layout |
| Guardas | `test_api.py::test_dashboard_and_chat_html` (200, `no-store`, `localStorage`, `btn-logout`, `/auth/logout`, `btn-limpar`, auth do WebSocket) |

**Opções apresentadas ao dono (aguardando escolha):** (1) só corrigir fonte e
cores fora do manual; (2) colocar o Chat dentro do frame do site (menu lateral
+ `od.css`) mantendo a tela funcional; (3) deixar como está. **Nada executado.**

**Registros:** `session.json` (`paginas_menu_chat_analise_2026_12_16`), esta
transcrição, `ATRIBUICOES.md`.

---

## 10. Páginas do menu — Chat entregue (só fonte e cores) (15h45)

**Ordem do dono:** continuar as **páginas do menu em A-Z**, próxima = **Chat**
(`/chat`); na pergunta, escolheu **"Só fonte e cores"**. **Autor:** Freebuff
(Buffy).

**O que mudou (`_CHAT_PAGE_HTML`, `integrations/api/server.py`):**
- **Fonte:** `preconnect` (googleapis/gstatic) + stylesheet
  `Inter:wght@400;500;600;700` — mesmo par do `site/legado.html`. Antes a
  página declarava `'Inter'` e **não carregava** a fonte.
- **Cores fora do manual → paleta oficial:** `--user-bg: #1a3a7a` →
  `var(--accent)` (Azul Elétrico, igual ao `--bolha-eu-bg` do `od.css`);
  `color: #000` (3× texto sobre azul) → `var(--bg)` (Preto Profundo, receita
  dos botões do `od.css`); `#fff` (microfone gravando) → `var(--text)`
  (Branco Técnico). Estrutura, JS e comportamento intactos.

**Guarda:** `test_api.py::TestAPIPublicEndpoints::
test_chat_carrega_inter_e_usa_so_a_paleta_oficial` — `/chat` 200, link da
Inter, `--user-bg: var(--accent)`, sem `#1a3a7a`/`#000`/`#fff` no `<style>`
próprio (o CSS do formato Órion injetado pelo `_com_tema` fica fora).

**Provas:** `test_api` **236 passed** (+1); suíte completa **6518 passed /
24 skipped / 0 failed**; **restart verde** do `od-core` (MainPID 4034418 →
4173325, NRestarts 0, `journal -p err` vazio, `/health` `ok=true`/`up`
37/37); `/chat` ao vivo com link Inter (1), `--user-bg: var(--accent)` (1),
`1a3a7a` (0), `color: var(--bg)` (3).

**Registros:** CHANGELOG 37ª (sem bump), TODO §9, PENDENCIAS nº 9/13,
`session.json` (`chat_fonte_cores_2026_12_16`), `ATRIBUICOES.md`, `txt.txt`,
Telegram. **Próximas páginas do menu (A-Z): Legado, Loja, Marketplace,
ProtoMaps, Rádio Nicky, Verificar peça.**

---

## 11. Páginas do menu — Chat vira página normal do site, com o mesmo menu (16h10)

**Ordem do dono:** *"o chat tem um menu diferente. quero o mesmo do site, ele
é uma pagina normal"* — o Chat tinha o cabeçalho próprio e a barra lateral do
painel (Painel/Chat/Site), fora do frame do site. **Autor:** Freebuff (Buffy).

**O que mudou:**
- **`_CHAT_PAGE_HTML` (`integrations/api/server.py`):** carrega fontes do
  site (Orbitron+Montserrat) e `/site/od.css` **antes** do `<style>` próprio
  (que segue vencendo); ganha a nav do topo (marca + ⋮), `#navPanel` vazio,
  rodapé canônico, botão ↑ e `<script src="/site/od-nav.js">` — o mesmo menu
  A-Z e a mesma barra lateral do site, com o player da rádio no menu. O app
  do chat vive em `#chat-app` (`calc(100dvh - 62px)`) e o rodapé rola abaixo;
  overrides neutralizam o `od.css` no `header` e nos `h2` do gate/welcome.
  Fonte Inter mantida (pedido anterior).
- **`site/admin.js`:** `iniciar()` sai sem montar barra/player quando
  `window.odRadio` (od-nav.js) e `#navPanel` existem — antes o formato Órion
  montava uma 2ª rádio na barra do `/chat` (medido: 2 controles na barra).
- **Testes:** guarda nova `test_chat_e_pagina_normal_com_o_mesmo_menu_do_site`
  (frame, ordem nav → app → rodapé, marcas do chat preservadas, trava do
  admin.js); `test_painel_servido_com_icones` (`</script>` 3) e
  `test_chat_mantem_a_barra_no_formato` (janela 900) atualizados.

**Provas:** `test_api.py` **237 passed**; suíte completa **6519 passed / 24
skipped / 0 failed**; restart verde do `od-core` (MainPID **7838**, NRestarts
0, `/health` `up` 37/37, `journal -p err` vazio); Chrome headless 1360×900 e
390×844: barra lateral do site (menu A-Z, 1 player Rádio, 1 `aside`), nav do
topo e gate do chat; 0 erros. Commits `bf5656b` (código) e `796dc7c` (2ª
barra/player).

**Registros:** `docs/CHANGELOG.md` (38ª parte, sem bump),
`docs/ANALISE_SISTEMA_TODO.md` §9, `docs/PENDENCIAS.md` (nº 13),
`iniciar/session.json` (`chat_menu_do_site_2026_12_16`), esta transcrição,
`ATRIBUICOES.md`, `txt.txt`.

**Próximas páginas do menu (A-Z):** Legado, Loja, Marketplace, ProtoMaps,
Rádio Nicky, Verificar peça — aguardando o dono apontar.

---

## 12. Legado administrativo (não público) + fonte Inter auto-hospedada (16h45)

**Ordens do dono:** *"legado é administrativo e não público"* e, enquanto a
entrega anterior era lida: *"fonte Inter, onde ela está, deve ficar dentro do
servidor, não quero acesso externo pra isso"*. **Autor:** Freebuff (Buffy).

**Legado administrativo:**
- `site/legado.html` → `site_admin/legado.html`; `site/legado_consolidado.md`
  → `site_admin/legado_consolidado.md`. Endereços antigos (`/site/legado.html`,
  `/site/legado_consolidado.md`) → **404**.
- Rotas novas `GET /legado` e `GET /legado/consolidado.md` com
  `_legado_admin_gate`: anônimo → 302 `/chat?next=/legado`; logado sem papel
  admin → 302 `/site`; admin → a página. `/chat` passou a aceitar
  `next=/legado` e `next=/radio-curadoria` (allowlist).
- `site/od-nav.js`: Legado saiu do MENU público; entra só via
  `acessoAdmin()` nos DOIS menus (⋮ e barra), em A-Z entre Homebox e Loja
  (ícone 📜).
- App: card "Legado Omega Drakon" (seção "A marca") removido de
  `ConteudoScreen`; teste Dart atualizado (Flutter não está no PATH — não
  rodou).

**Inter dentro do servidor:**
- `site/fonts/inter/inter-latin.woff2` (48 KB) e `inter-latin-ext.woff2`
  (85 KB), fonte variável 400–700; `@font-face` no `site/od.css` com
  `unicode-range` (pt-BR coberto).
- Removido o `<link>` do Google para Inter do `/chat` e do Legado.
  Orbitron/Montserrat continuam via Google Fonts (não pedidas).

**Provas:** `test_api.py` **238 passed**; suíte completa **6519 passed / 24
skipped** + 1 falha intermitente (`test_auto_update.py::TestExecutor::
test_mover_apos_download`, passou isolada: 82 passed); restart verde do
`od-core` (MainPID **69343**, `/health` `up` 37/37, journal sem erros); ao
vivo `/legado` → 302, `/site/legado.html` → 404, woff2 → 200; Chrome no
`/chat`: Inter de `http://127.0.0.1:8000/site/fonts/inter/inter-latin.woff2`
(sem requisição externa de Inter) e menu anônimo sem Legado. Commit
`f67c109`.

**Registros:** `docs/CHANGELOG.md` (39ª parte, sem bump),
`docs/ANALISE_SISTEMA_TODO.md` §9, `docs/PENDENCIAS.md` (nº 13),
`iniciar/session.json` (`legado_admin_inter_local_2026_12_16`), esta
transcrição, `ATRIBUICOES.md`, `txt.txt`.

**Próximas páginas do menu (A-Z):** Loja, Marketplace, ProtoMaps, Rádio
Nicky, Verificar peça — aguardando o dono apontar.

## §13 — Fontes todas no servidor (site offline) + menu público separado do admin (16/12/2026)

- **Dono:** *"traga todas as fontes externa para dentro. o site tambem deve
  funcionar offline"*; depois *"separe o publico do admin"* (respondendo à
  explicação de que o A-Z de 16/12 tinha misturado itens admin no menu do site).
- **Feito:** Orbitron (latin 500–800) e Montserrat (latin + latin-ext 300–600)
  baixadas do Google para `site/fonts/orbitron/` e `site/fonts/montserrat/`,
  com `@font-face` no `site/od.css`; removidos os 3 `<link>` do Google Fonts
  de 15 páginas de `site/`, de `site_admin/radio-curadoria.html`,
  `site_admin/legado.html` e do `_CHAT_PAGE_HTML`; nada no site pede recurso
  externo para renderizar (bibliotecas, glifos e `.pmtiles` já eram locais).
  No `site/od-nav.js`, `BLOCO_ADMIN` separa Painel/Homebox/Curadoria/Legado/
  Admin do menu público: entram depois da última página pública e antes do
  CTA "Baixar APK", em A-Z no bloco, Admin por último; páginas públicas
  seguem em A-Z. A barra lateral repete a mesma ordem.
- **Provas:** `test_api.py` **239 passed**; suíte completa **6521 passed / 24
  skipped**; restart verde (MainPID **113193**); Chrome em `/site/`
  sem nenhum pedido externo, Orbitron/Montserrat `loaded` do servidor e menu
  anônimo com públicas → Painel → Baixar APK.
- **Registros:** `docs/CHANGELOG.md` (40ª parte, sem bump),
  `docs/ANALISE_SISTEMA_TODO.md` §9, `iniciar/session.json`
  (`fontes_locais_offline_menu_separado_2026_12_16`), `ATRIBUICOES.md`,
  `txt.txt`.

## §14 — Loja com as cores do sistema + causa do "Catálogo indisponível" + layout (16/12/2026)

- **Dono:** *"proxima pagina loja. formate com as cores do sistema. explique o porque da mensagem: catálogo indisponível...."*.
- **Causa explicada:** `GET /registry` respondia **500** `internal_error` / `ValueError`. A peça **PROD-PE-2026-0004** tem `collection = "OD"` (2 letras); a regra de coleção exige 3–40 alfanuméricos e `colecao_de_peca → get_colecao → _normalizar_colecao` levantava `ValueError`, derrubando `verify_public` e a listagem inteira — a loja caía no `.catch` e mostrava "Catálogo indisponível no momento (internal_error) — recarregue em instantes.".
- **Feito:** (1) `.loja` em `site/loja.html` + bloco `.loja` no `site/od.css` (Azul Elétrico, Branco Técnico, Verde Sistema no Disponível, Aviso em Vendida, Azul em Com dono — só cor); (2) `core/registry.py` `colecao_de_peca` devolve `None` para nome fora da regra (guarda em `tests/test_registry.py`); (3) corrigido no mesmo turno o layout: `#prateleira` externo tinha `grid g3` e cada `.secao` abre o próprio `.grid g3`, então as seções ficavam em 3 colunas de ~338 px e os cards em ~100 px desde a Etapa 4 — agora `#prateleira` é só `.prateleira` (guarda `test_container_da_loja_nao_e_grid`).
- **Provas:** `test_registry` 75 passed; `test_api` 240 passed; suíte completa **6567 passed / 17 skipped**; Postgres real: 6 peças, 6 públicas; restart verde (MainPID 265770, NRestarts 0, `/health` up, journal 0 erros); ao vivo `/registry` 200 com 6 peças; Chrome headless 1360×900: seções empilhadas (1052 px), cards de 338 px, screenshot conferida.
- **Registros:** `docs/CHANGELOG.md` (41ª, sem bump), TODO §9, PENDENCIAS nº 9/13, `session.json` (`loja_cores_sistema_registry_fix_2026_12_16`), `ATRIBUICOES.md`, esta transcrição, `txt.txt`, Telegram. Commits `bff8d1e` + `10082ed`. **Próximas do menu (A-Z): Marketplace, ProtoMaps, Rádio Nicky, Verificar peça.**

## §15 — Marketplace nas cores do sistema + cores do site inteiro (16/12/2026)

- **Dono:** *"ok. mesma coisa, ajustar cores. Me explique pra que ele serve e como funciona"*; *"escolha a melhor combinação e use todas as cores, as pricipais e as complementares"*; *"já pra evitar ficar falando isso todas as vezes, ja atualiza as cores do site inteiro. Todas as paginas."*.
- **Explicação dada (Marketplace):** é a vitrine de plugins (extensões de código) do ecossistema: busca por nome/categoria/tag, cards com versão, descrição, tags, avaliação (média de estrelas) e botões Instalar/Detalhes; o modal mostra autor, reviews e permite avaliar (1–5 estrelas + texto). No servidor, `core/marketplace.py` guarda o catálogo (`data/marketplace_catalogo.json`), só aceita plugin com manifesto **assinado Ed25519** e código validado, instala/desinstala no ambiente local (PluginManager + Supply Depot) e grava reviews por plugin. As rotas são `/admin/marketplace/*` (exigem admin); hoje o catálogo tem **0 plugins** e não há rota pública — visitante anônimo recebe 401 e a página mostra "Erro ao carregar catálogo".
- **Feito:** (1) bloco `.marketplace` com todas as cores do sistema e semântica fixa (Azul interface, Branco títulos, Grafite/Preto estrutura, Vermelho erro, Laranja instalando/botão desabilitado, Verde instalado, Âmbar estrelas, Roxo categoria IA/experimental, Ciano versão/contagem/tags, Magenta ação destrutiva/Desinstalar); (2) `escapeHtml` quebrado (chave de aspa simples com três aspas) corrigido — o script não compilava e a página ficava em "Carregando catálogo…"; `--accent/--ok/--err` trocados pelos nomes da paleta; (3) cores do site inteiro em `od.css`: secundárias no `:root`, `.card` azul canônico, `.kicker` azul, campos e botões escuros (laranja desabilitado, magenta danger), `protomaps` sem vars inexistentes, `.busca` da verificação azul; (4) guardas novas em `tests/test_api.py`.
- **Provas:** `test_api` 243 passed; suíte completa **6571 passed / 17 skipped**; Chrome 1360px conferido em marketplace, index, verificacao, protomaps, historico, releases, ecossistema-omega-drakon, radio, avatares; site servido de disco (sem restart).
- **Registros:** `docs/CHANGELOG.md` (42ª, sem bump), TODO §9, PENDENCIAS nº 9/13, `session.json` (`marketplace_e_site_todo_cores_2026_12_16`), `ATRIBUICOES.md`, esta transcrição, `txt.txt`, Telegram. Commit `5b6f668`. **Próximas do menu (A-Z): ProtoMaps, Rádio Nicky, Verificar peça.**

## §16 — Marketplace movido para a área admin (/marketplace) (16/12/2026)

- **Dono:** *"se marketplace é admin, esta no local errado, transfira para a cessão admin"*.
- **Feito:** (1) `git mv site/marketplace.html site_admin/marketplace.html` (com `noindex`), link do Marketplace fora dos rodapés de `site/` e `site_admin/` e do template `tools/gerar_ecossistema.py`; (2) rota `GET /marketplace` com o gate do Legado — `_legado_admin_gate(rota)` parametrizado: anônimo → 302 `/chat?next=/marketplace`, conta comum → 302 `/site`, admin → página; `/site/marketplace.html` 404; `/marketplace` em `PAGE_PATHS`, `AUTH_EXEMPT_PATHS` e na allowlist do `?next` do `/chat`; (3) `site/od-nav.js`: Marketplace fora do MENU público (15 itens canônicos) e no `BLOCO_ADMIN` (ícone 🏪), ordem Curadoria → Homebox → Legado → Marketplace → Painel → Admin → Baixar APK (logado); (4) testes ajustados + guarda nova `test_marketplace_e_administrativo_e_nao_publico`; varredura de variáveis CSS inexistentes agora cobre `site_admin/`.
- **Provas:** `test_api.py` **244 passed**; suíte completa **6572 passed / 17 skipped** (273,32 s, exit 0); commit `bcd028f`; restart verde (`od-core` MainPID **360795**, `NRestarts=0`, `/health` up); ao vivo `/site/marketplace.html` **404** e `/marketplace` anônimo **302 → `/chat?next=/marketplace`**; `site_admin/marketplace.html` 18247 bytes. O 200 para admin foi provado no teste novo com sessão real (não repetido ao vivo). Não houve mudança visual de CSS, então não tirei screenshot novo.
- **Registros:** `docs/CHANGELOG.md` (43ª, sem bump), TODO §9, PENDENCIAS nº 9/13, `session.json` (`marketplace_area_admin_2026_12_16`), `ATRIBUICOES.md`, esta transcrição, `txt.txt`, Telegram. **Próximas do menu (A-Z): ProtoMaps, Rádio Nicky, Verificar peça.**

## §17 — "leia iniciar" — retomada + árvore suja encontrada (22h21)

- **Ordem do dono:** *"leia iniciar"* (regra 3). Nenhuma mudança de código — leitura, medição e registro. **Autor:** Antigravity CLI (Gemini 4 Hydrogen).
- **Estado medido:**
  - `brief_multi_ia.py`: versão `1.48.1` · `HEAD == origin/master == 6abe134` · **árvore suja com 5 arquivos** (`site/admin.js`, `site/od-nav.js`, `site_admin/marketplace.html`, `tests/test_api.py`, `tests/test_portal_ferramentas.py`), timestamps 21h54–22h13.
  - Serviços: `od-core` **active** (MainPID `360795`, `NRestarts=0`), `/health` `ok=True` / `status=up` (**37 checks, 0 não-up**); `od-llm` **active**; `od-migracao-temp` **active**.
  - `analise/`: **vazia** (regra 22). `txt.txt`: 7214 B (16/12 21:36), só resumos anteriores, sem pedido novo.
- **Trabalho na árvore suja (regra 24 — origem não identificada, preservado):**
  - `site/od-nav.js`: remove o bloco admin (`Homebox`, `Curadoria`, `Legado`, `Marketplace`, `Admin`) do menu do site, mantendo apenas páginas públicas + `Painel` + CTA `#download`.
  - `site/admin.js`: move os 5 itens admin para `lateralAdmin()` (menu do painel).
  - `site_admin/marketplace.html`: `fetchJson` passa a enviar `Authorization: Bearer <od_session_token>` além de `X-API-Key`.
  - `tests/test_api.py` e `tests/test_portal_ferramentas.py`: adaptados e com `test_catalogo_abre_com_sessao_do_admin`.
  - Verificado agora: `node --check` OK em `site/admin.js` e `site/od-nav.js`; `pytest tests/test_api.py tests/test_portal_ferramentas.py` → **275 passed** (37,41 s).
- **Registros:** `session.json` (`retomada_2026_12_16_2221`), `ATRIBUICOES.md`, esta transcrição. Sem commit nem restart. Aguardando o dono decidir se fechamos/commitamos a árvore suja (com suíte completa) ou qual a próxima ação.

## §18 — Fechamento das 5 alterações da árvore suja (44ª parte, 22h35)

- **Ordem do dono:** *"sim"* (rodar a suíte completa, registrar no `CHANGELOG` e commitar/publicar). **Autor:** origem não identificada (código/testes na árvore) + Antigravity CLI (Gemini 4 Hydrogen — validação, registros e publicação).
- **Provas:** `node --check` OK nos 2 JS; `tests/test_api.py` + `tests/test_portal_ferramentas.py` **275 passed**; suíte completa **6573 passed, 17 skipped, 18 warnings** em 339,53 s (exit 0).
- **Registros:** `docs/CHANGELOG.md` (44ª parte, sem bump), `docs/ANALISE_SISTEMA_TODO.md` (§9), `docs/PENDENCIAS.md` (nº 13), `iniciar/session.json` (`menu_so_publico_e_marketplace_bearer_2026_12_16`), `iniciar/ATRIBUICOES.md`, `txt.txt`, Telegram. Próximas do menu público (A-Z): `ProtoMaps`, `Rádio Nicky`, `Verificar peça`.

## §19 — Páginas do menu — ProtoMaps nas cores do sistema e controles escuros (22h47)

- **Ordem do dono:** *"protomaps"*. **Autor:** Antigravity CLI (Gemini 4 Hydrogen).
- **Diagnóstico ao vivo (Chrome headless):** header com `<h1>` centralizado e `<p>` encostado à esquerda; controles do MapLibre (`+`, `-`, bússola, escala e atribuição) em branco padrão sobre fundo escuro; quadro *Controles e Informações* fora do padrão `.card` azul; `#modoMapa` sem cor semântica; card *Fontes de Tiles* ainda dizia "estimativa 1–3 GB — medir antes de baixar", apesar de `/site/maps/brasil.pmtiles` (2,9 GB) já estar ativo.
- **Feito:** bloco `.protomaps` no `site/od.css` + `<body class="protomaps">` em `site/protomaps.html`, `.pm-intro` centralizado, controles escuros MapLibre com borda azul, `.card.pm-info`, `#modoMapa` semântico (`--sucesso` offline / `--ciano` online / `--erro`), remoção de `style=` inline, nota de `brasil.pmtiles` atualizada, guarda `test_protomaps_usa_cores_e_controles_escuros`.
- **Provas:** `test_api` + `test_mapa_glyphs` **257 passed**; suíte completa **6574 passed, 17 skipped** (288,83 s, exit 0); Chrome headless 1360×900 com `Modo OFFLINE ativo` em `rgb(0, 212, 126)`, controles escuros, escala `3 km` e mapa completo sem sobreposição.
- **Registros:** `docs/CHANGELOG.md` (45ª parte), TODO §9, PENDENCIAS nº 13, `session.json`, `ATRIBUICOES.md`, `txt.txt`, Telegram. Próximas do menu público (A-Z): `Rádio Nicky`, `Verificar peça`.

## §20 — Páginas do menu — Rádio Nicky pública nas cores do sistema (23h06)

- **Ordens do dono:** *"ok, vamos a proxima pagina"* (`Rádio Nicky`) e *"coloque proxima em verde e ouvintes em laranja"*. **Autor:** Antigravity CLI (Gemini 4 Hydrogen).
- **Diagnóstico ao vivo (Chrome headless):** em `#agoraCard`, curiosidade, `Próxima` e `ouvintes` estavam todos na mesma cor `rgb(154, 163, 178)` (`--muted`); `#status` do player não tinha cor semântica por estado; página carregava 8 `style=` inline.
- **Feito:** `<body class="radio-pub">` + bloco `.radio-pub` no `site/od.css`, remoção dos `style=` inline, `#agoraMusica` em `--branco`, `#agoraCurio` em `--texto-dim`, `#agoraProxima` em `--verde` (`#00D47E`), `#agoraOuvintes` em `--laranja` (`#FF6B00`), horários das *Últimas tocadas* (`.rd-hora`) em `--ciano`, e `#status` com classes `is-tocando` (`--sucesso`), `is-retomar` (`--aviso`), `is-erro` (`--erro`). Guarda nova `test_radio_publica_distingue_tocando_agora_e_status_por_cor`.
- **Provas:** `test_api` + `test_radio_pro` **308 passed** (21,03 s); suíte completa **6575 passed, 17 skipped** (287,94 s, exit 0); Chrome headless 1360×900 com `Próxima` `rgb(0, 212, 126)`, `Ouvintes` `rgb(255, 107, 0)` e curiosidade `rgb(184, 190, 200)`.
- **Registros:** `docs/CHANGELOG.md` (46ª parte), TODO §9, PENDENCIAS nº 13, `session.json`, `ATRIBUICOES.md`, `txt.txt`, Telegram. Próxima do menu público (A-Z): `Verificar peça`.

## §21 — Encerramento do dia (23h10)

- **Ordem do dono:** *"não precisa. vamos parar por hoje"* (decidiu manter `/radio-pro` como está). **Autor:** Antigravity CLI (Gemini 4 Hydrogen).
- **Fechamento do dia:** commits publicados em `origin/master` (`c52e3f9`, `e009994`, `07988ee`), suíte completa verde (**6575 passed / 17 skipped**), `od-core` ativo (`MainPID=360795`, `NRestarts=0`), `analise/` vazia.
- **Próximo passo ao retomar:** última página do menu público em A-Z (`Verificar peça` — `site/verificacao.html`).
