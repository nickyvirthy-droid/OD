# Bancos do cartão antigo — análise tabela por tabela (19/12/2026)

> Continuação de `docs/BANCOS_RASP_ANALISE.md`. Aqui vai **uma tabela por vez**,
> na ordem definida abaixo. Sem dados pessoais/clínicos em texto.

## 0. Compatibilidade com o schema `public` do sistema

Conferido em 19/12/2026 (~13h20) via `psql` (`OD_DB_URL`).

- **Nenhum nome de tabela se repete** entre o `public` (14 tabelas) e os 9
  schemas importados que ficaram no banco (99 tabelas; o schema `nicky` saiu
  para backup em 19/12).
- **Nenhuma chave estrangeira** liga legado e sistema.
- Tabelas do sistema (`public`): `assinaturas`, `conversation_messages`,
  `frases_passado`, `frases_proxima`, `intro_curiosidade`, `llm_cache`,
  `pessoas`, `registry_chat`, `registry_collections`, `registry_items`,
  `sessions`, `telegram_links`, `user_prefs`, `users`.

### Candidatas por conteúdo (não são iguais)

| Legado | Sistema | O que têm em comum | Por que não encaixa direto |
|---|---|---|---|
| `nicky.conversa` | `public.conversation_messages` | histórico de conversa | Legado: 1 linha por pergunta/resposta (`user` int, `pergunta`, `resposta`, `funcao`, `respondido`), **sem data**. Sistema: 1 linha por mensagem (`user_id` texto, `profile`, `role`, `content`, `ts`, `llm_used`). `nicky.conversa` está **vazia** (0 linhas); as conversas antigas estão em 126 arquivos `.log` (76 em `Alex/Nicky/conversa` e 50 em `Desenvolvimento/Nicky0/conversa`). |
| `pessoal.principal` | `public.users` | pessoas com e-mail/senha | `users` é o login do OmegaDrakon (`username`, `email`, `password_hash`, `role`, `api_key`; 2 usuários). Legado tem `nome`, `email`, `cpf`, `senha` (17 hashes de 32 caracteres, 1 de 3, 1 de 8 — não são do login atual) e `privilegio`; 19 pessoas. Não mesclar senhas nem usar para autenticar. |
| `pessoal.principal` | `public.pessoas` | lista de nomes | `pessoas` é o **efetivo policial** (92 registros; `posto`, `matricula`, `dv`, `viatura`, `unidade`, `fonte`). Legado é cadastro pessoal antigo (sem matrícula/viatura). Só dá para cruzar por nome, manualmente. |

Sem equivalente no sistema: `biblia`, `estacao`, `computador`, `exames`,
`juridico`, `veiculo`, `auxiliar`, `usuario`, e também `public.telegram_links`,
`public.registry_*`, `sessions`, `llm_cache`, `frases_*`, `assinaturas`,
`intro_curiosidade`, `user_prefs`.

## 1. Ordem escolhida

Primeiro as duas candidatas à compatibilidade, depois por valor de uso e
tamanho. Tabelas vazias são confirmadas quando o schema delas é alcançado.

1. `nicky.conversa` — analisada; **retirada para backup** por decisão do dono
2. `pessoal.principal` — próxima (compatível com `users`/`pessoas`)
3. `biblia`: `versoes`, `livros`, `testamentos`, `autor`, `grupo`, `estudo`, `versiculos`
4. `estacao.dados`
5. `computador.internet`
6. `exames`: `Hemograma`, `Sangue`, `UrinaT1`
7. `juridico`: `firma`, `anexo`, `contatoout`, `contatos`, `fone`, `observacoes`
8. `pessoal`: as 21 tabelas restantes (vazias)
9. `auxiliar`: as 50 tabelas de domínio (em ordem alfabética)
10. `usuario`: `ALEX PROJETI_bíblia`, `ALEX PROJETI_teste`
11. `veiculo`: 7 tabelas (vazias)

---

## 2. Tabela 1 — `nicky.conversa`

**Decisão do dono (19/12):** *"nicky conversa pode mandar para backup, não
vamos usar, era para o sistema antigo"*. **Feito:** dump compactado em
`data/legado_cartao_drakon_2026-12-19/bancos_retirados/nicky_2026-12-19.sql.gz`
(fora do Git), depois `DROP SCHEMA nicky CASCADE` no PostgreSQL. A tabela
estava vazia; os logs em arquivo não foram tocados. Total no banco: 9 schemas,
99 tabelas.

**Estrutura:** `id` inteiro (identidade, chave primária), `user` inteiro
obrigatório, `pergunta` texto obrigatório, `resposta` texto, `funcao` texto,
`respondido` varchar(1). **0 linhas.**

**Origem:** sobra de uma versão anterior do Nicky (chat por MQTT/banco). O
código do cartão (`Alex/Nicky/nicky.py`, `pacotes/util.py`) **não grava mais
nesta tabela**: grava arquivos `conversa/{usuario}_{AAAAMMDD}.log` no formato
`HH:MM:SS -->`, linha `usuario: pergunta|tradução`, linha
`Nicky: resposta|tradução`. Nenhum arquivo do projeto atual usa esse schema.

**Conversas antigas em arquivo** (fora do banco, originais preservados):

| Pasta | Arquivos | Período | Blocos pergunta/resposta | Rótulos de usuário |
|---|---:|---|---:|---|
| `Alex/Nicky/conversa` | 76 | 29/05/2022 a 01/07/2025 | 1.266 | 7 (ex.: `ALEX PROJETI`, `Celular`, `Computador`, `DRAKON`, `teste`) |
| `Desenvolvimento/Nicky0/conversa` | 50 | 02/03/2021 a 31/05/2022 | 305 | 7 (ex.: `Alex`, `Computador`, `DESCONHECIDO`, `teste`) |

Total: **126 arquivos**, 1.571 blocos (≈3.142 mensagens se separadas em
usuário/Nicky). O separador `|` guarda original e tradução; há linhas de teste
e repetição (AIML).

**Compatibilidade real:** só conceitual. `conversation_messages` hoje tem 382
mensagens (perfis `guardian`, `vox`, `athenae`; usuários `alex` 370 e `teste`
12; 29/09/2026 a 18/12/2026). Os logs antigos **não** foram importados para
lugar nenhum.

**Opções para o dono decidir:**
- (a) deixar `nicky.conversa` vazia e os logs como arquivo morto;
- (b) importar os 126 logs para `public.conversation_messages` (perfil
  `nicky`, `user_id` normalizado ex.: `alex`, 2 linhas por bloco, `ts` da data
  e hora do log) — atrapalha o histórico atual do chat se não filtrar por
  perfil;
- (c) importar para `nicky.conversa` (perde data/hora e o formato `|` não
  cabe bem em `pergunta`/`resposta`).

**Decidido pelo dono:** não usar. Schema retirado do banco para backup.
