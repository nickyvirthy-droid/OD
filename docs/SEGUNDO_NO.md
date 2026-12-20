# Segundo nó — Raspberry Pi 3 Model B

> **Pendência nº 1 (`docs/PENDENCIAS.md`) — parte "segundo nó de verdade".**
> Preparado em 19/12/2026 (pedido do dono: *"o rasp pode fazer bem mais do que
> isso, não deixe ele travado, prepare para que ele possa evoluir"*).

O segundo nó é o **Raspberry Pi 3 Model B** que o dono tem (Homebox, 10/12/2026,
com fonte e cartão). Ele **não** nasce travado num único serviço: recebe o
Raspberry Pi OS Lite 64-bit **padrão**, com SSH e um usuário comum, e a partir
dele pode virar qualquer coisa que rode em Linux ARM64 — vigia do servidor,
sensor, nó `ntfy`, pequeno servidor, container, script Python, o que o dono
quiser depois.

## Hardware

| Item | Valor |
|---|---|
| Placa | Raspberry Pi 3 Model B (64-bit, 1 GB RAM, Wi-Fi 802.11n + Ethernet) |
| Fonte | **SEMP** (fabricada por Scolcomp), entrada 100–240 V, saída **5 V ⎓ 2,2 A** (11 W) — analisada em 19/12, ver §Fonte de alimentação |
| Cartão | microSD 32 GB com o sistema novo (gravado em 19/12) |
| Leitor | leitor USB, ligado ao servidor para gravar o cartão |
| Papel decidido em 10/12 | **Rasp = vigia**, ESP8266 = sensor (o ESP não roda Python; o Pi pode) |

## O que já está preparado (19/12)

- **Imagem baixada e conferida:** `data/pi/2026-12-18-raspios-trixie-arm64-lite.img.xz`
  (Raspberry Pi OS Lite 64-bit, Debian Trixie, kernel 6.18, build oficial de
  2026-12-18, 524 MB).
  SHA-256 conferido contra o arquivo `.sha256` oficial:
  `f825dceb1d0e3429b920a51cd21fb41a20d806e1f4c13290830c320729cc9ccf`.
- **Script de gravação:** `tools/preparar_cartao_pi.py`.
- **Cartão antigo analisado e preservado (19/12, 10h40):** o cartão do dono
  estava com o sistema antigo `drakon` (Raspbian 12 32 bits + CasaOS + site
  PHP + Nicky AIML). Antes de apagar, o conteúdo próprio foi copiado para
  `data/legado_cartao_drakon_2026-12-19/` (1,3 GB, 1558 arquivos, fora do
  Git, entra no snapshot da HD) e analisado em `docs/CARTAO_DRAKON_ANTIGO.md`.
- **Cartão gravado e conferido (19/12, 10h40):** `/dev/sdd` gravado com a
  imagem de 18/12 em 252,7 s (3,12 GB, `dd` rc=0); conferido montado em
  leitura: bootfs tem `ssh` vazio + `userconf.txt` (1 linha, usuário `od`),
  rootfs é **Debian 13 (trixie) arm64 64-bit**. Registro em
  `data/pi/ultima_gravacao.json`.
- **Correção no script (19/12):** `--gravar` quebrava na confirmação digitada
  (o pipe da senha do `sudo -S` consumia o stdin e dava EOF); agora o script
  valida a senha do sudo por pipe e roda o filho com `sudo -n`, herdando o
  stdin de verdade — confirmação funciona em terminal e em pipe.

## Fonte de alimentação (analisada em 19/12)

O dono depositou a foto da etiqueta da fonte em `analise/`
(`Digitalizado_20261219-1044.pdf`, 1 página, 262.586 B, sha256
`5dcff4673e04ed68966b0d6dfa603e68b50408f6d623504aa0be3d1bc43785a8`);
a foto foi preservada em `data/pi/fonte_rasp_2026-12-19.pdf` (fora do Git,
entra no snapshot da HD) e a pasta `analise/` ficou vazia (regra 22).

**Etiqueta (lida da foto):**

| Campo | Valor |
|---|---|
| Marca | SEMP — Adaptador CA |
| Fabricante | Scolcomp Industrial Eletrônica da Amazônia Ltda — CNPJ 07.637.620/0001-85 — PPM Conexão Amazônia — Indústria Brasileira |
| Entrada | 100–240 V ~ 50/60 Hz, 0,4 A |
| Saída | **5 V ⎓ 2,2 A** (11 W) |

**Avaliação para o Pi 3B:**

- A fonte oficial do Raspberry Pi é **5,1 V ⎓ 2,5 A** (12,75 W). A SEMP dá
  **11 W** — cerca de 1,4 W a menos que o recomendado. A tensão (5,0 V em vez
  de 5,1 V) também é a mínima, sem margem para a queda no cabo.
- **Uso do Pi sozinho (sem monitor, sem USB, só rede e SSH):** consome em
  torno de 0,4–0,6 A em repouso e picos de ~1,2–1,5 A — cabe nos 2,2 A com
  pouca folga. O primeiro boot (expansão do cartão, chaves SSH) é o momento
  de maior consumo.
- **Uso com USB (teclado, pendrive, câmera) ou carga alta:** pode faltar
  corrente. O Pi avisa por software quando a tensão cai:
  `vcgencmd get_throttled` (0x0 = tudo ok; bit 0 = subtensão agora; bit 16 =
  subtensão já ocorreu) e `dmesg | grep -i voltage`.
- **Recomendação:** usar esta fonte para o primeiro boot e o vigia; medir
  `vcgencmd get_throttled` no primeiro acesso; se aparecer subtensão ou o Pi
  reiniciar sob carga, trocar por uma fonte **5 V / 5,1 V ≥ 2,5 A** (ideal
  3 A) com cabo USB curto e grosso. O conector deve ser micro-USB (é o do
  Pi 3B).

## Estado do primeiro boot (19/12, 12h20)

- O dono **ligou o Pi 3 com o cartão novo e esta fonte** por volta das
  10h50. O cartão já não está no leitor USB do servidor (foi para o Pi).
- **O Pi ainda não apareceu na LAN** (buscas de 10h55 a 11h15):
  `arp-scan` nas duas interfaces (`enp2s0` e `wlx…`), `nmap -sn` no
  `192.168.0.0/24`, escuta de ARP/DHCP por 45 s no `enp2s0` e vizinhança
  IPv6 — nenhum MAC Raspberry Pi (prefixo `b8:27:eb`) e nenhum `*.local`
  novo. O roteador (`192.168.0.1`, Archer C6) foi lido às 12h20 pela camada
  rica do vigia (`tools/monitor/vigia_rich.py`): **29 clientes, nenhum é o
  Pi**, e o registro de eventos (60 linhas) não tem DHCP/evento do Pi. Ou
  seja, o Pi ainda não chegou à rede.
- **Primeiro boot sem monitor:** o cartão já tem `ssh` e `userconf.txt`
  (usuário `od`); o Pi pede IP por DHCP sozinho ao ligar. Nada mais a
  preparar no cartão.
- **O que conferir no Pi:** cabo Ethernet nos dois lados (Pi e porta LAN do
  roteador), LEDs do conector aceso/piscando, cartão encaixado até o fim,
  LED vermelho aceso e LED verde piscando (leitura do cartão). Se o LED
  verde não piscar, o boot não chegou a ler o cartão. Testar também outra
  porta LAN do roteador e outro cabo.
- Quando ele aparecer, o IP sai no roteador; depois é `ssh od@<ip>`.

## Como gravar o cartão (quando o leitor USB estiver plugado)

```bash
python3 tools/preparar_cartao_pi.py --listar     # vê os discos; nada muda
python3 tools/preparar_cartao_pi.py --verificar  # confere a imagem
python3 tools/preparar_cartao_pi.py --gravar /dev/sdX   # APAGA o cartão
```

O script:
1. confere o SHA-256 da imagem;
2. exige que o alvo seja um disco **USB**, recusa o disco do sistema
   (`/` ou `/boot`) e recusa cartão menor que a imagem;
3. desmonta as partições do alvo e grava com `dd` (mostra o progresso);
4. deixa o cartão pronto para o primeiro boot sem monitor/teclado:
   - arquivo `ssh` vazio na partição de boot (SSH ligado);
   - `userconf.txt` com o usuário **`od`** e a senha padrão da OD
     (`OD_SENHA_PADRAO` do `.env`, hash SHA-512; nunca é impressa);
5. grava o resumo em `data/pi/ultima_gravacao.json`.

Depois é só tirar o cartão com segurança e pôr no Pi 3.

## Primeiro boot

1. Ligue o Pi 3 na rede por **cabo Ethernet** (mais simples) ou configure o
   Wi-Fi depois por SSH.
2. Ligue a fonte e espere 1–2 minutos (o primeiro boot redimensiona o sistema).
3. Descubra o IP no roteador (ou `ping raspberrypi.local`).
4. Entre: `ssh od@<ip>` com a senha padrão da OD.
5. No primeiro acesso: `vcgencmd get_throttled` (fonte) e
   `sudo apt update && sudo apt full-upgrade`.

## Depois do primeiro boot — deixar o nó pronto para evoluir

Nada disso está fechado no cartão; são os primeiros passos quando o Pi estiver
na rede:

- trocar o nome para algo estável (`od-vigia.local` ou outro que o dono
  escolher);
- `sudo apt update && sudo apt full-upgrade`;
- opcional, para o futuro: `git`, `python3-venv`, `docker` — o que a próxima
  função do nó pedir;
- só então entra o **vigia do servidor** (serviço pequeno que verifica o
  servidor e avisa pelo `ntfy`/Telegram quando ele cai). Ele será **um** dos
  serviços do nó, não o limite dele.

## Lições do cartão antigo

O antigo nó `drakon` foi medido antes da gravação (`docs/CARTAO_DRAKON_ANTIGO.md`);
as melhorias aplicadas no novo nó:

1. **Sistema leve:** o antigo tinha bookworm 32 bits com desktop + CasaOS +
   Docker + Apache + MariaDB + Samba (13 GB ocupados, 20+ serviços). O novo
   é Trixie 64 bits Lite, só base + SSH; cada serviço entra quando houver
   motivo.
2. **Segredos fora do código:** os scripts antigos tinham senha do MySQL em
   texto puro. No novo, credencial só no `.env` do servidor, nunca em script
   rastreado; a senha antiga está comprometida e não se reutiliza.
3. **Acesso por chave:** o antigo só tinha senha. No novo, primeiro acesso
   por senha (usuário `od`), depois adicionar chave SSH (backlog do TODO).
4. **Backup não morre junto:** os dumps mensais antigos ficavam só no próprio
   cartão. O conteúdo agora vive no servidor + snapshot HD + Telegram (o que
   é essencial).
5. **Vigia avisa de fora:** o script local `monitoring_v12.py` não avisava
   ninguém; o vigia do novo nó avisa pelo `ntfy`/Telegram quando o servidor
   cai (pendência nº 1; `monitoring_v12.py` está no arquivo como referência).
6. **Imagem atualizada:** a imagem antiga era de março/2024 e ficou parada
   desde novembro/2025; o novo começa na build de 18/12/2026.
7. **Rede simples:** o antigo tinha Wi-Fi salvo com senha; o novo começa por
   cabo Ethernet + SSH, sem Wi-Fi configurado.

## Limites

- **Não** instalar nada que exponha o nó à internet (regra 18/26) sem ordem do
  dono; o nó vive na LAN (`192.168.0.x`).
- O Pi está na mesma casa: se faltar luz, ele e o servidor caem juntos (o
  nobreak Attiv protege hoje servidor, roteador e AP; ver `docs/COMPRAS.md`).

## Estado em 20/12/2026 (69ª parte)

- **Online:** Pi na rede pelo cabo em `192.168.0.210` e pelo Wi-Fi (`Drakon`)
  em `192.168.0.211`; usuário `od`; SSH por chave do servidor.
- **Console:** HDMI mostra o prompt de senha (sem login automático).
- **Nome:** `od-pi` (cloud-init com `preserve_hostname: true`).
- **Sistema:** atualizado (`apt full-upgrade`); `git`, `jq` e
  `unattended-upgrades` instalados; fuso `America/Sao_Paulo`;
  `vcgencmd get_throttled` = `0x0` (fonte SEMP ok em repouso).
- **Falta:** instalar o vigia do servidor no Pi.

## Vigia do servidor (70ª parte, 20/12/2026)

- **Arquivos no projeto:** `tools/monitor/vigia_pi.py` (fonte) e
  `tools/monitor/od-vigia.service` (unit systemd).
- **No Pi:** `/opt/od-vigia/vigia.py`, `/etc/od-vigia/vigia.env` (600 root:
  Telegram + ntfy + URL), `/etc/systemd/system/od-vigia.service`
  (`enabled`, `active`, `Restart=always`).
- **O que faz:** testa `http://192.168.0.205:8000/` a cada 60 s; após 3
  falhas seguidas avisa por Telegram e ntfy; repete a cada 30 min enquanto o
  servidor estiver fora; avisa quando volta com a duração.
- **Teste:** `sudo python3 /opt/od-vigia/vigia.py --teste` → `health ... ok`,
  `telegram=ok ntfy=ok`; `tests/test_vigia_pi.py` 6/6.

## Backup no Pi e vigia do Pi (71ª parte, 20/12/2026)

- **Backup das coisas importantes no Pi:** `tools/backup_para_pi.py` +
  `od-backup-pi.timer` (diário 03:20) envia `.env`, chaves SSH do servidor
  e o pg_dump mais recente para `/home/od/backups/od/{env,chaves,pg_dumps}`
  (600/700, sha256 conferido, rotação 14/2/3). Igual no mesmo mês é pulado.
- **Vigia do Pi no servidor:** `tools/monitor/vigia_do_pi.py` +
  `od-vigia-do-pi.service` (`systemctl --user` no servidor): TCP 22 em
  `192.168.0.210` e `.211` a cada 5 min; alerta Telegram + ntfy após 3
  falhas, repete a cada 60 min, avisa na volta.
