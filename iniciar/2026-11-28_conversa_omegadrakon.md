# Conversa OmegaDrakon — 28/11/2026

## §1 — Retomada `leia iniciar` (28/11 15:29)

**Dono:** *"leia iniciar"* — pedido de retomada pelo checkpoint, sem mudança de
código.

**Autor da leitura/registro:** Freebuff (Buffy).

### O que foi lido (regras 3 e 24)

`iniciar/README.md`, `iniciar/RULES.md` (24 regras), `iniciar/session.json`
(topo `streaming_grafo_unificado_2026_11_26`, `retomada_leitura_iniciar_2026_11_26_14h42`,
`gate_zero_2026_11_26`), `iniciar/ATRIBUICOES.md`, `iniciar/2026-11-26_conversa_omegadrakon.md`
(§23–§27), `txt.txt` (vazio), `analise/` e `tools/brief_multi_ia.py`.

### Estado medido (`date -Is` = 2026-11-28T15:29:15-03:00)

- `HEAD == origin/master == 54c99ab` ("Registra prova viva do restart verde do
  streaming grafo"), árvore limpa.
- Versão **1.47.0+2085** (brief mult-IA).
- `od-core` **active (running)**, `MainPID 932556`, `NRestarts=0` (mesmo PID da
  prova viva de 26/11 17:25 — sem restart desde então).
- `GET /health` com `X-API-Key`: **ok=true · status up · 34 checks**,
  `transitorios: []`.
- `tx t.txt` **vazio**; `analise/` contém apenas `No Break/` (9 imagens) — a
  pasta `analise/Nicky Locutor/` citada como pauta em 26/11 **não está mais em
  `analise/`**; não foi movida nem apagada por mim. Registrado como está, sem
  adivinhar destino.

### Fila / pendências herdadas (do TODO)

Nada em andamento na árvore. Seguem abertos: decisões do dono do P2 (aplicar as
atualizações de SO, nobreak USB, 2º nó/LoRa, app por papel, OpenAI/I1,
Projeti), P3 sob demanda (cache de embedding no RAG, OTel/Grafana, eval no CI,
reteste da IA local) e o achado `xdg-desktop-portal[-gtk]` na sessão do usuário
(fora do `od-core`).

### Estado da entrega

Leitura + registro apenas: nenhum `.py` alterado, sem teste de código, sem
restart e sem bump (1.47.0+2085).

## §2 — Confirmação do dono: Nicky Locutor arquivada e updates do SO aplicados (28/11 15:45)

**Dono:** *"pasta Nicky Locutor decidimos arquivar, me disse que já havia
concluído a análise dela. Os updates acho que também já foram."*

**Autor da verificação/registro:** Freebuff (Buffy).

### Nicky Locutor — análise concluída e pasta arquivada (confirmado)

- **Análise concluída em 27/10.** Prova no próprio registro: entrada de 27/10 do
  `session.json` (*"Dono (27/10 ~16:55): '1' -> analise/Nicky Locutor/"*) e as
  etapas publicadas no `docs/CHANGELOG.md`: **B** — frases da rádio no banco do
  OD (~l. 4999); **D** — webhook do locutor no `od-core` (~l. 4972); **E** —
  rádio Nicky no ar com prova viva (~l. 4908). Commits `3ea0790`, `1b4dd88` e
  `7ccf955` ("estado final ENTREGUE da integração Nicky Locutor").
- **Pasta fora da caixa de entrada.** O dono renomeou `Nicky Locutor/` em
  28/10 08:16 (`Nicky Musicas/`) e 28/10 10:16 (`Nicky Radio/`); desde então
  nenhuma das duas está em `analise/`. Hoje `analise/` só tem `No Break/`.
  `find` no projeto não acha nenhuma pasta `*nicky*`/`*locutor*` (só
  `agents/nicky_virthy`, sem relação).
- **Correção de registro:** a frase "pauta do dono: `analise/Nicky Locutor/`"
  repetida em 26/11 (ATRIBUICOES e §27 da transcrição de 26/11) estava
  desatualizada desde 28/10. Fica corrigida aqui; o registro antigo não foi
  apagado.

### Updates do SO — aplicados em 26/11 (confirmado)

- `data/os_updater_estado.json`: ciclo **real** em 26/11 — `apt update` 02:10:37,
  `apt upgrade` **67 pacotes** 02:13:31, `autoremove` removendo o kernel
  `6.8.0-149`, `fwupdmgr update` com **"Successfully installed firmware"** (2
  firmwares) 02:13:47 e reboot agendado +5 min; a máquina reiniciou às
  **02:36:27** (`uptime -s`).
- **Agora:** `/health` ok=true (34 checks) com `os_updater`: `upgradable: 0`,
  `precisa_reboot: false`, `falhas_consecutivas: 0`, `sucessos_consecutivos: 3`,
  kernel `6.8.0-151-generic`. `apt list --upgradable` = **0**;
  `fwupdmgr get-updates` = **0 devices**; `/var/run/reboot-required` ausente.
- A única seção não-`ok` do ciclo foi o `fwupdmgr refresh` ("Idle… Metadata is
  up to date"), comportamento do fwupd, não falha de aplicação.
- Próxima execução automática do timer: **dom 29/11 03:17**.

### Estado

Verificação + registro apenas: nenhum `.py` alterado, sem teste, sem restart e
sem bump (`1.47.0+2085`).

## §3 — Novo tema: arquivos bagunçados e busca da pasta arquivada (28/11 15:58)

**Dono:** *"meus arquivos estão muito bagunçados, pode ser que ela apareça
novamente dentro de alguma pasta perdida ou um arquivo compactado. você vai me
ajudar nisso tudo."*

**Autor:** Freebuff (Buffy).

### Medido (dentro do projeto)

- `HEAD == origin/master == 3c5cbe1`, árvore limpa.
- Tamanhos: `app` 4,2G · `site` 3,0G · `backups` 1,6G · `voice` 694M · `data`
  675M · `assets` 103M · `logs` 47M · `analise` 14M.
- Compactados: `backups/auto-capturas/od-capturas-2026-11-20_0412.tar.gz`
  (590 MB), `od-capturas-2026-11-27_0405.tar.gz` (657 MB) e 5 `backups/auto/*.tar.gz`
  (1,3–1,9 MB).
- Raiz ainda tem 5 `.txt` soltos, dois **vazios** (`limitacoes.txt`,
  `pedido.txt`).

### Busca da Nicky Locutor

- `find` até 3 níveis por `*nicky*`/`*locutor*`: **nada** além de
  `agents/nicky_virthy` (sem relação).
- Listagem interna dos **7 tar.gz** de `backups/` filtrada por `nicky|locutor`:
  **zero ocorrências** — o material arquivado não está nos backups do projeto.
- Conclusão medida: ou está fora do repositório (home, HDs, `dados/`), ou num
  compactado que não vive em `backups/`. Varrer fora do projeto precisa de
  caminho autorizado pelo dono.

### Proposta (Fase 1, só leitura)

1. Inventário por pasta: tamanho, nº de itens, idade, **duplicatas por hash**.
2. Catálogo de compactados com a listagem interna pesquisável (para achar
   "nicky" dentro de zip/tar sem extrair).
3. Saída em `docs/INVENTARIO_ARQUIVOS.md` + índice de compactados.
4. Fase 2 (depois): destino por lote (manter/mover/arquivar/lixo) — só com
   aprovação do dono, item por item.

### Estado

Só medição inicial; nada do dono foi movido ou apagado; sem restart e sem bump
(`1.47.0+2085`).

## §4 — Fase 1 do inventário entregue (28/11 ~16:08)

**Dono:** *"Rodar a Fase 1 de organização: inventário por pasta com duplicatas
por hash e catálogo de compactados"*.

**Autor:** Freebuff (Buffy).

### Entregue

- `tools/inventario_arquivos.py` — somente leitura: resumo por pasta (1º/2º
  nível), soltos na raiz, vazios, nomes com espaço, **duplicatas por SHA-256**
  (pré-agrupadas por tamanho; limites de 200 MB por arquivo) e **catálogo de
  compactados** (zip/tar/gz/7z/rar) com **busca interna sem extrair**
  (`--buscar`), saídas Markdown/JSON.
- `tests/test_inventario_arquivos.py` — 11 casos (exclusões, duplicatas,
  catálogo, gzip de arquivo único, nomes com espaço, relatório, CLI). **11
  passed**.
- `docs/INVENTARIO_ARQUIVOS.md` — relatório real do projeto.

### Números medidos

- **5.233 arquivos · 6,1 GB · 23 compactados · 472 grupos duplicados ·
  278,7 MB recuperáveis.**
- `site` 3,0 GB · `backups` 1,5 GB · `voice` 693 MB · `data` 669 MB · `assets`
  100 MB · `logs` 46,6 MB · `analise` 13,8 MB.
- Artefatos de build (`app/build`, `.dart_tool`, `app/android/.gradle`) ficam
  fora por padrão (`--incluir-build` entra).
- **Busca `nicky` na listagem interna dos 23 compactados: zero ocorrências** —
  o material arquivado não está no projeto.

### Achados

1. **Cinco pastas são conteúdo de APK extraído com nome de arquivo**:
   `AndroidManifest.xml` (29M/338), `assets/AssetManifest.json` (52M/404),
   `assets/flutter_assets/version.json` (52M/404), `lib` (29M/338) e
   `lib/arm64-v8a/libapp.so` (29M/338) — ~**191 MB** de binários, duplicados
   entre si pelo hash.
2. `site/OmegaDrakon*.apk` são **byte-idênticos** aos de
   `backups/apk-v1.47.0-2085` (~95 MB duplicados).
3. `backups/apk-v1.44.0-2080` e `apk-v1.45.0-2081` têm APKs idênticos entre si.
4. **10 arquivos vazios**, incluindo `data/od.db` (0 byte) e
   `limitacoes.txt`/`pedido.txt`.
5. Raiz com **16 arquivos soltos**.

### Fase 2 (proposta, nada executado)

(a) remover as 5 pastas de APK extraído; (b) decidir a duplicata `site/` ×
`backups/apk`; (c) limpar vazios e `.txt` soltos; (d) autorizar varredura fora
do projeto (home/HDs) para localizar o arquivo da Nicky Locutor.

Sem restart e sem bump (`1.47.0+2085`).

## §5 — Fase 2a executada: pastas de APK extraído removidas (28/11 ~16:20)

**Dono:** *"Executar a Fase 2a: remover as cinco pastas de APK extraído depois
de confirmar que não são fonte"*.

**Autor:** Freebuff (Buffy).

### Confirmação feita ANTES de apagar

1. Conteúdo é 100% de APK extraído (`AndroidManifest.xml`, `classes.dex`,
   `resources.arsc`, `lib/arm64-v8a`, `assets/flutter_assets`, `.properties`,
   `.tflite`); nenhum `.py`/`.dart`/`.js`/`.html`/`.md` de fonte — só o
   `META-INF/NOTICE.md` do próprio APK.
2. `git ls-files` nesses caminhos: **vazio** (nada era rastreado).
3. `.gitignore` já ignorava `/AndroidManifest.xml/` e `/assets/` com o
   comentário "Build artifacts from APK extraction".
4. Nenhuma referência no código: o app usa `Image.asset('assets/logo.png')`,
   que resolve para **`app/assets/logo.png`** (presente, 377 KB, declarado no
   `app/pubspec.yaml`); a menção em `server.py` é só um comentário de proxy de
   ferramentas.

### Removido

- `AndroidManifest.xml/` — 29 MB, 338 arquivos.
- `assets/` — 103 MB, 808 arquivos (`AssetManifest.json/`,
  `flutter_assets/version.json/` e `version.json/` eram todos extrações).
- `lib/` — 29 MB, 338 arquivos (só `arm64-v8a/libapp.so/`).

### Efeito medido

| Depois | Antes |
|---|---|
| 3.749 arquivos | 5.233 |
| 6,0 GB | 6,1 GB |
| 38 grupos duplicados / 189,4 MB | 472 grupos / 278,7 MB |

`app/assets/logo.png` intacto; `tests/test_inventario_arquivos.py` 11 passed;
`git status` limpo (nada era rastreado). `docs/INVENTARIO_ARQUIVOS.md`
regenerado.

### Próximo

Duplicatas restantes conhecidas: `site/OmegaDrakon*.apk` ×
`backups/apk-v1.47.0-2085` (~95 MB) e `apk-v1.44.0-2080` × `apk-v1.45.0-2081`
(~95 MB) — item (b) da Fase 2, aguardando decisão do dono.

## §6 — Duplicatas de APK limpas: uma cópia por versão (28/11 ~16:35)

**Dono:** *"Limpar as duplicatas de APK entre site/ e backups, mantendo uma
cópia por versão"*.

**Autor:** Freebuff (Buffy).

### Medição antes (sha256 + `aapt dump badging`)

- `site/OmegaDrakon.apk` (`4fa3bb88…`) e `site/OmegaDrakon-arm64.apk`
  (`e096d1fd…`) **idênticos** aos de `backups/apk-v1.47.0-2085/`.
- `backups/apk-v1.44.0-2080/` guardava **1.45.0 / versionCode 2081** — não
  existe build 1.44.0 — e era byte-idêntico a `backups/apk-v1.45.0-2081/`.

### Removido (~190 MB)

- `backups/apk-v1.44.0-2080/` — rótulo errado, duplicata da 1.45.0.
- `backups/apk-v1.47.0-2085/` — cópia idêntica da publicada em `site/`.

### Resultado

Uma cópia por versão: **1.45.0** e **1.45.1** em `backups/`; **1.47.0** em
`site/` (canônica, é a que o app baixa). Nada rastreado no git foi tocado
(`site/*.apk` e `backups/` já eram ignorados).

Inventário regenerado: **3.745 arquivos · 5,8 GB · 34 grupos duplicados ·
54,6 KB** (antes 38 grupos / 189,4 MB).

### Achado novo (checkbox no §4 do TODO)

`backups/apk-v1.45.1-2082/OmegaDrakon-arm64.apk` reporta **`versionCode=4082`**
(o completo reporta 2082; o par 1.47.0 reporta 2085 nos dois). Se o app compara
`versionCode` para atualizar, um arm64 instalado como 4082 pode nunca aceitar
builds 2xxx — a origem do offset precisa ser investigada antes do próximo
release.

### Documentação

`docs/CHANGELOG.md` (entrada de 28/11), `docs/VERSIONAMENTO.md` (passo 9: a
versão vigente em `site/` não se duplica em `backups/`) e
`docs/ANALISE_SISTEMA_TODO.md` (checkbox do 4082). Sem restart e sem bump.

## §7 — Raiz limpa: .txt e vazios tratados (28/11 ~16:48)

**Dono:** *"Limpar arquivos vazios e os .txt soltos da raiz do projeto"*.

**Autor:** Freebuff (Buffy).

### Feito

- **`pedido.txt` removido** (0 byte) — era a fila de pedidos removida em 08/10;
  só aparece em comentários de código, nenhuma referência ativa.
- **`instrucoes_projeto.txt` movido** para
  `docs/ORQUESTRADOR_INSTRUCOES_ORIGINAIS_2026-09-30.txt` — é o prompt original
  que gerou o `orquestrador.py`; conteúdo preservado, raiz sem ele (não era
  rastreado nem citado por código).

Raiz agora tem 4 `.txt`: `limitacoes.txt`, `requirements.txt`,
`requirements-dev.txt` e `txt.txt`.

### Não removido — e o motivo (medido)

- **`limitacoes.txt`** — é **rastreado no git** e é a "Casa de Limitações"
  (`core/limitacoes.py`, `tests/conftest.py`); **vazio é o estado normal**.
- **`data/od.db`** (0 B) — caminho do SQLite de fallback
  (`core/chat_audit.py`, `runtime/launcher.py`).
- **`data/memory.db-wal`** (0 B) — WAL de banco vivo: **nunca** apagar.
- **`__init__.py` vazios** em `data/refs_todo/NV/...` — marcadores de pacote do
  projeto de referência.
- **`.crush/init`** — marcador de ferramenta.
- Build (`.dart_tool`, `app/build`, `.gradle`) — regenerável e já fora do
  inventário.

### Resultado

Inventário: **3.744 arquivos · 5,8 GB · 34 grupos duplicados (54,6 KB)**;
**14 arquivos soltos na raiz** (antes 16). Testes do inventário: 11 passed.
Nenhum arquivo rastreado foi removido. Sem restart e sem bump.

## §8 — versionCode 4082: causa medida e guarda no build (28/11 ~17:05)

**Dono:** *"Investigar por que o APK arm64 da 1.45.1 saiu com versionCode 4082 e
corrigir no build"*.

**Autor:** Freebuff (Buffy).

### Causa (medida, não suposta)

- 4082 = 2082 + **1000 × ABI** (arm64 = 2): é o offset que o Flutter soma em
  `--split-per-abi` quando **não** recebe
  `-Pforce-version-code-ignoring-abi=true`.
- A **ordem dos arquivos** fecha o caso: em 17/11 o `OmegaDrakon-arm64.apk` foi
  gerado às **05:18:39** e o completo às **05:20:18** — o inverso do
  `app/build_apk.sh` (que faz o completo e depois o split). Aquele par **não
  saiu do script**: foi um `flutter build apk --split-per-abi` manual. O script
  tem a flag desde `c2b4508` (v1.7.0); o build paralelo é que a ignorou.
- Confirmação: o par 1.47.0, que saiu do script, tem 2085 nos dois APKs.

### Correção

- **`tools/verificar_apk_versao.py` (novo)** — lê `app/pubspec.yaml`, roda
  `aapt dump badging` em cada APK e falha se `versionName`/`versionCode`
  divergirem, mostrando a dica do offset quando a diferença é
  1000/2000/3000/4000. Descobre o `aapt` por `--aapt`, `OD_AAPT`, `PATH` ou
  `build-tools` do `ANDROID_HOME`; sem `aapt` responde **exit 2** (não deu para
  medir), nunca 0.
- **`app/build_apk.sh`** passou a chamar o verificador **antes** do `cp` para
  `site/` — com `set -e`, build torto não é publicado.
- **`tests/test_verificar_apk_versao.py`** — 9 casos (aapt falso).

### Prova viva

- `python3 tools/verificar_apk_versao.py` → `OK: 2 APK(s) com 1.47.0+2085`
  (`exit 0`).
- arm64 da 1.45.1 contra um pubspec `1.45.1+2082` → **`exit 1`** com
  `versionCode 4082 (esperado 2082, diferença +2000)` e a dica da flag; o
  completo do mesmo par passa.
- `bash -n app/build_apk.sh` OK; 20 testes (verificador + inventário) passed.

### Docs

`docs/CHANGELOG.md` (seção da guarda), `docs/VERSIONAMENTO.md` (passo 9 com a
conferência automática) e `docs/ANALISE_SISTEMA_TODO.md` (checkbox do 4082
fechado com causa e correção).

Sem rebuild de APK e sem bump: nenhuma mudança no app, só no pipeline.

## §9 — APK 4082 removido e pasta Nicky Locutor localizada nos snapshots (28/11 ~17:20)

**Dono:** *"Remover o APK arm64 defeituoso (versionCode 4082) de
backups/apk-v1.45.1-2082"* e, na sequência, *"varrer os caminhos externos
autorizados em busca da pasta Nicky Locutor arquivada"*.

**Autor:** Freebuff (Buffy).

### APK removido

- `backups/apk-v1.45.1-2082/OmegaDrakon-arm64.apk` — 26.906.673 bytes,
  **sha256 `f323e430…39778f`**, e o `aapt` confirmou `1.45.1`, `versionCode
  **4082**` (offset 1000×ABI). Registrado o hash antes de apagar.
- A pasta ficou só com `OmegaDrakon.apk` (**1.45.1+2082**, conferido).
- Inventário: **3.747 arquivos · 5,7 GB · 34 grupos / 54,6 KB**.

### Varredura externa (somente leitura)

Escopo: `/home/alex`, `/mnt/Arquivos` (os dois HDs de 931 GB: `sdb1` montado em
`/home/alex/dados` e `sdc1` em `/mnt/Arquivos`), `/srv/omegadrakon`, `/media`,
`/run/media`.

**Encontrada — arquivada dentro dos snapshots do OD:**

```
/home/alex/dados/od_snapshots/snapshot_od-2026-10-25_0350/home/alex/OmegaDrakon/analise/Nicky Locutor
/mnt/Arquivos/od_snapshots/snapshot_od-2026-10-25_0350/home/alex/OmegaDrakon/analise/Nicky Locutor
```

- **870 MB · 5.684 arquivos · 668 diretórios**, com `nicky-locutor` e
  `nicky-locutor v0.0.0` (a variante edge-tts).
- Os dois HDs são **bit a bit iguais** (diff de sha256 entre as listagens:
  exit 0) — há duas cópias independentes.
- `Nicky Radio` sobrevive no snapshot **2026-11-01_0344** (também nos dois HDs).

**Outras ocorrências** (nenhuma é a pasta procurada): `agents/nicky_virthy` e o
pacote Kotlin `com.omegadrakon.nicky` (código do próprio OD, inclusive dentro dos
snapshots), fotos `Nicky NNN.jpg` em `/home/alex/Alex/legado` e o Legado
(`/home/alex/Legado/Nicky`, `Nicky Virthy`).

**Conclusão:** a análise estava concluída (etapas B/D/E em 27/10) e o material
arquivado está preservado nos snapshots de 25/10 — nada foi restaurado para
`analise/`, conforme a decisão de arquivar. Nenhum arquivo foi movido, copiado ou
apagado nesta varredura.

## §10 — Auditoria do TODO (28/11 ~17:45)

**Dono:** *"o que falta implementar? todos os TODO foram feitos?"*
**Autor:** Freebuff (Buffy).

Medição: `docs/ANALISE_SISTEMA_TODO.md` tem **131 fechados e 28 abertos**;
`docs/ARCHITECTURE_v2.md` tem 10 abertos (6 são duplicatas do TODO).

Conferido contra o código:

- **Desatualizados:** o teste de ZIMs (L1506) já existe e passa
  (`tests/test_zim_compose.py`, 11 passed); o **I2 Hybrid Search está ligado**
  desde 25/11 (`OD_RAG_HIBRIDO` padrão `1`, `memory/rag.py:676`), faltando só o
  `CrossEncoderReranker` neural (`core/hybrid_search.py:296`), que a RAG ainda
  não usa (tem reranker próprio por overlap-IDF).
- **Falta de verdade (código):** R5 eval no CI, teste de crédito real do OpenAI
  (`OD_OPENAI_AUTO` só checa a chave), cache de embedding de documento, enxugar
  o prompt do chat, ligar o CrossEncoderReranker, `upsc` no readiness (sem
  hardware), `xdg-desktop-portal` (sessão) e OTel/Grafana/alertas (infra).
- **Decisão do dono:** I1 semantic cache, quarentena de `revisar/`, app por
  papel, connection pools, R1 fila distribuída (reescopada), `llm_cache` local
  (descartado), VRAM no comparador.
- **Físico/externo:** nobreak USB, segundo nó, backup off-site, reteste 7B, PIN
  do Bluetooth, Homebox (foto/site), ouvir a música, religar após queda e
  WhatsApp Cloud API.

Nenhum código foi alterado neste turno.

## §11 — Higiene dos checkboxes do TODO (28/11 ~18:05)

**Dono:** *"Marque como feitos os checkboxes desatualizados do TODO (guarda de
ZIMs e hybrid search) e feche os itens já descartados"*.
**Autor:** Freebuff (Buffy).

Fechados com evidência conferida no código:

| Item | Evidência |
|---|---|
| Guarda ZIM ↔ compose | `tests/test_zim_compose.py`, **11 passed** em 28/11 |
| I2 Hybrid Search | ligado desde 25/11, `OD_RAG_HIBRIDO` padrão `1`, `memory/rag.py:676` |
| R1 fila distribuída | reescopado em 17/11; fila própria em produção cobre |
| `llm_cache` de modelo local | testado e descartado em 17/11 |

- `docs/ANALISE_SISTEMA_TODO.md`: **28 abertos / 131 fechados → 24 / 135**,
  com a nota "Higiene de 28/11" logo abaixo da revisão de 17/11.
- `docs/ARCHITECTURE_v2.md`: **R1** sincronizado (**9 abertos / 2 fechados**).
- Registrado, no próprio item do I2, que o `CrossEncoderReranker` neural
  (`core/hybrid_search.py:296`) não está plugado — a RAG usa reranker próprio.
  Nenhum item novo foi criado e nenhum código foi alterado.

## §12 — R5 entregue: memória de longa duração no CI (28/11 ~18:40)

**Dono:** *"Implementar o R5: eval framework com subset LOCOMO rodando no CI"*.
**Autor:** Freebuff (Buffy).

### O que foi construído

| Arquivo | Papel |
|---|---|
| `evals/locomo_subset.jsonl` | **3 conversas, 69 turnos, 27 perguntas** (single-hop, multi-hop, temporal, adversarial), autorais — nenhum download |
| `evals/locomo.py` | motor determinístico sobre o `MemoryGraph` real em SQLite temporário; dois modos (`producao` pelo caminho do chat, `turnos` cru) para separar falha de extrator × de busca |
| `evals/benchmarks.py` | placar único (`respostas` + `memoria`), CLI com `--json`, `--sem-gate`, `--atualizar-baseline`; exit 1 em falha |
| `evals/baseline-locomo.json` | nota versionada — pergunta que já passava e cai derruba o CI |
| `tests/test_eval_locomo.py` | **27 testes** |
| `.github/workflows/ci.yml` | passo novo **“Benchmarks R5”** |

### Medição de estreia

- `producao`: recall@1 **85,2%** · recall@5 **92,6%** · MRR **0,889** · 0 FP
- `turnos`: recall@1 **80,8%** · recall@5 **100%** · MRR 0,892 · 0 FP
- Pisos: 85% (produção) e 90% (turnos), mais comparação com baseline.
- Validação: `pytest tests/test_eval_locomo.py tests/test_eval.py
  tests/test_eval_oracle.py` → **76 passed**; `python -m evals.benchmarks` → rc=0.

### Dois furos reais encontrados na estreia

1. **Posses se substituem entre si:** “tenho um gato chamado Bidu” some da
   busca quando depois entra “tenho uma bicicleta vermelha” — mesma entidade
   `possui`, e a substituição trata como contradição.
2. **Radical `prefir-` × `prefer-`:** “o que eu prefiro?” devolve vazio contra
   o fato “prefere café sem açúcar”.

Os dois ficaram **visíveis** no exame (marcados como falha na baseline), não
mascarados — são trabalho de memória, com a regressão já protegida pelo gate.
Sem bump, sem restart.

## §13 — Auditoria de uso: o que roda sem ninguém do outro lado (28/11 ~18:55)

**Dono:** *"se uma coisa não está sendo usada ela precisa estar funcionando? a
primeira ideia é a rádio tocando sem ouvintes, deve ter mais coisas verifique"*.
**Autor:** Freebuff (Buffy).

Auditoria só-leitura (`systemctl`, `docker ps/stats/logs --since 48h`, `ss`,
`ps`, `journalctl`, API do Azuracast). Relatório em
**`docs/AUDITORIA_USO_STACK.md`**.

- **Rádio:** `listeners.current = 0` com **8,7 % de CPU** contínuo há 2 dias
  (liquidsoap, 192 kbps). É literalmente "tocando sem ouvintes".
- **od-core:** 2 mensagens em 48 h (26/11 17:20 e 17:24).
- **llama-server:** 0 chamadas — é suplente, precisa funcionar, mas com prova
  periódica.
- **Homebox:** só healthcheck no log; banco sem escrita desde 26/11 05:35.
- **flatnotes/it-tools/cyberchef:** as 2.877 linhas são **1 healthcheck/min**.
- **kiwix/vaultwarden/calibre/filebrowser:** sem log de acesso por padrão —
  "0 linhas" **não prova** desuso; não mexer sem confirmar com o dono.
- `io-probe` e `os-updater` têm consumidor real.

Nada foi parado ou removido. O lote de implementação do TODO ficou pausado
porque a pergunta muda a prioridade: não se implementa robustez para
subsistema sem consumidor.

## §14 — Pendências de código fechadas: RAG, OpenAI e UPS (28/11 ~19:20)

**Dono:** *"realise o máximo de implementações que puder. quero concluir todas
as pendências do TODO"* (depois da pergunta sobre coisas sem uso).
**Autor:** Freebuff (Buffy).

| Pendência | O que foi feito | Prova |
|---|---|---|
| **RAG: reembeddar após restart** | Já não reembedava, mas faltava prova e havia **dois desperdícios**: bloco `add_many` **duplicado** no `sync()` e `_listar_namespace()` pagando **um embedding por sync** (`search(ns, "")`) — agora `VectorStore.list_docs()` | `TestCacheDeEmbedding` (3) + `TestListDocs` (2) |
| **OpenAI por crédito real** | `openai_com_credito()` sonda 1 token; 429/rede/timeout/vazio = provider fora da cadeia, com warn; boot nunca cai | `test_launcher_openai_credito.py` (8) |
| **Monitor de UPS** | `_upsc_status()` lê `upsc -l` + campos; readiness mostra status, carga e autonomia em minutos; sem NUT devolve `None` | `TestUpscDoNoBreak` (5) |

- Suíte focada: **274 passed**.
- `readiness_report` real segue **8/9** ("sem UPS no SO") — nada mudou na
  máquina, como esperado sem hardware novo.
- TODO: **24 abertos / 135 fechados → 20 / 139**.
- Sem bump e **sem restart**: as mudanças entram quando o od-core reiniciar
  (não reiniciei nada).
- Não fiz o que depende de **compra, decisão ou credencial** — lista no
  `session.json` e no relatório de uso (`docs/AUDITORIA_USO_STACK.md`).

## §15 — A rádio acorda sozinha? E o que é "estacionar"? (28/11 ~19:45)

**Dono:** *"se desligar a rádio quando aparecer um ouvinte ela volta na hora e
quando ficar zero ouvintes volta a dormir? O que seria estacionar ferramentas e
quais são elas?"*
**Autor:** Freebuff (Buffy) — só análise, medição e registro; **nada foi parado,
ligado ou reiniciado**.

### 1. Acordar ao ouvinte: não existe

- Medido: `GET localhost:8091/api/nowplaying` → estação `nicky`, `is_online:
  true`, `listeners.current = 0`; dentro do container `liquidsoap` = **8,7 %**
  de CPU e `icecast` 0,3 % (o `docker stats` do container marcou **11,56 %** e
  **355,8 MiB**).
- Icecast/Azuracast não têm "acordar porque alguém tentou ouvir": o ouvinte
  conecta num mount que precisa já existir; parado, `:8600` **recusa** a conexão
  (não há fila). O AutoDJ não tem modo "só com ouvinte".
- Para ter o comportamento pedido: **porteiro** sempre no ar (recebe o clique,
  `compose up` do Azuracast, espera o mount, redireciona) + timer que para após N
  min com 0 ouvintes. Custos honestos: **partida fria no primeiro ouvinte**
  (estimativa 30–90 s, **não medida** — só se mede acordando) e **perda do link
  direto** (`:8600` em VLC/carro/caixa não acorda nada).
- Alternativa sem código: desligada + um comando para subir. Mesmo alívio de
  CPU/RAM, sem promessa de "volta na hora".

### 2. Estacionar = parar agora, guardar tudo, deixar a subida escrita

Não é remover. Os 8 serviços são do projeto compose `omegadrakon-tools`
(`docker/tools-compose.yaml`), então:

```bash
docker compose -f docker/tools-compose.yaml stop flatnotes it-tools cyberchef stirling-pdf
docker compose -f docker/tools-compose.yaml start flatnotes
```

`restart: unless-stopped` não religa o que foi parado à mão — nem depois de
reboot. Dados ficam nos bind mounts de `/home/alex/omegadrakon-tools/`.

Pesos medidos (`docker stats --no-stream`):

| Serviço | RAM | Uso | Destino sugerido |
|---|---|---|---|
| `od-stirling-pdf` | 396,6 MiB | healthcheck | estacionar (maior ganho) |
| `od-flatnotes` | 14,4 MiB | healthcheck | estacionar — mas tem código dentro (`integrations/flatnotes.py` + 3 actions) |
| `od-it-tools` / `od-cyberchef` | 2,1 / 2,0 MiB | healthcheck | estacionar (cosmético) |
| `od-kiwix` | 3,4 MiB | sem log | suplente: estacionar **com prova periódica** |
| `od-homebox` | 23,5 MiB | inventário | fica |
| `filebrowser` / `calibre` / `vaultwarden` | 14,0 / 29,8 / 9,8 MiB | sem log | não mexer sem confirmar com o dono |

Soma dos claramente ociosos: **~415 MiB**, 96 % no Stirling.

- Registrado em `docs/AUDITORIA_USO_STACK.md` (seção de seguimento) e como 3
  checkboxes em `docs/ANALISE_SISTEMA_TODO.md` §4 → **20 → 23 abertos**.
- Nada executado: parar container e mexer na rádio **exigem ordem** do dono.

## §16 — Rádio: custo medido, uso real e o TODO que sobrou (28/11 ~22:10)

**Dono:** *"vamos analisar melhor isso, depois decido. se desligar e religar a
rádio consumir os mesmos recursos, deixar ligado seria a melhor opção. Vamos
voltar ao caderno e ver o que mais temos no TODO que pode ser feito agora"* +
*"lembre que ainda estamos em desenvolvimento, logo tem poucos usuários"*.
**Autor:** Freebuff (Buffy) — só medição e registro; nada parado/reiniciado.

### Custo contínuo (medido)

| Medida | Valor |
|---|---|
| CPU do container | 10,22 CPU-s / 60 s = **17,0 % de 1 núcleo** = **4,3 % dos 4** |
| Por processo | `liquidsoap` 8,85 % · `valkey` 0,50 · `centrifugo` 0,45 · `icecast` 0,30 · `mariadb` 0,25 · `php` 0,20 |
| Acumulado | **12,66 CPU-h em 2,8 dias ≈ 4,5 CPU-h/dia** |
| RAM | 355,8 MiB (4,6 % da máquina) |
| Máquina | busy 10,1 % / idle 89,9 % (4 núcleos) |
| Energia | **não medida**: `intel-rapl` exige root, `sudo -n` indisponível |

**Ligar/desligar × deixar ligada:** um boot custa dezenas de CPU-s; um dia
tocando custa ~16.200 CPU-s. Três ordens de grandeza — a hipótese "custa o
mesmo" não se sustenta. O preço de desligar é indisponibilidade.

### Uso real (log do Icecast, 27/10 → 28/11, 22 dias)

- 8.650 MB servidos; **15 dos 22 dias** com pelo menos uma sessão.
- `172.20.0.1` (o servidor como cliente: painel/chat/radio-pro via tailnet, Edge
  no Windows + `Lavf` = ffmpeg): 373 sessões, 8,39 GB.
- `192.168.0.111` (celular na LAN): 5 sessões, 259 MB (~2,7 h).
- `listeners.current = 0` é o **estado normal entre sessões** de uma rádio
  pessoal — com o sistema em desenvolvimento, isso é prontidão, não desperdício.

**Recomendação revista: deixar ligada.** Se o objetivo for CPU, o caminho barato
é 192 → 128 kbps (configuração, não arquitetura). Checkbox do TODO reescrito com
a premissa nova.

### TODO: 22 abertos, o que dá para fazer agora

**A) só código/medição (posso começar sem compra nem credencial):**

1. **Pré-escuta no `/radio-pro`** — ouvir a faixa em quarentena antes de decidir.
   Destrava os 38 arquivos de `revisar/` (item que hoje depende do dono decidir
   às cegas). Médio.
2. **Link/atalho do Homebox no `/site`** — hoje só responde em
   `127.0.0.1:8470`/LAN `192.168.0.205:8470` e o site não tem link. Pequeno
   (link honesto "só na LAN" ou proxy no portário). Pequeno/médio.
3. **Enxugar prompt/contexto** — premissa já revista em 17/11 (cota é por
   requisição, não por token): o ganho é latência e contexto útil, ~3,3 mil
   caracteres por mensagem no log; `orcamento_janela` já existe. Exige medir
   antes/depois. Médio.
4. **Prova periódica dos suplentes** (`llama-server`, `kiwix`) — teste/timer que
   consulta de verdade em vez de confiar em `Up 2 days`. Pequeno.
5. **Aviso de retorno de energia** — software: Telegram quando o host volta
   (BIOS "AC Recovery" é físico). Pequeno.
6. **Reranker neural** (`CrossEncoderReranker` já existe, desligado) — decisão de
   arquitetura + medição de ganho no RAG; grande risco/benefício incerto.

**B) decisão do dono:** app por papel, I1 semantic cache, quarentena dos 38
arquivos, connection pools (sem demanda — fechar = descartar), OTel/Grafana +
alertas, VRAM no comparador (sem GPU).

**C) compra/físico/credencial:** nobreak com USB, 2º nó, backup off-site, reteste
7B, PIN do Bluetooth, foto→Homebox (visão), inventário Fase Nicky, WhatsApp Meta.

## §17 — Pré-escuta da quarentena e prova dos suplentes (28/11 ~22:45)

**Dono:** *"Implemente a pré-escuta das faixas em quarentena no /radio-pro"* +
*"Implemente a prova periódica dos suplentes (llama-server e kiwix) com falha
alta"* + decisão no meio do caminho: *"rádio ligada, deixe como está"*.
**Autor:** Freebuff (Buffy).

### 1. Pré-escuta no `/radio-pro` (destrava os 38 arquivos)

| Peça | O que faz |
|---|---|
| `integrations/radio_quarentena.py` (novo) | Lista `revisar/` + `reprovadas/` com motivo por faixa e `resolver_faixa()` com trava de caminho |
| `GET /api/radio/quarentena` | Lista (gate `_exige_admin_do_acervo`: sessão do dono + papel admin) |
| `GET /api/radio/quarentena/audio?id=` | MP3 com **Range** (`<audio>` pede pedaços), `no-store` |
| `site/radio-pro.html` | Card "Quarentena — ouça antes de decidir" no bloco do dono, com contagem, motivo e player |

- Só **lê**: não move, não aprova, não apaga. O veredito continua sendo ordem
  do dono (regra 7).
- Travessia testada: `revisar/../acervo.db`, `/etc/passwd`,
  `acervo/...` e `.txt` → **404**.
- Medido no acervo real: **38 faixas** (35 em `revisar/`, 3 em `reprovadas/`).
- `tests/test_radio_quarentena.py`: **28 testes** (listagem, motivos, ordem,
  travessia, gate 401/403, áudio inteiro, 206 com `Content-Range`, 404,
  página e roteador).

### 2. Prova periódica dos suplentes

- `tools/monitor/sonda_suplentes.py` (novo): **llama** = `/v1/models` com
  modelo carregado (`--gerar` faz 1 token — medido **19 s** a frio, por isso
  fica fora do padrão); **kiwix** = `/catalog/v2/entries` com ZIM no catálogo
  (servidor sem acervo montado reprova).
- **Falha alta**: código de saída 1 + `log`/journal + Telegram **só na
  transição** (ok→falha, falha→ok), estado em `data/suplentes_state.json`.
- `systemd/od-suplentes.service` + `.timer` (1 h) — instalados e provados:
  `Result=success`, `ExecMainStatus=0`, journal
  `✓ llama: modelo carregado … (2 ms)` / `✓ kiwix: 14 ZIM no catálogo (2 ms)`,
  próximo disparo em 1 h (`list-timers`).
- `tests/test_sonda_suplentes.py`: **28 testes**.

### 3. Rádio: decisão registrada

**"Rádio ligada, deixe como está"** — nada tocado (nem bitrate); o "porteiro"
saiu do plano. Checkbox do TODO fechado com a decisão + a medição.

### 4. Validação e o que falta

- Gate focado: **497 passed** (`test_api`, `test_radio_*`,
  `test_sonda_suplentes`, `test_systemd_units`).
- Gate completo: **5939 passed / 16 skipped / 2 failed** — as **2 falhas
  pré-existentes** de `test_rag` (a pergunta de clima do gate não era
  bloqueada), já registradas em 26/11 e não tocadas aqui.
- `test_api` passou a exigir **150 rotas** (as duas novas; públicas no
  dispatch, gate do dono no handler).
- **Sem restart**: o timer já está ativo, mas as rotas dependem do binário novo
  → `/radio-pro` passa a mostrar a quarentena no próximo restart do `od-core`
  (regra 7.3 pede gate verde; com 2 falhas pré-existentes, fica para ordem).

## §18 — Restart do `od-core` e prova da pré-escuta (29/11 ~04:16)

**Dono:** *"Reinicie o od-core e confirme no /radio-pro que a quarentena lista
as 38 faixas"*. **Autor:** Freebuff (Buffy).

- `systemctl --user restart od-core.service` → rc 0; `/health` respondeu em
  **~6 s** (antes: `Up 2 days`, PID 932556).
- `/health` **ok=True, status=up, uptime_s=95**, **34 checks em `up`**
  (`units_instaladas` incluído — a `od-suplentes` está entre as instaladas),
  `transitorios=[]`. O primeiro `GET /health` sem header devolveu 401
  (`unauthorized`): é o gate, não degradação.
- **`GET /api/radio/quarentena` → 200, `ok=True`, `total=38`**
  (`revisar` 35, `reprovadas` 3), com motivo por faixa.
- **Áudio com Range** na 1ª faixa: **206**, `audio/mpeg`,
  `Content-Range: bytes 0-1023/4830381`, 1024 bytes.
- Página servida em `/site/radio-pro.html` contém o card
  (3 ocorrências de `qtPlayer`/"Quarentena — ouça antes de decidir"); anônimo
  em `/radio-pro` → **302** para `/chat?next=/radio-pro` (gate intacto).
- Journal pós-restart: nenhum `error`/`traceback`/`exception`.
- **Não visto no navegador**: a confirmação é pela API que a página consome +
  HTML servido. O dono logado deve ver o card com "38 faixa(s) esperando
  decisão" ao abrir `/radio-pro`.
- Versão segue **1.47.0+2085** (o restart não bumpou; o bump e o APK continuam
  sendo passo separado).

## §19 — Decisões na quarentena + calibração do RAG (29/11 ~04:50)

**Dono:** *"a quarentena fala que achou parecida com uma versão do acervo... as
duas deveriam estar na lista, a original que ele diz estar no acervo e a
bloqueada. ja consigo ouvir a musica, agora preciso realizar as correções como
mudar o cantor, nome da musica se estiver errado, apagar se realmente não
quero"* + triagem: *"A Maçã é duplicata, desejo apagar; o pot-pourri de Al
Capone é diferente; muitas estão como desconhecido e é o Raul Seixas"*.
Antes: *"Conserte as 2 falhas antigas de calibração do RAG"*.

### 1. RAG: as 2 falhas antigas (causa medida)

- A pergunta de clima do gate voltou a passar por **dois** motivos: (a) um
  trecho da **nossa própria transcrição** citando a pergunta palavra por
  palavra (overlap **1,0**); (b) um chunk de TODO list que casava só o adjetivo
  **"grande"** (ov 0,271 / cos 0,458 / comb 0,420). A higiene do texto novo
  resolveu (a) — mesma receita de 20/10; (b) é estrutural: **um termo comum
  não é evidência**.
- Regra nova, **medida**: com **um único** termo em comum, o trecho só entra se
  aquele termo carregar **≥36 %** do peso da pergunta **ou** se o cosseno for
  **≥0,47** (`FRACAO_TERMO_UNICO` / `COSSENO_TERMO_UNICO` em `memory/rag.py`).
  Grid 11 × 12 em denso **e** híbrido (4616 chunks): **72 células válidas**
  com 8/8 relevantes + 8/8 irrelevantes + 6/6 parafrases; falso positivo em
  ov 0,271/cos 0,458 e acerto mais fraco de termo único em cos 0,505 → margem
  +0,09 no overlap e +0,035 no cosseno.
- **Gate completo verde: 5967 passed, 16 skipped, 0 failed.**

### 2. Quarentena: as duas na tela, e as decisões

- Cada faixa agora mostra **a parecida no acervo** (até 3): `Artista — Título
  (95 %)`, com a régua do dedupe (núcleo do título + `SequenceMatcher` ≥0,85,
  mesmo artista). Contenção só vale para título **raro** no acervo
  (`LIMITE_DF_CONTENCAO`): "Você" casava com "Acredite em Você"/"Boa Sorte pra
  Você" — 3 "originais" falsas; "Gita" e "Al Capone" aparecem 1× cada e são a
  pista certa.
- **✎ Corrigir**: edita artista/título, renomeia no padrão
  `Artista - Título.mp3` **e grava TPE1/TIT2** (mutagen entrou no
  `requirements.txt`; o pipeline prefere as tags ao nome). Campo omitido
  mantém o atual.
- **🗑 Apagar**: exige `confirmar=true` no corpo e confirmação no navegador.
- **Bulk**: botão "Corrigir o cantor das 'Desconhecido'" (lote só de artista).
- Rotas novas: `POST /api/radio/quarentena/editar` e `.../apagar` (gate do
  dono); `test_api` agora exige **152 rotas**.

### 3. A triagem que o dono pediu (executada via API)

- **A Maçã apagada**: `revisar/Desconhecido - A Maçã (Bonus Track).mp3`
  (4.830.381 bytes) — era duplicata da "A Maçã" do acervo (95 %).
- **11 faixas "Desconhecido" → Raul Seixas** (nome **e** tags): medley do Al
  Capone, I Am (Gita), Quero Mais, Você, As Minas do Rei Salomão,
  Desconhecido, Metamorfose Ambulante (duplicada), Paranóia, Be Bop a Lulla,
  Caminho II, Introdução: Good Rockin' Tonight.
- Estado final: **37 faixas** (34 em `revisar/`, 3 em `reprovadas/`),
  **0 "Desconhecido"**. O medley continua na quarentena (é diferente das
  originais, como o dono disse) agora mostrando as 3 originais que ele cita.

## §20 — Ouvir o acervo e aprovar (29/11 ~05:20)

**Dono:** *"preciso ouvir a do acervo para comparar. Como faço para aprovar a
musica e ela entrar no acervo?"* + *"Adicione na quarentena um botão para mover
a faixa aprovada para o acervo já com o nome corrigido"* + *"mostre o pareamento
das 6 faixas que ficaram sem original"*.

### 1. Ouvir a versão do acervo

- `GET /api/radio/quarentena/acervo-audio?caminho=acervo/...` — streaming com
  Range (206), **só** para caminho registrado no `acervo.db` **e** dentro de
  `acervo/`; qualquer outra coisa dá 404.
- Na tela, cada parecida ganhou **“▶ acervo”**. Provado ao vivo:
  `acervo/Outros/Raul Seixas - Al Capone.mp3` → **206**, `audio/mpeg`,
  `bytes 0-1023/3860188`.

### 2. Aprovar (entra no acervo de verdade)

- Botão **✓** na faixa → escolhe o gênero (select com as pastas de
  `acervo/`) → `POST /api/radio/quarentena/aprovar {"id", "genero"}`.
- O que a aprovação faz é o **mesmo caminho do pipeline**: move para
  `acervo/<gênero>/Artista - Título.mp3` e roda
  `radio_cantores._ressincronizar()` → `indexar_acervo()` +
  `exportar_playlists_m3u()` + `publicar_azuracast()` no venv do acervo
  (`/home/alex/dados/musicas/venv/bin/python`, existe). Sem uma segunda
  implementação de índice/playlist.
- Usa o **nome atual** do arquivo: ✎ primeiro se estiver errado. Sem artista →
  **400** (`artista_obrigatorio`); destino existente → **409** (`ja_existe`),
  nada é sobrescrito; sync que falha **não desfaz** a mudança (`sync=false`).
- `test_radio_quarentena.py` agora **67 testes**; `test_api` exige **154
  rotas**. `od-core` reiniciado.

### 3. As 6 faixas sem original no acervo (medido)

1. `revisar/Raul Seixas - Quero Mais (feat. Wanderléa)` — 4,4 MB
2. `revisar/Raul Seixas - Você` — 4,3 MB
3. `revisar/duplicadas/Raul Seixas - Desconhecido` — 5,3 MB
4. `reprovadas/Raul Seixas - Be Bop a Lulla` — 0,6 MB
5. `reprovadas/Raul Seixas - Caminho II` — 1,3 MB
6. `reprovadas/Raul Seixas - Introdução: Good Rockin' Tonight` — 1,2 MB

As 3 primeiras não têm título igual/parecido no acervo (as duas primeiras têm
título comum curto — a contenção de título comum foi recusada de propósito); as
3 de `reprovadas/` falharam por qualidade, não por duplicata.

## §21 — Vinhetas (29/11 ~05:40)

**Dono:** *"gostei das três músicas com menos de um minuto, mas não quero
colocar elas no acervo normal, quero jogar como vinhetas"*.

- As três são exatamente as de `reprovadas/`: **26,5 s** (Be Bop a Lulla),
  **55,9 s** (Caminho II) e **50,6 s** (Introdução: Good Rockin' Tonight) — as
  reprovadas por duração.
- Botão **📢** na quarentena → `POST /api/radio/quarentena/vinheta`:
  move para `vinhetas/` (host, **fora de `acervo/`**, fora do `acervo.db` e das
  playlists de gênero), copia para `media/vinhetas/` da estação, roda
  `azuracast:media:sync` e **atribui à playlist `vinhetas` (id 2)** — a mesma
  do `anuncio_musica.mp3`.
- **Bug medido e corrigido:** o comando de sync do pipeline
  (`docker exec … azuracast azuracast_cli …`) **não existe** no container (o
  entrypoint não é o binário); o certo é `docker exec -u azuracast azuracast
  azuracast_cli azuracast:media:sync nicky`. E o termo de busca da API ia sem
  URL-encode (espaço/acento/“⧸” quebravam o `Request`) — corrigido com
  `quote()`. Sem isso a faixa ficava no disco e **fora** da playlist.
- Estado final da playlist `vinhetas`: **5 faixas, 159 s** (as 3 novas + as 2
  locuções), cada uma com `playlists: ["vinhetas"]`.
- Quarentena: **31** (25 em `revisar/`, 5 em `duplicadas/`, 0 em
  `reprovadas/`). `tests/test_radio_quarentena.py`: **73**.
- **Uso ao vivo do dono no meio do turno** (journal): 05:30 aprovou o medley
  do Al Capone, 05:32 apagou a “Thor (Ao Vivo)”, 05:34 aprovou “Be Bop a Lula
  (Ao Vivo)”, 05:38 apagou “Blue Moon (Ao Vivo)” — ou seja, os botões novos
  estão sendo usados de verdade.

## §22 — Atualizador do acervo + TODO da curiosidade (29/11 ~06:15)

**Dono:** *"vamos jogar todas as músicas da quarentena que aprovar em outros,
depois você roda um atualizador que reclassifica e coloca a letra e tudo o mais
que faltar"* e, em seguida, *"coloque no TODO: quero apagar ou trocar a
curiosidade da música. Se apagar o sistema vai gerar outra."*

- Aprovação já entra em **`acervo/Outros/`** por padrão (o select vem em
  “Outros”); a reclassificação de verdade é do atualizador — o dono quer
  aprovar rápido e deixar a ordem para depois.
- Novo **`tools/atualizar_acervo.py`** (CLI, `--json`, flags por etapa):
  1. **enriquece** o que falta no `acervo/` com a mesma função do pipeline
     (`enriquecer_pendentes_em_lotes`: curiosidade/TIT3, pronúncia, ano, gênero
     via Gemini; sem chave, `enriquecer_fallback`);
  2. **reclassifica** por TCON (`classificar_por_genero`);
  3. **reindexa + publica** (`radio_cantores._ressincronizar`);
  4. **aquece as letras** no cache da área do ouvinte (`letra_da_musica`).
- **Dívida encontrada e zerada:** 141 faixas ainda tinham a curiosidade
  genérica “curiosidade pendente” (fallback antigo). O atualizador passou a
  tratar esse texto como **falta** e o Gemini reescreveu — o acervo ficou com
  **0** sem curiosidade, **0** sem gênero e **0** com placeholder (503 faixas).
  Gêneros reequilibrados: Gospel 159, Outros 116, Rock 87, MPB 45, Pop 36,
  Internacional 30, Sertanejo 20, Eletrônica 10.
- Playlists do AzuraCast republicadas com os pesos novos (Gospel 159,
  Outros 116, Rock 87, Internacional 30).
- `tests/test_atualizar_acervo.py`: **15** testes (ordem das etapas, flags,
  venv ausente, parsing do `RESULTADO:`, cache de letras, limites).
- **TODO (`docs/ANALISE_SISTEMA_TODO.md` §9):** item novo do dono — apagar ou
  trocar a curiosidade de uma faixa pela tela; **apagar ⇒ o sistema gera
  outra**. Ficou registrado com o escopo técnico (TIT3 + `acervo.db`, reusar o
  enriquecedor, decidir imediato × fila). Não foi implementado: é item de TODO.
