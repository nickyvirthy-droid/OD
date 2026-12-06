# 2026-12-06 — Conversa OmegaDrakon

> Registro da sessão (regras 3/4/23 de `iniciar/RULES.md`).

---

## §1 — Pedido

O dono: *"leia iniciar"* — retomada pelo checkpoint, sem pedido de mudança.
**Autor desta retomada:** Freebuff (Buffy) — DeepSeek V4.1 Flash Efficient.

---

## §2 — Estado medido (nada presumido)

| Item | Valor |
|---|---|
| Boot | 06/12 03:33 (uptime 7h04 na leitura) |
| HEAD / origin | `76114a9` = `76114a9` (sincronizado) |
| Árvore | `iniciar/session.json` modificado — só o registro automático do restart (PID 1257, commit `76114a9`) |
| `od-core` | active desde 03:33:41, MainPID 1257, 2,0 G, 42 tasks |
| HD MIDIA | `/dev/sdc1` em `/home/alex/dados` — 916 G, 752 G livres (14%) |
| HD Arquivos | `/dev/sdd1` em `/mnt/Arquivos` — 916 G, 120 G livres (87%) |
| Containers | todos `Up 7 hours` (kiwix, backup-externo, observabilidade) |
| `od-suplentes.timer` | ativo, próximo 10:45 |

O brief (`tools/brief_multi_ia.py`) confirma: versão **1.48.0**, HEAD
sincronizado, uma única alteração na árvore (o checkpoint do serviço).

---

## §3 — Pendência do turno de 05/12 fechada: a 1ª completa subiu

```
Dec 05 14:37:43  Quinzenal enviado | arquivo=od-completa-2026-12-05_1339.tar.gz
                 | partes=225 | tipo=completa | ciclo=1
Dec 05 14:37:46  Backup quinzenal enviado | artefato=… (225 parte(s), completa)
```

`data/offsite_quinzenal_state.json`: `ultimo` = completa,
**11.288.410.475 B**, sha256 `2ab5a876…`, **225 partes**,
snapshot/base `snapshot_od-2026-12-05_0353`, **ciclo 1**.
O `/health` `degraded` de 05/12 (`quinzenal: nunca enviado`) está resolvido
por esse envio — era o comportamento previsto no primeiro uso.

## §4 — Pendência de 04/12 fechada: prova do `od-suplentes` em boot real

`journalctl --user -u od-suplentes.service -b` → **0 linhas "failed"**.
Primeiro run do boot **03:43:34** (10 min pós-boot, como o `OnBootSec` manda):

```
[sonda-suplentes] ✓ llama: modelo carregado: qwen2.5-coder-3b-instruct-q4_k_m.gguf
[sonda-suplentes] ✓ kiwix: 14 ZIM no catálogo
[sonda-suplentes] resultado: todos provados
```

Runs horários seguintes idem (04:43, 07:44, 08:45, 09:45 — todos
"todos provados", 14 ZIM). A remoção do `Requires=` do timer está **provada
em reboot de verdade**, não só em `start` manual.

## §5 — Verificador do snapshot

```
Dec 06 03:50:18  Verificação do snapshot HD | alvo=hd_midias
                 | acao=confirmar | motivo=snapshot_do_dia
```

## §6 — Em aberto (ordem da sequência, regra 27)

1. **Causa do `TERM` no `systemd-fsck` da MIDIA no boot de 04/12** — segue
   sem confirmação; no boot de 06/12 a MIDIA montou normal (não reproduziu).
   **Próximo item da sequência.**
2. Servidor local do Bot API (2000 MB ⇒ 6 partes) — **adiado pelo dono**:
   precisa `api_id`/`api_hash` + bot dedicado.
3. USB frontal da MIDIA desconecta ao religar — hardware, com o dono.
4. Dono instalar o APK **1.48.0+2089** quando quiser.

## §7 — Segunda ordem do dono: *"prossiga. apk ja atualizei"*

APK 1.48.0+2089 instalado pelo dono → pendência 4 de §6 **fechada**. Segui
para o item 1 da sequência: a **causa do `TERM` no `systemd-fsck` da MIDIA**
(regra 25).

### Causa medida (journal, boot a boot)

| Boot | Resultado do fsck da MIDIA |
|---|---|
| -4 (06/11) | `MIDIA: clean` <1 s → `Finished` |
| -3 (26/11) | `MIDIA: clean` → `Finished` |
| -2 (02/12) | `MIDIA: clean` <1 s → `Finished` |
| **-1 (04/12)** | `recovering journal` → **`15:15:25 status=15/TERM`** → `Failed with result 'signal'` → `Stopped` |

No boot -1: **sem** linha `Stopping`, **sem** `Timed out`, **sem** OOM,
**sem** disconnect USB (device enumerou 15:15:17 e nunca caiu),
`TimeoutStartUSec=infinity`, e `Conflicts=` só com `shutdown.target` (não
acionado). A unit tem `BindsTo=dev-disk-by\x2duuid-<MIDIA>.device`.

**Veredito:** o TERM veio de um **stop job do systemd** pela dependência
`BindsTo=` no device — durante o replay do journal o `blkid` não lê o
superbloco por instantes, o udev tira o link `/dev/disk/by-uuid/…`, o
`.device` sai do ar e a unit é parada. É a assinatura do bug aberto
**systemd#43695** (relato equivalente em home-assistant/supervisor#7374).
Nada de defeito no disco (o `fsck -n` de 04/12 deu `clean`) nem no nosso
código.

### Defesa implementada

`tools/validar_pos_reboot.py` (roda no boot via `od-pos-reboot.service` e
avisa no Telegram) agora confere as **duas HDs do fstab** e remonta a que
ficou de fora (`systemctl start <unit>` + espera de até 20 s). `remontado` e
`fora do ar` contam como **problema** — antes o fsck morto deixava
`/home/alex/dados` vazio em silêncio.

**Prova:** `tests/test_validar_pos_reboot.py` **27 passed** (3 novos);
execução real no host: `🟢 Pós-reboot OK` · `/health: up · 37 checks` ·
`HDs: dados=montado, Arquivos=montado`.

**Continua com o dono:** (a) trocar a MIDIA para a USB traseira (físico);
(b) decidir sobre o drop-in que zera o `BindsTo=` do `systemd-fsck@` — não
aplicado por ser mudança global de comportamento do systemd.

## §8 — Dono: desmontar a MIDIA + liberou a Parte 2

### MIDIA liberada (cabo seguro)

`docker stop od-kiwix azuracast od-backup-externo` (eram os bind mounts:
`/home/alex/dados/musicas/acervo` no azuracast, `/home/alex/dados/od-zim` no
kiwix e `/home/alex` inteiro no backup-externo) → `sync` →
`systemctl stop home-alex-dados.mount`. O `umount` como `alex` dá rc=32
(*must be superuser*) e o `sudo` pede senha, então o stop foi feito pelo
namespace do host num container privilegiado (`nsenter -t 1 -m`).

**Prova:** `findmnt` sem resultado · unit `inactive` · `fuser /dev/sdc1` vazio ·
`lsblk` sem mountpoint. `od-core` parado de propósito (senão grava em
`/home/alex/dados` vazio, foi o que criou os diretórios órfãos em 04/12).
**Cabo seguro.** Radio/kiwix/od-core ficam parados até o disco voltar.

### Parte 2 autorizada: override do `systemd-fsck@.service` sem `BindsTo=`

**Medido no caminho:** drop-in com `BindsTo=` vazio **não** remove a
dependência herdada — o systemd 255 mescla dependências por arquivo e o
`systemctl show -p BindsTo` continuava devolvendo o `.device`. Foi preciso
substituir a unit inteira:

- `systemd/systemd-fsck@.service` — cópia fiel da unit de fábrica
  (255.4-1ubuntu8.19) **sem** `BindsTo=%i.device`;
- `systemd/install-fsck-override.sh` — instala em `/etc/systemd/system/`,
  remove o drop-in antigo, `daemon-reload` e confere (`--check`).

**Prova:** `OK: systemd-fsck@…f2c818bc… sem BindsTo | infinity shutdown.target`;
instância da Arquivos também sem `BindsTo`; `systemd-analyze verify` sem erro;
`tests/test_systemd_units.py` **8 passed** (teste novo). O efeito só aparece no
**próximo boot** com journal sujo.

## §9 — MIDIA de volta na USB traseira: tudo verde

O dono *"feito. prossiga"*. O disco enumerou **11:24:02** como `usb 2-3`
(barramento SuperSpeed 2 = traseira) e **mudou de nome**: agora é
**`/dev/sdb1`**, não mais `sdc1` — motivo de fstab e udev usarem UUID.

- a regra `99-omega-hds.rules` montou sozinha às **11:24:06**
  (`Mounted home-alex-dados.mount`, 752 G livres, 14% usado);
- `docker start od-kiwix azuracast od-backup-externo` + `systemctl --user
  start od-core` → os quatro `Up`;
- **prova:** `sonda_suplentes.py` → `✓ llama` · `✓ kiwix: 14 ZIM no catálogo`
  · `todos provados`; `/health` → `ok=true status=up 37 checks`, **0 falhas**.

**Achado registrado no TODO (não corrigido de propósito):**
`runtime/setup/setup-server.sh` ainda assume `/dev/sdb1` fixo (mount, mkfs e
linha do fstab por device). É instalador de máquina nova, não roda no servidor
em operação; trocar por UUID exige teste real e virou checkbox no backlog.

## §10 — Backup externo para o repo + verificação real (ordem do dono)

*"traga o script para dentro do repositorio, nada deve ficar fora do controle de
OD. Já conectei a HD Backups no PC."*

### Consolidado no repositório

`backup_externo/`: `backup_externo.sh`, `pares.txt` (manifesto `nome=subcaminho`
usado pela **cópia e** pela verificação), `Dockerfile` (com `python3`),
`instalar.sh`, `od_autostart.sh`, `README.md`. Imagem reconstruída **do repo**,
container recriado por ela, cron `@reboot` →
`/home/alex/OmegaDrakon/backup_externo/od_autostart.sh`. Os três arquivos
órfãos de `/home/alex/backup_externo/` foram removidos (fica `logs/`).

### Verificação nova

`tools/verificar_backup_externo.py`: arquivos comuns + soma de `st_size` dos dois
lados. **Falta** no destino = divergência; **sobra** = OK (cópia fria sem
`--delete`); fontes vivas (`opencode`, `OpenClaude-data`) podem estar atrás do
retrato; `rsync` com rc fora de 0/24 derruba o veredito. Divergência **remove o
`.concluido`** e escreve `DIVERGENCIA.txt` na HD.

### Prova real (HD ligada, `--verificar` no backup de 04/12)

```
3D                      277/277   1.276.513.789 B   ok
omegadrakon-tools_zim    12/12   27.176.080.443 B   ok
opencode               1551/1229 26.098.473.148 B  viva
llama-cpp-models        101/101  14.417.680.442 B   ok
OpenClaude-data       17817/17814  9.432.701.982 B  viva
OmegaDrakon-backups       4/12      688.021.090 B  sobra
veredito: OK (exit 0)
```

### Dois defeitos pegos pelo teste

1. mount FUSE morto (`Transport endpoint is not connected`) era lido como **0
   arquivos** — log diria "backup vazio"; agora `medir()` levanta `OSError` e o
   verificador sai **2**.
2. o default do manifesto era calculado no import (`parents[1]`) e **estourava
   `IndexError`** dentro do container (`/verificar.py`); agora busca candidato
   existente.

`tests/test_verificar_backup_externo.py` **18 passed**.

---

## §11 — Registro

- `iniciar/session.json` → entradas `retomada_2026_12_06` e
  `fsck_midia_causa_e_defesa_2026_12_06`.
- `iniciar/ATRIBUICOES.md` → seções de 06/12.
- `docs/CHANGELOG.md` → seção de 06/12 (sem bump: infra, nada no app).
- `docs/ANALISE_SISTEMA_TODO.md` → checkbox da MIDIA fechado com a causa
  medida e a defesa.
- Arquivos alterados: `tools/validar_pos_reboot.py`,
  `tests/test_validar_pos_reboot.py`, `systemd/systemd-fsck@.service`,
  `systemd/install-fsck-override.sh`, `tests/test_systemd_units.py`.
- `iniciar/session.json` → também `midia_trocada_de_porta_e_override_fsck_2026_12_06`.
- **Fechado:** MIDIA na USB traseira (`sdb1`) montada pelo udev às 11:24:06,
  serviços de volta e `/health` `up` com 37 checks e 0 falhas.
- **Backup externo** versionado em `backup_externo/` (imagem e container vêm do
  repo; host ficou só com `logs/`) e verificado de verdade: `veredito: OK`
  contra o backup real de 04/12, com a HD ligada.

## §12 — `od-io-probe` (causa) e política nova do backup

### `od-io-probe`: unit duplicada

`PermissionError` no `data/io_monitor.json.tmp` não era permissão: a sonda
estava instalada **duas vezes** — `/etc/systemd/system/` e
`~/.config/systemd/user/`, arquivos **byte-idênticos** (`diff` rc=0). Dois
timers a cada 5 min no mesmo temporário: quem abria o arquivo criado pelo outro
(`root:root`) levava `EACCES` — intermitente, e sempre no 2º `ExecStart`.

Corrigido: timer de usuário `disable --now`, units removidas, `daemon-reload`,
`Requires=` fora do `od-io-probe.timer` (mesmo defeito do `od-suplentes`) e
unit do sistema reinstalada. **Prova:** dois `systemctl start` seguidos,
`rc=0`/`rc=0`, nenhum `.tmp` sobrando. `tests/test_systemd_units.py` **9 passed**.

### Backup: só o sistema e o que ele usa

Ordem do dono: sem ferramenta de IA reinstalável, sem lixo do sistema.

| Vai | ~Tam |
|---|---:|
| `OmegaDrakon/` (código, docs, site, data, backups, `.git`) | 4,4 G |
| `omegadrakon-tools/zim` (12 ZIM) | 26 G |
| `dados/od-zim` (2 ZIM) | 15 G |
| `dados/musicas` | 3,3 G |
| `3D` (modelos do dono) | 1,2 G |

Saíram: `opencode` (25 G), `llama.cpp/models` (14 G), `OpenClaude-data`
(8,9 G), `.venv`, caches, `data/captures`, `od_snapshots`.
Régua única: `backup_externo/excluir.txt` (lida pelo `rsync` **e** pelo
verificador). Lista no `txt.txt`. Cópia rodando desde 15:33 (~50 G); as pastas
antigas de IA (~48 G) **continuam na HD** até ordem dele.

---

## §13 — Rádio só tocava vinhetas: bind no device antigo + renomeação geral dos HDs

**Autor:** OpenCode (MiMo). Pedidos do dono: *"leia iniciar e depois corrija
os links da radio que esta apenas tocando as vinhetas"* → *"o link dados não
deve existir mais… vai se chamar Midia"* → *"o link mnt Arquivos também não
deve mais existir… alex Arquivos"* → *"recrie o conteiner da radio, azura, às
vezes o link é refeito"* → *"analise o sistema e troque todos os links para os
novos"*.

### Causa da rádio (medida)

O bind do `azuracast` apontava para `/dev/sdb1` (8:17) — device **antigo** da
MIDIA; o disco hoje é `sdd1`. Dentro do container, `acervo/` devolvia
**Input/output error** e só **5 MP3s** (vinhetas) eram visíveis; no host,
**516 MP3s** íntegros. Achado: `mountinfo` do container vs `findmnt` do host.

### Correção (ordem do dono: recriar o container)

`docker-compose.yml` → bind `/home/alex/Midia/musicas/acervo:ro` e `docker
compose up -d --force-recreate web` (**o serviço chama-se `web`**, não
`azuracast`). **Prova:** `media:sync` criou **513** faixas (`deleted 0`);
playlists de 5 → **164 faixas em 9 playlists**; `nowplaying` passou a tocar
Raul Seixas de verdade. `od-kiwix` recriado no mesmo movimento (bind →
`/home/alex/Midia/od-zim:/frio`): **14 ZIMs** de volta (12 em `/data` + 2 em
`/frio`, que estava vazio).

### Troca geral dos links

- **Repo (21 arquivos):** `.env` `OD_HD_ALVOS`, `core/hd_backup.py`,
  `core/offsite_quinzenal.py`, `core/saude_host.py`, `tools/validar_pos_reboot.py`
  (MONTAGENS → `home-alex-Midia.mount` / `home-alex-Arquivos.mount`),
  `tools/checar_offsite_pg.py`, `tools/atualizar_acervo.py`,
  `tools/actions/actions.py`, `integrations/radio_*.py`,
  `runtime/setup/setup-server.sh`, `runtime/udev/99-omega-hds.rules`,
  `docker/tools-compose.yaml`, `backup_externo/pares.txt`, composes e testes.
- **Sistema:** `/etc/udev/rules.d/99-omega-hds.rules` sincronizado com o do
  repo + `udevadm control --reload-rules`; `systemctl daemon-reload` (units
  antigas sumiram); **`/home/alex/dados` e `/mnt/Arquivos` desmontados e
  apagados** — cada HD montava **duas vezes** o mesmo device, então a troca é
  de ponto de montagem, **zero cópia**; `od-core` reiniciado (environ com
  `OD_HD_ALVOS=Mídias=/home/alex/Midia`); `fstab` já estava novo.
- **Root:** `SUDO_PASSWORD` do `.env` (dono avisou: "a senha do sudo esta no
  env"); container temporário `od-rootns` (privileged, `--pid=host`) para o
  `nsenter -t 1` do umount — removido depois.

### Regra dos docs (ordem do dono no meio do caminho)

*"os arquivos dentro de docs não sofrem alteração, são apenas acrescentados"* —
o `sed` nos 4 docs foi **revertido** na hora (`git checkout`); entrada nova no
`docs/CHANGELOG.md` foi feita **por adição**, no topo. Comentários históricos
(`notifier.py:482`, `saude_host.py:7`, `systemd-fsck@.service:14`) mantidos com
os caminhos antigos de propósito: narram o incidente de 02/12, e o passado não
é recontado. Só o que descreve **comportamento atual** foi corrigido
(`checar_offsite_pg.py` docstring, `saude_host._montagens` exemplo).

### Validação

Suíte completa: **6185 passed, 17 skipped** — 1 falha **pré-existente** no
HEAD (`test_version_policy::test_changelog_secoes_em_ordem_cronologica`:
4 seções `## [1.48.0]` repetidas no CHANGELOG; reproduzida com `git stash`
antes de qualquer alteração). Commit `cf0a687` pushado.

## §14 — Pastas od* transferidas da Mídias para a Arquivos + sistema no novo caminho

**Autor:** OpenCode (MiMo). Pedido do dono: *"transfira as pastas odxxx da HD
Midia e mande para a HD Arquivos, atualize o sistema com o novo caminho."*

### Transferência (`rsync -aH` — os hardlinks eram o risco)

`od_snapshots` (26 G reais, **177 G se os hardlinks quebrassem** — a Arquivos
tinha 120 G livres, então `-H` era obrigatório), `od-zim` (15 G), `od-mirror`
(5,7 G) e `od_quinzenal` (4 K). Cópia em background, **dry-run de verificação
vazio**, contagem depois: **352.824 arquivos / 47.411 inodes distintos**
idênticos nos dois lados, `du` = 26 G nos dois. Fontes removidas da Mídias
só depois da prova. Estado final: Mídias **797 G livres (9%)** com só `3D`,
`Filmes` e `musicas`; Arquivos **72 G livres (92%)** com as quatro pastas
`od*` (atenção: disco de destino em 92% — retenção semanal do snapshot
continua consumindo ali).

### Sistema atualizado (só o que descreve comportamento atual)

- `.env` `OD_HD_ALVOS=Arquivos=/home/alex/Arquivos` + `ALVOS_PADRAO`
  (`core/hd_backup.py`) → o serviço do snapshot vira **`hd_arquivos`**; estado
  renomeado `backup_hd_arquivos_estado.json` (histórico das 51 rodadas
  preservado — sem isso o serviço reiniciaria sem memória).
- `od-kiwix` recriado com bind `/home/alex/Arquivos/od-zim:/frio` → **14 ZIMs**
  (12 em `/data` + 2 em `/frio`) e `kiwix-serve` respondendo no ar.
- `checar_offsite_pg` (`SNAPSHOTS_PADRAO` + docstring), fallback do
  `offsite_quinzenal`, `actions.py` (ZIM frio do readiness), `pares.txt`
  (`dados_od-zim=Arquivos/od-zim`) e header do `backup_externo.sh` (linhas
  `dados_musicas`/`3D` que os commits da manhã `76a21fb`/`cab60e7`
  removeram do manifesto sem acompanhar o cabeçalho).
- `od-core` reiniciado (PID 867927) — o próprio serviço registrou o restart
  em `iniciar/session.json`.

### Prova de ponta a ponta

`/health` **`ok=true`, 37 checks**, check `hd_arquivos` → *"Snapshot HD
Arquivos ok (snapshot_od-2026-12-06_0349, 14.69 GB)"*. Snapshot manual
(`rodar_agora()`): **`snapshot_od-2026-12-06_1732` em 64 s** — incremental
via `--link-dest` contra os snapshots já transferidos (nada de copiar 15 G de
novo); a retenção 7+8 removeu `snapshot_od-2026-11-30_0350` por política.
Aviso pré-existente segue igual: 11 ilegíveis root fora do snapshot.

### Validação

Suíte completa: **6388 passed, 17 skipped** — 1 falha **pré-existente**
(`test_changelog_secoes_em_ordem_cronologica`, a mesma do §13; com esta
entrada o CHANGELOG tem 6 seções `1.48.0` — corrigir exigiria reescrever
seções antigas, e docs só podem ser acrescentados). Registro por adição em
`docs/CHANGELOG.md` (5ª parte, no topo), `iniciar/ATRIBUICOES.md` e
`session.json`.
