# 2026-12-05 — Conversa OmegaDrakon

> Registro da sessão (regras 3/4/23 de `iniciar/RULES.md`).

---

## §1 — Retomada pelo checkpoint (leitura)

**Estado encontrado:** as três ordens do dono de 04/12 estavam em curso —
Parte 1 (alvo único da HD) **feita**, Parte 2 (verificador) **código + testes
prontos sem commit**, Parte 3 (quinzenal) **módulo escrito, não compilado**.

- `od-core` active, MainPID 356883; `GET /health` → `ok=True`, 36 checks,
  só `hd_midias` — a Parte 1 já estava no ar.
- Árvore suja com as Partes 1+2+3; HEAD `287090e` == `origin/master`.
- `txt.txt` sem recado novo do dono.

---

## §2 — Parte 3: módulo compilado e testado (53 verdes)

`core/offsite_quinzenal.py` foi compilado, lintado e coberto por
`tests/test_offsite_quinzenal.py` (**53 testes**), espelhando o padrão de
`tests/test_offsite.py` (push falso, env por dict, `urlopen` falso).

**Três bugs reais pegos pela suíte no caminho:**

1. **mtime de symlink é idêntico neste FS.** Medido à mão em
   `/tmp/opencode`: dois links criados em instantes diferentes guardaram
   **o mesmo `st_mtime_ns`**. O diff por `(size, mtime)` deixaria passar
   troca de alvo com mesmo comprimento. **Correção:** symlink agora é
   registrado como `["link", <alvo>]` — o alvo É o conteúdo exato do link.
2. **`DirEntry.readlink()` não existe no POSIX desta build.** Python
   3.12.3 (`posix.DirEntry`) não tem o método — é Windows-only.
   **Correção:** `os.readlink(entrada.path)`.
3. **`estado["base"]` guardava a base do diff** em vez da **fonte do
   envio** — o próximo complementar teria partido do snapshot errado.
   **Correção:** a base do próximo ciclo passa a ser o snapshot que este
   envio representou.

Também normalizei `uid/gid/uname/gname` para 0/removidos em **todos** os
membros do tar (o `filter=` string falha em `tar.add` no 3.12 — só serve
em `extractall`), espelhando o `_empacotar` da casa.

**Suítes vizinhas:** `test_offsite_quinzenal` + `test_offsite` +
`test_hd_backup` + `test_backup` + `test_checar_offsite_pg` → **229 passed**.

---

## §3 — Fiação no launcher

`runtime/launcher.py` ganhou, espelhando o bloco do off-site:

- `build_quinzenal(push)` — constrói o serviço ou `None` (fora por
  construção sem `OD_OFFSITE_CHAT`/token; `OD_QUINZENAL=0` desliga);
- `_run_quinzenal_forever(svc)` — `asyncio.to_thread(svc.tick)`: montar
  um tar de 15 GB e subir 215 partes é I/O pesado e não pode prender o
  event loop do Telegram/WebSocket;
- registro no `/health` + `_supervise("quinzenal", …)` ao lado do off-site.

---

## §4 — Gate canônico

`pytest --cov --cov-config=.coveragerc --cov-fail-under=90 -q`:

> **6363 passed / 17 skipped / 0 failed** em 440 s — cobertura
> **90,15%**, `Required test coverage of 90% reached`, `EXIT=0`.

Piso **não** afrouxado, nenhum arquivo omitido do `.coveragerc`.

---

## §5 — Pergunta do dono: por que as partes têm 48 MB?

**Pedido do dono** (ao ver "215 partes de 48 MB / 10,77 GB"):

> *"porque as partes tem esse tamanho? não podem ser maiores? Instale um
> programa se precisar que isso seja feito."*

### Resposta medida

A nuvem do Telegram (`api.telegram.org`) impõe **50 MB por arquivo** para
bot — Bot API 10.5 (nov/2026), verificado na documentação oficial:

> *"Bots can currently send files of any type of **up to 50 MB** in size;
> this limit may be changed in the future."*

Os **48 MB** deixam 2 MB de folga porque a requisição é
`multipart/form-data`. **Não existe valor intermediário na nuvem.**

### A alternativa apresentada: servidor local do Bot API

Com `telegram-bot-api --local` o limite sobe para **2000 MB**:

| | Nuvem (hoje) | Servidor local |
|---|---|---|
| Limite por arquivo | 50 MB | **2000 MB** |
| **Partes da completa** (10,77 GB) | **215** | **6** |
| Partes do complementar (~2,9 GB) | ~60 | **2** |

**O que eu instalo (verificado no box):** Docker 29.10.1, cmake presentes,
753 G livres na HD, `gperf` ausente (a imagem Docker resolve). Rodaria em
`127.0.0.1:8081` com `--local`, serviço com restart, **só em localhost**
(esse servidor aceita qualquer token).

**O que precisa dele:** `api_id` + `api_hash` de `my.telegram.org`
(credenciais da conta dele — não tenho e não posso inventar) e decidir
qual bot entra no local: o servidor exige `logOut` do bot da nuvem, e o
upload hoje usa o **@nicky_monitor_bot** (`OD_TELEGRAM_MONITOR_TOKEN`),
que é o bot de **alertas de saúde do sistema** (notifier, presença,
orquestrador — `PAPEIS_BOT` em `runtime/launcher.py`). Trocá-lo de lugar
amarraria a saúde do sistema ao servidor novo: se ele cair, os avisos de
problema calariam justamente quando mais importam.

---

## §6 — Decisão do dono

Duas respostas recebidas:

1. **Tamanho das partes:** *"Manter 48 MB / 215 partes"* — **zero
   dependência nova, zero credencial**. O servidor local do Bot API fica
   **para depois**.
2. **Credenciais:** *"Deixa pra depois"*.

Registrado no CHANGELOG e no README de Versão como **decisão do dono**,
com a tabela do servidor local documentada para quando ele quiser
retomar.

---

## §7 — Bump 1.47.3 → 1.48.0 (versionCode 2088 → 2089)

O dono autorizou explicitamente mexer na linha `OD_VERSION` do `.env`
(arquivo dele — regra da casa: sem ordem explícita não se toca).

Checklist `docs/VERSIONAMENTO.md` §5 cumprido em **todas** as fontes:

| Fonte | Valor |
|---|---|
| `.env` → `OD_VERSION` | `1.48.0` (autorizado pelo dono) |
| `core/capabilities.py` → fallback congelado | `1.48.0` |
| `app/pubspec.yaml` | `1.48.0+2089` |
| `integrations/api/server.py` → `_APP_VERSION_CODE` | `2089` |
| `site/index.html` | badge + card + "Ver os 84 releases" |
| `site/historico.html` | 84 lançamentos, era final 17→05 dez · 18 |
| `docs/CHANGELOG.md` | seção `## [1.48.0]` no topo |
| `docs/README_VERSAO.md` | seção `## [1.48.0]` no topo |

**Por que o APK teve de sair junto:** `pubspec` amarra `versionName` ao
`OD_VERSION`, e a política diz que `_APP_VERSION_CODE` **tem de ser o do
APK publicado em `site/`** (é o que o `GET /app/version` anuncia — o bug
provado no ar em 28/09 anunciava 2017 com o binário 2018). Anunciar 2089
sem binário 2089 mataria a auto-atualização.

`app/build_apk.sh` — **1ª tentativa falhou** (`JAVA_HOME is not set`);
o JDK portátil está em `/home/alex/jdk` (mesmo achado do registro de
02/12). Reexecutado com
`PATH=/home/alex/flutter/bin`, `JAVA_HOME=/home/alex/jdk`,
`ANDROID_HOME=/home/alex/android-sdk`: guarda `tools/verificar_apk_versao.py`
confere os dois APKs em `1.48.0+2089` e publica em `site/`.

**Guardas verdes:** `tests/test_version_policy.py` + `tests/test_api.py`
→ **229 passed** (pegou pelo caminho as contagens do site: `84 Lançamentos`
no index, `84 releases organizados` e `Ver os 84 releases`, além da soma
por era que ficou em 18).

---

## §8 — Pendências do turno

1. **Primeiro upload da completa** (215 partes / 10,77 GB) dispara no
   primeiro tick pós-deploy — o estado nasce vazio ⇒ bootstrap, e já são
   mais de 05:00. **O número foi medido e mostrado ao dono antes de
   subir**, como foi a ordem dele.
2. **Servidor local do Bot API** (2000 MB ⇒ 6 partes) **adiado** por
   decisão dele: precisa `api_id`/`api_hash` + bot dedicado.
3. **HD Backups segue montada** para o dono olhar — desmontar antes de
   ele puxar o cabo (avisado 3×).
4. Causa do `TERM` no fsck da MIDIA no boot de 04/12 segue **sem
   confirmar** (captura no TODO; 0 disconnect USB,
   `TimeoutStartUSec=infinity`).

---

## §9 — Gate final, APK, publicação e deploy

**Gate canônico com todas as mudanças:** `6363 passed / 17 skipped / 0
failed` em 405 s — **cobertura 90,16%** (limiar 90, `EXIT=0`).

**APK:** `app/build_apk.sh` — **1ª tentativa falhou** (`JAVA_HOME is not
set`; o JDK portátil está em `/home/alex/jdk`, mesmo achado do registro
de 02/12). Reexecutado com `PATH=/home/alex/flutter/bin`,
`JAVA_HOME=/home/alex/jdk`, `ANDROID_HOME=/home/alex/android-sdk`: a
guarda `tools/verificar_apk_versao.py` conferiu **`1.48.0+2089` nos dois
APKs** antes de publicar.

**Publicação:** commit **`11cf912`** + **`a07ff66`** (registro do
restart, que o próprio serviço escreve em `session.json`) em
`origin/master`; árvore limpa.

**Deploy:** `systemctl --user restart od-core` verde — PID **1388852**,
`NRestarts=0`. No ar, o journal prova as duas peças novas:

```
Verificação do snapshot HD | alvo=hd_midias | acao=confirmar | motivo=snapshot_do_dia
Backup quinzenal no ar (1 completa + 3 complementares) | … | fatia_mb=48
Loop do backup quinzenal habilitado (1 completa + 3 complementares)
```

**1ª completa em curso:** disparou 13:39:44; tar montado e fechado às
13:49 — `od-completa-2026-12-05_1339.tar.gz` = **11.288.410.475 bytes**
(sha256 `2ab5a876…`), **225 partes** de 48 MB.

> **Correção honesta:** a estimativa que mostrei ao dono antes de subir
> (como ele pediu) dizia **215 partes / 10,77 GB**; o tar real deu
> **225 / 11,29 GB** — **+10 partes (+4,7%)**. Mesma fatia de 48 MB,
> mesma conversão, só a medição prévia subestimou. Avisa-se o número
> real, não o arredondado.

**`/health` saiu `degraded`** por 1 check **não-crítico**: `quinzenal
→ "nunca enviado"`. É **exatamente** o comportamento do `offsite` no
primeiro uso (`core/offsite.py:251` tem o mesmo ramo `nunca enviado`);
fica verde quando a completa terminar. Aviso proativo foi para o dono no
Telegram, com a explicação junto.

**Resumo das regras 15/29 enviado ao Telegram** via `core/telegram.py`
(`montar_telegram` → `TELEGRAM_BOT_TOKEN` + `OD_TELEGRAM_ADMINS`), 1248
chars — as três ordens, a prova, a correção das 225 partes e o aviso da
HD.

---

## §10 — HD Backups desmontada e encerramento

**Pedido do dono:** *"ok, desmonte a HD Backup e prepare tudo para
encerrarmos essa conversa"*.

**Antes de desmontar (sem processo preso):**

- `fuser -vm /mnt/Backups` → **só a entrada do kernel** (`root kernel
  mount`), nenhum processo;
- `lsof +D /mnt/Backups` → vazio; nenhum `/proc/*/cwd` apontando para
  lá;
- `findmnt` → `fuseblk rw,relatime,allow_other` em `/dev/sdb1`.

**Desmontagem:** `umount /mnt/Backups` → **rc=0**; `findmnt` sem
resultado; `df /mnt/Backups` cai para `/`. `sdb1` (**931,5 G**, label
`Backups`) **sem mountpoint** ⇒ **cabo seguro para puxar**.

Estado da HD no desmonte: **399 G usados / 534 G livres / 43%**.

**Registros fechados:** `session.json` (campos `publicacao`,
`deploy_verde`, `primeira_completa`, `hd_backups_desmontada`,
`health_degraded_explicado`, `encerramento`), `ATRIBUICOES.md` e esta
transcrição.

---

## §11 — Registro

- `iniciar/session.json` → entrada `hd_midias_alvo_unico_verificador_quinzenal_2026_12_05`.
- `iniciar/ATRIBUICOES.md` → seções de 04/12 (gap fechado) e de 05/12.
- `docs/CHANGELOG.md` → `## [1.48.0]`.
- `docs/README_VERSAO.md` → `## [1.48.0]`.
- Commits: `11cf912` (release) + `a07ff66` (restart) + encerramento.
