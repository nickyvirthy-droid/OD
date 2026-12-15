# Conversa Omega Drakon — 14/12/2026

> Sessão de continuação (regra 3) — retomada da sessão de 12/12.
> Autor: **OpenCode (MiMo)** — MiMo-V2.6-Flash Free.

## 1. Tema do sistema — a ordem dele fecha o diagnóstico de 12/12

Pedido (fechando o ciclo aberto em 12/12, quando entreguei o diagnóstico
das 4 paletas / 86 cores distintas e ele respondeu as 2 perguntas):

- **"olhe a documentação do sistema, la tem as cores, o site não é confiavel"**
- escopo: **"tudo"** (site + painel)
- ordem anterior dele (12/12): **"vamos manter a cor do sistema sem
  ficar mudando de claro para escuro"**

### A documentação que ele apontou (fonte das cores)

- `docs/marca/manual_de_identidade_omega_drakon.md.docx` §4 (Paleta
  Oficial) + §5 (alto contraste em fundos escuros): **Preto Profundo
  `#0A0A0A` · Cinza Grafite `#2C2C2C` · Azul Elétrico `#0088FF`
  (principal) · Branco Técnico `#F2F2F2` · Vermelho Alerta `#FF0000`**
  (alertas/falhas críticas). **NÃO PODE** paletas suaves/pastéis nem
  outra cor no azul; fundo escuro é permitido.
- `conhecimento/cores_sistema.md` (corpus do dono): as 5 canônicas +
  as 6 secundárias do pedido **nº 10 (13/12)** — Laranja Energia,
  Verde Sistema, Âmbar Alerta, Roxo Neural, Ciano Dados, Magenta
  Crítico — para uso semântico pontual (máx. 1 por tela).
- Conclusão operacional: **tema ESCURO FIXO em tudo, sem botão, sem
  "segue o aparelho"** — o tema claro vigente é incompatível com a
  identidade (manual §4 proíbe a paleta suave).

## 2. Trabalho encontrado pela metade na árvore (regra 23)

Ao entrar, a árvore **não estava limpa** (último commit desta sessão =
`6efa6b8`, 12/12 15h). Encontrado sem commit — **origem não
identificada** (sessão de 12/12 à noite, mtimes 19:39–23:03, e 13/12;
nenhuma registrou em `ATRIBUICOES.md`):

| Arquivo | Estado achado |
|---|---|
| `site/od.css` | tema fixo escuro: 2 portas claras fora, `:root` com as 5 canônicas |
| `site/od-nav.js` | seção do tema inteira fora (botão/ciclo/sync); `/auth/me` virou `sessaoIniciar()` |
| `site/legado.html` | retintado para as canônicas |
| `tests/test_api.py` | `TestTemaClaroEscuro` → `TestTemaFixoEscuro` (3 testes) |
| `docs/PENDENCIAS.md` | nº 10–17 abertas (lançadas 13/12) |
| `conhecimento/cores_sistema.md` | novo — paleta oficial + secundárias |
| `memory/rag.py` | `conhecimento/` no corpus do RAG + piso léxico adaptativo |

**Medido antes de mexer:** site ✅ (0 portas claras) · **painel ❌**
(`_TEMA_PAINEL_CSS` com 2 portas claras + accent âmbar `#F59E0B`;
`admin.js` com botão `odTema`, ciclo e sync em `/profile/preferences`) ·
**loja / verificacao / radio-pro ❌** (hexes fora da paleta) · chip vivo
do `od.css` com `#22C55E`/`#EF4444` (case-sensitive: numa checagem
anterior em minúsculas tinha passado batido — regra 25, corrigido no
mesmo turno).

## 3. Entrega — tema fixo escuro em tudo + paleta oficial (19ª parte)

### Painel (o que faltava)

- **`integrations/api/server.py`** — `_TEMA_PAINEL_CSS` +
  `_TEMA_PAINEL_VARS` (paleta CLARA + botão `#odTema` + `data-theme`)
  **apagados**; `_com_tema` injeta só o FORMATO ÓRION + o `<script src>`
  do `admin.js` (docstring atualizada; o nome ficou por referência
  histórica). As 3 páginas ganharam `color-scheme: dark` e paleta
  escura **idêntica à do site**: `--bg #0A0A0A / #111111 / #171717`,
  `--text #F2F2F2`, `--muted #9aa3b2`, `--border #2C2C2C`,
  **`--accent #0088FF`** (o âmbar `#F59E0B` saiu), `--ok #00D47E`,
  `--err #FF0000`, `--warn #FFB800`, glow `rgba(0,136,255,.2)`.
- **Cores de status do painel** alinhadas: badge WS (online) verde
  `#22c55e`→`#00D47E`, resting âmbar→azul, `#f85149` (5 usos)→`#FF0000`,
  pílulas "bloqueada" `#e74c3c`→`#FF0000`, estação fora do ar
  `#e67e22`→`#FFB800`, box do vigia `#8a4b2a`/`rgba(180,83,9)`→âmbar
  oficial, ícones de KPI para as secundárias documentadas (azul
  `#2563EB→#0088FF`, laranja `#D97706→#FF6B00`, roxo `#7C3AED→#8B5CF6`,
  verde `#059669→#00D47E`).
- **`site/admin.js`** — seção `od-tema` inteira fora (linhas 20–130:
  `odTema`, `od_theme`, ciclo system/claro/escuro, sync em
  `/profile/preferences`, `matchMedia`); cabeçalho do arquivo reescrito
  (uma seção só: formato-Órion). `node --check` verde.

### Site (o que ainda tinha cor própria)

- **`site/loja.html`** — pills `disponivel`/`vendida` de hexes
  cravados (`#37d67a`/`#ffb02e`) para `var(--sucesso)`/`var(--aviso)`
  + soft (mesmo padrão do `.registrada` que já existia); fallback do
  `.estado.err` `#ff5c5c`→`#FF0000`.
- **`site/verificacao.html`** — trio da página (`#37d67a`/`#ffb02e`/
  `#ff5c5c`) para as oficiais (`#00D47E`/`#FFB800`/`#FF0000`) e os
  `rgba()` dos selos iguais às novas.
- **`site/radio-pro.html`** — 21 fallbacks `var(--line,#3a3a3a|#333)` →
  `#2C2C2C` (Cinza Grafite); status no JS: `#e74c3c`→`#FF0000`,
  `#e0a526`→`#FFB800`, `#9fd3a8`→`#00D47E`.
- **`site/od.css`** — chip vivo do topo: `#22C55E`→`#00D47E` e
  `#EF4444`→`#FF0000` (com os `rgba()` do glow); **`--sucesso`
  `#00C853`→`#00D47E`** (Verde Sistema — UM verde só no sistema,
  igual ao documentado); `--sucesso-soft` acompanhou.
- **`site/protomaps.html`** — cinzas do mapa para os do sistema
  (`#121212`→`#111111`, `#2a2a2a`→`#2C2C2C`); azul `#0088FF` e preto
  `#0A0A0A` já eram oficiais.
- `conhecimento/cores_sistema.md` — `--sucesso` documentado como
  `#00D47E` (a nota da Verde Sistema virou "é o `--sucesso`").

### Travas (regra 25)

- **Novo:** `test_painel_sem_tema_claro_e_com_paleta_oficial` — fonte
  sem `prefers-color-scheme`/`#F59E0B`/`#F4F6FB`, `admin.js` sem
  `odTema`/`od_theme`/`/profile/preferences`, e as 3 páginas SERVIDAS
  sem porta de tema, com `--accent: #0088FF`, `--bg: #0A0A0A` e
  `color-scheme: dark`.
- Comentários de teste que ficaram falsos corrigidos (4: o `iniciar()`
  do tema não existe mais, a `/auth/me` agora é do `sessaoIniciar`, a
  seção od-tema não vem mais antes no `admin.js`).

### Provas

- `tests/test_api.py`: **231 passed** (230 + 1 travas nova).
- Gate completo: **6542 passed / 17 skipped / 0 failed (279,12 s)**
  (era 6548 antes do achado: −6 = os testes de tema consolidados em
  `TestTemaFixoEscuro`).
- `test_resumo_semanal`: **13/13** após o fix da bomba de tempo.
- Ao vivo (`:8000`): `/site/od.css` já servia o `#00D47E` (arquivos
  estáticos são lidos do disco); o painel dependia do restart verde.

### Restart verde (regra 7.3) — prova viva, 14/12 09:49

Condições: gate verde ✅ · HEAD `7e83937` == origin/master ✅ · árvore
sem resíduos ✅ · sem mudança no app (flutter não se aplica) ✅.

```
systemctl --user restart od-core
MainPID=1108143 (era 1226) · NRestarts=0 · ActiveState=active
desde 2026-12-14 09:49:22 -03
GET /dashboard → HTTP 200 (0,008 s)
/health (X-API-Key) → {"ok": true, "status": "up"} (orchestrator up,
  llm up — 3 providers: groq, gemini, gemma-local)
journal desde 09:49 → 0 erros/tracebacks
```

Painel **ao vivo com o código novo** (medição pós-restart):

```
/dashboard: --accent: #0088FF (1) · --bg: #0A0A0A (1) ·
            color-scheme: dark (1) · prefers-color-scheme (0) · odTema (0)
/admin:     color-scheme: dark (1)
/chat:      color-scheme: dark (1)
```

### Registro

CHANGELOG 19ª (sem bump), ATRIBUICOES, session.json, esta transcrição,
PENDENCIAS nº 10 (site+painel entregues, APP resta), TODO §9, Telegram
(regra 15).

---

## 4. HD de backup ligada — `analise/` copiada e analisada (11:0x–11:45)

> Autor: **Freebuff (Buffy)** — DeepSeek V4.1 Flash Efficient.
> Pedido: *"conectei a HD de Backup no servidor, verifique a pasta Analise,
> acho que a maior parte ja foi feita, então faça o backup delas"*; correção
> no meio do trabalho: *"não é só copiar, tem que analisar pra saber se
> realmente esta tudo implementado"*.

### A HD

`sdd1` — NTFS, UUID `E80425C804259B18`, rótulo **Backups**, 932 G com
**479 G livres**. O container `od-backup-externo` esperou a HD desde o boot
(~7.680 tentativas de 15 s) e, ao montar às 14:08 UTC, achou o
`.concluido` de **06/12 15:56** e desmontou: **o backup frio do sistema
está intacto; nada nele foi refeito**. Montei a HD de novo dentro do
container, copiei, verifiquei e **desmontei** ao fim — estado igual ao de
antes.

### A cópia

```
rsync -rltD --no-perms --no-owner --no-group --modify-window=2 --partial
  /src/OmegaDrakon/analise/  →  /mnt/hd/Servidor/analise_2026-12-14/
rc=0 · 100% · 37 MB/s · 2min45s
```

**Prova dos dois lados (não só `du`)**: `6.152.993.303` bytes e **9.377
arquivos** na origem e no destino. Log em
`/home/alex/backup_externo/logs/copia_analise_2026-12-14.log`.
Nada foi apagado nem movido de `analise/` (regras 7 e 17).

### O que há na caixa (medido)

| Item | Tamanho | Conteúdo |
|---|---|---|
| `000/Nicky Locutor/` | 955 MB / 9.307 arqs | `nicky-locutor` (Piper) + `nicky-locutor v0.0.0` (edge-tts); 412 MB são `.venv` e 544 MB são as 9 vozes ONNX |
| `000/Nicky Musicas.7z` | 2,3 GB | 322 entradas: **286 mp3**, `musica.py` v1.6 (718 linhas), logs, README, `Prompt.txt` (pedido da v1.7 = playlists `.m3u`) |
| `000/backups/` | 2,2 GB | 46 itens: 19 APKs de v1.0.0 a v1.20.2, `.bak` de env/history, `legacy-*.tar.gz`, `000.7z`, `Avatar.7z`, `backup_od_2026-09-05.7z` |
| `000/Cod-*.zip` | 155 MB | 952 entradas: 934 de FileZillaPortable/PuTTYPortable (Windows), notebooks `pyautogui` do mapa-força PM, `OmegaDrakon.apk` antiga (51 MB) |
| `000/analise_AIML_legado.tar.gz` | 289 MB | 1.476 entradas: AIML + pipeline de tradução + 3 relatórios `chat_audit` de 22/10 |
| `google-services.json` + 3 chaves MEGA | 1 KB | Firebase `nicky-e4f99` / chaves de recuperação de 3 contas MEGA |

### Está tudo implementado? — item a item

**Sim:**

- **Nicky Locutor — implementado e vivo.** `integrations/radio_webhook.py`
  é o porte fiel do `main.py` (notícia G1 15%, clima `wttr.in`, hora,
  música passada/próxima, curiosidade), com a rota
  `POST /radio/webhook/{token}` (`integrations/api/server.py:704`, token no
  path com `hmac.compare_digest`) e Piper no `runtime/launcher.py`.
  No Postgres **agora**: `frases_passado` **40**, `frases_proxima` **10**,
  `intro_curiosidade` **8**, `assinaturas` **6** — as mesmas contagens do
  legado. As 9 vozes de `locucoes/piper_voices` são **md5-idênticas** às de
  `voice/tts` (inclui `hal.onnx`). Prova de operação:
  `azuracast/locucoes/anuncio_musica.mp3` foi regravado hoje **11:29**.
- **`google-services.json`** — `diff -q` exit 0 contra
  `app/android/app/google-services.json` (projeto `nicky-e4f99`, pacote
  `com.omegadrakon.nicky`).
- **Nicky Músicas v1.7 (playlists `.m3u`)** — o pedido do `Prompt.txt` já
  foi feito e superado: `.od_sandbox/musica-v17/musica.py` é a **v1.8** e
  `.od_sandbox/limpeza-nomes/musica.py` é a **v1.9.0**, ambas com
  `exportar_playlists_m3u`.
- **AIML** — não vira RAG (decisão de 23/10). O que ele alimenta está
  implementado: `core/chat_audit.py` (649 linhas) e a série de relatórios
  em `data/relatorios` até 09/12.

**Não (ou lacuna):**

- **Músicas do 7z — parcial.** 85 dos 286 mp3 existem na biblioteca do
  AzuraCast (518 arquivos em `acervo/`, por gênero) com nome normalizado;
  **201 (~1,88 GB) não estão** — compilações longas, orações, sermões.
  Das 85 não provei a identidade áudio a áudio: o nome bate e o tamanho
  difere de 100–700 B (tags ID3 regravadas).
- **`Cod-*.zip` — nada a implementar.** Ferramentas Windows, notebooks
  `pyautogui` da intranet da PM (dados de escala de 07/2024) e uma APK
  antiga de 51 MB (sha256 `b845c044…`, diferente das de `site/`).
- **`000/backups/` — histórico, não código.** 10 dos 46 itens são
  **md5-idênticos** a arquivos que já estavam na HD; os outros **36
  (inclui ~1,3 GB de APKs antigos) existem só aqui** — não estão no
  projeto nem em outro ponto da HD.
- **3 chaves de recuperação MEGA — lacuna de segredo.** Não existem em
  nenhum arquivo do projeto nem no `.env`; até hoje só em `analise/`
  (e agora na HD). Não conferi dentro do Vaultwarden (banco criptografado).
- **Peso morto:** `v0.0.0` (edge-tts), `.venv` (412 MB) e a cópia das vozes
  (544 MB) — 956 MB dos 5,8 GB não servem para nada.

Nenhum restart, nenhum bump. Registro em `session.json`
(`backup_e_analise_entrada_2026_12_14`) e Telegram (regra 15).

## 5. O que se incorre e a caixa zera (14:0x–14:5x)

> Pedido: *"sim, você achou coisas novas deve incorporar. quanto ao AIML não
> vira RAG"* e, no meio do trabalho, *"a pasta analise sempre termina vazia
> depois da análise, porque seus dados são incorporados, compactados para
> backup ou apagados"*.

**Escolha do dono:** só as **3 chaves de recuperação MEGA** entram agora
(as músicas, as APKs antigas e o peso morto ficaram fora desta rodada).
**AIML confirmado fora do RAG.**

### As chaves MEGA — dois lugares, valor nunca no chat

| Nome no `.env` / cofre | Origem |
|---|---|
| `MEGA_CHAVE_RECUPERACAO_ALEXPROJETI` | `analise/MEGA-CHAVEDERECUPERACAO alexprojetigmail.txt` |
| `MEGA_CHAVE_RECUPERACAO_NICKYVIRTHY` | `analise/MEGA-CHAVEDERECUPERACAO nickyvirthygmail.txt` |
| `MEGA_CHAVE_RECUPERACAO_PROJETIYAHOO` | `analise/MEGA-CHAVEDERECUPERACAO projetiyahoo.txt` |

As três têm **22 caracteres** (não 21) e vinham **sem quebra de linha**.
O `.env` (fora do git) ganhou um bloco com comentário de 14/12 e a
conferência compara em memória: **3/3 confere** contra os `.txt` originais.

O cofre não foi verificado só por fora: o `vault_env_mirror.py` usa uma
**allowlist explícita** — acrescentei as 3 chaves em `CREDENCIAIS` com a
nota de origem e rodei o espelho: **`MEGA_CHAVE_RECUPERACAO_*` →
`gravado+conferiu`** (3/3). O `.env` continua a fonte de bootstrap, como
manda a entrega v1.35.0.

### Antes de zerar: a cópia conferida **item a item**

Montei a HD de novo (`od-backup-externo`, ntfs-3g, UUID
`E80425C804259B18`) e comparei os 5 itens da caixa com
`/mnt/hd/Servidor/analise_2026-12-14`, em bytes **e** em número de
arquivos:

| Item | Bytes | Arquivos | Igual? |
|---|---|---|---|
| `000/` | 6.152.992.186 | 9.373 | sim |
| `google-services.json` | 1.051 | 1 | sim |
| as 3 chaves MEGA | 22 cada | 1 cada | sim |
| **total** | **6.152.993.303** | **9.377** | — |

Só depois disso a caixa foi zerada. A HD foi **desmontada** de novo.

### A caixa está vazia

`rm -rf` dos 5 itens: **6.152.993.303 B e 9.377 arquivos saíram**;
`analise/` hoje é uma pasta vazia (`du` 0, 0 arquivos).

A regra do dono virou texto na **regra 22** (`iniciar/RULES.md`): a caixa
**sempre termina vazia** — o conteúdo é incorporado, compactado para
backup ou apagado.

> ⚠️ **A única cópia** dos 19 APKs `v1.0.0`→`v1.20.2` e das **201 músicas
> fora da rádio** está agora na HD `Backups`. Se ele quiser alguma dessas
> músicas na rádio, o pedido tem que vir **antes** de a HD ser reaproveitada.

Nenhum restart, nenhum bump. Registro em `session.json`
(`analise_zerada_e_chaves_mega_2026_12_14`), `docs/PENDENCIAS.md`,
`docs/ANALISE_AIML_NICKY.md` §4 e Telegram (regra 15).

## 6. HD montada no host e pastas abertas compactadas (15:3x–16:1x)

> Autor: **Freebuff (Buffy)**. Pedido: *"monte a HD, quero conferir como
> ficou"*; depois *"outra vez reclama de sudo se já sabe onde esta a senha
> dele"*; depois *"não compactou as pastas abertas"*.

### O erro do sudo (corrigido e virou regra)

Eu vinha dizendo "o host não tem sudo, montar lá não é possível". **Estava
errado**: o `.env` tem `SUDO_PASSWORD` e o dono liberou o uso em 26/11.
Passo a usar sempre por pipe (`sudo -S`), sem imprimir o valor.
Registrado na **regra 33** de `iniciar/RULES.md`. Com a senha, a HD foi
montada **no host** em `/mnt/backups` (NTFS, `rw`, 0777) — agora ele abre
direto, sem container.

### Contradição corrigida

Eu disse que `000/Nicky Locutor/` estava "0 B". **Não estava**: são
**9.307 arquivos e 974.744.916 B**. O NTFS informa 0 no tamanho de
diretório; eu li errado.

### A cópia estava íntegra (provas)

- `rsync` rodou como **root** dentro do container (`uid=0`), lendo
  `/src/OmegaDrakon/analise` pelo bind de `/home/alex`. Log em
  `/home/alex/backup_externo/logs/copia_analise_2026-12-14.log`:
  `xfr#9377, to-chk=0/10468`, `total size is 6,152,993,303`, **zero**
  linhas de erro/aviso, `rc=0`. A falta de sudo **não** afetou nada.
- `Nicky Musicas.7z`: extraído inteiro agora por `py7zr` — **297
  arquivos, 2.474.905.445 B extraídos = 2.474.905.445 B declarados**
  (236 s). Integridade confirmada.
- `analise_AIML_legado.tar.gz`: 1.476 entradas, abre sem erro.
- `Cod-*.zip`: `testzip()` OK, 952 entradas.

### Compactação (o que faltava)

As duas pastas abertas viraram arquivos `.7z` (mesmo formato do resto da
HD), com `7z a -mx=5 -mmt=4`:

| De | Para | Aberto | Compactado |
|---|---|---|---|
| `000/Nicky Locutor/` (9.307 arqs) | `Nicky Locutor.7z` | 974.744.916 B | 605.968.048 B |
| `000/backups/` (63 arqs) | `backups.7z` | 2.259.153.929 B | 1.351.882.781 B |

**Prova de que nada se perdeu:** cada arquivo foi **extraído de novo** e
comparado com a pasta original por `diff -r --brief`:
`Nicky Locutor` **0 diferenças**, `backups` **0 diferenças**.
Os 190 arquivos vazios explicam a diferença entre "files read" (9.117) e
"files" (9.307) do relatório do 7z.

Acrescentei `LEIA-ME.txt` na raiz da cópia com o inventário e as provas.

**Pendente de ordem:** as pastas abertas (`Nicky Locutor/` e `backups/`)
ainda estão ao lado dos `.7z`. Apagar libera ~3,2 GB e deixa a pasta só
com arquivos compactados — mas é a **única cópia** desses dados, então
não apago sem a ordem dele (regra 7).

---

## 7. Bloco nº 11→17 fechado sozinho + CI do GitHub consertado (10:55–02:23, turno atravessou a meia-noite)

**Pedido:** o dono abriu o TODO e escolheu a **opção 2** no menu que eu
ofereci: *"fecha você mesmo o bloco 11→17 (menu A-Z, páginas órfãs,
tipos de usuário, auto-atualização, sugestões, filmes), sem me
incomodar"* — regra 4 (registro a cada troca), regra 25 (defeito do
mesmo turno), regra 15 (Telegram no fim).

### O que fechei por conta própria (5 saíram da PENDENCIAS: 14 → 9)

- **nº 11 — MENU em A-Z (ordem dele de 13/12):** `site/od-nav.js` com as
  outras páginas em ordem alfabética — Avatares → Chat → Legado → Loja →
  Marketplace → ProtoMaps → Rádio Nicky → Verificar peça; âncoras da
  home antes (ordem do index), CTA `#download` por último; painel ⋮ e
  barra lateral nascem do mesmo array. Contrato do teste atualizado com
  asserção A-Z explícita: o exemplo dele de 12/12 (loja/marketplace
  primeiro) foi superado pela ordem nova de 13/12.
- **nº 12 — páginas órfãs: MEDIDO 0 em 15** — 7 no MENU canônico; 5
  `ecossistema-*` + `historico.html` pelo `index.html`;
  `radio-pro.html` pelo `radio.html` (rota `/radio-pro` viva:
  302→login→200); `/site` = entrada da landing. Trava nova
  `test_nenhuma_pagina_orfa_todas_tem_entrada` — a trava é por
  **alcance**, não por MENU (o MENU segue curado com 7 — nº 12 nunca
  foi "colocar tudo no menu").
- **nº 14 — `docs/TIPOS_DE_USUARIO.md` (novo):** os **6 papéis reais**
  lidos do código — `admin` (dono/`OD_API_KEY`), `familia` (herda `user`
  + `ha_device_control`), `user` (default), `agent`, `router`, chat
  `anonymous`; resolvedor `_role()` (`server.py:6371`), coluna
  `users.role` com allowlist `("user","familia")`, autenticação
  (cookie `od_sessao`/`X-API-Key`/Bearer/Telegram), Security Layer em
  `mode="strict"` (`runtime/launcher.py:1274`). §6 documenta que os
  papéis que a pendência **chutou** não existem: `guest`, `api`,
  `scheduler`, `radio_listener` — e que faltavam `familia`/`agent`/
  `router`. (Os caminhos que ela indicou — `core/auth.py`,
  `core/security.py`, `storage/schema.sql` — também não existem; o
  documento registra onde as coisas realmente estão.)
- **nº 16 — medição sem código:** não existe `core/suggestions.py` nem
  similar (grep no repo inteiro). O mecanismo real é a **regra 21** do
  `iniciar/RULES.md` → seção "Backlog de sugestões de acompanhamento"
  do TODO (hoje 11 itens, versionada pelo git, fila = ordem da lista).
  Criar código duplicaria a regra — fecha sem entrega de código.
- **nº 17 — filmes 100%:** `tools/migrar_filmes.py --dry-run` em
  14/12: *"PLANO: 0 arquivos | pendentes agora: 0 (feitos: 481)"*;
  a fonte só tem os 481 marcadores `.migrado` + 2 arquivos que não são
  filme; a unidade `od-migracao-filmes` encerrou em 11/12 21:19.

### nº 15 — o CI do GitHub estava vermelho há ≥30 runs: 10 testes, 7 causas

O `gh` não está instalado e os logs do job exigem admin, mas o **próprio
ci.yml emite anotações `::error title=CI::` que aparecem na página
pública do job** — extraí as 10 falhas de lá (run `49290525449`) e
reproduzi o passo localmente. **7 causas distintas**, todas corrigidas
no mesmo turno:

1. **sklearn novo sem `n_jobs`** — o pip do CI instala o `latest` e o
   `LogisticRegression` perdeu a kwarg; `core/query_router.py` mandava
   `n_jobs=None` (= default) → `TypeError`. Kwarg removida, nada de
   comportamento perdido.
2. **`ffmpeg` ausente** no runner → skip em
   `test_tags_em_mp3_real_sao_gravadas` (o mutagen já tinha skip).
3. **cwd inexistente no CI** — `_rodar_filho` usa `BASE_MUSICAS`
   (`/home/alex/Midia/musicas`) como cwd; em checkout limpo o
   `FileNotFoundError` fazia 2 testes de `test_atualizar_acervo.py`
   passarem pelo motivo errado (e um derrubar) → `BASE_MUSICAS`
   monkeypatchado para `tmp_path`.
4. **`testar_restauracao_pg`**: o `main()` chamava `achar_bin()` antes
   de validar o dump — sem PostgreSQL no runner o `SystemExit
   "PostgreSQL não encontrado"` escondia o motivo real (gzip
   corrompido). Dump validado **antes**; `--dump` explícito não exige
   mais o diretório padrão.
5. **`control_bridge`**: `ensure_runtime()` tentava criar
   `/home/alex/OmegaDrakon/logs` no checkout do CI → `PermissionError`
   antes da recusa de root. Checagem de root movida para **antes** do
   `ensure_runtime` (fail-fast).
6. **Bomba de tempo no `radio_cantores`**: a reabertura de janela no
   mesmo segundo do prazo anterior dava `decidir_ate` igual e o `">"`
   derrubava. Parâmetro **`agora` injetável** em
   `registrar_para_apagar` (mesmo padrão de `limpar_tocados`), com o
   teste injetando relógio.
7. **`.apk` gitignored** — `test_links_internos_vivos` cobrava os links
   de download que não existem em checkout limpo. Agora: se o checkout
   tem `.apk`, todos os linkados precisam existir; sem nenhum, `.apk`
   não é cobrado.

**Cobertura ≥90%:** o gate local com cobertura caiu em **89,94%** com
os testes novos — +3 testes honestos em `tests/test_resumo_semanal.py`
(`coletar()` inteiro, `carregar_env` sem arquivo, disco fora do ar).

### Provas

- **Gate COM cobertura — o passo exato do CI:** **6546 passed / 17
  skipped / 0 failed · 90,14% · 396,91 s** (era 6542/17/0 antes do
  bloco; 89,94% sem os 3 testes novos).
- Arquivos afetados isolados: 239 passed / 1 skipped ·
  `test_resumo_semanal` 16/16 · `node --check site/od-nav.js` verde.
- Commits: `8896d54` (bloco + CI) pushado — o run do CI `49471028306`
  dispara com ele; **o nº 15 fecha quando o run passar verde**.
- **Convivência (regra 23):** enquanto eu trabalhava, **outra
  ferramenta (Codebuff)** commitou no mesmo repo (`d224994`…`c19718c`,
  14/12 14:48–16:1x: chaves MEGA no cofre, backup da `analise/` na HD,
  pastas compactadas com prova de diff). As seções 5–6 acima são
  dela; ela incorporou as minhas edições de `PENDENCIAS`/`TODO`/
  `ATRIBUICOES` no commit `14e7b85` e nada do meu trabalho foi
  sobrescrito. A pasta `Cod/` (FileZilla portable etc.) apareceu
  não rastreada — **não mexi** (trabalho de terceiro, regra 7).

### Estado final do turno

PENDENCIAS **9 abertas** (nº 10 APP Flutter; 3, 7, 8, 9, 13 esperam
decisão dele; 1 e 5 fim da fila). CHANGELOG **20ª parte**. Registros em
`ATRIBUICOES.md`, `session.json` (`bloco_11_17_2026_12_14`), TODO
(§9, §Segurança, §DX, §Continuidade), Telegram e recado no `txt.txt`.
