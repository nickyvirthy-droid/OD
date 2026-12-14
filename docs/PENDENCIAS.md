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

> **Ordem de execução (13/12):** por antiguidade, com **duas exceções do
> dono**: nº 1 (vigia) e nº 5 (WhatsApp/Meta) vão **para o fim da fila** —
> as duas estão travadas em algo dele (senha do Facebook / outro aparelho).
> **nº 3 repactuada 10/12:** o **dono cadastra no Homebox quando a compra
> chegar** e o assistente verifica se dá para prosseguir.
> **nº 9 (12/12):** modo "uma página por vez" — home e menu lateral entregues;
> **nº 10–13 (13/12):** cores do sistema, menu alfabético, páginas órfãs,
> continuação uma-por-vez; **nº 14–17 (13/12):** tipos de usuário,
> auto-atualização, propostas de melhoria, filmes transformados.

| # | Entrou em | Pendência | Tipo | Onde está o detalhe |
|---|---|---|---|---|
| 3 | 21/11 | **Inventário, próximo passo:** acrescentar ao Homebox o que entra da Fase Nicky (cabos, inversor, painel, casa 24 V) | software (depende do dono informar) | TODO §Inventário |
| 7 | 02/12 | **App com todas as opções do site** — 3 sub-itens feitos, falta o dono dizer o que ainda falta | decisão do dono | TODO §9 |
| 8 | 07/12 | **Jellyfin: servidor de vídeos da casa** — bloqueado na definição das bibliotecas | decisão do dono | TODO §9 |
| 9 | 12/12 | **Site ainda confuso — modo "uma página por vez"** — home (index) **ENTREGUE 12/12** (4 grupos + duplicidades frase a frase, prévia aprovada) e **menu lateral reordenado** (âncoras da home na ordem da página, outras páginas abaixo; os rótulos de grupo saíram no mesmo turno por pedido dele — CHANGELOG 16ª+17ª+18ª); falta ele apontar a próxima e a fase 5 (`radio-pro` + 5 `ecossistema-*`) continua só com ordem dele | decisão do dono | TODO §9 (item "Site ainda confuso") |
| 10 | 13/12 | **Atualizar Site e APP com cores primárias e secundárias do sistema** — **SITE + PAINEL ENTREGUES 14/12** (tema fixo escuro sem botão, paleta canônica + secundárias em todas as páginas e nas 3 páginas do painel — CHANGELOG 19ª; `--sucesso` virou o Verde Sistema `#00D47E`, UM verde só); **falta o APP** (`app/lib/services/theme_service.dart` do Flutter ainda tem o ciclo claro/escuro — trocar sem recompilar o APK fica para quando ele quiser) | software | TODO §9 + `conhecimento/cores_sistema.md` |
| 11 | 13/12 | **Links do menu "Outras páginas" em ordem alfabética** — reorganizar painel ⋮ e barra lateral: itens fora das âncoras da home em A-Z | software | TODO §9 |
| 12 | 13/12 | **Verificar páginas órfãs** — nenhuma página HTML em `site/` sem entrada no MENU canônico (`site/od-nav.js`) e sem link no painel ⋮ / barra lateral | software | TODO §9 |
| 13 | 13/12 | **Seguir plano "uma página por vez"** — continuar fase 4: ele aponta a próxima página candidata (`historico`, `avatares`, `ecossistema-systems`, `radio-pro`); fase 5 (`radio-pro` + 5 `ecossistema-*`) só com ordem nova (regra 26) | decisão do dono | TODO §9 (item "Site ainda confuso") |
| 14 | 13/12 | **Documentar tipos de usuários do sistema** — listar papéis/permissões (ex.: `admin`, `user`, `guest`, `api`, `scheduler`, `radio_listener`); onde são definidos (`core/auth.py`, `core/security.py`, `storage/schema.sql`) | documentação | TODO §Segurança |
| 15 | 13/12 | **Verificar auto-atualização** — confirmar se `core/updater.py` / GitHub Actions / `docker compose pull && up -d` está funcionando; logs recentes de deploy automático | software | TODO §Continuidade |
| 16 | 13/12 | **Verificar proposta de melhorias** — conferir se pipeline de sugestões (`core/suggestions.py` ou similar) captura, versiona e apresenta propostas; se há fila de revisão do dono | software | TODO §DX |
| 17 | 13/12 | **Verificar se todos os filmes foram transformados** — checar `core/media_processor.py` / `integrations/jellyfin/` / `data/media/`: pipeline de transcodificação (H.265, legendas, metadados) concluído para todo o acervo | software | TODO §9 (Jellyfin) |
| 1 | 12/11 | **Comunicação: segundo nó de verdade** — avisar quando o *servidor* cair (vigia em outro aparelho) e decidir o PWA offline. **Canal local `ntfy` ENTREGUE 08/12** (Telegram deixou de ser o único) e **trancado com auth no mesmo dia**; rádio LoRa é compra condicionada. **FIM DA FILA por ordem do dono 10/12** — antes, servidor 100%; Rasp é a escolha (ESP vira sensor); **cadastro no Homebox feito pelo dono 10/12:** `NodeMCU ESP8266` + `Raspberry Pi 3 Model B` *(o "Raspberry Pi 4" era engano — removido, DELETE 204)*; PWA: Funnel do Tailscale já dá HTTPS (decisão: adiar) | software | TODO §Continuidade |
| 5 | 21/11 | **Conexão com a Meta (WhatsApp Cloud API)** — código pronto desde 21/11; app **OmegaDrakon criado 10/12** (App ID 1909348087168551, WhatsApp + Webhooks adicionados), verify token pronto e challenge 200 provado. **FIM DA FILA por ordem do dono 10/12** — travada na **senha do Facebook** para revelar o App secret (não achada em cofre nem no Google Gerenciador; caminhos: autofill do celular ou redefinir) e depois faltam os 3 valores no `.env` | credencial do dono | TODO §9 + `txt.txt` |

## Fechadas recentemente (para não reabrir por engano)

| Saiu em | Item | Como terminou |
|---|---|---|
| 11/12 | Stirling-pdf no auto-estacionar (02/12) | access log do Jetty **ligado no compose** (`/logs/access.log` com User-Agent) + `stirling-pdf` em `CANDIDATOS_PADRAO`; **2 defeitos corrigidos no próprio mecanismo** (janela no `start` zerando o relógio para sempre; healthcheck interno contando como uso) — `test_ociosidade.py` 40 passed, ensaio ao vivo `estacionada=True` — TODO §9 |
| 10/12 | Chaves de API em claro em `analise/` (08/12) | **3 chaves no cofre** (`CHAVE_NVIDIA_ANALISE_1/2` + `CHAVE_OPENROUTER_ANALISE_1` — a OpenRouter só existia no snapshot `od-2026-12-10_0354`), `.txt` apagados; **resta rotacionar** nas consoles (dono) — TODO §4 |
| 10/12 | Documentos sigilosos fora do projeto (08/12) | laudo + `converted.docx` (4 páginas escaneadas do mesmo laudo) + comprovante IRRF → `~/pendentes_para_hd/documentos_PM_analise_2026-12-10.zip`, destino **pasta PM no HD externo** — TODO §4 |
| 10/12 | Binários Windows 458 MB (08/12) | **~435 MB apagados** (Bambu Studio410 MB + ADB + platform-tools + UAD + XiaomiADB) — downloads públicos — TODO §4 |
| 10/12 | Pacote "Nicky Virthy" 8,8 MB (08/12) | 6 itens únicos → **`docs/marca/`** (versionados) + cópia compactada p/ Backup Externo; zip apagado — TODO §4 |
| 10/12 | Sobras da `analise/` (08/12) | `portas.txt`, recado de17/10, `Sem Parar.txt`, fonte do OpenClaude → `sobras_analise_2026-12-10.zip`; **pasta `analise/` zerada** — TODO §4 |
| 10/12 | Fan art Game of Thrones (08/12) | movida para **`Midia/3D/Laser/Projeti Artes/Game of Thrones/`** (arte para laser) — TODO §4 |
| 10/12 | IA local — reteste do 7B (12/11) | `Q3_K_M -c4096` medido 08/12: p50 54,07 s = **1,23×** o do 3B (critério ≤2× passou), RAM 3,9 GiB; **dono decidiu manter o 3B** (Q3 em disco, pronto) — CHANGELOG 9ª parte |
| 10/12 | APK: foto da peça → identificar → cadastrar no Homebox (21/11) | Fase A (servidor, 08/12) + **Fase B (APK) publicada 10/12** em `1.48.1+2092` — Flutter 305/0, gate 6478/0, CHANGELOG 10ª+11ª partes; **validado E2E no celular do dono 10/12** (2ª rodada: foto anexada de verdade, 0 ERR) |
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
