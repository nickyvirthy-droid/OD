# Conversa Omega Drakon — 08/12/2026

> Sessão de retomada por checkpoint (continuação de 07/12). Autor:
> **Freebuff (Buffy)** — DeepSeek V4.1 Flash Efficient.

## 1. "leia iniciar" — estado medido

Boot de 08/12, up 14h58 (o travamento de 07/12 não repetiu); `HEAD ==
origin/master == 0819a10`, árvore limpa; `od-core` active (PID 197160);
MIDIA e Arquivos montadas.

- **`badblocks` da MIDIA terminou limpo** (07/12 ~22:11): `Pass completed, 0
  bad blocks found`, EXIT=0 — 244.189.952 blocos (≈931 GiB) sem defeito. Fecha
  o `error -5` de 06/12 como falha de transporte, não de disco; o
  `e2fsck -cc -y` preventivo perdeu o motivo.
- **Defeito achado e corrigido:** o wrapper `/var/tmp/badblocks_midia.sh` usava
  `$TOKEN`/`$CHAT` sem carregar o `.env` (rodou como root) — o resumo nunca
  chegou ao Telegram. Reenviado (`message_id 5507`).
- **Migração Filmes estava parada** desde o crash de 04:58 (322 de 481).
  Religada como unidade transiente `od-migracao-filmes` (`Linger=yes`,
  `Nice=10`, I/O idle), PID 899791, 159 pendentes. Prova: `A Vida é Bela.avi`
  convertido em 365 s e descanso de 120 min iniciado.
- A `FALHA [remux] Star Wars 6` de 04:58 era o crash matando o ffmpeg no meio;
  fonte íntegra, sem saída — voltou sozinha para a fila.

## 2. Lista de pendências por antiguidade (pedido do dono)

18 itens levantados no `docs/ANALISE_SISTEMA_TODO.md` (checkboxes + tabelas
P2/P3 + fila viva) e no estado do sistema, do mais antigo (10/11) ao mais
novo (07/12). Dois itens foram fechados na hora (badblocks e migração, commit
`b7258fa`) porque os checkboxes ainda diziam "em andamento"/"não iniciado".

## 3. Item nº 1 — I1 Semantic Cache: "instala o redis, se não melhorar nada desliga"

### 3.1 O Redis não entrou, e o motivo é medido

`grep -c redis memory/semantic_cache.py` = **0**. A persistência do módulo é
JSON em `data/semantic_cache/`; o Redis do desenho original nunca foi
implementado (o TODO de 13/11 já dizia "em processo (sem Redis)"). Instalar o
daemon não mudaria nenhum acerto — então **não foi instalado**, e o teste foi
feito ligando o cache que existe.

### 3.2 Números

| Medida | Valor |
|---|---|
| Embedding (regime, 20 chamadas) | **p50 8 ms** (1ª paga ~2 s de carga) |
| Paráfrase "me diga quem descobriu o brasil" | 0,9404 → **miss** |
| Paráfrase "quem foi que descobriu o brasil" | 0,9252 → miss |
| Paráfrase "me explica por que o céu é azul" | 0,9357 → miss |
| Quase-igual "quem descobriu o Brasil mesmo" | 0,9656 → **hit** |
| Entidade diferente (previsão SP × Rio) | 0,8621 |
| Assunto diferente | 0,46–0,49 |
| E2E ligado | LLM 1642 ms · repetição exata **29 ms** · hit semântico **48 ms** · paráfrase 0,9404 pagou **12.473 ms** |
| E2E desligado | LLM 2217 ms · repetição exata **41 ms** · sistema **40 ms** (fastpath) |

**Veredito: desligado.** O ganho que existe já é do `LLMCache` exato; o
semântico só acrescenta superfície de erro (resposta parecida no lugar da
pergunta). Fica no repo, ligável por `OD_SEMANTIC_CACHE_ENABLED=1` — reavaliar
se o provider de embeddings mudar.

### 3.3 Defeito encontrado no caminho — cache vazava entre contas

A chave dos dois caches era prompt + perfil, **sem usuário**, e `guardian` é o
perfil de todo mundo. Prova direta: `LLMCache` e `SemanticCache` devolveram
"Recife" (resposta da conta A) para a conta B. No semântico era pior: a busca
por similaridade filtrava só por perfil, então até a paráfrase de outra pessoa
casava.

Corrigido: `user_id` entra na chave (exato) e vira campo `user` da entrada
semântica, **filtrado na busca**; as quatro chamadas do orquestrador (stream,
pipeline e as duas escritas) passam o usuário autenticado. Entradas antigas
(sem usuário) viram MISS e são regravadas.

### 3.4 Prova e deploy

- `pytest tests`: **6436 passed / 17 skipped / 0 failed** (RC=0, 4m43s).
- Guardas novas: `test_cache_scoped_by_user`, `test_user_isolation`,
  `test_user_isolation_barra_similaridade_entre_contas`.
- `od-core` reiniciado com motivo (PID 942890), loga `Semantic Cache
  desligado (OD_SEMANTIC_CACHE_ENABLED=0)`, `/health` no ar.
- Resíduo do experimento removido (`data/semantic_cache/`).

## 4. "Continue. diminua o descanso para meia hora" (09:05)

**Descanso da migração:** `DESCANSO_PADRAO_S` 7200 → **1800 s** em
`tools/migrar_filmes.py` (docstring e comentário registram a ordem). Unidade
reiniciada com as pendências de agora — **158** (146 re-encode 62 G · 12 remux
14 G), PID 964936; `Amores Eletronicos.avi` em conversão. Nenhum descanso
perdido: o primeiro filme (`A Vida é Bela`, 365 s) já havia concluído.

### Item nº 2 — conexões/pools: fechado por medição

- **DB:** pool já existe — `storage/database.py` (`ConnectionPool` e
  `PostgresConnectionPool`), `pool_size=5` no launcher, auto-cura desde 01/10;
  boot loga `backend=postgres`.
- **HTTP:** nenhuma chamada `requests.*` em produção; **6** respostas de LLM e
  **11** mensagens em 24 h. Handshake TLS medido: 60–90 ms (groq), 130–210 ms
  (Google) → keep-alive valeria **< 2 s/dia**. Telegram: 0,6–1,8 s por conexão
  nova, mas fora do caminho da resposta.
- **Redis:** não existe (I1 encerrado desligado hoje).
- Reabre com > ~100 chamadas HTTP/min, Redis em uso, ou atraso perceptível em
  aviso.

### Item nº 14 — VRAM no comparador: fechado

Sem GPU dedicada (`lspci` = Intel HD Graphics 530; iGPU usa RAM do sistema) e
`llama-server` sobe **sem `-ngl`** → 0 camadas em GPU. Não há VRAM a medir.
Reabre com GPU dedicada e `-ngl > 0` (o lugar da coluna segue o `_snapshot()`).

## 5. "Deixe o sync semanal agendado para domingo às 20h"

**Entregue como resumo automático, não como lembrete de calendário:**
`tools/resumo_semanal.py` lê o estado real (versão/HEAD e se está publicado,
árvore suja, `od-core` + `/health`, migração, HDs, commits da semana,
pendências abertas do TODO e o próximo da fila) e manda no Telegram.

- `od-sync-semanal.timer`: `OnCalendar=Sun *-*-* 20:00:00`, `Persistent=true`,
  `AccuracySec=1min` e **sem `Requires=`** (o `Requires` faria o serviço rodar
  no boot junto com o timer — defeito do `od-suplentes`, corrigido em 04/12).
- Instalado com `enable --now`; `list-timers` mostra **dom 13/12 20:00** e nada
  disparou no boot.
- **Prova viva 09:25:** execução manual com `Result=success`,
  `ExecMainStatus=0` e `resumo_semanal: telegram=ok`; a mensagem chegou com
  `health up (37 checks)`, `324 prontos · 158 pendentes`, **11 pendências**.
- 6 testes novos (`tests/test_resumo_semanal.py`) + 1 guarda do timer; 16
  passed na rodada focada.

## 6. "Ajuste o resumo semanal para só avisar quando houver algo fora do normal"

**O resumo virou alarme.** `avaliar_alertas(dados)` decide se a mensagem existe:

| Condição | Limite |
|---|---|
| commit do HEAD ≠ origin | qualquer diferença |
| árvore suja | ≥ 1 arquivo sem commit |
| `od-core` | parado, ou `/health` ≠ `up` |
| disco | < 10% ou < 10 G livres |
| migração travada | 6 h sem registro no log com pendentes |
| destino da migração | < 20 G livres |

Semana sã: **nada no Telegram** — retrato completo no `journal` e
`resumo_semanal: nada fora do normal, sem aviso`. Pendência do TODO **não** é
anomalia (senão o alarme nunca cala). `--sempre` força o resumo na mão.

**Prova viva 09:37:** `Result=success`, `telegram=ok`, mensagem
`⚠️ … 2 coisa(s) fora do normal` com `árvore suja: 2 arquivo(s)` e
`disco Arquivos apertado: 72 G livres` — o HD está em **7,9%** livres, o
primeiro alarme real que o próprio código levantou.

Testes do resumo: **6 → 13**; com as guards de units, **23 passed**.

## 7. "liste as pendencias, vamos para a proxima" — caixa de entrada `analise/`

**Lista aberta (11 no TODO + a caixa):** Bluetooth (celular na mão),
Inventário/cabos, Jellyfin (decisão), Energia (compra), Comunicação/LoRa
(compra), Backup fora da máquina (teste), IA local (mais RAM), APK/Homebox
(foto), Meta Cloud API (credencial), Stirling no auto-estacionar (recriar
container), App com as opções do site, e esta caixa de entrada.

**Análise da regra 22 feita** em `iniciar/2026-12-08_analise_caixa_entrada.md`:
18 arquivos / **447 MB** (23/04 → 14/11), com (a)–(f) por item.

- **Achado de segurança:** chaves OpenRouter e NVIDIA em claro em três `.txt`;
  `.env` sem nenhuma delas; pasta **gitignored**, 0 arquivos versionados — sem
  vazamento em histórico.
- **Documentos sigilosos:** laudo pericial IC 45.234/2026 e comprovante de
  IRRF da PMESP → fora do projeto.
- **Único incorporável:** `portas.txt` → **`docs/PORTAS.md`** (31 das 32 portas
  não estavam em doc nenhum; inclui `go2rtc 18555` sem senha em todas as
  interfaces).
- **458 MB de binários Windows** sem uso no servidor Linux; pacote
  `Nicky Virthy` repete 15 `.docx` do repo, mas traz material de marca.

Nada foi movido nem apagado: **sete decisões** aguardam o dono.

## 8. Próximo da sequência

Bluetooth (precisa do celular na mão), as compras do dono (energia, cabos,
LoRa) e **a decisão sobre os 458 MB de binários + as chaves em claro da caixa
de entrada**. Sozinho, o próximo passo é **regerar `docs/PORTAS.md` medido**
(retrato de 29/10). Migração Filmes segue em paralelo com 30 min de descanso.
## 9. "regra 17 vem antes... liste todas as pendencias e ordene por antiguidade" (11:2x)

Dono corrigiu a precedência: **regra 17 primeiro** (`analise/` é caixa de
entrada e ele pede a ação); a **regra 22 só vale depois desse pedido**. O que já
foi feito em `analise/` e o commit `ab977a2` **ficam** ("o que já fez pode
manter").

Entreguei a lista das **18 pendências abertas** ordenada por antiguidade, com a
data medida por `git blame` da linha `- [ ]` no TODO (HEAD `ab977a2`): 11/11
Bluetooth; 12/11 energia, comunicação, backup off-site e IA local; 21/11
inventário, APK e Meta; 02/12 Stirling e app; 07/12 Jellyfin; 08/12 as sete da
caixa de entrada. Nada foi executado nesse turno além do registro.

## 10. Item nº 12 — "12" (regerar inventário de portas, 10h24)

Medição com `ss -tlnpH` (root), `ss -ulnp`, `docker ps`, `docker port`,
`ufw status verbose` e `nft list ruleset`. **267 sockets TCP** (eram 255 em
29/10; 200 continuam na faixa `8600-8699` do AzuraCast).

- **IP trocou de papel:** `.250` é hoje o Wi-Fi de reserva (métrica 600) e o
  principal é **`.205`** (cabo, métrica 100) — é nele que o
  `docker/tools-compose.yaml` publica as 9 ferramentas desde 21/10.
- **Entrou:** `3000` Grafana, `3100` Loki, `3200` Tempo, `9090` Prometheus
  (em `*`, host net, sem autenticação), `14318`/`4317`/`4318`/`8888`.
- **Saiu:** `49374` (`opencode serve` parado); efêmeros do HA agora
  `43139`/`34731`; UDP de descoberta agora `38385`/`47343`.
- **Correção da leitura de 29/10:** `ufw` ativo em *deny incoming* com só
  `22`/`8000`/`8123` liberados. O que chega da LAN é o que o Docker publica
  (cadeia `nat`/`DOCKER` + `FORWARD` antes do filtro; `ufw-docker` ausente).
  **`18555` (go2rtc) e `8001` (WebSocket) estão barrados**, embora escutem em
  `0.0.0.0` — o go2rtc segue sem senha, mas não está exposto hoje.

Retrato de 29/10 preservado; medição nova **acrescida** ao fim de
`docs/PORTAS.md`. Nada aberto, fechado ou reiniciado. Prova final (de outro
aparelho) não foi feita: não há segundo host nesta sessão.

## 11. Interrupção — nobreak: "já tenho um, existem sensores externos?" (10h3x)

O TODO já registrava (21/11) que o **Intelbras Attiv 1500 VA** em uso **não tem
USB nem serial**. Medido agora: `lsusb` sem nenhum HID de nobreak e **NUT não
instalado** — não há o que ler no aparelho. A pergunta do dono desloca a
pendência de "comprar nobreak" para "detectar a queda de energia". Resposta
técnica dada: o que interessa não é a carga da bateria (sensor externo não lê),
e sim **presença/ausência de rede** + tempo; as opções por custo crescente
foram dadas na resposta do turno, e o modelo exato do nobreak ainda falta.

## 12. "servidor, roteador e AP no nobreak" + ficha de hardware no Homebox (10h5x)

Dono: o nobreak tem **só tomadas traseiras e um botão vermelho**, e **servidor,
roteador e AP** estão ligados nele. Depois: *"se elas estão incompletas você
deve acrescentar ou criar no banco seu próprio sistema de armazenamento de
informações de hardwares"*.

**Decisão:** não criar um segundo banco. O Homebox já tem ficha técnica por
peça (`fields`: texto/número/booleano/hora — `repo.EntityFieldData` no swagger
vivo). O que faltava era **o nosso cliente escrever nela**.

**Código:** `campos=` em `criar`/`atualizar` do `integrations/homebox.py`
(+`_campo_homebox`, `_campos_payload`, `_campos_legivéis`, `campos_de_texto`;
`_detalhe` devolve `campos`) e nas ações `homebox_criar`/`homebox_atualizar`
no formato `"Tomadas=8; Monitorável=nao"` — o `_spec` só entende
str/int/bool/float. **Defeito encontrado e corrigido:** o `_entao_put` (PUT
cheio) não reenviava `fields`; qualquer `atualizar(notas=…)` apagaria a ficha
do dono. Testes: `tests/test_homebox.py` 59 → **74 passed**; com catálogo e
registro de ações = **187 passed**.

**Dados gravados:** nobreak (10 campos, 1500 VA/750 W, 8 tomadas, 3 em uso,
sem porta de dados, `Monitorável=false`, autonomia não medida); servidor
(i5-6500, 8 GB, placa Dell 08YDFF, Ubuntu 24.04.5, IP `.205`/`.250`);
criados **Roteador da casa** e **Ponto de acesso Wi-Fi (AP)** (tipo “Rede”,
tag rede/energia, `Alimentado por`). Inventário 20 → 22 itens.

**Achado no vigia de energia (21/11, está no ar):** `ler_arp()` lê
`/proc/net/arp` inteiro — 23 âncoras hoje, **11 são containers** das bridges
`172.19.x`/`172.20.x`. Containers não morrem no apagão (o servidor está no
nobreak), então o quórum de 0,6 nunca fecha: **o vigia não desligaria numa
queda real**. Com o AP no nobreak, celular/tablet também continuam na rede.
Nada foi alterado no vigia; os números estão no TODO item 2.

## 13. Nobreak fechado; medidores como compra futura (13h2x)

Dono: *"essas informações vão ficar mais consistentes assim que o apk conseguir
catalogar todos os objetos com foto, então vou registrar tudo o que tenho na
oficina e na casa e o sistema vai poder criar um plano mais consistente, isso já
foi discutido e está no histórico, vamos fechar o nobreak como concluído e
adicionar os medidores como compra futura, mas acho que já tenho as peças, assim
que o cadastro concluir saberemos"*.

**Decisão registrada:** o **nobreak está concluído** — o Intelbras Attiv 1500 VA
em uso fica e não se compra outro. O que faltava (saber da queda) virou
**compra futura de medidores**, e a compra fica **suspensa** até o inventário por
foto (APK → Homebox) dizer o que já existe na oficina; depois disso, compra só do
que faltar. O APK de catalogação já está no TODO (§9) e não foi alterado.

**Alterações (todas por acréscimo, nada reescrito):**

- `docs/ANALISE_SISTEMA_TODO.md` — item "Energia: nobreak com USB" passou a
  `[x]` com a ordem do dono e o encaminhamento para os medidores; a linha 9 da
  tabela P2 virou "medidor de queda (compra futura)"; as duas menções a
  "nobreak" como item de compra na fila viva e no balanço foram trocadas por
  "medidores de energia".
- `docs/CONTINUIDADE.md` §4 — nota de 08/12 na Fase 1 dizendo que o nobreak sai
  da lista, e seção nova **"Compra futura — medidores de energia"** (sensor de
  tomada Wi-Fi/Zigbee R$ 40–150 × Shelly EM com alicate R$ 250–350), com a
  condição do inventário; nota no item 10 do §5 (`upsc` não é caminho) e decisão
  1 do §7 atualizada.

**Nada executado:** `core/energia.py` intocado, nenhum sensor instalado, nenhuma
compra, nenhuma porta. O defeito medido em 07/12 (11 das 23 âncoras ARP são
containers) segue registrado no TODO item 2 para quando o dono quiser.

## 14. Item mais antigo aberto: Bluetooth / PIN (13h4x)

Pedido: *"Retomar o próximo item da lista de pendências por antiguidade"*. Medido
por `git blame` das linhas `- [ ]` do TODO (HEAD `5da0135`), o mais antigo aberto
é o **Bluetooth (11/11)**: `AuthenticationFailed` com PIN `0000`.

**A premissa do item estava errada.** O journal do `bluetoothd` de 10/11 mostra:

- `22:10:51 new_auth() No agent available for request type 0` +
  `device_request_pin: Operation not permitted` — **sem agente**, o BlueZ recusa
  o pedido de PIN;
- `22:27:35` e `22:27:48` `Agent /test/agent replied with an error:
  TypeError: PairingAgent.RequestPinCode() missing 1 required positional
  argument: 'pin'` — o agente Python de teste tinha assinatura errada e devolveu
  erro, derrubando o `pincode_reply`.

Ou seja: **não existe "PIN do adaptador"**; o PIN é do aparelho remoto e quem o
informa é um agente D-Bus. O `AuthenticationFailed` é consequência do agente
ausente/quebrado.

**Hardware medido** (`hciconfig -a`, `bluetoothctl show`, `lsusb`): dongle USB
`0a12:0001` "Cambridge Silicon Radio … (HCI mode)" (clone), `hci0`
`00:15:83:2D:51:89`, **HCI 2.0 / LMP 2.0**, BlueZ **5.72**, fabricante CSR.
Sem **SSP** (só 2.1+) e sem BLE. `Powered: yes`, **`Pairable: no`**,
`Discoverable: no`. UUIDs só PnP + AVRCP Target/Remote: **sem A2DP/HFP**, e
`pulseaudio` instalado porém **inativo** (`pipewire`/`wireplumber` também).

**Registrado por acréscimo:** `docs/ARCHITECTURE_v2.md` §4.4 (tabela do journal,
hardware, procedimento `pairable on` + `agent KeyboardDisplay` + PIN no prompt,
limite do dongle 2.0) e `docs/RESUMO_PARA_META_AI.md` item 3. Defeito da própria
doc corrigido: `bluetoothctl --agent` sozinho **não roda** na 5.72
(`option '--agent' requires an argument`) e a flag não aceita PIN.

**Checkbox segue aberto:** falta o teste **físico** (celular na mão). Se falhar
mesmo com agente, o limite é o controlador 2.0 (SSP/LE) — aí a saída é dongle
4.0+/5.x, não outro PIN. Nada foi alterado no host (bluetooth/`pairable`).

## 15. Teste real de pareamento com o celular (13h51)

Pedido: *"Testar o pareamento Bluetooth com o celular agora que o procedimento
está documentado"*. Feito **no host real**, com o celular do dono no alcance.

**Estado preparado:** `power on`, `pairable on` e `agent KeyboardDisplay` +
`default-agent` numa sessão `bluetoothctl` controlada por pty (script descartável
em `/tmp`, removido ao fim). Varredura encontrou **3C:38:24:D2:45:4B "Celular
Alex"**, `Class 0x005a020c` (smartphone), `LegacyPairing: yes`, `Paired: no`.

**Resultado: falhou, e não no PIN.**

| Medida | Resultado |
|---|---|
| `pair` | `Attempting to pair…` → **`Failed to pair: org.bluez.Error.AuthenticationFailed`** em ~1 s |
| Prompt de PIN | **nenhum** — o agente nunca recebeu `Request PIN code` |
| Kernel, no mesmo segundo | `Bluetooth: hci0: hardware error 0x2d` |
| Dongle | `0a12:0001` clone, `bcdDevice=3164`, **sem** strings USB, HCI 2.0 |

Sem pedido de PIN e com erro de hardware do controlador, a falha acontece
**antes** da autenticação. Repetido uma segunda vez (mesma sessão de teste) sem
mudança de comportamento. Nada ficou pareado; `pairable` voltou a **off** e o
`bluetooth.service` não foi reiniciado.

**Conclusão registrada:** o dongle é o limite. Entrou em `docs/CONTINUIDADE.md`
§4 a **compra futura de adaptador 4.0+/5.x** (conferir o chip antes: muitos
`0a12:0001` se anunciam como 4.0 e respondem 2.0). O checkbox do TODO foi
**fechado** com essa evidência; `docs/ARCHITECTURE_v2.md` §4.4 ganhou a tabela do
teste real.

## 16. Regra 31 — compra não é pendência; lista de compras criada (14h2x)

Ordem do dono: *"feche essa pendência e coloque o bluetooth na lista de compras.
o que precisa comprar não vai ficar mais como pendência e sim como compra"*.

**Regra 31** gravada em `iniciar/RULES.md`: item cuja única saída é **comprar**
sai da lista de pendências e entra em **`docs/COMPRAS.md`** (lista canônica,
com estado, motivo medido e ponteiro técnico); no TODO o checkbox fecha com
"virou compra (regra 31)". O que não é compra (software, medição, decisão)
continua pendente. Compra continua sendo decisão do dono.

**Criado `docs/COMPRAS.md`** (não existia lista de compras no projeto):
1. 🟢 **Adaptador Bluetooth 4.0+/5.x** — aberto, com a medição de 08/12 (falha
   antes do PIN + `hci0: hardware error 0x2d`, dongle HCI 2.0 clone).
2. 🟡 **Medidores de energia** — suspenso até o inventário por foto da oficina.
3. 🟢 **Mídia off-site** (SSD/pendrive criptografado) — saiu da pendência.
4. 🟡 **2 rádios LoRa** — condicionado à escolha do segundo canal.
5. ⚪ ~~Nobreak com USB~~ — fechado em 08/12.

**Pendências ajustadas no TODO** (a lista aberta caiu de 16 para **14**, e
nenhuma delas é compra): Bluetooth marcado como resolvido/compra; "Backup fora
da máquina" fechado apontando para COMPRAS #3 (software já provado); item de
Comunicação ganhou a distinção (rádio = compra condicionada; segundo nó na LAN =
software, segue pendente); P2 #9, o balanço e a fila viva apontam para
`docs/COMPRAS.md`; o item antigo "Bluetooth pairing" da revisão de 07/12 foi
riscado com a evidência.

## 17. "Vou refazer todas as pesquisas toda vez?" — não: lista viva (14h4x)

Pergunta do dono no meio do turno: *"todas as vezes que eu pedir as pendencias
voce vai refazer todas as pesquisas?"*. **Resposta: não** — e a causa foi
corrigida em vez de respondida só no texto (regra 25).

**Regra 32** em `iniciar/RULES.md`: a lista canônica é **`docs/PENDENCIAS.md`**
(ordem de antiguidade); pedir as pendências **é ler o arquivo**, não recalcular
`git blame`. A lista é atualizada no mesmo turno em que algo abre/fecha; item
fechado vai para "fechadas recentemente"; item novo entra no fim (regra 27);
compra vai para `docs/COMPRAS.md` (regra 31).

**Criado `docs/PENDENCIAS.md`** com as **14 abertas** e suas datas de entrada já
medidas (12/11 → 08/12), tipo (software / medição / decisão / credencial /
segurança) e o ponteiro para a seção do TODO, mais a tabela das 5 fechadas de
hoje. O TODO ganhou o ponteiro para ela no balanço do §4.

**Onde parei do item 1 (Comunicação, 12/11):** só **medi** — não escrevi código.
O `ProactiveNotifier` aceita múltiplos sinks (`sinks=` em `build_notifier`,
`integrations/notifier.py:1149`), então o canal local entra como sink novo.
Plano registrado para o próximo passo: `integrations/ntfy.py` (montar sink
best-effort com `OD_NTFY_URL`/`OD_NTFY_TOPIC`), ligação em `build_notifier`, e
serviço `od-ntfy` no `docker/tools-compose.yaml` **sem subir** (container exige
ordem do dono), com testes. Nada foi alterado no host.

## 18. Sugestões no TODO com prós/contras; item 1 em discussão (15h0x)

Pedido: *"coloque essas sugestões no TODO, preciso saber os pros e contras.
agora me mostre a lista de pendências e vamos discutir sobre a primeira"*.

As 3 sugestões do turno anterior entraram no **Backlog de sugestões (§4)** do
TODO (regra 21), cada uma com prós e contras explícitos:

1. **Canal local `ntfy` como sink do notifier** — prós: entrega na LAN sem
   internet, encaixe já existe (`integrations/notifier.py:1149` aceita N sinks),
   custo zero; contras: +1 container, tópico exposto na LAN sem auth, não
   substitui o Telegram, exige app no celular, cai junto com o servidor.
2. **PWA offline na LAN** — contras **fortes e medidos**: service worker só
   registra em contexto seguro; em `http://192.168.0.205` o
   `navigator.serviceWorker` é `undefined` (MDN/W3C: exceções só `https`,
   `localhost`, `127.0.0.0/8`), então exigiria Tailscale HTTPS ou `mkcert`.
3. **Separar pendências por quem decide** — útil para escolher rápido, mas já há
   a coluna "Tipo" em `docs/PENDENCIAS.md` (duplicação possível).

**Estado:** nada implementado neste turno; a lista de pendências (14) foi
apresentada a partir de `docs/PENDENCIAS.md` (regra 32 — leitura, não nova
pesquisa) e a discussão do item 1 (Comunicação) aberta com o dono.

## 19. Canal local ntfy entregue (15h5x)

Ordem: *"Implementar o ntfy no servidor replicando todos os alertas do
notifier"*. O Telegram deixou de ser o único canal.

**Código:** `integrations/ntfy.py` (novo) — `publicar()` bloqueante, best-effort,
`True` só em 2xx; `montar_ntfy(env)` devolve sink assíncrono (HTTP em
`asyncio.to_thread`), `None` sem `OD_NTFY_URL`; texto truncado em 3500 bytes;
`Title`/`Tags` por header; `Bearer` opcional. `runtime/launcher.py`:
`build_notifier` inclui o sink ao lado do Telegram — as sondas não mudaram.

**Serviço:** `docker/tools-compose.yaml` ganhou `ntfy` → container **`od-ntfy`**
(`binwiederhier/ntfy:v2.38.4`), bind `127.0.0.1:2586` + `192.168.0.205:2586`,
cache em `/home/alex/omegadrakon-tools/ntfy`, 128 MB. Config em
`docker/ntfy-server.yml` (48 h de cache, sem signup/login). Tópico **aleatório**
(`od-` + 16 hex) só no `.env` (`OD_NTFY_URL`, `OD_NTFY_TOPIC`), incluído na
allowlist do espelho do cofre.

**Provas:**
- `tests/test_ntfy.py` **13 passed** (servidor HTTP real: corpo, escape de
  tópico, Bearer, truncamento, 500→False, porta fechada→False sem exceção, sink
  async, `build_notifier` com/sem URL e com Telegram junto).
- Gate completo: **6432 passed / 24 skipped / 0 failed** (295 s).
- Vivo: `od-ntfy` Up; `/v1/health` **200** em `127.0.0.1` e em `192.168.0.205`;
  publicação pelo sink real e leitura de volta OK.
- **Prova de ponta a ponta:** depois do restart verde (`MainPID 1300671`,
  `NRestarts=0`, `/health` up 37 checks, zero `err`), o tópico recebeu o alerta
  real do notifier: `🟡 [WARN] restart — Sistema foi reiniciado (PID mudou…)`.

**Limites:** tópico é a única credencial na LAN (auth de verdade fica como
próximo passo); cobre internet fora, **não** servidor desligado; PWA offline
segue bloqueado (service worker só em contexto seguro).

**Ainda no item 1:** vigia independente em outro aparelho e o PWA.

## 20. Canal ntfy e rede registrados em `docs/PORTAS.md` (14h57)

Ordem: *"Registrar o canal ntfy e a rede no docs/PORTAS.md e conferir as portas
novas"*.

**Medição (leitura apenas):** `ss -tlnH` → **269 sockets TCP** (267 às 10h24);
`200` na faixa `8600-8699`. Os **+2** são o `2586` do ntfy em `127.0.0.1` e em
`192.168.0.205` (container `od-ntfy`, porta `80` interna). `/v1/health` **200**
medido nas duas rotas. Nada foi aberto, fechado ou reiniciado.

**Conferência das portas novas:** `3000`, `3100`, `3200`, `9090`, `14318`,
`4317`, `4318`, `8888`, `8765`, `8000`, `8001`, `8123` — **todas iguais** ao
retrato das 10h24; nenhuma sumiu. `9090` (Prometheus) segue em `*` **sem
autenticação**.

**O que foi acrescentado em `docs/PORTAS.md`:** seção *"CANAL ntfy —
08/12/2026, 14h57"* (porta, binds, caminho do alerta `od-core → 127.0.0.1:2586`,
cache, `/v1/health`) + tabela de conferência das portas novas. O histórico de
29/10 e das 10h24 ficou intacto.

**Correção registrada:** bind em `127.0.0.1` **não** protege quando o Docker
publica — o `docker-proxy` entra na cadeia `DOCKER` antes do filtro do `ufw`;
logo o `2586` é alcançável da LAN. Para fechar de verdade seria publicar só em
`127.0.0.1` (e perder o celular na LAN) ou ligar auth no ntfy — decisão do dono.

**Tailscale conferido:** `serve`/`funnel` sem rota para `2586` e sem sub-rede
anunciada (`AdvertiseRoutes: null`) → o ntfy **só existe dentro da LAN**.

**Limite:** `ufw` não pôde ser relido (`sudo -n` sem credencial em cache); vale
a leitura das 10h24 (`deny incoming`; liberados `22`, `8000`, `8123`).

## 21. ntfy trancado com auth-file e senha (15h0x)

Ordem: *"Fechar o ntfy com auth-file e senha, mantendo o od-core publicando"* —
e, no meio do turno, *"ntfy instalado no celular"*.

**Config:** `docker/ntfy-server.yml` ganhou `auth-file:
/var/cache/ntfy/auth.db`, `auth-default-access: "deny-all"`,
`enable-login: true`, `enable-signup: false`. Container reiniciado; `auth.db`
ficou no volume do cache (`/home/alex/omegadrakon-tools/ntfy`), fora do repo.

**Credenciais:** usuário **`alex`** (admin, senha aleatória de 24 caracteres —
é o login do app no celular) e **token `od-core`** (32 chars, sem expiração).
No `.env` (modo 600): `OD_NTFY_USER`, `OD_NTFY_PASSWORD`, `OD_NTFY_TOKEN`. O
sink já mandava `Authorization: Bearer` quando o token existe — **nenhuma linha
do código de publicação mudou**. Dois tokens de teste criados durante a
depuração foram **removidos** antes de gravar o definitivo.

**Provas:** publicação anônima **403**, leitura anônima **403**, `/v1/health`
**200**; `Bearer` → **200**; `-u alex:senha` → **200** com a mensagem de volta.
`od-core` reiniciado (`MainPID 1325452`, `NRestarts=0`, `/health` 200) e o
alerta real de `restart` chegou no tópico **com a auth ligada**.

**Código/testes:** `vault_env_mirror.py` com `OD_NTFY_TOKEN` e
`OD_NTFY_PASSWORD` na allowlist; `tests/test_ntfy.py` ganhou o caso 403 →
`False`; `test_ntfy.py` + `test_vault_env_mirror.py` = **21 passed**.

**O que a auth não resolve:** a porta segue aberta na LAN (vê-se que existe,
mas sem credencial não lê nem publica), e `ufw deny 2586` não vale porque o
`docker-proxy` entra antes do filtro.

## 22. Retomada por checkpoint (15h42)

Ordem: *"leia iniciar"* — regra 3, leitura antes de assumir contexto.

**Estado medido:** boot de 07/12 ~17:03, up 22h39 (sem novo travamento);
HEAD == origin/master == `0b970c8`, árvore limpa; `od-core` active
(MainPID 1325452, `NRestarts=0`, ActiveEnter 15:08:30 — o restart do ntfy
com auth); migração Filmes ativa com descanso de 30 min (último re-encode OK
15:31, *A Lenda do Cavaleiro Sem Cabeça*, 541 s; próximo ~16:01); `txt.txt`
lido (2349 B) sem pedido novo.

**Pendências:** 14 abertas em `docs/PENDENCIAS.md` (regra 32). A mais antiga
(nº 1, Comunicação) entregou o canal ntfy trancado com auth; o restante é do
dono (login no app ntfy, vigia em outro aparelho, PWA/HTTPS).

**Sequência (regra 27):** próximo item sem bloqueio de decisão = nº 2,
reteste da IA local 7B (medição).

**Correção no mesmo turno (regra 25):** `txt.txt` dizia "2 h de descanso
entre re-encodes" — o ritmo mudou para 30 min em 08/12; linha atualizada.

## 23. Senha do ntfy no par padrão da OD + bug de aspas (19h)

Ordens: *"refaça o usuário e senha do ntfy, o usuário está certo mas ele não
usou a senha padrão"* → *"porque não seguiu as regras, existe email padrão e
senha padrão, o usuário padrão é alex"* → *"ntfy dizendo que o usuário alex
não autorizado"*.

**Causa 1 (regra 28):** o `alex` tinha senha aleatória de 24 chars; o padrão
da OD é `OD_SENHA_PADRAO` em todo sistema interno.

**Causa 2 (defeito meu na 1ª correção, regra 25):** o `OD_SENHA_PADRAO` está
no `.env` **entre aspas** (`"…"`, 13 crus / 11 internos, só letras+dígitos —
aspas dispersáveis: `python-dotenv`, o `ler_env` do `vault_env_mirror.py` e o
`source` do bash já as removem). Copiei o valor **com aspas** para o
`auth.db`: o `grep` crua devolvia 200, mas a senha que o dono digita no app
levava **401 "unauthorized"** — a prova dividida era o sintoma relatado.

**Correção:** `ntfy user change-pass alex` com o valor **sem aspas**
(`EXIT=0`); `.env` (600) com `OD_SENHA_PADRAO` **sem aspas** e
`OD_NTFY_PASSWORD` idêntico (comparados por script); `OD_NTFY_USER=alex` e
`OD_NTFY_TOKEN` intactos — **nenhuma linha de código** mudou.
`docker/ntfy-server.yml` ganhou a regra 28 no cabeçalho.

**Provas (5 caminhos no servidor real):** senha padrão publica **200** ·
leitura **200** · senha com aspas **401** · anônimo **403** · `Bearer od-core`
**200** (os alertas do `od-core` não pararam).

**Testes:** gate completo no meio do turno **6433 passed / 24 skipped /
0 failed** (289,91 s); pós-correção (só `.env`+container)
`test_ntfy + test_vault_env_mirror` = **21 passed**.

**Cofre:** `--check` mostrou `OD_NTFY_PASSWORD`/`TOKEN`/`TOPIC` fora do
cofre (28/31) — reexecução do espelho para gravar os três.

**Falta do dono:** entrar no app com `alex` + senha padrão **sem aspas**
(se o app guardou a senha antiga, o 401 continua e é do aparelho, não do
servidor). Aviso escrito no `txt.txt`.

## 24. Dono confirmou o ntfy e perguntou se o APK faz o mesmo (19h2x)

**Confirmação:** *"agora funcionou"* — a correção de senha está validada pelo
usuário real (app do celular), não só pelo curl.

**Pergunta:** *"Esse programa ntfy é necessário mesmo, o apk OD não consegue
fazer o mesmo?"*

**Resposta medida (código lido, não suposto):** o APK **já faz** — o notifier
tem **três sinks** em `build_notifier` (`runtime/launcher.py`): Telegram,
ntfy local e **push FCM** (`core/push.py`, FCM HTTP v1, service account
`config/firebase-service-account.json`); journal de 08/12 prova
`Push FCM inicializado | enabled=True | dispositivos=1` e
`Push enviado | enviados=1 | falhas=0`, com token do aparelho registrado em
`data/push_devices.json` (1 dispositivo, Android).

**O que separa os dois canais é o modo de falha:**

| | FCM (APK) | ntfy local |
|---|---|---|
| Caminho | od-core → fcm.googleapis.com → Google → celular | od-core → container → LAN → celular |
| Precisa de internet | **sim** (servidor E celular) | **não** |
| Fora de casa | sim | não (só LAN) |
| Bateria/bonus | zero (push do sistema) | app próprio + isenção de bateria |
| Servidor cai | morre | **morre também** (container mora nele) |

**Conclusão técnica:** são **complementares** — FCM é o canal principal
(funciona em qualquer lugar com internet) e ntfy é a via LAN que sobrevive à
queda do link (foi exatamente o motivo da entrega: "Telegram morre com a
internet"). O caso que **nenhum** dos dois cobre (servidor desligado) é o
item nº 1 da lista de pendências: segundo nó em outro aparelho.

**Nenhuma mudança de código neste turno** — pergunta respondida com medição.

## 25. Pendência nº 2 fechada: reteste do 7B em Q3_K_M / -c 4096 (17h1x)

**Pedido:** "vamos ao próximo" → nº 2 da `docs/PENDENCIAS.md` (regra 27).

**Método (reprodução fiel do de 12/11):** script recriado em
`/tmp/opencode/bench_llm.py` — system prompt real `build_identity_prompt('drakon')`
(3.309 chars), as mesmas 6 perguntas, `max_tokens=400`, flags do `od-llm`
(temp 0,7, top_p 0,9, repeat 1,15, `-t 4`, `--parallel 1`), endpoint 8081.
Máquina limpa: migração de Filmes **pausada durante as 3 rodadas** (parada no
descanso, sem encode rodando), `ffmpeg` 0. Modelo novo baixado: `Q3_K_M`
**3,81 GB** do repo `bartowski` (o oficial Qwen não tem Q3 — `Entry not found`).

**Números (mesma sessão, mesmo script):**

| | 3B (produção) | 7B Q4_K_M -c4096 | 7B **Q3_K_M -c4096** |
|---|---|---|---|
| p50 | 44,00 s | 73,94 s (1,68×) | **54,07 s (1,23×) ✅** |
| pior | 98,5 s | 170,0 s | 181,9 s |
| tok/s | 6,01 | 2,95 | 3,09 |
| acertos | 6/6 | 5/6 | 5/6 |
| RAM livre | 3,6 GiB | 3,0 GiB | **3,9 GiB** |

**Critério combinado (≤2×) PASSOU — 1,23×** (em 12/11 tinha dado 3,70×).

**Pegadinhas honestas:** (a) o p50 de 16,26 s de 12/11 vs 44,00 s de hoje é
**do mesmo 3B** — meu script gerou 299 tok/resp contra ~121 de lá; só as
razões do mesmo dia valem; (b) o critério de acertos foi **reconstruído** (o
script original morreu em `/tmp` não versionado) — 6/6 ≠ 3/6 de 12/11;
(c) **Q6 (água em emergência) os dois 7B RECUSARAM** hoje e acertaram em
12/11 — os 7B erram por segurança, o 3B responde alucinando ("filtro de sopas").

**Produção intocada:** `od-llm` de volta com o 3B (MainPID 1476643,
NRestarts=0, health ok) e migração recriada (ativa, encode 17h29). Registro em
CHANGELOG 9ª parte, `IAS_DISPONIVEIS` §5, TODO (checkbox + tabela nº 18),
`PENDENCIAS` nº 2. **Promoção do 7B fica para o dono decidir.**

### 25.1 — Dono decide: manter o 3B (17h4x)

Escolha: *"Manter o 3B e ir para a próxima"* — o critério de velocidade passou
(1,23×) mas a produção **segue no 3B**; o `Q3_K_M` (3,81 GB) fica em disco
pronto para trocar a qualquer momento. Próxima tarefa na sequência da regra 27:
**pendência nº 4 — APK: foto da peça → identificar → cadastrar no Homebox**.

## 26. Pendência nº 4 levantada: contrato do Homebox e visão do Gemini medidos (18h0x)

Exploração completa (subagente) + **duas provas ao vivo** antes de escrever
código (regra 5):

**1. Contrato de anexo do Homebox (swagger do container, 67 rotas):**
`POST /v1/entities/{id}/attachments` — **`multipart/form-data`**, campos
`file` (obrigatório) + `name` (obrigatório, com extensão) + `type` e `primary`
(opcionais). Nunca usado no código (`_chamada` só faz JSON → o transporte de
`integrations/homebox.py` precisa de extensão) nem nos testes. Existe também
`GET/PUT/DELETE .../attachments/{attachment_id}` e `/attachments/external`.

**2. Visão do Gemini pela rota OpenAI-compat:** **FUNCIONA** — imagem em
`image_url` base64 → HTTP **200 em 5,6 s** com `gemini-3-flash-preview`
(descreveu a foto da webcam: "ferramentas elétricas amarelas…" — acerto).
Duas pegadinhas medidas: (a) a chave precisa ser extraída **sem aspas** do
`.env` (com aspas → 400 `Please pass a valid API key` — a MESMA pegadinha do
ntfy); (b) `max_tokens=100**` devolve **conteúdo vazio** (`completion_tokens: 0`
— o thinking do Gemini 3 come o orçamento); com **≥1000** responde normal.
Cota free tier 20 req/dia (registrada em 12/11) — 1 req por foto cabe.

**Gaps confirmados (explorador):** `core/llm.py` é texto puro (nenhum provider
aceita imagem); `server.py` sem multipart e sem rota de imagem para o chat;
APK **sem** `image_picker`/câmera (só `mobile_scanner`); `homebox_criar` sem
foto; `homebox_criar` **sem confirmação de 2 passos** (padrões prontos:
Padrão B `_write_confirm_check` / Padrão C `confirm:true` em `/executa`).
Base que já existe: `POST /admin/registry/{public_id}/photo` (JSON base64, o
painel do site já reduz a imagem no navegador) e o precedente de upload do
APK: `POST /transcribe` com `audio_b64`.

---

## §27 — Pendência nº 4, Fase A do servidor: foto da peça vira proposta no Homebox (08/12, ~20h55)

O dono aprovou o desenho (*"Sim, implementar a Fase A (Recomendado)"*) e a
Fase A foi implementada por inteiro, na ordem combinada:

1. **`core/vision_peca.py` (novo)** — `identificar_peca()` chama o Gemini
   (`gemini-3-flash-preview`) pela **porta OpenAI-compat do `core/llm.py`**
   com prompt que exige JSON puro (nome/tipo/fabricante/modelo/descrição/
   confiança, *"nunca invente marca/modelo não visível"*). A foto bruta fica
   em `data/homebox_fotos/<token>` (**TTL 1 h**, teto de 20, limpeza a cada
   gravação) e o token só é lido depois de casar com `^[0-9a-f]{32}$` —
   nunca se concatena entrada do usuário num path. Disjuntor próprio
   (`vision_peca`): **429 de cota abre o circuito na hora** (free tier
   20 req/dia), falha de rede é 5xx honesto. **Duas pegadinhas medidas:**
   chave do `.env` **sem aspas** (com aspas → 400 `Please pass a valid API
   key` — a mesma do ntfy) e `max_tokens ≥ 1000` (com 100 o conteúdo vem
   **vazio**, `completion_tokens: 0` — o thinking do Gemini 3 come o
   orçamento).
2. **`POST /homebox/identifica`** — rota nova (admin, a mesma
   chave/sessão do APK): recebe `image_b64` (base64 ou data URI) e devolve
   `{foto_token, proposta, modelo, latencia_s, ttl_s}`. **Só enxerga**: nunca
   toca no Homebox; input ruim → 400 tipado, modelo/rede/cota →
   422/429/501/502/503 honestos, sem proposta inventada.
3. **`HomeboxClient.anexar_arquivo()`** — a rota `POST
   /v1/entities/{id}/attachments` apurada no swagger virou código:
   `multipart/form-data` montado **à mão no stdlib** (`_corpo_multipart`;
   `_chamada` ganhou o modo `conteudo=`, mutuamente exclusivo com `payload`),
   `file` + `name` obrigatórios, filename sanitizado contra CR/LF. Era a
   única rota do Homebox sem uso no código.
4. **`homebox_criar` + `foto_token`** — com token a escrita vira **2 passos**
   (espelho do Padrão B do Google Drive): a 1ª chamada devolve
   `needs_confirmation` **sem gravar nada**; a repetição idêntica em 120 s
   cria **e anexa**, consumindo o token. Foto vencida é recusa **antes** de
   criar (`foto_ausente`); falha no anexo não desfaz a peça
   (`foto_anexada: false` + `foto_erro`); **sem token, o comportamento antigo
   fica intocado** — nenhum teste existente precisou mudar de comportamento.

**Provas:** gate completo **6478 passed / 24 skipped / 0 failed** (era 6433 →
**+45 novos**: `tests/test_vision_peca.py`, `tests/test_homebox_foto.py`,
`TestHomeboxIdentifica` + tabelas de rota 162 → 163 e flag de auth).
**Prova viva** pós-restart (MainPID 1683786, NRestarts=0): `POST` real com a
foto da webcam → **200 em 6,4 s**, proposta *"Martelo demolidor / Ferramenta
elétrica / confiança 0,8"* (as ferramentas amarelas da imagem), token de 32
hex + arquivo guardados; sem credencial → **401**; `/health` com **todos os
checks up**.

**Pendência nº 4 continua ABERTA** (regra 32): falta a **Fase B — APK**
(`image_picker`, tela do fluxo foto → proposta editável → confirmar, e
`od_api.dart` chamando as duas rotas). Registro: CHANGELOG 10ª parte, TODO §9,
PENDENCIAS nº 4, ATRIBUICOES, session.json.
