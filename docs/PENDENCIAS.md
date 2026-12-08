# Pendências abertas — lista viva

> **Regra 32 (08/12/2026):** esta é a **lista canônica** de pendências, em ordem
> de antiguidade. Pedir "as pendências" **é ler este arquivo**, não refazer a
> pesquisa: a data de entrada foi medida **uma vez** (`git blame` das linhas
> `- [ ]` do `docs/ANALISE_SISTEMA_TODO.md`, HEAD `5da0135` + fechamentos
> seguintes) e a lista é **atualizada no mesmo turno** em que um item abre ou
> fecha. Não se recalcula o histórico inteiro a cada pergunta.
>
> **O que não entra aqui:** compra (regra 31 → `docs/COMPRAS.md`) e o que já
> foi fechado. O detalhe técnico de cada linha continua no TODO, seção indicada.

## Abertas (14)

| # | Entrou em | Pendência | Tipo | Onde está o detalhe |
|---|---|---|---|---|
| 1 | 12/11 | **Comunicação: segundo nó de verdade** — avisar quando o *servidor* cair (vigia em outro aparelho) e decidir o PWA offline, travado na falta de HTTPS na LAN. **Canal local `ntfy` ENTREGUE 08/12** (Telegram deixou de ser o único) e **trancado com auth no mesmo dia** (usuário/senha + token do `od-core`); rádio LoRa é compra condicionada | software | TODO §Continuidade |
| 2 | 12/11 | **IA local (reteste):** 7B em `Q3_K_M` ou `-c 4096`, repetir o benchmark e só promover se o p50 ficar perto de 2× o do 3B — **MEDIÇÃO FEITA 08/12: `Q3_K_M -c4096` p50 54,07 s = 1,23× o do 3B (critério PASSOU), RAM 3,9 GiB livres; DECIDIDO PELO DONO 08/12: manter o 3B (Q3 em disco, pronto)** | ~~medição~~ feita + decisão | TODO §Continuidade |
| 3 | 21/11 | **Inventário, próximo passo:** acrescentar ao Homebox o que entra da Fase Nicky (cabos, inversor, painel, casa 24 V) | software (depende do dono informar) | TODO §Inventário |
| 4 | 21/11 | **APK: foto da peça → identificar → cadastrar no Homebox** — **FASE A (servidor) ENTREGUE 08/12**: `POST /homebox/identifica` (Gemini vision → proposta + `foto_token`), `homebox_criar` em 2 passos com anexo (`anexar_arquivo`, multipart do swagger); gate 6478 (+45) e prova viva 200 em 6,4 s. **Falta a Fase B (APK: `image_picker`, tela, `od_api.dart`)** | software | TODO §9 |
| 5 | 21/11 | **Conexão com a Meta (WhatsApp Cloud API)** — código pronto, faltam credenciais no `.env` | credencial do dono | TODO §9 |
| 6 | 02/12 | **Stirling-pdf no auto-estacionar** — precisa ligar o access log do Jetty (recriar o container) | ordem do dono (estado externo) | TODO §9 |
| 7 | 02/12 | **App com todas as opções do site** — 3 sub-itens feitos, falta o dono dizer o que ainda falta | decisão do dono | TODO §9 |
| 8 | 07/12 | **Jellyfin: servidor de vídeos da casa** — bloqueado na definição das bibliotecas | decisão do dono | TODO §9 |
| 9 | 08/12 | **Chaves de API em claro em `analise/`** (`new 1.txt`, `nvidia.txt`, `OpenClaude-Portable.txt`) | segurança / decisão do dono | TODO §4 |
| 10 | 08/12 | **Documentos sigilosos fora do projeto** (laudo IC, comprovante IRRF) | decisão do dono | TODO §4 |
| 11 | 08/12 | **Binários Windows (458 MB)** — Bambu Studio, ADB/fastboot sem uso no Linux | decisão do dono | TODO §4 |
| 12 | 08/12 | **Pacote "Nicky Virthy" (8,8 MB)** — 15 `.docx` que duplicam o repo, mas trazem manual de marca/templates | decisão do dono | TODO §4 |
| 13 | 08/12 | **Sobras** — `converted.docx` vazio, entre outros | decisão do dono | TODO §4 |
| 14 | 08/12 | **Fan art Game of Thrones** — arte-final boa, decidir destino | decisão do dono | TODO §4 |

## Fechadas recentemente (para não reabrir por engano)

| Saiu em | Item | Como terminou |
|---|---|---|
| 08/12 | Bluetooth / PIN `0000` (11/11) | testado com o celular: falha antes do PIN + `hci0: hardware error 0x2d` → **compra** (`docs/COMPRAS.md` #1) |
| 08/12 | Backup fora da máquina (12/11) | software provado; falta mídia física → **compra** (`docs/COMPRAS.md` #3) |
| 08/12 | Nobreak com USB (12/11) | dono tem o Attiv 1500 VA em uso → **concluído** |
| 08/12 | Portas regeradas (item 12 da lista antiga) | `docs/PORTAS.md` medido em 08/12 |
| 08/12 | Sessão semanal / I1 / pools / VRAM | fechados por medição (ver TODO) |

## Como manter

1. **Fechou?** Remover da tabela e registrar na lista de "fechadas recentemente"
   com a data e o link do que resolveu.
2. **Abriu?** Entra com a data de hoje no fim da tabela (regra 27: novidade no
   fim, nunca na frente).
3. **Virou compra?** Sai daqui e entra em `docs/COMPRAS.md` (regra 31).
4. **Não recalcular:** a coluna "Entrou em" é histórica; só se mede de novo se
   houver suspeita concreta de erro na data.
