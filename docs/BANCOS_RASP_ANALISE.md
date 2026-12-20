# Bancos do cartão antigo do Raspberry — análise (19/12/2026)

> Fonte: backup MariaDB de **10/08/2025** (`Alex/Backup/20250810-030001`),
> convertido e carregado no PostgreSQL do sistema (base `od`) por
> `tools/importar_bancos_rasp.py`. Na importação eram 9 schemas, 99 tabelas,
> 65 com dados, 34 vazias, 421.743 linhas; **hoje são 7 schemas e 88 tabelas**
> (saíram `nicky`, `pessoal`, `estacao` e `computador`). O schema `public` do sistema não foi
> tocado. O schema `nicky` (1 tabela vazia) foi retirado do banco em 19/12
> por decisão do dono; dump em
> `data/legado_cartao_drakon_2026-12-19/bancos_retirados/nicky_2026-12-19.sql.gz`
> (fora do Git). `pessoal` saiu em 20/12 (unido em `public.pessoas`) e
> `estacao` saiu em 20/12 (backup em
> `data/legado_cartao_drakon_2026-12-19/bancos_retirados/estacao_2026-12-20.sql.gz`).
> `computador` saiu em 20/12 (backup em
> `data/legado_cartao_drakon_2026-12-19/bancos_retirados/computador_2026-12-20.sql.gz`).
> Dados pessoais e clínicos **não** são reproduzidos aqui (só contagens e
> formatos). Originais preservados em
> `data/legado_cartao_drakon_2026-12-19/` (fora do Git).

## 1. Panorama

| Schema | Tabelas | Com dados | Linhas | O que é |
|---|---:|---:|---:|---|
| `biblia` | 7 | 7 | 404.351 | Bíblia em 13 traduções + cadastro de livros/estudos |
| `estacao` | 1 | 1 | 14.497 | leituras de temperatura/umidade de um sensor "Uno" — **retirado para backup em 20/12** (dono: recriar do zero no futuro) |
| `computador` | 1 | 1 | 2.457 | testes de velocidade de internet (2021) — **retirado para backup em 20/12** (medição como possibilidade futura) |
| `auxiliar` | 50 | 50 | 253 | **dicionários de padrão** (dono, 20/12: evitar digitação livre — "R" vs "Rua"); PK+UNIQUE no valor; consumidores: `pessoas` e `juridico`; 0 uso em código — **detalhe §17 das TABELAS** |
| `exames` | 3 | 3 | 20 | resultados de hemograma, sangue e urina |
| `pessoal` | 22 | 1 | 19 | cadastro de pessoas do sistema antigo (19 pessoas); 21 tabelas vazias |
| `juridico` | 6 | 1 | 1 | firmas/instituições (o dono: "não são pessoas mas tem email, telefone"); 1 firma, 5 tabelas vazias — **detalhe §16 das TABELAS** |
| `usuario` | 2 | 1 | 2 | tabelas por usuário do app antigo (`ALEX PROJETI_*`); 2 linhas de teste — **retirado para backup em 20/12** (dump conferido) — **detalhe §18 das TABELAS** |
| `veiculo` | 7 | 0 | 0 | todas vazias **sempre** (0 INSERTs no dump) e **sem PK** — **retirado para backup em 20/12**; dono vai terminar para os carros dele (pendência 23) — **detalhe §18** |

## 2. Detalhe por banco

### 2.1 `biblia` — o de maior valor e o mais íntegro

> **Conferido em 20/12/2026 (tabela por tabela):** `biblia.versoes` tem 14
> linhas — 13 traduções completas (66 livros, ~31.102–31.105 versículos) e a
> versão **Omega Drakon vazia**; os 794 textos vazios estão em 2 versões
> (793 na NTLH id 5, 1 na NVT id 7) e os 2 duplicados na Basic English
> id 11; 10 livros cadastrados (deuterocanônicos) não têm versículo.
> `biblia.livros` tem 76 livros (49 AT, 27 NT), 11 grupos, posições com
> buracos no AT (deuterocanônicos fora da faixa 1–39) e 4 campos de pesquisa
> (`liv_data`, `liv_assunto`, `liv_tema`, `liv_proposito`) vazios em 65 de
> 76 (só Gênesis e os 10 deuterocanônicos). Ver
> `docs/BANCOS_RASP_TABELAS.md` §5 e §6. **Schema fechado em 20/12 (7/7
> tabelas, 79ª parte):** `biblia.versiculos` tem 404.351 linhas (o número
> 404.494 era estimativa) em 13 versões (66 livros, 1.189 capítulos cada),
> 24.504 linhas com tags HTML, 10.433 com quebra de linha, 24.586 com espaço
> nas bordas, 2 duplicatas na Basic English; ligações só por valor, 0 FK,
> 0 órfãos. Fechamento e pendências da versão 14 em
> `docs/BANCOS_RASP_TABELAS.md` §11 e §12.
- **404.351 versículos**, **13 traduções com texto** (Almeida nas 6 versões,
  NVI, NVT, KJA, Basic English, NIV, ASV, Almeida Recebida, Almeida Antiga),
  todas com 66 livros e até 150 capítulos.
- **76 livros**, 2 testamentos, 11 grupos, 39 estudos (só referência e título;
  o texto dos 39 estudos está vazio), 1 autor.
- **Versão 14 "Omega Drakon" está vazia** (0 versículos) — parece reservada
  para uma tradução/paráfrase própria.
- **Falhas pontuais:** 793 versículos vazios na NTLH + 1 na NVT (794 no
  total) e **2 chaves repetidas** (vrs 11, liv 19, cap 76, v 1 e vrs 11,
  liv 43, cap 1, v 38). Nada que impeça o uso; dá para corrigir depois.
- `usuario.ALEX PROJETI_bíblia` (provável plano de leitura) está vazia;
  `usuario.ALEX PROJETI_teste` tem só 2 linhas de teste.

### 2.2 `estacao` — histórico curto da estação meteorológica

> **Conferido em 20/12/2026 (tabela por tabela, 80ª parte):** `estacao.dados`
> não tem PK, UNIQUE, FK nem índice; 0 nulos e 0 duplicatas; as 5 colunas
> `real` são todas preenchidas; `temperaturaf` e `indicef` são só a conversão
> para Fahrenheit de `temperaturac` e `indicec`; 14.496 intervalos (mediana
> 600 s; 10 buracos > 1 h, 3 > 1 dia). Ver
> `docs/BANCOS_RASP_TABELAS.md` §13. **Retirado para backup em 20/12/2026**
> (decisão do dono: estação desativada, recriar do zero com os campos
> certos) — dump em
> `data/legado_cartao_drakon_2026-12-19/bancos_retirados/estacao_2026-12-20.sql.gz`
> (fora do Git) e `DROP SCHEMA estacao CASCADE`; banco com 8 schemas e 89
> tabelas.
- 14.497 leituras, **1 sensor: "Uno"**, de **22/11/2023 a 18/03/2024**
  (~4 meses; 3.663 leituras nos últimos 30 dias).
- Intervalo típico de ~10 min (mediana 600 s); **10 buracos maiores que 1 h**
  (um deles de ~7,8 dias).
- Temperatura 18,0–49,0 °C; umidade 21–39 % (valores baixos para a região —
  conferir calibração/posição do sensor). Sem nulos.
- Não há coleta nova desde março/2024. Não há outro sensor.

### 2.3 `computador` — histórico de testes de internet

> **Conferido em 20/12/2026 (tabela por tabela, 82ª parte):** `computador.internet`
> tem 6 colunas NOT NULL, só PK `id` (ids 1–2.457, sequência em 2.457), sem
> UNIQUE/FK/outro índice; 0 nulos e 0 duplicatas de `datahora`. Unidades
> confirmadas no código legado `SpeedMonitor/speed.py`: ping em ms, download
> e upload em Mbps, perdido em %. Mediana de ~1 h entre testes; 7 buracos
> > 2 h (2 > 1 dia). Ver `docs/BANCOS_RASP_TABELAS.md` §14. **Retirado para
> backup em 20/12/2026** (dono: *"mande para backup"*); o sistema não mede
> velocidade hoje; recriar só como possibilidade futura (TODO).
- 2.457 testes de **14/03/2021 a 12/06/2021** (~3 meses). Campos: `datahora`,
  `download`, `upload`, `ping`, `perdido` (unidades provavelmente Mbps/ms/%,
  não documentadas).
- Médias: download 88,5 · upload 57,5 · ping 6,5 ms · perda 0,3 %. Faixas:
  download 0,9–94,8 · upload 1,1–76,6 · ping 0,7–46,8 ms · perda até 25,7.
- Upload sobe de ~29 (março) para ~73 (junho). Sem duplicados.

### 2.4 `exames` — dados clínicos sensíveis

> **Conferido em 20/12/2026 (tabela por tabela, 84ª parte):** as 3 tabelas
> (`Hemograma` 7, `Sangue` 7, `UrinaT1` 6) têm PK em `id` e UNIQUE em `data`,
> sem FK; ids 1–7 / 1–7 / 1–6; sem outros índices. `nome` = 95 nos 20
> registros (liga por valor a `public.pessoas.id` 95, origem `pessoal`);
> datas de 20/01/2018 a 18/01/2023 (Hemograma e Sangue com as mesmas 7 datas;
> UrinaT1 com as 6 primeiras). Dados clínicos privados, acesso só admin;
> tabela viva (o dono continua atualizando). Nenhum valor clínico copiado.
> Ver `docs/BANCOS_RASP_TABELAS.md` §15.
- 20 registros: `Hemograma` 7, `Sangue` 7, `UrinaT1` 6, de **20/01/2018 a
  18/01/2023**.
- Todos ligados a **um único titular** (`nome` = id do titular na tabela
  única `public.pessoas`: hoje **95**, origem `pessoal`; era o id 1 de
  `pessoal.principal`, remapeado em 20/12).
- Contém valores clínicos e morfologia — **não expor em chat/LLM/público**.

### 2.5 `pessoal` — cadastro de pessoas do sistema antigo (dados pessoais sensíveis)
- **Para que servia (dono, 19/12):** cadastro de pessoas — usuários do
  sistema, amigos, conhecidos, seres humanos em geral.
- Só `principal` tem dados: **19 registros**, ids 1–19. Nascimentos de
  1903 a 2000; todos com e-mail, CPF, senha, `chave` e `bot` preenchidos.
- **Senhas antigas:** 17 com 32 caracteres (aspecto de hash MD5), 1 com 3 e
  1 com 8 (fracas/curtas). **Não servem para autenticar o OmegaDrakon** — o
  sistema tem login próprio. Em 19/12 as colunas `senha`/`chave`/`lembrete`
  foram limpas no PostgreSQL (dump prévio em backup). Em 20/12 o dono
  corrigiu o entendimento: **não era para o cofre** — os 19 itens
  `LEGADO_PESSOAL_PRINCIPAL_01..19` foram removidos do Vaultwarden. Na mesma
  data mandou **unir as bases de pessoas**: `public.users` +
  `public.pessoas` + `pessoal.principal` → **`public.pessoas`** (113 linhas:
  2 contas, 92 efetivo, 19 pessoal; coluna `origem`). `pessoal.principal` e
  o schema `pessoal` (22 tabelas) saíram do banco depois do backup.
- `situacao` = 1 em todos; `privilegio` 0–9 (10 pessoas no nível 9).
- As outras 21 tabelas (documentos, dependentes, família, profissão, saúde,
  etc.) estão **vazias**. `alteradoem`/`criadoem` não foram analisados por
  poderem identificar pessoas.

### 2.6 `juridico` — firmas e instituições (não são pessoas)

- **6 tabelas, 1 linha no schema inteiro:** só `firma` tem registro (nome e
  CNPJ preenchidos, **sem** responsável ligado, sem data de fundação, sem
  situação/classificação). `anexo`, `contatoout`, `contatos`, `fone` e
  `observacoes` **vazias**. Dado de terceiro/empresa — tratar como sensível.
- **O dono descreveu o propósito (20/12):** *"firmas, instituições
  financeiras que não são pessoas mas tem email, telefone, etc"* — bate com a
  estrutura: `fone` (telefone), `contatoout` (e-mail/site por `tipo`),
  `contatos` (endereço), `anexo` e `observacoes`. **Hoje não há e-mail
  nenhum gravado** (a coluna de e-mail em `firma` não existe; o de
  `contatoout` está vazio).
- **Três lacunas medidas para o futuro cadastro de firmas:** (a) **nenhuma
  coluna liga as 5 tabelas à `firma`** (não existe `firma_id` — o modelo era
  de firma única, `AUTO_INCREMENT=2`); (b) `observacoes.obs` é **bytea** (BLOB
  antigo), texto em binário; (c) endereço é 100% por código de `auxiliar`
  (`logra`, `cidade` etc.), sem rua por extenso.
- Detalhe completo (estrutura, domínios, chaves, provas) em
  `docs/BANCOS_RASP_TABELAS.md` §16.
- **Refeito pela Opção B em 20/12 (94ª, ordem do dono):** `firma_id` + FK
  + índice nas 5 filhas, `UNIQUE (cnpj)` no lugar de `(cnpj, ie)` e
  `obs` `bytea` → `text`; dump de segurança antes. Ver §16 (nota 94ª).

### 2.7 `veiculo` e `nicky` (retirado do banco)
- `nicky.conversa` estava **vazia** e o schema foi **retirado do PostgreSQL**
  em 19/12 (dump em backup, fora do Git; decisão do dono: era do sistema
  antigo, não vamos usar). As 76 conversas antigas (e mais 50 do Nicky0)
  continuam nos logs de arquivo (`data/legado_cartao_drakon_2026-12-19/home_alex/Alex/Nicky/...`).
- `veiculo`: 7 tabelas e **nenhum registro — e nunca teve** (0 `INSERT INTO`
  no dump MariaDB original). **0 constraints em todo o schema** (nem PK: a
  palavra `primary` não existe no dump). Só `cores` em `auxiliar` cobre um
  campo dele (`cor`); combustível/marca/modelo não têm domínio.
  Detalhe em `docs/BANCOS_RASP_TABELAS.md` §18.

### 2.8 `auxiliar` — dicionários de padrão (o dono, 20/12: *"uso para não
digit­ar coisas repetidas e manter o padrão — Rua General Osório, uns
digitam R no lugar de rua…"*)

- **50 tabelas, 253 linhas, 0 vazias** — todas com o mesmo desenho: 2
  colunas (`id` + valor), **PK + UNIQUE na coluna de valor** (impede o
  termo repetido, que é exatamente a proteção contra a digitação livre),
  sem FK e sem índice. `id` `varchar` em 48 (código alfanumérico: `F`,
  `19400-000`) e `integer` em 2.
- **Consumidores hoje:** `public.pessoas` (sexo, sangue, religião,
  escolaridade, situação, privilégio) e `juridico` (13 campos de endereço/
  contato, por nome de coluna sem FK). **Nenhum código do sistema** lê
  `auxiliar` (grep: só o importador cita o nome).
- **Achados:** `pessoas.sexo` com **1 valor fora do domínio (`Ma`)** —
  **padronizado na 94ª (ordem do dono):** domínio numérico `0`/`1`/`2`
  (Não definido/Masculino/Feminino) e `pessoas.sexo` → `smallint NOT NULL
  DEFAULT 0` (o `Ma` virou 1); `pessoas.privilegio` com **18 de 19 fora
  do domínio** (domínio `0/P/U`, dados `0`–`9`) — **dono confirmou na
  94ª:** privilégio é **escala numérica sem domínio** (9 usuário comum,
  8 usuário com senha, … 0 master), então os dados estão certos e
  **`auxiliar.privilegio` é que está errada** (decisão pendente);
  preenchimento baixíssimo em `pessoas` (sexo 7/113, sangue/religião/
  escolaridade 1 cada); ~30 domínios órfãos do cadastro antigo (`delito`,
  `armatipo`, `dms`…); **0 valores repetidos internos** (bate com a
  varredura da 87ª).
- Detalhe completo (tabela de domínios × consumidores, achados, provas) em
  `docs/BANCOS_RASP_TABELAS.md` §17.
- `usuario` (2 tabelas, 2 linhas de teste; nome por usuário
  `ALEX PROJETI_<algo>`) e `veiculo` (7 vazias) analisados na 90ª e
  **retirados para backup em 20/12 (91ª)** —
  `docs/BANCOS_RASP_TABELAS.md` §18. **Ordem §1 fechada (11/11).**
  `veiculo` volta como pendência nº 23 (os carros do dono).

## 3. Relações e riscos
- **Não há chaves estrangeiras declaradas.** As ligações são por convenção:
  `exames.*.nome` → `public.pessoas.id` (origem `pessoal`; era o id 1 de
  `pessoal.principal`, hoje 95 — confirmado nos três exames);
  `juridico.firma.responsavel` → `public.pessoas.id` (origem `pessoal`;
  vazio no único registro); `auxiliar.*.id` → códigos textuais usados em
  `pessoal.principal` (hoje linhas `origem='pessoal'` de `public.pessoas`).
- **Sensibilidade:** `public.pessoas` (campos de origem `pessoal`), `exames`
  e `juridico` têm dados pessoais, clínicos e de empresa. Devem ficar fora de
  respostas públicas, do chat e do RAG; se virarem consulta, só em área
  administrativa com controle de acesso.
- **Senhas antigas:** não reutilizar; já saíram do banco (colunas vazias,
  dump em backup) e não ficam no cofre.
- **Qualidade:** `biblia` tem 794 textos vazios e 2 duplicados; `estacao`
  tem 10 buracos e umidade com cara de calibração; os demais estão
  consistentes. `veiculo` (7 tabelas) e as demais
  27 tabelas vazias não têm dado útil por enquanto.
- **Conversão aplicada na carga:** `AUTO_INCREMENT` → identidade; datas zero
  do MySQL → NULL; sem `KEY`/`FULLTEXT`/`COMMENT`/`ENGINE`/`COLLATE`.

## 4. Usos propostos (a decidir com o dono)
1. **Bíblia:** consulta por referência e busca por palavra (ação no
   assistant/API) e/ou página de leitura. Decidir se entra no RAG (a Bíblia
   não é o AIML barrado em 14/12) e se a versão "Omega Drakon" (vazia)
   fica reservada.
2. **Estação + internet:** página/relatório de histórico no painel; não há
   coleta atual. Decidir se o monitoramento novo (quando o Pi voltar) passa
   a gravar nesses mesmos schemas.
3. **Pessoas/exames/jurídico:** as bases de pessoas já foram unidas em
   `public.pessoas` (20/12: 2 contas, 92 efetivo, 19 cadastro antigo).
   Decidir se os campos pessoais/de saúde aparecem em módulo restrito no
   admin. Não levar para chat/LLM.
4. **Nicky:** **decidido pelo dono em 19/12 — não usar** (era do sistema
   antigo). O schema `nicky` foi retirado do PostgreSQL para backup; os 126
   logs em arquivo ficam como arquivo morto.
5. **Limpeza:** corrigir os 794 versículos vazios/2 duplicados? As senhas
   antigas de `pessoal.principal` **já saíram** (19/12: colunas limpas no
   banco; 20/12: itens removidos do cofre, que não era o destino certo —
   ficam só no dump de backup).

## 5. Dúvidas abertas
- Para que usar primeiro e com qual forma de acesso (chat, API, página do
  site, painel admin)?
- A Bíblia deve responder no chat (consulta direta, sem inventar) ou só
  ficar disponível para consulta?
- Os dados de saúde/pessoais podem aparecer no admin ou ficam só no banco?
- O sensor "Uno" ainda existe? A coleta nova pode continuar nesse schema?

## 6. Compatibilidade com o sistema e análise tabela por tabela

Em 19/12 o schema `public` tinha 14 tabelas e **nenhuma tinha o mesmo nome**
nem chave estrangeira ligada aos schemas do cartão. As únicas candidatas por
conteúdo eram `nicky.conversa` (≈ `conversation_messages`, mas com estrutura
diferente e vazia — schema **retirado para backup** em 19/12 por decisão do
dono) e `pessoal.principal` (≈ `users`/`pessoas`, sem chaves em comum).
**Em 20/12 o dono mandou unir as bases de pessoas:** `public.users` +
`public.pessoas` + `pessoal.principal` → **`public.pessoas`** (113 linhas,
coluna `origem`); `users` e o schema `pessoal` foram para backup e saíram do
banco (o `public` ficou com 13 tabelas). A análise uma a uma, com a ordem
escolhida, está em `docs/BANCOS_RASP_TABELAS.md` (seções 3 e 4; próxima:
`biblia.versoes`).

## 7. Como consultar (exemplos, seguro para rodar)
```bash
set -a; . ./.env; set +a
psql "$OD_DB_URL" -c 'select count(*) from biblia.versiculos;'
psql "$OD_DB_URL" -c "select vrs_nome from biblia.versoes order by 1;"
psql "$OD_DB_URL" -c 'select sensor, min(data), max(data) from estacao.dados group by 1;'
```
