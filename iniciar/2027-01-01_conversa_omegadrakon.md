# Conversa com o Omega Drakon — 01/01/2027

> Registro da sessão (regras 3/4/23 de `iniciar/RULES.md`).

## §1 — Retomada "leia iniciar": estado verde, sem pedido novo (Freebuff/Buffy, 10h05)

**Pedido:** o dono escreveu *"leia iniciar"* (regra 3). Sem pedido de mudança —
só leitura, medição e registro.

**Brief multi-IA lido** (`python3 tools/brief_multi_ia.py`) antes de qualquer
coisa: versão 1.49.35, HEAD sincronizado com `origin/master`, árvore limpa,
checkpoint vigente = `mapa_endereco_casa_corrigido_2026_12_31`.

**Estado medido (01/01/2027, 10h00):**

- Versão **1.49.35**; **HEAD == `origin/master` == `89a52fb`**, árvore **limpa**
  (`git status --porcelain` vazio).
- `od-core`, `od-llm`, `od-azura-proxy` e `od-vigia-do-pi` **active**;
  `GET /health` → **200**. Containers: `od-jellyfin` **Up 5 days (healthy)**,
  além de `od-ntfy`, `od-kiwix`, `azuracast`, `od-backup-externo`,
  `od-otel-collector`, `od-grafana`, `od-tempo`, `od-prometheus`,
  `od-promtail` no ar.
- Discos: principal **63%** (82G livres), **Mídia 90%** (91G livres),
  **Arquivos 47%** (468G livres).
- `/home/alex/analise` **vazia** (regra 22).
- `docs/PENDENCIAS.md`: **6 abertas** — nº 8 Jellyfin, nº 5 WhatsApp/Meta
  (fim da fila), nº 18 Kaggle, nº 19 Versão 14, nº 20 Estação meteorológica,
  nº 21 Velocidade da internet.
- `txt.txt` com **256 bytes**: a nota de 31/12 20h23 (Home Assistant
  corrigido) ainda não apagada pelo dono — **nenhum pedido novo dele**.

**Migração Temp→Mídia (nº 8) em andamento:**

- `od-migracao-temp.service` **active (running)** desde 31/12 03h45
  (PID 1490281, `Nice=10`, fase `reencode`, ritmo de 30 min entre itens).
- `tools/migrar_temp.py --dry-run --fase reencode` (01/01 10h00):
  **1302 feitos · 93 pendentes** (92 reencode = **22 G** + 1 remux) —
  eram 147 pendentes em 31/12 05h05. Journal mostra o último OK às 09h27
  (`Todo Mundo Odeia o Chris T01E01`, 110 s) e descanso em curso.
  Média ~30 min/item → **~2 dias** para concluir (sem contar as 2 origens
  corrompidas: `Rihanna — We Found Love.mp4` e `Agente 86 S03Ep22`).
- `od-jellyfin`: wizard concluído, **7 bibliotecas**, acesso externo pelo
  Funnel (porta 10000) **confirmado pelo dono** em 31/12.

**Últimas entregas (31/12):** 144ª aba Ouvinte no app, 145ª mapa nativo
MapLibre (fecha o nº 7), 146ª endereço da casa corrigido — bump
**1.49.35+2102**.

**Próxima da sequência:** nº 8 Jellyfin (aguarda a migração terminar e depois
unir os 251 arquivos `ptN` de 61 obras com `ffmpeg concat -c copy`); depois
nº 5 WhatsApp, 18 Kaggle, 19 Versão 14, 20 Estação meteorológica,
21 Velocidade da internet.

**Nada alterado** em código: só leitura, medição e registro.

**Registro:** `iniciar/session.json` (`retomada_2027_01_01`),
`iniciar/ATRIBUICOES.md`, esta transcrição, `txt.txt`.

## §2 — nº 5 (Meta/WhatsApp): estado medido e ferramenta que fecha a implantação (Freebuff/Buffy, 10h45)

**Pedido:** dono: *"vamos tentar o 5"* (nº 5 de `docs/PENDENCIAS.md` —
Conexão com a Meta / WhatsApp Cloud API).

### Medido (nada alterado no servidor)

- Lado do servidor **pronto desde 21/11** (`integrations/meta.py` +
  `GET/POST /webhook/meta` públicas com portão no handler) e respondendo
  certo: **200** com o `hub.challenge` local e **200 pelo Funnel**
  (`https://nicky-server.tail1b1f51.ts.net/webhook/meta`); token errado →
  **403**; `POST` → **503 `meta_indisponivel`** (handler não plugado).
- `.env`: `OD_META_VERIFY_TOKEN` **presente**; **`OD_META_TOKEN`,
  `OD_META_PHONE_ID`, `OD_META_APP_SECRET` ausentes**. App criado pelo dono
  em 10/12 (App ID 1909348087168551). Bloqueio continua sendo a **senha do
  Facebook** para revelar o App secret — não achada em cofre nem no Google
  Gerenciador, e o Chrome aqui é headless sem sessão dele.
- Busca no repositório: nenhum arquivo guarda esses valores (só o verify
  token, em `.env` 600 e no espelho do cofre).

### Entregue: `tools/meta_configurar.py` (fecha o passo manual)

O passo do dono vira **um só** — escrever os 3 valores no `txt.txt` e mandar
rodar:

1. **diagnóstico** — o que falta + o que o servidor já responde;
2. **validação** — formato do app secret (32 hex) sem rede; com rede,
   `GET /{phone_id}?fields=display_phone_number,verified_name` no Graph
   (`190` = token inválido/expirado, `100` = phone id errado);
3. **`--aplicar`** — grava **só** as 3 chaves no `.env` (resto do arquivo
   intacto, modo 600), `systemctl --user restart od-core`, espera `/health`
   200, confere no journal `Webhook da Meta (WhatsApp) plugado` e repete o
   `POST` esperando **403** (assinatura) em vez de 503.

**Nunca imprime valor de segredo** (máscara com comprimento). Valores chegam
por argumento (`--token/--phone-id/--app-secret`) ou por `--de-txt`.

### Também

- `vault_env_mirror.py`: as 3 chaves entram na allowlist do espelho do cofre
  (com descrição); enquanto não existirem, o espelho avisa
  "ausente/vazio — item não tratado" (comportamento já testado).
- Docs: `docs/META_CONEXAO.md` **§9** (estado medido + fluxo de um passo),
  `docs/ANALISE_SISTEMA_TODO.md` §9, `docs/PENDENCIAS.md` nº 5.

### Provas

- `pytest tests/test_meta_configurar.py tests/test_meta.py` = **48 passed**
  (23 novos: `.env` preservado + 600, leitura do `txt.txt`, formato,
  máscara, diagnóstico 503/403/200, Graph 190/100, implantação com
  `systemctl`/`journalctl` injetados — **sem rede e sem restart real**);
  `pytest … test_vault_env_mirror.py test_version_policy.py test_security.py`
  = **168 passed**; **gate completo `python3 -m pytest -q` = 6635 passed /
  24 skipped / 0 failed (292 s)**.
- Execução real `python3 tools/meta_configurar.py` (só leitura) imprime:
  3 chaves AUSENTE, verify PRESENTE, verificação **200 challenge OK**,
  `POST` **503 meta_indisponivel**.

**Falta (só o dono):** os 3 valores no `txt.txt` → `--de-txt --aplicar`; depois
o webhook no painel da Meta e o teste de mensagem.

**Registro:** `docs/CHANGELOG.md` (147ª, sem bump), `docs/PENDENCIAS.md`
(nº 5), `docs/ANALISE_SISTEMA_TODO.md` §9, `docs/META_CONEXAO.md` §9,
`iniciar/session.json` (`meta_n5_ferramenta_implantacao_2027_01_01`),
`iniciar/ATRIBUICOES.md`, esta transcrição, `txt.txt`, Telegram.

## §3 — nº 5: 3 credenciais implantadas, webhook provado de ponta a ponta (Freebuff/Buffy, 13h15)

**Pedido:** dono: *"pronto, leia o txt"* (escreveu os 3 valores no
`txt.txt`) — antes, ele perguntou *"sistema esta pedindo a chave da API sua
para conectar"* e esclareceu que era a **IA Muse da Meta**: expliquei que a
chave da Muse (`MODEL_API_KEY`, `dev.meta.ai`) é **outro produto** e não
fecha o nº 5 (que usa Graph API/WhatsApp); guiei a criação da chave da Muse
por separado.

### Validação (antes de mexer em nada)

`python3 tools/meta_configurar.py --de-txt --json`:

- formato: token **257 chars**, phone id **16 chars**, app secret **32 hex** ✓
- **Graph API 200** no `GET /{phone_id}?fields=display_phone_number,verified_name`
  → número `+1 555-171-2495` (**Test Number** da Meta), sem erro 190/100.

### Implantação + achado (regra 12)

`--de-txt --aplicar` gravou as 3 chaves no `.env` (resto do arquivo
intacto, modo 600) e reiniciou o `od-core` — mas saiu **`ok: false`**.
Medindo: tudo tinha dado certo **exceto a prova do `/health`**, que
respondeu **401**: `auth_all` liga por padrão (`OD_API_AUTH_ALL` default
`"1"` em `runtime/launcher.py`) e `/health` não é isento — a sonda mandava
sem `X-API-Key`. **Corrigido na ferramenta:** sonda agora envia
`X-API-Key: OD_API_KEY` (do `.env`) e o retorno traz `motivo` listando qual
prova falhou. Testes novos/ajustados: sonda com a chave; testes de CLI
**herméticos** (pararam de bater no servidor ao vivo — que mudou de 503
para 403 justamente com a implantação).

### Prova verde final (exit 0) + E2E

| Prova | Resultado |
|---|---|
| chaves no `.env` | 3/3 PRESENTE (600) |
| `GET /health` (com chave) | **200** |
| journal | `Webhook da Meta (WhatsApp) plugado` |
| `POST` sem assinatura | **403 `meta_assinatura_invalida`** (era 503) |
| `POST` **assinado** (HMAC-SHA256 com o app secret) | **200** `{"ok": true, "recebidas": 0, "respondidas": 0, "erros": 0}` |
| `POST` assinatura errada | **403** |
| `GET` challenge pelo Funnel (público) | **200** |
| `debug_token` | USER token emitido 01/01 12h26, **expira 02/03/2027 (60 dias)** — não é temporary de 24h; escopos `whatsapp_business_management` + `whatsapp_business_messaging` |

### Testes

- `pytest tests/test_meta_configurar.py tests/test_meta.py` = **49 passed**
  (1 novo: sonda do `/health` com `X-API-Key`).
- Gate completo = **6636 passed / 24 skipped / 0 failed** (324 s).

### Falta (2 cliques do dono no painel da Meta)

1. *WhatsApp → Configuration → Webhook → Edit*: →
   `https://nicky-server.tail1b1f51.ts.net/webhook/meta` + o
   `OD_META_VERIFY_TOKEN` → **Verify and save** → assinar **messages**.
2. Teste de mensagem (API Setup → To com o número dele).

**Registro:** `docs/CHANGELOG.md` (148ª, sem bump), `docs/PENDENCIAS.md`
(nº 5), `docs/ANALISE_SISTEMA_TODO.md` §9, `docs/META_CONEXAO.md` §9,
`iniciar/session.json` (`meta_n5_implantado_2027_01_01`),
`iniciar/ATRIBUICOES.md`, esta transcrição, `txt.txt`, Telegram.

## §4 — nº 5: provado ao vivo, mas volta ao fim da fila (aguarda aprovação da Meta) (Freebuff/Buffy, 14h35)

**Pedido:** dono: *"ja mandei a mensagem"* → depois *"verifiquei na meta,
tive que cadastrar a firma, agora preciso aguardar a aprovação, pode demorar
dois dias. então essa opção volta ao final até poder ser concluida"*.

### Medido

- **Entrada ✓:** 3 mensagens do dono (`meta:5518996066271`) passaram pelo
  webhook assinado e pelo orquestrador — `Oi` → rota `llm`/groq (743 ms),
  reentrega da Meta deduplicada, `Teste dois, que horas são..` e
  `Não chegou a resposta` (rotas `datetime`/`llm`). Histórico recuperado
  via `GET /history/meta:5518996066271` (6 mensagens, 3 pares).
- **Saída ✓ no nível da API:** Graph aceitou todos os envios (200 +
  `wamid`); envio **manual de teste** para o número dele também **200**;
  **0** `Meta: falha ao responder` no journal.
- **Porém a entrega não acontece:** o dono conferiu no painel — **teve que
  cadastrar a empresa ("a firma") na Meta e agora aguarda a APROVAÇÃO
  (pode demorar ~2 dias)**. A API aceita, mas o aparelho não recebe até a
  aprovação.

### Decisão do dono (ordem explícita)

**O nº 5 volta para o FINAL da fila até poder ser concluído.** Registrado
em `docs/PENDENCIAS.md` (linha movida para depois do nº 21 + nota na
ordem de execução), `docs/ANALISE_SISTEMA_TODO.md` §9,
`docs/META_CONEXAO.md` §9 e `docs/CHANGELOG.md` (148ª). Restam, quando a
aprovação sair: webhook + *Verify and save* → assinar **messages** →
teste de mensagem.

**Fila agora:** n8 Jellyfin (espera migração Temp→Mídia) → n18 Kaggle →
n19 Versão 14 → n20 Estação → n21 Velocidade → **n5 (aguarda aprovação
da Meta)**.

**Registro:** `docs/CHANGELOG.md` (148ª), `docs/PENDENCIAS.md` (nº 5
movido), `docs/ANALISE_SISTEMA_TODO.md` §9, `docs/META_CONEXAO.md` §9,
`iniciar/session.json` (`meta_n5_aguarda_aprovacao_2027_01_01`),
`iniciar/ATRIBUICOES.md`, esta transcrição, `txt.txt`, Telegram.

## §5 — nº 8 (Jellyfin) também vai para o fim da fila (Freebuff/Buffy, 15h55)

**Pedido:** dono: *"neumero 8 tambem depende do termino da migração, vai
para o fim"*.

### Medido

- Migração Temp→Mídia (`--dry-run --fase reencode`): **1312 feitos /
  83 pendentes** (82 reencode = 20 G + 1 remux).
- Unidade `od-migracao-temp` **active** desde 31/12 03h45 (PID 1490281),
  ritmo do dono ~1 arquivo a cada 30 min (último reencode às 15:17) →
  **~2 dias** para terminar.

### Decisão do dono (ordem explícita)

**Nº 8 vai para o FIM da fila** — depende do término da migração.
Registrado em `docs/PENDENCIAS.md` (linha movida para depois do nº 5 +
nota na ordem de execução + medição na linha) e
`docs/ANALISE_SISTEMA_TODO.md` §9 (Jellyfin, nota [~] 01/01).

**Fila agora:** n18 Kaggle → n19 Versão 14 → n20 Estação → n21 Velocidade
→ n5 Meta/WhatsApp (aguarda aprovação da Meta) → **n8 Jellyfin (depende
da migração)**.

**Registro:** `docs/PENDENCIAS.md` (nº 8 movido), `docs/ANALISE_SISTEMA_TODO.md`
§9, `iniciar/session.json` (`n8_fim_da_fila_2027_01_01`),
`iniciar/ATRIBUICOES.md`, esta transcrição, `txt.txt`, Telegram.

## §6 — Retomada "leia iniciar": estado verde, sem pedido novo (Freebuff/Buffy, 17h40)

**Pedido:** o dono escreveu *"leia iniciar"* (regra 3). Sem pedido de mudança —
só leitura, medição e registro.

**Brief multi-IA lido** (`python3 tools/brief_multi_ia.py`): versão **1.49.35**,
HEAD == `origin/master` == **`f742bfa`**, árvore limpa, checkpoint vigente
`n8_fim_da_fila_2027_01_01`.

**Estado medido (01/01/2027, 17h40):**

- `od-core`, `od-llm`, `od-azura-proxy` e `od-vigia-do-pi` **active**;
  `GET /health` (porta 8000, `X-API-Key`) → **200**.
- Containers: `od-jellyfin` **Up 5 days (healthy)**, `od-ntfy`, `od-kiwix`,
  `azuracast`, `od-backup-externo`, `od-otel-collector`, `od-grafana`,
  `od-tempo`, `od-prometheus`, `od-promtail`, `od-loki`, `od-filebrowser`,
  `od-calibre-web`, `od-vaultwarden`, `od-homebox` no ar.
- Discos: principal **64%** (82G livres), **Mídia 90%** (89G livres),
  **Arquivos 47%** (468G livres).
- `/home/alex/analise` **vazia** (regra 22).
- `docs/PENDENCIAS.md`: **6 abertas** — nº 5 (Meta, fim da fila), nº 8
  (Jellyfin, fim da fila), nº 18 Kaggle, nº 19 Versão 14, nº 20 Estação
  meteorológica, nº 21 Velocidade da internet.
- `txt.txt` (1511 bytes): notas de 14h35 e 15h55 de 01/01 (nº 5 e nº 8 no
  fim da fila) — **sem pedido novo do dono**.

**Migração Temp→Mídia (nº 8):** `od-migracao-temp` **active** (PID 1490281,
desde 31/12 03h45). `--dry-run --fase reencode` (17h36): **1316 feitos /
79 pendentes** (era 83 às 15h55) → ritmo ~1 arquivo/30 min, **~1,5–2 dias**.

**Fila:** n18 Kaggle → n19 Versão 14 → n20 Estação → n21 Velocidade → n5
Meta/WhatsApp (aguarda aprovação da empresa na Meta, ~2 dias) → n8 Jellyfin
(migração). Toda a fila espera algo do dono ou do tempo — **próximo ataque
só com ordem do dono**.

**Nada alterado** em código, sem bump, sem restart. Só leitura, medição e
registro: `iniciar/session.json` (`retomada_2027_01_01_17h40`),
`iniciar/ATRIBUICOES.md`, esta transcrição, `txt.txt`.

## §7 — Dúvida do dono: "20 e 21 depende do que?" (Freebuff/Buffy, 17h45)

**Respondido (lido `docs/PENDENCIAS.md` e TODO §9):** os dois dependem apenas
de **decisão/ordem do dono** — não dependem da Meta nem da migração.

- **Nº 20 — Estação meteorológica:** está desativada por ordem dele (20/12);
  o schema antigo `estacao` (14.497 linhas) foi retirado para backup. Recriar
  do zero com os campos certos (id, data/hora com fuso, sensor, temperatura
  °C, umidade %). Nada a migrar.
- **Nº 21 — Velocidade da internet:** o sistema não mede isso hoje (só
  inventário da LAN e latência de serviços locais). É uma possibilidade
  futura (ex.: `speedtest` por timer gravando download/upload/ping/perda).
  Não começar sem ordem do dono.

**Nada executado** além de leitura e resposta. Registro: `iniciar/session.json`
(`consulta_dependencia_n20_n21_2027_01_01`), esta transcrição.

## §8 — nº 20 INICIADO: estação meteorológica com os dados do Home Assistant no banco do sistema (Freebuff/Buffy, 18h20)

**Pedido:** dono: *"estação meteorologica vai depender dos sensores. voce pode
iniciar criando com os dados da internet e no futuro vamos adicionado os
sensores esp. tudo guardado no banco de dados do sistema"*. No meio do
trabalho ele corrigiu a fonte: *"temos o Home Assistant no sistema, porque
pede informação de outra fonte"* — e perguntou se dá para controlar o HA e
instalar ferramentas nele.

**Medido antes de mexer:** a estação antiga (`estacao.dados`, 14.497 linhas,
Arduino Uno) foi retirada para backup em 20/12; o banco do sistema é o
PostgreSQL do `OD_DB_URL` (`public` com 13 tabelas); o HA está no ar (container
`homeassistant`, 2026.7.2, Casa -21.869759/-51.851196, 50 entidades,
`weather.forecast_casa` = 31.6 °C, 69 % UR, 9.0 km/h, 1012.5 hPa,
`partlycloudy`), credenciais do sistema em `config/iot_credentials.json`.

**Feito:**

- **Tabela `public.estacao_leituras`** no PostgreSQL do sistema: `id`
  identity PK, `ts` timestamptz NOT NULL (UTC), `sensor` (entity_id do HA;
  id do ESP no futuro), `origem` CHECK `internet`/`esp`, `temperatura_c`,
  `umidade_pct`, `vento_kmh`, `chuva_mm`, `pressao_hpa`, `codigo_tempo`,
  `condicao`, `fonte`, `criado_em` DEFAULT `now()`; **UNIQUE (sensor, ts)** e
  índice `estacao_leituras_ts_idx` em `ts`. Nada migrado.
- **`tools/estacao_coletar.py` (novo):** lê `GET /api/states` do HA
  (credenciais: ambiente `HA_URL`/`HA_TOKEN` → `config/iot_credentials.json`),
  pega `weather.forecast_casa` (ou a primeira `weather.*`; `--entidade`
  troca), converte unidades quando o HA usa outra (°F/K→°C, m/s/mph/nós→km/h,
  Pa/inHg/psi/mmHg→hPa), grava com `ON CONFLICT (sensor, ts) DO NOTHING` e
  sai com código 1 + motivo se HA/banco falharem. `--db` roda em SQLite
  (sandbox), `--json` é a saída do timer. **ESP no futuro:**
  `registrar_leitura_esp(db, sensor, ...)` grava na mesma tabela com
  `origem='esp'`.
- **Timer:** `systemd/od-estacao-coletar.service` (oneshot, `--json`) +
  `systemd/od-estacao-coletar.timer` (5 min após o boot e **a cada hora**, sem
  `Requires=`), instalados em `~/.config/systemd/user/` e **enabled/active**.
- **Docs:** `docs/ESTACAO_METEOROLOGICA.md` (novo), `docs/PENDENCIAS.md`
  nº 20 (em andamento), `docs/ANALISE_SISTEMA_TODO.md` §9, `docs/CHANGELOG.md`
  149ª parte (sem bump).

**Provas:** `pytest tests/test_estacao_meteorologica.py` = **22 passed**
(cliente do HA falso, unidades, DDL PG, SQLite real, dedupe, CHECK, ESP, CLI,
units); **gate completo** = **6703 passed / 17 skipped / 0 failed (309 s)**;
sandbox SQLite gravou 31.6 °C / 69 % / 9.0 km/h / 1012.5 hPa / Parcialmente
nublado e a 2ª execução não duplicou; **vivo no Postgres:** `psql` confere
colunas, CHECK, UNIQUE e índice; 2 linhas (18:09:59 e 18:10:14 -03), a 2ª
gravada pelo próprio unit (`{"ok": true, ...}` no journal); timer `NEXT` em 1 h.

**Resposta sobre o HA:** dá para **controlar** (REST/WS com o token de longa
duração; as actions `iot_*` já usam) e **instalar ferramentas** (o container
roda como root e tem `pip`; o que persiste em upgrade de imagem é o que vive
em `/config`: HACS/`custom_components`/configuração).

**Falta:** fase ESP (sensores do dono) e, se ele quiser, card/página lendo
`estacao_leituras`.

## §9 — Card do tempo → /estacao, gráficos da estação, coleta 10 min só gravando mudanças (Freebuff/Buffy, 18h58)

**Pedido:** dono: *"tanto no painel quanto no admin tem um card de tempo. use
ele para direcionar a uma página que mostra os dados e gráficos da estaçao
meteorologica. registre apenas mudanças no banco, diminua o tempo de coleta
para 10 minutos, mas só grava se for diferente"*.

**Feito:**
- **Card do tempo vira link:** nos dois heróis (`/dashboard` e `/admin`) o
  bloco `.od-vivo` do Tempo é `<a class="od-vivo od-vivo-link"
  href="/estacao">`; CSS `.od-vivo-link` no formato Órion injetado; o login
  do `/chat` aceita `?next=/estacao` e devolve para a página.
- **Página `site_admin/estacao.html` (nova):** gate de sessão no handler
  (anônimo → 302 `/chat?next=/estacao`); cards da leitura atual
  (temperatura, umidade, vento, pressão, chuva, condição), **4 gráficos SVG
  sem biblioteca externa** (temperatura, umidade, pressão, vento), tabela
  das últimas 30 leituras, atualização a cada 60 s, menu do painel via
  `/site/admin.js`.
- **API `GET /api/estacao/dados?limite=2000`** (sessão; 401 sem login):
  `{ok, atual, pontos, total, intervalo_min}` lendo `estacao_leituras` por
  `listar_leituras()`; banco repassado em `APIConfig.database` pelo launcher
  (fallback `_db` do `UserStore`); sem banco → 503. Rotas em
  `PAGE_PATHS`/`AUTH_EXEMPT_PATHS`.
- **Dedupe por mudança:** `tools/estacao_coletar.py` ganhou
  `ultima_leitura()`, `leitura_mudou()` (temperatura, umidade, vento, chuva,
  pressão, código, condição) e `listar_leituras()`; `coletar()` e
  `registrar_leitura_esp()` não gravam quando a leitura é igual à última do
  sensor (`inserida: false`, `motivo: "sem_mudanca"`).
- **Timer:** `od-estacao-coletar.timer` de `OnUnitActiveSec=1h` para
  **`10min`**, copiado para `~/.config/systemd/user/`, `daemon-reload` +
  `restart`; `enabled/active`.
- **Docs:** `docs/ESTACAO_METEOROLOGICA.md` (§3/§4/§4.1/§6),
  `docs/PENDENCIAS.md` nº 20, `docs/ANALISE_SISTEMA_TODO.md` §9,
  `docs/CHANGELOG.md` 150ª parte (sem bump).

**Provas:**
- `pytest tests/test_estacao_meteorologica.py` = **24 passed** (dedupe por
  mudança, ESP não duplica, `listar_leituras` ordem/limite, timer 10 min).
- `tests/test_api.py -k "EstacaoMeteorologicaAPI or mirror_legacy or
  card_tempo"` = **4 passed** (card com `href="/estacao"` nos 2 heróis;
  página e API gated; 2 leituras lidas do SQLite).
- `node --check` do JS da página = OK; **gate completo** `pytest -q` =
  **6707 passed / 17 skipped / 0 failed (282 s)**.
- **Ao vivo no Postgres:** coleta manual gravou a 3ª linha (31.4 °C / 71 % /
  9.0 km/h / 1012.3 hPa / Parcialmente nublado); a execução seguinte devolveu
  `inserida: false, motivo: "sem_mudanca"` (total 3); o próprio unit rodou e
  também registrou `sem_mudanca` no journal. Timer `NEXT` = 18:59:13 -03
  (10 min), `enabled/active`.
- **Restart do od-core (regra 7.3):** PID 3466365 → 3819903, `NRestarts=0`,
  `active`, journal **0 erros**, `/health` 200, `/estacao` anônimo 302
  `/chat?next=/estacao`, `/api/estacao/dados` anônimo 401, card
  `href="/estacao"` presente em `/dashboard` e `/admin`.

**Falta:** fase ESP (hardware do dono). Sem bump.

## §10 — Lista de compras no banco do sistema (`/compras`) com conferência no Homebox (Freebuff/Buffy, 19h52)

**Pedido:** dono: *"temos alguma lista de compras? quero colocar produtos lá e
poder checar para as proximas compras, voce também pode me auxiliar avisando
do que preciso e do que ja tenho. o que tenho esta no homebox mas o que
preciso comprar ainda não tenho onde ver"*; logo depois: *"use o banco de
dados se for a melhor solução"*.

**Medido antes:** existia só `docs/COMPRAS.md` (lista canônica de peças do
projeto, regra 31, em markdown e estática). O Homebox está no ar com **29
itens** (o que o dono tem). Não havia lista de produtos editável.

**Feito:**
- **Tabela `public.lista_compras`** no PostgreSQL do sistema: `id` identity,
  `nome`, `quantidade` (> 0), `categoria`, `nota`, `comprado` (0/1),
  `criado_em`, `comprado_em`; índice `lista_compras_comprado_idx`. DDL
  idempotente em `tools/lista_compras.py` (mesmo padrão da estação).
- **`tools/lista_compras.py` (novo):** `adicionar_item` (nome pendente igual
  soma quantidade), `listar_itens` (pendentes primeiro), `marcar_item`
  (comprado/desmarcar), `remover_item`, `limpar_comprados` e
  **`conferir_homebox`** — cruza os pendentes com os 100 primeiros itens do
  inventário (`HomeboxClient.publico`) e separa **já tem no Homebox** ×
  **falta**; Homebox fora do ar não derruba a lista (`ok: false` + motivo,
  sem correspondência inventada). CLI com `listar/conferir/adicionar/marcar/
  desmarcar/remover/limpar`, `--db` (SQLite sandbox) e `--json`.
- **Página `site_admin/compras.html` (nova):** gate admin no handler
  (`_legado_admin_gate("/compras")`: anônimo → 302 `/chat?next=/compras`,
  conta comum → `/site`); formulário de adicionar, seção **Para comprar**
  (checkbox marca comprado; badge "Já tem no Homebox: nome (local)" ou "não
  está no Homebox") e **Comprados** (desmarcar, remover, limpar). Item
  **Compras** (🛒, verde) no menu do painel (`site/admin.js`, ordem A-Z) e
  ícone em `site/od-nav.js`; `/compras` nos dois allowlists de `?next`.
- **API (gate admin: cookie de sessão, Bearer ou `X-API-Key`):**
  `GET /api/compras?homebox=1`, `POST /api/compras`,
  `POST /api/compras/marcar`, `POST /api/compras/remover`,
  `POST /api/compras/limpar`; sem banco → 503.
- **Docs:** `docs/COMPRAS.md` (seção "Lista de compras no sistema"), este
  registro e CHANGELOG 151ª parte (sem bump).

**Provas:**
- `pytest tests/test_lista_compras.py` = **17 passed** (tabela, adicionar/
  somar, marcar/desmarcar, remover/limpar, Homebox fake, Homebox fora, CLI,
  API anônimo 401 / comum 403 / dono fluxo completo / X-API-Key admin).
- `tests/test_api.py` atualizado (ROUTES 179, menu/ícone/allowlist).
  **Gate completo:** 6722 passed / 17 skipped / **2 failed** — as 2 falhas
  eram a página nova (`var(--text)` inexistente e `style=` inline);
  corrigidas, `TestTemaFixoEscuro` + `test_lista_compras.py` = **31 passed**.
- `node --check` do JS da página = OK; `py_compile` de `server.py` e
  `tools/lista_compras.py` = OK.
- **Postgres real:** tabela `lista_compras` criada pelo próprio CLI (8
  colunas, índice `lista_compras_comprado_idx`, total 0).
- **Homebox ao vivo (só leitura):** 29 itens; casamento `Arroz` ↔
  `Arroz tipo 1` = True; `Cabo HDMI` não casou.
- **Deploy:** commit/push + restart do `od-core` e prova viva logo depois
  (registrados na continuação).

**Deploy:** commit `2c184e1` publicado (`HEAD == origin/master`). Restart do `od-core` (regra 7.3): PID 3819903 → 3879634, `NRestarts=0`, `active`, journal **0 erros** (60 s), `/health` **200**. Ao vivo: `/compras` anônimo **302** `/chat?next=/compras`; `/api/compras` anônimo **401**; `/api/compras?homebox=1` com `X-API-Key` **200** (`ok: true`, `total: 0`, `homebox.ok: true`); `/site/admin.js` tem `/compras`; `/site/od-nav.js` tem o ícone. A página **não foi aberta em navegador** (Chrome ausente) — revisão visual fica com o dono. Telegram enviado. Sem bump.

## §11 — `docs/COMPRAS.md` migrado para `/compras` e arquivo para backup (Freebuff/Buffy, 23h05)

- **Ordem do dono:** *"a lista compras.md, o conteudo vai para lista compras e
  depois esse arquivo vai para backup"*.
- **Feito:** os 7 itens ativos de `docs/COMPRAS.md` (nº 1, 2, 4, 6, 7, 8, 9)
  entraram na tabela `public.lista_compras` do PostgreSQL do sistema (ids 1–7),
  com categoria e nota (estado, motivo, ponteiro). Os fechados nº 3 (mídia
  off-site) e nº 5 (nobreak) **não entraram** — não se compra.
- **Backup:** `docs/COMPRAS.md` saiu do git (`git rm`) e a cópia integral está
  em `backups/COMPRAS_2027-01-01.md` — 6076 bytes, sha256 `1ddd638d…`
  idêntico ao original.
- **Ponteiros:** `docs/ANALISE_SISTEMA_TODO.md`, `docs/PENDENCIAS.md`,
  `docs/CONTINUIDADE.md`, `docs/SEGUNDO_NO.md`, `docs/README_VERSAO.md`
  apontam agora para `/compras`; regra 31 em `iniciar/RULES.md` atualizada;
  docstring de `tools/lista_compras.py` atualizada.
- **Provas:** sandbox SQLite com 7 itens; produção 0 → 7 itens; `conferir` ao
  vivo: 7 pendentes, 0 no Homebox, Homebox ok (29 itens); backup sha256 igual
  ao original. Sem bump; sem restart (dado + docs).

## §12 — Planejamento de construção da estação meteorológica + faltas na lista (Freebuff/Buffy, 23h40)

- **Ordem do dono:** *"verifique o que é necessário para criar os medidores da
  estação meteorologica. O que ja tenho deve estar no homebox e que falta
  inclua na lista de compras. crie uma documentação de planejamento de
  construção da estação. se conseguir criar mapas mentais e guias de montagem
  fica muito melhor"* e *"tire os documentos de docs e coloque em planos
  dentro de conhecimento. docs é apenas para documentação do sistema"*.
- **Homebox (lido ao vivo, 29 itens):** já tem NodeMCU ESP8266, ESP-01S com
  DHT22, placa microcontroladora, Raspberry Pi 3 B, Bambu Lab A1, bateria
  LiFePO4, controlador PWM 30A, nobreak, motor DC, espuma/fita/selante/lixa,
  AP e roteador. HA (50 entidades): só `weather.forecast_casa` (internet),
  nenhum sensor físico de tempo.
- **Lista `/compras`:** ids 8–16, categoria `estação meteorológica`: BME280,
  kit jumpers/protoboard/resistores 10k, filamento PETG branco, caixa IP65,
  fonte USB 5 V 2 A, DHT22 avulso (opcional), anemômetro+catavento,
  pluviômetro basculante, BH1750 (opcional). 7 → 16 itens (sandbox antes).
- **Plano:** `conhecimento/planos/ESTACAO_METEOROLOGICA_CONSTRUCAO.md` —
  inventário Homebox × faltas, orçamento (Fase 1 R$ 245–420; Fase 2
  R$ 250–640), mapa mental (árvore + Mermaid), fluxograma, pinos do NodeMCU,
  guia de montagem A–H, fases, riscos e decisões pendentes.
  `conhecimento/planos/README.md` registra a regra; `iniciar/RULES.md` regra
  34 (docs = documentação do sistema; planejamento em conhecimento/planos).
- **Não movidos:** planejamentos antigos de `docs/` (TODO, PENDENCIAS,
  ROADMAPs...) — referências em código medidas (21 e 75 arquivos py/js/json);
  aguarda confirmação do dono para migrar tudo com atualização de referências.
- **Sem bump; sem restart (dado + docs).**

## §13 — Definição de `planos` e consolidação do plano do sistema offgrid de energia (Freebuff/Buffy, 23h55)

- **Pedido do dono:** *"planos é onde discutimos um projeto e decidimos se
  será feito ou não. é uma conversa paralela fora do desenvolvimento de OD
  que vai auxiliá-lo no futuro. Não sei se já esta pelo sistema de
  documentação mas o outro planejamento é um sistema offgrid de energia para
  o servidor, por isso voce viu a bateria e cabos e outras peças"*.
- **Verificado:** o plano do sistema offgrid (**Fase Nicky**) **não tinha
  documento** — vivia em 3 lugares: fichas do Homebox (notas com as regras de
  ouro), itens 4–7 da lista `/compras` (categoria `energia`) e o histórico
  (TODO §Inventário / nº 3 fechado em 24/12).
- **Feito:** criado `conhecimento/planos/ENERGIA_OFFGRID_SERVIDOR.md` com o
  que o dono já tem (bateria LiFePO4 Felicity FLA12100, controlador PWM
  30 A 12/24 V, nobreak Intelbras Attiv 1500 VA, servidor + roteador + AP no
  nobreak), o que falta (`/compras` ids 4–7: cabos 16 mm/fusível/terminais,
  inversor 12 V→127 V 600 W, painel solar 100 W DIY, materiais da casa 24 V;
  datas planejadas em 21/11 — confirmar), as regras de ouro das notas
  (bateria nunca em série; PWM em LiFePO4 14,4/13,6/11,2 V; bateria primeiro
  e painel depois; inversor direto na bateria), mapa mental (árvore +
  Mermaid), fluxo de energia, fases, riscos e decisões pendentes.
- **`conhecimento/planos/README.md`:** registra a definição do dono (planos é
  onde se discute o projeto e se decide se será feito — conversa paralela ao
  desenvolvimento do OD) e lista os dois planos.
- **`iniciar/RULES.md` regra 34:** incorporada a definição do dono.
- **`docs/ANALISE_SISTEMA_TODO.md`:** item do Inventário aponta para o plano
  consolidado.
- **Registros:** `docs/CHANGELOG.md` (154ª parte, sem bump),
  `iniciar/session.json` (`energia_offgrid_plano_2027_01_01`),
  `iniciar/ATRIBUICOES.md`, `txt.txt`, Telegram. Sem bump; sem restart (só
  docs). Nada comprado; Homebox intocado.
