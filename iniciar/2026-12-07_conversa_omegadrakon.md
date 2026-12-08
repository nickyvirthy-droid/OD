# Conversa Omega Drakon — 07/12/2026 (sessão contínua de 06/12)

> Continuação da `2026-12-06_conversa_omegadrakon.md` (transferência das
> pastas `od*` para a HD Arquivos, commit `42e1360`). Este arquivo cobre a
> discussão de **formato de vídeo** e a montagem da **migração Filmes →
> MKV+h264**. Autor: **OpenCode (MiMo)**.

## 1. Pergunta do dono: o que acho do MKV e isso diminui o tamanho?

O dono lembrou de um trabalho anterior que recomendou MKV (não encontrado no
repositório — disse que provavelmente veio do Google) e perguntou: o que eu
acho, isso diminui o tamanho dos arquivos?

**Medição feita nos arquivos dele** (`Arquivos/Temp/Filmes`, 412 vídeos
sondáveis):

| faixa | n | tamanho | horas | bitrate |
|---|---|---|---|---|
| 1080p+ | 20 | 33,9 G | 34 | 2,35 Mbps |
| 720p | 97 | 129,8 G | 178 | 1,74 Mbps |
| 480p-576p | 217 | 231,2 G | 440 | 1,25 Mbps |
| SD (<480p) | 78 | 53,3 G | 139 | 0,92 Mbps |
| **total** | **412** | **448 G** | **791** | **1,35 Mbps** |

Resposta dada: MKV é o invólucro certo para biblioteca caseira (aceita
qualquer codec, legendas, faixas duais; troca de caixa instantânea e sem
perda). **Só trocar a caixa não diminui nada**; re-encode para HEVC
diminuiria ~40–50% mas custa dias de CPU e não é necessário (não há aperto
de disco — a Mídias está com 797 G livres). Os arquivos dele já estão
enxutos; o ganho real do trabalho é **padrão + compatibilidade + direct play
na transmissão** (economia na hora de transmitir, que é o que o dono quer).

### Teoria do dono sobre os MP4 "prontos" — testada

Ele supôs que os MP4 dentro da Mídias (prontos) são os de resolução que não
dá para melhorar. **Medição desmentiu:** os MP4 têm todas as resoluções
(inclusive 1080p) e há MKV em SD. O padrão do trabalho anterior foi o
**codec** (100% h264/hevc nos prontos), não a caixa.

## 2. Decisões do dono (perguntas respondidas)

1. **Estratégia:** "Remux geral + re-encode dos antigos" — remux de tudo que
   não é MKV (sem perda) + re-encode só dos 78 em codec antigo
   (mpeg4/wmv1/vp8, 57,8 G) para h264.
2. **Organização:** "Tudo para Midia, unificado" — resultado nasce em
   `/home/alex/Midia/Filmes`, unificando as duas árvores (Mazzaropi e Sagas
   existem nos dois lugares; conferido: **nenhum título se repete** — a união
   é limpa).
3. **Ritmo:** *"o re-encode pode ser feito em partes, não precisa judiar do
   pc, faz um filme, descansa duas horas"* → `--descanso 7200` padrão.
4. **Danificados:** *"arquivos danificados pode apagar, crie uma lista para
   que eu possa saber qual baixar novamente"*.
5. **Regra nova:** *"como regra: pode instalar todos os programas ou
   ferramentas necessários para completar o serviço"* → **regra 30** em
   `iniciar/RULES.md`.
6. **Jellyfin:** *"vamos montar o Jellyfin, mas não agora, coloque no TODO"*
   → checkbox em `docs/ANALISE_SISTEMA_TODO.md` §4 (commit `00ba77b`).

## 3. Ferramenta criada: `tools/migrar_filmes.py`

Pipeline em 3 fases, retomável (estado em `data/migracao_filmes/state.json`):

1. **mover** — MKV+h264/hevc: cópia verificada, CPU zero (119 arquivos);
2. **remux** — codec moderno em caixa errada: `ffmpeg -c copy` para `.mkv`
   sem reencodar (201);
3. **reencode** — codec antigo → libx264 CRF 21 em `.mkv`, **1 filme e 2 h de
   descanso** (147).

Garantias: nada apagado (fonte vira `.migrado` ao lado; limpeza é passo
explícito `--apagar-fontes` só com ordem do dono); cada saída verificada por
ffprobe (duração ±1,5 s) antes de marcar pronto; espaço de destino conferido
antes de começar; log em `data/migracao_filmes/log.txt`.

**Defeitos pegos pela prova antes da fase 2** (todos corrigidos):
`EXT_VIDEO` sem `.3gp/.vob/.rmvb/...` (69 arquivos de Filmes ficariam de
fora — 253 `.3gp` na árvore Temp); ffmpeg não deduz formato de `.tmp`
(adicionado `-f matroska` e saída `.mkv`); a cadeia de 3 fases pulava as
legendas `.srt` (`lado_a_lado` agora acompanha qualquer fase); fallback de
áudio do reencode deixaria `-c:a` órfão (troca explícita do par).

## 4. Varredura de danificados e limpeza

Varredura com ffprobe em **toda** a árvore `Temp` (todas as extensões:
mp4/avi/mkv/3gp/vob/rmvb/m4v/wmv/webm/mov…) + `Midia/Filmes`:

- **5 danificados** (`moov atom not found` = download truncado), **apagados
  com prova** (stat antes → `rm -v` → find depois):
  `10 Coisas que Eu Odeio em Você 720p.mp4` (368 MB) e 4 clipes
  internacionais (Roxette, P!nk, Robbie Williams, Rihanna — 137 MB);
  **~505 MB** no total. **Lista de re-download escrita no `txt.txt`**.
- **`Macunaíma (1969).mkv` = falso positivo** (duração `N/A` no Matroska, mas
  decodifica `rc=0` com hevc+aac+ass) — **não** apagado.
- Corrigido no `txt.txt` também um erro antigo: as letras `sdc1`/`sdd1`
  estavam trocadas (medido com `lsblk`/`df`: `sdc1`=Arquivos, `sdd1`=MIDIA).

## 5. Estado ao fim do turno

- Pipeline rodando em background (PID 1398039, fase 1 desde 02:04; 17
  arquivos OK, 0 falhas; Mídias 73 G → 98 G).
- Registros: `session.json` (entrada `migracao_filmes_mkvh264_2026_12_07`),
  `ATRIBUICOES.md`, CHANGELOG (seção nova no topo, só adição), `txt.txt`,
  este arquivo.
- **Próximo:** acompanhar as 3 fases (~8 dias no ritmo de 2 h); ao fim,
  relatório ao dono e `--apagar-fontes` só com ordem dele; Jellyfin fica no
  TODO com as bibliotecas a definir.

## 6. "Qual o próximo do TODO" + quarentena verificada (07/12, 02:4x)

O dono pediu o próximo item do TODO e, em seguida, *"faça o 1. quarentena já
acabei, pode verificar também"*.

- **Item 1 (`setup-server.sh` ≠ sdb1): JÁ CORRIGIDO** — verificado com git:
  `76a21fb` (06/12 12:52) converteu para UUID auto-descoberto, idempotente e
  `mkfs` gated; `cf0a687` (16:28) levou `MONTAGEM=/home/alex/Midia`. Prova:
  `grep -rn 'sdb1' runtime/` = 0; `tests/test_setup_script.py` **13 passed**.
  Checkbox fechado com a evidência (o item tinha ficado aberto por descuido).
- **Quarentena: VERIFICADA E FECHADA.** `revisar/` = **0 arquivos** (só
  `duplicadas/` vazia), `reprovadas/` = 0, `limpar/` = 0,
  `radio_apagar_depois.json` = `[]` (resumo `total: 0`), **"Ao Vivo" do Raul
  aceitas — 16 no acervo** (62 "Ao Vivo" no total), acervo **513 MP3s**.
  Checkbox da quarentena fechado com a medição.
- Painel do turno: suíte completa **6343 passed / 24 skipped / 0 failed**
  (RC=0), commit `010ca0a` publicado; migração Filmes na fase 1.

## 7. Decisão do dono: "App com todas as opções do site" fica aberto (07/12)

*"opções do site no app pode deixar marcado, vou atualizar o site quando
essas opções forem todas resolvidas"* — o checkbox **não é para fechar**;
fica aberto de propósito até ele atualizar o site (aí a lista de opções muda
e se leva o que faltar para o app). Os 3 sub-itens entregues (Rádio,
Marketplace, Páginas) permanecem `[x]`. Anotado no próprio item do TODO.

## 8. "App por papel" entregue: abas escondidas + aba Casa + APK 2090 (07/12)

Fluxo do turno: o dono perguntou se a escolha das abas escondidas ainda
valia (*"decidimos que a melhor escolha era abas escondidas. Ainda pensa
assim?"*), ouviu a confirmação (1 app; o recorte por papel já é do
servidor; vários apps triplicariam build/política 9/9 sem ganho de
segurança) e ordenou **"pode fazer"**.

- **Filtro no `OdHome`:** `initialIndex` → `initialTab` (chave estável —
  índice quebra quando o recorte muda a ordem); papel do `GET /auth/me`
  no boot: admin 10 abas (9 + **Casa**) · família 6 (com Casa) · user 5 ·
  401/403 (modo avançado) 2 (Chat+Config) · papel fora do mapa = user.
  `/auth/me` fora do ar mantém o admin — abas são UX, o gate é do
  servidor (`core/security/permissions.py`).
- **Aba "Casa"** (`app/lib/screens/casa_screen.dart`): `ha_lights` lista
  luzes/tomadas; `ha_device_control` liga/desliga passando pela
  **confirmação de 2 passos do servidor** (diálogo → 2ª chamada com os
  MESMOS params; chave user+entidade+ação, TTL 120 s), `user_id` do
  `/auth/me`, **releitura real** após cada comando, cancelar não executa,
  erro honesto quando o HA está fora do ar. `OdApi` ganhou `_executaData`
  (devolve o `data` cru), `getHaLights` e `controlHaDevice`.
- **Bump 2089 → 2090 (checklist §5):** pubspec, `_APP_VERSION_CODE`,
  card do site. `build_apk.sh`: 1ª tentativa falhou por `JAVA_HOME`
  (mesmo caso de 05/12 — `JAVA_HOME=/home/alex/jdk` +
  `ANDROID_HOME=/home/alex/android-sdk`); APKs publicados (`aapt`:
  versionCode 2090 nos dois) e par 2089 arquivado em
  `backups/apk-v1.48.0-2089/` para rollback.
- **Prova:** `flutter analyze` No issues found · `flutter test` **293
  passed / 2 skipped** (10 novos) · gate do servidor **6343 passed / 24
  skipped / 0 failed** · migração Filmes em paralelo **277 OK / 0
  falhas** (fase remux).
- Registros: TODO `[x]`, CHANGELOG (seção "2ª parte" de 07/12),
  README_VERSAO (nova seção no topo), session.json, ATRIBUICOES.

**Deploy (04:40):** o dono avisou que o app dizia *"a versão mais recente
é a 1.48.0"* — causa medida: o `od-core` (pid antigo, 06/12 17:31) ainda
anunciava `version_code: 2089` de memória (a constante `_APP_VERSION_CODE`
só recarrega no boot), embora o cache do hash já tivesse invalidado e o
binário em `site/` fosse o novo. `systemctl --user restart od-core` com
motivo (`OD_RESTART_MOTIVO` via `set-environment` — o auto-registro gravou
a entrada com o motivo, commit `85e7eb3`, pid 1572683); `/app/version`
passou a responder **`version_code: 2090`** com o sha256 `a5284b10…91eac`.
O versionName segue 1.48.0 nos dois (só o código muda — o atualizador
compara versionCode, política §5.4).

## 9. "Sistema travou, porque?" — causa medida e correções (07/12, 17h–18h)

O dono voltou depois do congelamento e pediu a causa, depois *"corrija todos
os erros"*, perguntou se as quatro causas antigas (bind do azuracast,
`BindsTo` do fsck, `od-io-probe` duplicado, HDs desmontadas/apagadas) seriam
reavaliadas e levantou a hipótese: *"devia estar transformando uns filmes
também, será que não aguentou?"*.

**Diagnóstico (medido, não suposto):** uptime de 4 min no retorno; `last -x`
mostra `crash`; o boot anterior registra journald morto por watchdog (05:14 e
05:20), `Under memory pressure` repetido (05:21–05:34), `tailscaled` com salto
de 12m52s e **11 h em que só o kernel escreveu** (blocos UFW no syslog),
zerando o log de usuário. O `sar` mostra `%iowait` 20–30% durante a conversão
(02:10–04:50) e **61% às 05:19 com `idle` 0%**. O log do daemon do Gradle
fecha a conta: **3º build às 04:52:20 com `heap usage: 0% of 8 GiB`** e morto
às 04:53:20 — numa máquina de **7,7 GB**. A hipótese do dono estava certa: a
conversão participou, mas o golpe decisivo foi o build do APK com heap maior
que a RAM, junto com a conversão e o stack inteiro.

**Reavaliação das 4 causas antigas (todas OK):** azuracast monta
`/home/alex/Midia/musicas/acervo`; `systemd-fsck@.service` é o override sem
`BindsTo` e sem drop-in; `od-io-probe` só existe na unit do sistema (user
`not-found`); `/home/alex/dados`, `/mnt/Arquivos` e `/mnt/Backups` não existem
e as HDs montam em `/home/alex/Midia` (sdb1) e `/home/alex/Arquivos` (sdc1).
Registro de que o device da MIDIA voltou a ser `sdb1` neste boot — a razão de
tudo usar ponto de montagem/UUID.

**Correções:** heap do Gradle 2 GB + `idletimeout` 10 min; guarda de RAM e
`trap` que para o daemon no `build_apk.sh`; ffmpeg em `nice`/`ionice` idle +
`-threads 2` + espera por PSI antes de cada arquivo; `_executar_journal` com
`errors="replace"`; `check_latencia` ignora amostra do boot anterior; guarda
do CHANGELOG aceita seções repetidas da mesma versão (docs só se acrescentam).

**Prova:** gate **6427 passed / 17 skipped / 0 failed**, cobertura **90,15%**;
build real com JVM em ~0,9 GB e memória de volta a 4,5 GB livres; APKs
**1.48.1+2091** conferidos e publicados (a re-release anterior tinha morrido
no meio); `od-core` reiniciado 18:11 (PID 86668), `/health` up, `/app/version`
1.48.1/2091 e zero `Check falhou`/`UnicodeDecode` desde o restart.

## 10. earlyoom instalado e configurado (07/12, 18:46)

Pedido: *"Instale e configure o earlyoom para evitar congelamentos por falta
de memória"*. Instalado o **earlyoom 1.7-2** e versionada a configuração
(`systemd/earlyoom.default` + `systemd/install-earlyoom.sh`).

- **Limiares:** SIGTERM com RAM disponível ≤ **8%** e swap livre ≤ **20%**;
  SIGKILL em ≤ 4% / ≤ 10% (mesmos números do `saude_host.py`). Só age com os
  dois abaixo — o cenário do travamento.
- **Preferência:** `llama-server` (1,1 GB + swap; volta com
  `systemctl --user start od-llm`). **Protegidos:** systemd, sshd,
  docker/containerd, postgres, mariadbd, tailscaled, dbus e python/python3.
- **Duas decisões medidas:** sem `-N` porque a unit de fábrica roda com
  `ProtectHome=true` + `DynamicUser` (não alcança `/home/alex`) e o aviso já
  sai pelo check `memoria`; sem `-p` porque `DynamicUser` só tem `CAP_KILL`
  (nice/oom_score_adj davam `Permission denied`).
- **Prova:** `enabled` + `active`, args efetivos lidos do `/proc/127231`, e
  `--dryrun` com limiar artificial escolhendo **PID 1204 `llama-server`** e
  nenhum protegido.

## 11. SMART dos discos — medido (07/12, 18:58)

Pedido: *"Instale o smartctl e tente medir a saúde dos discos internos e
USB"*. Instalado `smartmontools 7.4`.

- **`/dev/sda` (SSD interno MV256GB):** `PASSED`, 0 setores realocados,
  0 pendentes, 0 não-corrigíveis, 0 UDMA_CRC, **40 °C**, **6.158 h**, 24
  ciclos, log de erros vazio. Saudável.
- **`/dev/sdb` (MIDIA, bridge `0bc2:2036`):** bridge **não repassa SMART**
  (padrão, `sat`, `sat,12`, `sat,16`, `usbjmicron`, `usbsunplus`, `auto` →
  *unsupported field*; `-d scsi` → *lacks SMART capability*). ext4 `clean`,
  433 GB escritos, 21 montagens; leitura **128 MB/s** (início) e **121 MB/s**
  (meio). **Achado:** o boot de 06/12 tem **112 linhas de erro** do sdb —
  3 × `device offline`, 1 × `Buffer I/O error ... lost sync page write`,
  1 × `JBD2: I/O error ... for sdb1`, e **97 × `EXT4-fs warning ... error -5
  reading directory block`** (inode #28049411, lblock 0, comm php/ls/find,
  11:23–16:11). Neste boot: zero.
- **`/dev/sdc` (Arquivos, bridge `0bc2:2320`):** `-d scsi` diz SMART
  *Available*, mas `-s on` não habilita e não há atributos/log. ext4 `clean`,
  1.947 GB escritos, 38 montagens, zero erro nos boots retidos. Leitura
  **39–41 MB/s** — `lsusb -t` mostra o link em **480 Mbps (USB 2.0)**,
  contra 5.000 Mbps da MIDIA: é o gargalo do disco de snapshots/backup.

**Propostas (dependem do dono):** `e2fsck -f` no `sdb1` com a HD desmontada
(azuracast/kiwix/snapshot usam o ponto; backup antes) e mover o cabo do
Arquivos para uma porta USB 3.0. `badblocks -sv` (somente leitura, ~2 h) fica
como alternativa para varrer a superfície inteira do sdb.

## 12. e2fsck da MIDIA — executado (07/12, 19:20)

Pedido: *"Prepare e execute o e2fsck da MIDIA com backup do acervo e HD
desmontada"*.

**Backup (verificado byte a byte):** `/var/backups/od-midia-2026-12-07` —
`musicas` 5.404 arquivos / 3.424.724.233 B e `3D` 277 arquivos /
1.276.513.789 B; `rsync -aH` e `diff -r` **idêntico** nos dois lados.
**Antes de tocar:** 92 dos 414 arquivos de `Filmes` (68,4 GiB) **não têm
segunda cópia** na Arquivos (os outros 322 estão como `.migrado`) — o backup
integral exigiria o HD de Backups. Registrado como risco, seguimos porque a
ordem foi o acervo.

**Desmontagem:** `docker stop azuracast od-backup-externo`; `fuser -vm`
mostrou só o próprio mount (nenhum arquivo aberto); `systemctl stop
home-alex-Midia.mount` → **desmontado OK**.

**Check:** `e2fsck -f -n /dev/sdb1` (somente leitura, não escreve nada):

```
e2fsck 1.47.0 (5-Feb-2023)
Pass 1: Checking inodes, blocks, and sizes
Pass 2: Checking directory structure
Pass 3: Checking directory connectivity
Pass 4: Checking reference counts
Pass 5: Checking group summary information
MIDIA: 6621/61054976 files (6.0% non-contiguous), 121989117/244189952 blocks
EXIT=0
```

~20 s, **nenhum erro**. Superbloco: `Filesystem state: clean`, `Mount
count: 21`, `Last checked: 08/04` **inalterado** (prova de que não houve
escrita), `Lifetime writes: 433 GB`. **Conclusão medida:** o `error -5` de
06/12 não deixou inconsistência de metadados — foi falha transitória de
I/O/transporte, na mesma janela da troca de porta física (11:23). Não havia
defeito para o `-y` corrigir.

**Retorno:** remontado pelo unit do fstab; 5.404 músicas, 277 em 3D e 414
filmes intactos; azuracast com **513 faixas** no acervo; `od-backup-externo`
up; `/health` **ok (37 checks, zero falha)**; zero erro novo de `sdb`/`sdc`
no kernel. Log: `/var/log/e2fsck-sdb1-2026-12-07.log`. O backup de 4,7 GiB em
`/var/backups/od-midia-2026-12-07` fica até o dono autorizar a limpeza.

## 13. badblocks somente leitura na MIDIA — em andamento (07/12, 19:38)

Pedido: *"Rode um badblocks somente leitura na MIDIA para checar a superfície
inteira"*. Em execução: `nice -n 19 ionice -c 3 badblocks -sv -b 4096
/dev/sdb1` (leitura pura, seguro com o fs montado). Log em
`/var/log/badblocks-sdb1-2026-12-07.log`; o wrapper `/var/tmp/badblocks_midia.sh`
manda o resumo no Telegram ao terminar (EXIT + contagem de setores ruins).

Medição parcial: **6,13% (56,1 GiB) em 7m25s = 129,2 MB/s**, restante ~114 min.
Carga ~2,3 e idle 86%: o gargalo é o próprio HDD USB, não concorrência — os
129 MB/s já superam os 121–128 MB/s medidos com `dd iflag=direct`. Por isso
**não** vale desligar containers para acelerar; seguir com tudo no ar.

## 14. Buraco de alerta no `discos_usb` — fechado (07/12, 20:10)

Pedido: *"Teste o check discos_usb com linhas sintéticas de erro de 06/12 e
feche o buraco de alerta"*. Primeiro o teste, depois a correção.

**Buraco medido (com as linhas reais, não inventadas):** o boot de 06/12 teve
**112 eventos** no `sdb1`, mas os padrões de `core/saude_host.py` só
reconheciam **14** — `device offline` e `Buffer I/O error`. Ficavam de fora:

- **97 ×** `EXT4-fs warning (device sdb1): htree_dirblock_to_tree:1083:
  inode #28049411: lblock 0: comm php: error -5 reading directory block`
- `JBD2: I/O error when updating journal superblock for sdb1-8.`
  (o padrão antigo só cobria `Aborting journal on device`)

Ou seja: o disco podia estar cuspindo EIO de metadados e o `/health`
continuava verde — exatamente o que aconteceu por um dia.

**Correção:** dois padrões novos — `EXT4-fs (?:warning|error) \(device
sdX\d*\)` (tipo `ext4`, que já é grave e vira `crit` mesmo isolado) e
`JBD2: (I/O error|Detected IO errors)` (tipo `journal`).

**Prova com o journal real:**

| Boot | Eventos | Tipos | Nível |
|---|---|---|---|
| `-1` (06/12) | **105** | 4 offline · 98 ext4 · 2 journal · 1 io (todos `sdb`) | **crit** |
| `0` (atual) | **0** | — | ok |

Regressões: `test_eio_do_boot_de_06_12_e_detectado`,
`test_eio_do_06_12_vira_crit`, `test_ext4_error_unico_ja_e_grave`.
`tests/test_saude_host.py + tests/test_notifier.py` → **123 passed**.
Deploy: `od-core` reiniciado às 20:10 (motivo registrado), PID 197160,
`/health` ok com 37 checks, `discos_usb` up, zero `Check falhou`.

### Decisão do dono: os 92 filmes NÃO serão copiados (07/12, 20:25)

Instrução: *"não é para fazer o backup dos 92 filmes"*. Nenhuma cópia estava
em curso (conferido: sem `rsync`/`cp`/`tar` ativo) e **nenhuma será feita**.
O fato medido continua registrado — 92 dos 414 arquivos de `Filmes`
(68,4 GiB) não têm segunda cópia — mas deixou de ser pendência: os originais
ficam onde estão. Consequência assumida: se o `badblocks` acusar setor ruim,
o reparo (`e2fsck -cc -y`) corre sabendo que uma falha nesses 92 não tem de
onde restaurar.

## 15. Seção "Próximos passos imediatos" do TODO revisada (07/12, 20:40)

Pedido: *"Atualize a seção 'Próximos passos imediatos' do TODO, que está
desatualizada desde 10/11"*. Revisão feita com verificação, não de memória:

- Item 3 (`pyproject.toml`): **já resolvido** desde 13/11 e declara
  `opentelemetry-sdk` + exporter (linhas 30-31). `rank-bm25` **não é
  necessário** — o I2 usa o BM25 próprio de `memory/rag.py`. `redis` não
  instalado, sem uso. **Sobra real:** `sentence-transformers` está no `.venv`
  mas **não declarado** (ambiente não reproduzível em clone novo).
- Item 4 (`docs/ARCHITECTURE_v2.md`): **existe desde 06/12**, 18 KB, 7 seções
  e 125 actions. **Sobra:** 0 ocorrências de `mermaid` — os diagramas são
  ASCII em bloco de código.
- Item 5 (sync semanal): sem registro em `iniciar/`, segue aberto.
- Item 6 (Bluetooth): segue aberto e depende do celular na mão.

Acrescentada a **fila viva de 07/12** em ordem: (1) badblocks em andamento,
(2) cabo do Arquivos em USB 3.0, (3) retomar a migração dos 159 filmes,
(4) Jellyfin (bloqueado em decisão do dono), (5) Stirling access log (exige
recriar container), (6) declarar `sentence-transformers`, (7) I1 bloqueado
em Redis sem demanda. Nada foi apagado: o texto de 10/11 continua lá, com o
status ao lado (regra de `docs/` só receber acréscimos).

## 16. HDs movidas para USB 3.0 — 2,5× medido (07/12, 20:42)

Pergunta: *"para colocar a HD no USB 3.0 preciso trocar com o wifi, essa troca
vale a pena?"* — respondida com medição, não com opinião: o WiFi é um
`mt7601u` 802.11n 1×1 que negocia 480 Mbps (é um dispositivo USB 2.0) e a
internet principal é o cabo gigabit `enp2s0` (rota default metric 100). Ou
seja, **a troca custa zero para a rede**. O dono então achou uma porta azul
vazia na frente e acabou reposicionando: **as duas HDs nas azuis traseiras e
WiFi + Bluetooth na azul da frente**.

**Topologia final (`lsusb -t`):**

| Barramento | Dispositivos | Velocidade |
|---|---|---|
| 002 (xHCI) | `sdb` MIDIA · `sdd` Arquivos | **5.000 Mbps** cada |
| 001 (2.0) | WiFi · Bluetooth · webcam | 480 / 12 / 480 Mbps |

**Procedimento:** `od-kiwix` parado → `systemctl stop home-alex-Arquivos.mount`
(**desmontado antes de qualquer cabo**) → dono trocou as portas → remontagem
automática pela regra udev/fstab por UUID → medição → `od-kiwix` religado
(HTTP 200 conferido).

**Ganho medido com `dd iflag=direct bs=1M count=256`:**

| Momento | Leitura |
|---|---|
| Antes (2.0, como `sdc`) | **39,4 MB/s** |
| Depois (3.0, como `sdd`), início | **99,5 MB/s** |
| Depois (3.0), meio do disco (200 GB) | **99,4 MB/s** |

**2,5×**, e o teto agora é o próprio HDD de 2,5", não o link USB.

**Efeito colateral honesto:** puxar o cabo ainda gerou eventos de kernel às
20:24:58 (`device offline error, dev sdc`, `Aborting journal on device
sdc1-8`, `JBD2: I/O error`), que acenderam o check `discos_usb` como
`degraded` por 30 min. É **alerta correto** do reparo, não defeito: o FS
remontou `clean`, mount count 39, 1.947 GB escritos. Nomes mudaram
(`sdc` → `sdd`): fstab e udev por UUID, nunca `/dev/sdX`.

## 17. `sentence-transformers` como extra opcional (07/12, 21:00)

Pedido: *"Corrija o item do sentence-transformers para extra opcional no
pyproject e ajuste o TODO"*. Antes de escrever, verifiquei o uso real:

- `core/embeddings.py` linha 87 importa `SentenceTransformer` **dentro do
  provider local**, com fallback quando o pacote falta.
- `tests/test_embed_hybrid_cobertura.py` **falseia o módulo** via
  `sys.modules` — os testes nunca precisaram do pacote de verdade.
- Instalado no `.venv`: 6.3.0, com `torch` de **1,2 GB**.

Ou seja: nunca foi dependência de instalação; era **opcional não declarado**.
Criado o extra `local-embeddings = ["sentence-transformers>=6.0"]` no
`pyproject.toml`, **fora de `full`** de propósito (não arrastar 1,2 GB de
`torch` para quem usa só o provider remoto). Contrato travado em
`tests/test_pyproject.py` (3 testes: extra existe, não está nas dependências
duras, `full` não puxa torch). TODO item 6 marcado como feito com a
correção do diagnóstico (era "declarar como dependência", virou extra).

## 18. O `badblocks` foi movido para escopo do systemd (07/12, 21:02)

O dono avisou que o tempo de uso estava acabando e perguntou se o serviço
continua. Medido: o job rodava em `tmux-spawn-*.scope` (user@1000) — se a
sessão cai, o escopo pode ser derrubado com SIGKILL e a varredura morreria
em 55%. Corrigido **sem reiniciar a varredura**: criado o escopo
`od-badblocks-midia.scope` com `KillMode=none` e os PIDs 170598 (wrapper) e
170600 (`badblocks`) foram movidos para ele via `cgroup.procs`. Conferido
em `/proc/<pid>/cgroup`: ambos em `/system.slice/od-badblocks-midia.scope`,
varredura seguindo em 54,6%. O wrapper manda o resumo no Telegram ao
terminar (`EXIT` + contagem de setores ruins).

## 19. Retomada de 08/12 ("leia iniciar") — badblocks limpo e migração religada

Pedido: *"leia iniciar"*. Autor desta seção: **Freebuff (Buffy)** — DeepSeek
V4.1 Flash Efficient.

**Estado medido:** boot de 08/12, up 14h58 (o travamento de 07/12 não
repetiu); `HEAD == origin/master == 0819a10`, árvore limpa; `od-core` active
(PID 197160); HDs MIDIA/Arquivos montadas.

**1. `badblocks` da MIDIA terminou às 22:11 de 07/12 com `Pass completed, 0
bad blocks found` (EXIT=0)** — superfície inteira (244.189.952 blocos de
4 KiB ≈ 931 GiB) sem um único setor defeituoso. Fecha a dúvida aberta pelo
`error -5` de 06/12: era transporte, não disco. **Nada a reparar**; o
`e2fsck -cc -y` preventivo perdeu o motivo.

**Defeito achado e corrigido:** o wrapper `/var/tmp/badblocks_midia.sh`
referencia `$TOKEN`/`$CHAT` **sem carregar o `.env`** e rodou como root — o
resumo no Telegram nunca saiu. Reenviado agora pelo caminho normal
(`message_id 5507`), com o resultado e a retomada.

**2. Migração Filmes estava parada** desde o crash de 07/12 04:58 (322 de 481
prontos) — o processo antigo morreu com o sistema. Religada como serviço
transiente `od-migracao-filmes` (`systemd-run --user`, `Linger=yes`,
`Nice=10`, I/O idle), **PID 899791 às 08:03:50**: 159 pendentes (147
re-encode 63 G · 12 remux 14 G), 420 G livres no destino para 76 G de cópia.
Primeiro filme em conversão (`A Vida é Bela`, libx264 crf21, 2 threads) com
PSI de memória em 0,00%.

**Falso alarme esclarecido:** a `FALHA [remux] Star Wars 6` de 04:58 não era
arquivo ruim — o crash matou o ffmpeg no meio; a fonte está íntegra
(8087,45 s) e sem saída no destino, então voltou sozinha para a fila.

**Na sequência (regra 27):** acompanhar a migração até o fim (≈12 dias de
calendário no ritmo de 2 h); Stirling e Jellyfin continuam bloqueados;
`--apagar-fontes` só com ordem do dono.
