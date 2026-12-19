# Cartão antigo do Raspberry Pi (`drakon`) — análise, absorção e melhorias

> **Data:** 19/12/2026 · **Autor:** Freebuff (Buffy)
> **Origem:** cartão SD de 29 GB (`/dev/sdd`, leitor USB) que o dono ligou ao
> servidor para receber o Raspberry Pi OS Lite 64-bit do segundo nó
> (`docs/SEGUNDO_NO.md`). **Pedido do dono:** *"antes de gravar analise o que
> tem dentro"* e *"siga o padrão, faça a análise, absorção daquilo que seja
> útil, estudo daquilo que pode ser melhorado"*.
> **Regra aplicada:** o cartão foi lido **somente leitura** (montagem `ro`),
> nada foi alterado nele antes da análise e da cópia de preservação.

---

## 1. Inventário medido

| Item | Valor |
|---|---|
| Cartão | 28,9 GB (`/dev/sdd`), USB, removível |
| Partições | `sdd1` 512 MB FAT (`bootfs`), `sdd2` 28,4 GB ext4 (`rootfs`) |
| Ocupação | 13 GB usados (47%) — 15 GB livres |
| Sistema | Raspbian GNU/Linux 12 (bookworm), **32 bits** (armhf), build 15/03/2024 (stage4, com desktop), hostname `drakon`, usuário `alex` |
| Última atividade | 15/11/2025 (arquivos de 2024 e 2025) |
| Usuário em `/home/alex` | 860 arquivos em `Alex/`; 1554 arquivos nas pastas preservadas (com site e dados) |
| Serviços habilitados | casaos (+ app management/gateway/storage/message-bus/user), docker + containerd, apache2, mariadb, smbd/nmbd, rclone, mosquitto, nfs-client, cups, avahi, ssh, NetworkManager, bluetooth |
| Containers/apps | CasaOS; 1 app instalado: `big-bear-wordpress` (WordPress; `/DATA/AppData/big-bear-wordpress`), sem conteúdo |
| Docker / CasaOS | 1,9 GB + 53 MB |

Distribuição do que o cartão tinha (fora o sistema e o Docker):

| Pasta | Tamanho | Conteúdo |
|---|---|---|
| `/var/www/html` | 700 MB | Site PHP antigo ("Omega Drakon"): páginas, `projeti/` (portfólio CNC/plotter/3D, 511 MB), `card/` (fotos de clientes, 99 MB), `artes/` (45 MB), `nicky/` (galeria de vídeos, 26 MB), `fotos/`, `docs/` (certificados e documentos), `kiosk/` (páginas PHP de relógio/tempo) |
| `/home/alex/Alex` | 335 MB | `Backup/` (280 MB: dumps SQL de 10 bancos, 2022→2025; `dbbackup.py`; `bancos.txt`), `Nicky/` (31 MB: AIML + `PascAlice.exe` + 76 logs de conversa 2022→2025 + scripts Python), `Desenvolvimento/` (24 MB: `Nicky/` AIML, `Nicky0/` logs 2021→2022, `Clima`, `Tradutor`, `Wiki`, `Tela`, `Fala`, `Kernel.py`, `Auxiliares`), `Inicio/`, `Kiosk/`, `Cuco/`, `Noip/`, `SpeedMonitor/` |
| `/home/alex/Bookshelf` | 197 MB | ~70 livros (EPUB/MOBI/PDF) |
| `DATA/` | 17 MB | `Media/Movies`, `Music`, `TV Shows`, `AppData` |
| `/home/alex/nvirt` | 65 MB | venv Python |
| `/home/alex/.config` + `.cache` | 319 MB | configuração/cache de programas de desktop |
| `RaspController/monitoring_v12.py` | 12 KB | script de monitoramento de CPU/RAM/rede (do app RaspiController) |
| `/opt` | 9 MB | containerd, pigpio, WidevineCdm |

Os 10 bancos de `Alex/Backup/bancos.txt`: `auxiliar`, `biblia`, `computador`,
`estacao`, `exames`, `juridico`, `nicky`, `pessoal`, `usuario`, `veiculo`.

## 2. Para que serve (o que era o `drakon`)

O cartão era o **segundo nó antigo do dono**, um Pi usado ao mesmo tempo como:

- **mini-servidor da casa** (CasaOS + Docker, WordPress, MariaDB com 10
  bancos, Samba, NFS, Apache/PHP, Mosquitto MQTT, rclone);
- **site pessoal antigo** em PHP ("Omega Drakon": portfólio Projeti,
  fotos, artes, documentos, galeria de vídeos do Nicky);
- **protótipo do Nicky** — o Nicky antigo em AIML (motor `PascAlice.exe` em
  Delphi, sets AIML, 76 logs de conversa em `Alex/Nicky/conversa` + logs
  mais antigos em `Desenvolvimento/Nicky0/conversa`, 2021→2025) e uma versão
  Python (`nicky.py`) que ligava AIML + MQTT + tradutor Google + MySQL;
- **quiosque** (Chromium kiosk em `Alex/Kiosk`), **monitoração** local
  (`RaspController/monitoring_v12.py`) e automação de início (`Alex/Inicio`).

## 3. O que já existe equivalente (medido, não presumido)

- **Nicky AIML:** o material AIML já foi analisado em 22/10/2026 em
  `docs/ANALISE_AIML_NICKY.md` (`analise/AIML/` tinha 1406 arquivos / 338 MB,
  incluindo "Nicky Desenvolvimento" com `PascAlice.exe` e 66 logs de
  2022→2024). O cartão traz uma versão **parcial** desse material (~200
  arquivos) e **alguns logs a mais** (até julho/2025) + a pasta Nicky0
  (2021→2022). Nada do AIML entra no RAG (decisão do dono em 14/12/2026).
- **Documentos do Nicky:** `Legado/Nicky` e `Legado/Nicky Virthy` têm a
  documentação das versões (v0.1→v0.7), mas **não** têm estes logs/AIML.
- **Projeti:** `docs/PROJETI_REFERENCIA.md` já cobre o material do Orion
  (dados de terceiros, fora do Git). O site `projeti/` do cartão é portfólio
  pessoal de imagens (CNC/plotter/3D), sem relação com o RAG atual.
- **Sistema atual:** o OmegaDrakon já roda no servidor (Postgres/Homebox/
  etc.); nada deste cartão é serviço ativo hoje.

## 4. Absorção — o que foi preservado antes da gravação

Antes de apagar o cartão, todo o **conteúdo próprio do dono** foi copiado
para um único lugar:

**`data/legado_cartao_drakon_2026-12-19/`** — 1,3 GB, 1558 arquivos:

| Caminho no arquivo | Origem no cartão |
|---|---|
| `home_alex/Alex/` | `Alex/`: Nicky (AIML + logs + scripts), Backup (dumps SQL + `dbbackup.py` + `bancos.txt`), Desenvolvimento, Inicio, Kiosk, Cuco, Noip, SpeedMonitor |
| `home_alex/Bookshelf/` | livros |
| `home_alex/Documents/`, `Downloads/`, `Pictures/`, `Videos/`, `Music/`, `Desktop/`, `Public/` | pastas pessoais |
| `home_alex/bash_history.txt` | `.bash_history` |
| `home_alex/RaspController/` | `monitoring_v12.py` |
| `home_alex/DATA/` | `DATA/` (Media + AppData do WordPress) |
| `var_www_html/` | `/var/www/html` (site PHP antigo inteiro) |
| `etc_resumo/` | `hostname`, `os-release` e lista de serviços habilitados (texto) |
| `README.md` | explica o arquivo (índice local) |

- **Conferência:** origem e destino com **1554 arquivos** (fora os resumos);
  `rsync --checksum --dry-run` sem nenhuma diferença.
- **Onde fica:** `data/` está no `.gitignore` (não vai para o Git público)
  e é **incluído no snapshot da HD** (`core/hd_backup.py`: o repositório
  inteiro entra, exceto `.venv`, `backups/` e `data/vector_memory`). Ou seja,
  os dados ganham a cópia fria da HD Arquivos no próximo snapshot.
- **Privacidade:** o arquivo tem dados pessoais do dono (dumps de `pessoal`,
  `exames`, `juridico`, `usuario`; livros; fotos; certificados). **Não vai
  para `site/`, nem para `docs/`, nem para o Git.**
- **Segurança:** os scripts antigos (`Alex/Nicky/db.py` e
  `Alex/Backup/dbbackup.py`) têm **senha do MySQL em texto puro** e o setup
  do root antigo. O valor **não** foi copiado para nenhum documento. Essa
  senha antiga deve ser tratada como **já exposta** e nunca reutilizada.
- **Não preservado:** sistema operacional, pacotes, `/var/lib/docker`
  (1,9 GB de imagens/containers), `/var/lib/casaos`, caches/venv
  (`.cache`, `.config`, `nvirt`), `lost+found`. Nada disso é conteúdo do
  dono; é software reinstalável.

## 5. O que é útil para o sistema hoje

1. **Histórico do Nicky (logs AIML 2021→2025)** — memória de como o Nicky
   antigo respondia; já existe o auditor `core/chat_audit.py` para o lote
   anterior. Não migra para o RAG (decisão de 14/12).
2. **`RaspController/monitoring_v12.py`** — referência pequena e direta de
   leitura de CPU/temperatura/rede no Pi; pode servir de base para o
   **vigia** do segundo nó (pendência nº 1), sem precisar de biblioteca nova
   além de `psutil`.
3. **`Alex/Kiosk/kiosk.sh` + `kiosk.service`** — referência de quiosque
   Chromium (hoje não é necessário).
4. **`Alex/Backup/dbbackup.py`** — padrão de dump mensal dos bancos; a
   lição está em §6.4 (backup só no próprio cartão não é backup).
5. **`var_www_html/`** — só memória pessoal do dono; referência histórica,
   não entra no site atual.

**Nada foi incorporado ao código do sistema agora** — o valor útil é
histórico e de referência; a decisão de uso fica registrada no backlog do
TODO (regras 21 e 22).

## 6. Estudo — o que pode ser melhorado no novo nó

Lições medidas no cartão antigo, aplicadas ao Raspberry Pi OS Lite 64-bit:

1. **Sistema leve, sem pacote inútil.** O antigo era bookworm **32 bits**
   com desktop + CasaOS + Docker + Apache + MariaDB + Samba + CUPS, 13 GB
   ocupados e 20+ serviços habilitados. O novo é **Trixie 64 bits Lite**
   (sem desktop, sem CasaOS, sem serviços extras): só o base e SSH, e cada
   serviço entra quando houver motivo.
2. **Segredos fora do código.** Havia senha de banco em texto puro em dois
   scripts antigos. No novo nó: nenhum segredo em script; credencial padrão
   só no `.env` do servidor e nunca em arquivo rastreado (regra 28). A senha
   antiga está comprometida — não reutilizar.
3. **Acesso por chave, não só por senha.** O antigo não tinha `.ssh` na
   home (acesso por senha). No novo: primeiro acesso por senha (usuário
   `od`, senha padrão OD), depois adicionar chave SSH e, se quiser, desligar
   login por senha.
4. **Backup não pode morrer junto.** Os dumps mensais dos 10 bancos ficavam
   só no próprio cartão — se o cartão morresse, tudo ia junto. No novo, os
   dados ficam no servidor + snapshot HD (data/ incluído) + Telegram (o que
   é essencial), nunca só no cartão.
5. **Vigia tem de avisar de fora.** O `monitoring_v12.py` só media local;
   ninguém era avisado se o servidor caísse. O vigia do novo nó precisa
   avisar pelo **ntfy/Telegram** quando o servidor sumir (pendência nº 1).
6. **Imagem atualizada e uma função por vez.** A imagem antiga era de
   março/2024 e ficou 8 meses parada (última atividade 15/11/2025). O novo
   começa na build de 18/12/2026; atualizar periodicamente e adicionar um
   serviço só quando fizer sentido.
7. **Rede simples.** O cartão antigo tinha rede pré-configurada (Wi-Fi do
   dono salvo com senha). No novo nó: primeiro boot por cabo Ethernet,
   SSH direto; Wi-Fi só se for necessário.

## 7. Destino

- **Cartão:** gravado com o Raspberry Pi OS Lite 64-bit padrão +
  `ssh` + `userconf.txt` (usuário `od`) pelo `tools/preparar_cartao_pi.py`
  (`--gravar /dev/sdd`), depois de confirmada a cópia.
- **Conteúdo antigo:** só no arquivo `data/legado_cartao_drakon_2026-12-19/`
  (fora do Git, entra no snapshot da HD).
- **Ponteiros:** `docs/SEGUNDO_NO.md` §Lições, `docs/PENDENCIAS.md` nº 1,
  `docs/ANALISE_SISTEMA_TODO.md` §4 (backlog), CHANGELOG 56ª parte,
  `iniciar/` e Telegram.

## 8. Bancos importados para o PostgreSQL do sistema (19/12/2026)

Os 10 dumps MariaDB do backup mais recente (`Alex/Backup/20250810-030001/`)
foram convertidos e transferidos para o banco do sistema (`OD_DB_URL`,
PostgreSQL `od`), **um schema por banco original** — os dados agora vivem no
servidor; os arquivos originais continuam preservados em
`data/legado_cartao_drakon_2026-12-19/` (fora do Git).

| Schema | Tabelas | Linhas | Observação |
|---|---:|---:|---|
| `auxiliar` | 50 | 253 | tabelas de domínio (cidades, cores, estados etc.) |
| `biblia` | 7 | 404.494 | `versiculos` 404.351, `estudo` 39 |
| `computador` | 1 | 2.457 | `internet` |
| `estacao` | 1 | 14.497 | `dados` |
| `exames` | 3 | 20 | `Hemograma`, `Sangue`, `UrinaT1` |
| `juridico` | 6 | 1 | `firma` |
| `nicky` | 1 | 0 | `conversa` (vazia; schema retirado do PostgreSQL em 19/12 para backup, fora do Git) |
| `pessoal` | 22 | 19 | `principal` 19 |
| `usuario` | 2 | 2 | `ALEX PROJETI_teste` |
| `veiculo` | 7 | 0 | sem dados no backup |

- **Ferramenta:** `tools/importar_bancos_rasp.py` (`--listar`, `--converter`,
  `--aplicar`, `--conferir`) — lê o backup mais recente, converte a sintaxe
  MariaDB para PostgreSQL e aplica via `psql`.
- **Conversões:** `AUTO_INCREMENT` → identidade (com sequência acertada);
  `char`/`varchar` → `varchar`; `datetime`/`timestamp` → `timestamp`;
  `float` → `real`; datas zero (`0000-00-00`) → `NULL` (9+2 ocorrências em
  `pessoal.principal`); `COMMENT`, `ENGINE`, `CHARSET`, `COLLATE`, `KEY` e
  `FULLTEXT KEY` não vão.
- **Conferência:** todas as contagens do banco batem com os dumps
  (`--aplicar` termina com `conferido: todas as contagens batem com os
  dumps`). O schema `public` do sistema não foi alterado.
