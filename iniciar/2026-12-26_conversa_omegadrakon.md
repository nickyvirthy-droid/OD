# Conversa com o Omega Drakon — 26/12/2026

> Registro da sessão (regras 3/4/23 de `iniciar/RULES.md`).

## §1 — HD principal: execução das escolhas A–H (Freebuff/Buffy, 22h05)

**Pedido:** o dono respondeu à lista A–H de 25/12:
- **A** — mover para Arquivos e apagar da HD principal (próximas gravações vão direto para Arquivos);
- **B** — mova os modelos;
- **C** — deixe onde está;
- **D** — limpar;
- **E** — apagar;
- **F** — mover e deixar preparado para enviar ao HD Externo;
- **G** — deixe como está;
- **H** — "você tem sudo sim", mas deixe preparado para envio a HD Externa.

**Feito:**
- **A** — snapshot do OpenCode (25G) movido de `~/.local/share/opencode/snapshot` para `/home/alex/Arquivos/opencode_snapshot`, com **symlink** no lugar original. Prova: `git count-objects` via symlink OK (7 packs, 12.764 objetos).
- **B** — 4 modelos llama.cpp frios movidos (14,7G) para `/home/alex/Arquivos/llama.cpp/models`: `gemma-4-E4B-it-Q4_K_M` (4,7G), `qwen2.5-3b-instruct-q4_k_m` (2,0G), `Qwen2.5-Coder-7B-Instruct-Q3_K_M` (3,6G), `qwen2.5-coder-7b-instruct-q4_k_m` (4,4G). Ficaram na principal o `qwen2.5-coder-3b-instruct-q4_k_m` (em uso pelo od-llm) e o `Qwen2.5-0.5B` (469M).
- **C** — OpenClaude-Portable-main (9,1G): **intacto**.
- **D** — caches limpos: `~/.cache/pip` (6,3G), `~/.gradle` (4,6G), `~/.npm` (3,7G); pastas recriadas vazias.
- **E** — `/tmp/site_backup_reorg` (3,0G) apagado.
- **F** — 6 tar.gz de `backups/auto` (2,1G) e 4 de `backups/auto-capturas` (4,6G) movidos para `/home/alex/Arquivos/para_hd_externa/`; pastas originais ficaram vazias para os próximos backups. `LEIA-ME.txt` com origem, destino sugerido (`HD_Backups/Servidor/`) e instrução de montagem.
- **G** — ZIM 26G: **intacto**.
- **H** — `/var/backups/od-midia-2026-12-07` (4,4G) movido com sudo (`SUDO_PASSWORD` do `.env` por pipe, nunca impresso) para `/home/alex/Arquivos/para_hd_externa/od-midia-2026-12-07`; `chown -R alex:alex`.

**Prova:** `df` antes: `/` 198G usados / 23G livres (90%), Arquivos 357G usados (42%). Depois: `/` 131G usados / **90G livres (60%)**, Arquivos 407G usados / 463G livres (47%) = **~67G liberados** na principal. `od-core` e `od-llm` active; `/health` 401 sem chave (normal); `/var/backups/od-midia` removido; `/tmp/site_backup_reorg` ausente; caches 4K; `para_hd_externa` = backups_auto 2,1G + backups_auto-capturas 4,6G + od-midia-2026-12-07 4,4G + LEIA-ME.

**Registro:** `iniciar/session.json` (`execucao_transferencias_hd_principal_2026_12_26`), esta transcrição, `txt.txt`, Telegram.

## §2 — Backups automáticos redirecionados para a HD Arquivos (Freebuff/Buffy, 22h20)

**Pedido (followup):** *"Redirecione os próximos backups automáticos (diário e capturas) para a HD Arquivos, como foi feito no snapshot do OpenCode."*

**Feito:** as pastas `backups/auto` e `backups/auto-capturas` (vazias desde a limpeza de §1) foram movidas para `/home/alex/Arquivos/backups/` (permissão 700) e viraram **symlinks** nos caminhos originais. O od-core usa caminhos relativos (`WorkingDirectory=/home/alex/OmegaDrakon`, `RAIZ_PADRAO = backups/auto` em `core/backup.py`, `raiz/backups/auto` no `core/offsite.py`) e resolve pelo symlink **sem restart**. O guardrail de espaço livre passa a medir a HD Arquivos (463G livres). `backup_externo/excluir.txt` ganhou `auto` e `auto-capturas`: os symlinks não devem ir para o NTFS da HD externa (o verificador já ignora symlinks; o envio para a HD externa é manual por `Arquivos/para_hd_externa`).

**Prova:** `backups/auto -> /home/alex/Arquivos/backups/auto` e `backups/auto-capturas -> /home/alex/Arquivos/backups/auto-capturas`; escrita pelo caminho relativo do serviço (`cd /home/alex/OmegaDrakon; echo teste > backups/auto/.teste`) apareceu em `/home/alex/Arquivos/backups/auto` (arquivo apagado em seguida); permissões 700; `od-core` active; `df` Arquivos 463G livres. Testes: `tests/test_backup.py` + `tests/test_offsite.py` = 113 passed; `tests/test_verificar_backup_externo.py` = 20 passed.

**Não feito:** nenhum backup real foi disparado fora do horário (diário 03:00, capturas semanal 04:00) — a próxima rodada gravará na HD Arquivos. Confirmar o primeiro diário em 27/12 03:00 em `/home/alex/Arquivos/backups/auto`.

**Registro:** `iniciar/session.json` (`backups_automaticos_para_hd_arquivos_2026_12_26`), esta transcrição, `txt.txt`, Telegram.
