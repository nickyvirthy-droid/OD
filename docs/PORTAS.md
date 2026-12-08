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

---

# RETRATO MEDIDO — 08/12/2026, 10h24

> Regeração pedida no TODO (checkbox “Regerar o inventário de portas medido”).
> Comandos: `ss -tlnpH` (com root, para ver dono de cada socket), `ss -ulnp`,
> `docker ps --format '{{.Names}} {{.Ports}}'`, `docker port`, `ufw status
> verbose`, `nft list ruleset`. **Leitura apenas** — nada foi aberto, fechado
> ou reiniciado. O retrato de 29/10 acima fica como está (histórico).

## O endereço da máquina mudou de papel

Em 29/10 a medição foi feita em **192.168.0.250**. Hoje esse endereço é o
**Wi-Fi de reserva** (`wlx000f0037acf0`, métrica 600) e o endereço principal é
**192.168.0.205** no cabo (`enp2s0`, métrica 100) — é o que está documentado em
`runtime/netplan/70-wifi-reserva.yaml` e o que o `docker/tools-compose.yaml`
usa nos binds desde 21/10 (ordem do dono: “as 9 ferramentas na casa sem
Tailscale”). Consequência prática: **o painel de ferramentas responde em
`.205`, não em `.250`**; quem guardou `.250` em favorito/aparelho está batendo
na interface errada.

## Números

- **267 sockets TCP** escutando (eram 255 em 29/10).
- **200** deles são a faixa `8600-8699` do AzuraCast (mesmo tamanho de antes).
- `ufw` **ativo**, padrão *deny incoming*; liberados só `22`, `8000` e `8123`
  (IPv4 e IPv6).

## O que entrou desde 29/10

| Porta | Onde escuta | Serviço | Observação |
|---|---|---|---|
| 3000 | `192.168.0.205` | Grafana (`network_mode: host`) | tem login |
| 3100 | `192.168.0.205` + `127.0.0.1` | Loki | sem autenticação |
| 3200 | `192.168.0.205` + `127.0.0.1` | Tempo | sem autenticação |
| 9090 | `*` (todas as interfaces) | Prometheus (`network_mode: host`) | **sem autenticação** |
| 14318 | `127.0.0.1` | Tempo (OTLP HTTP) | — |
| 4317, 4318 | `127.0.0.1` | otel-collector | — |
| 8888 | `127.0.0.1` | otel-collector (telemetria interna) | — |

O bloco de observabilidade inteiro é posterior ao retrato de 29/10.

## O que saiu ou mudou de número

- **`49374` (`opencode serve`)** — não escuta mais; o processo não está rodando.
- **`37603`, `41377`** (efêmeros do Home Assistant) — hoje são **`43139`**
  (bind em `.205`) e **`34731`** (bind em `.250`). Efêmeros por natureza.
- UDP: os donos de descoberta mudaram — hoje `38385` e `47343` (eram `38787` e
  `53141`). Seguem `1900`, `5353`, `41641` (WireGuard do `tailscaled`), `53`.
- O resto da tabela de 29/10 continua válido porta por porta: `22`, `8000`,
  `8001`, `8090`-`8480`, `8091`, `8445`, `18554`, `18555`, `20220`, `8600-8699`,
  `5432`, `8081`, `8466`, `8765`, e a tailnet (`443`, `1883`, `8200`, `8410`,
  `8420`, `8443`, `8446`, `40804`, `55870`).

## Correção na leitura de 29/10: o que o `ufw` realmente deixa passar

O retrato anterior descrevia “aberto na rede interna” olhando só o socket.
Com o `ufw` no padrão *deny incoming*, o que chega de outro aparelho é:

- **Alcançável:** tudo que o Docker publica — `8090`, `8100`, `8200`, `8400`,
  `8410`, `8420`, `8430`, `8470`, `8480`, `8091`, `8445`, `20220`,
  `8600-8699`, `3100`, `3200` — porque o `docker-proxy` entra na cadeia
  `nat`/`DOCKER` + `FORWARD`, avaliada **antes** do filtro do `ufw` (14 cadeias
  Docker no `nft`; o `ufw-docker` não está instalado). Isso é o
  comportamento conhecido do Docker, não um ajuste feito aqui.
- **Bloqueado pelo `ufw`, mesmo escutando em `0.0.0.0`:** `8001` (WebSocket do
  `od-core`), `18555` (go2rtc), `9090` (Prometheus), `3000` (Grafana, host net).
- **Liberado explicitamente:** `22` (SSH), `8000` (API/chat), `8123` (Home
  Assistant).

**Isso muda dois pontos do retrato de 29/10:**

1. **`18555` (go2rtc) não está exposto na LAN hoje** — o socket escuta em todas
   as interfaces e continua **sem senha**, mas o `ufw` barra a chegada. O risco
   deixa de ser “qualquer aparelho da rede vê as câmeras” e passa a ser “basta
   um `ufw allow 18555` para vazar sem senha”. A decisão de restringir o bind
   para `127.0.0.1` continua valendo, agora com prioridade menor.
2. **`8001` (WebSocket do chat) também está barrado na LAN.** Só `8000` está
   liberado. Se algum cliente da casa usa `/ws` em `:8001`, ele está falhando —
   ou o chat passa pelo `8000`, ou falta uma regra. Não alterei nada.

**Limite desta medição:** socket e regras provam o que *pode* passar; a prova
final é um `curl` de outro aparelho da rede (`nc -z 192.168.0.205 8001` e
`18555`). Não há segundo aparelho disponível nesta sessão.

---

# CANAL ntfy — 08/12/2026, 14h57

> Entrou junto com o sink de notificações (`integrations/ntfy.py`). Medição de
> novo depois de subir o container `od-ntfy`, como manda o cabeçalho deste
> documento. **Leitura apenas** — nada foi aberto, fechado ou reiniciado.

## A porta

| Porta | Onde escuta | Serviço | Container | Proteção |
|---|---|---|---|---|
| 2586 | `127.0.0.1` **e** `192.168.0.205` | ntfy (HTTP/WebSocket de inscrição) | `od-ntfy` (`binwiederhier/ntfy:v2.38.4`) | **usuário/senha + token** (`auth-default-access: deny-all`) |

- Publicado pelo `docker-proxy` (`127.0.0.1:2586->80`, `192.168.0.205:2586->80`),
  ou seja, **entra no bloco que passa pelo `ufw` via cadeia `DOCKER`** — igual a
  `8090`-`8480`. Estar publicado em `127.0.0.1` **não** restringe nada aqui: é a
  regra do Docker, não um ajuste deste documento.
- Dentro do container o ntfy escuta em `:80`; o `2586` é só o lado de fora.
- **Sem rota no Tailscale:** `tailscale serve status` / `funnel status` não têm
  nada apontando para `2586`, e o servidor não anuncia rotas de sub-rede
  (`AdvertiseRoutes: null`). Ou seja: **alcançável só de dentro da LAN** — nem
  do Funnel, nem da tailnet. Se um dia o celular do dono precisar do ntfy fora
  de casa, é uma rota a mais em `tailscale serve` (decisão dele).
- Cache em `/home/alex/omegadrakon-tools/ntfy` (retenção de 48 h).
- `GET /v1/health` responde **200** medido nas duas rotas:
  `http://127.0.0.1:2586/v1/health` e `http://192.168.0.205:2586/v1/health`.

## O caminho do alerta

`od-core` (host, `8000`) → `POST http://127.0.0.1:2586/<OD_NTFY_TOPIC>` → ntfy.
O `od-core` fala com o ntfy por `127.0.0.1`, então o canal continua de pé mesmo
que o `ufw` passe a barrar o `2586` vindo da LAN.

## Fechado com autenticação — 08/12/2026, 15h0x

O ponto em aberto da primeira medição ("o tópico é a única credencial") foi
fechado no mesmo dia:

- `docker/ntfy-server.yml`: `auth-file: /var/cache/ntfy/auth.db`,
  `auth-default-access: "deny-all"`, `enable-login: true`,
  `enable-signup: false`. Base de usuários em `auth.db`, no volume do cache
  (`/home/alex/omegadrakon-tools/ntfy`), **fora do repositório**.
- **Usuário `alex`** (admin) — login do app no celular. Senha aleatória de 24
  caracteres, só no `.env` (`OD_NTFY_USER` / `OD_NTFY_PASSWORD`).
- **Token `od-core`** — o que o `od-core` manda em `Authorization: Bearer`
  (`OD_NTFY_TOKEN` no `.env`, incluído na allowlist do espelho do cofre). O
  token do `od-core` não carrega senha nenhuma no código.
- **Prova medida agora:** publicação e leitura **anônimas** devolvem **403**;
  publicação com `Bearer` **200**; leitura com `-u alex:senha` **200**. O
  `/v1/health` continua **200** sem credencial (é só o estado do servidor).
- **Prova de ponta a ponta:** `od-core` reiniciado (MainPID 1325452,
  `NRestarts=0`, `/health` 200) e o alerta real de `restart` chegou no tópico
  **com a auth ligada** — o sink está publicando com o token novo.

**O que a auth não resolve:** quem estiver na LAN ainda alcança a porta (TCP
aberto); sem credencial não lê nem publica, mas vê que o serviço existe. E
`ufw deny 2586` não vale, porque o `docker-proxy` entra na cadeia `DOCKER`
antes do filtro — o isolamento de rede, se for desejado, teria de ser feito não
publicando em `192.168.0.205` (o que tiraria o celular do canal).

**Limite conhecido:** senha e token vivem em texto claro no `.env` (modo 600) e
no `auth.db` em bcrypt/token — é o mesmo padrão das outras credenciais do
projeto, não um cofre separado.

## Números desta medição

- **269 sockets TCP** escutando (eram 267 às 10h24; os **+2** são exatamente o
  `2586` das duas rotas). A faixa `8600-8699` segue com **200**.
- Nenhum socket novo em `0.0.0.0` além do que já existia: o ntfy está em
  endereços explícitos (`127.0.0.1` e `.205`).

## Conferência das portas do retrato das 10h24

Remeço das que entraram desde 29/10 (o "conferir as portas novas"):

| Porta | Documento dizia | Medido às 14h57 | Situação |
|---|---|---|---|
| 3000 Grafana | `192.168.0.205` | `192.168.0.205:3000` | igual |
| 3100 Loki | `.205` + local | `.205:3100` e `127.0.0.1:3100` | igual |
| 3200 Tempo | `.205` + local | `.205:3200` e `127.0.0.1:3200` | igual |
| 9090 Prometheus | `*` | `*:9090` | igual (segue **sem autenticação**) |
| 14318 Tempo OTLP | local | `127.0.0.1:14318` | igual |
| 4317 / 4318 otel | local | `127.0.0.1:4317`, `127.0.0.1:4318` | igual |
| 8888 otel interno | local | `127.0.0.1:8888` | igual |
| 8765 control-bridge | local | `127.0.0.1:8765` | igual |
| 8000 / 8001 `od-core` | `0.0.0.0` | `0.0.0.0:8000`, `0.0.0.0:8001` (pid 1300671) | igual |
| 8123 HA | `0.0.0.0` | `0.0.0.0:8123` + `[::]:8123` | igual |
| 2586 ntfy | — | `127.0.0.1:2586`, `.205:2586` | **novo** |

**Contagem:** 269 sockets TCP, 200 na faixa do AzuraCast — bate com o retrato
das 10h24 mais os dois do ntfy. Nada divergiu; nenhuma porta documentada sumiu.
`ufw` não pôde ser relido nesta sessão (`sudo -n` sem cache de credencial) — a
última leitura válida continua a das 10h24: padrão *deny incoming*, liberados
`22`, `8000`, `8123`.
