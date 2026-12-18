# Conversa com o dono — 18/12/2026

> Retomada após o encerramento de 16/12 (não houve trabalho em 17/12).
> Sessão iniciada por checkpoint (`iniciar/session.json` →
> `encerramento_2026_12_16_2309`), cuja nota dizia: *"Ao retomar:
> Verificar peca (/site/verificacao.html)"*.

## §1 — Verificação de autenticidade: fonte única no od.css (47ª parte, 09h10)

**Ordem:** fila do encerramento de 16/12 — **Verificar peça** era a
**última página do menu público em A-Z** (pendência nº 13). **Autor:**
OpenCode (MiMo).

**O que mudou (só estilo, estrutura intacta):**
- O `<style>` local inteiro da `site/verificacao.html` saiu para o bloco
  `.verificacao` do `site/od.css` (+184 linhas) — **escopado**, porque
  `.selo`, `.card`, `.campo` e `.busca` são nomes genéricos. Só ficam no
  HTML as 2 regras que as guardas do `test_api` exigem na página
  (`.wrap { max-width: 880px }` e `main.wrap { padding: 130px 24px 70px }`).
- `:root` local removido (Verde `#00D47E`/Âmbar/Vermelho já nascem no
  `:root` global com os mesmos valores).
- **9 `style=` inline → classes**: `.posse` (borda verde + código
  centrado), `.oculto` (os `display:none`) e `.passos` (`border:0;
  padding:0` — o `section` global do od.css impõe `padding: 80px 0;
  border-bottom`).
- **JS:** 12 pontos de `style.display = …` → `classList.add/remove
  ('oculto')`. Sobraram **0** `style=` na página.
- **Guarda nova:** `test_verificacao_sem_style_inline_e_estilo_no_od_css`.

**Provas:** diff auditado regra a regra (nada perdido — `.kicker` e
`.card .num` removidos por serem idênticos aos globais); `test_api` **248
passed** (+1); suíte completa `.venv` **6576 passed / 17 skipped** (286,10 s,
exit 0); Chrome headless 1360×900 em **3 estados** — inicial idêntico ao de
antes (migração invisível), `?posse=` (borda verde, código em
`rgb(0, 212, 126)`) e `?codigo=NV-SJ-2026-0001` (card real da peça "Anel
Abissal"). **Restart nenhum** (estáticos lidos do disco).

**Nota de medição:** a suíte em `python3` do sistema coleta 6553 e dá
6531/24; em `.venv` coleta 6593 e dá **6576/17** — os "6575/17" de 16/12
eram do `.venv` (medido com worktree em `f8465be`: coleta idêntica com e
sem as minhas mudanças). A casa usa `.venv/bin/python -m pytest`.

**Registros:** CHANGELOG 47ª (sem bump), TODO §9, PENDENCIAS nº 13,
`session.json` (`verificacao_fonte_unica_odcss_2026_12_18`),
`ATRIBUICOES.md`, esta transcrição, `txt.txt`, Telegram (junto com o
registro atrasado do menu A-Z de 16/12 — 36ª parte — que ficou sem
enviar).

**Estado:** menu público em A-Z **completo**. **Próxima só com ordem do
dono:** `avatares.html` aguardando ajustes dele, ou **fase 5** (os 5
`ecossistema-*`) sob ordem nova (regra 26).

---
