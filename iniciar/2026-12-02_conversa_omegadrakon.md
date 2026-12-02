# 2026-12-02 — Conversa OmegaDrakon

> Registro da sessão (regra 3/4 de `iniciar/RULES.md`). Autor desta sessão:
> Freebuff (Buffy).

---

## §1 — Retomada "leia iniciar" e entrega: ferramenta estacionada não grita

**Pedido do dono:** *"leia iniciar"*.

### Estado medido na entrada (09:32)

- `date -Is` = 2026-12-02T09:32:38-03:00.
- HEAD == `origin/master` == **d2f1b58** (`feat(observabilidade): implantar e
  provar a stack OTel/Grafana`), árvore limpa.
- `od-core` **active**, MainPID **3952580**, `NRestarts=0` (o restart verde de
  01/12).
- `GET /health` (porta **8000**, X-API-Key) → `ok=true`, `status=up`,
  `llm = 3 provider(s): groq, gemini, gemma-local`.
- Brief multi-IA (`python3 tools/brief_multi_ia.py`) → checkpoint vigente
  `observabilidade_implantada_e_provada_2026_12_01`, "em aberto: fila de código
  zerada, restam 12 itens que dependem do dono".
- `docs/ANALISE_SISTEMA_TODO.md`: **16** checkboxes abertos.

### Por que este item e não outro

A fila de código estava zerada, mas o TODO tinha um item **pedido pelo dono em
30/11** e implementável sem decisão/compra/credencial dele (regra 26):
*"/health e Telegram não gritam com ferramenta estacionada de propósito"*.
Era exatamente o incômodo que ele descreveu ao mandar estacionar as 3
ferramentas (*"um jeito do health não ficar me incomodando… foi eu quem pediu,
então está OK"*), e o critério de "estacionada" já existia no código
(`estados_containers`, `compose ps -a`).

### O que foi feito

**Causa medida antes de mexer:** a sonda das ferramentas é HTTP
(`core/nomad_tools.py`); com o container parado a porta recusa e o resultado é
`ok=False` → check `tool_*` não-crítico → `/health` `degraded` (`ok=false`),
além do alerta "Ferramenta fora" no notifier após 120 s. O estado do container
já era lido em outro lugar (`estados_containers`) mas **não** entrava na
decisão da sonda.

**Correção (causa, não sintoma):**

- `core/nomad_tools.py`
  - `ESTADOS_ESTACIONADA = {"exited"}` — parada por decisão do dono. Crash
    **não** cai aqui: com `restart: unless-stopped` o docker religa sozinho,
    então o que *fica* em `exited` foi parado à mão (`compose stop`).
  - `NomadToolsMonitor` ganhou `estados` (injetável, default
    `estados_containers`) e `_estado_containers()` com **o mesmo cache TTL da
    sonda (10 s)** — o docker só é consultado **quando a sonda HTTP falha**
    (caminho frio), então o custo normal continua zero.
  - `_resultado_fora()`: porta que não responde + container `exited` →
    `ok=True`, `estacionada=True`, detalhe *"<nome> estacionada de propósito
    (container exited) — <url>"*. Qualquer outro caso (running que não
    responde, `ausente`, `desconhecido`, provedor que explode) segue
    `ok=False` — **nunca se finge** que estacionou.
  - `resumo()` ganhou `estacionadas`; ferramenta estacionada sai da conta de
    `up` e de `fora` (`total` continua o catálogo inteiro).
- `integrations/api/server.py` — card "Stack Nômade" do painel mostra
  `6/9 +3 estacionada(s)` em vez de só `6/9` (o JSON de `nomad_tools` no painel
  passa a exibir o campo novo sozinho).
- `integrations/notifier.py` — **nenhuma mudança**: a sonda `_check_tools` já
  decide por `estado["ok"]`, então o silêncio vem da fonte certa.
- `tests/test_nomad_tools.py` — classe `TestEstacionada` (**9 testes**):
  exited com conexão recusada e com HTTP 5xx; running que não responde
  continua fora; `ausente`/`desconhecido` nunca finge; provedor de estado que
  explode não estaciona; **uma** consulta ao docker por janela para duas
  ferramentas falhando; `resumo()` separando as duas contas; `/health` agregando
  `up` com tudo estacionado; notifier sem alerta. O helper
  `_monitor_com_sonda` passou a injetar `estados` (todos `running`) por padrão —
  sem isso os testes de "fora" consultariam o docker real e o resultado
  dependeria de quais ferramentas estão paradas na máquina.

### Validação

- Focados: `tests/test_nomad_tools.py` **118 passed**, `test_nomad_religar`
  **17**, `test_nomad_tools_actions`, `test_observabilidade` → **141 passed**.
- **Gate completo: 6107 passed / 24 skipped / 0 failed** (294,77 s).
- Sem bump (`1.47.0+2085`): não muda contrato do app.

### Restart verde (regra 7.3) e prova ao vivo

- `systemctl --user restart od-core` com gate verde e HEAD == `origin/master`
  (`774324c`): MainPID **778229**, `NRestarts=0`, `ActiveState=active`,
  journal `-p err` desde o restart → **`-- No entries --`**.
- `GET /health` → `ok=true · up · 35 checks · transitorios=[]`.
- **Limite honesto:** as 3 ferramentas estacionadas em 30/11 estão
  **rodando** outra vez (HTTP 200 em 8400/8430/8100), então o `/health` vivo
  não exercita o caso "estacionada". A prova do caminho real foi feita em
  sandbox descartável com **docker real**: `docker compose stop` → `exited` →
  `estado in ESTADOS_ESTACIONADA: True` → sonda
  `ok=True · status=up · estacionada=True`
  (*"od-probe estacionada de propósito (container exited)"*), resumo
  `estacionadas=['od-probe']` e `/health` agregando `True up`. Sandbox
  removido (`compose down -v` + `rm -rf /tmp/od_park`), 0 resíduo.

### Registros

`docs/CHANGELOG.md`, `docs/ANALISE_SISTEMA_TODO.md` (item fechado com prova;
abertos **16 → 15**), `iniciar/session.json`,
`iniciar/ATRIBUICOES.md` e esta transcrição. `txt.txt` + Telegram com o resumo.

---

## §2 — "sim, 24 horas acho viável": estacionar sozinho após 24 h sem uso

**Pedido do dono:** resposta ao fim do §1 — *"sim, 24 horas acho viável"*.

### Sinal medido antes de desenhar (regra 5)

Requisições reais (`curl` com UA `OD-Probe-Test/1.0`) em 8400/8430/8100/8200 e
`docker logs --since 2m`:

| ferramenta | o que o log mostra | dá para separar uso das sondas? |
|---|---|---|
| `it-tools` | access log do nginx **com UA** | sim (UA `OmegaDrakon-Health/1.0`) |
| `cyberchef` | idem | sim |
| `flatnotes` | `"GET / HTTP/1.1" 200` **sem UA** | sim pela linha crua |
| `stirling-pdf` | **nenhuma linha de requisição** (só cleanup agendado) | **não** |

Consequência: só entra no auto-estacionamento quem tem sinal confiável
(padrão `OD_ESTACIONAR_AUTO=it-tools,cyberchef`). O Stirling — o maior
consumidor de RAM (~396 MiB) — **não** é parado por suposição; a pendência
(ligar o access log do Jetty e incluí-lo) ficou anotada no fim do TODO.

### Implementação

- `tools/monitor/ociosidade.py` (novo): lê `docker inspect` (StartedAt/Status),
  `docker logs --since`, filtra as nossas sondas (`linhas_de_uso`), mantém
  `data/ferramentas_ociosidade.json` (gravação atômica) e, após
  `OD_ESTACIONAR_HORAS` (padrão **24**), roda
  `docker compose -f docker/tools-compose.yaml stop <serviço>` — argv fixo,
  só serviço do catálogo. Aviso no Telegram é best-effort (falha não derruba
  o ciclo). `--json` para o timer, `--horas`/`--sem-aviso` para ensaio.
- `systemd/od-ociosidade.service` + `.timer` (15 min, `OnBootSec=10min`).
  Instalados e habilitados; primeiro ciclo no journal às 10:21:26.
- `tests/test_ociosidade.py` (novo): **29 testes** sem docker e sem rede.

### Defeito medido no ensaio real (e corrigido no mesmo turno)

O primeiro `ciclo` de verdade (sem estado) usou o `StartedAt` de ~37 h como
"último uso" e **estacionou `it-tools` e `cyberchef`** — falso ocioso, porque
o log daquele período nunca foi lido. Corrigido: sem histórico o relógio
começa **agora** (`base`), e `StartedAt` só serve para reiniciar a contagem
quando já existe último uso (religar/reboot). Regressão:
`test_sem_historico_nao_usa_start_antigo_como_ultimo_uso`. As duas foram
religadas no mesmo passo (`compose start`), estado `base` às 10:20:50.

### Prova ao vivo aproveitando a parada acidental

Com as duas paradas, `GET /health` respondeu `ok=true · up` com
`tool_it_tools` e `tool_cyberchef` → `estacionada de propósito (container
exited)` — a prova viva que faltava no §1.

### Estado

Timer ativo (`NEXT 10:36:26`), journal com `it-tools: uso (running)` /
`cyberchef: uso (running)`, `units_instaladas` voltou a `up` depois de
instaladas. Gate completo rodado depois da mudança. Sem bump
(`1.47.0+2085`), sem restart do `od-core` (ferramenta + timer, nada no app).

---

## §3 — "prossiga": a pergunta ao vivo reprovou o prompt do motor

**Pedido do dono:** *"prossiga"* — item seguinte da sequência: *"Perguntar ao
OD ao vivo qual modelo respondeu"*, o último item de código do TODO.

### A prova (e o defeito que ela achou)

`POST /message` real (`profile=guardian`, chave do OD):

```
route: llm | llm_used: groq | cached: false | 18,5 s
resposta: "O modelo Gemini da cadeia Omega Drakon está respondendo."
```

O runtime diz `groq`; a resposta afirma `Gemini`. **Causa medida:** o prompt do
bloco `Motor` mandava *"perguntado sobre o modelo, diga qual da cadeia
respondeu"* — o modelo **não vê** o elo que serviu, então preencheu com um
palpite plausível. Era exatamente o que o item existia para pegar.

### Correção (causa, não sintoma)

`agents/nicky_virthy/personality.py`: o prompt agora declara que o elo é
visível só para o runtime, proíbe afirmar provedor específico e manda apontar
o campo `llm_used` da resposta (e o `/capabilities`). Guarda nova:
`test_motor_nao_pede_para_adivinhar_o_elo` nos três papéis (`admin`, `user`,
`anon`); as guardas antigas (`qwen`, `llama-server`, `Nunca afirme ser`)
continuam valendo.

### Prova depois da correção

Gate completo **6137 passed / 24 skipped / 0 failed** (273,55 s), commit
`bc9d64d`, restart verde (MainPID **837799**, `NRestarts=0`, `/health`
`ok=true · up · 35 checks`). Mesma pergunta, texto levemente diferente para
não bater no cache:

```
route: llm | llm_used: groq | cached: false | 20,7 s
resposta: "A cadeia de resposta é Groq → Gemini → Qwen local. O modelo
efetivo está indicado no campo llm_used da resposta."
```

### Observação medida (não tratada aqui)

As duas respostas levaram **18,5 s** e **20,7 s**, contra os **0,9 s** medidos
em 30/11 no mesmo prompt. É latência de provedor/pipeline, não da mudança de
texto; fica registrada como observação para não se perder.

### Estado

Item fechado com a prova; **fila de código zerada outra vez**. Sem bump
(`1.47.0+2085`) — só texto de prompt.

---

## §4 — "sim" para a latência: era cold start, 20,7 s → 915 ms

**Pedido do dono:** *"sim"* (investigar a latência). No mesmo turno: a
quarentena fica como está (ele vai ouvir uma por vez; o PC que está usando
tem problema de som, corrige depois) e *"se conseguir colocar todas as opções
do site do app fica excelente"* — anotado no fim do TODO pela regra 27.

### Medições (antes de mexer)

| etapa | tempo |
|---|---|
| Groq, pergunta trivial | 0,42–0,53 s |
| Groq com o **system prompt real** | **0,76 s** |
| `/message` quente | **0,85–1,96 s** |
| Query Router: 1ª classificação, processo novo | **8,11 s** (2ª: 0,02 s) |
| `Local embedding model loaded` no request | ~6 s |
| `/message` logo após restart | **18,5 / 20,7 s** |

Trace do Tempo do request de 20,75 s: `http.request` 20,75 s com apenas
`rag.consult` 203 ms como filho — o resto estava no carregamento preguiçoso.
Conclusão: **o provedor não era o culpado**; as duas medições lentas eram a
primeira mensagem depois de cada restart.

### Correção

`core/query_router.aquecer()` (carrega o modelo de embedding e faz uma
classificação) + `runtime/launcher._aquecer_llm_em_background()`, agendado no
boot junto dos loops: thread, uma vez, **sem chamar LLM** (não gasta cota) e
falha só loga. Guardas: `TestAquecimento` (roteador) e 2 testes do launcher
(chama; quebrado não derruba o boot).

### Prova

```
Pipeline do chat aquecido | custo_s=10.56
```

Primeira mensagem depois do restart (MainPID **868805**): **915 ms**,
`llm_used=groq`, `cached=false` — contra **20.747 ms** antes (~22×). Gate
completo **6140 passed / 24 skipped / 0 failed**; `/health ok · up · 35
checks`; journal `-p err` 0.

### Estado

Fila de código **zerada**. Sem bump (`1.47.0+2085`).

## 5) As opções do site no app — começando pela Rádio (02/12)

O dono respondeu ao plano com *"faça tudo, na ordem que for melhor"*. Ordem
escolhida: **Rádio primeiro**, porque é o que ele precisa para ouvir a
quarentena faixa a faixa (o PC que ele usa está sem som) e decidir; Marketplace
depois; páginas de conteúdo no fim (o mapa exigiria lib nativa de tiles).

### O que o servidor já tinha (medido, não suposto)

`GET /api/radio/agora` (público; tocando, curiosidade, próxima, últimas,
ouvintes, **sem URL de stream**), `GET /api/radio/quarentena` (+ `motivos` com
contagem, `ordenar`), `.../audio?id=` (Range, gate de admin), `.../acervo-audio`,
`POST .../aprovar|apagar|editar`. Stream: `:8600/radio.mp3` em HTTP e
`/radio.mp3` na mesma origem em HTTPS — a mesma régua de `site/od-nav.js`.

### O que entrou no app

- **Aba Rádio** (`app/lib/screens/radio_screen.dart`), entre Painel e
  Verificar; nav **8 → 9** abas, Config foi para o índice 8.
- **Ao vivo:** player do stream e o "tocando agora" com curiosidade, a seguir,
  últimas 5 e ouvintes, recarregando a cada 15 s.
- **Quarentena:** cada faixa tem ▶ para pré-escuta — o app **baixa** o áudio
  com o header de credencial e toca dos bytes, porque `audioplayers` 6.8.1 não
  manda header; chips por motivo com a contagem real; "Maiores primeiro";
  **aprovar** pedindo o gênero; **corrigir** artista/título; **apagar** com
  confirmação.

### Erros que os testes pegaram (regra 25)

1. O `TextEditingController` do diálogo era descartado assim que `showDialog`
   retornava — a animação de saída ainda montava o campo e estourava "used
   after being disposed". Virou `_DialogoTexto`, que descarta no próprio
   `dispose`.
2. O `_player.stop()` depois de aprovar/apagar **criava** o player só para
   pará-lo, e a tela ficava presa em "ocupado" (o `pumpAndSettle` nunca
   assentava). Agora só para o player que já existe.

### Prova

`flutter analyze` → **No issues found**. `app/test/radio_screen_test.dart`
**6/6** (ao vivo, filtro por motivo, ordenar por tamanho, aprovar, apagar,
403). Suíte do app: **273 passed / 2 skipped / 0 failed**. Não há Chrome nesta
máquina: a tela **não foi vista**, só testada.

### Estado

Sem bump (`1.47.0+2085`): o código está no repositório, mas a aba só aparece no
celular depois de gerar e instalar o APK novo — isso não foi feito aqui. Próximo
da fila: Marketplace.

## 6) Release 1.47.1+2086 e o caderno na hibernação (02/12)

### APK a pedido do dono

*"Gere o APK novo do app para eu instalar no celular"*. Como é deploy de
mudança do app, fiz **bump PATCH 1.47.1+2086** nas 6 fontes de sempre, e não um
build solto — assim o próprio atualizador do app também pode entregar.

O build falhou primeiro por **falta de JDK** nesta máquina (`/usr/lib/jvm`
vazio, nenhum `javac`); o Android SDK estava lá. Baixei um **Temurin 17
portátil** em `.tools/` (ignorado no git) e rodei `app/build_apk.sh`:
`aapt` → `1.47.1` / `2086` no completo e no arm64, `verificar_apk_versao.py`
OK, publicados em `site/OmegaDrakon.apk` e `site/OmegaDrakon-arm64.apk`.

### Correção de uma afirmação minha

Eu vinha dizendo que \"não há Chrome no servidor\". O dono corrigiu: o que falta
é **display**. Conferi: existe o Chromium do Playwright em
`~/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome`, e ele roda
headless (screenshot de `site/index.html` gerado agora, mostrando o badge
v1.47.1). Passo a usar isso em verificação visual.

### Caderno também hiberna

*"coloque o caderno também, se ele ficar mais de 24 horas sem uso… e se for
muito usado nem vai hibernar."* O sinal já existia: o `flatnotes` registra
caminho/método sem User-Agent, e a sonda do OD em `GET /` já era descartada.
Abrir uma nota gera linha em outro caminho e conta como uso — então uso
frequente zera o relógio e 24 h parado estaciona. `flatnotes` entrou em
`CANDIDATOS_PADRAO` (`it-tools,cyberchef,flatnotes`); nada de `.env`, porque
`OD_ESTACIONAR_AUTO` não está setado.

Prova: `tests/test_ociosidade.py` **31 passed** (2 novos) e o ciclo real
`--json` mostrando `flatnotes: base` (relógio começou 13:26) e as outras duas
em `uso`.

## §9 — Depois do travamento: alerta de memória e disco USB (02/12, 15:3x)

O dono pediu `prossiga` depois do diagnóstico do congelamento das 14:18 e do
"não voltou ao religar". O ponto cego era claro: o disco **sdc** caiu **três
vezes** (10:36, 10:44, 10:47) com o journal do ext4 abortado e a memória entrou
em pressão às 14:06/14:18 — nada disso existia no `/health` nem no Telegram.

Entrou `core/saude_host.py` (stdlib, testável): memória por `/proc/meminfo` +
PSI de `/proc/pressure/memory` (limiares: RAM disponível 8%/4%, PSI avg10
25%/50%, swap 85%/95%) e eventos de disco pelo journal do **boot atual**
(`journalctl -k`, janela de 30 min, cache de 60 s), contando só linhas que
citam um `sd*` — `USB disconnect` genérico não serve porque webcam, Bluetooth
e Wi-Fi também desconectam. Journal ilegível vira `ok=True`, nunca alarme
falso. No `/health` os checks não-críticos são `memoria` e `discos_usb`
(`register_host_health()` no launcher); no Telegram, as sondas
`memoria:pressao` (espera 120 s, é condição) e `disco:usb:<dev>` (evento,
imediato, anti-spam de 1 h por disco). `SAUDE_JA_COBERTA` ganhou os dois nomes
para o agregado do `/health` não mandar a mesma queda duas vezes.

De passagem (regra 25): `site/index.html` anunciava **81 Lançamentos** com 82
no histórico/CHANGELOG; corrigidas as duas contagens e o teste do site voltou.

Prova: `tests/test_saude_host.py` **23/23**, focados **166 passed**, gate
**6213 passed / 17 skipped / 0 failed** (287 s). Leitura real: RAM 51% (3,7 GB
disponíveis), swap 26%, PSI 0,0%, nenhuma queda de disco nos últimos 30 min.
Sem bump (`1.47.2+2087`): infra interna, nada no app.

## §10 — APK "com defeito" e comparar a quarentena com o acervo (02/12, 15:5x)

O dono avisou durante o trabalho: *"versão do apk com defeito, não atualiza.
Radio Quarentena não tem como ouvir a musica do acervo para comparar."*

**APK — causa medida:** `/app/version` anunciava `1.47.2`/`2087`, mas
`site/OmegaDrakon.apk` e `site/OmegaDrakon-arm64.apk` eram **`1.47.1`/`2086`**
(`aapt` e `tools/verificar_apk_versao.py`: 4 divergências). Os artefatos de
build das 13:22 também eram 2086 — o release ganhou metadados sem build novo.
O app baixava um APK com o mesmo versionCode instalado e o Android recusava.
Corrigido rodando `app/build_apk.sh` com `/home/alex/flutter/bin` e o JDK 17
portátil; a guarda confirmou **1.47.2+2087** nos dois e publicou em `site/`.
`/app/version` agora anuncia `sha256 b2c8b7f3…`; `GET` do APK responde **200
com 73.243.146 bytes**. Mesma `debug.keystore` da 1.47.1, então instala por
cima.

**Quarentena:** o pareamento já devolvia até 3 caminhos em `parece`, a rota
`/api/radio/quarentena/acervo-audio` e o `getAcervoAudio` existiam desde 28/11;
faltava a tela. Cada item com parecido ganhou **"Ouvir original do acervo"**
(um toca direto; vários abrem a escolha), com pausa e chave
`acervo:<caminho>` no player.

Prova: `flutter analyze` limpo; suíte do app **279/2/0** (Rádio 6/6);
`aapt` 1.47.2+2087; gate Python **6213/17/0**. A comparação foi validada por
teste de widget, não tocada em celular.

**Deploy:** `systemctl --user restart od-core` às 15:56 — MainPID **99721**,
NRestarts **0**, `/health` **up** com **37 checks**, `memoria` e `discos_usb`
verdes, `journal -p err` sem entradas. HEAD `761dba0` = `origin/master`.
