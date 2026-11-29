# AUDITORIA DE USO — o que roda sem ninguém do outro lado (28/11/2026)

> **Pergunta do dono:** *"se uma coisa não está sendo usada ela precisa estar
> funcionando? a primeira ideia que me veio na cabeça é a rádio tocando sem
> ouvintes, deve ter mais coisas."*
>
> **Método:** medição só-leitura no servidor (`systemctl`, `docker ps/stats/
> logs --since 48h`, `ss`, `ps`, `journalctl`, API pública do Azuracast).
> Nada foi parado, removido ou reconfigurado.

## A resposta curta

**Não.** "Estar funcionando" não é objetivo — é custo. Um componente sem uso tem
três destinos honestos: **usar** (dar a ele um consumidor), **estacionar**
(parar e deixar o comando de subir documentado) ou **remover**. O que não se
justifica é pagar CPU, RAM e superfície de porta 24 h por dia para um serviço
que ninguém consulta — nem o contrário: apagar uma capacidade que só é usada em
emergência (o LLM local é o "sem internet").

Por isso a classificação abaixo separa três coisas que parecem iguais:

| Classe | Exemplo | Precisa estar funcionando? |
|---|---|---|
| **Suplente** | `llama-server` local | **Sim** — o valor é justamente funcionar quando o resto falta. Mas precisa ser **provado** de tempos em tempos, senão é fé. |
| **Serviço de ouvintes** | Azuracast / liquidsoap | **Não**, se não há ouvinte: aí é só custo. |
| **Infra ociosa** | os 8 containers de ferramentas | **Não** enquanto ninguém usa; estacionar é mais barato que manter aquecido. |

## O que foi medido (48 h, até 28/11 ~17:30)

| Componente | Rodando? | Evidência de uso | Custo | Veredito |
|---|---|---|---|---|
| **Azuracast + liquidsoap** (rádio "Nicky") | sim, 2 dias | API `nowplaying`: **listeners current = 0**; nenhuma linha de ouvinte em 48 h | **8,7 % de CPU contínuo** (encode 192 kbps MP3) + container | **O caso mais claro:** toca para ninguém. Usar de verdade ou desligar. |
| **od-core** (o próprio assistente) | sim, 23 h de uptime | **2 mensagens em 48 h**, ambas `action_intent` em 26/11 17:20/17:24 | ~300 MB RSS | Não é "sem uso" por defeito — é o assistente esperando o dono. Manter. |
| **llama-server** (3B local) | sim | **0 chamadas** no período | 0,1 % CPU, ocioso | **Suplente:** manter, mas com prova periódica (hoje ninguém verifica se ainda sobe). |
| **od-homebox** | sim | 11.492 healthchecks vs 5.754 linhas — todas `GET /` e `/api/v1/status`; **banco sem escrita desde 26/11 05:35** | 21 MB | Inventário já cadastrado; uso é esporádico por natureza. Manter. |
| **od-flatnotes, od-it-tools, od-cyberchef** | sim | **2.877 linhas ≈ 1 healthcheck/minuto**; nenhuma outra rota | ~19 MB somados | **Ociosos.** Estacionar (subir sob demanda). |
| **od-kiwix** | sim | sem log de acesso; responde 200 | 3,4 MB | Barato, mas só é usado por action de admin. Estacionar ou manter com uso declarado. |
| **od-vaultwarden** | sim | **0 linhas em 48 h** | 11 MB | Se o cofre é usado pelo navegador, o log não prova — **confirmar com o dono** antes de mexer. |
| **od-calibre-web, od-filebrowser** | sim | **0 linhas em 48 h** | 45 MB | Idem: sem log de acesso não se afirma uso nem desuso. |
| **od-stirling-pdf** | sim | 298 linhas (healthcheck) | 391 MB | Peso alto para uso esporádico → candidato a subir sob demanda. |
| **od-io-probe.timer** | a cada 5 min | `data/io_monitor.json` é lido pelo `/health` (launcher) | desprezível | **Tem consumidor.** Manter. |
| **od-os-updater.timer** | semanal | rodou 26/11 (67 pacotes) | desprezível | Manter. |

### Limites desta medição (honestidade)

- **Log ausente ≠ uso zero.** Kiwix, Vaultwarden, Calibre e Filebrowser não
  registram acesso por padrão; "0 linhas" só prova que não houve erro/escrita,
  não que ninguém abriu. Os três com 2.877 linhas provam o contrário: eram
  healthchecks disfarçados de atividade.
- Contagem de CPU do liquidsoap é do `ps` (média desde o start), não instantânea.
- A rádio é a única em que o uso é medido **de dentro do próprio serviço**
  (`listeners.current = 0`) — por isso é a conclusão mais firme.

## Decisões que ficam abertas (do dono)

1. **Rádio:** desligar Azuracast e liquidsoap (libera ~8,7 % de CPU) **ou** dar
   uso real à estação. Enquanto ninguém ouve, ela é o exemplo perfeito de
   "funcionando sem precisar".
2. **Ferramentas ociosas** (flatnotes, it-tools, cyberchef, stirling): manter
   aquecidas, estacionar com `docker compose --profile`/subida sob demanda, ou
   remover? Estacionar é reversível e barato.
3. **Suplentes** (llama local, kiwix): manter funcionando, mas com **prova
   periódica** — um teste que sobe/consulta e falha alto, em vez de confiar no
   `Up 2 days`.
4. **Vaultwarden/Calibre/Filebrowser:** confirmar se são usados pelo navegador;
   sem isso, nenhuma mudança.

## Seguimento 28/11 — "acordar sozinha quando aparecer um ouvinte?"

**Pergunta do dono:** *"se desligar a rádio, quando aparecer um ouvinte ela volta
na hora e quando ficar zero ouvintes volta a dormir?"*

### Resposta curta: não existe de graça

Nem Icecast nem Azuracast sabem "acordar porque alguém tentou ouvir". O ouvinte
conecta num *mount* que precisa **já existir**; com os containers parados a porta
`8600` simplesmente **recusa** a conexão, e o player mostra erro (não há fila de
espera). Medido no servidor: a estação (`nicky`, `icecast` + `liquidsoap`) tem
`is_online: true` com `listeners.current = 0`, e o `liquidsoap` **codifica sempre**
— 8,7 % de CPU mesmo sem ninguém do outro lado. É o AutoDJ: ele não tem modo
"só quando houver ouvinte".

Duas saídas honestas:

| Saída | O que exige | Custo | Consequência |
|---|---|---|---|
| **Porteiro** (dormir + acordar) | Um processo sempre no ar (~poucos MB) que recebe o clique, sobe o Azuracast, espera a estação ficar online e **redireciona** para o stream; um *timer* para depois de N minutos com 0 ouvintes | ~40 linhas + 3 testes; **espera no primeiro ouvinte** (partida fria do container + MariaDB + liquidsoap: estimo 30–90 s, **não medido** — só se mede acordando) | Quem usa **link direto** (`:8600`, VLC, caixa de som, carro) perde: o link só funciona depois que alguém acorda pelo painel. Player que dá timeout não tenta de novo sozinho. Faixa começa no meio (AutoDJ) |
| **Desligada + 1 comando** | Nada | 0 MB, 0 % CPU; sobe em ~30–90 s quando o dono mandar | Ninguém ouve por acidente; nenhum código novo |

O ganho do porteiro é ~**11,6 % de CPU e 356 MiB** (medido agora com
`docker stats`: `azuracast` 11,56 % / 355,8 MiB, dos quais ~8,7 % é `liquidsoap`).
O custo é esperar a partida fria e explicar que o link direto deixa de ser
"sempre no ar". Para rádio de uso esporádico, **desligada + comando** entrega o
mesmo alívio sem a mentira de um link que às vezes responde.

## Custo medido da rádio e uso real (28/11 ~22:0x)

O dono pediu para analisar melhor antes de decidir: *"se desligar e religar a
rádio consumir os mesmos recursos, deixar ligado seria a melhor opção"*.

### Custo contínuo (medido, não estimado)

| Medida | Valor | Como |
|---|---|---|
| CPU do container | **10,22 CPU-s em 60 s** = **17,0 % de 1 núcleo** = **4,3 % dos 4 núcleos** | `cpu.stat` do cgroup, delta de 60 s |
| Soma por processo | **10,75 % de 1 núcleo**: `liquidsoap` 8,85 · `valkey` 0,50 · `centrifugo` 0,45 · `icecast` 0,30 · `mariadb` 0,25 · `php` 0,20 | `/proc/<pid>/stat`, delta de 20 s |
| Acumulado | **12,66 CPU-h em 2,8 dias** ≈ **4,5 CPU-h/dia** | `cpu.stat` desde o start |
| RAM | **355,8 MiB** de 7,66 GiB (4,6 %) | `docker stats` |
| Máquina inteira | `busy 10,1 %` / `idle 89,9 %` (4 núcleos) | `/proc/stat`, delta de 20 s |
| **Energia** | **não medida** — `intel-rapl` exige root (`sudo -n` indisponível) | — |

Tradução: a rádio é **~27 % do que a máquina está fazendo agora**, mas só **~2,7 %
da capacidade total**. Em CPU-horas é 4,5/dia contra 96 disponíveis.

### Custo de ligar/desligar × custo de deixar ligada

A hipótese "ligar/religar consome o mesmo" **não se sustenta em CPU**: uma
partida de container custa dezenas de CPU-segundos; um dia tocando custa
**~16.200 CPU-s** (4,5 h). São ~3 ordens de grandeza. (A partida fria não foi
medida porque medir exigiria reiniciar a estação — e reiniciar exige ordem.)
O que realmente se paga ao desligar é **indisponibilidade**: link que não
responde e ouvinte que desiste, não joule.

### Uso real (log do Icecast, 27/10 → 28/11)

Não é "rádio tocando para ninguém": o `listeners.current = 0` é o estado normal
de uma rádio pessoal entre uma sessão e outra. Nos **22 dias** com registro:

| Origem | Sessões | Tráfego | Tempo estimado @192 kbps |
|---|---|---|---|
| `172.20.0.1` (o próprio servidor como cliente: painel/chat/radio-pro via tailnet, UA Edge no Windows + `Lavf` = ffmpeg) | 373 | 8,39 GB | ~97 h |
| `192.168.0.111` (celular na LAN) | 5 | 259 MB | ~2,7 h |
| `192.168.0.205` / `.250` | 4 | 0,5 MB | testes |

**15 dos 22 dias** tiveram pelo menos uma sessão; 8.650 MB servidos no total.
Contexto do dono (28/11): *"ainda estamos em desenvolvimento, logo tem poucos
usuários no sistema"* — ou seja, uso esporádico é o esperado, e a rádio
funcionando com 0 ouvintes entre sessões é **prontidão**, não desperdício.

### Recomendação revista

**Deixar ligada.** O custo é 2,7 % da máquina e a rádio é usada de verdade, por
surtos, inclusive pelo próprio painel. O porteiro (dormir/acordar no clique)
resolve um custo pequeno criando um problema grande: o primeiro ouvinte espera
a partida fria e o link direto deixa de responder. Se o objetivo for baixar CPU,
o caminho barato é **reduzir o bitrate de 192 para 128 kbps** (corta parte do
encode, ~1/3 do tráfego) — mudança de configuração, não de arquitetura.

## Estacionar: o que é, exatamente

Estacionar = **parar agora, guardar tudo, deixar a subida escrita**. Não é
remover: o container, a imagem e os dados (bind mounts em
`/home/alex/omegadrakon-tools/…`) ficam intactos. Como os 8 serviços são do
projeto compose `omegadrakon-tools` (`docker/tools-compose.yaml`), a parada é
reversível e cabe em duas linhas:

```bash
docker compose -f docker/tools-compose.yaml stop flatnotes it-tools cyberchef stirling-pdf
docker compose -f docker/tools-compose.yaml start flatnotes   # volta quando quiser
```

`restart: unless-stopped` **não** religa o que foi parado à mão — inclusive
depois de reboot. É por isso que `stop` basta (não precisa mexer em política).

### Candidatos, com o peso medido (28/11 ~19:4x, `docker stats --no-stream`)

| Serviço | RAM | Uso medido | Veredito |
|---|---|---|---|
| `od-stirling-pdf` | **396,6 MiB** | 298 linhas = healthcheck | **Maior ganho isolado.** Uso esporádico (juntar/OCR de PDF) — subir sob demanda |
| `od-flatnotes` | 14,4 MiB | 2.877 linhas = healthcheck | Ocioso, **mas é o único com código dentro do sistema**: `integrations/flatnotes.py` + 3 actions (`flatnotes_status/anota/busca`). Estacionado, elas respondem `flatnotes_indisponivel` (erro honesto, sem quebrar o boot) |
| `od-it-tools` | 2,1 MiB | idem | Ocioso e barato — estacionar é quase cosmético, mas é grátis |
| `od-cyberchef` | 2,0 MiB | idem | Idem |
| `od-kiwix` | 3,4 MiB | sem log de acesso; ação de admin + uso offline | **Suplente** (acervo offline) — se estacionar, precisa de prova periódica, não de fé |
| `od-homebox` | 23,5 MiB | inventário cadastrado | **Fica**: tem conteúdo do dono |
| `od-filebrowser` / `od-calibre-web` / `od-vaultwarden` | 14,0 / 29,8 / 9,8 MiB | sem log de acesso | **Não mexer sem confirmar** com o dono |

Soma dos quatro claramente ociosos: **~415 MiB** (o Stirling é 96 % disso).

## Consequência para o TODO

Isto muda a ordem do que "falta implementar": não se implementa robustez para
um subsistema que ninguém consome. Os itens de código que restam ganham uma
pergunta prévia — **quem usa isso?** — e os que só fazem um serviço ocioso
"funcionar melhor" (ex.: otimizar a rádio, empilhar features na UI) descem de
prioridade até a decisão de uso acima.
