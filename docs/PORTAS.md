# PORTAS DO SERVIDOR — o que escuta, de onde e com qual proteção

> **Medição original: 29/10/2026, 11h30, em 192.168.0.250** (leitura apenas —
> nada foi aberto nem fechado). Documento nascido do `analise/portas.txt` na
> análise da caixa de entrada de 08/12/2026 (regra 22): era a única informação
> daquela pasta que **não existia em lugar nenhum** do repositório.
>
> **Retrato, não promessa:** a máquina muda (containers sobem e descem, o HA
> reinicia e troca as portas efêmeras). Antes de concluir que uma porta está
> fechada, meça de novo: `ss -tlnp` e `docker ps --format '{{.Names}} {{.Ports}}'`.

## Resumo

**255 sockets TCP** escutando, dos quais **200** são a faixa `8600-8699` do
AzuraCast publicada em IPv4+IPv6. O resto se divide em: aberto na rede interna,
só local (`127.0.0.1`) e só na tailnet. **A única porta que sai para a internet
é a 443 do Tailscale Funnel.**

## Aberto na rede interna (chegável por `192.168.0.250`)

| Porta | Serviço | Container |
|---|---|---|
| 22 | SSH do servidor (`sshd`) | host |
| 8000 | `od-core` — API/chat (login + `X-API-Key`) | host |
| 8001 | `od-core` — WebSocket do chat (`/ws`) | host |
| 8090 | Kiwix — Wikipédia offline | `od-kiwix` |
| 8091 | Painel AzuraCast (HTTP, login do próprio Azura) | `azuracast` |
| 8100 | CyberChef | `od-cyberchef` |
| 8123 | Home Assistant | rede do host |
| 8200 | FlatNotes (blocos de notas) | `od-flatnotes` |
| 8400 | Stirling PDF | `od-stirling-pdf` |
| 8410 | File Browser | `od-filebrowser` |
| 8420 | Calibre Web (e-books) | `od-calibre-web` |
| 8430 | IT Tools | `od-it-tools` |
| 8445 | Painel AzuraCast (HTTPS, nginx → `/login`) | `azuracast` |
| 8470 | Homebox (inventário da casa) | `od-homebox` |
| 8480 | Vaultwarden (cofre de senhas) | `od-vaultwarden` |
| 8600-8699 | Streams do AzuraCast (`8600` = `/radio.mp3` da Nicky) | `azuracast` |
| 18555 | go2rtc (vídeo das câmeras) — **⚠ API sem senha, em todas as interfaces** | Home Assistant |
| 20220 | SFTP do AzuraCast (upload de música) | `azuracast` |
| 37603, 41377 | Listeners de descoberta do Home Assistant (efêmeros, trocam a cada reinício) | Home Assistant |

## Só local (`127.0.0.1` — não abre no `.250`)

| Porta | Serviço |
|---|---|
| 53 | `resolved` (DNS do sistema) |
| 5432 | PostgreSQL — o banco do OD |
| 8081 | `llama-server` (LLM local `qwen2.5-coder-3b`, `od-llm`) |
| 8466 | `od-azura-proxy` (conserta o `Host` antes do 8446 da tailnet) |
| 8765 | `od-control-bridge` |
| 18554 | go2rtc (a outra metade) |
| 49374 | `opencode serve` (ferramenta de dev local) |

## Só na tailnet (fora de casa, só com os aparelhos do dono — não é LAN)

| Porta | Serviço |
|---|---|
| 443 | **Tailscale Funnel** — a única porta exposta à internet |
| 1883 | MQTT (o mosquitto escuta só em `127.0.0.1`; a tailnet encaminha) |
| 8443 | Ferramentas (`/wiki`, `/files`, `/books`, `/homebox`, `/stirling`, `/it-tools`…) |
| 8446 | Painel AzuraCast de fora |
| 40804, 55870 | página “Hello, this is my Tailscale device” e porta efêmera do `tailscaled` |

## UDP (descoberta)

`1900` SSDP · `5353` mDNS · `38787` e `53141` (efêmeros) · `41641` WireGuard do
`tailscaled` · `53` DNS local. Os donos de `1900`, `38787` e `53141` são
processos de root — não dá para nomear sem `sudo`.

## Leitura honesta (como estava em 29/10)

- Tudo que é LAN estava nos conformes da **regra 18** (portas e exposição).
- **Nenhuma porta exposta à internet**, exceto a `443` do Funnel (Tailscale) —
  o resto é LAN + tailnet.
- **Dois pontos em aberto, que continuam valendo até prova em contrário:**
  1. **`18555` (go2rtc, câmeras) escuta em todas as interfaces e sem senha.**
     Restringir para `127.0.0.1` é uma linha de configuração — decisão do dono,
     porque mexe em como o Home Assistant e o app falam com as câmeras.
  2. **`20220` (SFTP)** e **`8091`/`8445` (painel Azura)** escutam em
     `0.0.0.0`: têm login, mas qualquer aparelho da rede os enxerga.
