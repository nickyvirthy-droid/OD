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
| Fonte e cartão | já com o dono |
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
