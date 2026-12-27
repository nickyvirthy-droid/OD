# Conversa com o Omega Drakon — 27/12/2026

> Registro da sessão (regras 3/4/23 de `iniciar/RULES.md`).

## §1 — Retomada "leia iniciar": estado verde e backup diário conferido (Freebuff/Buffy, 09h)

**Pedido:** o dono escreveu *"leia iniciar"* (regra 3). Sem pedido de mudança.

**Estado medido:**

- Versão **1.49.32**; **HEAD == `origin/master` == `1159ddd`**, árvore **limpa**
  (o último commit é o fechamento de 26/12).
- `od-core`, `od-llm`, `od-migracao-temp` e `od-vigia-do-pi` **active**;
  **0 units failed**.
- `/health` com `X-API-Key` → **200, `ok:true`, `status:up`**.
- Discos: principal **60%** (90G livres), **Arquivos 47%** (463G livres);
  a HD de mídia está montada em `/home/alex/Midia`.
- `/home/alex/analise` **vazia** (regra 22).
- `docs/PENDENCIAS.md`: **9 abertas**.
- `txt.txt` sem pedido novo (última linha = backups de 26/12 22h20).

**Próximo passo do checkpoint anterior — CONFIRMADO:** o primeiro backup
diário depois do redirecionamento gravou na HD Arquivos:
`/home/alex/Arquivos/backups/auto/od-2026-12-27_0304.tar.gz`
(**157 MB, 03:04 de 27/12**). A lista do tar abre (`tar tzf` →
`.env`, `data/...`). `auto-capturas/` segue vazio até o semanal de domingo
04:00 (próximo 03/01).

**Nada alterado** em código: só leitura, medição e registro.

**Registro:** `iniciar/session.json` (`retomada_2026_12_27`),
`iniciar/ATRIBUICOES.md`, esta transcrição.

## §2 — Reboot 03h26, off-site de 4 partes e dedupe do backup diário restaurado (Freebuff/Buffy, 03h50)

**Pedidos do dono:** *"acabei de receber uma mensagem de off-site divergente"*
e *"backup diario esta seguindo a regra de só gravar se houver alterações?"*.

**Medido:**
- Reboot 03:26 (kernel 6.8.0-155 → 163, auto-update); `od-core` PID 1172
  às 03:27:30, tudo ativo, `/health` 200/ok/up.
- Off-site: `od-2026-12-27_0304.tar.gz` enviado uma vez às 03:28:21 em
  **4 partes** (catch-up do loop); sha do estado == sha do arquivo.
- Dumps 26/12 × 27/12: **idênticos** exceto o token aleatório
  `\restrict`/`\unrestrict` do pg_dump 16.10+ → o dedupe "diário só se
  mudou" nunca disparava; o tar crescia ~19 MB/dia (80 → 157 MB).

**Corrigido (regra 25):** `_SemRestrict` em `runtime/pg_dump_diario.py`
+ 3 testes em `tests/test_pg_dump_diario.py`. 99 passed; prova real sha256
`bb70c419e7850d46` em 2 execuções seguidas.

**Trabalho parcial de origem desconhecida na árvore:** `site/admin.js`
(menu adm em nova aba), `tests/test_api.py` (guarda) e reformat de
`iniciar/session.json` — não revertido nem commitado; registrado em
`iniciar/ATRIBUICOES.md`.
