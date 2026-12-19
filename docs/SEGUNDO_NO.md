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

## Limites

- **Não** instalar nada que exponha o nó à internet (regra 18/26) sem ordem do
  dono; o nó vive na LAN (`192.168.0.x`).
- O Pi está na mesma casa: se faltar luz, ele e o servidor caem juntos (o
  nobreak Attiv protege hoje servidor, roteador e AP; ver `docs/COMPRAS.md`).
