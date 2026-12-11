# Conversa Omega Drakon — 11/12/2026

> Sessão de retomada por checkpoint (regra 3).
> Autor: **OpenCode (MiMo)** — MiMo-V2.6-Flash Free.

## 1. Retomada — estado medido (01:02)

Pedido do dono: **"leia iniciar"** — `iniciar/session.json` + `iniciar/`
recentes lidos antes de assumir contexto (regra 3).

- `HEAD == origin/master == 1015d00`, árvore limpa (`git status` vazio);
- boot **11 h** desde 10/12 13:52 (desligamento para troca do cabo da HD de
  mídias; `reboot-required` zerado);
- `od-core` **active**, `/health` **up com todos os checks up** — nenhum
  `degraded` (nem `os_updater`, que saiu de `degraded` no boot);
- `od-llm` active; **migração de Filmes** ativa (transiente, MainPID 11090,
  desde 10/12 13:56, 11 h);
- **19 containers** `Up 11 hours` (incl. `od-homebox`, `od-stirling-pdf`
  healthy, `od-ntfy`);
- `txt.txt` (4070 B, 10/12 14:57) = colagem do dono com a tela de
  **configurações do app OmegaDrakon no Facebook** (Passo 4 da Meta).
  **Sem pedido novo** dele depois do fim de turno de 10/12.

## 2. Onde paramos (10/12, §13)

- Turno fechado: pendência **nº 4 validada E2E** no celular, limpeza da
  `analise/` (6 pendências fechadas), HD Backups identificada e inventariada
  (68.136 arquivos / 452 GB), raiz do repo limpa.
- **6 pendências abertas** (`docs/PENDENCIAS.md`, regra 32): nº 3, 6, 7, 8 em
  ordem de antiguidade; **nº 1 (vigia) e nº 5 (Meta/WhatsApp) no fim da fila**
  por ordem do dono.
- Sugerido para o próximo turno: **nº 6 — Stirling-pdf no auto-estacionar**
  (ligar o access log do Jetty, exige **recriar o container** = estado
  externo → ordem explícita, regra 7/26).

## 3. Pendências do dono (sem prazo)

- Rotacionar chaves OpenRouter/NVIDIA nas consoles (decisão 10/12: manter por
  agora).
- Informar a **senha do Facebook** para liberar o App secret (nº 5) — a
  colagem no `txt.txt` é a tela de configurações do app, onde esse valor
  aparece.
- Cadastrar no Homebox o que entrar da Fase Nicky quando a compra chegar
  (nº 3 repactuada).

---

## §4 — Pendência nº 6 executada: Stirling no auto-estacionar (~01h30)

**Pedido do dono:** *"numero 6 mesmo, stirling"* — ordem explícita para
recriar o container (estado externo, o que a pendência exigia).

### O que a pendência pedia

Ligar o access log do Jetty do `stirling-pdf` para ele entrar no
auto-estacionar (`tools/monitor/ociosidade.py`, 24 h sem uso → `docker compose
stop` + aviso no Telegram + botão Religar no `/admin`). É o maior consumidor
de RAM: **~850–880 MiB**.

### Sandbox antes do sistema real (regra 10)

Container descartável com a mesma imagem `2.13.1` e as envs novas, medindo o
contrato antes de tocar no produção:

1. **Sem `filename` o Spring 4 manda para `System.err`** (descrição da própria
   propriedade) — se misturaria ao ruído de aplicação no `stdout`
   (cleanup a cada 30 min, resource monitor) e passaria por "uso".
   Solução: arquivo no volume `/logs`, que o ociosidade lê.
2. **Jetty 12.1 recusa o formato antigo:** `%b` → `Unsupported code %b`
   (exceção real na sandbox). O padrão deles é
   `%{client}a - %u %t "%r" %s %O "%{Referer}i" "%{User-Agent}i"` — e `%h`
   também não existe mais.
3. **Sem `%{User-Agent}i` a sonda do OD contaria como uso** e nada
   estacionaria.

### Dois defeitos medidos no próprio mecanismo (regra 25, corrigidos no turno)

- **`min(ultimo_uso, start)`** no `ciclo`: a janela do `docker logs --since`
  voltava até o **start** a cada 15 min, e as **linhas de boot** do container
  (entrypoint do nginx, banner do flatnotes) contavam como uso →
  `ultimo_uso = agora` para sempre → **journal mostrava `uso` a cada ciclo e
  NENHUMA ferramenta estacionava em produção**. Corrigido para `max(...)`
  (a janela começa no último uso real; religar continua zera a contagem).
- **Healthcheck interno do Stirling:** `curl localhost:8080/api/v1/info/status`
  a cada 30 s cai no access log vindo de `[0:0:0:0:0:0:0:1]` com UA
  `curl/8.5.0` — sem filtrar, ele nunca estacionaria mesmo com o log ligado.
  Agora a **origem interna** (`::1`, `[0:0:0:0:0:0:0:1]`, `127.0.0.1`) não
  conta como uso. Dos9 candidatos, só o Stirling tem healthcheck que cai no
  log (medido em todos).

### Entrega e provas

- `docker/tools-compose.yaml`: 3 envs no `stirling-pdf` (comentadas com as 3
  pegadinhas).
- `tools/monitor/ociosidade.py`: `CANDIDATOS_PADRAO` += `stirling-pdf`;
  `ARQUIVO_LOG` (leitor por arquivo com filtro temporal por data do `%t`,
  mês lido por mapa — sem `strptime %b`, que depende do locale); correção
  `min`→`max`; filtro de origem interna.
- **Testes: 31 → 40 passed** (`test_ociosidade.py`) — regressão da janela,
  boot que não zera o relógio, arquivo de acesso (data/filtro/sonda),
  arquivo apagado nunca estaciona, healthcheck, candidato padrão.
  **Gate completo: 6535 passed / 17 skipped / 0 failed** (288,92 s).
- **Ao vivo:** container recriado com as envs (`Up … healthy`, HTTP 200);
  `curl` real gerando linha com UA no `/logs/access.log`; ciclo real com as
  **4 ferramentas `ociosa`** (antes: 3 em `uso` eterno); **ensaio de
  estacionar `estacionada=True` + container `Exited (0)`**; religado em
  seguida (`healthy`, HTTP 200); sandbox removida.
- `docs/CHANGELOG.md` 13ª parte (sem bump), TODO §9 `[x]`, `PENDENCIAS.md`
  **5 abertas**, `README_VERSAO.md`, ATRIBUICOES, session.json, Telegram.

---

## §5 — Comparação site × app: o site está mesmo embaralhado (~01h50)

**Pedido do dono:** *"7 faça uma comparação do que existe nos dois. acho que
ainda temos muito o que fazer, estou achando o site bem embaralhado"*.

**Como foi feito:** varredura das 16 páginas de `site/` (agente explore,
muito minucioso) + mapeamento das 10 abas do app, das 163 rotas do
servidor e das páginas HTML embutidas no `server.py`. Nada foi alterado.

### Os dois lados (números)

- **Site:** 16 páginas em `site/` — 1 landing (`index`), 5 fichas
  `ecossistema-*`, `avatares`, `historico`, `legado`, `loja`, `verificacao`,
  `protomaps`, `radio`, `radio-pro`, `marketplace`, `teste-tema`.
  Dessas, **13 são HTML estático/leitura** e 5 funcionais (loja,
  verificação, protomaps, rádio, rádio-pro, marketplace = 6, contando).
- **App:** 10 abas (Chat, Ações, Painel, Rádio, Verificar, Status,
  Downloads, Tarefas, Casa, Config) + 5 telas internas (Curadoria,
  Marketplace, Conteúdo, Foto→peça, Login). A aba **Conteúdo** é um índice
  de **9 páginas do site** abertas dentro do app.
- **O "site" do navegador é maior que a pasta `site/`:** `/chat`,
  `/dashboard` e `/admin` são HTML **embutido no `server.py`** (11.345
  linhas) — o admin tem dezenas de seções.

### Diagnóstico do "embaralhado" (evidência medida)

1. **16 páginas → 11 menus diferentes** (medido): index tem 15 itens,
   `radio-pro` 4, `teste-tema` 3, `legado` nenhum; e até a **ordem** dos
   mesmos itens difere entre páginas.
2. **4 páginas órfãs** (25% do site): `marketplace.html` (só entrada morta
   no `od-nav.js`), `legado.html` (só o app abre), `teste-tema.html`
   (página de teste) e `radio-pro.html` por nome.
3. **O index é hub incompleto:** não lista marketplace, legado, radio-pro
   nem as 5 `ecossistema-*`; o rodapé dele omite a Rádio que o menu dele
   mesmo tem.
4. **4 formas de rodapé, 3 estruturas de layout, 3 padrões de `<title>`,
   3 valores de versão** (`v1.48.1` real, `v1.44.0` no marketplace,
   `v1.32.0` no teste-tema).
5. **`legado.html` roda um design system paralelo** (fonte `Inter` que
   nem é importada, CSS próprio de 55 linhas), com **link morto**
   (`/site/legado_consolidado.md` não existe) e **botão ↑ quebrado**
   (`display:none` inline vence).
6. **Duas gerações de código:** 0 atributos `style` inline nas 7 páginas
   antigas × **58/59** em `marketplace`/`radio-pro`.
7. **`radio-pro.html` sozinha têm 1328 linhas = 25% do site inteiro.**
8. A desordem é **conhecida e aceita**: `od-nav.js:13` ("o HTML do menu já
   se duplicou uma vez"), `od-nav.js:269` ("menus divergem de propósito"),
   `test_api.py:2168` existe só para conter a divergência.
9. **O app é hoje o melhor navegador das páginas do site** — o
   `ConteudoScreen` tem índice canônico de 9 páginas; o site não tem
   índice equivalente.

### O que existe de um lado e não do outro

- **Só no site:** landing institucional, `legado`, `loja` (vitrine de
  peças), as 5 `ecossistema-*`, `avatares`, `historico` (o app lê tudo
  isso pela aba Conteúdo, então na prática só a **loja** e a **landing**
  são exclusivas de navegador).
- **Só no app:** Ações, Tarefas, Casa, Downloads, Status, Curadoria,
  Config (o dono tem no `/admin`, mas o usuário comum não tem no site).
- **Duplicados nos dois:** Chat, Painel, Rádio (Ao vivo + Quarentena),
  Verificar, Marketplace.

### Plano proposto (aguardando ordem — regra 26)

1. **Índice único do site:** o `od-nav.js` já clona/injeta menu — fazer o
   `nav-panel` ser gerado a partir de **uma só fonte** e apagar os 11 HTMLs
   de menu duplicados (resolve item 1 e 3 de uma vez).
2. **Fechar órfãs:** `marketplace` entra no menu; `legado` vira item do
   menu (ou seção do index); `teste-tema.html` sai de `site/` (é teste).
3. **Unificar rodapé/título/versão** (uma constante de versão, que o chip
   vivo já corrige em runtime — parar de escrever à mão).
4. **Consertar `legado.html`** (fonte, link morto, botão ↑) — ou migrar
   para o design system comum.
5. Opcional (decisão dele): reduzir `radio-pro` (25% do site) e decidir
   se as 5 `ecossistema-*` viram 1 página com seções.

---

## §6 — Site reorganizado: fases 1+2+3 executadas (~02h15)

**Pedido do dono:** depois da comparação (§5), ele escolheu no menu de
opções: **"Fases 1+2+3 primeiro (Recomendado)"** — reorganizar o site.

### O que foi feito

**Fase 1 — menu único (a raiz do "embaralhado"):**
- `site/od-nav.js` ganhou a **seção 0** com o `MENU` canônico (17 itens)
  e o `menuMontar()`: o painel ⋮ é **gerado**, não copiado. Âncoras
  `#anc` na landing e `/site#anc` em qualquer outra página.
- As **15 páginas** de `site/` perderam o bloco HTML do menu — hoje só
  guardam `<div class="nav-panel" id="navPanel"></div>` **vazio**.
  (Sem JS o menu já não funcionava antes: o painel era oculto e só o
  `od-nav.js` abria — nada se perdeu.)
- Ícone 📜 novo para `/site/legado.html`; `acessoInserir` ganhou fallback
  para `a[href="/site#download"]` (o CTA canônico fora da landing).

**Fase 2 — órfãs fechadas:**
- Marketplace e Legado entraram no menu (antes: nenhuma página linkava
  as duas).
- `site/teste-tema.html` → **`tests/fixtures/teste-tema.html`** (era
  página de teste órfã; ao vivo agora devolve **404**).

**Fase 3 — rodapé, título e versão unificados:**
- **UM rodapé byte a byte** em todas (menos `legado`, fase 4): fonte
  compartilhada = `RODAPE` do `tools/gerar_ecossistema.py`. Loja e
  Verificação perderam o `footer.rodape` — classe que **nem existia no
  `od.css`** (rodapé da loja era HTML cru sem estilo); Marketplace ganhou
  rodapé; CSS morto removido do verificação.
- **`<title>` com padrão único** terminado em `— Omega Drakon` (antes:
  3 padrões; 5 seguíam `Omega Drakon · X`, 3 caixa-alta, outras sem
  marca).
- **Versão escrita uma só:** badge do marketplace `v1.44.0` → `v1.48.1`
  (o chip vivo já corrigia em runtime; o estático mentia offline).

### Guardas novas (teste = contrato)

1. `test_menu_unico_gerado_e_icones_cobrem_tudo` — MENU no JS com as
   órfãs, **zero link estático** voltando, ícone real p/ todo href
   (o teste antigo só *documentava* a divergência: "os menus JÁ
   divergem" — virou trava).
2. `test_menu_canonico_preenche_o_painel_vazio` — harness de node com o
   painel **vazio** + `location`: landing monta `#anc`, subpágina monta
   `/site#anc`, 18 itens sem duplicar, barra lateral clona.
3. `TestSiteUnificado` — título, badge de versão único e rodapé idêntico
   em todas as páginas.

### Provas

- `test_api.py` + `test_tools_diversos_cobertura.py`: **265 passed**;
  `node --check site/od-nav.js` ok.
- Gerador regenerou as 5 `ecossistema-*` **byte a byte igual** à
  transformação (diff vazio = fonte única confirmada).
- **Ao vivo (`:8000`, servidor lê do repo):** `/site` e `/site/radio.html`
  com contêiner vazio + rodapé canônico + título novo;
  `/site/teste-tema.html` → **404**; `/site/legado.html` → 200.
- Gate completo: **6539 passed / 17 skipped / 0 failed (293,34 s)**.

### Ficam (só com ordem dele — regra 26)

- **Fase 4:** consertar `legado.html` — fonte `Inter` não importada,
  link morto `/site/legado_consolidado.md`, botão ↑ vencido por
  `display:none`, e ganhar o menu (única página sem contêiner).
- **Fase 5 (opcional):** reduzir `radio-pro.html` (1328 linhas = 25% do
  site) e decidir se as 5 `ecossistema-*` viram 1 página com seções.
