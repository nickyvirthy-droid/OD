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

## §2 — Legado só do dono + páginas de leitura dos documentos MD (Freebuff/Buffy, 11h20)

**Dono:** *"vamos ajustar a pagina legado. quam pode ver ela alem de mim já
que expoe caminhos do sistema. Aproveita e já gera as paginas para abrir os
arquivos MD, já que citou então quero ler"*.

**Quem via o /legado:** só o dono. No Postgres existem 2 contas — `alex`
(dono, `OD_OWNER_USERNAME`) e `teste` (papel `user`); papéis válidos no banco
são só `user` e `familia`, então ninguém além do dono tem papel `admin`.
Ainda assim o gate foi endurecido: `/legado` e `/legado/consolidado.md`
passam por `_dono_gate` (só `_is_owner_username`, sem passar pelo papel
`admin`, que `_role()` devolve também para chamada sem conta, como a chave de
operador). Anônimo → `/chat?next=...`; conta comum → `/site`; `X-API-Key` do
servidor → login (302).

**Páginas de MD:** `GET /legado/docs` (índice dos .md do projeto) e
`GET /legado/md/{file}` (documento renderizado em HTML com od.css + menu do
painel `site/admin.js`). Novo módulo `integrations/api/md_docs.py` (stdlib
puro): lista os .md de `docs`, `iniciar`, `conhecimento`, `knowledge`,
`agents`, `app`, `evals`, `runtime`, `site_admin`, `site`, `tools` e da raiz;
renderiza títulos, listas, tabelas, cercas de código, citações, negrito,
itálico, código inline e links (URL validada; texto escapado); trava de
path traversal (`resolve` + `is_relative_to` + rejeição de `..`/ocultos) e
cache por mtime.

**Links no Legado:** a visão geral ganhou o link "Abrir os documentos MD do
projeto"; §2 e §7 apontam para `/legado/md/docs/...` (OMEGADRAKON_SPEC,
VERSIONAMENTO, CHANGELOG, ANALISE_ECOSSISTEMA, REGRAS_DE_TRABALHO,
LEGADO_CONSOLIDADO); o `/legado/consolidado.md` continua. O `/chat` aceita
`next` começando por `/legado/` (volta ao documento depois do login).

**Prova:** `test_api` — PaginasInternasDoDono + LegadoFase4 + novo
`test_documentos_md_paginas_so_do_dono` = 11 passed; live após restart
(`systemctl --user restart od-core`, PID 3321631): health 200; anônimo 302
login em `/legado`, `/legado/docs`, `/legado/md/docs/LEGADO_CONSOLIDADO.md`
e `/legado/consolidado.md`; `X-API-Key` do servidor → 302 login. Não logado
como dono em navegador (sem Chrome no host): a conferência visual é do dono.

**Não feito:** sem bump; sem busca/filtro nos MD; sem link no menu lateral
para os MD; sem abrir os .md externos de `/home/alex/Legado` (fora do repo).

**Registro:** CHANGELOG 124ª, `iniciar/session.json`
(`legado_dono_e_docs_md_2026_12_29`), `iniciar/ATRIBUICOES.md` (29/12 11h20),
esta transcrição, `txt.txt`, Telegram, `docs/ANALISE_SISTEMA_TODO.md`
(3 sugestões no backlog).
