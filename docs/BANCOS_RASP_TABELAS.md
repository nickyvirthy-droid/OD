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
2. `pessoal.principal` — analisada; **credenciais (senha/chave/lembrete) movidas para o cofre do sistema e colunas limpas** por decisão do dono (19/12)
3. `biblia`: `versoes`, `livros`, `testamentos`, `autor`, `grupo`, `estudo`, `versiculos` (próxima: `biblia.versoes`)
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

---

## 3. Tabela 2 — `pessoal.principal`

**Para que servia (dono, 19/12):** `pessoal` é o **cadastro de pessoas** do
sistema antigo — os usuários do sistema, amigos, conhecidos, seres humanos
em geral. `auxiliar` eram **dicionários de tipos** usados para evitar
digitação livre (ex.: `auxiliar.sexo` = 0/F/M); por isso valores como `Ma`
em `pessoal.principal.sexo` são inválidos.

**No sistema atual:** as contas ficam em `public.users` (login próprio) e
são criadas pela página `/auth/register` do chat/site (ou
`POST /auth/register` com `username`, `email`, `password`); conta nova
nasce com papel `user` e o admin (`/admin`, seção "Contas") só lista,
troca senha, atribui `user`/`familia` e apaga. Não há importação de
`pessoal.principal`.

**Estrutura (19 linhas, ids 1–19):** `id` inteiro (identidade, PK), `nome`
varchar(100) obrigatório, `sexo` char(2), `nascimento` date, `email`
varchar(100) obrigatório e **único**, `cpf` varchar(12), `senha` varchar(100)
obrigatória, `lembrete` varchar(25), `situacao` smallint obrigatória,
`privilegio` varchar(1) obrigatório, `chave` varchar(10) obrigatória, `sangue`,
`religiao`, `escolaridade`, `bot` varchar(20) obrigatório, `alteradopor`
inteiro, `alteradoem`/`criadoem` timestamp, `criadopor` inteiro.
As outras **21 tabelas de `pessoal` estão vazias**. O MySQL original era
MyISAM, `latin1`, com `AUTO_INCREMENT=20`.

**Qualidade dos dados:**
- **E-mail:** 19/19 no formato básico, sem vazio e sem repetido.
- **CPF:** 11 sem CPF (8 nulos + 3 vazios); dos 8 preenchidos, só 1 tem 11
  dígitos. Os demais têm 1, 2, 3, 6 ou 12 caracteres — parecem lixo de teste.
  **Não é base confiável de CPF.**
- **Nascimento:** 15 nulos; 4 datas (anos 1903, 1911, 1976 e 2000). 1976 é o
  valor padrão da coluna no MySQL — pode ser preenchimento automático.
- **Sexo:** 8 nulos, 4 vazios, 2 `F`, 4 `M`, 1 `Ma` (fora do dicionário
  `auxiliar.sexo`: 0/F/M).
- **Religião, escolaridade, sangue:** em cada uma, 18 vazias e 1 com `0`.
- **Situação:** 1 em todos. **Privilégio:** um registro em cada nível 0–8 e
  10 no nível 9. **Bot:** `Nicky` em todos. **Alteradopor:** 0 em todos.
  **Criadopor:** nulo em 18; **criadoem:** nulo em 12 (7 preenchidos entre
  01/11/2018 e 01/12/2018); **alteradoem:** 25/11/2018 a 06/04/2019.
- **Lembrete:** vazio em 16, preenchido em 3.
- **Senhas antigas:** 17 com 32 caracteres hexadecimais (aspecto de MD5), 1
  com 3 e 1 com 8 caracteres. **Não servem para autenticar o OmegaDrakon e não
  devem ser reutilizadas.**

**Relações:** `exames` (Hemograma, Sangue, UrinaT1 — 20 resultados) aponta
para o id 1; `juridico.firma.responsavel` está vazio; os códigos `sexo`,
`religiao`, `escolaridade` e `sangue` usam `auxiliar.*`. Não há chave
estrangeira declarada.

**Compatibilidade com o sistema:**
- `public.users` (2 usuários): **0 e-mails em comum**; formato de senha
  diferente; não dá para mesclar login.
- `public.pessoas` (efetivo policial, 92): **0 nomes iguais** (comparação sem
  diferenciar maiúsculas e ignorando espaços).
- Sem chave em comum com nenhuma tabela do `public`.

**Risco:** dados pessoais sensíveis (nome, e-mail, CPF, nascimento, senhas
antigas). **Não expor em chat, LLM, site ou API pública.**

**Decisão do dono (19/12/2026):** *"salvar em outro lugar de outro jeito"* —
as credenciais saíram do banco e foram para o **cofre do sistema**
(Vaultwarden, conta de serviço), como 19 itens `LEGADO_PESSOAL_PRINCIPAL_01`
a `LEGADO_PESSOAL_PRINCIPAL_19` (id = número final; usuário = e-mail;
"senha" = hash antigo; nota = id, nome, `chave` e `lembrete`), via
`integrations.vault`. Depois, nas 19 linhas: `senha = ''`, `chave = ''`,
`lembrete = NULL` (conferido: 0 linhas com credencial). Dump anterior à
limpeza em `data/legado_cartao_drakon_2026-12-19/bancos_retirados/pessoal_2026-12-19.sql.gz`
(fora do Git, modo 600, as 22 tabelas do schema `pessoal`).

**Recomendação restante:** manter os demais dados só como arquivo morto no
banco (sem tela e sem consulta pública). Não importar para `users` nem
`pessoas`.

