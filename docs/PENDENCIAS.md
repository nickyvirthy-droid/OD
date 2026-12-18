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

## Abertas (8)

> **Ordem de execução (13/12):** por antiguidade, com **duas exceções do
> dono**: nº 1 (vigia) e nº 5 (WhatsApp/Meta) vão **para o fim da fila** —
> as duas estão travadas em algo dele (senha do Facebook / outro aparelho).
> **nº 3 repactuada 10/12:** o **dono cadastra no Homebox quando a compra
> chegar** e o assistente verifica se dá para prosseguir.
> **nº 9 (12/12):** modo "uma página por vez" — home e menu lateral entregues;
> **nº 10–13 (13/12):** cores do sistema, menu alfabético, páginas órfãs,
> continuação uma-por-vez; **nº 14–17 (13/12):** tipos de usuário,
> auto-atualização, propostas de melhoria, filmes transformados.
> **Bloco 11→17 FECHADO em 14→15/12** (ordem do dono: "fecha você mesmo") —
> os 6 itens saíram: nº 11, 12, 14, 15, 16 e 17 (o nº 15 com o **CI verde
> provado no run #1006**, commit `8896d54`).
> **nº 18 (15/12):** **Kaggle** (treino do encoder do RAG) — entrou por ordem
> do dono *"guarde essas informações no TODO, vamos implementar isso com mais
> tempo no futuro"*; fica **no fim da fila**, esperando conta/token/OK dele.

| # | Entrou em | Pendência | Tipo | Onde está o detalhe |
|---|---|---|---|---|
| 3 | 21/11 | **Inventário, próximo passo:** acrescentar ao Homebox o que entra da Fase Nicky (cabos, inversor, painel, casa 24 V) | software (depende do dono informar) | TODO §Inventário |
| 7 | 02/12 | **App com todas as opções do site** — 3 sub-itens feitos, falta o dono dizer o que ainda falta | decisão do dono | TODO §9 |
| 8 | 07/12 | **Jellyfin: servidor de vídeos da casa** — bloqueado na definição das bibliotecas | decisão do dono | TODO §9 |
| 9 | 12/12 | **Site ainda confuso — modo "uma página por vez"** — home (index) **ENTREGUE 12/12** (4 grupos + duplicidades frase a frase, prévia aprovada) e **menu lateral reordenado** (âncoras da home na ordem da página, outras páginas abaixo; os rótulos de grupo saíram no mesmo turno por pedido dele — CHANGELOG 16ª+17ª+18ª); **15/12: `historico` ENTREGUE (opção 1)** — 85 releases em `site/releases.html`, `historico.html` com 5 fases + botão e a análise AIML aberta em `site/analise_aiml_nicky.html` (layout do site, charset utf-8) sem caminhos do servidor; **15/12: `avatares` apontada** — 3 prévias recusadas pelo dono (15/12: "não gostei de nenhum dos tres, mantem o atual. vou falar o que muda") — prévias removidas, `avatares.html` mantido (só com a seção Elencos já removida); **ajustes FEITOS 15/12 e confirmados pelo dono 18/12** (*"avatares já foi mudado"* — rótulo "Da conversa de criação" → "Da Criação" nas 7 fichas, `f4c8b7d`; parágrafo final removido, `7498d88`; cores do sistema, `2de8d05`); **16/12: `loja` ENTREGUE** (cores do sistema: bloco `.loja` no `od.css` com Azul Elétrico e Verde Sistema; causa do "Catálogo indisponível" corrigida: `colecao_de_peca` com nome fora da regra devolvia ValueError e derrubava `GET /registry` — 41ª parte); **16/12: `marketplace` ENTREGUE** e **cores do site inteiro** aplicadas em todas as páginas (`.card` azul canônico, `.kicker`, campos e botões escuros, secundárias no `:root`; 42ª parte); **Marketplace movido para a área admin** (`/marketplace`, `site_admin/marketplace.html`, 43ª parte); falta apontar a próxima e a fase 5 (`radio-pro` + 5 `ecossistema-*`) continua só com ordem dele | decisão do dono | TODO §9 (item "Site ainda confuso") |
| 13 | 13/12 | **Seguir plano "uma página por vez"** — continuar fase 4: ele aponta a próxima página candidata (`historico`, `avatares`, `ecossistema-systems`, `radio-pro`); fase 5 (`radio-pro` + 5 `ecossistema-*`) só com ordem nova (regra 26). **15/12: `historico` entregue** (releases em página própria) · **16/12: menu A-Z + `radio-pro` + `Chat` (fonte + paleta + frame, 38ª) + `Legado` administrativo (/legado, gate admin) e Inter auto-hospedada (39ª) entregues; **Loja entregue 16/12 (cores do sistema + correção do /registry 500, 41ª); Marketplace entregue 16/12 (cores do sistema com todas as principais e complementares + escapeHtml do JS corrigido, 42ª), movido para a área admin em `/marketplace` (43ª) e com Bearer da sessão corrigido (44ª); menu do site separado de vez do admin (44ª: itens admin vivem só no menu do painel `site/admin.js`, site exibe só públicas + Painel); **ProtoMaps entregue 16/12** (45ª: controles MapLibre no tema escuro, header alinhado, card canônico e `#modoMapa` semântico); **Rádio Nicky pública entregue 16/12** (46ª: bloco `.radio-pub`, `Próxima` em verde, `Ouvintes` em laranja, `#status` semântico); cores aplicadas no site inteiro em todas as páginas (od.css global); **Verificar peça ENTREGUE 18/12** (47ª: fonte única no `od.css`, 9 `style=` inline → classes, 12 `style.display` do JS → `classList`, guarda nova) — **menu público em A-Z completo**; próxima só com ordem dele (avatares **fechada** — ajustes confirmados por ele 18/12; fase 5 com os 5 `ecossistema-*` sob ordem dele). **18/12: fase 5 ABERTA na pergunta** — `ecossistema-omega-drakon` **ENTREGUE** (48ª: card morto → link, seção *As Cinco Frentes* com chips nas 5 páginas, gerador sincronizado com o disco + 2 guardas); **18/12: `ecossistema-systems` ENTREGUE** (49ª: os 5 fatos que só a home tinha, redigidos sem cópia literal para não derrubar a guarda de frases + guarda nova); **18/12: `ecossistema-fab` ENTREGUE** (50ª: intro com "gravado com o selo OD" + formato `OD-[CATEGORIA]-[ANO]-[SEQ]` no card Laser + guarda nova); **18/12: `ecossistema-living-systems` DIAGNOSTICADA SEM MUDANÇA** (0 lacunas — opção A do dono, nada mudou); **falta 1 `ecossistema-*` (Nicoly Valentina) e `radio-pro`, só com ordem dele** | decisão do dono | TODO §9 (item "Site ainda confuso") |
| 1 | 12/11 | **Comunicação: segundo nó de verdade** — avisar quando o *servidor* cair (vigia em outro aparelho) e decidir o PWA offline. **Canal local `ntfy` ENTREGUE 08/12** (Telegram deixou de ser o único) e **trancado com auth no mesmo dia**; rádio LoRa é compra condicionada. **FIM DA FILA por ordem do dono 10/12** — antes, servidor 100%; Rasp é a escolha (ESP vira sensor); **cadastro no Homebox feito pelo dono 10/12:** `NodeMCU ESP8266` + `Raspberry Pi 3 Model B` *(o "Raspberry Pi 4" era engano — removido, DELETE 204)*; PWA: Funnel do Tailscale já dá HTTPS (decisão: adiar) | software | TODO §Continuidade |
| 5 | 21/11 | **Conexão com a Meta (WhatsApp Cloud API)** — código pronto desde 21/11; app **OmegaDrakon criado 10/12** (App ID 1909348087168551, WhatsApp + Webhooks adicionados), verify token pronto e challenge 200 provado. **FIM DA FILA por ordem do dono 10/12** — travada na **senha do Facebook** para revelar o App secret (não achada em cofre nem no Google Gerenciador; caminhos: autofill do celular ou redefinir) e depois faltam os 3 valores no `.env` | credencial do dono | TODO §9 + `txt.txt` |
| 18 | 15/12 | **Kaggle como máquina de treino** (2× T4 grátis, ~30 h/semana) para trocar o hash de 256 dim do RAG por encoder multilíngue treinado — plano em 4 fases com gate `recall@5 > 93%` / `MRR > 0,889`. **Guardado a pedido do dono:** *"vamos implementar isso com mais tempo no futuro"* | decisão do dono (conta + token + OK de privacidade) | TODO §Kaggle |

## Fechadas recentemente (para não reabrir por engano)

| Saiu em | Item | Como terminou |
|---|---|---|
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
| 08/12 | Backup fora da máquina (12/11) | software provado; falta mídia física → **compra** (`docs/COMPRAS.md` #3) |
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
