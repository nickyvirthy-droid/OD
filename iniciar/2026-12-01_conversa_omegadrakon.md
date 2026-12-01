# OmegaDrakon — conversa de 01/12/2026

**Autor desta sessão:** Freebuff (Buffy)
**Pedido do dono:** `continue` — retomar o trabalho que estava na árvore
(regra 24b) e seguir a sequência combinada.

---

## §1. Retomada: a stack de observabilidade estava pela metade (17:0x)

**Estado encontrado (medido, não presumido):**

- `HEAD` = `38f562a` ("Anota 2 itens no TODO…", 30/11 18:47), árvore **suja**
  com 5 arquivos modificados e 6 novos da stack — **sem commit, sem
  CHANGELOG, sem registro em `iniciar/`, sem autor identificado**.
- 6 containers de pé desde 30/11 20:30 (`grafana`, `otel-collector`,
  `promtail`, `prometheus`, `loki`, `tempo`).
- `tests/test_observabilidade.py` (21 testes) já existia e passava — a guarda
  estática estava verde, mas o **comportamento ao vivo** não.

**Dois defeitos vivos achados na primeira leitura:**

1. Prometheus com o target `od-core` **`down`**: `lastError` =
   `"/etc/prometheus/od_api_key: is a directory"` — o Docker criou a pasta
   quando o arquivo não existia no bind mount.
2. Grafana com **1.142 linhas** de
   `could not find Bot Token in settings`: o contact point provisionava mas o
   Alertmanager recusava aplicar, então **nenhum alerta chegava ao Telegram**.

---

## §2. Oito defeitos corrigidos, cada um com a causa medida (regra 25)

| # | Defeito medido | Causa | Correção |
|---|---|---|---|
| 1 | scrape `od-core` `down` | `od_api_key` era **diretório** | arquivo `644` com a `OD_API_KEY` (51 B) + container recriado |
| 2 | Telegram nunca recebia | chaves `botToken`/`chatId` (o Alertmanager lê `bottoken`/`chatid`) | YAML corrigido (doc de file-provisioning do Grafana 11) |
| 3 | Grafana não alcançava o Prometheus | **firewall bloqueia container→host em qualquer porta** (testado de container limpo: `host.docker.internal`, gateway e portas publicadas = timeout) | Grafana e collector em `network_mode: host`; datasources `127.0.0.1`; OTLP do Tempo em `127.0.0.1:14318` |
| 4 | alertas de memória/disco sem dado | o collector só tinha receiver `otlp` | `hostmetrics` com `root_path: /hostfs` + `/proc`, `/sys`, `/` em `:ro` |
| 5 | regras com métrica inexistente | `od_api_errors_total`; `system_memory_usage`; label `fstype` | `od_errors_total`; `system_*_bytes`; label `type`; disco com `topk(1, …)` |
| 6 | `invalid format of evaluation results` | `threshold` sem `type: query`/`query` e sem reduce | estrutura canônica **A (query) → B (reduce last) → C (threshold)**, condição C |
| 7 | 6 alertas falsos por `group_interval` | `execErrState: Alerting` transformava falha de consulta em incidente | `execErrState: Error` (aparece no painel, não notifica) |
| 8 | p95 “4,75 s” com requisições <10 ms | histograma grava **segundos**, buckets padrão do SDK em **milissegundos** | `BUCKET_BOUNDARIES_S` em `core/telemetry.py` → p95 real **23 ms** |

**Telemetria:** a linha `OD_OTEL_ENDPOINT` do `.env` tinha comentário inline
(o systemd mantém o `# …` no valor) e o `/health` dizia
`destino=sem exportador`. Linha limpa para `http://127.0.0.1:4318` e
`OD_OTEL_SAMPLE_RATIO=1.0`.

---

## §3. Provas ao vivo (01/12)

- Gate completo: **6144 passed / 16 skipped / 0 failed** (283 s).
- Restart verde (regra 7.3): MainPID **3952580**, `NRestarts=0`,
  `/health` **up · 35 checks · transitorios=[]**, journal `-p err` **0**.
- Prometheus: `od-core up` e `prometheus up`; `od_*` +
  `od_http_request_seconds_bucket` + `system_*` presentes;
  `p95 = 0.0232 s`.
- Grafana: datasource **“Successfully queried the Prometheus API”**;
  **6/6 regras `health=ok` e `inactive`**; dashboard `od-visao-geral`
  provisionado; contact point aplicado sem erro.
- Tempo: traces reais (`rootServiceName=omega-drakon`, `http.request`).
- Loki: séries `{job="od", unit="od-core.service"}`.

**Limites registrados:** o Grafana deixou de responder em `127.0.0.1:3000`
(host net escuta só `192.168.0.205:3000`); fora da LAN continua inacessível.
A entrega Grafana→Telegram foi validada pelo Alertmanager **aceitar** o contact
point, não por um alerta real disparado (as 6 regras estão saudavelmente
inativas, então não havia o que disparar).

---

## §4. Arquivos

**Criados:** `docker/grafana-alerting-contact-points.yaml`,
`docker/grafana-alerting-rules.yaml`, `docker/grafana-dashboards.yaml`,
`docker/grafana-dashboards/od.json`, `docker/promtail.yaml`,
`tests/test_observabilidade.py` (23), esta transcrição.

**Modificados:** `core/telemetry.py`, `integrations/api/server.py`,
`docker/tools-compose.yaml`, `docker/otel-collector-config.yaml`,
`docker/prometheus.yml`, `docker/loki.yaml`, `docker/grafana-datasources.yaml`,
`tests/test_api.py`, `tests/test_telemetry.py`, `docs/CHANGELOG.md`,
`docs/ANALISE_SISTEMA_TODO.md` (abertos 14 → 12), `iniciar/ATRIBUICOES.md`,
`iniciar/session.json`, `txt.txt`, Telegram. `.env` (não rastreado) e
`/home/alex/omegadrakon-tools/prometheus/od_api_key` (fora do repo).

**Versão:** sem bump — `1.47.0+2085`.
