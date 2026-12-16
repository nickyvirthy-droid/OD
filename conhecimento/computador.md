# O computador do Omega Drakon (inventário)

> Fonte: comandos diretos nesta máquina em **16/12/2026** (`lscpu`, `free`,
> `lsblk`, `df`, `dpkg`, `docker`, `systemctl`, `ls /usr/share/applications`).
> Atualizar com data nova quando algo mudar. Chrome/headless: ver
> `conhecimento/navegador_chrome.md`.

## Sistema

| Item | Valor |
|---|---|
| SO | **Ubuntu 24.04.5 LTS** (Noble) |
| Kernel | Linux 6.8.0-155-generic x86_64 |
| Desktop | GNOME (X11) — **servidor sem display gráfico conectado** |
| Pacotes apt | 1.649 · sem Flatpak · snap vazio |

## Hardware

| Item | Valor |
|---|---|
| CPU | Intel Core **i5-6500 @ 3.20 GHz** — 4 threads (2015) |
| RAM | **7,7 GiB** total (≈4,3 livres na medição) |
| GPU | Intel **HD Graphics 530** (integrada) — **sem NVIDIA**, sem compute |
| Discos | ver abaixo |

### Discos e uso (atenção nos cheios)

| Disco | Montagem | Tamanho | Uso |
|---|---|---|---|
| `sda` (MV256GB, SSD) | `/` (LV do sistema) | 232 G | **185 G usados — 84%, 37 G livres** ⚠ |
| `sdb` (Expansion HDD) | `/home/alex/Midia` | 916 G | **725 G usados — 84%, 145 G livres** ⚠ |
| `sdc` (Expansion) | `/home/alex/Arquivos` | 916 G | 354 G usados — 41%, 516 G livres |
| `sr0` | DVD+RW (leitura) | 1 G | — |

⚠ **Dois volumes em 84%**: o do sistema tem só 37 G de folga (builds,
Docker e `/tmp` nascem ali). Antes de qualquer crescimento (imagens Docker,
Flutter, APKs), considerar limpeza (`docker system df`, `/var/log`, caches).

## Toolchains de desenvolvimento

| Ferramenta | Versão / onde |
|---|---|
| Python | **3.12.3** (sistema) + `.venv` do projeto |
| Node / npm | **v22.23.5** / 10.9.9 (`~/.local/opt/node`) |
| git / gcc / cmake / make | 2.43.0 / 13.3.0 / presente / presente |
| **Flutter** | canal stable, checkout **ago/2026** (`d3b14c8`) + **Android SDK** em `~/android-sdk` |
| JDK | **17 portátil** em `OmegaDrakon/.tools/` (fora do PATH — `java` não responde) |
| Docker | **29.10.2** (26 imagens, 19 containers) |
| ffmpeg | 6.1.1 |
| Perl | presente · **sem** Go, Rust, PHP, Ruby, R, Java no PATH |

### CLIs e utilitários

- **Editores:** vim, nano, micro · multiplexadores: tmux, screen, byobu
- **Monitor:** htop · **rede:** curl, wget, rsync · **dados:** jq, 7z/p7zip
- **npm global:** `opencode`, `kilocode`, corepack, `@google`, `@openai`
- **`/usr/local/bin`:** `freebuff` (node), `od-interpreter`, `od-task` (scripts do OD)

## Programas gráficos (15 `.desktop` — todos terminal/ferramenta)

`byobu`, `htop`, `vim`, `micro`, `zutty` (terminal), `yelp`, `info`,
`idle`/`idle-python3.12`, `python3.12`, **Cheese** (webcam), **ImageMagick**
(`display-im6.q16`), agentes snap/portal.

**Não tem:** navegador gráfico, LibreOffice, VLC, GIMP, editor de imagem.
É um servidor de cabeça — ver `navegador_chrome.md` para o headless.

## Docker — 19 containers (15 no ar desde 3d, 4 parados)

**Rodando:** `azuracast` (rádio), `od-ntfy`, `od-kiwix`, `od-backup-externo`,
`od-grafana` + `od-tempo` + `od-prometheus` + `od-promtail` + `od-loki`
+ `od-otel-collector` (stack de observabilidade), `od-filebrowser`,
`od-calibre-web`, `od-vaultwarden`, `od-homebox`, `homeassistant`.

**Parados (4d):** `od-stirling-pdf`, `od-flatnotes`, `od-it-tools`,
`od-cyberchef`.

**Imagens base:** alpine, debian bookworm-slim, `postgres:16-alpine`,
`flatnotes` 5.4/5.5, `vaultwarden` 1.36/1.37.

## Serviços systemd

**User (`systemctl --user`):**
- `od-core` — **Omega Drakon — CORE** (API REST 8000 + Telegram Bot) ← reiniciar aqui
- `od-llm` — LLM local (`llama-server`, **qwen2.5-coder-3b**)
- `od-azura-proxy` — proxy do painel AzuraCast (porta 8446, tailnet)
- `od-migracao-temp` — migração de mídia em andamento

**Sistema:** `docker.service`, `od-control-bridge`.
`od-core.service` **não existe no systemd de sistema** — é user unit (é
por isso que `systemctl status od-core` diz "not found" e
`systemctl --user status od-core` funciona).
