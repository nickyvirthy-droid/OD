# Bancos do cartão antigo — análise tabela por tabela (19/12/2026)

> Continuação de `docs/BANCOS_RASP_ANALISE.md`. Aqui vai **uma tabela por vez**,
> na ordem definida abaixo. Sem dados pessoais/clínicos em texto.

## 0. Compatibilidade com o schema `public` do sistema

Conferido em 19/12/2026 (~13h20) via `psql` (`OD_DB_URL`).

- **Nenhum nome de tabela se repete** entre o `public` (14 tabelas) e os 9
  schemas importados que ficaram no banco (99 tabelas; o schema `nicky` saiu
  para backup em 19/12).
- **Nenhuma chave estrangeira** liga legado e sistema.
- Tabelas do sistema em 19/12 (`public`, 14 tabelas): `assinaturas`,
  `conversation_messages`, `frases_passado`, `frases_proxima`,
  `intro_curiosidade`, `llm_cache`, `pessoas`, `registry_chat`,
  `registry_collections`, `registry_items`, `sessions`, `telegram_links`,
  `user_prefs`, `users`.
- **Em 20/12 o dono mandou unir as três bases de pessoas numa só:**
  `public.users` + `public.pessoas` + `pessoal.principal` → **`public.pessoas`**
  (seção 4). `users` e o schema `pessoal` foram para backup e saíram do banco;
  o `public` ficou com 13 tabelas.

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

> **Resolvido em 20/12:** as duas linhas de `pessoal.principal` acima (contra
> `public.users` e contra `public.pessoas`) terminaram com a união das três
> bases em `public.pessoas` — ver seção 4.

## 1. Ordem escolhida

Primeiro as duas candidatas à compatibilidade, depois por valor de uso e
tamanho. Tabelas vazias são confirmadas quando o schema delas é alcançado.

1. `nicky.conversa` — analisada; **retirada para backup** por decisão do dono
2. `pessoal.principal` — analisada; credenciais limpas em 19/12 e **unida com `public.users` e `public.pessoas` em `public.pessoas`** em 20/12 (originais em backup, fora do banco)
3. `biblia`: `versoes` (analisada), `livros` (analisada), `testamentos` (analisada), `autor` (analisada), `grupo` (analisada), `estudo` (analisada), `versiculos` (próxima: `biblia.versiculos`)
4. `estacao.dados`
5. `computador.internet`
6. `exames`: `Hemograma`, `Sangue`, `UrinaT1`
7. `juridico`: `firma`, `anexo`, `contatoout`, `contatos`, `fone`, `observacoes`
8. `pessoal`: as 21 tabelas restantes (vazias) — retiradas junto com o schema `pessoal` em 20/12 (backup)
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
as credenciais saíram do banco: nas 19 linhas, `senha = ''`, `chave = ''`,
`lembrete = NULL` (conferido: 0 linhas com credencial). Na 64ª parte, por
engano de entendimento, os 19 itens `LEGADO_PESSOAL_PRINCIPAL_01`…`_19`
foram criados no cofre do sistema (Vaultwarden, via `integrations.vault`).
**Correção em 20/12:** o dono disse que *"não era pra salvar as informações
no cofre"*; os 19 itens foram **removidos do cofre** (conferido: 0 restantes).
O hash antigo ficou só no dump pré-limpeza em
`data/legado_cartao_drakon_2026-12-19/bancos_retirados/pessoal_2026-12-19.sql.gz`
(fora do Git, modo 600, as 22 tabelas do schema `pessoal`).

**Decisão do dono (20/12/2026):** *"acho user, usuário, pessoal e pessoa é
sobre a mesma coisa"* e *"mescla tudo em uma única tabela principal, as
outras vão para backup"* — ver seção 4.

---

## 4. Decisão do dono (20/12/2026) — bases de pessoas unidas em `public.pessoas`

**Pedido:** *"mescla tudo em um uma única tabela principal, as outras vão
para backup"*; e *"não era pra salvar as informações no cofre"* (correção da
64ª parte). Feito em 20/12, com o `od-core` parado durante a migração e
reiniciado depois (`active`).

**Backups (fora do Git, modo 600):**
- `data/legado_cartao_drakon_2026-12-19/bancos_retirados/public_pessoas_users_2026-12-19.sql.gz`
  — `public.pessoas` (92 efetivo) e `public.users` (2 contas) de antes da união.
- `data/legado_cartao_drakon_2026-12-19/bancos_retirados/pessoal_2026-12-19.sql.gz`
  — schema `pessoal` (22 tabelas, 19 pessoas; dump anterior à limpeza das
  credenciais).

**Tabela principal: `public.pessoas` — 113 linhas, com a coluna `origem`:**

| `origem` | Linhas | Ids | Campos que vêm preenchidos |
|---|---:|---|---|
| `conta` | 2 | 1–2 | `nome` (= username), `username`, `email`, `password_hash`, `api_key`, `created_at`, `role` |
| `efetivo` | 92 | 3–94 | `nome`, `posto`, `matricula`, `dv`, `viatura`, `unidade`, `fonte`, `atualizado_em` |
| `pessoal` | 19 | 95–113 | `nome`, `sexo`, `nascimento`, `email`, `cpf`, `situacao`, `privilegio`, `sangue`, `religiao`, `escolaridade`, `bot`, `criadopor`, `criadoem`, `alteradopor`, `alteradoem` |

- Os campos das três bases viraram colunas opcionais da mesma tabela (o que
  não é daquela origem fica NULL). As colunas antigas `senha`, `chave` e
  `lembrete` estavam vazias e ficaram só no dump `pessoal_2026-12-19.sql.gz`.
- Índices únicos parciais: `username` (não nulo), `lower(email)` (não vazio)
  e `api_key` (não nulo); `id` com identidade a partir de 113.
- **Referências remapeadas** antes de retirar as tabelas antigas:
  `sessions.user_id` (25 linhas) e `user_prefs.user_id` (2) pelo username
  (`alex` 1→1, `teste` 5→2); `exames.*.nome` (20 linhas, 1→95);
  `juridico.firma.responsavel` (vazio, sem linha a alterar).
- **Retirados depois do backup:** `public.users`, a `public.pessoas` antiga e
  `DROP SCHEMA pessoal CASCADE` (22 tabelas). O `public` ficou com 13 tabelas;
  não existem mais `users` nem `pessoal` no banco.
- **Código:** `integrations/api/auth.py` e `integrations/api/server.py` passam
  a usar `pessoas`; `count()` e `list_users()` contam/listam só contas
  (`username IS NOT NULL`); `register()` grava `origem='conta'` e
  `nome=username`. `tests/test_auth.py` ajustado (125 testes passaram).
- **Prova:** consultas SQL após a migração — 2 `conta`, 92 `efetivo`,
  19 `pessoal`; 0 sessões ou preferências órfãs; `exames.Hemograma.nome` = 95
  (7 linhas); `UserStore` no PostgreSQL: 2 contas (`alex` id 1, `teste` id 2);
  `od-core` `active` após reinício.


## 5. Tabela 3 — `biblia.versoes` (20/12/2026)

**Estrutura:** `vrs_id` smallint (identidade, PK), `vrs_nome` varchar(50)
obrigatório. **14 linhas** — nenhuma outra coluna, nenhuma referência.

| id | Nome | Versículos | Livros | Vazios |
|---:|---|---:|---:|---:|
| 1 | 1993 - Almeida Revisada e Atualizada | 31.104 | 66 | 0 |
| 2 | 1969 - Almeida Revisada e Corrigida | 31.105 | 66 | 0 |
| 3 | 2009 - Almeida Revisada e Corrigida | 31.105 | 66 | 0 |
| 4 | 2017 - Nova Almeida Aualizada | 31.105 | 66 | 0 |
| 5 | 2000 - Nova Tradução na Linguagem de Hoje | 31.103 | 66 | **793** |
| 6 | Nova Versão Internacional | 31.105 | 66 | 0 |
| 7 | Nova Versão Transformadora | 31.105 | 66 | **1** |
| 8 | 1848 - Almeida Antiga | 31.102 | 66 | 0 |
| 9 | Almeida Recebida | 31.102 | 66 | 0 |
| 10 | King James Atualizada | 31.105 | 66 | 0 |
| 11 | Basic English Bible | 31.105 | 66 | 0 |
| 12 | New International Version | 31.102 | 66 | 0 |
| 13 | American Standard Version | 31.103 | 66 | 0 |
| 14 | **Omega Drakon** | **0** | 0 | 0 |

**O que isso diz:**

- **13 traduções completas** (66 livros cada: cânon protestante). O total
  esperado do cânon é 31.102; algumas versões têm 1 a 3 versículos a mais
  por diferença de divisão de versículos — só 5 livros variam (I Reis,
  João, II Coríntios, III João e Apocalipse, 1 versículo de diferença cada).
- **`Omega Drakon` (id 14) está vazia** — nenhum versículo gravado. É uma
  versão criada para o projeto; não há texto nela hoje.
- **Os 794 textos vazios** (medido em 19/12) se concentram em duas versões:
  **793 na NTLH (id 5)**, espalhados por 37 livros (Números 215, I Crônicas
  143, Neemias 94, Esdras 76, Jeremias 39, Ezequiel 28…), e **1 na NVT
  (id 7)** (Salmos 95:95 — numeração). As demais 11 versões não têm vazios.
  Vazio aqui é `ver_texto` em branco (não NULL — a coluna é NOT NULL).
- **2 duplicados de chave** (`versão + livro + capítulo + versículo`), ambos
  na **Basic English Bible (id 11)**: Salmos 76:1 (dois textos, 78 e 62
  caracteres) e João 1:38 (um texto de 168 caracteres + um de 1 caractere).
  Não há índice único para impedir; a PK é `ver_id`.
- **10 livros cadastrados sem nenhum versículo** em nenhuma versão:
  Tobias, Judite, I e II Macabeus, Sabedoria, Eclesiástico, Baruc, Oração
  de Manassés, III e IV Macabeus (deuterocanônicos, `liv_id` 67–76). O
  cadastro tem 76 livros; só 66 são usados.

**Decisão do dono (20/12/2026):** as **13 versões são traduções de vários
autores — não mexer** (nem nos vazios nem nos duplicados). A **versão 14
`Omega Drakon` é do dono**: foi criada justamente para resolver essas
divergências e já pode ter campos extras (trabalho em andamento dele; vai
precisar de ajuda no futuro). Nada foi alterado no banco. Próxima tabela:
`biblia.livros`.

**Requisito da versão 14 (dono, 20/12/2026):** *"os livros que possuem
campo a mais abrem campos que ficam vazios nos que não possuem. Minha versão
vai absorver todos e não ter campos vazios. Os campos são referências de
pesquisa."* Ou seja: a tabela é uma só para todos os livros, então um livro
com dados de pesquisa cria colunas que os outros deixam em branco. Na versão
14, todos os livros devem ter preenchidos todos os campos de referência de
pesquisa. O dono vai enviar fotos das bíblias físicas para mostrar quais
são esses campos e como aparecem.

Conferido no banco (20/12): `biblia.livros` tem 76 linhas e as colunas
`liv_data`, `liv_assunto`, `liv_tema` e `liv_proposito` existem para todas —
mas só 11 livros têm texto: Gênesis (data e assunto) e os 10
deuterocanônicos (ids 67–76, todos os 4 campos). Os outros 65 livros têm os
campos em branco. `biblia.estudo` tem 39 linhas, todas de Gênesis.

**Fotos das bíblias físicas (dono, 20/12/2026):** 3 fotos depositadas em
`/home/alex/analise` (pasta de absorção, agora fora do projeto). O que
mostram (só a estrutura; o conteúdo não foi copiado para o repo):

1. **Índice temático** (*"Ajuda com os problemas da vida"* / *"Orientação"*):
   ~35 assuntos (Aborto, Adultério, Paz, Perdão, Pornografia, Preocupado,
   Problema, Procurando Deus, Relacionamentos, Solidão, Suicídio, Tentação,
   Tentação Sexual, Traição de Amigos, Tristeza/Sofrimento, Vício, Ansiedade,
   Blasfêmia, Cobiça, Culpa, Depressão, Desejo Descontrolado, Desespero,
   Desonestidade, Dúvida, Embriaguez, Estresse, Fofoca, Guerra, Imoralidade
   Sexual, Insegurança, Justiça Própria, Medo, Mentira) — cada um com
   referências (livro cap:vers) e nº de página.
2. **Índice doutrinário numerado** (págs. 1652–1653): seções 5–13 (Céu;
   Comemoração/Missa; Criação; Cronologia; Cruz; Curas, Línguas; Diabo,
   Demônios; Ecumenismo; Espírito, Espiritismo), cada uma com subitens
   A/B/C e referências.
3. **Página de bíblia de estudo** (Gênesis 2, págs. 6–7): texto bíblico,
   notas de rodapé por versículo com referências cruzadas e explicações, e
   coluna de comentário versículo a versículo.

Isso mostra o que o dono chama de **referências de pesquisa**: índices por
assunto, índices doutrinários, notas de rodapé e comentário por versículo.
A **versão 14** deve absorver todos esses campos, em todos os livros, sem
campo vazio. As **13 versões existentes não serão tocadas** (confirmado pelo
dono em 20/12).

### Mapa da versão 14 — `Omega Drakon` (pedido do dono, 20/12/2026)

Levantado por SQL (`OD_DB_URL`) e pelo código do site antigo no cartão
(`data/legado_cartao_drakon_2026-12-19/var_www_html/html/app/biblia*.php`).
Nada foi alterado.

**O que existe hoje:**

- `biblia.versoes` tem **1 linha** para a 14 (`vrs_id=14`, `vrs_nome='Omega
  Drakon'`), e **0 versículos** em `biblia.versiculos`. Nenhuma tabela ou
  coluna do banco referencia `vrs_id=14` além de `ver_vrs_id`.
- **Não há campos extras no banco atual:** `biblia.versoes` tem só `vrs_id`
  e `vrs_nome`; `biblia.versiculos` tem só `ver_id`, `ver_vrs_id`,
  `ver_liv_id`, `ver_capitulo`, `ver_versiculo`, `ver_texto`.
- **Schema `biblia` completo (7 tabelas):** `autor` (1: Desconhecido),
  `grupo` (11, com 3 de apócrifos), `testamentos` (2), `estudo` (39 linhas,
  todas de Gênesis, sem coluna de versão), `livros` (76), `versiculos`
  (404.494) e `versoes` (14).
- **Onde podem estar os "campos a mais":** o site PHP antigo gravava por
  versículo em tabelas por livro com as colunas `capitulo`, `versiculo`,
  `texto`, `titulo`, `assunto`, `estudo` e `capver`
  (`biblia.php`/`bibliaatu.php`). Essas tabelas por livro **não existem**
  no banco importado (só as 7 acima). Ou seja, o desenho antigo previa
  título/assunto/estudo por versículo; o banco atual não tem isso.
- `usuario."ALEX PROJETI_bíblia"` e `usuario."ALEX PROJETI_teste"` estão
  vazias (colunas `id`, `lista`, `completo`, `prioridade`) — listas do app
  antigo, não guardam texto bíblico.

**Vazios da NTLH (id 5) — 793 posições:** todas as 793 têm a mesma
referência **com texto** em pelo menos outra versão (793/793). Ou seja, a
posição existe; é o texto da NTLH que está em branco. Não são só profetas:
são 37 livros (`gn, ex, lv, nm, dt, js, jz, rt, 1sm, 2sm, 1rs, 2rs, 1cr,
2cr, ed, ne, et, jó, sl, pv, ct, is, jr, ez, dn, jl, zc, mt, mc, lc, jo, at,
rm, 1co, 2co, hb, ap`), com concentração em Números (215; cap. 7 tem 72),
I Crônicas (143), Neemias (94; cap. 7 tem 53), Esdras (76; cap. 2 tem 53).
O vazio da NVT (id 7) é Salmos 95:95 (numeração). Não dá para concluir que
seja "autor que não considera o profeta": os textos existem nas outras 12.

**Os 10 livros sem versículo:** Tobias, Judite, I e II Macabeus (grupo 9 —
Históricos Apócrifos), Sabedoria e Eclesiástico (grupo 10 — Sapienciais
Apócrifos), Baruc (grupo 11 — Proféticos Apócrifos, `liv_id=73`), Oração de
Manassés (`liv_id=74`, cadastrado no grupo 1 — Pentateuco, provável engano
de cadastro) e III e IV Macabeus (grupo 9). Todos com `liv_tes_id=1`
(Antigo Testamento) e `liv_posicao` espalhada (40 a 232). Nenhuma das 13
traduções tem versículo desses 10 (todas são do cânon protestante, 66
livros).

---

## 6. Tabela 4 — `biblia.livros` (20/12/2026)

**Estrutura:** 12 colunas, todas obrigatórias (NOT NULL):

| Coluna | Tipo | Observação |
|---|---|---|
| `liv_id` | smallint | identidade, PK |
| `liv_tes_id` | smallint | testamento: 1 = Antigo (49 livros), 2 = Novo (27) |
| `liv_posicao` | smallint | posição dentro do testamento; único por (testamento, posição) |
| `liv_grp_id` | smallint | grupo (1 a 11; ver `biblia.grupo`) |
| `liv_aut_id` | smallint | autor; **todos os 76 = 1** ("Desconhecido"), campo sem uso |
| `liv_nome` | varchar(100) | único no banco |
| `liv_abreviado` | varchar(4) | 2 a 3 letras minúsculas, todos únicos |
| `liv_capitulos` | varchar(5) | **texto**, não número; vazio em 2 livros |
| `liv_data` | varchar(20) | texto livre (ex.: "1688 a.C.", "séculos II ou I a.C.") |
| `liv_assunto` | varchar(255) | texto |
| `liv_tema` | text | texto |
| `liv_proposito` | text | texto |

Só há PK e dois UNIQUE (`liv_nome`; `liv_tes_id` + `liv_posicao`). **Não há
chave estrangeira declarada** (nem para `testamentos`, `grupo` ou `autor`).

**Grupos (11):**

| Grupo | Nome | Testamento | Livros | Posições |
|---:|---|---:|---:|---|
| 1 | Pentateuco ou Lei | AT | 6 | 1–5, **40** |
| 2 | Livros Históricos | AT | 12 | 6–17 |
| 3 | Livros Sapienciais ou Poéticos | AT | 5 | 18–22 |
| 4 | Profetas Maiores | AT | 5 | 23–27 |
| 5 | Profetas Menores | AT | 12 | 28–39 |
| 6 | Evangelhos (Históricos) | NT | 4 | 1–4 |
| 7 | Cartas dos Apóstolos | NT | 21 | 6–26 |
| 8 | Revelações (Proféticos) | NT | 1 | 27 |
| 9 | Históricos Apócrifos | AT | 6 | 171, 172, 181–184 |
| 10 | Sapienciais Apócrifos | AT | 2 | 231–232 |
| 11 | Proféticos Apócrifos | AT | 1 | 126 |

- **Atos (`liv_id=44`) está no grupo 2** (Históricos) com posição NT 5 —
  a faixa 6–26 das Cartas começa depois de Atos. É coerente.
- **Posições:** no NT vão de 1 a 27 sem buraco. No AT, o cânon ocupa 1 a 39;
  os 10 deuterocanônicos estão fora da faixa (40, 126, 171–172, 181–184,
  231–232), com buracos grandes (41–125, 127–170, 173–180, 185–230). As
  posições parecem seguir uma ordem católica planejada (os apócrifos
  intercalados), mas a ordem não foi preenchida por completo.
- **A Oração de Manassés (`liv_id=74`) está no grupo 1 (Pentateuco)** e na
  posição 40 — os outros 9 deuterocanônicos estão nos grupos 9, 10 e 11.
  Provável erro de cadastro.
- **`liv_capitulos` bate com os versículos** nos 66 livros com texto (mesmo
  nº de capítulos; 0 divergências). Os 8 deuterocanônicos com capítulo
  informado (Tobias 14, Judite 16, I Macabeus 16, II Macabeus 15, Sabedoria
  19, Eclesiástico 51, Baruc 6, Oração de Manassés 1) não têm versículo.
  **III e IV Macabeus (`liv_id` 75 e 76) têm `liv_capitulos` vazio.**
- **Nomes:** 7 têm nomes alternativos separados por `;` (Atos; Cântico dos
  Cânticos; Lamentações; Oração de Manassés; Baruc; Sabedoria; Eclesiástico).
  Nenhum nome vazio, repetido ou com espaço sobrando.
- **Ordem dos ids:** 1–66 são o cânon (AT 1–39, NT 40–66); 67–76 são os
  deuterocanônicos inseridos depois, fora da ordem das posições.

**Os campos de pesquisa (`liv_data`, `liv_assunto`, `liv_tema`,
`liv_proposito`):**

- As quatro colunas existem e são NOT NULL nos **76** livros, mas estão
  **vazias em 65** (texto vazio `''`, não NULL).
- **Preenchidos em 11 livros:** Gênesis (id 1; data e assunto) e os 10
  deuterocanônicos (ids 67–76; os 4 campos), inclusive os que não têm
  versículo.
- **Novo Testamento:** 0 preenchidos (27 vazios). No Antigo Testamento:
  11 de 49 preenchidos.
- Exemplo de `liv_data`: "1688 a.C." (Gênesis), "200 a.C." (Tobias),
  "séculos II ou I a.C." (Oração de Manassés) — é texto livre, não data.
- `liv_assunto` do Gênesis funciona como palavras-chave: "Livro do Começo,
  Criação, Queda, Dois Dilúvios, Quatro Dispensações, Oito Promessas,
  Patriarcas, 2371 Anos".

**O que isso diz:** o cadastro já tem o desenho que o dono descreveu — uma
tabela só para todos os livros, com 4 campos de referência de pesquisa que
só alguns livros usam. Para a **versão 14**, todos os 76 livros devem ter os
4 campos preenchidos (sem vazio). Nada foi alterado. Próxima tabela:
`biblia.testamentos`.

---

## 7. Tabela 5 — `biblia.testamentos` (20/12/2026)

**Estrutura:** 2 colunas, ambas NOT NULL: `tes_id` smallint (identidade,
PK) e `tes_nome` varchar(30). Só a PK; `tes_nome` não é único.

| id | Nome | Livros em `biblia.livros` |
|---:|---|---:|
| 1 | Antigo Testamento | 49 |
| 2 | Novo Testamento | 27 |

- **2 linhas**, sem vazios e sem duplicatas de id.
- **Sem chave estrangeira** ligando `biblia.livros.liv_tes_id` a
  `biblia.testamentos.tes_id` (confirmado em `pg_constraint`: o schema
  `biblia` tem só 7 PK e 4 UNIQUE, nenhuma FK). A ligação existe só pelo
  valor: 49 livros com `liv_tes_id=1` e 27 com `liv_tes_id=2` — todos
  batem com os dois ids desta tabela.
- **Só identifica** os dois testamentos, com nome completo em português. Não
  guarda contagem de livros nem ordem.
- Para a **versão 14** e o `Omega Drakon`: é um dicionário fixo de 2 linhas;
  não precisa de campo novo. Nada foi alterado. Próxima tabela:
  `biblia.autor`.

---

## 8. Tabela 6 — `biblia.autor` (20/12/2026)

**Estrutura:** 2 colunas, ambas NOT NULL: `aut_id` smallint (identidade,
PK `autor_pkey`) e `aut_nome` varchar(50) (UNIQUE `autor_aut_nome_key`).

| id | Nome de autor |
|---:|---|
| 1 | Desconhecido |

- **1 linha**, sem vazio e sem duplicata.
- **Sem chave estrangeira** ligando `biblia.livros.liv_aut_id` a
  `biblia.autor.aut_id` (confirmado em `pg_constraint`: o schema `biblia`
  tem só 7 PK e 4 UNIQUE, nenhuma FK). A ligação existe só pelo valor: os
  **76 livros** têm `liv_aut_id=1` — todos apontam para "Desconhecido".
- **Só um autor genérico:** a tabela não guarda nenhum autor real (Moisés,
  Paulo, João etc.). O campo `liv_aut_id` em `biblia.livros` é um único
  valor para todos os livros.
- **Para a versão 14:** `autor` é uma referência de pesquisa — cada livro
  deve ter seu autor preenchido, e a tabela precisa receber os autores
  reais (um por linha) ou o campo vira "Desconhecido" em todos. Também é
  possível que alguns livros tenham mais de um autor (ex.: Salmos).
  Nada foi alterado no banco. Próxima tabela: `biblia.grupo`.

---

## 9. Tabela 7 — `biblia.grupo` (20/12/2026)

**Estrutura:** 2 colunas, ambas NOT NULL: `grp_id` smallint (identidade,
PK `grupo_pkey`) e `grp_nome` varchar(50) (UNIQUE `grupo_grp_nome_key`).

| id | Nome | Livros | Composição |
|---:|---|---:|---|
| 1 | Pentateuco ou Lei | 6 | Gênesis a Deuteronômio + **Oração de Manassés** |
| 2 | Livros Históricos | 13 | Josué a Ester (12) + **Atos** (NT) |
| 3 | Livros Sapienciais ou Poéticos | 5 | Jó, Salmos, Provérbios, Eclesiastes, Cântico dos Cânticos |
| 4 | Livros Proféticos - Profetas Maiores | 5 | Isaías, Jeremias, Lamentações, Ezequiel, Daniel |
| 5 | Livros Proféticos - Profetas Menores | 12 | Oséias a Malaquias |
| 6 | Livros Históricos - Evangelhos | 4 | Mateus, Marcos, Lucas, João |
| 7 | Cartas dos Apóstolos ou Epistolas | 21 | Romanos a Judas |
| 8 | Livros Proféticos - Revelações | 1 | Apocalipse |
| 9 | Livros Históricos - Apócrifos | 6 | Tobias a IV Macabeus |
| 10 | Livros Sapienciais - Apócrifos | 2 | Sabedoria, Eclesiástico |
| 11 | Livros Proféticos - Apócrifos | 1 | Baruc |

- **11 linhas**, sem vazios, sem ids repetidos e sem nomes repetidos.
- **Sem chave estrangeira** ligando `biblia.livros.liv_grp_id` a
  `biblia.grupo.grp_id` (o schema `biblia` tem só 7 PK e 4 UNIQUE, nenhuma
  FK). A ligação existe só pelo valor: os 76 livros usam os 11 grupos, com
  **0 órfãos** (nenhum livro aponta para grupo inexistente).
- **Atos (livro 44)** está no grupo 2 (Históricos) — o grupo 2 mistura
  12 livros do AT com 1 do NT. Coerente com a posição NT 5, mas o grupo é
  "do Antigo Testamento" no nome.
- **Oração de Manassés (livro 74)** está no grupo 1 (Pentateuco) — já
  apontado na §6 como provável erro; os outros 9 deuterocanônicos estão nos
  grupos 9, 10 e 11.
- **Nomes:** os grupos 4, 5, 8 e 9–11 usam prefixo "Livros ..." com
  hífen; o grupo 7 escreve "Epistolas" sem acento. Só texto, nada vazio.
- **Para a versão 14:** é um dicionário fixo de 11 linhas (categoria de
  cada livro). Não precisa de campo novo. A classificação de cada livro
  (em `livros.liv_grp_id`) já cobre todos os 76. Nada foi alterado no banco.
  Próxima tabela: `biblia.estudo`.

---

## 10. Tabela 8 — `biblia.estudo` (20/12/2026)

**Estrutura:** 6 colunas, todas NOT NULL: `est_id` integer (identidade, PK
`estudo_pkey`), `est_liv_id` smallint, `est_capitulo` smallint,
`est_versiculo` smallint, `est_titulo` varchar(255) e `est_estudo` text.
Só a PK; sem UNIQUE; nenhuma FK (o schema `biblia` tem só 7 PK e 4 UNIQUE).

- **39 linhas**, todas do **livro 1 (Gênesis)**, nos capítulos **1 a 18**
  (Gênesis tem 50; faltam 19 a 50). Nenhuma linha em outro livro.
- **Cobertura por capítulo:** 1–4 linhas por capítulo; 18 capítulos no
  total. Os versículos indicados são quase sempre o **versículo 1**; em
  outros capítulos há marcações extras (ex.: cap. 2 com vers. 4 e 18; cap.
  8 com 1, 6, 13, 20; cap. 17 com 1, 9, 15, 23).
- **Sem duplicatas:** nenhum par (livro, capítulo, versículo) repetido e
  nenhum título repetido.
- **Os 39 versículos existem** em `biblia.versiculos`: 0 não encontrados.
- **`est_titulo` é o único campo com texto:** 10 a 55 caracteres (média
  27,5). Não copiei o conteúdo para o repo (regra do projeto).
- **`est_estudo` está VAZIO nas 39 linhas** (texto de comprimento 0 — não
  NULL). Ou seja: há títulos de estudo, mas **nenhum comentário** gravado.
- **Sem coluna de versão** — a tabela não diz a qual das 14 versões o
  estudo pertence; o estudo é do livro/capítulo/versículo, não do texto.
- **Para a versão 14:** o estudo por versículo (requisito de §5) ainda não
  tem texto; a tabela só tem títulos em Gênesis 1–18. A versão 14 precisa
  receber o texto do comentário/estudo de todos os 76 livros (ou pelo
  menos do que existir). A ligação com o versículo é por valor (o schema
  não tem FK). Nada foi alterado no banco. Próxima tabela:
  `biblia.versiculos`.
