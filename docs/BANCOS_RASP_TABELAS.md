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
3. `biblia` — **fechado em 20/12** (7 de 7 tabelas): `versoes`, `livros`,
   `testamentos`, `autor`, `grupo`, `estudo` e `versiculos` (analisadas; ver
   §11 e o fechamento do schema em §12)
4. `estacao.dados` — analisada (ver §13) e **retirada para backup em 20/12** (dono: estação desativada; recriar do zero no futuro)
5. `computador.internet` — analisada (ver §14) e **retirada para backup em 20/12** (medição de internet; recriar no futuro só se o dono quiser)
6. `exames`: `Hemograma`, `Sangue`, `UrinaT1` — analisadas (ver §15); **dados clínicos privados, acesso só admin**; tabela viva (o dono atualiza)
7. `juridico`: `firma`, `anexo`, `contatoout`, `contatos`, `fone`, `observacoes` — analisadas (ver §16)
8. `pessoal`: as 21 tabelas restantes (vazias) — retiradas junto com o schema `pessoal` em 20/12 (backup)
9. `auxiliar`: as 50 tabelas de domínio (em ordem alfabética) — analisadas (ver §17)
10. `usuario`: `ALEX PROJETI_bíblia`, `ALEX PROJETI_teste` — analisadas (ver §18) e **retiradas para backup em 20/12** (dono: eram teste)
11. `veiculo`: 7 tabelas (vazias, **sempre** — 0 INSERTs no dump original) — analisadas (ver §18) e **retiradas para backup em 20/12** (dono: *"estava montando para os meus carros, vamos terminar ela depois"* → pendência nº 23)

> **Ordem §1 FECHADA em 20/12/2026 (90ª parte): 11 de 11.** Retirados para
> backup até aqui: `nicky`, `pessoal` (credenciais), `estacao`,
> `computador`, `usuario`, `veiculo` — dumps em
> `data/legado_cartao_drakon_2026-12-19/bancos_retirados/` (fora do Git).
> **Banco restante: 5 schemas, 79 tabelas** (`public` 13, `auxiliar` 50,
> `biblia` 7, `juridico` 6, `exames` 3).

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
  (404.351; o número 404.494 era estimativa e foi corrigido na §11) e `versoes` (14).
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

---

## 11. Tabela 9 — `biblia.versiculos` (20/12/2026)

**Estrutura:** 6 colunas, todas NOT NULL: `ver_id` integer (identidade, PK
`versiculos_pkey`), `ver_vrs_id` smallint, `ver_liv_id` smallint,
`ver_capitulo` smallint, `ver_versiculo` smallint e `ver_texto` text. Só a
PK; sem UNIQUE; nenhuma FK (o schema `biblia` tem 7 PK e 4 UNIQUE, nenhuma
FK). Sequência `biblia.versiculos_ver_id_seq` em 404.351 (igual ao maior
`ver_id`). Tamanho: 77 MB no total (68 MB da tabela + 8,9 MB do índice).

**Números gerais:** **404.351 linhas** (o número 404.494 usado antes era
estimativa; o exato é 404.351), em **13 versões** (ids 1–13), **66 livros**,
**1.189 capítulos por versão** (15.457 pares versão+livro+capítulo) e
**31.108 referências distintas** (livro+capítulo+versículo).

| id | Nome | Versículos | Livros | Caps | Vazios | Len. mín–máx | Média |
|---:|---|---:|---:|---:|---:|---|---:|
| 1 | 1993 - Almeida Revisada e Atualizada | 31.104 | 66 | 1.189 | 0 | 9–503 | 121,5 |
| 2 | 1969 - Almeida Revisada e Corrigida | 31.105 | 66 | 1.189 | 0 | 12–498 | 121,8 |
| 3 | 2009 - Almeida Revisada e Corrigida | 31.105 | 66 | 1.189 | 0 | 11–494 | 122,8 |
| 4 | 2017 - Nova Almeida Aualizada | 31.105 | 66 | 1.189 | 0 | 9–508 | 126,8 |
| 5 | 2000 - Nova Tradução na Linguagem de Hoje | 31.103 | 66 | 1.189 | **793** | 0–1.562 | 132,4 |
| 6 | Nova Versão Internacional | 31.105 | 66 | 1.189 | 0 | 7–485 | 121,5 |
| 7 | Nova Versão Transformadora | 31.105 | 66 | 1.189 | **1** | 0–483 | 124,3 |
| 8 | 1848 - Almeida Antiga | 31.102 | 66 | 1.189 | 0 | 12–502 | 125,1 |
| 9 | Almeida Recebida | 31.102 | 66 | 1.189 | 0 | 12–504 | 122,2 |
| 10 | King James Atualizada | 31.105 | 66 | 1.189 | 0 | 12–532 | 142,7 |
| 11 | Basic English Bible | 31.105 | 66 | 1.189 | 0 | 1–504 | 133,3 |
| 12 | New International Version | 31.102 | 66 | 1.189 | 0 | 5–687 | 128,2 |
| 13 | American Standard Version | 31.103 | 66 | 1.189 | 0 | 11–508 | 132,7 |
| 14 | **Omega Drakon** | **0** | 0 | 0 | 0 | — | — |

**Integridade:**

- **0 órfãos:** todos os `ver_liv_id` (1–66) existem em `biblia.livros` e
  todos os `ver_vrs_id` (1–13) existem em `biblia.versoes`. A versão 14 não
  tem nenhuma linha.
- **Capítulos batem com o cadastro:** em 66/66 livros usados,
  `livros.liv_capitulos` (texto) é igual ao maior capítulo real; todo livro
  começa no capítulo 1; **0 buracos** de capítulo. Os 10 livros cadastrados
  sem versículo (deuterocanônicos, ids 67–76) continuam sem linha.
- **Numeração de versículos:** 15.457 capítulos (versão+livro+capítulo), 0
  não começam no versículo 1 e **só 1** não é contínuo: a **NVT (id 7),
  Salmos 95**, tem 12 versículos com mínimo 1 e máximo **95** (é o mesmo
  ponto do texto vazio e da referência que só existe nessa versão).
- **Gravação em ordem:** ordenando por `ver_id`, 0 linhas fora da ordem
  (versão → livro → capítulo → versículo); a carga foi sequencial.
- **Duplicatas de chave** (versão+livro+capítulo+versículo): 2, ambas na
  **Basic English Bible (id 11)** — Salmos 76:1 (dois textos, 62 e 78
  caracteres) e João 1:38 (um de 168 e um de 1 caractere). Já apontadas
  na §5; não há índice único para impedir.

**Textos:**

- **Comprimento:** mín 0, máx 1.562 (NTLH), mediana 118. **794 vazios**
  (texto de 0 caracteres; a coluna é NOT NULL): 793 na NTLH (id 5) e 1 na
  NVT (id 7, Salmos 95:95). **0 só com espaços**, **0 nulos**. 841 linhas
  com menos de 10 caracteres (794 vazios + 47 curtas) e 5 com mais de
  1.000. 24.586 linhas têm espaço nas bordas (espaço sobrando no começo ou
  no fim).
- **Marcação dentro do texto:** 24.504 linhas (em 7 versões: 1, 3, 4, 5,
  8, 10 e 12) têm tags HTML — `<J>`/`</J>` (12.867 pares, versões 1, 3, 4,
  5 e 12), `<em>`/`</em>` (9.365, versão 8), `<i>`/`</i>` (5.356, versões 10
  e 12), `<n>`/`</n>` (2.679, versão 12), `<br>` (263, versão 12), e casos
  isolados `<h4>` (1, versão 12) e `<A>`/`<Escrita>` (6 cada, versão 8).
  Entidades HTML: `&gt;` 138, `&lt;` 138, `&#8211;` 6, `&#8194;` 3,
  `&nbsp;` 2. Quebras de linha: 10.433 linhas (NTLH 10.405, KJA 27, NVI 1).
- **Entre versões:** **31.100 referências** aparecem nas 13 versões; **8
  referências** aparecem em menos versões (tabela abaixo). Por livro, **8
  livros** variam de total (correção da §5, que citava 5): Juízes 618–619,
  I Samuel 810–811, I Reis 816–817, Salmos 2.461–2.462, João 878–880,
  II Coríntios 256–257, III João 14–15, Apocalipse 404–405.

| Livro | Cap:Vers | Em versões | Quais (ids) |
|---|---:|---:|---|
| Juízes | 5:32 | 3 | 2, 3, 10 |
| I Samuel | 20:43 | 6 | 1, 2, 3, 4, 6, 10 |
| I Reis | 22:54 | 5 | 1, 2, 3, 4, 5 |
| Salmos | 95:95 | 1 | 7 (NVT) |
| João | 7:53 | 12 | todas menos 5 |
| II Coríntios | 13:14 | 8 | 6, 7, 8, 9, 10, 11, 12, 13 |
| III João | 1:15 | 10 | 1, 2, 3, 4, 5, 6, 7, 10, 11, 13 |
| Apocalipse | 12:18 | 4 | 4, 5, 6, 7 |

**Para a versão 14:** `biblia.versiculos` é a única tabela de texto; hoje
nenhuma linha tem `ver_vrs_id=14`. A versão 14 entra na mesma tabela, com
as mesmas 6 colunas. O banco não tem FK nem UNIQUE: a ligação com versão e
livro é só por valor, e a chave (versão+livro+capítulo+versículo) não é
protegida — já existem 2 duplicadas na id 11. Ao absorver a versão 14,
decidir (a) se cria índice único na chave (excluindo as 2 duplicadas da id
11, que não serão tocadas), (b) se limpa as tags/entidades HTML e as
quebras de linha (24.504 linhas com marcação nas outras versões), (c) se
corrige os 794 vazios (a id 13 não é mexida; na 14 não deve haver vazio) e
(d) a numeração do Salmos 95 da NVT. **Nada foi alterado no banco.** As
13 versões não são tocadas (decisão do dono em 20/12).

---

## 12. Fechamento do schema `biblia` (20/12/2026, 79ª parte)

As 7 tabelas do schema foram analisadas. **O banco não tem nenhuma chave
estrangeira no schema `biblia`** (só 7 PK e 4 UNIQUE em `pg_constraint`):
as ligações existem **só pelo valor** e batem 100%:

| Origem | Campo | Aponta para | Situação |
|---|---|---|---|
| `livros` (76) | `liv_aut_id` | `autor.aut_id` (1) | 76/76 → id 1 "Desconhecido" (0 autores reais) |
| `livros` (76) | `liv_grp_id` | `grupo.grp_id` (11) | 76/76 usam os 11 grupos, 0 órfãos |
| `livros` (76) | `liv_tes_id` | `testamentos.tes_id` (2) | 49 AT (1) e 27 NT (2), 0 órfãos |
| `versiculos` | `ver_vrs_id` | `versoes.vrs_id` (14) | 13/13 usadas com texto; id 14 vazia |
| `versiculos` | `ver_liv_id` | `livros.liv_id` (76) | 66/76 usados; 10 deuterocanônicos sem versículo |
| `estudo` (39) | `est_liv_id`+`est_capitulo`+`est_versiculo` | `versiculos` | 39/39 existem em `versiculos` |
| `livros` | `liv_capitulos` (texto) | capítulos de `versiculos` | 66/66 batem |

**O que falta no schema para a versão 14 ("sem campos vazios"):**

- `autor`: só 1 linha genérica ("Desconhecido"); os 76 livros apontam para
  ela. Faltam os autores reais.
- `livros`: os 4 campos de pesquisa (`liv_data`, `liv_assunto`, `liv_tema`,
  `liv_proposito`) estão vazios em 65 de 76 livros (só Gênesis e os 10
  deuterocanônicos têm algo).
- `estudo`: 39 linhas, só Gênesis 1–18, com `est_estudo` vazio em todas; sem
  coluna de versão.
- `versiculos`: versão 14 com 0 linhas; 794 vazios e 2 duplicatas nas 13
  versões existentes (não serão tocadas).
- **Não existem no banco** as tabelas/colunas que o site PHP antigo previa
  por versículo (`titulo`, `assunto`, `estudo`, `capver`) nem tabelas para
  índice temático, índice doutrinário e notas de rodapé (requisito de §5).
  Se a versão 14 for absorver isso, será preciso criar estrutura nova.

Nada foi alterado no banco. Próxima da ordem (§1): `estacao.dados`.

---

## 13. Tabela 10 — `estacao.dados` (20/12/2026)

**Estrutura:** 7 colunas — `data` timestamp (NOT NULL, padrão
`CURRENT_TIMESTAMP`), `sensor` varchar(25) NOT NULL e 5 colunas `real` sem
NOT NULL: `umidade`, `temperaturac`, `temperaturaf`, `indicec`, `indicef`.
**Sem nenhuma chave**: 0 PK, 0 UNIQUE, 0 FK e 0 índice (`pg_indexes` vazio
para o schema `estacao`).

- **14.497 linhas**, **1 sensor** (`Uno`, Arduino Uno), de
  **22/11/2023 21:56:22 a 18/03/2024 20:12:32** — 109 dias com leitura
  (média 133 por dia; mín 1, máx 146).
- **0 nulos em todas as colunas**, **0 duplicatas**: os 14.497 instantes são
  distintos.
- **Por mês:** nov/2023 1.208 · dez/2023 3.867 · jan/2024 4.462 ·
  fev/2024 3.025 · mar/2024 1.935.

**Faixas (mín / méd / máx):**

| Coluna | Mín | Méd | Máx |
|---|---:|---:|---:|
| `umidade` | 21,0 | 29,7 | 39,0 |
| `temperaturac` | 18,0 | 29,4 | 49,0 |
| `temperaturaf` | 64,4 | 84,8 | 120,2 |
| `indicec` | 16,8 | 28,6 | 60,5 |
| `indicef` | 62,2 | 83,6 | 140,8 |

- **Sem valores implausíveis:** umidade dentro de 0–100; temperatura entre
  -20 e 60 °C; índice entre -40 e 80.
- **Colunas redundantes:** `temperaturaf` é exatamente
  `temperaturac×9/5+32` (diferença > 0,2 °C em 0 de 14.497) e `indicef` é
  `indicec×9/5+32` (0 de 14.497): são as mesmas medidas em Fahrenheit.

**Intervalo entre leituras:** mediana **600 s (10 min)**; mínimo **2 s**,
máximo **7 dias 20 h 09 min**. Distribuição dos 14.496 pares: 14.377 entre
1 e 15 min · 60 entre 15 min e 1 h · 49 abaixo de 1 min · 0 não positivos.
**10 buracos > 1 h**, sendo 3 > 1 dia: até 09/02/2024 (7 d 20 h 09 min),
27/12/2023 (4 d 03 h 13 min) e 16/03/2024 (1 d 00 h 50 min). Os demais
buracos > 1 h estão em 14–18/03/2024 (fim da coleta) e um em 13/03.

**Leitura dos dados:** o sensor marca temperatura alta (18–49 °C, média
29,4 °C) e umidade sempre baixa (21–39 %) — provável lugar fechado/ao sol
ou sensor sem calibração; conferir posição antes de usar como referência
climática. A coleta parou em 18/03/2024 (não há registro posterior nos
dados). O sistema (`public`) não tem tabela de clima nem referência a
`estacao`; serve como histórico.

**Decisão do dono (20/12/2026):** *"estação está desativado no momento,
coloque no TODO para recriar no futuro e jogue esse banco no backup, quando
criarmos outro vamos iniciar do zero com os campos certos"*. **Feito:**
`pg_dump -n estacao` compactado em
`data/legado_cartao_drakon_2026-12-19/bancos_retirados/estacao_2026-12-20.sql.gz`
(fora do Git, 600; conferido: `CREATE SCHEMA estacao`, `CREATE TABLE
estacao.dados` e 14.497 linhas no `COPY`), depois `DROP SCHEMA estacao
CASCADE` no PostgreSQL. Banco agora com **8 schemas importados e 89 tabelas**.
O TODO guarda a recriação do zero (item "Estação meteorológica — recriar do
zero no futuro") e `docs/PENDENCIAS.md` nº 20. Próxima da ordem (§1):
`computador.internet`.

---

## 14. Tabela 11 — `computador.internet` (20/12/2026)

**Estrutura:** 6 colunas, todas NOT NULL: `id` integer (identidade, PK
`internet_pkey`), `datahora` timestamp (padrão `CURRENT_TIMESTAMP`),
`download`, `upload`, `ping` e `perdido` (as 4 `real`). Só a PK; sem UNIQUE,
sem FK, sem outro índice. Sequência `computador.internet_id_seq` em 2.457
(igual ao maior `id`); ids 1–2.457 sem buraco.

**Origem:** código legado `home_alex/Alex/SpeedMonitor/speed.py` (no cartão):
roda `/usr/bin/speedtest`, lê Latency/Download/Upload/Loss e grava sem
`datahora` (o banco preenche). **Unidades pelo código:** `ping` em ms,
`download`/`upload` em Mbps e `perdido` em %. (O arquivo legado tem senha do
MySQL antigo; não reproduzida.)

- **2.457 testes**, de **14/03/2021 21:00:27 a 12/06/2021 16:30:21**
  (91 dias). **0 nulos**, **0 duplicatas** de `datahora`.
- **Horário:** a maioria às :30 (1.982 linhas); :15 159, :00 152 e :45 160.
  Intervalo mediano **3.599 s (~1 h)**; mínimo 7 min 10 s, máximo
  **4 dias 22 h 28 min** (até 26/03/2021). 7 buracos > 2 h, 2 > 1 dia
  (26/03 e 11/04/2021); 0 intervalos não positivos.
- **Por mês** (testes · download · upload · ping · perdido — médias):

| Mês | Testes | Download | Upload | Ping | Perdido |
|---|---:|---:|---:|---:|---:|
| 2021-03 | 768 | 85,8 | 29,4 | 7,4 | 0,3 |
| 2021-04 | 671 | 88,4 | 66,4 | 6,6 | 0,4 |
| 2021-05 | 738 | 91,7 | 72,6 | 6,5 | 0,4 |
| 2021-06 | 280 | 87,5 | 73,1 | 4,0 | 0,0 |

**Faixas (mín / méd / máx):**

| Coluna | Mín | Méd | Máx |
|---|---:|---:|---:|
| `download` (Mbps) | 0,91 | 88,50 | 94,80 |
| `upload` (Mbps) | 1,10 | 57,45 | 76,63 |
| `ping` (ms) | 0,71 | 6,54 | 46,79 |
| `perdido` (%) | 0,00 | 0,30 | 25,70 |

- **Sem zeros** em download, upload e ping. `perdido=0` em 2.036 linhas;
  421 > 0 e 13 > 5 %.
- **Pontos fora do padrão:** 8 testes com download < 10 Mbps (mínimo 0,91 em
  30/03/2021), 2 com upload < 5 Mbps e 157 com ping > 30 ms.
- **Tendência:** download estável (~86–92 Mbps); **upload sobe de ~29
  (março) para ~73 Mbps (maio/junho)**; ping cai de 7,4 para 4,0 ms.
- O sistema (`public`) não tem tabela de teste de velocidade nem referência a
  `computador`; só `tools/importar_bancos_rasp.py` cita o schema. Serve como
  histórico.

 **Decisão do dono (20/12/2026):** a tabela antiga era de medição da
 internet; *"acho que já faz essas medições e controle. se não existir
 coloque como possibilidade futura"* e *"mande para backup"*. **Conferido no
 código:** o sistema não mede velocidade da internet —
 `tools/monitor/network_watchdog.py` só faz inventário/detecção na LAN
 (ARP/ping) e `tools/monitor/sonda_suplentes.py` mede latência de serviços
 locais (llama-server/kiwix), não download/upload/perda. **Feito:**
 `pg_dump -n computador` compactado em
 `data/legado_cartao_drakon_2026-12-19/bancos_retirados/computador_2026-12-20.sql.gz`
 (fora do Git, 600; conferido: `CREATE SCHEMA computador`, `CREATE TABLE
 computador.internet` e 2.457 linhas no `COPY`) e `DROP SCHEMA computador
 CASCADE`. Banco agora com **7 schemas importados e 88 tabelas**. O TODO
 guarda a medição como possibilidade futura (item "Medir velocidade da
 internet — possibilidade futura") e `docs/PENDENCIAS.md` nº 21. Próxima da
 ordem (§1): `exames` (`Hemograma`, `Sangue`, `UrinaT1`).

---

## 15. Tabela 12 — `exames`: `Hemograma`, `Sangue`, `UrinaT1` (20/12/2026)

> **Privacidade:** são **exames médicos do dono**. Aqui ficam só estrutura,
> contagens, datas e formato — **nenhum valor clínico foi copiado** para o
> repo nem para o chat. Acesso **só admin**; não expor em site público, API
> pública ou chat/LLM. O dono informou (20/12) que **vai continuar
> atualizando** (pelo menos 1 exame por ano) e que vai pedir ajuda.

**Estrutura:** 3 tabelas, cada uma com `id` integer (identidade, PK), `nome`
integer NOT NULL (titular) e `data` date NOT NULL, mais as colunas do exame.
Cada tabela tem **PK em `id` e UNIQUE em `data`** (`Hemograma_pkey` /
`Hemograma_data_key`, `Sangue_pkey` / `Sangue_data_key`, `UrinaT1_pkey` /
`UrinaT1_data_key`); nenhum outro índice; **sem FK** no schema `exames`.

| Tabela | Linhas | ids | Colunas | Observações de colunas |
|---|---:|---|---:|---|
| `Hemograma` | 7 | 1–7 | 27 | quase tudo NOT NULL; `Plasmocitos` varchar(15) aceita nulo (5 nulos); 2 textos vazios em `morfologiaeritrocitaria` e 2 em `morfologialeucocitaria` |
| `Sangue` | 7 | 1–7 | 14 | valores `smallint`/`numeric`; nulos só em `colesterolvldl` (2), `creatinina`, `transaminaseoxalaceticatgo`, `transaminasepiruvicatgp`, `potassio` e `psatotalantigenoprostaticoespecifico` (1 cada) |
| `UrinaT1` | 6 | 1–6 | 26 | `volume` smallint e vários `varchar(25)` separados (aspecto, cor, pH, densidade, sedimento); 0 nulos; 1 `odor` em branco |

- **20 exames no total**, de **20/01/2018 a 18/01/2023**.
- **Datas:** `Hemograma` e `Sangue` têm as mesmas **7 datas** (20/01/2018,
  12/04/2018, 16/02/2019, 15/01/2020, 10/02/2021, 20/05/2022, 18/01/2023);
  `UrinaT1` tem as **6 primeiras** (falta 18/01/2023). 6 datas têm os três
  exames juntos.
- **Titular:** `nome` = **95** nos 20 registros (1 único titular; 0 órfãos em
  `public.pessoas`). É o id 95 de `public.pessoas`, origem `pessoal`, que era
  o id 1 de `pessoal.principal` (remapeado na união de 20/12). Sem FK: a
  ligação é por valor.
- **Sem exposição:** nenhum código do sistema (API, site, core, runtime) usa
  o schema `exames`; só o script de importação cita o nome. O conteúdo clínico
  não aparece em docs, chat ou testes.
- **Para o futuro:** o **UNIQUE só em `data`** funciona com 1 titular; se um
  dia houver mais pessoas, a chave certa é (`nome`, `data`). Colunas de
  texto como `ph`, `densidade` e as de sedimento são `varchar` (aceitam
  qualquer texto). **Nada foi alterado no banco.** Próxima da ordem (§1):
  `juridico` (`firma`, `anexo`, `contatoout`, `contatos`, `fone`,
  `observacoes`).

---

## 16. Tabela 13 — `juridico`: `firma`, `anexo`, `contatoout`, `contatos`, `fone`, `observacoes` (20/12/2026)

**Pedido do dono (88ª parte):** *"prossiga com juridico. Juridico são as
firmas, instituições financeiras que não são pessoas mas tem email, telefone,
etc"*.

**Panorama:** 6 tabelas, **1 linha no schema inteiro** (`firma`); as outras 5
estão **vazias**.

### `firma` (1 linha — valores não copiados)

- `id` 1; **`nome` e `cnpj` preenchidos** (dado de empresa/terceiro: valores
  não copiados para o repo); `fantasia`, `ie`, `fundacao`, `responsavel`,
  `situacao`, `fechamento` e `classificacao` **vazios**; `criadopor` 1;
  `criadoem` e `alteradoem` = 27/02/2021 19:44.
- `cnpj` está no **formato antigo** (14 dígitos, sem os pontos do primeiro
  grupo: `17641738/0001-30` em vez de `17.641.738/0001-30`) — dígitos
  corretos, só a máscara é a velha.
- Chaves: `firma_pkey` (PK `id`) + **`firma_cnpj_ie_key` UNIQUE (`cnpj`,
  `ie`)** — a única UNIQUE de todo o schema.
- **`responsavel` está NULL** → não há ligação com `public.pessoas` (nada a
  remapear; a 65ª parte já registrava "vazio"). 0 órfãos por construção.

### As 5 tabelas vazias (estrutura medida no dump MariaDB original)

| Tabela | Colunas | O que é |
|---|---|---|
| `fone` | `fonet` char(2), `numero` varchar(15) **NOT NULL**, `ramal` char(5), `alteradopor`, `alteradoem` | telefone da firma; tipo por código |
| `contatoout` | `tipo` char(2), `contato` varchar(100) **NOT NULL**, `alteradopor`, `alteradoem` | contato genérico (e-mail, site, MSN…) |
| `contatos` | `lograt`, `logra` char(5) **NOT NULL**, `numero` varchar(10), `complemento`, `residenciat`, `bairro` char(5), `cidade` char(11), `estado`, `pais`, `cxpostal` char(5), `ptref` varchar(50), `latitude`/`longitude` char(11), `altitude` char(5), `altitudet` char(1), `cep` varchar(10), `alteradopor`, `alteradoem` | **endereço** — tudo por código, sem texto livre |
| `anexo` | `anexo` varchar(25) **NOT NULL**, `descricao` varchar(100), `arquivo` varchar(255), `alteradopor`, `alteradoem` | arquivo/anexo ligado (por convenção) |
| `observacoes` | `obs` **bytea** **NOT NULL**, `alteradopor`, `alteradoem` | observação livre |

### Achados

1. **Nenhuma coluna liga as 5 tabelas à `firma`** — não existe `firma_id`
   (nem `firma`) em `fone`, `contatoout`, `contatos`, `anexo` ou
   `observacoes`; só `alteradopor`. O modelo antigo era de **firma única**
   (dump com `AUTO_INCREMENT=2`, ou seja, nascida com 1 linha). Para virar
   cadastro de **várias** firmas/instituições — o que o dono descreveu —
   **falta a chave de ligação**; sem ela, telefone/endereço/anexo/observação
   não pertencem a firma nenhuma.
2. **Não existe coluna de e-mail em `firma`**: o e-mail moraria em
   `contatoout` (`tipo` + `contato`), cujo domínio é `auxiliar.contato`
   (**0 Telefone, 1 Celular, 2 E-mail, 3 Site, 4 MSN, 5 ICQ, 6 WhatsAPP,
   7 Skype**); o telefone próprio é `fone.fonet` ↔ `auxiliar.fonet`
   (0 vazio, 1 Celular, 2 Fax, 3 Telefone). **As duas estão vazias.**
3. **Endereço é 100% por código:** `contatos.logra` char(5) ↔
   `auxiliar.logra` (7 ruas), `lograt` ↔ `auxiliar.lograt`, `bairro`,
   `cidade` char(11) ↔ `auxiliar.cidade` (1), `estado` (3), `pais`,
   `complemento`, `residenciat`, `altitudet` — ligação **por valor, sem FK**;
   não há campo de rua por extenso (o nome vem do `auxiliar`).
4. **`observacoes.obs` é `bytea`** (era `BLOB` no MyISAM): texto gravado como
   binário — 0 linhas hoje, **nada a converter agora**; se a tabela for usar,
   migrar para `text` (busca e ordenação passam a funcionar).
5. **Chaves:** só **6 PK + 1 UNIQUE** (`firma (cnpj, ie)`); **nenhuma FK em
   todo o schema** e nenhum índice além do PK/UNIQUE. Sequências:
   `firma_id_seq` = 1; as outras 5 **nunca usadas**.
6. **Origem:** dump MariaDB 10.11 do Pi, `latin1_swedish_ci`, MyISAM (sem FK,
   como todos os demais schemas legados).
7. **Sem uso no sistema:** nenhum código (API, site, core, runtime) consulta
   `juridico`; só `tools/importar_bancos_rasp.py` cita o nome.
8. **Privacidade:** dado de empresa/terceiro — **só admin**, não expor em
   site/API pública/chat/LLM (mesma regra de `exames`).

**Provas:** `psql` (`\d` por tabela, `pg_constraint`, `pg_index`,
`information_schema.columns`, contagem por tabela, `pg_sequences`, ligação
com `public.pessoas`) + DDL original do dump `juridico.sql.gz` + leitura dos
domínios em `auxiliar`. **Nada alterado no banco.**

> **Atualização (94ª parte, 20/12) — refeito pela Opção B, ordem do dono:**
> dump de segurança em
> `data/legado_cartao_drakon_2026-12-19/bancos_retirados/juridico_2026-12-20.sql.gz`
> (600, conferido com a linha da `firma`); depois: (1) **`firma_id integer
> NOT NULL` + FK + índice** em `fone`, `contatoout`, `contatos`, `anexo` e
> `observacoes` (as 5 agora pertencem a uma `firma`); (2) `UNIQUE (cnpj,
> ie)` **trocada por `UNIQUE (cnpj)`** — com `ie` NULL a antiga não
> segurava nada (provado na 93ª); `cnpj` é NOT NULL → CNPJ único de
> verdade; (3) `observacoes.obs` **`bytea` → `text`**. Verificado: 12
> constraints (6 PK, 5 FK, 1 UNIQUE) e a `firma` intacta (1 linha). O
> `responsavel` (integer, NULL) continua **sem FK** para `public.pessoas` —
> pendente de ordem.

**Próxima da ordem (§1):** item 8 (`pessoal` restante — 21 vazias, retiradas
junto com o schema em 20/12) já está resolvido; segue **9. `auxiliar`** (as
50 tabelas de domínio).

---

## 17. Tabela 14 — `auxiliar`: as 50 tabelas de domínio (20/12/2026)

**Pedido do dono (89ª parte):** ele mesmo explica o propósito — *"uso as
tabelas auxiliares para não ter que ficar digitando coisas repetidas e para
manter o padrão, por exemplo: Rua General Osório, outros podem digitar R no
lugar de rua ou gal no lugar de general e isso poderia parecer endereços
diferentes"*.

**Panorama:** 50 tabelas, **253 linhas no total** (1 a 13 por tabela) — 0
tabelas vazias. Padrão **idêntico em todas as 50**: 2 colunas (`id` +
valor), **`id` `varchar` em 48** (código alfanumérico, ex.: `sexo.id` =
`F`) e **`integer` em 2** (`classificacao`, `situacao`); **1 PK + 1
UNIQUE por tabela** (a UNIQUE é sempre sobre a coluna de valor — garante
exatamente o padrão que o dono descreveu: **o mesmo termo não pode ser
cadastrado duas vezes**); **0 índices além disso, 0 FK** — as ligações são
**por valor, sem chave**.

### Os domínios que interessam ao sistema atual

| Domínio | Conteúdo | Consumidor |
|---|---|---|
| `sexo` | 0 Indefinido, F Feminino, M Masculino | `public.pessoas.sexo` |
| `sangue` | 0 vazio, 1 A+ … 8 AB- | `pessoas.sangue` |
| `religiao` | 0 vazio, 1 Católico, 2 Crente, 3 Ateu, 4 Espírita | `pessoas.religiao` |
| `escolaridade` | 0 vazio, 1 Primário, 2 Secundário, 3 Superior (Completo) | `pessoas.escolaridade` |
| `situacao` | 1 Indefinida, 2 Falecido, 3 Ativo, 4 Aposentado | `pessoas.situacao` (smallint) |
| `privilegio` | **0 Omega Drakon, P Policial, U Usuário** | `pessoas.privilegio` |
| `lograt` + `logra` | Rua/Avenida/Viela + 7 nomes de rua | `juridico.contatos` (vazia) |
| `fonet` / `contato` | Telefone/Celular/Fax · Telefone/Celular/E-mail/Site/MSN/ICQ/WhatsAPP/Skype | `juridico.fone` / `contatoout` (vazias) |
| `cidade`/`estado`/`pais`/`bairro`/`complemento`/`residenciat`/`altitudet` | endereço por código (cidade tem **1**: Presidente Venceslau; estado **3**: vazio/RJ/SP; país **2**) | `juridico.contatos` (vazia) |
| `firmaclassificacao` | Indefinida/Agricultura/Pesca/Fábrica | `juridico.firma.classificacao` (vazio) |

Os outros **~30 domínios** (`delito`, `armatipo`, `armacalibre`, `dms`,
`cnhcat`, `cabelo*`, `cutis`, `olhos`, `anatomico`, `alergia`, `aparelho`,
`marcas`, `familiavinculo`, `gosto`, `curso*`, `idioma`…)
eram do **cadastro antigo de pessoas/ocorrências** e hoje **nenhum campo
os referencia** — são dicionário órfão, úteis só se o cadastro antigo for
revivido.

### Achados

1. **Propósito confirmado pelo dono e pelo desenho:** UNIQUE na coluna de
   valor = **antidigitação livre**. Ex.: `lograt` só aceita `Rua`/`Avenida`/
   `Viela` — "R", "Av." e "gal" não passam. É o mesmo princípio do
   `auxiliar.contato` (2 = E-mail) visto na 88ª.
2. **`pessoas.sexo` tem 1 valor fora do domínio: `Ma`** (o domínio aceita
   só `0`/`F`/`M`) — provável erro de digitação de `M`+lixo; 7 preenchidos,
   6 conformes. **Nada alterado** (dono decide).
   > **Resolvido na 94ª (20/12), ordem do dono:** o domínio virou
   > **numérico** — `0` = Não definido, `1` = Masculino, `2` = Feminino
   > (linhas `F`/`M` remapeadas para `2`/`1`) — e `pessoas.sexo` passou de
   > `text` para **`smallint NOT NULL DEFAULT 0`** (`M`/`MA` → 1, `F` → 2,
   > resto → 0). Distribuição: 0 × 106, 1 × 5, 2 × 2. O `Ma` (id 105) →
   > **1**, batendo com o id 95 (mesmo titular). Dono: *"sexo Ma foi onde
   > percebi que precisava padronizar"*.
3. **`pessoas.privilegio` não bate com `auxiliar.privilegio`:** o domínio
   tem **`0`/`P`/`U`**, mas os 19 valores preenchidos são **`0`–`9`**
   (18 fora do domínio; `9` aparece 10×). Ou seja, o sistema antigo
   **usava escala numérica própria e ignorava o domínio** — os dois
   vocabulários coexistem; hoje `role` (113× `user`) é que manda no
   sistema atual. Só 1 pessoa tem valor do domínio.
   > **Resolvido pelo dono na 94ª (20/12):** *"privilégio é uma escala
   > numérica, não tem no auxiliar por ser apenas isso — nível **9**
   > usuário comum, **8** usuário com senha, … **0** master"*. Logo:
   > `pessoas.privilegio` `0`–`9` está **correto** (é a escala, sem
   > domínio) e a tabela **`auxiliar.privilegio` (`0`/`P`/`U`) é que está
   > errada** — ~~decisão pendente: apagar ou manter guardada~~
   > **Resolvido pelo dono em 22/12 (1.49.30):** *"apagar
   > `pessoas.privilegio` e usar `auxiliar.privilegio` no lugar"* — o
   > domínio foi **recriado com a escala 0–9** (0 Master … 8 Usuário com
   > senha, 9 Usuário comum; 1–7 `Nível N`) e a coluna legada saiu de
   > `pessoas` (10 valores preservados no dump); FK
   > `juridico.firma.responsavel → pessoas(id)` criada na mesma entrega.
4. **Baixíssimo preenchimento em `pessoas`** (113 linhas): `sexo` 7,
   `situacao` 19, `privilegio` 19, `sangue` 1, `religiao` 1,
   `escolaridade` 1 — os domínios quase não foram usados no cadastro
   unificado (a unificação da 65ª não trouxe esses campos do legado).
5. **Consumo real: 0 código do sistema** referencia `auxiliar` (grep em
   `core/`, `runtime/`, `tools/`, `integrations/`, `memory/`, `site/` — só
   `tools/importar_bancos_rasp.py` cita o nome). Os 13 campos de domínio
   em `juridico` apontam para cá **por nome de coluna, sem FK**, e as
   tabelas de `juridico` estão vazias — hoje o vínculo é **teórico**.
6. **Nenhuma duplicidade interna:** varredura por valor repetido dentro
   das 50 tabelas = **0** (a UNIQUE já impedia; bate com a 87ª).

**Provas:** `psql` (`information_schema.columns`, `pg_constraint`,
contagem por tabela via `query_to_xml`, varredura de valor repetido,
comparação `pessoas` × domínio com `NOT EXISTS`), grep de código.

**Próxima da ordem (§1):** **10. `usuario`** (`ALEX PROJETI_bíblia`,
`ALEX PROJETI_teste` — 2 tabelas de teste) e depois **11. `veiculo`**
(7 vazias) — com isso a ordem §1 fecha.

---

## 18. Tabela 15 — `usuario` e `veiculo`: os dois últimos da ordem (20/12/2026)

**Pedido do dono (90ª parte):** *"sim"* — seguir com `usuario` (item 10) e
`veiculo` (item 11). **Com esta seção a ordem da §1 fecha: 11 de 11.**

### `usuario` — 2 tabelas de teste (2 linhas)

- Duas tabelas **idênticas em estrutura** (`id` identity PK, `lista`
  varchar(250) NOT NULL, `completo` char(1), `prioridade` char(1) — só
  PK, sem UNIQUE/FK/índice): `ALEX PROJETI_bíblia` (**0 linhas**) e
  `ALEX PROJETI_teste` (**2 linhas** — conteúdo de teste, valores não
  copiados). Sequência da `teste` parada em 2.
- **Nome por usuário:** `ALEX PROJETI_<algo>` — o app antigo criava uma
  tabela **por pessoa e por lista** (aí o nome com espaço e acento). É o
  mesmo formato dos logs de chat (`ALEX PROJETI_20220608.log`,
  `core/chat_audit.py`) — o usuário era a unidade, não uma coluna.
- No dump MariaDB original as duas têm `PRIMARY KEY (id)` e a `teste` nasce
  com `AUTO_INCREMENT=3`; o dump tem **1 INSERT** (as 2 linhas de teste).
- **Sem uso no sistema atual** (grep: nenhum código cita `usuario`).

### `veiculo` — 7 tabelas, todas vazias (sempre estiveram)

- `veiculo` (cadastro: patrimônio, placa, chassi, renavam, marca/modelo,
  cor, combustível, câmbio, km…), `revisao`, `pneus`, `bateria`, `motor`,
  `acidente` (danos, peças, valor) e `opcionais` (32 campos `smallint`:
  airbag, alarme, ar-condicionado, 4x4, GPS, teto solar… — **a única sem
  `id`**: a PK seria o próprio `veiculo`).
- **0 linhas em todas** — e no dump MariaDB original também: **0
  `INSERT INTO`**. Ou seja, **nunca teve dado** (diferente de `estacao`/
  `computador`, que foram cheios e depois retirados).
- **0 constraints em todo o schema** — nem PK. No dump original **não
  existe a palavra `primary`** (nem nas 7 tabelas): o app antigo não
  criava chave nenhuma; o importador trouxe o schema **como estava**.
  Colunas `veiculo integer` nas 6 filhas apontam para `veiculo.id` **por
  convenção, sem FK** (mesmo padrão de todo o legado).
- **Sem uso no sistema atual** (grep: nenhum código cita `veiculo`).
- Domínios que usaria se um dia voltar: `cor` (→ `auxiliar.cores`, 8),
  `combustivel`/`marca`/`modelo`/`especietipo` — **não têm domínio em
  `auxiliar`** (só `cores`); `municipio` → `auxiliar.cidade` (1).

### Achados

1. **Ordem §1 fechada** — 11 de 11 itens analisados (1 retirados para
   backup por decisão do dono, 2 unidos em `public.pessoas`, `biblia`
   fechado 7/7, `estacao`/`computador` retirados, `exames`, `juridico`,
   `auxiliar`, `usuario`, `veiculo` analisados).
2. **`veiculo` nunca teve dado e nunca teve PK** — dois "sempre" que
   separam esse schema de `estacao`/`computador` (que tinham dados).
3. **`usuario` é o único schema que nasceu por-usuário** — sinal de que o
   app antigo modelava lista por pessoa; se reviver, o modelo certo hoje é
   coluna `user_id`, não tabela com nome de gente.
4. **0 linhas de dado real** nos dois schemas (2 linhas são teste) — nada
   a preservar, nada a limpar; nenhuma duplicidade possível.

**Provas:** `psql` (`\d` nas 2 tabelas de `usuario`, `pg_constraint`,
`pg_sequences`, contagens via `query_to_xml`, estrutura das 7 de `veiculo`),
DDL do dump `usuario.sql.gz` e `veiculo.sql.gz` (grep `primary` = 0,
`INSERT INTO` = 0), grep de código.

**Estado:** **ordem §1 completa.** Em **20/12 (91ª parte)** o dono mandou:
*"essas duas tabelas pode colocar em backup, veiculos estava montando para
os meus carros, vamos terminar ela depois"* → dumps em
`data/legado_cartao_drakon_2026-12-19/bancos_retirados/usuario_veiculo_2026-12-20.sql.gz`
(2 linhas conferidas) e `DROP SCHEMA usuario CASCADE` + `DROP SCHEMA
veiculo CASCADE`. **Banco: 5 schemas, 79 tabelas.** O `veiculo` virou
**pendência nº 23** (TODO §9) para terminar com o modelo certo (PK, FK,
domínios). `usuario` sem tarefa (era teste).

> **→ FECHADA em 22/12/2026 (98ª parte, ordem do dono *"prossiga"*):**
> schema `veiculo` **recriado com o modelo certo** — 11 tabelas (as 7
> originais + 4 domínios novos: `combustivel`, `marca`, `modelo` com FK
> `marca`, `especietipo`), 11 PKs (`opcionais` com PK no próprio
> `veiculo`), 14 FKs (filhas `ON DELETE CASCADE`; `acidente.condutor` →
> `public.pessoas`; `cor` → `auxiliar.cores` e `municipio` →
> `auxiliar.cidade` — **varchar** no domínio, o legado tinha `integer`;
> `marca`/`modelo`/`combustivel`/`especietipo` → domínios novos), 31
> CHECKs `IN (0,1)` em `opcionais` com **DEFAULT 0** (sem default o
> insert exigia as 31 flags — achado na prova viva), `UNIQUE (placa)`,
> `bateria.marca`/`pneus.marca` `integer` → `text`, índices nas FKs.
> **Prova viva:** insert com domínios ✓; 4 violações corretas (FK
> condutor, CHECK flag, UNIQUE placa, FK cor) ✓; JOIN das 6 tabelas ✓;
> DELETE com CASCADE zerando tudo ✓. **0 linhas nas 11 tabelas** —
> banco: **6 schemas, 90 tabelas**. Dump de backup intacto.
