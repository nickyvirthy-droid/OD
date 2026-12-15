# Conversa Omega Drakon — 15/12/2026

> Continuação do turno de 14/12 (bloco nº 11→17 fechado, CI verde no run
> #1006). Este dia começa com a análise da pasta `Cod/`, a pedido do dono.

---

## 1. `Cod/` — o "lixo do Projeti" analisado, compactado e podado (02:4x–03:0x)

**Ordem do dono:** *"analise Cod, veja o que pode ser incorporado,
compacte o que for para guardar e apague o que pode ser baixado e não é
necessário"* — em partes, esta sendo a primeira.

### O que era (medido antes de tocar)

235 MB / 953 arquivos: o `Cod-*.zip` da HD `Backups` (155 MB, 952
entradas — conferido `testzip()` em 14/12) re-extraído por outra
ferramenta em 14/12 15:39. Além dele, uma pasta `AndroidManifest.xml/`
de **52 MB criada às 02:59 de 15/12** (extração do APK feita por outra
ferramenta — não havia processo segurando nada).

| Grupo | Itens | Destino |
|---|---|---|
| Material PM / Mapa Força | `efetivo.txt`, `Mapa*.txt`, `Mapa.csv`, 5 notebooks `pyautogui`, `42bpmi.png` | **arquivado** |
| Config Firebase | `app.txt`, `google-services.json` | **arquivado** (o JSON é idêntico ao do app) |
| Ferramentas Windows | `FileZillaPortable` + installer, `PuTTYPortable` + installer, `MQTT-Explorer`, `tailscale-setup` | **apagadas** (baixáveis) |
| APK órfão | `OmegaDrakon.apk` (51 MB, sha256 `b845c044…`) | **apagado** (site já serve 1.48.1+2092) |
| Extração do APK | `AndroidManifest.xml/` (52 MB) | **apagada** (lixo de extração) |

### O que pode ser incorporado: nada de novo

- As **10 referências úteis já estavam** byte a byte em
  `data/refs_todo/Projeti/Cod/` (fora do git) — conferi com `cmp`: 10/10
  **IGUAL** (5 notebooks + `efetivo.txt` + `Mapa*`);
- O formato real da escala do Orion já está documentado em
  `docs/PROJETI_REFERENCIA.md` §2 (14 colunas, blocos por unidade, as 2
  armadilhas de CSV), com exemplos **sintéticos** — nada a portar;
- `google-services.json` do `Cod/` = `app/android/app/google-services.json`
  (`cmp` IDENTICOS), projeto `nicky-e4f99`, pacote `com.omegadrakon.nicky`.

### Compactado (o que se guarda)

`~/pendentes_para_hd/Cod_Projeti_2026-12-15.7z` — **158 KiB**, 13
arquivos (notebooks, `Mapa*`, `efetivo.txt`, `app.txt`,
`google-services.json`, `42bpmi.png`), `chmod 600`, `7z t` = *Everything
is Ok* (301.495 B originais → 161.099 B). São **dados pessoais de
terceiros** (nomes/matrículas de policiais) — regra 16: a única cópia
fora do arquivo é o `data/refs_todo/` gitignored e o zip da HD.

### Apagado (re-baixável/reconstruível) — ~287 MB liberados

`FileZillaPortable` (82 MB) + installer (24 MB) ·
`PuTTYPortable` (6,6 MB) + installer (1,6 MB) ·
`MQTT-Explorer` (72 MB) · `tailscale-setup` (1,4 MB) ·
`OmegaDrakon.apk` (50 MB) · `AndroidManifest.xml/` (52 MB).

**Proteção:** `Cod/` entrou no `.gitignore` — se outra ferramenta
recriar a pasta, o dado pessoal não entra no git por acidente.

> **Correção (03:1x, cobrada pelo dono):** eu escrevi antes que o
> `/mnt/backups` "estava montado" — **errado**. Medido de novo:
> `/mnt/backups` é só um **diretório vazio** (mountpoint, 14/12 15:34);
> `findmnt` lista apenas MIDIA (`/dev/sdb1`) e Arquivos (`/dev/sdc1`) e o
> `lsblk` **não tem o disco de backup conectado**. A existência do
> `Cod-*.zip` (155 MB, 952 entradas, `testzip()` OK) é a medição de 14/12
> — **não foi re-verificada hoje**. Isso não muda a limpeza: os 13
> arquivos guardados têm cópia verificada em
> `~/pendentes_para_hd/Cod_Projeti_2026-12-15.7z`, as 10 refs estão em
> `data/refs_todo/` e o que foi apagado é re-baixável/reconstruível.

**Depois:** `Cod/` removida; nada no repo a referenciava (grep vazio);
`git status` limpo.

---

## 2. "Os dados dos policiais deveriam estar no banco de pessoas" (03:2x)

**Ordem do dono:** *"se esta tudo certo, apague a pasta Cod. os dados
dos policiais deveriam estar dentro do banco de dados de pessoas"*.

`Cod/` **já estava apagada** (passo 1) — o que faltava era **provar**
que o efetivo sobrevive no banco. Medido:

- existe `runtime/importa_pessoas.py` (importa o efetivo para a tabela
  `pessoas`, idempotente por matrícula) e a tabela **já tinha 92
  registros** no Postgres `od` (colunas `nome`, `posto`, `matricula`,
  `dv`, `viatura`, `unidade`, `fonte`, `atualizado_em`);
- extraí o `.7z` guardado para `/tmp` e rodei o próprio parser do
  importador (`carrega`): **185 linhas → 92 chaves únicas**;
- comparei com o banco **campo a campo**: **92 × 92 matrículas, 0
  diferença** em nome, posto, matrícula, DV, viatura e unidade (a
  primeira passada acusou 26 "diferenças" — era só a **ordem** das
  listas de viatura/unidade, não o conteúdo);
- `psql` confirmou 92 linhas; as fontes (`fonte`) no banco listam
  `efetivo.txt`, `MapaForca*.txt`, `Mapa.csv/txt` e `ler.ipynb`.

**Conclusão:** o dado dos policiais **está inteiro no banco** — apagar
`Cod/` não perdeu nada. Ficaram duas cópias fora do git, de propósito
(regra 16): o `.7z` em `~/pendentes_para_hd/` e as refs em
`data/refs_todo/Projeti/Cod/`. Os arquivos temporários da conferência
(`/tmp/opencode/cod_check`, `pessoas_db.csv`) foram **apagados**.

`runtime/importa_pessoas.py` recebeu uma nota no docstring: a pasta
`analise/Projeti/Cod` não existe mais; para reimportar, extrair o `.7z`
e rodar com `--dir PASTA`.

