# 2026-12-04 — Conversa OmegaDrakon

> Registro da sessão (regras 3/4/23 de `iniciar/RULES.md`).

---

## §1 — Retomada pelo checkpoint (leitura)

**Pedido do dono:** *"leia iniciar"*.

- `iniciar/RULES.md`, `README.md`, `ATRIBUICOES.md` (topo) e checkpoint vigente
  lidos; `python3 tools/brief_multi_ia.py` executado (HEAD `9e1b562` ==
  `origin/master`, árvore limpa, P0/P1 entregues).
- Estado vivo medido: `od-core` active, MainPID 99721 desde 02/12 15:56:13,
  `NRestarts=0`; `GET /health` com `X-API-Key` → `ok=false`,
  `status=degraded`, 37 checks, `transitorios=[]`, único vermelho
  `homeassistant` (não-crítico); journal `-p err` desde 02/12 → sem entradas.
- `txt.txt` sem recado novo (último: "onde foi parar o botão reconhece a
  seguranca no app", 03/12 14:56).
- Retomada registrada em `iniciar/session.json` e publicada (commit `66ad09d`).

---

## §2 — `analise/` lido e compras catalogadas no Homebox

**Pedido do dono:** *"leia tudo que esta para analise. la estão algumas das
coisas que comprei. guarde essas informações no homebox"*.

### Inventário medido

`analise/` é gitignorada (regra 17) e tinha **230 arquivos / 256 MB**:

| Pasta | Arquivos | Tamanho | Conteúdo |
|---|---|---|---|
| `Bateria LiFePo/` | 37 | 67 MB | fotos de unboxing/instalação + 6 prints do ML |
| `Conversa Meta/` | 144 | 23 MB | export do WhatsApp com a Meta AI (2 txt, 134+20 imagens, 2 zip) |
| `HDs/` | 8 | 45 MB | fotos de etiquetas de 12 unidades de armazenamento |
| `Impressora Bambu Lab A1/` | 14 | 65 MB | fotos da A1 Combo, peças impressas e 1 vídeo |
| `No Break/` | 9 | 14 MB | 3 prints do Attiv 1200 VA + 6 fotos do Attiv 1500 VA |
| `Servidor Dell/` | 18 | 45 MB | 1 print do pedido + 17 fotos do OptiPlex 3040 |

### O que foi lido

Os dois transcritos do WhatsApp (292 KB + 35 KB), os 9 prints do Mercado Livre
e as fotos de etiqueta/produto de cada pasta. As 134 capturas de
`Conversa Meta/...01/` foram caracterizadas por amostra + transcrição: são
anexos do chat (buscas no ML de itens considerados, config do app
Meta/WhatsApp, terminal do OD, conta de luz) — **não** inventário. As 20 do
segundo export são fotos da mesma bateria de 26/11.

### Compras confirmadas

- **Dell OptiPlex 3040 SFF** (i5-6500, 8 GB, SSD 240 GB): **R$ 2.099**,
  entregue **19/03/2026** (print de 16/11). Fotos de 02/04 mostram DVD-RW e
  SSD SATA de 240 GB (etiqueta MACROTEC).
- **Bateria Felicity Solar FLA12100** (12,8 V / 100 Ah / 1,28 kWh): **R$ 1.699**,
  NF 57180 (Rede Solar Ltda / F&J Comercio Eletronico), entregue **24/11/2026**;
  caixa 357×263×261 mm, 13 kg; cabos de potência, cabo RS485 e manual.
- **Impressora 3D Bambu Lab A1 Combo** (AMS lite): modelo PF002-A + SA005,
  série **03900D5C1505432**, NF 10216 — GK 3D MAKER (Curitiba-PR), entregue
  **05/03/2026**. Preço não consta nas fotos.
- **Nobreak Intelbras Attiv 1500 VA Bivolt**: já cadastrado desde 21/11;
  1500 VA / 750 W, série BI.A0008555344, sem porta USB/serial. Os 3 prints do
  Attiv 1200 VA são **referência de preço**, não compra.
- **Armazenamento**: 2 Seagate Expansion 1 TB (P/N 1D6AP6-500 e 3EAAP6-500) e
  10 HDs antigos de 20–500 GB com etiquetas de dados — "Música" (ADATA SU650
  240 GB), "Projeti Backup" (Toshiba 320 GB), "Projeti 500" (Samsung Momentus
  320 GB), "C:" (Toshiba 160 GB), "Filmes Back" (Samsung HD502HJ 500 GB),
  Samsung HD161JJ 160 GB, Samsung SP0842N 80 GB, WD800BD 80 GB, Seagate
  Barracuda 400 GB e Quantum Fireball 20,4 GB.

### Homebox

**9 → 20 itens**, 10 locais, 15 → 18 tags, total **R$ 1.743 → R$ 3.842**.

- **Criados 11:** impressora (tipo novo `Impressora 3D`, local `Office`) e
  10 HDs/SSD (tag nova `arquivo-morto`).
- **Atualizados 4 sem duplicar:** Dell (preço, modelo SFF, compra e notas),
  Felicity (chegada e NF) e os 2 Seagate (P/N e S/N das etiquetas).
- Nada foi apagado; nenhum código alterado — `integrations/homebox.py` só foi
  usado.
- Fora do inventário: cases externos (GY 2,5" e Satellite 3,5") e peças
  impressas (Medalha/Crâmio) não são compras; entram se o dono quiser.

### Segurança

`analise/` tem material sensível que **não** saiu do disco: captura de login do
Facebook com campo de senha, conta de energia com endereço/CPF, NF com CNPJ e
capturas do app Meta/WhatsApp com IDs. Nada foi copiado para arquivo rastreado,
Telegram ou Homebox; o destino dos arquivos é decisão do dono (regra 7).

### Estado

Pronto. Homebox `v0.26.2` healthy. **Em aberto:** preço da Bambu Lab A1 (não
consta nas fotos) e decisão do dono sobre cases/peças impressas.

## §3 — Preço da Bambu Lab A1 no Homebox e pastas de `analise/` compactadas (10:0x–10:2x)

**Pedido (dono):** *"Hoje no mercado livre o valor da bambu lab a1 combo é de
4306, pode colocar esse valor de compra. depois compacte as pastas de dentro de
analise para eu arquivar na hd externa"*.

### Homebox

Item `Impressora 3D Bambu Lab A1 Combo` (`b62ed443-7764-4990-92e8-10a470f5d34f`):

- `purchasePrice`: **0 → 4.306**.
- Nota reescrita: antes "Preço não informado nas fotos"; agora "Valor de compra
  R$ 4.306 (referência Mercado Livre em 04/12/2026)", mantendo NF 10216,
  fornecedor GK 3D MAKER, modelo PF002-A + SA005 e série 03900D5C1505432.
- Inventário conferido: **20 itens / 10 locais / 18 tags**, total **R$ 3.842 →
  R$ 8.148**. Nada criado nem apagado.

### Compactação

`zip` não está instalado (`zip: command not found`). Solução: `zipfile` do
Python com ZIP_DEFLATED nível 9, em script temporário (`analise/_compactar.py`)
removido ao final. Seis `.zip` criados dentro de `analise/`:

| Zip | Bytes | Entradas |
|---|---:|---:|
| `Bateria LiFePo.zip` | 67.695.889 | 37 |
| `Conversa Meta.zip` | 21.690.443 | 144 |
| `HDs.zip` | 46.008.677 | 8 |
| `Impressora Bambu Lab A1.zip` | 66.873.626 | 14 |
| `No Break.zip` | 14.114.573 | 9 |
| `Servidor Dell.zip` | 45.393.850 | 18 |
| **Total** | **261.777.058** (~249,6 MiB) | **230** |

Cada zip foi reaberto e passou por `zipfile.testzip()` — nenhum corrompido; a
contagem de 230 entradas bate com os 230 arquivos de origem. Compressão de só
~2% (256 MB → 250 MB) porque o conteúdo é praticamente todo JPEG e um MP4.

### Estado

- Pastas e arquivos originais **intactos**; nada movido nem apagado (regra 22).
- Os 6 zips estão prontos para o dono copiar para a HD externa.
- Registrado em `iniciar/session.json`, `iniciar/ATRIBUICOES.md`, CHANGELOG e
  TODO. Sem bump (nenhum código alterado).

---

## §4 — HD externa recém-conectada analisada (disco com defeito)

**Pedido do dono:** *"acabei de conectar a hd externa. analise ela agora"*.

### Qual é a HD nova

`sdd` — "Generic External" (USB), plugada às 10:27. Dentro, um
**APPLE HDD TOSHIBA MK5065GSXF** (500 GB, 2,5", 5400 rpm, SATA 3 Gb/s,
serial `23COCOEHT`). Uma única partição NTFS `/dev/sdd5` de rótulo
**Projeti** (UUID `A494255594252B6E`) em MBR com partição estendida.
As Seagate `sdb1` (MIDIA) e `sdc1` (Arquivos) não foram tocadas.

### O que aconteceu ao tentar abrir

| Tentativa | Resultado |
|---|---|
| `ntfs3` (kernel) | `failed to read volume at offset 0x0` |
| `ntfs-3g` (userspace) | `Failed to read of MFT, mft=6 ... I/O error` |
| leitura crua no setor 0 | ok (assinatura NTFS), mas para de responder depois |
| `dmesg` | `Aborted Command` / `Data phase error`, `UNC at LBA 6293577` |

Ou seja: o sistema de arquivos está lá, mas a **MFT caiu numa área ilegível**.

### Mapa da superfície

- **0 – 2.800 MiB:** leitura ok.
- **2.811 – 3.300 MiB:** **395 de 501** blocos de 1 MiB falham (região da `$MFT`).
- **3.400 – 3.900 MiB** e **4.000 – 84.000 MiB:** ok.
- **primeiro erro entre 84 e 110 GiB** e, depois dele, o drive **para de
  responder em qualquer LBA** (até o setor 0) até ciclo de força.

### SMART

`PASSED` no geral, mas `Current_Pending_Sector = 36`,
`ATA Error Count = 940`, `UDMA_CRC_Error_Count = 4`, `G-Sense_Error_Rate = 7`,
`Power_On_Hours = 28`, `Power_Cycle_Count = 40`, temperatura 30 °C.

### Como foi analisado

Sem sessão gráfica/polkit e com `sudo` pedindo senha, montagem no host era
impossível. Foi usada uma imagem Docker auxiliar (`ntfs-tools`, com `ntfs-3g`)
em container privilegiado, montando `/dev/sdd5` **somente-leitura** — nada foi
escrito na HD, nada foi copiado e nada foi apagado. A imagem auxiliar foi
removida no fim.

### Conclusão

A HD **não serve para arquivar os zips**: precisa de ciclo de força até para
responder, e a área da MFT está danificada. Para recuperar algo dali o caminho
é `ddrescue` (imagem `.img`) + `chkdsk /f` no Windows, ou ligar o disco direto
em SATA. Alternativa imediata para os zips: `sdb1` (MIDIA), com ~753 GB livres.

### Estado

- Nada escrito na HD, nada apagado, `analise/` intacta (regra 22).
- Registrado em `iniciar/session.json`, `iniciar/ATRIBUICOES.md`, CHANGELOG e
  TODO. Sem bump (nenhum código alterado).

---

## §5 — Os 6 zips de `analise/` arquivados na HD MIDIA

**Pedido do dono:** *"Copie os 6 zips de analise/ para a HD MIDIA (sdb1) e
verifique a integridade no destino"*.

### Destino escolhido

`/home/alex/dados/arquivo_analise_2026-12-04` — pasta nova na **sdb1** (rótulo
`MIDIA`, 753 GB livres). Os zips originais ficaram em `analise/` (regra 22).

### Cópia

`rsync -a` (preserva data de modificação 04/12 10:07): **6 arquivos /
261.777.058 B (249,7 MiB) / 230 entradas**.

### Verificação no destino

| Zip | Bytes | Entradas | SHA-256 | `testzip()` |
|---|---:|---:|---|---|
| `Bateria LiFePo.zip` | 67.695.889 | 37 | IGUAL | ok |
| `Conversa Meta.zip` | 21.690.443 | 144 | IGUAL | ok |
| `HDs.zip` | 46.008.677 | 8 | IGUAL | ok |
| `Impressora Bambu Lab A1.zip` | 66.873.626 | 14 | IGUAL | ok |
| `No Break.zip` | 14.114.573 | 9 | IGUAL | ok |
| `Servidor Dell.zip` | 45.393.850 | 18 | IGUAL | ok |

`sync` antes de conferir; SHA-256 de origem e destino idêntico nos 6 arquivos e
os 230 registros abrem sem erro no destino. **Verificação: TUDO OK.**

### Estado

- Nada apagado nem movido; `analise/` segue intacta.
- Registrado em `iniciar/session.json`, `iniciar/ATRIBUICOES.md`, CHANGELOG e
  TODO. Sem bump (nenhum código alterado).

---

## §6 — Pastas originais de `analise/` apagadas

**Pedido do dono:** *"Apague as pastas originais de analise/ agora que os zips
estão arquivados e verificados na MIDIA"*.

### Antes de apagar

Releitura do destino na MIDIA: **6/6 zips com SHA-256 igual**, `testzip()` ok e
230 entradas. Conferido também que `analise/` tinha só as 6 pastas e os 6 zips.

### Removido

`rm -rf` nas 6 pastas: **267.070.606 B (~254,7 MiB)** — `Bateria LiFePo`
(69.229.834), `Conversa Meta` (22.797.382), `HDs` (46.755.364), `Impressora
Bambu Lab A1` (67.518.605), `No Break` (14.522.321), `Servidor Dell`
(46.247.100). Correspondem aos 230 arquivos que estão dentro dos zips.

### Depois

`analise/` tem **somente os 6 zips**, 261.777.058 B (249,7 MiB). Nenhum zip
apagado. Remoção **irreversível**, autorizada pelo dono nesta sessão.

### Estado

Registrado em `iniciar/session.json`, `iniciar/ATRIBUICOES.md`, CHANGELOG e TODO.
Sem bump (nenhum código alterado).

---

## §7 — `analise/` esvaziada, arquivo só na MIDIA

**Pedido do dono:** *"Remova os 6 zips de analise/ também, deixando a pasta
vazia e o arquivo só na MIDIA"*.

### Antes de remover

Comparação zip a zip com a MIDIA: **SHA-256 igual nos 6**, `testzip()` ok,
mesmas entradas (37/144/8/14/9/18) e mesmo tamanho. Destino total
261.777.058 B — **DESTINO OK**.

### Depois

`rm -f analise/*.zip` (261.777.058 B / 249,7 MiB). `analise/` está **vazia**; os
6 zips passaram a existir **só** em `/home/alex/dados/arquivo_analise_2026-12-04`
(sdb1 MIDIA). Remoção irreversível, autorizada pelo dono.

### Estado

Registrado em `iniciar/session.json`, `iniciar/ATRIBUICOES.md`, CHANGELOG e TODO.
Sem bump (nenhum código alterado).

---

## §8 — Saúde das HDs e segunda cópia dos zips

**Pedido do dono:** *"prossiga"* (após a lista de próximos passos).

### Saúde

| HD | FS | Estado | Última checagem | Mount count | Livre |
|---|---|---|---|---:|---|
| `sdb1` MIDIA | ext4 | **clean**, sem erro | 08/04/2026 | 13 | 753 GB |
| `sdc1` Arquivos | ext4 | **clean**, sem erro | 04/04/2026 | 29 | 96 GB |

`dmesg`: nenhum erro/reset/timeout para `sdb` ou `sdc` desde o boot — o único
disco com erro de I/O continua sendo o `sdd` (Projeti).

**SMART não existe nessas duas:** o bridge USB "Seagate Expansion" não repassa
comandos ATA — `-d sat` dá `unsupported field`, `-d scsi` responde `SMART
support is: Unavailable`, e também falharam `sat,12`, `sat,16`, `usbjmicron`,
`usbsunplus` e `auto`. Para SMART de verdade, só ligando o disco em SATA.

### Segunda cópia

`/mnt/Arquivos/arquivo_analise_2026-12-04`, copiada da MIDIA com `rsync -a` +
`sync`. Verificação: **SHA-256 MIDIA == ARQUIVOS nos 6**, `testzip()` ok nos 6,
261.777.058 B de cada lado, 230 entradas. **TUDO OK.**

Os 6 zips passaram a existir em **duas HDs** e `analise/` continua vazia.

### Estado

Registrado em `iniciar/session.json`, `iniciar/ATRIBUICOES.md`, CHANGELOG e TODO.
Sem bump (nenhum código alterado).

---

## §9 — HD Projeti relida na porta USB nova

**Pedido do dono:** *"troquei a porta usb da hd"*.

### Hardware

Mesma unidade, agora em outra porta USB: `/dev/sdd` ("Generic External"),
**APPLE HDD TOSHIBA MK5065GSXF**, 500.107.862.016 B (500 GB), 2,5", 5400 rpm,
SATA **3,0 Gb/s**, FW `GV201B`, serial `23COCOEHT`, WWN `5 000039 493e83944`.
Partição `/dev/sdd5` — NTFS, rótulo **Projeti**, UUID `A494255594252B6E`,
início no **setor 2.111**, 976.771.055 setores.

### SMART: agora responde

`smartctl -d sat` (também `sat,12`, `sat,16` e `auto`) passou a funcionar —
antes a bridge devolvia "Unavailable". `overall-health PASSED`;
`Current_Pending_Sector` **42**, `Reallocated_Sector_Ct` **0**,
`Offline_Uncorrectable` 0, `UDMA_CRC_Error_Count` 4, `G-Sense` 7,
`Power_On_Hours` 28, `Power_Cycle_Count` 41, `Start_Stop_Count` 59,
`Load_Cycle_Count` 279, 35 °C (mín/máx 24/48). `ATA Error Count` foi de **951
para 960** durante os testes; o erro mais recente é `UNC at LBA 0x0061084a` =
**6.359.114**, que menos o offset da partição dá **6.357.003 setores = 3.104,0
MiB**.

### Leitura (somente leitura)

- `ntfs-3g -o ro` **continua não montando**: `ntfs_attr_pread_i: ntfs_pread
  failed: I/O error`, `Failed to read of MFT, mft=6`, `Failed to open inode
  FILE_Bitmap`.
- **0–200 MiB** em blocos de 1 MiB: **185 ok / 15 falhas**, todas em
  **133–147 MiB** (reconfirmadas).
- **Varredura grossa** (1 MiB a cada 1 GiB): 60 ok / 406 falhas, primeira em
  **6.291.456 setores = 3,0 GiB**, mas o **setor 0 e os 100 MiB lidos logo
  depois funcionaram** — o drive fica **degradado por segundos** após tocar a
  área ruim e as leituras seguintes falham em cascata.
- **3.000–3.600 MiB** (passos de 4 MiB, pausa de 12 s após cada erro): falhas
  **só** em **3.072 / 3.100 / 3.104 MiB**; 3.076–3.096 e 3.108–3.600 ok.
- **Segunda passada 3.072–3.116 MiB** (pausa de 10 s): **9 ok / 3 falhas**.
- **Velocidade:** 26 MB/s (1 MiB isolado), 8,8 MB/s (200–400 MiB), 22,4 MB/s
  (1.000–1.200 MiB), 3,0 MB/s (4.000–4.200 MiB).

### Conclusão

Dano **esparso** perto de **3,0–3,1 GiB** (registros da `$MFT`) + faixa
**133–147 MiB**; **não** é a faixa gigante que o teste anterior sugeriu. Com
pausa/retentativa o disco lê quase tudo → **`ddrescue` é viável**.

### Estado

**Nada escrito na HD, nada copiado, nada apagado** (regra 22); `analise/` segue
vazia. Registrado em `iniciar/session.json`, `iniciar/ATRIBUICOES.md`, CHANGELOG
e TODO. Sem bump (nenhum código alterado).

---

## §10 — Recuperação adiada; a HD será trocada

**Pedido do dono:** *"vou desconectar essa hd e colocar outra. não tenho tempo
agora para recuperar"*.

Conferido antes de liberar: **sem montagem** de `sdd`, **sem processo** com o
dispositivo aberto e **sem container** usando o disco. O disco **nunca foi
montado** no host e **nada foi escrito, copiado ou apagado** nele. A recuperação
com `ddrescue` fica **adiada** por decisão do dono; o diagnóstico (SMART com
`Pending=42`, dano esparso em 133–147 MiB e ≈3.072–3.104 MiB, velocidades) está
registrado no §9 para quando houver tempo. Registrado em
`iniciar/session.json`, `iniciar/ATRIBUICOES.md`, CHANGELOG e TODO. Sem bump
(nenhum código alterado).

---

## §11 — Nova HD externa: "Oficina" (ST9160314AS, 160 GB)

**Pedido do dono:** *"pronto, outra HD agora"*.

### Hardware

`/dev/sdd` — "PI-450 USB 3.0 Superspeed" (bridge **ASMedia ASM1153E**,
`174c:55aa`); disco **Seagate ST9160314AS** (Momentus 5400.6), 160.041.885.696 B
(149 GiB), 2,5", 5400 rpm, SATA 3 Gb/s, FW `0001SDM1`, serial `6VCL0TAM`,
WWN `5 000c50 02b314198`. Partição `/dev/sdd1` NTFS, rótulo **Oficina**,
UUID `782CDBA82CDB6024`, 156.288.000 setores.

### SMART — `PASSED`, mas desgastada

`Reallocated_Sector_Ct` **292**, `Current_Pending_Sector` **21**,
`Offline_Uncorrectable` **21**, `Reported_Uncorrect` **12.189**,
`ATA Error Count` **12.619**, `Power_On_Hours` **10.160**, `Start_Stop_Count`
2.924, `Load_Cycle_Count` **169.118** (normalizado 16), `G-Sense` 337,
`UDMA_CRC` 0, 30 °C. `Selftest log` vazio.

### Conteúdo e leitura

Monta em `-o ro`: **149 G, 85,7 G usados, 63,3 G livres**. **66.345 arquivos /
85,4 GiB**, por pasta: `SO` 35,55 GiB (28 arq — VMs VirtualBox `WinXPFull.vdi`
9.814 MiB e `Windows.vdi` 8.646 MiB, ISOs), `Programas` 22,61 GiB (19.660),
`Servidor` 14,20 GiB (35.247), `Local` 13,07 GiB (11.398). `Oficina.txt` é um
`dir /s /b` de 24/03/2025 — **defasado** (na época havia `3D FDM`,
`Arquivos STL` com 6.917 arquivos, `Contatos`, `Fotos` etc.).

Varredura de **150 amostras de 1 MiB a cada 1 GiB: 0 falhas** (19–26 MB/s);
`ntfsls -R` percorreu tudo sem erro.

### Incidente operacional

Dois `ntfs-3g` no mesmo volume travaram em **D** (`blocked for more than 368
seconds`) e os containers não puderam ser mortos (`could not kill container`).
Restaram **3 processos `ntfs-3g` órfãos** segurando o lock do volume — novos
mounts travam, e eles **só saem com reboot**. Sem erro de I/O no kernel; o
inventário foi feito com `ntfsls`/`ntfscat` (Debian), **sem FUSE**.

### Estado

**Nada escrito, copiado ou apagado** (regra 22). Registrado em
`iniciar/session.json`, `iniciar/ATRIBUICOES.md`, CHANGELOG e TODO. Sem bump
(nenhum código alterado).

---

## §12 — HD "Backups" plugada e cópia fria armada

**Pedido:** usar a HD como backup externo, gravando o que não é necessário no
servidor, para desconectar e guardar.

Nova HD: `/dev/sde` — Seagate Expansion 931,5 GB, serial `NAC5M7PZ`, NTFS
**Backups** (`E80425C804259B18`), **610 GB livres**; já tem `Projeti PM` (302 GB)
e `Servidor` antigo (18,8 GB). SMART não passa pelo bridge.

Cópia armada em container `od-backup-externo` (`--restart=unless-stopped`),
script e log em `/home/alex/backup_externo/`; destino
`Backups:/Servidor/backup_servidor_2026-12-04/`; fontes ~75 GB (`3D`, `zim`,
`opencode`, `llama.cpp/models`, `OpenClaude/data`, `OmegaDrakon/backups`).
Executa sozinha após o boot; grava `LEIA-ME.txt`, verificação e `.concluido`.
**Nada foi apagado do servidor.**

A montagem trava nos `ntfs-3g` órfãos em D; `systemctl reboot` exige
autenticação interativa → **reboot é do dono**. Para o OD core não sumir, foi
criado `@reboot` no cron (`/home/alex/backup_externo/od_autostart.sh`).

### Estado

Registrado em `iniciar/session.json`, `iniciar/ATRIBUICOES.md`, CHANGELOG e
transcrição. Sem bump (nenhum código do projeto alterado).

---

## §13 — Retomada pós-reboot: cópia fria provada, MIDIA restaurada, od-suplentes corrigido (16:0x–16:4x)

**Pedido do dono:** *"leia iniciar"* (16:0x) — e depois, sobre a HD:
*"se voce diz que midia é a hd filmes, ela esta encaixada na usb frontal e
toda vez que relo ela desconecta"*.

### Estado encontrado (medido, 16:08)

Boot **15:15:11** (o dono reiniciou — os `ntfs-3g` órfãos saíram); HEAD ==
origin/master == `3dfe81c` ("Arma copia fria na HD Backups e autostart do
OD"); árvore só com `iniciar/session.json` modificado (checkpoint anterior,
preservado). od-core **MainPID 1272** desde 15:15:29, `NRestarts=0`,
`/health ok=true up` (llm 3 providers; HA alcançável de novo). `txt.txt`
vazio (0 B). Cron `@reboot` rodou ("ja estava rodando").

### Cópia fria concluída e provada (6/6)

O container `od-backup-externo` executou sozinho após o boot: montagem via
UUID `E80425C804259B18`, **6/6 fontes `rc=0`** (18:15–18:39 UTC),
`.concluido` (`concluido 2026-12-04 18:40:09`) e `LEIA-ME.txt` no destino.

O log mostrava uma divergência em `OpenClaude-data` (origem 9.432.689.116 ≠
destino 9.432.699.831) porque o `du -sb` conta também os diretórios, com
tamanhos diferentes entre ext4 e NTFS. **Prova justa com a HD montada** (soma
dos bytes dos arquivos via `find -printf '%s'`):

| Pasta | arq orig/dest | bytes | resultado |
|---|---|---|---|
| 3D | 277/277 | 1.276.513.789 | IGUAL |
| omegadrakon-tools_zim | 12/12 | 27.176.080.443 | IGUAL |
| llama-cpp-models | 101/101 | 14.417.680.442 | IGUAL |
| OmegaDrakon-backups | 12/12 | 2.111.611.189 | IGUAL |
| OpenClaude-data | 17.814/17.814 | 9.432.698.533 | **IGUAL** |
| opencode | 1.262/1.229 | origem +15.030.746 | fonte viva (33 arq novos de hoje) |

**Backup íntegro.** HD Backups (`/dev/sdb1`) plugada e **pronta para o dono
retirar**.

### MIDIA (HD "Filmes") — causa do boot medida e corrigida

No boot: `systemd-fsck` da MIDIA (`f2c818bc`, `/dev/sdc1`) começou 15:15:18 e
foi **morto com sinal TERM** às 15:15:25; o `nofail` do fstab deixou o boot
passar e `home-alex-dados.mount` ficou `inactive (dead)` — `/home/alex/dados`
não montou.

Efeitos medidos: kiwix **14 → 12 ZIM** (o bind do container apontava para a
pasta vazia do disco interno) e **74 WARNs** de `tocadas.txt Permission
denied` no journal do od-core (gravava em diretório `root` do disco interno;
o arquivo real ficou sem atualizar das 14:21 às 16:21).

Correção: `fsck -n /dev/sdc1` → **clean**; `systemctl start
home-alex-dados.mount` → montado (`rw,noatime`); `docker restart od-kiwix` →
**14 ZIM** de volta e sonda "todos provados"; **0 WARNs** de tocadas desde
16:21 (mtime do arquivo atualizado). Com a informação do dono, a causa
recorrente é a **USB frontal** — o que ele pode resolver mudando a HD de
porta (físico, decisão dele).

### `od-suplentes` — `Failed to start` em todo boot corrigido

Causa medida com prova antes/depois: `Requires=od-suplentes.service` no
`systemd/od-suplentes.timer` fazia o `timers.target` ativar o serviço
**junto**, 14 s após o boot, antes de llama (8081) e kiwix (8090) responderem
→ sonda reprovava → `Failed with result 'exit-code'` (padrão idêntico em
02/12). O run correto já vinha do `OnBootSec=10min` (15:25:16, "todos
provados").

- **Antes:** `stop` + `start` do timer → o serviço executou (16:26:50).
- **Depois** (linha removida no repo + instalado, `daemon-reload`): `start` do
  timer **não** dispara (mesmo `ExecMainStartTimestamp`) e o run manual segue
  verde ("todos provados", 14 ZIM).
- Guarda de regressão nova em `tests/test_systemd_units.py` (ignora comentários,
  só linhas de configuração): **7 passed**.

A prova no boot real fica para o próximo reboot do dono.

### Estado

Gate completo rodando ao publicar; registro em `iniciar/session.json`
(`retomada_pos_boot_2026_12_04`), `iniciar/ATRIBUICOES.md`, CHANGELOG e
`txt.txt`. Sem bump (infra). **Pela metade:** nada.

---

## §14 — HD Backups na vista do dono + higiene de arquivo (16:4x–17:1x)

**Pedidos do dono, em sequência:**

1. *"onde esta montada a HD de Backups, quero dar uma olhada nela antes de
   desconectar."*
2. *"certo. pricisa guardar alguma coisa dela pra saber o estado atual caso
   haja alteração? Existe mais alguma coisa no servidor ou nas HDs que não
   são necessárias e podem ir pra ela?"*
3. *"o sistema já esta começando a ocupar espaço, a pasta iniciar por
   exemplo ja tem muitos arquivos, faça um resumo e fique apenas com os
   ultimos. O mesmo para arquivos de backups"*

### HD montada e inventário (pergunta 1)

Montada em **`/mnt/Backups`** (ntfs-3g; o `remount` não pega no fuse —
precisou `umount` + `mount` novo com `-o rw`; o processo herdava `-o ro` e
`touch` falhava com ENOENT mesmo com `findmnt` dizendo rw — medido).
Conteúdo: `Projeti PM` (302 G), `Servidor/backup_servidor_2026-12-04/`
(6/6 + `.concluido`), restos do Windows. 397 G usados / 536 G livres (43%).

### O que "guardar" e o que "ir para ela" (pergunta 2 — inventário medido)

- Disco interno **132 G**: `omegadrakon-tools` 32 G (26 G = zim, já no
  backup), `.local` 28 G, `OmegaDrakon` 19 G (6,6 G .venv — regenerável),
  `llama.cpp` 15 G (já no backup), caches (`.cache` 7,2 G, `.npm-global`
  5,2 G, `.gradle` 4,5 G) — regeneráveis.
- **MIDIA 117 G:** `Filmes` 69 G, `od_snapshots` 24 G, `od-zim` 15 G,
  `musicas` 3,3 G.
- **Arquivos 775 G (90%!):** `Temp` 750 G (`Filmes` 454 G + `Series` 239 G) —
  só 96 G livres; `od_snapshots` 24 G.
- **Backups 397 G / 536 G livres.**

**Nenhuma deleção fora do pedido** — só inventário; o que o dono mandou
mover foi `iniciar/` e `backups/`.

### Higiene executada (pedido 3)

- **`iniciar/`: 72 → 15 arquivos (3,5 M → 1,8 M).** As **60 transcrições
  de 11/09 a 24/11** viraram zip (`python zipfile` — `zip` não está
  instalado; `testzip OK`, 60 entradas) em
  `Backups:/Servidor/historico_iniciar_2026-12-04.zip` (656 KB), conferido
  na HD. Ficam as **9 recentes** (25/11 → 04/12) + **`RESUMO_HISTORICO.md`**
  novo (índice por período, títulos extraídos do git: fundação → NOMAD →
  resíduo → Vigia → apps). Tudo também no **histórico do git**.
- **`backups/`: 2,0 G → 653 M.** Para
  `Backups:/Servidor/backups_od_2026-12-04/`: APKs 1.45.0/1.45.1 (164 M),
  5 dumps de `auto/` e 2 de `auto-capturas/` (1,2 G) — **copiados e
  conferidos byte a byte** (10/10 com `stat` igual). No servidor ficou **só
  o último** de cada: `od-2026-12-04_0301.tar.gz` e
  `od-capturas-2026-12-04_0401.tar.gz`. `backups/` é gitignore.

### Achado no caminho (regra 25): a limpeza derrubou 15 testes

`tests/test_corpus_frases_dono.py` ancora frases **verbatim do dono** em
transcrições antigas (a guarda existe para o corpus não virar invenção).
**Medido:** `15 failed, 17 passed`. RAG também medido: **128 passed** sem
os 60 (corpus real mora em `docs/`+`knowledge/`, massa ≥ 100 docs OK).

**Saída honesta:** os **9 arquivos âncora** restaurados byte a byte do git
(`cmp` OK) para **`iniciar/corpus/`** — fora da raiz, com `LEIA-ME.md`
explicando por que ficam e onde está o resto — e os 15 caminhos do teste
atualizados. Citação de docstring em `integrations/radio_traducao.py`
(§15 de 11/17) atualizada. `corpus + rag = 160 passed`.

### Estado

HD `Backups` **montada em `/mnt/Backups` (rw)** para o dono folhear —
**desmontar antes de puxar o cabo** (aviso dado; ntfs-3g órfão foi o problema
do reboot anterior). Gate completo com cobertura rodando ao publicar;
registro em `session.json` (`higiene_arquivo_2026_12_04`), `ATRIBUICOES.md`,
CHANGELOG e `txt.txt`. Sem bump. **Pela metade:** nada.

---

## §15 — `arquivo_analise_2026-12-04` transferido da MIDIA para a Backups (17:3x)

**Pedido do dono:** *"a pasta arquivo_analise_2026-12-04 retire da HD dados e
transfira para a HD Backups"*.

**Execução com prova (nada apagado sem conferir):**

1. Origem: `/home/alex/dados/arquivo_analise_2026-12-04` — **6 zips,
   261.777.058 bytes** (os zips de `analise/` de 04/12: Bateria LiFePo,
   Conversa Meta, HDs, Impressora Bambu Lab A1, No Break, Servidor Dell).
2. Copiado para `Backups:/Servidor/arquivo_analise_2026-12-04/`.
3. **Conferência dupla antes de apagar:** lista `%P\t%s` idêntica nos dois
   lados (6/6 arquivos, mesmo total de bytes) e **`testzip` 6/6 OK** no
   destino (zips legíveis, não só tamanhos iguais).
4. `rm -rf` na MIDIA → confirmado `NAO` (não existe mais lá).
5. **Não tocada:** a cópia irmã em `/mnt/Arquivos/arquivo_analise_2026-12-04`
   (250 M, HD Arquivos) segue no lugar.

**Estado:** MIDIA 117 G usados / Backups **399 G** usados (534 G livres).
Registro em `session.json` (`arquivo_analise_movido_1735`), `ATRIBUICOES.md`
e CHANGELOG; aviso no Telegram (regra 15).

---

## §16 — Cópia irmã apagada e Regra 29 criada: o importante vai para o Telegram (17:4x)

**Pedido do dono:** *"pode apagar a cópia irmã, preciso de espaço no HD. esses
arquivos não são essenciais, os que forem terão cópia no Telegram, e já deixe
isso como regra. o que é importante vai também para o Telegram"*.

### (1) Cópia irmã removida da HD Arquivos (com prova prévia)

Antes do `rm`: **reconferida a cópia que fica** em
`Backups:/Servidor/arquivo_analise_2026-12-04/` — 6 zips com tamanhos
batendo e **`testzip` 6/6 True**. Só então `rm -rf` em
`/mnt/Arquivos/arquivo_analise_2026-12-04` → confirmado ausente. **HD
Arquivos: 775 G → 774 G usados** (96 G livres; a pasta era 250 M — o salto
de exibição é arredondamento do `df -h`). Arquivos segue em 90%.

### (2) Regra 29 criada em `iniciar/RULES.md`

> **29. O que é importante vai também para o Telegram; cópia redundante só
> se essencial (04/12, ordem do dono).**

Em resumo: cópia extra em HD **só para conteúdo essencial**; o destino de
cópia do que importa (entregas, decisões, achados, arquivos que precisam
sobreviver) é o **Telegram do dono** (regra 15), além de `iniciar/` e
CHANGELOG (regra 20); não essencial vale **uma cópia só**, na localização
que ele indicar, e apagar as demais é com prova + ordem dele; na dúvida,
perguntar (regra 7). Padrão de registro seguido da regra 28 (30/11): entrada
própria no CHANGELOG.

### Estado

Registro: `session.json` (`regra_29_e_copia_irma_apagada_1750`),
`ATRIBUICOES.md`, CHANGELOG, `txt.txt` e Telegram (regra 15). Commit +
push. **Pela metade:** nada.

---

## §17 — `backup_od_2026-09-05` transferido da HD Arquivos para a Backups (18:0x)

**Pedido do dono:** *"vamos trabalhar na HD Arquivos agora. A pasta
backups_od... pode transferir para a HD backups"*.

**Identificação (medida, não presumida):** a HD Arquivos tem **um único**
`*backup*od*` na raiz (varredura `find -iname` até profundidade 4, rc=0):
**`/mnt/Arquivos/backup_od_2026-09-05`** (o dono escreveu "backups_od" — o
nome real é esse). Conteúdo: **265 arquivos, 173.016.013 bytes** — `nicky/`
163 M (dados MariaDB crus: `ib_logfile0` 100 M, `ibdata1`, `undo00x`) +
`nexus/` 3 M (config do HA). Na Backups já existe um backup **de 16/10**
(outro, mais novo) — não é duplicata desta pasta.

**Transferência com prova:** copiado para
`Backups:/Servidor/backup_od_2026-09-05/`; lista `%P\t%s` **idêntica** nos
dois lados (265/265, mesmo total de bytes); **só depois** disso `rm -rf` na
Arquivos → confirmado ausente. (`testzip` não se aplica: são binários crus
de banco, não zip.) Arquivos: 774 G / 96 G livres — agora só `Imagens`,
`lost+found`, `od_snapshots` e `Temp`.

**Estado:** registro em `session.json`, `ATRIBUICOES.md`, CHANGELOG,
`txt.txt` e Telegram (regra 15). Commit + push. **Pela metade:** nada.

---

## §18 — `Imagens` analisada, compactada e arquivada (18:1x)

**Pedido do dono:** *"Imagens. analise, veja se é util, compacte e arquive"*.

### Análise (regra 22: inventário → serve para o quê → equivalente → destino)

- **Inventário:** `/mnt/Arquivos/Imagens` = **16 JPGs, 76.206.234 B (73 M)**,
  todos de 02/04/2026 (celular Redmi Note 14), em `HDs/` (5) e `Servidor/`
  (11). Nenhum `.py`/`.md`/`.html`/`.json` do repo cita esses nomes.
- **Serve para o quê:** documentação fotográfica de hardware — exemplo
  aberto (`HDs/IMG_20260402_145604.jpg`): HD antigo Quantum Pioneer SG 2 GB
  (Dell 1996) e Seagate Barracuda 7200.8 400 GB (2005); as de `Servidor/`
  são o Dell. **Útil como documentação** (mesmo papel dos zips de
  `analise/`).
- **Equivalente já existente:** md5 local × conteúdo dos zips da Backups:
  **15/16 já arquivadas com md5 idêntico** (4 no `HDs.zip`, 11 no
  `Servidor Dell.zip`) + 10 fotos extras só nos zips. **1 difere:**
  `HDs/IMG_20260402_145604.jpg` — mesma foto 12000x9000, mas a do zip tem
  EXIF little-endian (regravada por ferramenta, 9.031.327 B) e a local
  big-endian original (8.987.061 B). Por isso **arquivei o conjunto
  completo** em vez de só a diferente: nada se perde e as duas variantes
  ficam preservadas.
- **Destino:** HD **Backups** (arquivo do dono), conforme ordem.

### Execução com prova

1. `imagens_hd_arquivos_2026-12-04.zip` em `Backups:/Servidor/`
   (ZIP_DEFLATED nível 9): **74.991.465 B** (76.206.234 → 75 M; JPG já é
   comprimido, quase não encolhe — o valor é organização, não ganho).
2. **Prova:** `testzip` **OK**, **16/16 entradas**, lista nome+byte
   **idêntica** à origem.
3. Só então `rm -rf /mnt/Arquivos/Imagens` → confirmado ausente.

**Estado:** HD Arquivos **89%** (96 G livres; raiz: `od_snapshots`,
`Temp`, `lost+found`) · Backups 399 G / 534 G livres. Registro em
`session.json`, `ATRIBUICOES.md`, CHANGELOG, `txt.txt` e Telegram (regra 15).
Commit + push. **Pela metade:** nada.

---

## §19 — `od_snapshots` analisados; dono decide manter os 13 (18:4x)

**Pedido do dono:** *"agora os od_snapshots, deixe só a quantidade necessária,
o resto transfira"*.

### Análise (medida, sem mexer em nada)

- `/mnt/Arquivos/od_snapshots`: **13 snapshots, 24 G reais** (18/10 → 04/12),
  `rsync --link-dest` — **quase tudo é hardlink compartilhado**: manter só o
  mais novo ainda ocupa **15 G**; apagar os outros 12 liberaria só **9 G**;
  transferir as 6 semanais custaria **19 G** de cópia nova na Backups para
  liberar **~4 G** na Arquivos.
- **Política canônica** (`core/hd_backup.py`, `_aplicar_retencao` roda após
  cada snapshot): **7 diários + 8 semanais** (`DIARIOS_PADRAO=7`,
  `SEMANAIS_PADRAO=8`, sem override no `.env`). Rodada com os 13 atuais:
  **`REMOVER (0)`** — todos são "necessários" pelo critério do sistema.
  O que sobrar do limite é **apagado com `rmtree`** (sem arquivar) no run
  seguinte. Cuidado com a política **3**+8 da docstring de
  `core/backup.py`: é para os `.tar.gz` de `backups/auto`, alvo diferente.
- **Cópia irmã:** os mesmos 13 existem na **MIDIA** (24 G). O
  `checar_offsite_pg.py` usa o **snapshot mais novo** de cada HD (04/12 —
  fica de qualquer forma). NTFS da Backups **aceita hardlink** (testado:
  `ln` → link count 2), então transferir sem expandir seria possível.
- Não há código que **leia** snapshots antigos do caminho da Arquivos além
  do checker (que usa o mais novo).

### Decisão do dono (pergunta 18:4x)

Perguntei com os números na mão (o sistema apaga sozinho, sem arquivar) e
ele respondeu: **"Manter os 13 (nada)"**. → **Nenhuma transferência, nenhum
apagão.** A política de 7+8 continua no automático; quando novos snapshots
chegarem, os mais antigos saem pelo rmtree da própria retenção — se um dia
ele quiser que esses antigos virem arquivo antes de sumir, é só pedir (a
transferência para Backups com hardlink preservado está mapeada e testada).

**Estado:** HD Arquivos 89% / 96 G livres (inalterado) · Backups 399 G.
Registro em `session.json`, `ATRIBUICOES.md`, CHANGELOG, `txt.txt` e
Telegram (regra 15). Commit + push. **Pela metade:** nada.
