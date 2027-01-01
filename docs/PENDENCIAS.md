# Pendências abertas — lista viva

> **Regra 32 (08/12/2026):** esta é a **lista canônica** de pendências, em ordem
> de antiguidade. Pedir "as pendências" **é ler este arquivo**, não refazer a
> pesquisa: a data de entrada foi medida **uma vez** (`git blame` das linhas
> `- [ ]` do `docs/ANALISE_SISTEMA_TODO.md`, HEAD `5da0135` + fechamentos
> seguintes) e a lista é **atualizada no mesmo turno** em que um item abre ou
> fecha. Não se recalcula o histórico inteiro a cada pergunta.
>
> **O que não entra aqui:** compra (regra 31 → `docs/COMPRAS.md`) e o que já
> foi fechado. O detalhe técnico de cada linha continua no TODO, seção indicada.

## Abertas (6)

> **Ordem de execução (13/12):** por antiguidade, com **duas exceções do
> dono**: nº 5 (WhatsApp/Meta) vai **para o fim da fila** (o nº 1, vigia, **FECHOU em 22/12** — ver Fechadas) —
> as duas estão travadas em algo dele (senha do Facebook / outro aparelho).
> **nº 3 repactuada 10/12:** o **dono cadastra no Homebox quando a compra
> chegar** e o assistente verifica se dá para prosseguir.
> **→ VIRou COMPRA em 24/12** (regra 31, opção A escolhida pelo dono):
> plano datado em `docs/COMPRAS.md` #6–9 + gatilho exato no TODO §Inventário
> — ver Fechadas.
> **nº 9 (12/12):** modo "uma página por vez" — home e menu lateral entregues;
> **nº 10–13 (13/12):** cores do sistema, menu alfabético, páginas órfãs,
> continuação uma-por-vez; **nº 14–17 (13/12):** tipos de usuário,
> auto-atualização, propostas de melhoria, filmes transformados.
> **Bloco 11→17 FECHADO em 14→15/12** (ordem do dono: "fecha você mesmo") —
> os 6 itens saíram: nº 11, 12, 14, 15, 16 e 17 (o nº 15 com o **CI verde
> provado no run #1006**, commit `8896d54`).
> **nº 8 (01/01/2027):** por ordem do dono ("nemero 8 tambem depende do termino da migração, vai para o fim") o Jellyfin foi para o **fim da fila** — depende do término da migração Temp→Mídia (medida no turno: 1312 feitos / 83 pendentes, ~2 dias).

> **nº 5 (01/01/2027):** implantado e provado do nosso lado (3 chaves no `.env`, webhook E2E 200/403, 3 mensagens ao vivo) — mas o dono precisou **cadastrar a empresa na Meta e aguarda aprovação (~2 dias)**; por ordem dele o item **voltou para o fim da fila** até poder ser concluído.
> **nº 18 (15/12):** **Kaggle** (treino do encoder do RAG) — entrou por ordem
> do dono *"guarde essas informações no TODO, vamos implementar isso com mais
> tempo no futuro"*; fica **no fim da fila**, esperando conta/token/OK dele.
> **nº 19 (20/12):** **Versão 14 `Omega Drakon`** — entrou por ordem do dono
> *"guarde no TODO e vamos para o próximo"*; fica no fim da fila, esperando
> os dados dele.
> **nº 20 (20/12):** **Estação meteorológica** — **iniciada em 01/01/2027**
> com os dados da internet que o Home Assistant já recebe
> (`weather.forecast_casa`), no banco do sistema (`public.estacao_leituras`,
> coleta a cada 10 min pelo timer `od-estacao-coletar`, gravando só quando a
> leitura muda), com página `/estacao` (dados + gráficos) ligada ao card do
> tempo; falta a fase dos sensores ESP, que depende do hardware do dono. O
> schema `estacao` antigo continua retirado para backup (nada migrado).
> **nº 21 (20/12):** **Medir velocidade da internet** — possibilidade futura;
> o sistema não mede hoje e o schema `computador` foi retirado para backup.
> **nº 22 (20/12):** **Dados repetidos no banco** — medição feita a pedido do
> dono (*"deve ter dados repetidos no banco"*); ele adiou a verificação
> (*"vou precisar verificar isso mais pra frente"*), fica no fim da fila.
> **→ FECHADA em 22/12** (ordens do dono *"1. investigue sim … c> mesmo do
> 1. 2. pode executar. 3. fusão"*): causa raiz **provada no journal** (3
> requisições do mesmo texto em 1,5s — clientes reenviam, servidor sem
> idempotência) e **fechada com guarda** em `add_interaction` (300s + 64m,
> check+insert sob lock); **59 excedentes removidos** (382 → 323, dump
> antes em `backups/`); **`pessoas` fundida** 105→1 e 107→2 (113 → 111,
> credenciais intactas, 0 órfãos) — CHANGELOG [1.49.29].
> **nº 23 (20/12):** **Cadastro de veículos — terminar depois** (os carros do
> dono): `usuario`/`veiculo` foram para backup; recriar com o modelo certo
> (PK, FK, domínios) **só com ordem dele**.
> **→ FECHADA em 22/12** (ordem do dono *"prossiga"*): schema `veiculo`
> recriado com **11 tabelas** (7 originais + 4 domínios novos), **11 PKs**,
> **14 FKs** (filhas `ON DELETE CASCADE`; `condutor` → `pessoas`; `cor`/`municipio`
> → `auxiliar` — **varchar**, o legado tinha `integer`), **31 CHECKs** em
> `opcionais` com DEFAULT 0, `UNIQUE (placa)`; prova viva (4 violações
> corretas + CASCADE) e **0 linhas** — dono cadastra os carros — CHANGELOG
> [1.49.28].
> **nº 24 (20/12):** **Pool sem rollback — conexões `idle in transaction`** —
> bug medido durante a Opção B (bloqueou DDL em `pessoas` por 7h27); causa
> raiz em `storage/database.py` (`release()` sem `rollback`); correção
> proposta pronta, **falta ordem do dono**.
> **→ FECHADA em 22/12** (ordem do dono *"corrija pool agora"*):
> `rollback()` no `release()` dos dois pools + 5 testes de regressão +
> prova viva (**0 `idle in transaction`** com o `od-core` novo) — CHANGELOG
> 1.49.26.

| # | Entrou em | Pendência | Tipo | Onde está o detalhe |
|---|---|---|---|---|
| 18 | 15/12 | **Kaggle como máquina de treino** (2× T4 grátis, ~30 h/semana) para trocar o hash de 256 dim do RAG por encoder multilíngue treinado — plano em 4 fases com gate `recall@5 > 93%` / `MRR > 0,889`. **Guardado a pedido do dono:** *"vamos implementar isso com mais tempo no futuro"* | decisão do dono (conta + token + OK de privacidade) | TODO §Kaggle |
| 19 | 20/12 | **Versão 14 `Omega Drakon` — popular com as 13 versões + bíblias físicas** (texto, autores reais, 4 campos de livro, estudo e estrutura nova para índices/notas) | decisão do dono (dados das bíblias físicas) | TODO §9 (item "Versão 14 `Omega Drakon`") |
| 20 | 20/12 | **Estação meteorológica — recriar do zero** com os campos certos (schema `estacao` antigo retirado para backup). **01/01/2027 — INICIADA a pedido do dono** (*"pode iniciar criando com os dados da internet e no futuro vamos adicionado os sensores esp"*; fonte = Home Assistant, *"porque pede informação de outra fonte"*): tabela `public.estacao_leituras` criada no PostgreSQL do sistema (id, ts com fuso, sensor, origem internet/esp, temperatura °C, umidade %, vento, chuva, pressão, condição; UNIQUE sensor+ts + índice em ts), leitura de `weather.forecast_casa` por `tools/estacao_coletar.py` no timer `od-estacao-coletar.timer`, **agora a cada 10 min e gravando só quando a leitura muda** (01/01/2027, ordem do dono: "registre apenas mudanças no banco, diminua o tempo de coleta para 10 minutos, mas só grava se for diferente"). **01/01/2027 — PÁGINA:** o card do tempo do painel e do admin leva para `/estacao` (site_admin/estacao.html, gate de sessão), com cards da leitura atual, 4 gráficos SVG (temperatura, umidade, pressão, vento), tabela recente e API `GET /api/estacao/dados`. **Falta:** sensores ESP (porta de entrada pronta: `registrar_leitura_esp`, origem='esp'). | em andamento (internet no ar; falta ESP) | TODO §9 + `docs/ESTACAO_METEOROLOGICA.md` |
| 21 | 20/12 | **Medir velocidade da internet (possibilidade futura)** — o sistema não faz essa medição hoje (só inventário da LAN e latência de serviços locais); schema `computador` antigo retirado para backup | decisão do dono (só com ordem) | TODO §9 (item "Medir velocidade da internet — possibilidade futura") |
| 5 | 21/11 | **Conexão com a Meta (WhatsApp Cloud API)** — código pronto desde 21/11; app **OmegaDrakon criado 10/12** (App ID 1909348087168551, WhatsApp + Webhooks adicionados). **01/01/2027 IMPLANTADO DO NOSSO LADO:** dono escreveu os 3 valores no `txt.txt`, `tools/meta_configurar.py --de-txt --aplicar` validou no Graph (200, número `+1 555-171-2495` Test Number), gravou no `.env` (600), reiniciou o `od-core` e **provou**: health 200 (achado: `/health` exige `X-API-Key` com `auth_all` — sonda corrigida), log `Webhook da Meta (WhatsApp) plugado`, POST 503→**403**; **E2E:** POST assinado com o app secret → **200** (errado → 403), challenge pelo Funnel **200**; token **USER de 60 dias** (expira 02/03/2027). **Falta (2 cliques do dono no painel da Meta):** webhook `https://nicky-server.tail1b1f51.ts.net/webhook/meta` + verify token → *Verify and save* → assinar **messages** → teste de mensagem. **01/01/2027 14h30 — canal provado ao vivo:** 3 mensagens recebidas e 3 respostas geradas (groq/datetime, histórico `meta:5518996066271`), Graph aceitou todos os envios (200 + wamid; envio manual de teste também 200). **Dono conferiu no painel: teve que cadastrar a empresa ("a firma") na Meta e agora aguarda a APROVAÇÃO (pode demorar ~2 dias)** — até lá a entrega das mensagens não acontece. **Por ordem dele, o nº 5 volta para o FINAL da fila até poder ser concluído** (restam: aprovação da Meta → webhook + *Verify and save* → assinar **messages** → teste de mensagem). | aguarda aprovação da Meta (empresa do dono, ~2 dias) | TODO §9 + `docs/META_CONEXAO.md` §9 + CHANGELOG 147ª/148ª |
| 8 | 07/12 | **Jellyfin: servidor de vídeos da casa** — **serviço no ar 24/12** (`od-jellyfin` :8096, `healthy`, leitura `:ro` de Midia+Temp, VAAPI mapeado; ordem dele *"apenas instale o jelly"*) — **falta ele definir as bibliotecas + wizard inicial** — **31/12: medido — 1245 vídeos prontos; 150 pendentes (149 reencode rodando desde 03h45 no ritmo de 30 min; 2 origens corrompidas — Rihanna We Found Love.mp4 (139 KB) e Agente 86 S03Ep22 (VP8, 21 s lidos de 1.463 s)); **31/12: wizard concluído (pt-BR/BR) e 7 bibliotecas criadas com aprovação do dono, par padrão da OD — Filmes, Séries, Documentários, Shows, Clipes, Infantil (Nicoly) e Pessoal (Alex), a partir de /media/midia; scan/indexação em andamento; migração Temp→Mídia termina em ~3 dias (149 reencode + 2 origens corrompidas); **31/12: acesso externo liberado pelo Funnel do Tailscale na porta 10000 (https://nicky-server.tail1b1f51.ts.net:10000, HTTPS, login próprio do Jellyfin com o par padrão da OD) e link "Mídia (Jellyfin)" no menu do painel, abrindo em outra aba.** **31/12: dono conferiu o acesso externo e confirmou que funciona.** Resta a migração Temp→Mídia terminar (147 pendentes, ~3–4 dias) e unir os 251 arquivos `ptN` (61 obras) em arquivo único com `ffmpeg concat -c copy`, depois da migração. **01/01/2027 15h50 — migração medida: 1312 feitos / 83 pendentes** (82 reencode 20 G + 1 remux; unidade `od-migracao-temp` ativa desde 31/12 03h45, ritmo ~1 arquivo/30 min → **~2 dias**). **Por ordem do dono, o nº 8 vai para o FIM da fila** — depende do término da migração. | no fim da fila (depende do fim da migração) | TODO §9 |

## Fechadas recentemente (para não reabrir por engano)

| Saiu em | Item | Como terminou |
|---|---|---|
| 31/12 | **App com todas as opções do site (nº 7)** | **FECHADO 31/12 pelo dono** (*"então conclua o 7, crie o mapa nativo"*): todos os sub-itens no app — Rádio + quarentena, Marketplace, Conteúdo, Loja + início da landing (webview), Área do ouvinte (1.49.33) e o **mapa nativo MapLibre** (1.49.34: `MapaScreen` + `GET /api/mapa/estilo`, PMTiles offline ou raster OSM). Próximas páginas do site continuam pelo padrão webview, só com ordem do dono |
| 31/12 | **Site ainda confuso — modo "uma página por vez" (nº 9)** | **FECHADO 31/12 pelo dono** (*"9 e 13 já concluídos"*): home, menu lateral, `historico`, `avatares`, `loja`, `marketplace`, `radio-pro`, `Chat`, `Legado`, `ProtoMaps`, Rádio pública, Verificar peça e as 5 `ecossistema-*` entregues no plano; nada mais pendente no item (fase 5 e próximas páginas seguem só com ordem dele) |
| 31/12 | **Seguir plano "uma página por vez" (nº 13)** | **FECHADO 31/12 pelo dono** (*"9 e 13 já concluídos"*): fase 4 concluída (menu A-Z, cores do site, páginas apontadas); fase 5 (`radio-pro` + 5 `ecossistema-*`) entregue em 16–18/12; próxima página só com ordem dele |
| 24/12 | **Inventário, próximo passo — Fase Nicky (nº 3, 21/11)** | **VIRou COMPRA 24/12** (regra 31; opção A do estudo, escolhida pelo dono *"implementar agora"*): o plano datado foi movido para **`docs/COMPRAS.md` #6–9** (cabos 16 mm/fusível/terminais **dez/26**, inversor 12 V→127 V 600 W **jan/27**, painel 100 W DIY **fev/27**, materiais da casa 24 V sem data — datas planejadas em 21/11, confirmar com ele) e o gatilho exato ficou no TODO §Inventário: **compra chegou → `homebox_criar` no local *Energia* (tags `energia`/`solar`) → atualizar COMPRAS.md → fechar a linha**. Homebox medido no turno: 29 itens, **0 da Fase Nicky** (nada comprado; inventário segue só com o que o dono tem). Nada alterado no Homebox |
| 22/12 | **Comunicação: segundo nó de verdade + PWA offline (nº 1, 12/11)** | **FECHADO 22/12** (ordens do dono *"a numero 1 … o que falta para fechar?"* → *"ok pwa, habilitar via tailscale mkcert, faça o teste de queda, pode rodar o teste"*): **(a) segundo nó provado EM CAMPO** — `od-core` parado 16:12:29 → vigia do Pi `falhas=1/2` → **`alerta enviado: 3 falhas seguidas` 16:14:58** (`telegram=ok ntfy=ok`, mensagem chegou no Telegram do dono) → religado 16:15:59 → **aviso de volta na hora**; **queda total 3min30s**, jornada ok → falhas → alerta → volta (logs `journalctl -u od-vigia` no Pi, `od-vigia.service` ativo desde 21/12 e sobreviveu ao blecaute). **(b) PWA offline ENTREGUE** — HTTPS já existia (Tailscale Funnel `…ts.net` → 8000, cert público; **mkcert não usado de propósito**: exigiria CA em cada aparelho); criados `site/manifest.json` (standalone, cores canônicas, 3 ícones), `icon-192/512` gerados do logo, `site/sw.js` (cache `od-pwa-v1`, navegação network-first com refúgio, só GET mesma origem), registro no `od-nav.js` só em contexto seguro e `manifest`+`theme-color` no `index.html`. **Prova viva (Chromium headless via CDP):** SW **activated** no escopo `…/site/`, cache com o shell, manifest 200; **rede morta no navegador → página recarregada do cache**. +4 testes (`tests/test_pwa.py`) — CHANGELOG 1.49.31. Fora do escopo, seguem abertos: chave SSH no Pi (espera chave do dono) e LoRa (`COMPRAS.md` #4) |
| 22/12 | **Dados repetidos no banco (nº 22, 20/12)** | **FECHADO 22/12** (ordens do dono *"1. investigue sim … c> mesmo do 1. 2. pode executar. 3. fusão"*): **causa raiz provada** — o servidor grava 1×/requisição (caminhos lidos, retry de nó = 0 em 60 dias), mas os **clientes reenviam o mesmo texto** (chat web WS→REST com a mensagem já enviada; app URI alternativa + `on OdNetworkError`); journal de 08/12 com **3 trace_ids em 1,5s** para o mesmo turno. **Guarda nova:** `add_interaction` idempotente em **300s + 64m** (float4 em `ts`), check+insert sob lock, descarte logado, 3 testes novos. **Limpeza:** dump antes → **59 removidas** (382 → 323, **0 excedentes**). **Fusão:** 105→1 e 107→2 (sobreviventes `conta` com credenciais; campos legados preenchidos; 113 → 111, FK válida, 0 órfãos) — CHANGELOG 1.49.29 |
| 22/12 | **Cadastro de veículos — terminar depois (nº 23, 20/12)** | **FECHADO 22/12** (ordem do dono *"prossiga"*): schema `veiculo` recriado com **11 tabelas** (as 7 do cartão + 4 domínios novos `combustivel`/`marca`/`modelo`/`especietipo`), **11 PKs** (`opcionais` com PK no próprio `veiculo`), **14 FKs** (filhas **ON DELETE CASCADE**; `acidente.condutor` → `pessoas`; `cor` → `auxiliar.cores` e `municipio` → `auxiliar.cidade` — **varchar**, o legado tinha `integer`), **31 CHECKs** `IN (0,1)` com **DEFAULT 0** em `opcionais`, `UNIQUE (placa)`, `marca` das filhas em `text`, índices nas FKs. **Prova viva:** insert com domínios ✓, **4 violações corretas** (FK condutor, CHECK flag, UNIQUE placa, FK cor) ✓, JOIN das 6 tabelas ✓, DELETE com CASCADE ✓ — **0 linhas nas 11** (dono cadastra os carros). Banco: 6 schemas, 90 tabelas — CHANGELOG 1.49.28 |
| 22/12 | **Pool sem rollback — conexões `idle in transaction` (nº 24, 20/12)** | **CORRIGIDO 22/12** (ordem do dono *"corrija pool agora"*): `release()` dos dois pools (`storage/database.py`) agora faz **`rollback()` antes de devolver** (PG: no-op pós-commit; SQLite: `conn.in_transaction → rollback`) e **descarta** a conexão se o rollback falhar. **+5 testes de regressão** (`TestPoolSemTransacaoVazada`, `test_database.py` 34 passed). **Prova viva:** 33 consultas no banco real → 0 `idle in transaction`; `od-core` reiniciado e após 3min31s **0 vazias** (código antigo: 3 em ~5 s), 0 erros de DB. Suíte DB: 251 passed — CHANGELOG 1.49.26 |
| 15/12 | **Atualizar Site e APP com cores primárias e secundárias do sistema (13/12)** | **SITE + PAINEL ENTREGUES 14/12** (tema fixo escuro sem botão, paleta canônica + secundárias em todas as páginas e nas 3 páginas do painel — CHANGELOG 19ª; `--sucesso` virou o Verde Sistema `#00D47E`, UM verde só); **APP ENTREGUE 15/12** (`app/lib/tema.dart` com as 5 canônicas, `main.dart` com um `ThemeData` só, card "Tema" e `services/theme_service.dart` removidos — CHANGELOG 23ª); **APK RECOMPILADO E PUBLICADO 15/12** a pedido do dono: bump de build `1.48.1+2092` → **`1.48.1+2093`** (pubspec, `_APP_VERSION_CODE`, card do site), `build_apk.sh` → 2 APKs conferidos por aapt (`2093`), par anterior em `backups/apk-v1.48.1-2092/`; `flutter analyze` limpo, `flutter test` 298/2, `test_version_policy + test_api` 241 passed — CHANGELOG 24ª |
| 15/12 | **Auto-atualização + CI do GitHub (13/12)** | `core/auto_update.py` **OK** (alvo `indice-rag`, 0 falhas, janela noturna) · `core/os_updater.py` **OK em dry-run** (`server.py:10575`, 6 sucessos; não há `docker compose pull` no repo). **CI vermelho ≥10/12 (30+ runs): 10 testes / 7 causas** corrigidas — `n_jobs` do sklearn novo, skip sem `ffmpeg`, `BASE_MUSICAS` no CI (×2), dump antes do `achar_bin`, root antes do `ensure_runtime`, `agora` injetável no `decidir_ate`, `.apk` gitignored; +3 testes de `coletar()` p/ cobertura. **PROVA FINAL: run #1006 SUCCESS** no commit `8896d54` (job "pytest + compileall + cobertura") — **CI VERDE DEPOIS DE 30+ RUNS** — TODO §Continuidade |
| 14/12 | **`analise/` — chaves MEGA e caixa zerada** | **3 chaves de recuperação MEGA** (22 caracteres, as únicas cópias eram três `.txt` na caixa) → **`.env`** (`MEGA_CHAVE_RECUPERACAO_ALEXPROJETI/NICKYVIRTHY/PROJETIYAHOO`) + **cofre** (allowlist do `vault_env_mirror.py`; 3/3 `gravado+conferiu`). Cópia da caixa conferida item a item na HD (`analise_2026-12-14`, bytes e arquivos iguais) e **`analise/` zerada** — regra do dono de 14/12: *"a pasta analise sempre termina vazia"* — TODO §4 |
| 14/12 | **Menu "Outras páginas" em A-Z (13/12)** | **ENTREGUE:** `site/od-nav.js` com as outras páginas em **ordem alfabética** (Avatares → Chat → Legado → Loja → Marketplace → ProtoMaps → Rádio Nicky → Verificar peça; âncoras da home antes na ordem do index, CTA `#download` por último); painel ⋮ e barra lateral nascem do **mesmo array**. Contrato do teste atualizado — o exemplo de 12/12 (loja/marketplace primeiro) foi superado pela ordem dele de 13/12 — CHANGELOG 20ª |
| 14/12 | **Páginas órfãs (13/12)** | **Medido: 0 órfãs em 15 páginas.** 7 no MENU canônico; 5 `ecossistema-*` + `historico.html` pelo `index.html`; `radio-pro.html` pelo `radio.html` (`/radio-pro` — rota existe, 302→login→200); `/site` = entrada da landing. **Trava nova:** `test_nenhuma_pagina_orfa_todas_tem_entrada` (alcance por MENU ou link de conteúdo; MENU segue curado com 7 — nº 12 era trava por alcance, não por menu) — TODO §9 |
| 14/12 | **Tipos de usuário (13/12)** | **`docs/TIPOS_DE_USUARIO.md`** — os **6 papéis reais** medidos no código: `admin` (dono/`OD_API_KEY`), `familia` (herda `user` + `ha_device_control`), `user` (default), `agent`, `router` e chat `anonymous`; resolvedor `_role()` (server.py), coluna `users.role`, allowlist `("user","familia")`, Security Layer em `mode="strict"`, Telegram com os mesmos papéis. Os chutes da pendência (`guest`, `api`, `scheduler`, `radio_listener`) **não existem** (§6) e faltavam `familia`/`agent`/`router` — TODO §Segurança |
| 14/12 | **Pipeline de sugestões (13/12)** | **Verificado: NÃO existe pipeline de código** (`core/suggestions.py` nem similar — grep no repo inteiro). O mecanismo real é a **regra 21** (`iniciar/RULES.md`): sugestão não escolhida vira checkbox no TODO §"Backlog de sugestões de acompanhamento" — captura ✅ (desde 10/11, 11 itens), versiona ✅ (TODO no git), apresenta ✅, fila informal ✅ (a ordem da lista). Criar código duplicaria a regra — **fecha sem entrega de código** — TODO §DX |
| 14/12 | **Filmes transformados (13/12)** | **100% — 0 pendentes.** `tools/migrar_filmes.py --dry-run` (14/12): *"PLANO: 0 arquivos \| pendentes agora: 0 (feitos: 481)"*; a fonte tem só os 481 marcadores `.migrado` + 2 arquivos que não são filme. Migração (ordem dele 07/12: MKV+h264, remux/reencode) **concluída em 11/12 21:19** ("turno concluído: 64 processados; total já prontos: 481"); unidade `od-migracao-filmes` já encerrou — TODO §9 (Jellyfin) |
| 11/12 | Stirling-pdf no auto-estacionar (02/12) | access log do Jetty **ligado no compose** (`/logs/access.log` com User-Agent) + `stirling-pdf` em `CANDIDATOS_PADRAO`; **2 defeitos corrigidos no próprio mecanismo** (janela no `start` zerando o relógio para sempre; healthcheck interno contando como uso) — `test_ociosidade.py` 40 passed, ensaio ao vivo `estacionada=True` — TODO §9 |
| 10/12 | Chaves de API em claro em `analise/` (08/12) | **3 chaves no cofre** (`CHAVE_NVIDIA_ANALISE_1/2` + `CHAVE_OPENROUTER_ANALISE_1` — a OpenRouter só existia no snapshot `od-2026-12-10_0354`), `.txt` apagados; **resta rotacionar** nas consoles (dono) — TODO §4 |
| 10/12 | Documentos sigilosos fora do projeto (08/12) | laudo + `converted.docx` (4 páginas escaneadas do mesmo laudo) + comprovante IRRF → `~/pendentes_para_hd/documentos_PM_analise_2026-12-10.zip`, destino **pasta PM no HD externo** — TODO §4 |
| 10/12 | Binários Windows 458 MB (08/12) | **~435 MB apagados** (Bambu Studio410 MB + ADB + platform-tools + UAD + XiaomiADB) — downloads públicos — TODO §4 |
| 10/12 | Pacote "Nicky Virthy" 8,8 MB (08/12) | 6 itens únicos → **`docs/marca/`** (versionados) + cópia compactada p/ Backup Externo; zip apagado — TODO §4 |
| 10/12 | Sobras da `analise/` (08/12) | `portas.txt`, recado de17/10, `Sem Parar.txt`, fonte do OpenClaude → `sobras_analise_2026-12-10.zip`; **pasta `analise/` zerada** — TODO §4 |
| 10/12 | Fan art Game of Thrones (08/12) | movida para **`Midia/3D/Laser/Projeti Artes/Game of Thrones/`** (arte para laser) — TODO §4 |
| 10/12 | IA local — reteste do 7B (12/11) | `Q3_K_M -c4096` medido 08/12: p50 54,07 s = **1,23×** o do 3B (critério ≤2× passou), RAM 3,9 GiB; **dono decidiu manter o 3B** (Q3 em disco, pronto) — CHANGELOG 9ª parte |
| 10/12 | APK: foto da peça → identificar → cadastrar no Homebox (21/11) | Fase A (servidor, 08/12) + **Fase B (APK) publicada 10/12** em `1.48.1+2092` — Flutter 305/0, gate 6478/0, CHANGELOG 10ª+11ª partes; **validado E2E no celular do dono 10/12** (2ª rodada: foto anexada de verdade, 0 ERR) |
| 08/12 | Bluetooth / PIN `0000` (11/11) | testado com o celular: falha antes do PIN + `hci0: hardware error 0x2d` → **compra** (`docs/COMPRAS.md` #1) |
| 08/12 | Backup fora da máquina (12/11) | software provado; falta mídia física → **compra** (`docs/COMPRAS.md` #3). **19/12: compra nº 3 fechada** — HD Backups serve de mídia e o backup fora da casa fica no Telegram (riscos aceitos: mesma casa, sem criptografia) |
| 08/12 | Nobreak com USB (12/11) | dono tem o Attiv 1500 VA em uso → **concluído** |
| 08/12 | Portas regeradas (item 12 da lista antiga) | `docs/PORTAS.md` medido em 08/12 |
| 08/12 | Sessão semanal / I1 / pools / VRAM | fechados por medição (ver TODO) |

## Como manter

1. **Fechou?** Remover da tabela e registrar na lista de "fechadas recentemente"
   com a data e o link do que resolveu.
2. **Abriu?** Entra com a data de hoje no fim da tabela (regra 27: novidade no
   fim, nunca na frente).
3. **Virou compra?** Sai daqui e entra em `docs/COMPRAS.md` (regra 31).
4. **Não recalcular:** a coluna "Entrou em" é histórica; só se mede de novo se
   houver suspeita concreta de erro na data.
