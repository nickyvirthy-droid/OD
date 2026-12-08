# Análise completa da caixa de entrada `analise/` — 18 arquivos, 447 MB (regra 22)

**Data:** 08/12/2026
**Autor:** Freebuff (Buffy) — DeepSeek V4.1 Flash Efficient
**Ordem do dono:** *"liste as pendências, vamos para a próxima"* — a próxima da
fila por antiguidade é esta caixa de entrada, parada desde 21/05.
**Regra aplicada:** 22 de `iniciar/RULES.md` — inventário medido, para que
serve (conteúdo lido, não o nome), se o sistema pode usar, se já existe
equivalente, pros e contras, destino proposto.

> **Nada foi movido, apagado nem publicado.** A regra 7 diz que o destino final
> do que é do dono só acontece com a aprovação dele; aqui a análise **propõe**.
> O que já ficou registrado são os checkboxes em `docs/ANALISE_SISTEMA_TODO.md`.

## 1. Inventário medido

`du -sh analise/` = **447 MB**, `find -type f` = **18 arquivos**; 6 `.zip`,
6 `.txt`, 2 `.pdf`, 2 `.exe`, 1 `.docx`, 1 `.jpeg`. Idade por mtime: o mais
antigo é de **23/04** (`Sem Parar.txt`) e o mais novo de **14/11**
(`new 1.txt`); nenhum é de dezembro.

A pasta é **ignorada pelo git** (`.gitignore:194`), com **0 arquivos
versionados** e nenhum commit tocando `analise/` — então nada daqui vazou para
o histórico do repositório.

Um arquivo concentra **96% do peso**: `Bambu_Studio_win-v02.08.02.61.exe`
(429 MB). Os outros 17 somam 18 MB.

## 2. Tabela-resumo (o que fazer com cada um)

| # | Arquivo | O que é (medido) | Destino proposto |
|---|---|---|---|
| 1 | `15 Second ADB Installer v1.4.3.zip` | Instalador **Windows** de ADB + drivers | Referência/arquivo fora do repo |
| 2 | `Bambu_Studio_win-v02.08.02.61.exe` | Slicer **Windows** da Bambu Lab A1 | Referência fora do repo |
| 3 | `converted.docx` | `.docx` sem texto (2 chars) | Lixo |
| 4 | `LAUDO IC JULIANA F DOS STOS.pdf` | Laudo pericial sigiloso (IC/PC 45.234/2026) | Documento pessoal, **fora do projeto** |
| 5 | `new 1.txt` | **Chaves de API em claro** (OpenRouter + NVIDIA) | Chaves → `.env`; arquivo → lixo |
| 6 | `Nicky Virthy-…zip` | 21 arquivos: `.docx` dos docs do repo + manual de marca | Referência (só o que não é duplicata) |
| 7 | `Novo(a) Documento de Texto.txt` | Recado do sistema v1.35.0 (17/10) | Referência histórica / lixo |
| 8 | `nvidia.txt` | Scripts NVIDIA NIM com **chave em claro** | Chave → `.env`; arquivo → lixo |
| 9 | `OpenClaude-Portable-main.zip` | Agente portátil (MIT), 9 provedores | Referência |
| 10 | `OpenClaude-Portable.txt` | URL do repo + **chave em claro** | Chave → `.env`; arquivo → lixo |
| 11 | `platform-tools-latest-windows.zip` | ADB/fastboot **Windows** | Referência/arquivo fora do repo |
| 12 | `portas.txt` | Inventário de portas de 29/10 (32 relevantes) | **Incorporar** como `docs/PORTAS.md` |
| 13 | `Sem Parar.txt` | Dicas de `screen` | Lixo |
| 14 | `uad_gui-windows.exe` | Universal Android Debloater (Windows) | Referência/arquivo fora do repo |
| 15 | `universal-android-debloater-main.zip` | Fonte Rust do UAD | Referência |
| 16 | `USL5JGT652G.pdf` | Comprovante de rendimentos PMESP (IRRF) | Documento fiscal, **fora do projeto** |
| 17 | `WhatsApp Image …jpeg` | Fan art Game of Thrones (P&B) | Referência — **não publicar** |
| 18 | `XiaomiADBFastbootTools-master.zip` | Ferramenta Windows p/ Xiaomi | Referência/arquivo fora do repo |

## 3. Análise por item (a–f)

### 3.1 Ferramentas Android (itens 1, 9, 11, 14, 15, 18)

**(a)** 6 pacotes, **28,4 MB** no total: instalador de ADB, platform-tools
Windows, UAD (executável **e** fonte em Rust), ferramenta Xiaomi e o
OpenClaude Portable. **(b)** Todos servem para **mexer no celular**
(desbloatar, instalar APK, flash de firmware) ou para um agente portátil de
codificação. **(c)** O sistema **não pode incorporar**: são binários **Windows**
(`.exe`/`.zip` com `adb.exe`) e o servidor é Ubuntu; `adb`, `fastboot` e
`scrcpy` **não estão instalados** aqui. **(d)** O repositório **não tem
equivalente**: não há automação de celular no código, e os itens de APK do TODO
tratam de *build* do app, não de debloat. **(e)** **Pró:** úteis no PC Windows
do dono, e o UAD/Xiaomi são as ferramentas certas para o item “celular”.
**Contra:** 28 MB de binários estranhos ao projeto, sem licença revisada, e o
`uad_gui-windows.exe` e o instalador de ADB **não têm assinatura conferida**
(baixados de fontes de terceiros). **(f)** Mover para
`~/Arquivos/Tools/Android/` (fora do repo) ou descartar, já que são downloads
públicos e recuperáveis. **Decisão do dono.**

### 3.2 Bambu Studio (item 2)

**(a)** 429 MB, instalador **Windows** v02.08.02.61. **(b)** Slicer da
impressora **Bambu Lab A1** do dono — o TODO já registra essa compra
(`Bambu Lab A1 Combo`, série 03900D5C1505432, NF 10216, preço 4.306).
**(c)** Não: é GUI Windows para fatiar modelos; o servidor não imprime.
**(d)** Não existe equivalente no projeto. **(e)** **Pró:** é o software
oficial da impressora dele. **Contra:** ocupa 96% da caixa de entrada; versão
02.08.02.61 **já deve estar defasada** (o app se atualiza sozinho) e o
instalador é recuperável no site oficial. **(f)** Guardar em
`~/Arquivos/Tools/Bambu/` ou apagar; **no repositório não fica**.

### 3.3 Documentos pessoais e sigilosos (itens 4 e 16)

**(a)** `LAUDO IC JULIANA F DOS STOS.pdf` (175 KB, 24/04) e
`USL5JGT652G.pdf` (12 KB, 21/05). **(b)** Lido no PDF, não no nome: o primeiro
é um **laudo pericial do Instituto de Criminalística** (Secretaria de Segurança
Pública, laudo 45.234/2026, assinado digitalmente); o segundo é um
**comprovante de rendimentos pagos e retenção de IRRF da PMESP** (gerado pelo
CIAF/iTextSharp, 2 páginas). **(c)** **Não** — nada disso é insumo do sistema,
e o servidor não é cofre de documento de terceiro. **(d)** Não há equivalente
nem deve haver. **(e)** **Pró:** sair da pasta de trabalho evita que apareçam
num `ls`, num backup do repo ou numa sessão de IA. **Contra:** mover errado
pode atrapalhar o dono a localizar documento legal. **(f)** Mover para
`~/Arquivos/Documentos/` (laudos/IR), **fora do projeto**, ou o dono indica o
lugar. **Nunca** entram em `site/`, docs ou Git.

### 3.4 Chaves de API em texto claro (itens 5, 8, 10) — **achado de segurança**

**(a)** Três arquivos pequenos (312 B, 1,7 KB, 187 B). **(b)** Contêm **chaves
vivas** de OpenRouter (`sk-or-v1-…`) e NVIDIA NIM (`nvapi-…`), duas delas
repetidas em mais de um arquivo, junto com URLs de console e trechos de código
`requests`. **(c)** Sim, mas **não desse jeito**: `orquestrador.py` já fala com
provedores NVIDIA NIM como CLI/rota de cascata, e o `.env` **não tem**
`OPENROUTER_API_KEY` nem `NVIDIA_API_KEY` (`grep -c` = 0) — ou seja, esse é o
**único** lugar onde as chaves existem hoje, e em claro. **(d)** O padrão de
segredo da casa é `.env` (regra 10), e o cofre (Vaultwarden) já é integrado.
**(e)** **Pró:** centralizar em `.env`/cofre permite usar OpenRouter como
provedor de reserva e tira o segredo do disco solto. **Contra:** mover exige
ordem; e como as chaves ficaram meses em texto claro, o certo é
**rotacionar** ao movê-las. **(f)** Copiar para `.env` (sem eco em log/doc),
**rotacionar** nas duas consoles e apagar os três `.txt` — tudo com aprovação
do dono.

### 3.5 Inventário de portas (item 12) — **incorporável**

**(a)** 3,3 KB, 29/10. **(b)** Medição real do próprio servidor: **255 sockets
TCP** escutando, sendo 200 na faixa 8600-8699 do AzuraCast; o texto separa o
que está aberto na rede interna (22, 8000, 8001, 8090, 8091, 8100, 8123, 8200,
8400, 8410, 8420, 8430, 8443, 8445, 8446, 8466, 8470, 8480, 8765…) do que é só
local. **(c)** Sim: é documentação de infraestrutura. **(d)** Comparei porta a
porta com `docs/CONTINUIDADE.md`: das **32** portas citadas, **31 não estão
lá** (só uma coincide). Ou seja, **não há equivalente** — o conhecimento está
só nesse `.txt` na caixa de entrada. **(e)** **Pró:** vira `docs/PORTAS.md` e
responde “o que está aberto nesta máquina?” sem `ss -tlnp` no susto. **Contra:**
o retrato é de **29/10** e pode ter envelhecido; precisa de um carimbo de data
e de uma nova medição. **(f)** **Incorporar** em `docs/PORTAS.md`, com a data
da medição original, e abrir checkbox para regenerar medido.

### 3.6 Pacote “Nicky Virthy” (item 6)

**(a)** 8,8 MB, 21 entradas: 15 `.docx` (`README`, `DEPLOYMENT`,
`API_REFERENCE`, `ARCHITECTURE`, `CHANGELOG`, `CONTRIBUTING`, `tree`,
`Servidor Dell`, `Nicky`, prompt v0.35/v0.40, manual de identidade, templates,
pacote de marca), 1 PDF e 2 PNGs de 17/05. **(b)** É uma **exportação em Word
da documentação do próprio projeto** mais material de marca. **(c)** Só as
partes que não existem no repo. **(d)** Os `.docx` de README/DEPLOYMENT/
API_REFERENCE/ARCHITECTURE/CHANGELOG/CONTRIBUTING **duplicam** arquivos que
estão em `docs/` e na raiz — e o `.docx` é pior (não versiona, não linka, não
atualiza). **(e)** **Pró:** há material de marca genuíno (manual de identidade,
templates oficiais, 2 imagens) que pode servir ao `site/`. **Contra:** 8,8 MB
em `.docx` para reter o que já está versionado. **(f)** Extrair **só** manual
de identidade/templates/imagens para `docs/marca/` ou `site/` (se o dono
quiser) e descartar os `.docx` duplicados.

### 3.7 Sobras (itens 3, 7, 13, 17)

- **`converted.docx` (1,4 MB):** docx **sem texto** (2 caracteres extraídos) —
  conversão que falhou. **Lixo.**
- **`Novo(a) Documento de Texto.txt` (31 KB):** recado do sistema de
  **17/10, v1.35.0** sobre o cofre ligado. É histórico: a versão atual é
  **1.48.1**. **Referência** (ou lixo, já que o CHANGELOG cobre aquele período).
- **`Sem Parar.txt` (255 B):** atalhos de `screen` (`Ctrl+A D`, `screen -r`).
  Conhecimento de bolso. **Lixo** (ou uma linha no `CONTINUIDADE`).
- **`WhatsApp Image …jpeg` (539 KB, 25/08):** fan art **Game of Thrones**
  (Jon Snow, Daenerys, Trono de Ferro), arte-final em P&B. **Pró:** ilustração
  boa para a galeria. **Contra:** usa **marca e personagens de terceiros** —
  publicar em `site/` é risco de direitos autorais, e o projeto já tem a
  coleção de avatares própria. **Referência**, não publicação.

## 4. Comparação com o Legado

Não há equivalente no Legado para nenhum dos 18 itens: o que existe lá de
celular/impressora é documentação, não ferramenta. As únicas duplicatas reais
são **internas** (o pacote “Nicky Virthy” repetindo `docs/`) e a **única**
informação sem cópia em lugar nenhum é o **inventário de portas**.

## 5. O que precisa do dono (regra 7) — nenhum item executado ainda

1. **Segurança (mais urgente):** autorizar mover as chaves para `.env` e
   **rotacionar** OpenRouter/NVIDIA, apagando os três `.txt`.
2. **Documento sigiloso:** indicar a pasta de destino do laudo e do comprovante
   de IRRF (sugestão: `~/Arquivos/Documentos/`).
3. **Binários Windows (458 MB):** guardar em `~/Arquivos/Tools/` ou descartar.
4. **Pacote “Nicky Virthy”:** quer o material de marca no `site/`/`docs/marca/`?
5. **`portas.txt`:** incorporar em `docs/PORTAS.md` (é o único que eu faço sem
   tocar em nada do dono, porque é texto novo no repo).

## 6. Próximo passo

`docs/PORTAS.md` nasce desta análise (a única incorporação sem risco), e os
itens 1–4 acima entram como checkbox no TODO aguardando a palavra do dono.
