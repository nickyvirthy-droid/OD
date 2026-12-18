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
## §2 — Fase 5: ecossistema-omega-drakon, navegação entre as 5 frentes (48ª parte, 09h45)

**Ordem do dono:** fase 5 (regra 26) — página `ecossistema-omega-drakon`
escolhida por ele; **diagnóstico mostrado antes de mudar** (padrão da fase)
e, na pergunta, ele escolheu a **opção B: "A + navegação entre as 5
frentes"**. **Autor:** OpenCode (MiMo).

**Diagnóstico (medido antes):** 0 `style=` e 0 `<style>` — a página já
nascia toda do `od.css`; rodapé/nav canônicos; dois achados: **(1)** o
gerador ainda emitia os 3 links do **Google Fonts** que a 40ª removeu das
páginas (as 5 diferiam do gerador só por isso — regenerar quebrava o site
offline, sem guarda); **(2)** o card `Ver o ecossistema` era um `<span>`
morto com cara de botão e as 5 frentes tinham **0 links entre si** (só a
home conectava o conjunto).

**O que mudou (opção B):**
- `tools/gerar_ecossistema.py`: template limpo (fontes externas fora),
  `montar()` extraída (fonte única do template) e `main()` passou a usá-la;
  constante `FRENTES` + `nav_frentes()` com a seção final `.frentes`
  (chips das 5, `aria-current="page"` na atual); card do corpo virou
  `<a class="card" href="/site#ecossistema">` com `.seta`.
- `site/od.css`: bloco `.frentes-nav` (chips no vocabulário `.tag`,
  Azul Elétrico único destaque) **com `position: static`** — a prova ao
  vivo achou que o seletor global `nav { position: fixed; z-index: 100 }`
  da barra capturava os chips e os jogava no topo da página.
- As 5 páginas regeneradas (+16 linhas de nav cada; omega-drakon + o card).

**Guardas novas:** `test_ecossistema_gerador_sincronizado_com_o_disco`
(disco == `montar()` byte a byte nas 5) e `test_ecossistema_frentes_se_
interlinkam` (5 × 4 irmãas + o reset de `position`).

**Provas:** `test_api` **250 passed** (+2); suíte completa `.venv`
**6578 passed / 17 skipped / 0 failed** (294,87 s); Chrome headless
1360×900 em `omega-drakon` e `systems`: card `VER O ECOSSISTEMA →`, seção
*As Cinco Frentes* com os 5 chips (atual `rgb(10, 10, 10)` sobre
`rgb(0, 136, 255)`, irmãs em azul). **Restart nenhum.**

**Registros:** CHANGELOG 48ª (sem bump), TODO §9, PENDENCIAS nº 13,
`session.json` (`fase5_ecossistema_omega_drakon_2026_12_18`),
`ATRIBUICOES.md`, esta transcrição, `txt.txt`, Telegram.

**Estado:** fase 5 em andamento — **faltam 4 `ecossistema-*` e
`radio-pro`, só com ordem dele** (regra 26); `avatares.html` segue
aguardando os ajustes dele.

---
