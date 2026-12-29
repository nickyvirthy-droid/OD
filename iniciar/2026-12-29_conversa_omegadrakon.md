# Conversa com o Omega Drakon — 29/12/2026

> Registro da sessão (regras 3/4/23 de `iniciar/RULES.md`).

## §1 — Marketplace: plugin de exemplo publicado e prova do fluxo (Freebuff/Buffy, 09h15)

**Dono:** *"esse plugin vai agir onde, porque fica estranho um usuário instalar
qualquer cousa no servidor. As 132 Actions não são plugins? gere o exemplo
para eu ver como fica"*.

**Onde o plugin age:** instalado, vira uma **Action** no Action Registry do
servidor — o mesmo catálogo das 132 actions. O código fica em
`data/ferramentas/<id>.py` e a entrada em `data/ferramentas_catalogo.json`;
chamado pelo assistente (chat/Telegram) ou por `POST /executa`, com gate do
Security Layer e permissão `plugin.<id>`. Não instala pacote no sistema, não
cria serviço, não roda sozinho; só stdlib da allowlist (sem escrita em
disco, sem comando destrutivo).

**Quem instala/publica:** só o dono (admin). `POST /admin/marketplace/*`
exigem `_require_admin`; a página `/marketplace` tem `_legado_admin_gate`.
Conta comum (`user`/`familia`) recebe 403 ou redirect. A assinatura Ed25519
hoje garante integridade (manifesto não alterado), não identidade: a chave
pública vai junto; quem barra terceiro é o gate de admin.

**As 132 Actions não são plugins:** são o catálogo nativo fixo de
`tools/actions/actions.py` (`GET /actions` → 132). Plugin do Marketplace (e
ferramenta do `/gerar`) é extensão nova que entra no MESMO registry;
instalado acrescenta uma Action (132 → 133).

**Exemplo publicado:** `util.resumo_texto` v1.0.0 ("Resumo de texto",
categoria utilidades, tags texto/resumo/exemplo, função `resumo_texto`,
imports `re` e `collections`), assinado Ed25519 e publicado via
`POST /admin/marketplace/publicar` em `data/marketplace_catalogo.json`.
Recebe `texto` e devolve palavras, caracteres, frases, únicas e as 5
palavras mais comuns.

**Prova viva:** `/actions` 132 → instalar pelo Marketplace → **133** com
`util.resumo_texto` → `POST /executa` (admin) devolveu `palavras: 8,
caracteres: 34, frases: 2, únicas: 6` → desinstalar → **132**. Estado final:
catálogo **1** (publicado), instalados **0** (o dono instala pela tela
`/marketplace`).

**Não feito:** sem bump, sem restart (dado em `data/`, fora do git); sem botão
"Publicar plugin" na página (não pedido agora).

**Registro:** CHANGELOG 123ª, `iniciar/session.json`
(`plugin_exemplo_marketplace_2026_12_29`), `iniciar/ATRIBUICOES.md`, esta
transcrição, `txt.txt`, Telegram.
