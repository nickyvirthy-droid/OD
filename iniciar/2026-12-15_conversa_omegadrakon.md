# Conversa Omega Drakon — 15/12/2026

> Continuação do turno de 14/12 (bloco nº 11→17 fechado, CI verde no run
> #1006). Este dia começa com a análise da pasta `Cod/`, a pedido do dono.

---

## 1. `Cod/` — o "lixo do Projeti" analisado, compactado e podado (02:55–03:00)

**Ordem do dono:** *"analise Cod, veja o que pode ser incorporado,
compacte o que for para guardar e apague o que pode ser baixado e não é
necessário"* — em partes, esta sendo a primeira.

### O que era (medido antes de tocar)

235 MB / 953 arquivos: o `Cod-*.zip` da HD `Backups` (155 MB, 952
entradas — conferido `testzip()` em 14/12) re-extraído por outra
ferramenta em 14/12 15:39. Além dele, uma pasta `AndroidManifest.xml/`
de **52 MB criada às 02:59 de 15/12** (extração do APK feita por outra
ferramenta — não havia processo segurando nada).

| Grupo | Itens | Destino |
|---|---|---|
| Material PM / Mapa Força | `efetivo.txt`, `Mapa*.txt`, `Mapa.csv`, 5 notebooks `pyautogui`, `42bpmi.png` | **arquivado** |
| Config Firebase | `app.txt`, `google-services.json` | **arquivado** (o JSON é idêntico ao do app) |
| Ferramentas Windows | `FileZillaPortable` + installer, `PuTTYPortable` + installer, `MQTT-Explorer`, `tailscale-setup` | **apagadas** (baixáveis) |
| APK órfão | `OmegaDrakon.apk` (51 MB, sha256 `b845c044…`) | **apagado** (site já serve 1.48.1+2092) |
| Extração do APK | `AndroidManifest.xml/` (52 MB) | **apagada** (lixo de extração) |

### O que pode ser incorporado: nada de novo

- As **10 referências úteis já estavam** byte a byte em
  `data/refs_todo/Projeti/Cod/` (fora do git) — conferi com `cmp`: 10/10
  **IGUAL** (5 notebooks + `efetivo.txt` + `Mapa*`);
- O formato real da escala do Orion já está documentado em
  `docs/PROJETI_REFERENCIA.md` §2 (14 colunas, blocos por unidade, as 2
  armadilhas de CSV), com exemplos **sintéticos** — nada a portar;
- `google-services.json` do `Cod/` = `app/android/app/google-services.json`
  (`cmp` IDENTICOS), projeto `nicky-e4f99`, pacote `com.omegadrakon.nicky`.

### Compactado (o que se guarda)

`~/pendentes_para_hd/Cod_Projeti_2026-12-15.7z` — **158 KiB**, 13
arquivos (notebooks, `Mapa*`, `efetivo.txt`, `app.txt`,
`google-services.json`, `42bpmi.png`), `chmod 600`, `7z t` = *Everything
is Ok* (301.495 B originais → 161.099 B). São **dados pessoais de
terceiros** (nomes/matrículas de policiais) — regra 16: a única cópia
fora do arquivo é o `data/refs_todo/` gitignored e o zip da HD.

### Apagado (re-baixável/reconstruível) — ~287 MB liberados

`FileZillaPortable` (82 MB) + installer (24 MB) ·
`PuTTYPortable` (6,6 MB) + installer (1,6 MB) ·
`MQTT-Explorer` (72 MB) · `tailscale-setup` (1,4 MB) ·
`OmegaDrakon.apk` (50 MB) · `AndroidManifest.xml/` (52 MB).

**Proteção:** `Cod/` entrou no `.gitignore` — se outra ferramenta
recriar a pasta, o dado pessoal não entra no git por acidente.

> **Correção (03:1x, cobrada pelo dono):** eu escrevi antes que o
> `/mnt/backups` "estava montado" — **errado**. Medido de novo:
> `/mnt/backups` é só um **diretório vazio** (mountpoint, 14/12 15:34);
> `findmnt` lista apenas MIDIA (`/dev/sdb1`) e Arquivos (`/dev/sdc1`) e o
> `lsblk` **não tem o disco de backup conectado**. A existência do
> `Cod-*.zip` (155 MB, 952 entradas, `testzip()` OK) é a medição de 14/12
> — **não foi re-verificada hoje**. Isso não muda a limpeza: os 13
> arquivos guardados têm cópia verificada em
> `~/pendentes_para_hd/Cod_Projeti_2026-12-15.7z`, as 10 refs estão em
> `data/refs_todo/` e o que foi apagado é re-baixável/reconstruível.

**Depois:** `Cod/` removida; nada no repo a referenciava (grep vazio);
`git status` limpo.

---

## 2. "Os dados dos policiais deveriam estar no banco de pessoas" (03:15)

**Ordem do dono:** *"se esta tudo certo, apague a pasta Cod. os dados
dos policiais deveriam estar dentro do banco de dados de pessoas"*.

`Cod/` **já estava apagada** (passo 1) — o que faltava era **provar**
que o efetivo sobrevive no banco. Medido:

- existe `runtime/importa_pessoas.py` (importa o efetivo para a tabela
  `pessoas`, idempotente por matrícula) e a tabela **já tinha 92
  registros** no Postgres `od` (colunas `nome`, `posto`, `matricula`,
  `dv`, `viatura`, `unidade`, `fonte`, `atualizado_em`);
- extraí o `.7z` guardado para `/tmp` e rodei o próprio parser do
  importador (`carrega`): **185 linhas → 92 chaves únicas**;
- comparei com o banco **campo a campo**: **92 × 92 matrículas, 0
  diferença** em nome, posto, matrícula, DV, viatura e unidade (a
  primeira passada acusou 26 "diferenças" — era só a **ordem** das
  listas de viatura/unidade, não o conteúdo);
- `psql` confirmou 92 linhas; as fontes (`fonte`) no banco listam
  `efetivo.txt`, `MapaForca*.txt`, `Mapa.csv/txt` e `ler.ipynb`.

**Conclusão:** o dado dos policiais **está inteiro no banco** — apagar
`Cod/` não perdeu nada. Ficaram duas cópias fora do git, de propósito
(regra 16): o `.7z` em `~/pendentes_para_hd/` e as refs em
`data/refs_todo/Projeti/Cod/`. Os arquivos temporários da conferência
(`/tmp/opencode/cod_check`, `pessoas_db.csv`) foram **apagados**.

`runtime/importa_pessoas.py` recebeu uma nota no docstring: a pasta
`analise/Projeti/Cod` não existe mais; para reimportar, extrair o `.7z`
e rodar com `--dir PASTA`.

---

## 3. Kaggle — "a máquina da Google": para que serve no OD (03:2x)

**Pergunta do dono:** *"kaggle, a maquina da google. como podemos usa-la
para melhorar o nosso sistema"*.

### O que a máquina é (medido na documentação oficial, dez/2026)

| Item | Kaggle Notebooks |
|---|---|
| GPU | **2× T4 (16 GB VRAM cada)** — o P100 saiu em 15/09/2026 |
| Cota | **~30 h/semana** por conta (flutua; reinicia semanalmente) |
| Sessão | **12 h** (GPU/CPU), **9 h** no TPU |
| RAM/CPU por sessão | 29 GB / 4 núcleos |
| Disco salvo | 20 GB em `/kaggle/working` |
| TPU | 20 h/semana (v5e-8) |
| Exigência | **telefone verificado** (GPU e internet) |
| Dataset privado | até ~200 GB |

**Por que isso importa aqui:** a nossa máquina foi medida agora — **sem
GPU**, i5-6500 (4 threads), **7 GB de RAM**, 38 GB livres. Ou seja, aqui a
gente *mede*, mas não *treina*. É exatamente o buraco que o Kaggle cobre.

### Onde o ganho é maior, com número na mão

**1. Recuperação/RAG (o maior ganho).** O store real tem **2.754
documentos** e o provider é **hash bag-of-words de 256 dimensões**
(`ProviderSemStopwords(HashEmbeddingProvider())`) — ou seja, **não é
semântico**: "carro" não acha "veículo". O `all-MiniLM-L6-v2` está no
cache da máquina (97 MB) mas **nunca entrou no store**, e ele é um modelo
inglês. O gate de hoje: **27 perguntas, recall@5 = 93%, MRR = 0,889**.
Kaggle serve para (a) **escolher o encoder** num bench de 6–8 candidatos
multilíngues, (b) **fine-tunar** um encoder com *hard negatives* tirados
do nosso próprio corpus (4–6 h de T4) e (c) devolver só o modelo
(100–500 MB) — que roda em CPU aqui.

**2. Roteador de intenção.** É TF-IDF + `LogisticRegression`; GPU não
ajuda sklearn. Mas o dataset real **não existe**: `data/query_router/
training.jsonl` não foi gravado (só o `model.pkl` de 32 KB), e há **350
mensagens** em `conversation_messages` + 165 em `llm_cache`. O encoder
fine-tunado no item 1 serve de feature aqui de graça.

**3. Avaliação maior.** 27 perguntas = **3,7 p.p. por pergunta**. Com
300+ perguntas (geradas por um LLM rodando na GPU do Kaggle, sobre
documentação **pública** do repo) o ganho deixa de ser ruído. E dá para
varrer vários modelos/parâmetros em paralelo, coisa que aqui levaria
semanas.

**4. Voz.** Hoje é `whisper.cpp` + Piper (binários). Kaggle mede **WER e
velocidade** de tiny→large-v3-turbo em português e diz qual `.bin` baixar
para o nosso 4-core — ganho direto **sem treinar nada**.

**O que NÃO fazer:** servir modelo de lá (a sessão morre em 12 h e a cota
é 30 h/semana), treinar LLM do zero, e **subir dado pessoal** (tabela
`pessoas`, conversas cruas) — regra 16: só corpus técnico, dataset
privado.

### Plano proposto (gate: só troca com ganho medido)

| Fase | O que | Onde roda | Tempo |
|---|---|---|---|
| 1 | Bench de encoders (MiniLM, multilingual-e5-small, bge-m3…) no eval de 27 perguntas + as 22 do `medir_rag_hibrido` | Kaggle GPU/CPU | 1 dia |
| 2 | Fine-tune contrastivo com hard negatives do corpus → reindexar os 2.754 docs aqui e medir antes/depois | T4, 4–6 h | 2–3 dias |
| 3 | Eval de 300 perguntas (LLM na GPU) para o ganho ser estatisticamente real | T4 | 2 dias |
| 4 | (opcional) Bench de Whisper PT-BR para escolher o modelo da voz | T4 | meio dia |

**Critério de aceite:** recall@5 **> 93%** e MRR **> 0,889**, com ganho
mínimo de 5 p.p. e nenhum falso positivo novo — senão não entra.

**O que eu preciso do dono:** (a) conta Kaggle com **telefone
verificado**, (b) o token `kaggle.json` (guardo em `~/.kaggle` com
`chmod 600`, fora do git), (c) o "pode" de privacidade: dataset privado
com **só** o corpus técnico, sem `pessoas` e sem conversas.

---

## 4. Kaggle guardado no TODO (03:35, ordem do dono)

**Ordem:** *"guarde essas informações no TODO, vamos implementar isso com
mais tempo no futuro"*.

- `docs/ANALISE_SISTEMA_TODO.md` ganhou a seção **§Kaggle** com o medido
  (2× T4 16 GB, ~30 h/semana, 12 h/sessão, TPU 20 h/semana, telefone
  verificado), o diagnóstico e o **plano em 4 fases com gate**;
- item **21** na tabela P3 e pendência **nº 18** em
  `docs/PENDENCIAS.md` (**8 → 9 abertas**), **no fim da fila**;
- status: **guardado, não iniciado** — depende de conta Kaggle com
  telefone verificado, do `kaggle.json` e do OK de privacidade (dataset
  privado só com corpus técnico: sem `pessoas`, sem conversas).
- Nada de código nesta parte.

---

## 5. Tema fixo escuro no APP Flutter (03:42) — "vamos ao próximo"

**Ordem:** *"vamos ao proximo"* — o próximo da fila era o **nº 10**: site
e painel já estavam escuros fixos desde 14/12, faltava o **app**.

### O que mudou

| Arquivo | Mudança |
|---|---|
| `app/lib/tema.dart` | **novo** — `OdCores` (5 canônicas + derivadas do `od.css`) e `temaOd()`, um `ThemeData` Material 3 escuro |
| `app/lib/main.dart` | um `ThemeData` só; saíram `ValueListenableBuilder<ThemeMode>`, `theme`/`darkTheme`/`themeMode` (seed antigo era **indigo `#1A237E`**) e a leitura de tema no boot |
| `app/lib/screens/settings_screen.dart` | card **"Tema"** (segue o aparelho / claro / escuro) **removido** |
| `app/lib/services/theme_service.dart` | **removido** (118 linhas) — não há mais preferência de tema no app |
| `app/test/theme_test.dart` | reescrito: canônicas, `ThemeData` e Scaffold pintado de `#0A0A0A`; o grupo de `OdApi` (get/setPreferences) ficou |
| `app/test/widget_test.dart` | teste de UI do card "Tema" removido |

### Provas

- `flutter analyze` → **No issues found!**
- `flutter test` → **298 passed / 2 skipped** (era 283/2 em 03/12)

### O que não foi feito

**O APK não foi recompilado** — sem bump, como o site e o painel. O site
serve `1.48.1+2092`; recompilar/publicar é decisão dele.

---

## 6. APK do tema fixo escuro recompilado e publicado (04h00)

**Ordem do dono:** *"recompilar apk"*.

- **Bump de build** (política §5.3/§5.4): `app/pubspec.yaml`
  `1.48.1+2092` → **`1.48.1+2093`**; `_APP_VERSION_CODE = 2093` em
  `integrations/api/server.py`; card do site `versionCode 2093`. O
  versionName segue `1.48.1`.
- **Build:** `app/build_apk.sh` (JAVA_HOME `/home/alex/jdk`) — 2 APKs
  `1.48.1+2093` conferidos por `verificar_apk_versao.py` e publicados em
  `site/`: `OmegaDrakon.apk` 73,9 MB (sha256 `ca594451…`) e
  `OmegaDrakon-arm64.apk` 27,5 MB (sha256 `80d4f2a1…`). `aapt`:
  `versionCode='2093' versionName='1.48.1'`.
- **Rollback:** par anterior `1.48.1+2092` em `backups/apk-v1.48.1-2092/`
  (aapt 2092).
- **Provas:** `flutter analyze` No issues found · `flutter test` 298
  passed / 2 skipped · `pytest tests/test_version_policy.py
  tests/test_api.py -q` 241 passed.
- **Deploy:** restart verde do `od-core` as 04:02:55 (MainPID
  1108143 → 2151758, NRestarts=0, journal 0 erros); `/app/version` =
  `1.48.1 / version_code 2093 / sha256 ca594451… / size 73934388`;
  `/site/OmegaDrakon-arm64.apk` 200 (27501011 B). `/health` 37 checks —
  só `hd_arquivos` degraded (não-crítico, pré-existente: snapshot HD
  Arquivos rc=23 permissão em `meta.json` do wal). Commit `1258cec` em
  `origin/master`; Telegram msg 5828.
- **PENDENCIAS:** nº 10 **fechada** (9 → 8 abertas) — sobra só o que
  espera decisão do dono (nº 3, 7, 8, 9, 13), nº 18 (Kaggle) e o fim da
  fila (nº 1 e 5).

---

## 7. Snapshot HD `degraded` — causa medida e corrigida (04h20)

**Pedido:** dono respondeu *"sim"* para investigar o check `hd_arquivos`
em `degraded` (regra 25).

- **Diagnóstico:** a falha foi às 03:51 — `rsync rc=23: Permission denied`
  em `/home/alex/omegadrakon-tools/tempo/wal/431054a5-…/meta.json`
  (uid 10001, modo `0600`, pasta do tenant do Tempo trocando a cada
  rotação do WAL). O arquivo nasceu entre a varredura `_achar_ilegiveis`
  e o `rsync`; o rsync 3.2.7 não tem `--skip-bad-files`, então rc=23
  derrubou o snapshot inteiro. A rodada agendada das 04:03 já passou com o
  arquivo no recibo (`snapshot_od-2026-12-15_0403`, 15,42 GB, 14
  ilegíveis, `falhas=0`) e o `/health` voltou a `up` sozinho.
- **Correção (`core/hd_backup.py`):** rc=23 com `send_files failed to
  open "...": Permission denied` do remetente entra no recibo
  (`ilegiveis`/`ilegiveis_total`), recebe `--exclude` e o rsync repete
  (até 2×); outro rc=23 continua falhando. Novo `_ilegiveis_do_erro` +
  `_RE_PERM_DENIED`.
- **Provas:** `tests/test_hd_backup.py` **55 → 57 passed** (+2: a
  corrida com fake rsync e o rc=23 que não é ilegível);
  `tests/test_backup.py + tests/test_hd_backup.py` **129 passed**;
  `/health` **up** (37 checks, `hd_arquivos` up).
- **Limpeza:** `.tmp_snapshot_od-2026-12-15_0351` (16G da rodada falha)
  removido; Arquivos com **65G livres** (93% usados).
- **Registro:** CHANGELOG 25ª parte, TODO §4 (checkbox resolvido),
  `iniciar/ATRIBUICOES.md`, `session.json`, `txt.txt`, Telegram;
  restart verde do `od-core` (MainPID 2151758 → 2168110, NRestarts=0,
  `/health` ok=true / up 37/37, journal 0 erros), commit `401b45d` em
  `origin/master`.

## 8. Pasta 3D movida da HD Midia para a HD Arquivos (04h30)

**Pedido:** dono pediu *"tire a pasta 3D de dentro da HD Midias e coloque na HD Arquivos"*.

- **Fonte:** `/home/alex/Midia/3D` (1,2G; `3D_FDM`, `Laser`, `Software`).
- **Copia:** `rsync -a /home/alex/Midia/3D/ /home/alex/Arquivos/3D/`, rc=0,
  349 itens (278 arquivos, 71 pastas), 1.277.066.227 bytes.
- **Prova:** `rsync -a -n -i --delete` sem saida (0 diferencas) e 349/349 itens
  nos dois lados antes do `rm -rf` da fonte.
- **Estado:** `Midia/3D` nao existe mais; `Arquivos/3D` tem as 3 pastas.
  Livre: Midia 357G -> 358G; Arquivos 65G -> 63G (93% usados).

## 9. Lixo da transformação dos filmes (04h40)

**Pergunta do dono:** *"os filmes já foram transformados e movidos para a pasta Midia. Limpou os lixos dessa transformação?"*

- **Resposta medida:** não. Ficaram **481 fontes `.migrado`** em
  `/home/alex/Arquivos/Temp/Filmes` = **453,0 G**. Todas as 481 têm destino em
  `/home/alex/Midia/Filmes` (0 sem destino; 481 "prontos" no `state.json`).
- **Outros restos:** `Marvel/00 Cronologia.txt` (1899 B) e
  `Classicos/.Roxanne 1987 Dublado WEBM 720p.mp4.mLKj5H` (37 MB, parcial oculto).
- **HD Arquivos:** 63G livres (93% usados). A limpeza liberaria ~453G.
- **Pendente:** ordem do dono para rodar `tools/migrar_filmes.py --apagar-fontes`.

## 10. Limpeza das fontes `.migrado` da migração de filmes (04h38)

**Ordem do dono:** *"sim"* à oferta de rodar a limpeza.

- **Feito:** `python3 tools/migrar_filmes.py --apagar-fontes` (rc=0) removeu
  **481 fontes `.migrado`** = **453,0 G** em `/home/alex/Arquivos/Temp/Filmes`.
- **Também removidos:** parcial oculto `Classicos/.Roxanne 1987 Dublado WEBM
  720p.mp4.mLKj5H` (37 MB) e as pastas vazias.
- **Mantido:** `Marvel/00 Cronologia.txt` (1,9 KB, nota do acervo).
- **Sobra em `Temp/Filmes`:** 12K (a pasta e a nota).
- **HD Arquivos:** 63G → **516G livres** (93% → 41%). HD Mídia segue com 358G livres (59%).

## 11. Filme Roxanne e nota Cronologia (04h45)

- **Roxanne:** existe em `/home/alex/Midia/Filmes/Classicos/Roxanne 1987 Dublado WEBM 720p.mkv` (1.920.219.726 B; ffprobe ok: h264 + aac, 6415 s ≈ 1h47). Foi remuxado em 07/12 03:31; o `.migrado` parcial de 37 MB era sobra.
- **Nota:** `Marvel/00 Cronologia.txt` movida para `/home/alex/Midia/Filmes/Marvel/00 Cronologia.txt`. `Temp/Filmes` ficou so com a raiz vazia.

## 12. Pasta Temp de Arquivos: não apagada (04h50)

- **Pedido:** *"pode apagar a pasta temp se não ha mais nada nela"*.
- **Medido:** `Temp` tem **297G** — `Series` 239G, `Nicoly` 31G, `Documentarios` 11G, `Shows` 7,5G, `Clipes` 7,0G, `Alex` 1,7G. Não está vazia; não apaguei.
- **Feito:** só removi a subpasta vazia `Temp/Filmes` (`rmdir`).

## 13. Espaço da HD Mídia para os 297G de Temp (04h55)

- **Pergunta:** *"qual o espaço que sobrou de midia? cabe esses 297g transformados?"*
- **HD Mídia:** 357,9 GiB livres (384.273.711.104 B; 59% usados).
- **Temp:** 1370 vídeos = 293,1 G (+ ~4 G outros = 297 G). **Cabe**, com ~65 G de sobra.
- **Amostra (60 vídeos):** 42% h264 (58% dos bytes; só remux, tamanho igual), 42% mpeg4 (31% dos bytes; reencode tende a encolher), 10% h263 (1%), 3% vp8, 1 mpeg1. Saída transformada ≤ 293 G.

## 14. `tools/migrar_temp.py`: o resto de Temp vai para a HD Mídia (05h05)

**Ordem do dono:** *"do mesmo jeito que fez com os filmes, crie um script para essas pastas também, mande todas para Mídia"*.

- **Criado `tools/migrar_temp.py`:** mesmo pipeline de `migrar_filmes.py`
  (mover → remux → reencode, ffprobe, `.migrado`, nice/ionice/2 threads/PSI,
  descanso de 30 min, retomável) para `/home/alex/Arquivos/Temp` →
  `/home/alex/Midia` (espelha `Series`, `Documentarios`, `Shows`, `Clipes`,
  `Nicoly`, `Alex`; ignora `Filmes`). Legenda/pôster vão lado a lado; arquivo
  sem extensão entra pelo ffprobe; estado em `data/migracao_temp/`.
- **Defeito pego no dry-run (regra 25):** `ffprobe_info` quebrava com CSV de
  vírgula sobrando (`"h264,750,1334,"` em `Nicoly/Pasticular/Sequência jazz
  lenta invertida.mov`). Corrigido com `split(",")`; +1 teste.
- **Testes:** `tests/test_migrar_temp.py` (novo, 4 testes) +
  `tests/test_migrar_filmes.py` = **41 passed**.
- **Plano:** 1395 arquivos — mover 201 (101 G), remux 475 (108 G), reencode
  696 (87 G), lado a lado 23; 0 quebrados.
- **Rodando:** unidade transiente `od-migracao-temp` (PID 2215640, Nice=10,
  I/O idle, Linger=yes) desde 05:05:39; fase mover em andamento (1º OK às
  05:09:07; 7 feitos às 05:10:16). Depois, fases remux e reencode encadeadas.
- **Espaço:** Mídia com 358 G livres para ~293 G.

## 15. TODO: fila apresentada, dono adiou (05h15)

- **Pedido:** *"certo, vamos ao TODO"*.
- **Fila mostrada:** as 8 abertas de `docs/PENDENCIAS.md` — nº 3 (Homebox),
  7 (app), 8 (Jellyfin), 9 e 13 (site uma página por vez), 18 (Kaggle), 1 e 5
  (fim da fila). Todas travam em decisão/credencial do dono.
- **Resposta do dono:** *"nenhum pode ser feito agora, vou deixar para a próxima sessão"*. Nada iniciado.
- **Em andamento:** `od-migracao-temp` segue rodando em background.

## 16. Site "uma página por vez" — `historico.html` entregue (10h40–10h50)

**Ordem do dono:** começou pelo `historico`; escolheu a **opção 1**
(separar os 85 releases) e pediu: *"não exponha caminhos do servidor na
internet"* + *"seria legal abrir o documento já que ele foi citado"*.

- **Medido antes:** 500 linhas / 2726 palavras; a seção de releases era
  **57% da página** (1564 palavras, 204 linhas, 9 eras, 85 itens); as 5
  fases somavam 862 palavras; predecessores 204 palavras; 0 frase copiada
  de outra página.
- **Feito:** `site/releases.html` novo (267 linhas); `historico.html` 500
  → 289 linhas (1158 palavras) com intro + 5 fases + predecessores +
  botão "Ver os 85 lançamentos →"; `index.html` aponta para a página nova;
  `docs/ANALISE_AIML_NICKY.md` virou link "Ler a análise completa →" para
  `site/analise_aiml_nicky.md` (cópia pública sem caminhos internos).
- **Provas:** `tests/test_api.py` **233 passed** (teste de releases
  adaptado + teste novo de caminhos/abertura da análise); ao vivo 200 nas
  três páginas; `grep` sem `docs/`, `analise/AIML`, `core/`, `/home/`.
- **Autor:** Freebuff (Buffy). Próxima página: o dono aponta.

## 17. Análise AIML no frame do site + charset UTF-8 (11h20)

**Ordem do dono:** *"duas coisas que quero, abrir o arquivo MD dentro do
frame onde as páginas abrem. usar as configurações de letra do navegador,
esta escrevendo caracteres"* — e esclareceu que "frame" é o lado direito
da página, com o menu à esquerda.

- **Medido antes:** `historico.html` linkava `/site/analise_aiml_nicky.md`;
  o servidor entregava `text/markdown` **sem charset** (o navegador assumia
  windows-1252 → `AnÃ¡lise`) e o `.md` cru aparecia com caracteres `**`,
  `##`, `|`, fora do layout do site.
- **Feito:** `site/analise_aiml_nicky.html` novo no layout canônico (nav,
  menu lateral, rodapé byte a byte, od.css + Orbitron/Montserrat, ↑) com o
  conteúdo renderizado em HTML; `historico.html` aponta para ele; cópia
  `site/analise_aiml_nicky.md` mantida. `_serve_site_file` agora manda
  `charset=utf-8` em todo `text/*` (causa raiz do mojibake).
- **Provas:** `tests/test_api.py` **234 passed** (inclui
  `test_site_text_files_com_charset_utf8`); `compileall` OK; ao vivo após
  restart (MainPID **2669438**, NRestarts 0, ActiveState active/running,
  journal 0 erros): HTML 200 `text/html; charset=utf-8`, MD 200
  `text/markdown; charset=utf-8`.
- **Autor:** Freebuff (Buffy). Próxima página: o dono aponta.

## 18. Site "uma página por vez" — proposta para `avatares.html` (12h10)

**Ordem do dono:** *"proximo avatares.html"* (próxima página do modo
"uma página por vez", nº 9/13). Fluxo: medição + proposta → escolha dele
→ reescrever.

- **Medido antes:** `site/avatares.html` tem 314 linhas, 2096 palavras no
  HTML (**1636 visíveis**). As 7 fichas de perfil somam **1453 palavras
  (89%)**, cada uma com 5 blocos: foto · nome/cargo/frase · `ficha-dl` ·
  "Da conversa de criação" · "Retrato SVG". Por bloco: `ficha-dl` 582
  palavras (36%), criação 346 (21%), símbolo ~404 (25%) — e o parágrafo
  **"Comum aos sete" está repetido igual nas 7 fichas = 210 palavras
  (13% da página)**. "Imagens de Grupo" 66 palavras (2 imagens parciais);
  intro 44; notas 42; header 20; footer 28. **0 frase copiada** de outra
  página (só o rodapé canônico). A home já tem os 7 retratos + cargo
  apontando para `/site/avatares.html#nicky` … `#nexus` (os `id` não
  podem sumir).
- **Proposta (3 opções):**
  1. **Duplicidade fora + ficha recolhível** — o "Comum aos sete" sai das
     7 fichas e fica 1× no topo da galeria; os blocos "Da conversa de
     criação" e "Retrato SVG" de cada ficha entram em `<details>` fechado.
     Visível: foto + nome + cargo + frase + `ficha-dl`. **1636 → ~985
     palavras visíveis**, nada perdido, `id` e Elencos intactos.
  2. **Fichas em página própria** — `avatares.html` fica só com a galeria
     (7 fotos + nome + cargo + frase + botão "Ver ficha completa →") e as
     fichas completas vão para `site/fichas-pleiade.html` (como o
     `releases`). `avatares` ~350 palavras; nova ~1200; a home passaria a
     apontar para a página nova.
  3. **Acordeão por perfil** — cada um dos 7 perfis fechado em `<details>`
     com só foto miniatura + nome + cargo visível (abre ao clicar); o
     "Comum aos sete" 1× no topo. **1636 → ~200 palavras visíveis
     fechado**, tudo a 1 clique.
- **Aguardando:** escolha do dono (1, 2 ou 3). Nada alterado em `site/`.
- **Autor:** Freebuff (Buffy).

## 19. Site "uma página por vez" — prévias de `avatares.html` + Elencos removida (13h45)

**Ordem do dono:** *"não consegui entender direito, consegue criar uma
demonstração de cada um para que eu escolha. A parte elenco com as imagens
do grupo pode retirar."*

- **Feito:** 3 páginas de demonstração no layout canônico do site (nav,
  menu lateral, rodapé byte a byte, od.css + fontes, ↑), cada uma com barra
  para trocar entre as opções e aviso de prévia:
  `site/preview-avatares-1.html` (duplicidade fora + `<details>` de criação
  e retrato SVG; 1592 palavras no total, ~1003 visíveis fechado),
  `site/preview-avatares-2.html` (só a galeria com "Ver ficha completa →";
  415 palavras), `site/preview-avatares-3.html` (acordeão por perfil com
  foto pequena + nome + cargo; 1523 no total, ~312 visíveis fechado).
  A seção `<section id="elencos">` foi **removida** de `site/avatares.html`
  (314 → 293 linhas, 1636 → 1570 palavras visíveis); as imagens
  `site/avatares/equipe-*.png` continuam em disco.
- **Provas:** `tests/test_api.py` **234 passed**; ao vivo 200
  `text/html; charset=utf-8` nas 3 prévias e em `avatares.html`.
- **Autor:** Freebuff (Buffy). **Aguando:** dono escolher 1, 2 ou 3.
  Depois: reescrever `avatares.html`, apagar as prévias e rodar o gate.

## 20. Site "uma página por vez" — prévias de `avatares.html` recusadas (14h05)

**Ordem do dono:** *"não gostei de nenhum dos tres, mantem o atual. vou falar o que muda"*.

- **Feito:** as 3 prévias temporárias foram apagadas
  (`site/preview-avatares-1/2/3.html`). `site/avatares.html` fica como está
  (293 linhas, 1570 palavras visíveis, seção Elencos já removida na 29ª
  parte, ids `#nicky`…`#nexus` intactos).
- **Provas:** `tests/test_api.py` **234 passed**; `/site/avatares.html`
  200 ao vivo; as 3 prévias não existem mais.
- **Autor:** Freebuff (Buffy). **Aguando:** o dono dizer o que muda na página.

## 21. `avatares.html` — rótulo "Da conversa de criação" → "Da Criação" (14h20)

**Ordem do dono:** *"o texto: Da conversa de criação, troca por Da Criação"*.

- **Feito:** em `site/avatares.html`, o rótulo `<b>Da conversa de criação:</b>`
  das 7 fichas virou `<b>Da Criação:</b>` (7 ocorrências novas, 0 antigas).
  O restante do texto de cada bloco não mudou.
- **Provas:** `tests/test_api.py` **234 passed**; `/site/avatares.html` 200
  ao vivo com 7 × "Da Criação".
- **Autor:** Freebuff (Buffy). **Aguando:** o dono dizer o que mais muda.
- **Acréscimo (14h30):** pedido do dono: *"retrato svg... troca por Simbolo . o que diz"*. Nas 7 fichas, `<b>Retrato SVG · o que cada símbolo diz</b>` virou `<b>Símbolo · o que diz</b>` (7 novas, 0 antigas). `tests/test_api.py` **234 passed**; 7 × "Símbolo · o que diz" ao vivo.
- **Acréscimo (14h40):** pedido do dono: *"o texto: Retratos em SVG permanecem... no final da pagina, pode apagar, informacao inutil"*. Removido o `<p class="pleiade-note">Retratos em SVG permanecem…</p>` (linha 263; 293 → 292 linhas). `tests/test_api.py` **234 passed**; página 200 ao vivo.

## 22. `avatares.html` — cores primária e secundária do sistema (14h55)

**Ordem do dono:** *"se puder usar as cores primarias e secundarias do
sistema, a pagina esta um pouco apagada"* e *"a lista de cores esta em
conhecimentos"*.

- **Fonte:** `conhecimento/cores_sistema.md` — 5 canônicas (preto `#0A0A0A`,
  azul `#0088FF`, grafite `#2C2C2C`, branco `#F2F2F2`, vermelho `#FF0000`)
  e 6 secundárias; regra de no máximo 1 secundária por tela.
- **Feito:** em `site/od.css`, as classes que só `avatares.html` usa
  ganharam azul e branco (dt azul, foto com borda azul e brilho, blocos
  "Da Criação" e "Símbolo" com fundo/borda azul) e um bloco `.avatares`
  novo: card com fundo azul suave, borda azul, filete azul no topo, título
  branco e texto mais claro; kicker "Galeria" e "Símbolo próprio" em verde
  sistema `#00D47E` (a única secundária da tela). `avatares.html` recebeu
  `<section class="avatares">`.
- **Provas:** `tests/test_api.py` **234 passed**; página 200 ao vivo.
  **Visual não conferido** (Chrome não instalado).
- **Autor:** Freebuff (Buffy). **Aguando:** o dono olhar a página.
