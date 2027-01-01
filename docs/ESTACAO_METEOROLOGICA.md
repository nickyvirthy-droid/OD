# OMEGA DRAKON — ESTAÇÃO METEOROLÓGICA (nº 20)

> **Status:** Documento vivo — em construção (01/01/2027)
> **Assinatura:** `OD // CORE`

## 1. O que é

A estação meteorológica da casa. Começou **do zero** com os dados da
internet que o **Home Assistant já recebe** (entidade `weather.forecast_casa`)
e guarda cada leitura no **banco de dados do sistema** (PostgreSQL do
`OD_DB_URL`). No futuro os **sensores ESP** entram pela mesma tabela.

**Ordem do dono (01/01/2027):**

- *"estação meteorologica vai depender dos sensores. voce pode iniciar
  criando com os dados da internet e no futuro vamos adicionado os sensores
  esp. tudo guardado no banco de dados do sistema"*
- *"temos o Home Assistant no sistema, porque pede informação de outra
  fonte"* — a fonte é o **HA**, não uma API externa nova.

**Histórico:** o schema antigo `estacao.dados` (14.497 linhas, sensor
Arduino Uno, 22/11/2023 a 18/03/2024) foi retirado para backup em
20/12/2026 por ordem do dono (`docs/BANCOS_RASP_TABELAS.md` §13). Nada foi
migrado: a estação nova começa vazia e com os campos certos.

## 2. Tabela `estacao_leituras` (schema `public`)

| Coluna | Tipo | O que é |
|---|---|---|
| `id` | `bigint` identity | chave primária |
| `ts` | `timestamptz` NOT NULL | instante da coleta (gravado em UTC) |
| `sensor` | `text` NOT NULL | `weather.forecast_casa` (HA) ou id do sensor ESP no futuro |
| `origem` | `text` NOT NULL | `internet` (previsão recebida pelo HA) ou `esp` (sensor físico) |
| `temperatura_c` | `real` | temperatura em °C |
| `umidade_pct` | `real` | umidade relativa em % |
| `vento_kmh` | `real` | vento em km/h |
| `chuva_mm` | `real` | chuva em mm (vazio por enquanto: o `weather.*` do HA não traz o valor atual) |
| `pressao_hpa` | `real` | pressão em hPa |
| `codigo_tempo` | `smallint` | código WMO (vazio na fonte HA) |
| `condicao` | `text` | texto em pt-BR (`Parcialmente nublado`, `Chuva`, …) |
| `fonte` | `text` | `home-assistant` |
| `criado_em` | `timestamptz` DEFAULT `now()` | quando a linha entrou |

- **Chave:** `PRIMARY KEY (id)`.
- **Único:** `UNIQUE (sensor, ts)` — repetir a mesma leitura não duplica.
- **Índice:** `estacao_leituras_ts_idx` em `ts`.
- **Domínio:** `CHECK (origem IN ('internet', 'esp'))`.

Sem colunas em Fahrenheit (derivável de °C) e sem o índice térmico antigo.

## 3. Como a leitura é feita

`tools/estacao_coletar.py` → `buscar_ha()`:

1. Lê `GET /api/states` do Home Assistant com as **credenciais do sistema**
   (`HA_URL`/`HA_TOKEN` do ambiente ou `config/iot_credentials.json` — o
   ambiente tem precedência).
2. Usa a entidade `weather.forecast_casa` (ou a primeira `weather.*` se a
   padrão não existir; `--entidade` troca).
3. Lê os atributos: `temperature`, `humidity`, `wind_speed`, `pressure` e o
   estado (`partlycloudy` → pt-BR).
4. **Converte unidades** quando o HA usa outra: °F/K → °C, m/s/mph/nós →
   km/h, Pa/inHg/psi/mmHg → hPa.
5. **Só grava quando muda:** compara a leitura nova com a última do mesmo
   sensor (`ultima_leitura` + `leitura_mudou` em `tools/estacao_coletar.py`).
   Temperatura, umidade, vento, chuva, pressão, código e condição iguais →
   **não grava linha nova** (`inserida: false`, `motivo: "sem_mudanca"`).
   Vale também para `registrar_leitura_esp` (ordem do dono, 01/01/2027:
   *"registre apenas mudanças no banco ... mas só grava se for diferente"*).
6. Grava uma linha em `estacao_leituras` com `origem='internet'`.

Falha do HA ou do banco: código de saída **1** e motivo no journal — nunca
inventa leitura.

## 4. Agendamento

- `systemd/od-estacao-coletar.service` (oneshot, `--json`) +
  `systemd/od-estacao-coletar.timer` (5 min após o boot e **a cada 10
  minutos**, sem `Requires=` — ordem do dono, 01/01/2027).
- Instaladas em `~/.config/systemd/user/` e ativas desde 01/01/2027;
  alteradas para 10 min em 01/01/2027 (`daemon-reload` + `restart` do timer).

```bash
# rodar à mão
.venv/bin/python tools/estacao_coletar.py
# sandbox SQLite (sem tocar no Postgres)
.venv/bin/python tools/estacao_coletar.py --db /tmp/estacao.db
# ver o journal do timer
journalctl --user -u od-estacao-coletar.service -n 20 --no-pager
# conferir no banco
psql "$OD_DB_URL" -c "select * from estacao_leituras order by id desc limit 5"
```

## 4.1 Página e gráficos (`/estacao`)

- O **card do tempo** dos dois heróis (`/dashboard` e `/admin`) virou link
  para `/estacao` (`class="od-vivo od-vivo-link" href="/estacao"`).
- A página `site_admin/estacao.html` (gate de sessão no handler — anônimo →
  `/chat?next=/estacao`) mostra a leitura atual em cards, quatro gráficos
  SVG sem biblioteca externa (temperatura, umidade, pressão, vento), a
  tabela das últimas 30 leituras e atualiza a cada 60 s.
- `GET /api/estacao/dados?limite=2000` (sessão; 401 sem login) devolve
  `{ok, atual, pontos, total, intervalo_min}` lendo `estacao_leituras` pelo
  banco do servidor (`APIConfig.database`, repassado pelo launcher) via
  `listar_leituras()`.

## 5. Futuro: sensores ESP

Os sensores ESP entram pela **mesma tabela** (`origem='esp'`, `sensor` =
identificador do aparelho, ex.: `esp32-01`). A porta de entrada já existe:

```python
from storage.database import Database
from tools.estacao_coletar import registrar_leitura_esp

db = Database(dsn="<OD_DB_URL>")
registrar_leitura_esp(db, "esp32-01", temperatura_c=24.5, umidade_pct=55.0)
```

Caminhos possíveis quando o dono decidir (não iniciados sem ordem):

- **ESPHome** como integração do Home Assistant: o coletor passa a ler os
  sensores como faz hoje com o `weather.*`;
- **MQTT** direto (o `integrations/mqtt/` já existe no sistema);
- **HTTP** para uma rota do od-core.

**Planejamento de construção (sensores, peças, mapa mental e guia de
montagem):** `conhecimento/planos/ESTACAO_METEOROLOGICA_CONSTRUCAO.md` —
planejamento mora em `conhecimento/planos/` (ordem do dono, 01/01/2027);
`docs/` é só documentação do sistema. O que falta comprar está na lista
`/compras`, categoria `estação meteorológica` (itens #8–#16).

## 6. Estado (01/01/2027)

- Tabela criada no Postgres do sistema (`public.estacao_leituras`), colunas,
  `UNIQUE (sensor, ts)`, `CHECK` e índice conferidos com `psql`.
- Primeira coleta ao vivo pelo HA: **31.6 °C, 69 % UR, vento 9.0 km/h,
  1012.5 hPa, Parcialmente nublado** (`weather.forecast_casa`).
- **Dedupe por mudança ativo** (provado ao vivo: 2ª coleta igual devolveu
  `inserida: false`, `motivo: "sem_mudanca"`, sem linha nova; nova leitura
  31.4 °C / 71 % entrou como linha 3).
- Timer `od-estacao-coletar.timer` **enabled/active**, agora de **10 em 10
  minutos** (`NEXT` conferido).
- Página `/estacao` + API `/api/estacao/dados` entregues (card do tempo do
  painel e do admin leva para lá).
- **Falta:** sensores ESP (hardware do dono) — planejamento em
  `conhecimento/planos/ESTACAO_METEOROLOGICA_CONSTRUCAO.md` e itens que
  faltam na lista `/compras` (#8–#16).
