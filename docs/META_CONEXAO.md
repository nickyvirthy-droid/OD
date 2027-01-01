# CONEXÃO COM A META — relatório técnico exato (21/11/2026)

Resposta ao pedido do dono no `txt.txt` (*"preciso preparar sua conexão com o
Meta AI"*), com o que está **no código e na configuração desta máquina** —
nada de suposição. No fim, o que já foi preparado e o que falta.

> **Fato primeiro:** a Meta não tem API pública para "conversar com o Meta AI"
> de fora. O caminho real de conexão é o **WhatsApp Business Cloud API**
> (Graph API). O que foi preparado é o lado do servidor desse webhook.

## 1. LINGUAGEM E FRAMEWORK

**LINGUAGEM:** Python **3.12.3** (venv em `.venv/`; `python3 --version`).

**FRAMEWORK:** **nenhum framework web** — servidor HTTP da biblioteca padrão:
`ThreadingHTTPServer` + `BaseHTTPRequestHandler`, com roteamento declarativo
próprio em `integrations/api/server.py` (`_ROUTE_SPECS` → `ROUTES`, 146 rotas).
Não há FastAPI, Flask nem Express instalados; o que existe é a cadeia de LLM,
memória e actions do OmegaDrakon por baixo.

## 2. PORTAS E ROTAS

**PORTA:** **8000** (`integrations/api/server.py`, `APIConfig.port = 8000`;
`OD_API_PORT` no `.env`). Escuta em `127.0.0.1:8000` e, pelo launcher,
`OD_API_HOST` (padrão `0.0.0.0`) — na LAN o site é `192.168.0.250:8000`.
**8470 é o Homebox**, outra ferramenta (container `od-homebox`), não o OD.

Rotas: **146** no total, todas em `integrations/api/server.py`. Quase todas
respondem **JSON** (`_json`); HTML em `/site`, `/chat`, `/dashboard`, `/admin`,
`/radio-pro`, `/registry*`; texto puro em `/metrics` e `/webhook/meta`.

| Método | Rota | Auth |
|---|---|---|
| `GET` | `/` | pública/portão no handler |
| `POST` | `/account/api-key` | chave |
| `POST` | `/account/password` | chave |
| `GET` | `/actions` | chave |
| `GET` | `/admin` | pública/portão no handler |
| `GET` | `/admin/auto-update` | chave |
| `POST` | `/admin/auto-update/dry-run` | chave |
| `POST` | `/admin/auto-update/reset` | chave |
| `POST` | `/admin/auto-update/rollback` | chave |
| `POST` | `/admin/cache/prune` | chave |
| `DELETE` | `/admin/dev/caixa` | chave |
| `GET` | `/admin/dev/caixa` | chave |
| `POST` | `/admin/dev/caixa` | chave |
| `GET` | `/admin/dev/sessao` | chave |
| `POST` | `/admin/dev/sessao` | chave |
| `GET` | `/admin/downloads` | chave |
| `POST` | `/admin/downloads` | chave |
| `GET` | `/admin/downloads/events` | chave |
| `DELETE` | `/admin/downloads/{job_id}` | chave |
| `GET` | `/admin/downloads/{job_id}` | chave |
| `POST` | `/admin/downloads/{job_id}/cancel` | chave |
| `GET` | `/admin/estado-ia` | chave |
| `GET` | `/admin/ferramentas` | chave |
| `POST` | `/admin/ferramentas` | chave |
| `GET` | `/admin/ferramentas/export` | chave |
| `GET` | `/admin/ferramentas/import` | chave |
| `POST` | `/admin/ferramentas/import` | chave |
| `DELETE` | `/admin/ferramentas/{id}` | chave |
| `PUT` | `/admin/ferramentas/{id}` | chave |
| `POST` | `/admin/ferramentas/{id}/rollback` | chave |
| `GET` | `/admin/google/apis` | pública/portão no handler |
| `GET` | `/admin/google/auth` | pública/portão no handler |
| `DELETE` | `/admin/ideias` | chave |
| `GET` | `/admin/ideias` | chave |
| `PUT` | `/admin/ideias` | chave |
| `DELETE` | `/admin/limitacoes` | chave |
| `GET` | `/admin/limitacoes` | chave |
| `POST` | `/admin/marketplace/atualizar/{id}` | chave |
| `GET` | `/admin/marketplace/catalogo` | chave |
| `GET` | `/admin/marketplace/catalogo/{id}` | chave |
| `GET` | `/admin/marketplace/categorias` | chave |
| `POST` | `/admin/marketplace/desinstalar/{id}` | chave |
| `GET` | `/admin/marketplace/instalados` | chave |
| `POST` | `/admin/marketplace/instalar/{id}` | chave |
| `POST` | `/admin/marketplace/publicar` | chave |
| `DELETE` | `/admin/marketplace/publicar/{id}` | chave |
| `GET` | `/admin/marketplace/reviews/media/{id}` | chave |
| `GET` | `/admin/marketplace/reviews/{id}` | chave |
| `POST` | `/admin/marketplace/reviews/{id}` | chave |
| `GET` | `/admin/marketplace/stats` | chave |
| `GET` | `/admin/marketplace/tags` | chave |
| `POST` | `/admin/os-updater/executar` | chave |
| `POST` | `/admin/os-updater/reboot` | chave |
| `GET` | `/admin/os-updater/status` | chave |
| `GET` | `/admin/registry` | chave |
| `POST` | `/admin/registry` | chave |
| `POST` | `/admin/registry/collections` | chave |
| `POST` | `/admin/registry/collections/{nome}/encerrar` | chave |
| `DELETE` | `/admin/registry/{public_id}` | chave |
| `PUT` | `/admin/registry/{public_id}` | chave |
| `DELETE` | `/admin/registry/{public_id}/chat/{msg_id}` | chave |
| `POST` | `/admin/registry/{public_id}/photo` | chave |
| `POST` | `/admin/registry/{public_id}/posse` | chave |
| `GET` | `/admin/registry/{public_id}/posse/qr` | chave |
| `GET` | `/admin/tasks` | chave |
| `POST` | `/admin/tasks` | chave |
| `GET` | `/admin/tasks/events` | chave |
| `DELETE` | `/admin/tasks/{task_id}` | chave |
| `GET` | `/admin/tasks/{task_id}` | chave |
| `POST` | `/admin/tasks/{task_id}/retry` | chave |
| `GET` | `/admin/users` | chave |
| `DELETE` | `/admin/users/{username}` | chave |
| `POST` | `/admin/users/{username}/password` | chave |
| `PUT` | `/admin/users/{username}/role` | chave |
| `GET` | `/admin/vigia` | chave |
| `POST` | `/admin/vigia/bloquear` | chave |
| `POST` | `/admin/vigia/conhecer` | chave |
| `POST` | `/anon/message` | pública/portão no handler |
| `GET` | `/api/radio/agora` | pública/portão no handler |
| `DELETE` | `/api/radio/cantores` | chave |
| `GET` | `/api/radio/cantores` | chave |
| `POST` | `/api/radio/cantores` | chave |
| `GET` | `/api/radio/musicas` | pública/portão no handler |
| `DELETE` | `/api/radio/musicas/bloqueadas` | pública/portão no handler |
| `POST` | `/api/radio/musicas/bloqueadas` | pública/portão no handler |
| `POST` | `/api/radio/musicas/decisao` | pública/portão no handler |
| `DELETE` | `/api/radio/musicas/excecoes` | pública/portão no handler |
| `POST` | `/api/radio/musicas/excecoes` | pública/portão no handler |
| `POST` | `/api/radio/musicas/excluir` | pública/portão no handler |
| `GET` | `/api/radio/pro/dados` | pública/portão no handler |
| `POST` | `/api/radio/pro/pedido` | pública/portão no handler |
| `GET` | `/api/radio/pro/traducao` | pública/portão no handler |
| `POST` | `/api/v1/chat/decision` | chave |
| `GET` | `/api/v1/chat/stream` | chave |
| `GET` | `/app/version` | pública/portão no handler |
| `POST` | `/auth/login` | pública/portão no handler |
| `POST` | `/auth/logout` | chave |
| `GET` | `/auth/me` | chave |
| `POST` | `/auth/register` | pública/portão no handler |
| `POST` | `/auth/session-cookie` | pública/portão no handler |
| `GET` | `/capabilities` | chave |
| `GET` | `/chat` | pública/portão no handler |
| `GET` | `/dashboard` | pública/portão no handler |
| `GET` | `/dashboard/stats` | chave |
| `POST` | `/executa` | chave |
| `DELETE` | `/f/(?P<nome>caderno|cyberchef|caixa|cofre)(?P<resto>/.*)?` | pública/portão no handler |
| `GET` | `/f/(?P<nome>caderno|cyberchef|caixa|cofre)(?P<resto>/.*)?` | pública/portão no handler |
| `POST` | `/f/(?P<nome>caderno|cyberchef|caixa|cofre)(?P<resto>/.*)?` | pública/portão no handler |
| `PUT` | `/f/(?P<nome>caderno|cyberchef|caixa|cofre)(?P<resto>/.*)?` | pública/portão no handler |
| `GET` | `/health` | pública/portão no handler |
| `DELETE` | `/history/{user_id}` | chave |
| `GET` | `/history/{user_id}` | chave |
| `DELETE` | `/history/{user_id}/messages/{message_id}` | chave |
| `GET` | `/history/{user_id}/stats` | chave |
| `GET` | `/llms` | chave |
| `GET` | `/memory/{user_id}/search` | chave |
| `POST` | `/message` | chave |
| `GET` | `/metrics` | pública/portão no handler |
| `GET` | `/presence/today` | pública/portão no handler |
| `GET` | `/profile/preferences` | chave |
| `PUT` | `/profile/preferences` | chave |
| `GET` | `/profiles` | pública/portão no handler |
| `GET` | `/profiles/{name}` | pública/portão no handler |
| `GET` | `/push/devices` | chave |
| `POST` | `/push/register` | chave |
| `POST` | `/push/test` | chave |
| `POST` | `/push/unregister` | chave |
| `GET` | `/radio-pro` | pública/portão no handler |
| `POST` | `/radio/webhook/{token}` | pública/portão no handler |
| `GET` | `/registry` | pública/portão no handler |
| `GET` | `/registry/collections` | pública/portão no handler |
| `POST` | `/registry/posse` | chave |
| `GET` | `/registry/{codigo}` | pública/portão no handler |
| `GET` | `/registry/{codigo}/chat` | pública/portão no handler |
| `POST` | `/registry/{codigo}/chat` | chave |
| `GET` | `/registry/{codigo}/photo` | pública/portão no handler |
| `GET` | `/site` | pública/portão no handler |
| `GET` | `/site/{file}` | pública/portão no handler |
| `GET` | `/supervision` | chave |
| `POST` | `/transcribe` | chave |
| `POST` | `/tts` | chave |
| `GET` | `/webhook/meta` | pública/portão no handler |
| `POST` | `/webhook/meta` | pública/portão no handler |
| `GET` | `/ws/chat` | chave |

## 3. AUTH

Hoje existem **três formas** de credencial, verificadas no dispatch
(`_check_api_key`) e nos handlers:

1. **`OD_API_KEY` do servidor** — header `X-API-Key` (é a chave do dono,
   ganha papel admin e assume `OD_OWNER_USERNAME`).
2. **Conta de usuário** — `POST /auth/register` + `POST /auth/login` devolvem
   `Authorization: Bearer <token>`; a sessão do navegador vira cookie
   `od_sessao` (httpOnly). API keys de usuário (`od_...`) também valem como
   `X-API-Key`.
3. **Portões por handler** — token no path (`/radio/webhook/{token}`) ou
   cookie de ouvinte (`/radio-pro`, `/f/*`).

`auth_all` está **ligado** em produção (`OD_API_AUTH_ALL=1`): qualquer rota
não listada abaixo exige credencial. **Rotas públicas hoje** (sem login):

`/anon/message`, `/api/radio/agora`, `/api/radio/musicas/bloqueadas`, `/api/radio/musicas/decisao`, `/api/radio/musicas/excecoes`, `/api/radio/musicas/excluir`, `/api/radio/musicas`, `/api/radio/pro/dados`, `/api/radio/pro/pedido`, `/api/radio/pro/traducao`, `/app/version`, `/auth/login`, `/auth/register`, `/auth/session-cookie`, `/f/(?P<nome>caderno|cyberchef|caixa|cofre)(?P<resto>/.*)?`, `/radio-pro`, `/radio/webhook/{token}`, `/registry/collections`, `/registry/{codigo}/chat`, `/registry/{codigo}/photo`, `/registry/{codigo}`, `/registry`, `/webhook/meta`

## 4. FUNNEL

O estado real (`tailscale funnel status`, 21/11):

```
https://nicky-server.tail1b1f51.ts.net (Funnel on)
|-- /          proxy http://127.0.0.1:8000
|-- /ws        proxy http://127.0.0.1:8001
|-- /radio.mp3 proxy http://127.0.0.1:8600/radio.mp3
```

O Funnel aponta para a **porta 8000** (o OD). As portas 8410/8420/8430/8466
etc. aparecem como *tailnet only* — não saem para a internet. O comando exato
usado para montar isso não está registrado no repositório; o que dá para
afirmar é o **estado acima**, que é o que o `tailscaled` serve agora.
**Consequência para a Meta:** o webhook precisa de URL pública HTTPS — hoje a
única pública é o Funnel na raiz; `/webhook/meta` já cai nela.

## 5. HOMEBOX

**Sim, leio o Homebox.** Por **API REST** (`integrations/homebox.py`),
`Authorization: Bearer <HBOX_API_KEY>`, base `OD_HOMEB_URL`
(`http://127.0.0.1:8470`, que é `192.168.0.205:8470` na LAN). A API usada é a
`/api/v1` (entities, entity-types, tags, status) — nada de escrever no banco
por fora.

**Banco:** SQLite do container em `/data/homebox.db`; no host, o diretório de
dados é `/home/alex/omegadrakon-tools/homebox/` → `homebox.db` (+ `-wal`,
`-shm`). O arquivo é root-owned e não é tocado pelo OD: leitura/escrita é
sempre pela API.

## 6. O QUE O SISTEMA CONSEGUE FAZER

**PODE_CRIAR_PING:** **Sim — criada em 21/11** (`GET /api/ping`, pública):
`{"status":"ok","sistema":"Omega Drakon","versao":"1.0"}`. Não toca banco nem
inventário; o agregado caro continua em `GET /health` (32 checks).

**PODE_CRIAR_INVENTARIO:** **Sim — criada em 21/11** como
`GET /api/public/inventario`, pública e **restrita por construção** a
`nome`, `local`, `categoria` e `quantidade` (método
`HomeboxClient.publico()`). Série, preço, notas, fabricante, garantia e ids
**não** saem; entidades de localização são filtradas. Homebox fora do ar →
503 `homebox_indisponivel` (nunca lista inventada).

## 7. O QUE JÁ FOI PREPARADO (21/11)

- **`integrations/meta.py`** — verificação do webhook (`hub.challenge`),
  assinatura `X-Hub-Signature-256` (HMAC-SHA256, fail-closed), leitura do
  payload (`messages[]` de texto/botão/interativo), divisão em 4096 caracteres
  e envio pelo Graph API.
- **Rotas** `GET /webhook/meta` (verificação) e `POST /webhook/meta`
  (mensagens → orquestrador → resposta), públicas por desenho, com portão no
  handler.
- **Verify token gerado em 21/11** e gravado em `OD_META_VERIFY_TOKEN` no
  `.env` (arquivo 600, fora do git). Verificação **provada** local e pelo
  Funnel: `GET .../webhook/meta?hub.mode=subscribe&hub.verify_token=<token>&
  hub.challenge=<x>` devolve `<x>` com **200**; token errado devolve **403**.
- **Estado das chaves em 21/11:** `OD_META_VERIFY_TOKEN` definido;
  `OD_META_TOKEN`, `OD_META_PHONE_ID` e `OD_META_APP_SECRET` **ausentes**.
  Por isso o POST ainda responde **503** (handler não plugado). Com token e
  phone_id definidos e app secret ausente, o POST falha fechado em **403**.
- **Launcher** monta o handler só quando as credenciais existem; a conversa
  usa `session_id = "meta:<wa_id>"` (histórico separado por número) e papel
  `admin` por padrão (`OD_META_ROLE`).
- **25 testes** em `tests/test_meta.py`, incluindo as rotas reais no servidor.

## 8. O QUE FALTA (lado do dono, no painel da Meta)

O verify token já está pronto. Faltam **três valores que só a Meta emite**.
Passo a passo:

1. **Criar o app:** `developers.facebook.com` → *My Apps* → *Create App* →
   tipo **Business** → adicionar o produto **WhatsApp** → *Set up*.
2. **Phone number ID:** em *WhatsApp → API Setup*, copie o **Phone number ID**
   do número de teste (não é o telefone). Anote também o número de teste.
3. **Token:**
   - para testar agora, copie o **temporary access token** (vale 24 h);
   - para ficar de pé, crie um **system user** em *Business Settings* →
     *Users → System users*, dê acesso ao app e gere um token com
     `whatsapp_business_messaging` e `whatsapp_business_management`.
4. **App secret:** *App settings → Basic* → **App secret** → *Show*.
5. **Preencher o `.env`** (só estes três; o verify token já está lá):
   ```
   OD_META_TOKEN=...
   OD_META_PHONE_ID=...
   OD_META_APP_SECRET=...
   ```
   Opcionais: `OD_META_GRAPH_VERSION` (padrão `v21.0`), `OD_META_PROFILE`,
   `OD_META_ROLE`.
6. **Webhook no painel:** *WhatsApp → Configuration → Webhook → Edit*:
   - Callback URL: `https://nicky-server.tail1b1f51.ts.net/webhook/meta`
   - Verify token: o valor de `OD_META_VERIFY_TOKEN` no `.env`
     (`grep '^OD_META_VERIFY_TOKEN=' .env | cut -d= -f2-`)
   - Clique **Verify and save** (o OD responde o challenge com 200) e
     assine o campo **messages**.
7. **Reiniciar** o `od-core` e conferir o log
   `Webhook da Meta (WhatsApp) plugado`.
8. **Testar:** adicione seu número em *API Setup → To* (até 5 números de
   teste), mande uma mensagem para o número de teste e veja a resposta no
   WhatsApp. O histórico fica em `meta:<wa_id>`.

**Conferir o token/phone sem mandar mensagem:**
```bash
set -a; . ./.env; set +a
curl -s "https://graph.facebook.com/${OD_META_GRAPH_VERSION:-v21.0}/${OD_META_PHONE_ID}?fields=display_phone_number,verified_name" \
  -H "Authorization: Bearer $OD_META_TOKEN"
```
Erro `190` = token inválido/expirado; `100` = phone_id errado.

Sem os três valores o código fica dormente — por desenho.

## 9. ESTADO EM 01/01/2027 + FLUXO DE UM PASSO (nº 5 da fila)

**Medido em 01/01/2027, 10h20** (nada foi alterado):

| Verificação | Resultado |
|---|---|
| `GET /webhook/meta` (challenge certo) local | **200** devolvendo o `hub.challenge` |
| `GET /webhook/meta` (token errado) | **403** |
| `GET /webhook/meta` pelo Funnel (HTTPS público) | **200** |
| `POST /webhook/meta` sem assinatura | **503 `meta_indisponivel`** (handler não plugado) |
| `.env` | `OD_META_VERIFY_TOKEN` **presente**; `OD_META_TOKEN`, `OD_META_PHONE_ID`, `OD_META_APP_SECRET` **ausentes** |

Ou seja: **o servidor estava pronto e provado** — e em 01/01/2027, 13h08, os
três valores entraram (ver *Implantado* abaixo); App ID `1909348087168551`.

### Fluxo de um passo (entregue em 01/01/2027)

`tools/meta_configurar.py` tirou todo o passo manual de escrever no `.env`:

```bash
# 1) o dono escreve os 3 valores no txt.txt (canal dele) e a sessão roda:
python3 tools/meta_configurar.py --de-txt --json     # só valida (sem mexer)

# 2) verde → implanta (grava .env, reinicia od-core e PROVA):
python3 tools/meta_configurar.py --de-txt --aplicar
```

O que a ferramenta faz: diagnostica → valida formato (app secret = 32 hex) →
confere token + phone id no Graph API (`190` token inválido/expirado,
`100` phone id errado) → grava **só** essas três chaves no `.env` (resto do
arquivo intacto, modo 600) → `systemctl --user restart od-core` → espera
`/health` 200 → confere no journal `Webhook da Meta (WhatsApp) plugado` →
repete o `POST` e espera **403** (assinatura) em vez de 503. **Os valores
nunca aparecem na saída** (máscara com comprimento).

### Implantado (01/01/2027, 13h08) — prova verde

O dono escreveu os 3 valores no `txt.txt` e a sessão rodou
`python3 tools/meta_configurar.py --de-txt --aplicar`:

| Prova | Resultado |
|---|---|
| Graph API `GET /{phone_id}` | **200** — número `+1 555-171-2495` (Test Number) |
| Chaves no `.env` | `OD_META_TOKEN`, `OD_META_PHONE_ID`, `OD_META_APP_SECRET` **PRESENTE** (arquivo resto intacto, modo 600) |
| `GET /health` após restart | **200** (com `X-API-Key` — ver achado abaixo) |
| journal | `Webhook da Meta (WhatsApp) plugado` |
| `POST /webhook/meta` sem assinatura | **403 `meta_assinatura_invalida`** (era 503) |
| `POST` **assinado** com o app secret (HMAC-SHA256) | **200** `{"ok": true, "recebidas": 0, "respondidas": 0, "erros": 0}` |
| `POST` com assinatura errada | **403** |
| `GET` challenge pelo Funnel (público) | **200** |
| Token (`debug_token`) | USER token emitido 01/01 12h26, **expira 02/03/2027 (60 dias)** — não é temporary de 24h; escopos `whatsapp_business_management` + `whatsapp_business_messaging` |

**Achado na implantação (regra 12):** a primeira execução saiu com
`ok: false` mesmo com tudo certo — **`/health` responde 401 sem
`X-API-Key`** porque `auth_all` liga por padrão (`OD_API_AUTH_ALL`, default
`"1"` em `runtime/launcher.py`) e `/health` não é isento. A sonda da
ferramenta foi corrigida para enviar `X-API-Key: OD_API_KEY` (do `.env`) e o
retorno agora lista em `motivo` qual prova falhou.

### Ao vivo (01/01/2027, 14h05–14h16) — recebido e respondido

3 mensagens do dono (`meta:5518996066271`, perfil guardian) passaram pelo
webhook assinado, pelo orquestrador (rota `llm` com groq e rota
`datetime`) e as respostas foram aceitas pelo Graph (200 + wamid; nenhuma
`Meta: falha ao responder` no log). Envio manual de teste via Graph
também **200**.

**Porém:** no painel o dono constatou que **precisou cadastrar a empresa
("a firma") na Meta e a entrega das mensagens aguarda a APROVAÇÃO (pode
demorar ~2 dias)** — até lá a API aceita (200) mas a mensagem não chega
ao aparelho. **Por ordem dele, o nº 5 voltou para o fim da fila** até
poder ser concluído (restam: aprovação → webhook *Verify and save* →
assinar **messages** → teste de mensagem).

### O que continua sendo do dono (2 cliques)

1. **Webhook no painel:** *WhatsApp → Configuration → Webhook → Edit*:
   `https://nicky-server.tail1b1f51.ts.net/webhook/meta` + o
   `OD_META_VERIFY_TOKEN` → **Verify and save** → assinar **messages**.
2. **Teste:** adicionar o número dele em *API Setup → To* e mandar uma
   mensagem para o número de teste.
3. **Token duradouro:** temporary token vale 24 h; para o canal ficar de pé,
   system user token (passo 3 da §8).

