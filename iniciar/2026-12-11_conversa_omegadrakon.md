# Conversa Omega Drakon — 11/12/2026

> Sessão de retomada por checkpoint (regra 3).
> Autor: **OpenCode (MiMo)** — MiMo-V2.6-Flash Free.

## 1. Retomada — estado medido (01:02)

Pedido do dono: **"leia iniciar"** — `iniciar/session.json` + `iniciar/`
recentes lidos antes de assumir contexto (regra 3).

- `HEAD == origin/master == 1015d00`, árvore limpa (`git status` vazio);
- boot **11 h** desde 10/12 13:52 (desligamento para troca do cabo da HD de
  mídias; `reboot-required` zerado);
- `od-core` **active**, `/health` **up com todos os checks up** — nenhum
  `degraded` (nem `os_updater`, que saiu de `degraded` no boot);
- `od-llm` active; **migração de Filmes** ativa (transiente, MainPID 11090,
  desde 10/12 13:56, 11 h);
- **19 containers** `Up 11 hours` (incl. `od-homebox`, `od-stirling-pdf`
  healthy, `od-ntfy`);
- `txt.txt` (4070 B, 10/12 14:57) = colagem do dono com a tela de
  **configurações do app OmegaDrakon no Facebook** (Passo 4 da Meta).
  **Sem pedido novo** dele depois do fim de turno de 10/12.

## 2. Onde paramos (10/12, §13)

- Turno fechado: pendência **nº 4 validada E2E** no celular, limpeza da
  `analise/` (6 pendências fechadas), HD Backups identificada e inventariada
  (68.136 arquivos / 452 GB), raiz do repo limpa.
- **6 pendências abertas** (`docs/PENDENCIAS.md`, regra 32): nº 3, 6, 7, 8 em
  ordem de antiguidade; **nº 1 (vigia) e nº 5 (Meta/WhatsApp) no fim da fila**
  por ordem do dono.
- Sugerido para o próximo turno: **nº 6 — Stirling-pdf no auto-estacionar**
  (ligar o access log do Jetty, exige **recriar o container** = estado
  externo → ordem explícita, regra 7/26).

## 3. Pendências do dono (sem prazo)

- Rotacionar chaves OpenRouter/NVIDIA nas consoles (decisão 10/12: manter por
  agora).
- Informar a **senha do Facebook** para liberar o App secret (nº 5) — a
  colagem no `txt.txt` é a tela de configurações do app, onde esse valor
  aparece.
- Cadastrar no Homebox o que entrar da Fase Nicky quando a compra chegar
  (nº 3 repactuada).

---

## §4 — Pendência nº 6 executada: Stirling no auto-estacionar (~01h30)

**Pedido do dono:** *"numero 6 mesmo, stirling"* — ordem explícita para
recriar o container (estado externo, o que a pendência exigia).

### O que a pendência pedia

Ligar o access log do Jetty do `stirling-pdf` para ele entrar no
auto-estacionar (`tools/monitor/ociosidade.py`, 24 h sem uso → `docker compose
stop` + aviso no Telegram + botão Religar no `/admin`). É o maior consumidor
de RAM: **~850–880 MiB**.

### Sandbox antes do sistema real (regra 10)

Container descartável com a mesma imagem `2.13.1` e as envs novas, medindo o
contrato antes de tocar no produção:

1. **Sem `filename` o Spring 4 manda para `System.err`** (descrição da própria
   propriedade) — se misturaria ao ruído de aplicação no `stdout`
   (cleanup a cada 30 min, resource monitor) e passaria por "uso".
   Solução: arquivo no volume `/logs`, que o ociosidade lê.
2. **Jetty 12.1 recusa o formato antigo:** `%b` → `Unsupported code %b`
   (exceção real na sandbox). O padrão deles é
   `%{client}a - %u %t "%r" %s %O "%{Referer}i" "%{User-Agent}i"` — e `%h`
   também não existe mais.
3. **Sem `%{User-Agent}i` a sonda do OD contaria como uso** e nada
   estacionaria.

### Dois defeitos medidos no próprio mecanismo (regra 25, corrigidos no turno)

- **`min(ultimo_uso, start)`** no `ciclo`: a janela do `docker logs --since`
  voltava até o **start** a cada 15 min, e as **linhas de boot** do container
  (entrypoint do nginx, banner do flatnotes) contavam como uso →
  `ultimo_uso = agora` para sempre → **journal mostrava `uso` a cada ciclo e
  NENHUMA ferramenta estacionava em produção**. Corrigido para `max(...)`
  (a janela começa no último uso real; religar continua zera a contagem).
- **Healthcheck interno do Stirling:** `curl localhost:8080/api/v1/info/status`
  a cada 30 s cai no access log vindo de `[0:0:0:0:0:0:0:1]` com UA
  `curl/8.5.0` — sem filtrar, ele nunca estacionaria mesmo com o log ligado.
  Agora a **origem interna** (`::1`, `[0:0:0:0:0:0:0:1]`, `127.0.0.1`) não
  conta como uso. Dos9 candidatos, só o Stirling tem healthcheck que cai no
  log (medido em todos).

### Entrega e provas

- `docker/tools-compose.yaml`: 3 envs no `stirling-pdf` (comentadas com as 3
  pegadinhas).
- `tools/monitor/ociosidade.py`: `CANDIDATOS_PADRAO` += `stirling-pdf`;
  `ARQUIVO_LOG` (leitor por arquivo com filtro temporal por data do `%t`,
  mês lido por mapa — sem `strptime %b`, que depende do locale); correção
  `min`→`max`; filtro de origem interna.
- **Testes: 31 → 40 passed** (`test_ociosidade.py`) — regressão da janela,
  boot que não zera o relógio, arquivo de acesso (data/filtro/sonda),
  arquivo apagado nunca estaciona, healthcheck, candidato padrão.
  **Gate completo: 6535 passed / 17 skipped / 0 failed** (288,92 s).
- **Ao vivo:** container recriado com as envs (`Up … healthy`, HTTP 200);
  `curl` real gerando linha com UA no `/logs/access.log`; ciclo real com as
  **4 ferramentas `ociosa`** (antes: 3 em `uso` eterno); **ensaio de
  estacionar `estacionada=True` + container `Exited (0)`**; religado em
  seguida (`healthy`, HTTP 200); sandbox removida.
- `docs/CHANGELOG.md` 13ª parte (sem bump), TODO §9 `[x]`, `PENDENCIAS.md`
  **5 abertas**, `README_VERSAO.md`, ATRIBUICOES, session.json, Telegram.
