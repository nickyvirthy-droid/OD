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
