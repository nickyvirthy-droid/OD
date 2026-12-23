# Conversa com o Omega Drakon — 19/12/2026

## §1 — Rádio: as duas páginas iguais — Próxima em verde e ouvintes em laranja (53ª parte, 02h34)

**Pedido:** dono (18/12, fechado em 19/12): *"coloque as duas paginas de
radio iguais: proxima em verde e ouvintes em laranja"*.

**Medido antes de mudar:**
- `site/radio.html` (pública, bloco `.radio-pub` no `od.css`): **já
  estava** verde/laranja — `.radio-pub #agoraProxima { color: var(--verde) }`
  e `.radio-pub #agoraOuvintes { color: var(--laranja) }`, protegidas
  pela guarda 16/12 no `test_api`. **Nada a mudar lá.**
- `/radio-pro` (privada): Próxima em `--ciano` e ouvintes em
  `--sucesso` — **só ela divergia**.

**Mudança (só na `radio-pro`):**
1. Próxima: `--ciano` → **`--verde` (#00D47E)**;
2. ouvintes: `--sucesso` → **`--laranja` (#FF6B00)**;
3. comentário do card atualizado com a ordem de 18/12 (a ordem de 16/12
   fica documentada no próprio comentário — nada se perde).

São os **mesmos tokens** da pública — as duas páginas ficaram iguais.

**Guarda:** `test_card_tocando_agora_distingue_as_linhas_por_cor`
atualizada para o novo contrato **(muted, verde, laranja)** + hex do
manual (`--verde: #00D47E`, `--laranja: #FF6B00`); continua exigindo
**3 linhas distintas** entre si (curiosidade cinza, Próxima verde,
ouvintes laranja). A guarda da pública (16/12) ficou intacta.

**Provas:** guardas das duas páginas **3 + 2 passed**; suíte `.venv`
**6582 passed / 17 skipped / 0 failed** (276,73 s); Chrome com login
(receita CDP — sessão do dono emitida no banco e apagada) capturando as
**duas** páginas + conferência **por pixel** com PIL: verde `#00D47E`
e laranja `#FF6B00` detectados nas linhas de Próxima/ouvintes nas duas,
e **ciano sumiu do card** da `radio-pro`.

**Restart:** nenhum nesta entrega (estáticos). **Nota:** o log
automático do serviço registra um restart próprio em 18/12 15:42
(pós-52ª, commit `d2baf43`) — não foi desta entrega.

**Nota de árvore:** `tools/actions/actions.py` está modificado por
**outra sessão** (`OD_RADIO_POWER_ENTITY` + `aprovacao_humana_em_curso`)
— **não commitado nem revertido** aqui; fica para quem está trabalhando
nele. O `session.json` traz junto o log de restart do serviço (mudança
legítima do próprio serviço).

**Registros:** CHANGELOG 53ª (sem bump), TODO §9, `session.json`
(`radio_cores_iguais_2026_12_19`), `ATRIBUICOES.md`, esta transcrição,
`txt.txt`, Telegram.

**Estado:** entregue; próxima fase só com ordem dele (regra 26).

---

## §2 — Vigia da Rede: rastreio de entradas, silêncio de 24h e aviso no reaparecimento (54ª parte, 03h56)

**Pedido:** dono (19/12): *"sistema esta me mostrando tres dispositivos
desconhecidos na rede. um deles diz ser a 5 dias, precisa melhorar isso.
tem como saber mais sobre o dispositivo, rastrear as informações, saber
hora que entrou na rede, quantas vezes, se passou de 24 horas deixar de
alertar e avisar quando reaparecer"*. Ele escolheu a **opção A** da
proposta (5 pontos) na hora.

**Diagnóstico (antes de mudar, dados reais do estado):**

| Pendente | Desde | Situação |
|---|---|---|
| Samsung `E8:11:32…` | 10/12 | **sumiu em 13/12** e continuava alertando |
| Galaxy-A07 `B2:D8:33…` | 13/12 | o *"5 dias"* — presente |
| Galaxy-A15 `D2:DF:7A…` | 13/12 | presente |
| `D6:15:EE…` | 15/12 | presente, sem nome |

Os 3 "desconhecidos" = **MAC aleatorizado** (bit de administração local
B2/D2/D6) — por isso o fabricante nunca batia. Não havia: contador de
entradas, hora de entrada, silêncio automático, detecção de saída/volta.

**O que passou a existir:**
1. **Rastreio** por pendente: `entradas` + `ultima_entrada` (hora da
   entrada atual) + `saiu_em`;
2. **Saída confirmada** = ausente do ARP **e** da UI do roteador por
   **>30 min** (`OD_VIGIA_SAIDA_MIN`) — ping perdido não vira falso
   "saiu" → evento `dispositivo_saiu`;
3. **Reaparecer** → `entradas++`, janela de 24h nova, evento
   `dispositivo_reapareceu`, **o aviso volta**;
4. **24h e some** (`OD_VIGIA_JANELA_H`): >24h desde a ENTRADA →
   `silenciado` — **some do Telegram**, fica no `/admin` como
   *🔇 silenciado >24h*;
5. **`mac_aleatorizado()`** — o alerta e o painel dizem *"MAC
   aleatorizado (celular)"* em vez de deixar o "desconhecido" parecer
   invasor.

**Superfícies:** alerta do Telegram (linha com *"3ª entrada · entrou
19/12 02:44"*, filtro de silenciados), painel `/admin` (coluna
**Entradas**, status 🔇, *(MAC aleatorizado)*, ajuda nova) e chat (linha
enriquecida). `actions.py` **intocado** (outra sessão trabalhando lá) —
merge do JSON feito no `server.py`.

**Provas:** 15 guardas novas; **suíte 6596 passed / 17 skipped / 0
failed** (295,83 s — a 1ª rodada falhou em `test_radio_agora` por eu
editar o `server.py` **durante** o run: `inspect.getsource` leu o
arquivo do disco com o número de linha antigo; re-rodada limpa zerou);
**produção**: o timer de 5 min (roda o código da árvore) já gravou o
rastreio, disparou `dispositivo_saiu` do Samsung às 03:25 e a linha de
estado sai com `silenciado: true` nos 4; **visual**: Chrome com login
(medido: o painel chama `/auth/me` com Bearer do
`localStorage.od_session_token` — só o cookie dá 401 e o JS manda pra
`/chat`; resolvido semeando o token no origin) em `/admin`, screenshot +
texto da tabela com as 4 linhas conferidas.

**Restart:** `systemctl --user restart od-core` **autorizado pelo dono
na hora** (regra 7.3 — verde; e ele escolheu "reiniciar agora" ciente do
`actions.py` alheio): PID 2784908 → **3448951** (03:46), NRestarts 0,
`/health` ok, journal **0 erros**. O restart carregou junto o código da
outra sessão (`power_entity` via env) — **autorizado e disclosed**, não
commitado.

**Registros:** CHANGELOG 54ª (sem bump), TODO §9, `session.json`
(`vigia_rastreio_2026_12_19`), `ATRIBUICOES.md`, esta transcrição,
`txt.txt`, Telegram.

**Estado:** entregue; próxima fase só com ordem dele (regra 26).

---

## §3 — Retomada por checkpoint: estado verde medido (05h18)

**Pedido:** dono: *"leia iniciar"* (regra 3). Autor: **Freebuff (Buffy)**.
Nenhuma mudança de código — leitura, medição e registro.

**Estado medido:** `brief_multi_ia.py` → versão 1.48.1, **HEAD ==
`origin/master` == `a99077a`**, **árvore limpa**; `od-core`, `od-llm` e
`od-migracao-temp` active; `/health` (com `X-API-Key`) → `ok=true`,
`status=up`, **37 checks, 0 não-up**; **`analise/` vazia** (regra 22);
`txt.txt` (19/12 04:32) sem pedido novo do dono.

**Últimas entregas:** 53ª (rádio: as duas páginas iguais) e 54ª (vigia da
rede), ambas de OpenCode (MiMo).

**Arquivos:** `iniciar/session.json` (`retomada_2026_12_19_0518`),
`iniciar/ATRIBUICOES.md`, esta transcrição.

**Estado:** pronto; próximo passo só com ordem do dono (regra 26).

---

## §4 — "O que falta fazer": leitura de `docs/PENDENCIAS.md` (05h30)

**Pedido:** dono: *"o que falta fazer"* (regra 32 — ler a lista canônica, sem
refazer pesquisa). Autor: **Freebuff (Buffy)**. Nenhum código alterado.

**Lido:** **8 pendências abertas**, todas travadas em decisão/informação/
credencial do dono: nº 3 (Homebox: itens da Fase Nicky), nº 7 (app com todas
as opções do site), nº 8 (Jellyfin: definir bibliotecas), nº 9/13 (site uma
página por vez — fase 5 completa), nº 1 (segundo nó/vigia externa), nº 5
(Meta/WhatsApp: senha do Facebook + 3 valores no `.env`), nº 18 (Kaggle).
Compras (`docs/COMPRAS.md`): 4 itens — 1 Bluetooth aberto, 2 medidores
suspenso, 3 mídia off-site aberto, 4 rádios LoRa condicionado.

**Registros:** `iniciar/session.json` (`pendencias_2026_12_19`),
`iniciar/ATRIBUICOES.md`, esta transcrição.

---

## §5 — Dúvidas: compra nº 3 (HD Backup) e item 1 (segundo nó no Raspberry) (05h50)

**Pedido:** *"mídia de backup fora da máquina é o HD Backup que já usamos,
porque ainda é pendência? o item 1, segundo nó, só depende do Rasp, esse que
tenho serve?"* Autor: **Freebuff (Buffy)**. Nenhum código alterado.

**Medido:** `core/hd_backup.py` já grava o snapshot no HD Backups
(`/home/alex/HD_Backups`, NTFS, montagem manual); `lsblk` agora só mostra
`sdb` Mídia e `sdc` Arquivos — **o HD Backups não está plugado**. O TODO
(§Continuidade) e `docs/COMPRAS.md` #3 mantêm a compra aberta por 2 motivos:
o HD fica na mesma casa e não tem criptografia. Segundo nó: o vigia é um
script Python leve em outro aparelho da LAN; o **Raspberry Pi 3 Model B**
cadastrado no Homebox em 10/12 (Rasp = vigia, ESP = sensor) serve; falta SO
em microSD + energia + rede.

**Registros:** `iniciar/session.json` (`duvidas_compra_hd_rasp_2026_12_19`),
`iniciar/ATRIBUICOES.md`, esta transcrição.

---

## §6 — Compra nº 3 fechada + cartão do Raspberry Pi 3B preparado (55ª parte, 06h05)

**Pedido:** *"pode fechar a compra, o backup fora da casa fazemos dentro do
telegram"*; *"o rasp está completo com fonte e cartão. assim que chegar em
casa plugo o cartão no servidor usando um leitor usb, já pode deixar tudo
preparado para a formatação e instalação do sistema"*; *"o rasp pode fazer
bem mais do que isso, não deixe ele travado, prepare para que ele possa
evoluir"*. Autor: **Freebuff (Buffy)**.

**Feito:**
- `docs/COMPRAS.md` #3 **FECHADA** (⚪): HD Backups serve de mídia; cópia
  fora da casa pelo Telegram; riscos aceitos: mesma casa e NTFS sem
  criptografia. Ponteiros no TODO e em `PENDENCIAS.md` atualizados.
- **Imagem:** `data/pi/2026-12-18-raspios-trixie-arm64-lite.img.xz`
  (Raspberry Pi OS Lite 64-bit, build oficial 2026-12-18, 557.418.100
  bytes), sha256 oficial conferido (`f825dceb1d0e…`).
- **Novo `tools/preparar_cartao_pi.py`:** `--listar` (marca o disco do
  sistema), `--verificar` (sha256), `--gravar /dev/sdX` (exige USB, recusa o
  disco do sistema e cartão menor que a imagem, desmonta, `dd` com
  progresso, e deixa o cartão com SSH ligado + usuário `od` com a senha
  padrão OD em hash SHA-512). O Pi recebe o SO padrão, sem nada travado —
  pode evoluir para qualquer coisa em Linux ARM64 (`docs/SEGUNDO_NO.md`).
- **Provas:** `--verificar` OK; `--listar` → `sda` marcado como disco do
  sistema, `sdb`/`sdc` USB; `--gravar /dev/sda` recusado; `py_compile` ok.
  **Gravação real ainda não rodada** (nenhum leitor USB/cartão plugado).

**Próximo passo:** dono pluga o leitor USB → `--listar` → `--gravar /dev/sdX`
→ cartão no Pi 3 com cabo de rede → `ssh od@<ip>` → depois o vigia.

**Registros:** CHANGELOG 55ª, TODO §Continuidade, `docs/PENDENCIAS.md` nº 1,
`docs/COMPRAS.md` #3, `docs/SEGUNDO_NO.md`, `session.json`
(`segundo_no_pi_preparo_2026_12_19`), `ATRIBUICOES.md`, `txt.txt`, Telegram.

## §7 — Cartão antigo do Pi analisado, preservado e cartão gravado (56ª parte, 10h45)

**Pedido:** *"conectei o cartão na usb, antes de gravar analise o que tem
dentro"* → *"tente mais uma vez"* → *"siga o padrão, faça a análise,
absorção daquilo que seja útil, estudo daquilo que pode ser melhorado"*.
Autor: **Freebuff (Buffy)**.

**Análise (somente leitura, montagem `ro`):** cartão `/dev/sdd` 28,9 GB
(leitor USB Super Top) com o nó antigo **`drakon`**: Raspbian 12 bookworm
32 bits (build 15/03/2024, stage4 com desktop), usuário `alex`, última
atividade 15/11/2025, 13 GB usados. Serviços: CasaOS + Docker (1,9 GB),
Apache, MariaDB, Samba, rclone, Mosquitto, CUPS, NFS, SSH; app
`big-bear-wordpress` sem conteúdo. Conteúdo próprio: site PHP antigo
(`/var/www/html`, 700 MB: `projeti/` 511 MB, `card/` 99 MB, `artes/`
45 MB, `nicky/` 26 MB, fotos/docs/certificados); `home/alex/Alex` 335 MB
(`Nicky/` AIML + `PascAlice.exe` + 76 logs 2022→2025, `Backup/` 280 MB de
dumps SQL de 10 bancos com `dbbackup.py`, `Desenvolvimento/` 24 MB com
`Nicky0/` 2021→2022 e scripts, `Inicio/`, `Kiosk/`, `Cuco/`, `Noip/`,
`SpeedMonitor/`); `Bookshelf` 197 MB (~70 livros); `DATA/` 17 MB;
`RaspController/monitoring_v12.py`.

**Equivalência medida:** o AIML já foi analisado em
`docs/ANALISE_AIML_NICKY.md` (22/10, 1406 arquivos / 338 MB); o cartão traz
versão parcial + logs até 07/2025 + `Nicky0` (2021→2022). O `Legado` tem
documentação do Nicky (v0.1→v0.7), mas não estes logs.

**Absorção/preservação:** `data/legado_cartao_drakon_2026-12-19/` (1,3 GB,
1558 arquivos; fora do Git por `data/`, mas incluído no snapshot da HD por
`core/hd_backup.py`): `home_alex/` (Alex, Bookshelf, pastas pessoais,
`bash_history.txt`, RaspController, DATA), `var_www_html/` (site antigo
inteiro), `etc_resumo/` e `README.md`. Conferência: 1554 arquivos na origem
e no destino + `rsync --checksum --dry-run` sem nenhuma diferença.
Privacidade: dados pessoais (dumps SQL, livros, fotos, certificados) —
não vão para site/docs/Git. Achado de segurança: os scripts antigos
`db.py` e `dbbackup.py` têm senha do MySQL em texto puro (valor não
copiado; tratar como exposta e não reutilizar).

**Estudo das melhorias:** `docs/CARTAO_DRAKON_ANTIGO.md` (análise completa
+ 7 lições) e `docs/SEGUNDO_NO.md` §Lições do cartão antigo: sistema leve
(Trixie 64 bits Lite, sem desktop/CasaOS), segredos fora do código, chave
SSH, backup fora do cartão (servidor + snapshot HD + Telegram), vigia que
avisa pelo ntfy/Telegram, imagem atualizada, rede simples (Ethernet).
Backlog do TODO §4 ganhou 2 checkboxes (vigia no Pi; chave SSH no Pi).

**Defeito corrigido (regra 25):** `tools/preparar_cartao_pi.py --gravar`
quebrava com `EOFError` na confirmação digitada: o `sudo -S` com
`input=senha` consumia o stdin. Agora `_como_root` valida a senha com
`sudo -S -v` por pipe e roda o filho com `sudo -n`, herdando o stdin de
verdade (terminal e pipe funcionam). `py_compile` ok.

**Gravação e prova:** `/dev/sdd` gravado em 19/12 10:40
(`2026-12-19T10:40:12-0300`) com
`2026-12-18-raspios-trixie-arm64-lite.img.xz` (sha256 conferido):
3.120.562.176 bytes (3,12 GB) em 252,7 s, `dd` rc=0, usuário `od` criado.
Conferido montado em leitura: `bootfs` tem `ssh` (0 B) e `userconf.txt`
(1 linha, usuário `od`); `rootfs` = Debian GNU/Linux 13 (trixie), bash
ELF 64-bit ARM aarch64; partições `sdd1` bootfs 512M e `sdd2` rootfs 2,4G.
`data/pi/ultima_gravacao.json` atualizado. Cartão desmontado; leitor pode
ser retirado com segurança.

**Registros:** CHANGELOG 56ª, TODO §Continuidade + backlog,
`docs/PENDENCIAS.md` nº 1, `docs/SEGUNDO_NO.md`,
`docs/CARTAO_DRAKON_ANTIGO.md`, `session.json`
(`cartao_pi_drakon_analisado_gravado_2026_12_19`), `ATRIBUICOES.md`,
`txt.txt`, Telegram.

**Próximo passo:** dono põe o cartão no Pi 3 com cabo Ethernet e liga a
fonte; depois `ssh od@<ip>` (senha padrão OD), `apt update && full-upgrade`,
então o vigia do servidor.

## §8 — Fonte do Pi analisada; Pi ligado pelo dono ainda não aparece na LAN (57ª parte, 11h20)

- **Dono:** *"liguei, tambem coloquei na pasta analise os dados da fonte do rasp"*.
- **Caixa `analise/` (regra 22):** `Digitalizado_20261219-1044.pdf` (1 página,
  262.586 B, sha256 `5dcff4673e04ed68966b0d6dfa603e68b50408f6d623504aa0be3d1bc43785a8`)
  — foto da etiqueta da fonte. Convertida com `gs` (PNG 150 dpi) e lida.
- **Etiqueta:** adaptador CA **SEMP**; fabricante Scolcomp Industrial
  Eletrônica da Amazônia Ltda (CNPJ 07.637.620/0001-85, PPM Conexão
  Amazônia, indústria brasileira); entrada **100–240 V ~ 50/60 Hz 0,4 A**;
  saída **5 V ⎓ 2,2 A** (11 W).
- **Avaliação:** a fonte oficial do Pi é 5,1 V 2,5 A (12,75 W) — a SEMP dá
  ~1,4 W menos e tensão mínima sem margem. Pi sozinho (rede + SSH) fica em
  ~0,4–0,6 A em repouso, picos ~1,2–1,5 A: cabe com pouca folga. Medir
  `vcgencmd get_throttled` (0x0 ok; bit 0 = subtensão agora, bit 16 = já
  ocorreu) e `dmesg | grep -i voltage`; se acusar, trocar por 5 V ≥ 2,5 A
  com cabo curto e grosso. **Destino:** foto preservada em
  `data/pi/fonte_rasp_2026-12-19.pdf` (fora do Git, snapshot da HD);
  etiqueta e avaliação em `docs/SEGUNDO_NO.md` §Fonte de alimentação;
  `analise/` **vazia**; 2 checkboxes novos no backlog §4 do TODO (fonte;
  achar o Pi na LAN).
- **Primeiro boot:** o dono ligou o Pi com o cartão novo e esta fonte por
  volta das 10h50; o cartão já não está no leitor do servidor. **O Pi não
  apareceu na LAN** (10h55–11h15): `arp-scan` em `enp2s0` e
  `wlx000f0037acf0`, `nmap -sn 192.168.0.0/24`, escuta de ARP/DHCP por 45 s
  no `enp2s0`, vizinhança IPv6 — nenhum MAC Raspberry (`b8:27:eb`), nenhum
  `*.local`. Roteador `192.168.0.1` (TP-Link) responde HTTP 200 mas exige
  login. Hosts vistos: `.1` roteador, `.108`, `.111`, `.119`, `.192`,
  `.138`, `.171`, `.211`, `.205` e `.250` (servidor).
- **A conferir no Pi:** cabo Ethernet nos dois lados (Pi e porta LAN do
  roteador), LEDs do conector aceso/piscando, cartão encaixado até o fim,
  LED vermelho aceso e LED verde piscando (leitura do cartão).
- **Registros:** `docs/SEGUNDO_NO.md` (§Fonte, §Estado do primeiro boot),
  `docs/ANALISE_SISTEMA_TODO.md` (§Continuidade item 1, backlog §4),
  `docs/PENDENCIAS.md` nº 1, `docs/CHANGELOG.md` 57ª parte,
  `iniciar/session.json` (`primeiro_boot_pi_fonte_analisada_2026_12_19`),
  `iniciar/ATRIBUICOES.md`, `txt.txt`, Telegram.
- **Provas:** etiqueta lida visualmente do PNG; sha256 do original conferido
  após mover; `analise/` vazia. Sem mudança de código; testes não rodaram.
- **Próximo:** dono confere cabo/LEDs; quando o Pi aparecer na LAN:
  `ssh od@<ip>` → `vcgencmd get_throttled` → `apt update && apt full-upgrade`
  → nome estável → chave SSH → vigia do servidor.

## §9 — Roteador (Archer C6) consultado: o Pi não está na lista de clientes (58ª parte, 12h20)

- **Dono:** *"nao conectou o rasp? precisa fazer alguma coisa na primeira inicialização. ele esta conectado na rede pelo cabo, não coloquei monitor. olhe o roteador, deve ter aparecido o ip"*.
- **Rede de novo:** `arp-scan` em `enp2s0` e `wlx000f0037acf0`, `nmap -sn 192.168.0.0/24` — só roteador `.1` e hosts já conhecidos; nenhum MAC Raspberry (`b8:27:eb`).
- **Roteador:** acessado com a camada rica do vigia (`tools/monitor/vigia_rich.py`, senha `ROUTER_ADMIN_PASSWORD` do `.env`, nunca impressa). **Lista de clientes do Archer C6 com 29 dispositivos; nenhum é o Pi** (sem nome novo, sem MAC Raspberry, sem IP novo). Registro de eventos (60 linhas) sem DHCP/evento do Pi.
- **Primeiro boot sem monitor:** o cartão já foi gravado com `ssh` e `userconf.txt` (usuário `od`, hash SHA-512) — **não precisa de teclado/monitor**; ao ligar, o Pi deve pedir IP por DHCP sozinho. Se não aparece, o boot não chegou à rede.
- **A conferir no Pi:** cartão encaixado até o fim, LED vermelho aceso, LED verde piscando (leitura do cartão); LEDs do conector Ethernet acesos/piscando; cabo nos dois lados (Pi e porta LAN do roteador — testar outra porta/cabo).
- **Registros:** `docs/SEGUNDO_NO.md` (§Estado do primeiro boot), `docs/PENDENCIAS.md` nº 1, `docs/CHANGELOG.md` 58ª parte, `iniciar/session.json` (`roteador_sem_pi_na_lan_2026_12_19`), `iniciar/ATRIBUICOES.md`, `txt.txt`.
- **Provas:** saída JSON do `vigia_rich.py` (29 clientes, 60 eventos); nenhum teste de código rodou (sem mudança de código).
- **Próximo:** dono confere LEDs/cartão/cabo e avisa; busca na LAN de novo e `ssh od@<ip>`.

## §10 — Bancos do cartão antigo transferidos para o PostgreSQL do sistema (59ª parte, 13h05)

- **Dono:** *"voce salvou o banco de dados do rasp. coloque eles dentro do sistema, transfira para o banco do sistema"*.
- **Fonte:** backup mais recente do cartão antigo em `data/legado_cartao_drakon_2026-12-19/home_alex/Alex/Backup/20250810-030001/` — 10 dumps `.sql.gz` MariaDB (`auxiliar`, `biblia`, `computador`, `estacao`, `exames`, `juridico`, `nicky`, `pessoal`, `usuario`, `veiculo`).
- **Destino:** PostgreSQL do sistema (`OD_DB_URL`, base `od`), um schema por banco original. O schema `public` não foi tocado.
- **Ferramenta criada:** `tools/importar_bancos_rasp.py` — converte DDL/DML MariaDB para PostgreSQL e aplica com `psql`; modos `--listar`, `--converter`, `--aplicar`, `--conferir`.
- **Carga (19/12, ~13h):** 10 schemas, 100 tabelas, **421.743 linhas**; contagem de cada tabela conferida contra o dump (`--aplicar` terminou com "conferido: todas as contagens batem com os dumps"). Destaques: `biblia` 404.494 linhas (7 tabelas), `estacao` 14.497, `computador` 2.457, `auxiliar` 253; `nicky` e `veiculo` estão vazios no backup.
- **Conversões registradas:** `AUTO_INCREMENT` → identidade + sequência; datas zero → NULL (em `pessoal.principal`); `COMMENT`/`ENGINE`/`CHARSET`/`KEY`/`FULLTEXT` removidos; tipos ajustados (ver `docs/CARTAO_DRAKON_ANTIGO.md` §8).
- **Provas:** `psql` conferiu schema a schema e contagens; `python3 -m py_compile` ok; sem mudança no código da aplicação (só ferramenta nova).
- **Registros:** `tools/importar_bancos_rasp.py`, `docs/CARTAO_DRAKON_ANTIGO.md` §8, `docs/CHANGELOG.md` 59ª parte, `docs/PENDENCIAS.md` nº 1, `iniciar/session.json` (`bancos_rasp_no_postgres_2026_12_19`), `iniciar/ATRIBUICOES.md`, `txt.txt`, Telegram.

## §11 — Análise dos bancos do cartão antigo (60ª parte, 13h35)

- **Dono:** *"analise esses bancos agora, eles devem e já fazem parte do sistema. se tiver alguma duvida me pergunte, vamos usalos"*.
- **Feito:** perfil completo dos 10 schemas importados, sem expor dados pessoais/clínicos: `biblia` (404.351 versículos, 13 traduções com texto, 14 versões, 76 livros, 39 estudos só com título, versão 14 "Omega Drakon" vazia, 794 textos vazios, 2 duplicados), `estacao` (14.497 leituras, sensor "Uno", 22/11/2023–18/03/2024, ~10 min entre leituras, 10 buracos >1h), `computador.internet` (2.457 testes, 14/03–12/06/2021), `exames` (20 resultados 2018–2023 de 1 titular), `pessoal.principal` (19 pessoas; senhas antigas fracas/MD5; demais 21 tabelas vazias), `juridico.firma` (1 registro), `auxiliar` (50 tabelas de domínio), `usuario` (2 linhas de teste), `nicky` e `veiculo` vazios. Total: **100 tabelas, 65 com dados, 35 vazias**.
- **Correção:** contagem de tabelas na 59ª parte estava 99; são **100** (corrigido em CHANGELOG, sessão, transcrição, atribuições e txt.txt).
- **Análise escrita:** `docs/BANCOS_RASP_ANALISE.md` (panorama, detalhe por banco, relações, riscos, usos propostos e dúvidas abertas).
- **Provas:** consultas SQL via `psql` (`OD_DB_URL`); nenhum dado pessoal impresso; sem mudança de código.
- **Registros:** `docs/BANCOS_RASP_ANALISE.md`, `docs/CHANGELOG.md` 60ª parte, `iniciar/session.json` (`analise_bancos_rasp_2026_12_19`), `iniciar/ATRIBUICOES.md`, `txt.txt`.
- **Próximo:** dono responde às dúvidas (uso da Bíblia, histórico de estação/internet, dados sensíveis, importação dos logs do Nicky, limpeza de versículos/senhas).

## §12 — Compatibilidade com o schema `public` e ordem da análise tabela por tabela (61ª parte, 13h25)

- **Dono:** *"verifique se existem tabelas compativeis no sistema. depois vamos analisar todas, uma de cada vez, voce escolhe a ordem"*.
- **Compatibilidade:** `public` tem 14 tabelas; nenhum nome se repete e nenhuma chave estrangeira liga legado e sistema. Candidatas por conteúdo: `nicky.conversa` ≈ `conversation_messages` (estrutura diferente; legado vazio) e `pessoal.principal` ≈ `users`/`pessoas` (senhas antigas não servem para login; `pessoas` é o efetivo policial, 92 registros, sem chave em comum). Demais schemas sem equivalente.
- **Ordem escolhida** (`docs/BANCOS_RASP_TABELAS.md`): 1) `nicky.conversa`; 2) `pessoal.principal`; 3) `biblia`; 4) `estacao.dados`; 5) `computador.internet`; 6) `exames`; 7) `juridico`; 8) restante de `pessoal` (21 vazias); 9) `auxiliar` (50 de domínio); 10) `usuario`; 11) `veiculo` (7 vazias).
- **Tabela 1 — `nicky.conversa`:** 0 linhas; `id` identidade/PK, `user` int, `pergunta` texto, `resposta` texto, `funcao` texto, `respondido` varchar(1). O código antigo não grava nela: grava 126 arquivos `.log` (76 em `Alex/Nicky/conversa`, 1.266 blocos, 29/05/2022–01/07/2025; 50 em `Desenvolvimento/Nicky0/conversa`, 305 blocos, 02/03/2021–31/05/2022), com data/hora e formato `usuário: pergunta|tradução` / `Nicky: resposta|tradução`. Recomendação: não importar sem decisão do dono.
- **Provas:** consultas SQL via `psql` e contagem dos logs; nenhum conteúdo de conversa ou dado pessoal impresso; sem código novo.
- **Registros:** `docs/BANCOS_RASP_TABELAS.md`, `docs/BANCOS_RASP_ANALISE.md` §6, `docs/CHANGELOG.md` 61ª parte, `iniciar/session.json` (`compatibilidade_e_ordem_bancos_rasp_2026_12_19`), `iniciar/ATRIBUICOES.md`, `txt.txt`.
- **Próximo:** tabela 2, `pessoal.principal`.

## §13 — Schema `nicky` retirado para backup (62ª parte, 13h32)

- **Dono:** *"nicky conversa pode mandar para backup, não vamos usar, era para o sistema antigo"*.
- **Feito:** `pg_dump --schema=nicky` compactado em `data/legado_cartao_drakon_2026-12-19/bancos_retirados/nicky_2026-12-19.sql.gz` (fora do Git; contém `CREATE SCHEMA` e `CREATE TABLE`, conferido) e `DROP SCHEMA nicky CASCADE` no PostgreSQL. A tabela `nicky.conversa` estava vazia (0 linhas).
- **Banco agora:** 9 schemas importados, 99 tabelas (65 com dados, 34 vazias), 421.743 linhas; `public` intocado. Os 126 logs antigos em arquivo não foram tocados.
- **Provas:** dump conferido antes do drop; `DROP SCHEMA` com `ON_ERROR_STOP=1`; `information_schema` confirma 9 schemas / 99 tabelas.
- **Registros:** `docs/BANCOS_RASP_ANALISE.md`, `docs/BANCOS_RASP_TABELAS.md`, `docs/CARTAO_DRAKON_ANTIGO.md` §8, `docs/PENDENCIAS.md` nº 1, `docs/CHANGELOG.md` 62ª parte, `iniciar/session.json` (`nicky_retirado_para_backup_2026_12_19`), `iniciar/ATRIBUICOES.md`, `txt.txt`.
- **Próximo:** tabela 2, `pessoal.principal`.

## §14 — Análise da tabela `pessoal.principal` (63ª parte, 13h42)

- **Dono:** *"pode seguir"* (tabela 2 da ordem).
- **Estrutura:** 19 linhas (ids 1–19); 21 tabelas irmãs de `pessoal` vazias; `email` único; sem FK declarada.
- **Qualidade:** e-mail válido e único em 19/19; CPF confiável em só 1 de 19 (11 sem CPF; os outros com 1, 2, 3, 6 ou 12 caracteres); 15 nascimentos nulos (4 datas: 1903, 1911, 1976 e 2000 — 1976 é o padrão da coluna); sexo 8 nulos, 4 vazios, 2 `F`, 4 `M`, 1 `Ma` (inválido); religião/escolaridade/sangue 18 vazios + 1 `0` em cada; situação 1 em todos; privilégio 0–8 uma vez cada e 10 no nível 9; `bot` = `Nicky` em todos; `alteradopor` 0 em todos; `criadopor` nulo em 18; `criadoem` nulo em 12 (7 entre 01/11/2018 e 01/12/2018); `alteradoem` 25/11/2018 a 06/04/2019; lembrete vazio em 16; senhas antigas: 17 de 32 hex (aspecto MD5), 1 de 3 e 1 de 8 caracteres.
- **Relações:** `exames` (20 resultados) aponta para o id 1; `juridico.firma.responsavel` vazio; códigos usam `auxiliar.*`.
- **Compatibilidade:** 0 e-mails em comum com `public.users`; 0 nomes em comum com `public.pessoas` (92 registros). Não mesclar.
- **Risco e recomendação:** dados pessoais sensíveis. Manter só como arquivo morto no banco, sem chat/LLM/site/API pública. Opcional: limpar `senha`/`chave` com dump antes. Não importar para `users` nem `pessoas`.
- **Provas:** SQL via `psql` e DDL original do dump; nenhum dado pessoal impresso.
- **Registros:** `docs/BANCOS_RASP_TABELAS.md` §3, `docs/CHANGELOG.md` 63ª parte, `iniciar/session.json` (`analise_pessoal_principal_2026_12_19`), `iniciar/ATRIBUICOES.md`, `txt.txt`.
- **Próximo:** `biblia.versoes`.

## §15 — Credenciais de `pessoal.principal` para o cofre; explicações do dono sobre `pessoal`/`auxiliar`; cadastro de usuários atual (64ª parte, 14h07)

- **Dono:** *"salvar em outro lugar de outro jeito. pessoas é o banco de cadasro de pessoas, são os usuários, amigos, conhecidos...seres humanos no geral. auxiliares era usado para escolher tipos definidos para evitar digitação de dados diversos como achou em sexo que era so F ou M e apareceu um Ma"* + *"são os usuários do sistema"* + *"como e onde cadastra os usuários"*.
- **Pedido:** tirar as credenciais antigas de `pessoal.principal` do banco e guardá-las em outro lugar, de outro jeito; registrar o que eram `pessoal` (cadastro de pessoas — usuários do sistema antigo) e `auxiliar` (dicionários de tipos; `auxiliar.sexo` = 0/F/M, por isso `Ma` é inválido).
- **Feito:**
  - Dump antes: `pg_dump --schema=pessoal` (22 tabelas) → `data/legado_cartao_drakon_2026-12-19/bancos_retirados/pessoal_2026-12-19.sql.gz` (fora do Git, `chmod 600`, `gzip -t` ok).
  - 19 itens no cofre do sistema (Vaultwarden, conta de serviço) via `integrations.vault`: `LEGADO_PESSOAL_PRINCIPAL_01`…`_19` — usuário = e-mail, campo senha = hash antigo, nota = id, nome, `chave` e `lembrete`. Listagem do cofre mostra os 19; leitura do item 01 confirmou `password` e `username` sem imprimir valores.
  - `UPDATE pessoal.principal SET senha='', chave='', lembrete=NULL` → 19 linhas; conferido: 0 linhas com credencial.
- **Resposta (cadastro de usuários no sistema atual):** tabela `public.users` no PostgreSQL; a conta nasce pela página `/auth/register` do chat/site (ou `POST /auth/register` com `username`, `email`, `password`: usuário ≥3, senha ≥6, e-mail com `@`, usuário/e-mail únicos), sempre com papel `user`; o painel `/admin` (seção "Contas") só lista, reseta senha, define papel `user`/`familia` e apaga; `admin` é o dono (`OD_OWNER_USERNAME`) ou a `OD_API_KEY`; no Telegram `/entrar <usuário> <senha>` só vincula o chat a uma conta existente.
- **Provas:** SQL via `psql`; `listar()`/`obter()` do `integrations.vault`; `grep -c 'CREATE TABLE'` no dump = 22; nenhum nome, e-mail, hash ou senha impresso. Sem código novo.
- **Registros:** `docs/BANCOS_RASP_TABELAS.md` §3, `docs/BANCOS_RASP_ANALISE.md`, `docs/CHANGELOG.md` 64ª parte, `iniciar/session.json` (`credenciais_pessoal_principal_no_cofre_2026_12_19`), `iniciar/ATRIBUICOES.md`, `txt.txt`.
- **Próximo:** `biblia.versoes` (quando o dono mandar seguir).

## §16 — Bases de pessoas unidas em `public.pessoas`; itens do cofre removidos (65ª parte, 20/12)

- **Dono:** *"acho user, usuário, pessoal e pessoa é sobre a mesma coisa"*; na pergunta de opções respondeu *"mescla tudo em um uma única tabela principal, as outras vão para backup"*; e enquanto isso: *"acho que houve um erro de entendimento, não era pra salvar as informações no cofre"*.
- **Correção:** os 19 itens `LEGADO_PESSOAL_PRINCIPAL_01`…`_19` foram removidos do cofre (Vaultwarden, via `integrations.vault`); conferido: 0 restantes. O hash antigo fica só no dump `pessoal_2026-12-19.sql.gz` (fora do Git).
- **Backups (fora do Git, 600):** `public_pessoas_users_2026-12-19.sql.gz` (`public.pessoas` + `public.users` de antes) e `pessoal_2026-12-19.sql.gz` (schema `pessoal`, 22 tabelas).
- **União:** `public.pessoas` reconstruída com **113 linhas** e coluna `origem` — 2 `conta` (ids 1–2; `nome` = username), 92 `efetivo` (ids 3–94), 19 `pessoal` (ids 95–113). Campos das três bases em colunas opcionais da mesma tabela; `senha`/`chave`/`lembrete` (vazias) ficaram só no dump. Índices únicos parciais: `username`, `lower(email)`, `api_key`.
- **Referências:** `sessions.user_id` (25) e `user_prefs.user_id` (2) pelo username (`alex` 1→1, `teste` 5→2); `exames.*.nome` (20, 1→95); `juridico.firma.responsavel` (vazio).
- **Retirados após backup:** `public.users`, `public.pessoas` antiga e `DROP SCHEMA pessoal CASCADE` (22 tabelas); `public` ficou com 13 tabelas.
- **Código:** `integrations/api/auth.py` e `integrations/api/server.py` passam a usar `pessoas`; `count()`/`list_users()` filtram `username IS NOT NULL`; `register()` grava `origem='conta'` e `nome=username`; `tests/test_auth.py` ajustado (125 passaram). `od-core` parado na migração e reiniciado (`active`).
- **Provas:** SQL pós-migração (2/92/19; 0 órfãs; Hemograma.nome = 95; sem `users`/`pessoal`); `UserStore` no PostgreSQL com 2 contas; nenhum dado pessoal impresso.
- **Registros:** `docs/BANCOS_RASP_TABELAS.md` §0/§1/§3/§4, `docs/BANCOS_RASP_ANALISE.md` §2.4/§2.5/§3/§4/§6, `docs/CHANGELOG.md` 65ª parte, `iniciar/session.json` (`pessoas_unificadas_2026_12_20`), `iniciar/ATRIBUICOES.md`, `txt.txt`.
- **Próximo:** `biblia.versoes` (quando o dono mandar seguir).

## §17 — Nova tentativa de achar o Raspberry Pi na rede (66ª parte, 20/12, 10h41)

- **Dono:** *"antes de continuar vamos tentar acessar o rasp novamente"*.
- **Feito:** `arp-scan` em `enp2s0` (192.168.0.205) e `wlx000f0037acf0` (192.168.0.250); `nmap -sn` e varredura da porta 22 em `192.168.0.0/24`; roteador Archer C6 lido por `tools/monitor/vigia_rich.py` (`ROUTER_ADMIN_PASSWORD` do `.env`, nunca impressa).
- **Resultado:** **Pi não encontrado.** Nenhum MAC Raspberry (`b8:27:eb`); 8 aparelhos responderam ao arp-scan (roteador, servidor, notebooks, TVs, lâmpadas, Echo). Porta 22 aberta só em `.1` (roteador), `.205` e `.250` (o próprio servidor). Roteador: **18 clientes** (antes 29), nenhum é o Pi; 60 linhas do registro sem DHCP/evento do Pi (só DHCP da TV `.192`).
- **Provas:** saída do `arp-scan`/`nmap` e JSON do `vigia_rich.py` (rc=0); sem mudança de código; testes não rodaram.
- **Registros:** `docs/CHANGELOG.md` 66ª parte, `iniciar/session.json` (`pi_nova_tentativa_2026_12_20`), `iniciar/ATRIBUICOES.md`, `txt.txt`.
- **Estado:** o Pi continua fora da LAN; depende de o dono conferir cartão/LEDs/cabo/porta Ethernet. Próxima tabela: `biblia.versoes`.

## §18 — Cartão do Pi conferido; HDMI ativo, IP fixo e Wi-Fi (67ª parte, 20/12, 11h17)

- **Dono:** *"coloquei o cartão no servidor"* → *"troquei o plug"* → *"ative a HDMI e fixe um IP, assim evitamos muito trabalho, ative o WIFI também"*.
- **Cartão (leitor GEMBIRD, `/dev/sde`, 28,9 GB):** partições montadas em leitura; `fsck.vfat -n` e `e2fsck -fn` sem erros. Bootfs com `ssh` (0 B) e `userconf.txt` (usuário `od`). Rootfs Debian 13 trixie sem `/home/od` e sem chaves SSH: o primeiro boot não chegou ao systemd. Porém a partição 2 já foi ampliada de 2,4 GB para 28,4 GB pelo script do initramfs (`resize_early`): o kernel/initramfs rodou ao menos uma vez. O sistema de arquivos ainda tem 2,4 GB.
- **Feito no cartão:**
  - `config.txt`: `hdmi_force_hotplug=1` (HDMI sempre ativo, mesmo sem detectar a TV).
  - `cmdline.txt`: `net.ifnames=0` (garante os nomes `eth0` e `wlan0`).
  - Perfis NetworkManager (`/etc/NetworkManager/system-connections`, 600 root): `od-cabo` (eth0 fixo **192.168.0.210/24**, gw/DNS 192.168.0.1, métrica 100) e `od-wifi` (SSID Drakon, wlan0 fixo **192.168.0.211/24**, gw/DNS 192.168.0.1, métrica 600). Senha do Wi-Fi lida do netplan do servidor; não impressa.
  - `.210` e `.211` conferidos livres; cartão sincronizado e desmontado.
- **Provas:** `lsblk`, `lsusb`, `blkid`, `sfdisk`, `fsck.vfat -n`, `e2fsck -fn`, arquivos conferidos com senha mascarada. Sem mudança de código; testes não rodaram.
- **Registros:** `docs/CHANGELOG.md` 67ª parte, `iniciar/session.json` (`pi_cartao_analisado_hdmi_ip_wifi_2026_12_20`), `iniciar/ATRIBUICOES.md`, `txt.txt`.
- **Próximo:** dono tira o cartão, põe no Pi com cabo HDMI e liga; depois busca na LAN em `.210` (cabo) e `.211` (Wi-Fi) e `ssh od@<ip>`.

## 68ª parte — Raspberry Pi online: HDMI, SSH, IP fixo e Wi-Fi (2026-12-20, 14h40)

- **Autor:** Freebuff (Buffy).
- **Pedido do dono:** *"rodou, tela esta pedindo a senha"*.
- **Feito:** HDMI funcionando: o Pi mostra o login de console (usuário `od`, senha = `OD_SENHA_PADRAO`, nunca impressa). Achado na rede pelo cabo em `192.168.0.210` (MAC `b8:27:eb:ba:fa:ac`); `ssh od@192.168.0.210` autenticou. Estado: `raspberrypi`, `aarch64`, Debian 13 trixie, raiz 28G (11% usada), `vcgencmd get_throttled` = `0x0`. Wi-Fi: `wlan0` estava `unavailable` por soft-block do rfkill (`soft=1`); destravado com `nmcli radio wifi on`; perfil `Drakon` conectou e `wlan0` recebeu `192.168.0.211/24` (gw/DNS .1). O destravamento ficou salvo. Chave pública do servidor instalada em `/home/od/.ssh/authorized_keys`; SSH por chave OK.
- **Provas:** ping `.210` e `.211`; SSH com senha e por chave (`KEY_OK`); `nmcli -t dev status` (`wlan0:wifi:connected:Drakon`); `ip -br addr show wlan0`.
- **Modificados:** `docs/CHANGELOG.md` (68ª parte), `iniciar/session.json` (`pi_online_ssh_wifi_2026_12_20`), `iniciar/2026-12-19_conversa_omegadrakon.md` (§19), `iniciar/ATRIBUICOES.md`, `txt.txt`.
- **Intenção e prova:** confirmar o primeiro boot com HDMI e rede fixa. Prova: os testes acima; sem código novo; testes do projeto não rodaram.
- **Estado:** Pi online em `.210` (cabo) e `.211` (Wi-Fi). Próximo: `apt update && apt full-upgrade`, nome estável, vigia; depois `biblia.versoes`.

## 69ª parte — Pi atualizado, nome `od-pi`, prompt de senha mantido (2026-12-20, 11h50)

- **Autor:** Freebuff (Buffy).
- **Pedido do dono:** *"deixe o prompt para impedir acesso de estranhos, faça as atualizações e instalações necessárias"*.
- **Feito:** login automático NÃO ativado — `getty@tty1` segue chamando `agetty` com pedido de senha (conferido; sem drop-in). `apt-get update && apt-get full-upgrade` no Pi (0 pendentes); instalados `git`, `jq` e `unattended-upgrades`, com `/etc/apt/apt.conf.d/20auto-upgrades` ligando lista e upgrade diários (serviço `enabled`/`active`). Hostname trocado para `od-pi` e `preserve_hostname: true` no cloud-init para não voltar a `raspberrypi`; fuso para `America/Sao_Paulo`.
- **Provas:** `UPGRADE_DONE`/`RC=0`; `apt list --upgradable` vazio; `dpkg-query` mostra os 3 instalados; após `reboot`, `hostname` = `od-pi`, `eth0` 192.168.0.210 e `wlan0` 192.168.0.211 ativos, `nmcli con show --active` com `od-cabo` e `Drakon`, `vcgencmd get_throttled` = `0x0`, `unattended-upgrades` ativo, `authorized_keys` 600 preservado; SSH por chave em `.210` (`KEYS_OK`) e `.211` (`WIFI_SSH_OK`).
- **Modificados:** `docs/CHANGELOG.md` (69ª parte), `docs/SEGUNDO_NO.md`, `iniciar/session.json` (`pi_atualizado_hostname_2026_12_20`), `iniciar/2026-12-19_conversa_omegadrakon.md` (§20), `iniciar/ATRIBUICOES.md`, `txt.txt`.
- **Intenção e prova:** deixar o nó atualizado e seguro, mantendo o login por senha na tela. Sem código novo; testes do projeto não rodaram.
- **Estado:** Pi pronto. Próximo: vigia do servidor no Pi; depois `biblia.versoes`.

## 70ª parte — Vigia do servidor instalado no Pi (2026-12-20, 12h05)

- **Autor:** Freebuff (Buffy).
- **Pedido do dono:** *"instale"* (o vigia do servidor no Pi).
- **Feito:** `tools/monitor/vigia_pi.py` (só stdlib) — testa `http://192.168.0.205:8000/` a cada 60 s; após 3 falhas seguidas avisa por Telegram (externo) e ntfy (LAN, best-effort); repete a cada 30 min enquanto fora; avisa quando volta com a duração; modo `--teste`. Unit `tools/monitor/od-vigia.service`. No `od-pi`: `/opt/od-vigia/vigia.py`, `/etc/od-vigia/vigia.env` (600 root, com credenciais Telegram/ntfy copiadas do `.env`, nunca impressas) e `/etc/systemd/system/od-vigia.service`; `enable --now`.
- **Provas:** `pytest tests/test_vigia_pi.py` 6 passed; `systemctl is-active`/`is-enabled` = active/enabled; `journalctl -u od-vigia` mostra `vigia iniciado: url=http://192.168.0.205:8000/ intervalo=60s falhas=3`; `--teste` → `health ... ok` e `telegram=ok ntfy=ok`.
- **Modificados:** `tools/monitor/vigia_pi.py`, `tools/monitor/od-vigia.service`, `tests/test_vigia_pi.py` (novos), `docs/CHANGELOG.md` (70ª parte), `docs/PENDENCIAS.md` (nº 1), `docs/ANALISE_SISTEMA_TODO.md`, `docs/SEGUNDO_NO.md`, `iniciar/session.json` (`vigia_pi_2026_12_20`), `iniciar/2026-12-19_conversa_omegadrakon.md` (§21), `iniciar/ATRIBUICOES.md`, `txt.txt`.
- **Intenção e prova:** avisar o dono quando o servidor cair. Prova: testes locais e teste real no Pi (Telegram e ntfy aceitaram). O cenário de queda real não foi desligado o servidor para testar; a lógica está coberta nos testes.
- **Estado:** vigia rodando no Pi. Próximo: decisão do dono sobre senha no SSH; depois `biblia.versoes`.

## 71ª parte — Backup no Pi, vigia do Pi no servidor e backup diário só se mudou (2026-12-20, 12h35)

- **Autor:** Freebuff (Buffy).
- **Pedido do dono:** *"faça um backup no pi de coisas muito importantes como as senhas do env. no servidor construa também um vigia do pi para saber se ele continua trabalhando, pode colocar uma latencia maior para não sobrecarregar. faça o pi trabalhar junto, auxiliando todo o sistema"* e a revisão do backup diário: *"se não houver alteração não precisa fazer... só preciso de um por mes se eles foram iguais. backup diário so se diferente, se igual vira mensal."*
- **Feito:**
  - **Backup no Pi:** `tools/backup_para_pi.py` + `od-backup-pi.service/.timer` (03:20): `.env`, `~/.ssh/id_ed25519(.pub)` e o pg_dump mais recente → `~/backups/od/{env,chaves,pg_dumps}` (600/700, stdin, sha256 conferido; rotação 14/2/3). Igual no mesmo mês é pulado.
  - **Vigia do Pi (servidor):** `tools/monitor/vigia_do_pi.py` + `od-vigia-do-pi.service` (unit de usuário): TCP 22 em `.210` e `.211`, a cada 5 min; 3 falhas → Telegram + ntfy; repete 60 min; avisa na volta.
  - **Revisão dos backups diários:** `core/backup.py` (perfil estado): retenção/representante mensal (12) e dedupe — tar com sha256 igual ao de arquivo do mesmo mês não é criado; mês novo guarda o representante. `data/pi` e `data/legado_cartao_drakon_2026-12-19` fora do diário (532 MB + 1,3 GB; tar tinha ido de ~3 MB para 1,8 GB em 20/12). `runtime/pg_dump_diario.py`: dump igual no mês é descartado; poda 14 + 1 por mês.
- **Provas:** `pytest tests/test_backup.py tests/test_pg_dump_diario.py tests/test_vigia_do_pi.py tests/test_vigia_pi.py` — 109 passed; `od-vigia-do-pi` active; `od-backup-pi.timer` enabled; backup rodou 2× (2ª pulou os 4 itens); `--teste`: pi ok, telegram=ok ntfy=ok; Pi com 19M em `~/backups/od`.
- **Modificados:** `core/backup.py`, `runtime/pg_dump_diario.py`, `tools/backup_para_pi.py`, `tools/monitor/vigia_do_pi.py`, `tools/monitor/vigia_pi.py`, `runtime/systemd/od-vigia-do-pi.service`, `od-backup-pi.service`, `od-backup-pi.timer`, `tests/test_backup.py`, `tests/test_pg_dump_diario.py`, `tests/test_vigia_do_pi.py`, `docs/CHANGELOG.md` (71ª parte), `docs/SEGUNDO_NO.md`, `iniciar/session.json` (`backup_pi_vigia_servidor_dedupe_2026_12_20`), `iniciar/2026-12-19_conversa_omegadrakon.md` (§22), `iniciar/ATRIBUICOES.md`, `txt.txt`.
- **Estado:** entregue. Próximo: `biblia.versoes`.

## 72ª parte — `biblia.versoes` analisada (2026-12-20, 12h50)

- **Autor:** Freebuff (Buffy).
- **Pedido do dono:** *"sim"* (analisar `biblia.versoes`).
- **Feito:** SQL no Postgres: `biblia.versoes` tem 14 linhas. 13 traduções completas (66 livros; 31.102 a 31.105 versículos, diferença de divisão em 5 livros: I Reis, João, II Coríntios, III João, Apocalipse). Versão 14 `Omega Drakon` vazia (0 versículos). 794 textos vazios: 793 na NTLH (id 5, 37 livros; Números 215, I Crônicas 143, Neemias 94, Esdras 76…) e 1 na NVT (id 7, Salmos 95:95). 2 duplicados de chave na Basic English (id 11): Salmos 76:1 (78 e 62 chars) e João 1:38 (168 e 1 char). 10 livros cadastrados (deuterocanônicos, ids 67–76) sem versículo; o cadastro tem 76 livros, 66 usados.
- **Provas:** saídas do `psql` (`\d`, contagens por `vrs_id`, vazios por livro, duplicados por chave, livros sem versículo).
- **Modificados:** `docs/BANCOS_RASP_TABELAS.md` (§1 e §5), `docs/BANCOS_RASP_ANALISE.md` (§2.1), `docs/CHANGELOG.md` (72ª parte), `iniciar/session.json` (`biblia_versoes_2026_12_20`), `iniciar/2026-12-19_conversa_omegadrakon.md` (§23), `iniciar/ATRIBUICOES.md`, `txt.txt`.
- **Estado:** entregue; decisões abertas do dono (versão 14 vazia, 794 vazios, 2 duplicados). Próxima tabela: `biblia.livros`.

## 72ª parte (nota) — decisão do dono sobre `biblia.versoes` (2026-12-20, 12h55)

- **Dono:** as 13 versões são traduções de vários autores — não mexer; a versão 14 `Omega Drakon` é dele, criada para tirar as divergências; pode ter campos extras (trabalho em andamento); pedirá ajuda no futuro.
- **Feito:** registrado em `docs/BANCOS_RASP_TABELAS.md` §5 e `iniciar/session.json`. Nada alterado no banco.

## 73ª parte — Mapa da versão 14 `Omega Drakon` (2026-12-20, 13h00)

- **Autor:** Freebuff (Buffy).
- **Pedido do dono:** *"pode mapear"* (a versão 14 da Bíblia, dele); comentou que os vazios devem ser de autores que não consideram certos profetas e dos 10 livros que muitos dizem não fazer parte da Bíblia.
- **Feito:** mapa da versão 14 e do schema `biblia`: a versão 14 é 1 linha em `biblia.versoes` com 0 versículos; não há campos extras no banco atual; o site PHP antigo previa `titulo`, `assunto`, `estudo`, `capver` por versículo em tabelas por livro que não vieram. Os 793 vazios da NTLH têm texto na mesma referência em outra versão (793/793), em 37 livros (Números 215, I Crônicas 143, Neemias 94, Esdras 76…); o vazio da NVT é Salmos 95:95. Os 10 livros sem versículo são os deuterocanônicos, com grupos próprios (9/10/11) e Oração de Manassés no grupo 1 (provável engano de cadastro).
- **Provas:** `psql` (`information_schema`, contagens, consultas de vazios e livros sem versículo) e leitura do código PHP do legado. Nada alterado no banco; sem código novo; testes do projeto não rodaram.
- **Modificados:** `docs/BANCOS_RASP_TABELAS.md` (§5), `docs/CHANGELOG.md` (73ª parte), `iniciar/session.json`, `iniciar/2026-12-19_conversa_omegadrakon.md` (§24), `iniciar/ATRIBUICOES.md`, `txt.txt`.
- **Estado:** entregue; próximo: `biblia.livros`.

## 73ª parte (nota) — requisito da versão 14 `Omega Drakon` (2026-12-20, 13h20)

- **Dono:** como todos os livros estão no mesmo banco, os que têm campo a mais abrem campos que ficam vazios nos que não têm. A versão 14 dele vai absorver todos e não ter campos vazios; os campos são referências de pesquisa. Vai mandar fotos das bíblias físicas para mostrar do que se trata.
- **Feito:** conferido por SQL: em `biblia.livros` (76), `liv_data`, `liv_assunto`, `liv_tema` e `liv_proposito` existem em todas, mas só 11 livros têm texto (Gênesis: data e assunto; 10 deuterocanônicos ids 67–76: os 4). Os outros 65 estão em branco. `biblia.estudo`: 39 linhas, todas de Gênesis. Requisito registrado em `docs/BANCOS_RASP_TABELAS.md` §5 e `iniciar/session.json`. Nada alterado no banco. Aguardando as fotos.

## 73ª parte (nota 2) — Pasta `analise` na raiz e fotos das bíblias (2026-12-20, 13h30)

- **Dono:** mandou as fotos para `analise/`; pediu para colocar a pasta `analise` na raiz, fora do sistema, pois "não faz parte de OD, é a pasta de absorção"; confirmou: *"não vamos mexer nas 13 versões, apenas a 14 que será completada"*.
- **Feito:** `analise/` movida de `/home/alex/OmegaDrakon/analise` para `/home/alex/analise` (continha 3 fotos, 10,8 MB). `iniciar/RULES.md` regras 17 e 22 atualizadas com o novo local. Fotos analisadas sem copiar conteúdo para o repo: (1) índice temático "Ajuda com os problemas da vida"/"Orientação" (~35 assuntos com referências e página); (2) índice doutrinário numerado (págs. 1652–1653, seções 5–13 com subitens A/B/C e referências); (3) página de bíblia de estudo (Gênesis 2, págs. 6–7) com notas de rodapé, referências cruzadas e comentário por versículo. Registrado em `docs/BANCOS_RASP_TABELAS.md` §5, `iniciar/session.json` (`analise_pasta_raiz_fotos_biblias_2026_12_20`), `txt.txt` e CHANGELOG.
- **Estado:** fotos intactas em `/home/alex/analise`; aguardando o dono dizer se arquiva as fotos e como quer os campos da versão 14.

## 74ª parte — Fotos apagadas e `biblia.livros` analisada (2026-12-20, 13h45)

- **Autor:** Freebuff (Buffy).
- **Pedido do dono:** *"as fotos eram só pra orientação dos serviços, pode apagar. pode prosseguir"*.
- **Feito:** as 3 fotos de `/home/alex/analise` foram apagadas (pasta vazia; nada foi copiado para o repo). Análise de `biblia.livros` por SQL: 76 linhas, 12 colunas NOT NULL; 49 AT e 27 NT; 11 grupos; `liv_posicao` contínua no NT (1–27) e no AT cânon (1–39), com os 10 deuterocanônicos fora da faixa (40, 126, 171–172, 181–184, 231–232) e buracos grandes; `liv_capitulos` é texto e bate com os versículos nos 66 livros usados (vazio em III e IV Macabeus); 7 nomes com alternativos por `;`; `liv_aut_id` todos 1 (Desconhecido); sem chave estrangeira declarada; os 4 campos de pesquisa (`liv_data`, `liv_assunto`, `liv_tema`, `liv_proposito`) são NOT NULL mas estão vazios em **65 de 76** — preenchidos só em Gênesis (data e assunto) e nos 10 deuterocanônicos (4 campos); Oração de Manassés no grupo 1 (Pentateuco), posição 40 (provável engano de cadastro). Nada alterado no banco.
- **Provas:** `psql` (`\d`, contagens por testamento/grupo/autor, lista ordenada, capítulos reais × cadastrados, campos preenchidos).
- **Modificados:** `docs/BANCOS_RASP_TABELAS.md` (§6 Tabela 4, §1), `docs/BANCOS_RASP_ANALISE.md` (§2.1), `docs/CHANGELOG.md` ([1.49.9]), `iniciar/session.json` (`biblia_livros_2026_12_20`), `iniciar/ATRIBUICOES.md`, `txt.txt`.
- **Estado:** entregue. Próxima tabela: `biblia.testamentos`.

## 75ª parte — `biblia.testamentos` analisada (2026-12-20, 14h00)

- **Autor:** Freebuff (Buffy).
- **Pedido do dono:** *"sim, siga"*.
- **Feito:** SQL: `biblia.testamentos` tem 2 linhas (`tes_id` 1 = Antigo Testamento, 2 = Novo Testamento), colunas `tes_id` smallint identidade PK e `tes_nome` varchar(30) NOT NULL; sem UNIQUE em `tes_nome`. Confirmado em `pg_constraint`: o schema `biblia` não tem nenhuma chave estrangeira (só 7 PK e 4 UNIQUE). Em `biblia.livros`, 49 livros com `liv_tes_id=1` e 27 com `2` — todos batem com esta tabela. Nada alterado no banco.
- **Provas:** `psql` (`\d`, linhas, `pg_constraint`, contagem de livros por testamento).
- **Modificados:** `docs/BANCOS_RASP_TABELAS.md` (§7 Tabela 5, §1), `docs/CHANGELOG.md` ([1.49.10]), `iniciar/session.json` (`biblia_testamentos_2026_12_20`), `iniciar/ATRIBUICOES.md`, `txt.txt`.
- **Estado:** entregue. Próxima: `biblia.autor`.

## 76ª parte — `biblia.autor` analisada (2026-12-20, 14h15)

- **Autor:** Freebuff (Buffy).
- **Pedido do dono:** *"sim"*.
- **Feito:** SQL: `biblia.autor` tem 1 linha (`aut_id` 1 = "Desconhecido"), colunas `aut_id` smallint identidade PK e `aut_nome` varchar(50) NOT NULL UNIQUE (`autor_aut_nome_key`). Confirmado em `pg_constraint`: o schema `biblia` não tem nenhuma chave estrangeira (só 7 PK e 4 UNIQUE). Em `biblia.livros`, os 76 livros têm `liv_aut_id=1` — todos apontam para "Desconhecido". Nenhum autor real cadastrado. Nada alterado no banco.
- **Provas:** `psql` (`\d`, linhas, `pg_constraint`, contagem de `livros.liv_aut_id`).
- **Modificados:** `docs/BANCOS_RASP_TABELAS.md` (§8 Tabela 6, §1), `docs/CHANGELOG.md` ([1.49.11]), `iniciar/session.json` (`biblia_autor_2026_12_20`), `iniciar/ATRIBUICOES.md`, `txt.txt`.
- **Estado:** entregue. Próxima: `biblia.grupo`.

## 77ª parte — `biblia.grupo` analisada (2026-12-20, 14h30)

- **Autor:** Freebuff (Buffy).
- **Pedido do dono:** *"siga"*.
- **Feito:** SQL: `biblia.grupo` tem 11 linhas (Pentateuco ou Lei; Históricos; Sapienciais ou Poéticos; Profetas Maiores; Profetas Menores; Históricos - Evangelhos; Cartas dos Apóstolos ou Epistolas; Proféticos - Revelações; e 3 grupos de Apócrifos), colunas `grp_id` smallint identidade PK e `grp_nome` varchar(50) NOT NULL UNIQUE (`grupo_grp_nome_key`). Sem FK no schema `biblia`; os 76 livros usam os 11 grupos, 0 órfãos. Atos (NT) está no grupo 2 (Históricos); Oração de Manassés no grupo 1 (Pentateuco), provável erro. Nada alterado no banco.
- **Provas:** `psql` (`\d`, linhas, `pg_constraint`, contagem e nomes por grupo, órfãos).
- **Modificados:** `docs/BANCOS_RASP_TABELAS.md` (§9 Tabela 7, §1), `docs/CHANGELOG.md` ([1.49.12]), `iniciar/session.json` (`biblia_grupo_2026_12_20`), `iniciar/ATRIBUICOES.md`, `txt.txt`.
- **Estado:** entregue. Próxima: `biblia.estudo`.

## 78ª parte — `biblia.estudo` analisada (2026-12-20, 14h45)

- **Autor:** Freebuff (Buffy).
- **Pedido do dono:** *"segue"*.
- **Feito:** SQL: `biblia.estudo` tem 39 linhas, todas de Gênesis (livro 1), capítulos 1–18 (1–4 linhas por capítulo; quase sempre o versículo 1, com extras em alguns capítulos), sem duplicatas de (capítulo, versículo) nem de título; os 39 versículos existem em `biblia.versiculos`. Colunas todas NOT NULL: `est_id` integer identidade PK, `est_liv_id`/`est_capitulo`/`est_versiculo` smallint, `est_titulo` varchar(255), `est_estudo` text; só PK, sem FK. `est_titulo` tem 10–55 caracteres; `est_estudo` está **vazio** (length 0) nas 39 linhas. Sem coluna de versão. Nada alterado no banco. O conteúdo dos títulos não foi copiado para o repo.
- **Provas:** `psql` (`\d`, contagens por capítulo, tamanhos, duplicatas, existência dos versículos, `pg_constraint`).
- **Modificados:** `docs/BANCOS_RASP_TABELAS.md` (§10 Tabela 8, §1), `docs/CHANGELOG.md` ([1.49.13]), `iniciar/session.json` (`biblia_estudo_2026_12_20`), `iniciar/ATRIBUICOES.md`, `txt.txt`.
- **Estado:** entregue. Próxima: `biblia.versiculos`.

## 79ª parte — `biblia.versiculos` analisada e schema `biblia` fechado (2026-12-20, 14h15)

- **Autor:** Freebuff (Buffy).
- **Pedido do dono:** *"siga até o terminho de bíblia"*; observou que os bancos não têm chaves, mas as tabelas estão relacionadas por valor — trabalho que ele estava fazendo sozinho.
- **Feito:** SQL: `biblia.versiculos` tem **404.351 linhas** (o número 404.494 era estimativa), 13 versões (ids 1–13; versão 14 com 0 linhas), 66 livros, 1.189 capítulos por versão (15.457 pares versão+livro+capítulo), 31.108 referências distintas. 6 colunas NOT NULL: `ver_id` integer identidade PK, `ver_vrs_id`/`ver_liv_id`/`ver_capitulo`/`ver_versiculo` smallint, `ver_texto` text; só PK, sem FK nem UNIQUE; sequência em 404.351; 77 MB (68 MB tabela + 8,9 MB índice). 0 órfãos; `livros.liv_capitulos` bate em 66/66; 0 buracos de capítulo; só 1 capítulo não contínuo (NVT, Salmos 95: 12 versículos, mínimo 1, máximo 95); 2 duplicatas (Basic English: Salmos 76:1 e João 1:38). Textos: mín 0, máx 1.562 (NTLH), mediana 118; 794 vazios (NTLH 793, NVT 1); 24.504 linhas em 7 versões com tags HTML (`<J>`, `<em>`, `<i>`, `<n>`, `<br>`, casos isolados); 140+ entidades e 6 numéricas; 10.433 linhas com quebra de linha; 24.586 com espaço nas bordas. 8 referências aparecem em menos de 13 versões; 8 livros variam de total entre versões. **Fechamento do schema `biblia`:** 7/7 tabelas analisadas; nenhuma FK; ligações por valor 100% íntegras (`livros`→`autor`/`grupo`/`testamentos`, `versiculos`→`versoes`/`livros`, `estudo`→`versiculos`, `liv_capitulos`→capítulos reais). Faltam para a versão 14: autores reais, 4 campos de pesquisa em 65 livros, texto de estudo, versículos da 14 e estrutura para índices/notas. Nada alterado no banco.
- **Provas:** `psql` (estrutura, contagens, integridade, duplicatas, numeração, marcação por contagem, `pg_constraint`).
- **Modificados:** `docs/BANCOS_RASP_TABELAS.md` (§11, §12, §1), `docs/BANCOS_RASP_ANALISE.md`, `docs/CHANGELOG.md` ([1.49.14]), `iniciar/session.json` (`biblia_versiculos_2026_12_20`), `iniciar/ATRIBUICOES.md`, `txt.txt`.
- **Estado:** entregue. Schema `biblia` fechado. Próxima: `estacao.dados`.

## 80ª parte — versão 14 guardada no TODO + `estacao.dados` analisada (2026-12-20, 14h35)

- **Autor:** Freebuff (Buffy).
- **Pedido do dono:** *"guarde no TODO e vamos para o próximo"*; antes disse que as faltas da versão 14 são justamente onde precisa de ajuda e que vai popular com os dados das outras 13 versões e das suas bíblias físicas.
- **Feito:** bloco novo no TODO (`docs/ANALISE_SISTEMA_TODO.md` §9): "Versão 14 `Omega Drakon` — popular com as 13 versões + bíblias físicas", com 5 subitens (texto, autores reais + 4 campos de livro, texto de estudo, estrutura nova para índices/notas, entrada dos dados das bíblias físicas); pendência nº 19 em `docs/PENDENCIAS.md` (abertas 8 → 9). SQL `estacao.dados`: 14.497 linhas, 1 sensor (`Uno`), 22/11/2023 21:56:22 a 18/03/2024 20:12:32 (109 dias; média 133/dia); 7 colunas (data timestamp NOT NULL, sensor varchar(25) NOT NULL, 5 `real`); 0 PK, 0 UNIQUE, 0 FK, 0 índice; 0 nulos, 0 duplicatas. Faixas: umidade 21–39 % (média 29,7), temperaturac 18–49 °C (29,4); `temperaturaf` e `indicef` são a conversão exata para Fahrenheit; 0 valores implausíveis. Intervalos: mediana 600 s, mín 2 s, máx 7 d 20 h; 10 buracos > 1 h (3 > 1 dia). A coleta parou em 18/03/2024. Nada alterado no banco.
- **Provas:** `psql` (estrutura, chaves/índices, nulos, faixas, conversões, intervalos, por mês).
- **Modificados:** `docs/ANALISE_SISTEMA_TODO.md`, `docs/PENDENCIAS.md`, `docs/BANCOS_RASP_TABELAS.md` (§13, §1), `docs/BANCOS_RASP_ANALISE.md` (§2.2), `docs/CHANGELOG.md` ([1.49.15]), `iniciar/session.json` (`estacao_dados_2026_12_20`), `iniciar/ATRIBUICOES.md`, `txt.txt`.
- **Estado:** entregue. Próxima: `computador.internet`.

## 81ª parte — schema `estacao` retirado para backup; recriar do zero no TODO (2026-12-20, 14h45)

- **Autor:** Freebuff (Buffy).
- **Pedido do dono:** *"estação está desativado no momento, coloque no TODO para recriar no futuro e jogue esse banco no backup, quando criarmos outro vamos iniciar do zero com os campos certos"*.
- **Feito:** backup do schema `estacao` via `pg_dump -n estacao | gzip` em `data/legado_cartao_drakon_2026-12-19/bancos_retirados/estacao_2026-12-20.sql.gz` (fora do Git, chmod 600); dump conferido: `CREATE SCHEMA estacao`, `CREATE TABLE estacao.dados` e 14.497 linhas no `COPY`. Depois `DROP SCHEMA estacao CASCADE` (o schema tinha 1 tabela). Banco agora com 8 schemas importados e 89 tabelas. Nenhum código do projeto usava `estacao`. TODO: novo bloco "Estação meteorológica — recriar do zero no futuro" em `docs/ANALISE_SISTEMA_TODO.md` §9 (campos certos desde o início; sugestão com id, data/hora com fuso, sensor, temperatura em °C, umidade em %, chave e índice; calibrar o sensor). Pendência nº 20 em `docs/PENDENCIAS.md` (abertas 9 → 10).
- **Provas:** `pg_dump`/`zcat` (estrutura e linhas), `psql` (DROP e contagem), `grep` (sem uso no código).
- **Modificados:** `docs/ANALISE_SISTEMA_TODO.md`, `docs/PENDENCIAS.md`, `docs/BANCOS_RASP_TABELAS.md` (§13, §1), `docs/BANCOS_RASP_ANALISE.md` (panorama, §2.2), `docs/CHANGELOG.md` ([1.49.16]), `iniciar/session.json` (`estacao_backup_2026_12_20`), `iniciar/ATRIBUICOES.md`, `txt.txt`.
- **Estado:** entregue. Próxima: `computador.internet`.

## 82ª parte — `computador.internet` analisada (2026-12-20, 15h00)

- **Autor:** Freebuff (Buffy).
- **Pedido do dono:** *"prossiga"*.
- **Feito:** SQL `computador.internet`: 2.457 testes, de 14/03/2021 21:00:27 a 12/06/2021 16:30:21 (91 dias); 6 colunas todas NOT NULL (`id` integer identidade PK, `datahora` timestamp padrão `CURRENT_TIMESTAMP`, `download`/`upload`/`ping`/`perdido` real); só PK, sem UNIQUE/FK/outro índice; sequência em 2.457 = maior id; ids 1–2.457 sem buraco; 0 nulos e 0 duplicatas de `datahora`. Unidades confirmadas no código legado `home_alex/Alex/SpeedMonitor/speed.py` (`/usr/bin/speedtest`): ping em ms, download e upload em Mbps, perdido em % (Loss). Horário: maioria às :30 (1.982), :15 159, :00 152, :45 160; mediana de ~1 h (3.599 s), mín 7 min 10 s, máx 4 d 22 h 28 min; 7 buracos > 2 h (2 > 1 dia: 26/03 e 11/04/2021). Médias por mês (testes/dl/up/ping/perd): mar 768 / 85,8 / 29,4 / 7,4 / 0,3; abr 671 / 88,4 / 66,4 / 6,6 / 0,4; mai 738 / 91,7 / 72,6 / 6,5 / 0,4; jun 280 / 87,5 / 73,1 / 4,0 / 0,0. Faixas: download 0,91–94,80 (média 88,50), upload 1,10–76,63 (57,45), ping 0,71–46,79 (6,54), perdido 0,00–25,70 % (0,30); perdido=0 em 2.036 linhas; outliers: 8 download < 10 Mbps, 2 upload < 5 Mbps, 157 ping > 30 ms. Nada alterado no banco.
- **Provas:** `psql` (estrutura, chaves/índices, nulos, faixas, por mês, intervalos, extremos, sequência) e leitura do `speed.py` legado.
- **Modificados:** `docs/BANCOS_RASP_TABELAS.md` (§14, §1), `docs/BANCOS_RASP_ANALISE.md` (§2.3), `docs/CHANGELOG.md` ([1.49.17]), `iniciar/session.json` (`computador_internet_2026_12_20`), `iniciar/ATRIBUICOES.md`, `txt.txt`.
- **Estado:** entregue. Próxima: `exames` (`Hemograma`, `Sangue`, `UrinaT1`).

## 83ª parte — medição de internet no TODO; schema `computador` retirado para backup (2026-12-20, 15h10)

- **Autor:** Freebuff (Buffy).
- **Pedido do dono:** a tabela `computador.internet` era de dados sobre a internet; *"acho que já faz essas medições e controle. se não existir coloque como possibilidade futura"* e *"mande para backup"*.
- **Feito:** conferido no código que o sistema não mede velocidade da internet: `tools/monitor/network_watchdog.py` só faz inventário/detecção na LAN (ARP/ping) e `tools/monitor/sonda_suplentes.py` só mede latência de serviços locais (llama-server/kiwix). Backup do schema `computador` via `pg_dump -n computador | gzip` em `data/legado_cartao_drakon_2026-12-19/bancos_retirados/computador_2026-12-20.sql.gz` (fora do Git, chmod 600); dump conferido: `CREATE SCHEMA computador`, `CREATE TABLE computador.internet` e 2.457 linhas no `COPY`. Depois `DROP SCHEMA computador CASCADE`. Banco agora com 7 schemas importados e 88 tabelas. TODO: bloco "Medir velocidade da internet — possibilidade futura" em `docs/ANALISE_SISTEMA_TODO.md` §9 (sugestão: speedtest por timer, tabela própria com id, data/hora com fuso, download/upload em Mbps, ping em ms, perda em %, provedor/servidor, chave e índice; só com ordem do dono). Pendência nº 21 em `docs/PENDENCIAS.md` (abertas 10 → 11).
- **Provas:** `grep` (sem medição de velocidade no código), `pg_dump`/`zcat`, `psql` (DROP e contagem).
- **Modificados:** `docs/ANALISE_SISTEMA_TODO.md`, `docs/PENDENCIAS.md`, `docs/BANCOS_RASP_TABELAS.md` (§14, §1), `docs/BANCOS_RASP_ANALISE.md` (panorama, §2.3), `docs/CHANGELOG.md` ([1.49.18]), `iniciar/session.json` (`computador_backup_2026_12_20`), `iniciar/ATRIBUICOES.md`, `txt.txt`.
- **Estado:** entregue. Próxima: `exames` (`Hemograma`, `Sangue`, `UrinaT1`).

## 84ª parte — `exames` analisadas (2026-12-20, 15h25)

- **Autor:** Freebuff (Buffy).
- **Pedido do dono:** *"pode analisar exames. esse é um banco com meus exames médicos, é particular e serve apenas para mim. então permanece com acesso adm"*; *"todos os anos tenho pelo menos um exame, vou continuar atualizando essa tabela, voce vai me ajudar, ja sabe..."*.
- **Feito:** SQL `exames` (só estrutura, contagens, datas e formato; **nenhum valor clínico copiado**): 3 tabelas — `Hemograma` (7 linhas, 27 colunas), `Sangue` (7, 14) e `UrinaT1` (6, 26) — 20 exames, de 20/01/2018 a 18/01/2023. Cada uma tem `id` integer identidade PK e `data` date UNIQUE (`Hemograma_pkey`/`Hemograma_data_key`, `Sangue_pkey`/`Sangue_data_key`, `UrinaT1_pkey`/`UrinaT1_data_key`); nenhum outro índice; sem FK no schema. Ids 1–7/1–7/1–6. `nome` = 95 nos 20 registros (1 titular, 0 órfãos em `public.pessoas` id 95, origem `pessoal`, que era o id 1 de `pessoal.principal`). Datas: Hemograma e Sangue com as mesmas 7 (20/01/2018, 12/04/2018, 16/02/2019, 15/01/2020, 10/02/2021, 20/05/2022, 18/01/2023); UrinaT1 com as 6 primeiras; 6 datas com os 3 juntos. Nulos: Hemograma só `Plasmocitos` (5) e 2+2 textos vazios nas morfologias; Sangue nulos em 6 colunas (máx 2); UrinaT1 0 nulos, 1 `odor` em branco. Nenhum código do sistema usa o schema. Privacidade: só admin; não expor em site/API pública/chat/LLM. Tabela viva: o dono continua atualizando e vai pedir ajuda. Nada alterado no banco.
- **Provas:** `psql` (estrutura, chaves/índices, contagens, datas, nulos, vazios, ligação com `public.pessoas`) e `grep` no código.
- **Modificados:** `docs/BANCOS_RASP_TABELAS.md` (§15, §1), `docs/BANCOS_RASP_ANALISE.md` (§2.4), `docs/CHANGELOG.md` ([1.49.19]), `iniciar/session.json` (`exames_2026_12_20`), `iniciar/ATRIBUICOES.md`, `txt.txt`.
- **Estado:** entregue. Próxima: `juridico` (`firma`, `anexo`, `contatoout`, `contatos`, `fone`, `observacoes`).

## 85ª parte — Retomada por checkpoint: estado verde medido (2026-12-20, 15h41)

- **Autor:** OpenCode (MiMo).
- **Pedido do dono:** *"leia iniciar"* (regra 3). Nenhuma mudança de código — leitura, medição e registro.
- **Estado medido:** `brief_multi_ia` → versão 1.48.1, **HEAD == `origin/master` == `a2d76d9`**, **árvore limpa**; `od-core`, `od-llm`, `od-migracao-temp`, `od-vigia-do-pi` e `od-backup-pi.timer` **active**; Pi `od-pi` acessível por SSH (`.210`); **`/home/alex/analise` vazia** (regra 22); `txt.txt` (20/12 15h25) **sem pedido novo** do dono — última linha é a 84ª entrega (`exames`).
- **`/health` na 1ª leitura (15h38):** `degraded` — único check fora: `latencia` (`health p95=282.6ms`, site p95=1.5ms). **Causa medida:** uma única amostra lenta (282,6 ms) na série de **n=5** da sonda `od-io-probe` (timer de 5 min), onde o p95 é praticamente o máximo; o aquecimento já descartou 1 amostra (38,8 ms). Medição manual: 15 chamadas com **mediana 4,6 ms** (máx 182,7 ms só na 1ª, fria); `journalctl od-core -p err` desde 12h **sem nenhuma entrada**. Rodada da sonda às 15h39: `health p95=11,67 ms` (aquecimento de 242,4 ms descartado) → **`/health` voltou a `ok=true`, `status=up`, 37 checks, 0 fora**. **Transitório e autossolvido** — nenhuma correção necessária; sem código alterado.
- **Provas:** `brief_multi_ia.py`, `systemctl --user is-active`, `curl /health` (2 leituras + pós-sonda), 15 chamadas cronometradas, `journalctl -p err`, `data/io_monitor.json`, `ssh od@192.168.0.210`.
- **Modificados:** `iniciar/session.json` (`retomada_2026_12_20_1541`), `iniciar/ATRIBUICOES.md`, esta transcrição.
- **Estado:** pronto. Próxima da ordem: `juridico` (`firma`, `anexo`, `contatoout`, `contatos`, `fone`, `observacoes`) — só com ordem do dono (regra 26).

## 86ª parte — Quem é o titular `nome = 95` dos exames (2026-12-20, 15h52)

- **Autor:** OpenCode (MiMo).
- **Pedido do dono:** *"você falou que os exames são da pessoa id 95, me mostre quem é"*.
- **Feito:** SQL em `public.pessoas` id 95 → **é o próprio dono** (coluna `origem` = `pessoal`; era o id 1 de `pessoal.principal`, remapeado para 95 na unificação da 65ª parte). Os dados de identificação (nome, e-mail, nascimento, CPF) foram mostrados **somente no chat, para ele** — **nada copiado para o repositório**. Confirmado por SQL: os **20 exames** apontam para 95 (Hemograma 7, Sangue 7, UrinaT1 6). É cadastro legado, não conta de login (`username` vazio; `role` user; `situacao` 1; `bot` Nicky; criado 01/11/2018, alterado 06/04/2019).
- **Provas:** `psql` (`\d public.pessoas`, `SELECT ... WHERE id = 95`, contagem dos 3 grupos de exames por `nome = 95`).
- **Modificados:** `iniciar/session.json` (`exames_titular_id95_2026_12_20`), `iniciar/ATRIBUICOES.md`, esta transcrição.
- **Estado:** respondido; nada alterado no banco. Próxima da ordem: `juridico`.

## 87ª parte — Suspeita de dados repetidos: varredura completa do banco (2026-12-20, 16h20)

- **Autor:** OpenCode (MiMo).
- **Pedido do dono:** *"calma que agora fiquei intrigado, deve ter dados repetidos no banco"* (depois de ver, na 86ª, que os 20 exames são do `pessoas.id = 95`).
- **Medido (regra 5, nada alterado):**
  - **Varredura de linha inteira** (`md5(row_to_json)`) em **todas as 88 tabelas**: **nenhuma** com linha idêntica.
  - **`public.conversation_messages` — duplicata real:** 382 linhas, **115 em 56 grupos idênticos**, **59 excedentes** (15,4%). **23 trocas duplas coladas** (user/resposta/user/resposta idênticos em sequência = mesma troca gravada 2×); 1 grupo com 3 cópias, 1 com 4; 7 não-colados; 3 com `llm_used` diferente. **Por usuário: alex 55 grupos / 58 excedentes, teste 1 / 1** — o do dono logado aparece mesmo como `alex`. `add_interaction()` grava user e resposta com o **mesmo `now`** (projeto, não bug); os dois pontos de gravação do orquestrador (`_record_terminal` linha 3911, `_post_process` linha 4006) estão em caminhos distintos — **causa da gravação dupla ainda não fechada**.
  - **`public.pessoas`:** 2 pares duplicados — `alex` (id 1 `conta` × 105 `pessoal`) e `teste` (id 2 `conta` × 107 `pessoal`). **Falsos positivos:** `EDUARDO` 57/81 e `ROBERTO` 21/30 são pessoas **diferentes** (matrícula e posto distintos; o `nome` do efetivo é só o primeiro nome). 0 e-mails, 0 CPFs, 0 matrículas repetidos.
  - **`llm_cache` não é duplicata:** `make_key()` = `sha256(normalizado + perfil)` (`memory/cache.py:167`) — "bom dia" com 7 chaves são 7 perfis.
  - **`registry_chat` não é duplicata:** `NV-SJ-2026-0003` 2× são as duas mensagens (pergunta/resposta) de uma conversa sobre a mesma peça.
  - **Limpos:** `biblia` (só os 2 versículos conhecidos da Basic English: Salmos 76:1 e João 1:38; livros/versões/estudos sem repetição), `exames` (datas repetidas entre as 3 tabelas = exames diferentes no mesmo dia), `auxiliar`/`juridico`/`usuario`/`veiculo` (0 valores de chave repetidos), `sessions` (25 tokens distintos).
- **Decisão do dono:** *"vou precisar verificar isso mais pra frente porque eu sou usuário logado, dever aparecer como alex"* → pendência **nº 22** em `docs/PENDENCIAS.md` (abertas 11 → 12), no fim da fila.
- **Provas:** `psql` (bloco `DO` com `md5(row_to_json)`, agrupamentos por chave natural, contagens por usuário, sequência de ids 1190–1210), leitura de `memory/history.py`, `memory/cache.py` e `core/orchestrator.py`.
- **Modificados:** `docs/PENDENCIAS.md` (nº 22), `docs/CHANGELOG.md` ([1.49.20], sem bump), `iniciar/session.json` (`duplicidade_banco_2026_12_20`), `iniciar/ATRIBUICOES.md`, esta transcrição.
- **Estado:** diagnóstico entregue; **nada alterado no banco, sem mudança de código, testes não rodaram**. Próxima da ordem: `juridico`.

## 88ª parte — `juridico` analisado: firmas e instituições (2026-12-20, 16h55)

- **Autor:** OpenCode (MiMo).
- **Pedido do dono:** *"não entendi porque pesquisou fora do banco"* → respondido: o banco mostra **o que** está repetido, o código mostra **se é erro ou de projeto** (daí a leitura de `memory/cache.py` e `core/orchestrator.py` na 87ª). E: *"prossiga com juridico. Juridico são as firmas, instituições financeiras que não são pessoas mas tem email, telefone, etc"*.
- **Feito:** SQL `juridico` — **6 tabelas, 1 linha no schema inteiro**: só `firma` (id 1) tem registro, com **nome e CNPJ preenchidos** (valores não copiados) e `fantasia`, `ie`, `fundacao`, **`responsavel` NULL**, `situacao`, `fechamento`, `classificacao` vazios; criada em 27/02/2021. CNPJ com 14 dígitos em **máscara antiga** (`17641738/0001-30`). `anexo`, `contatoout`, `contatos`, `fone`, `observacoes` **vazias**.
- **Achados:**
  1. **Sem chave de ligação:** nenhuma coluna das 5 tabelas aponta para `firma` (não existe `firma_id`) — o modelo era de **firma única** (dump com `AUTO_INCREMENT=2`). Para cadastro de várias firmas/instituições **falta a chave**.
  2. **Não existe e-mail em `firma`:** ele entraria em `contatoout` (`tipo` + `contato`), domínio `auxiliar.contato` (**0 Telefone, 1 Celular, 2 E-mail, 3 Site, 4 MSN, 5 ICQ, 6 WhatsAPP, 7 Skype**); telefone é `fone.fonet` ↔ `auxiliar.fonet` (1 Celular, 2 Fax, 3 Telefone). **As duas vazias.**
  3. **Endereço 100% por código:** `contatos.logra` char(5) ↔ `auxiliar.logra` (7 ruas), `cidade` char(11) ↔ `auxiliar.cidade`, `estado` (3), `pais`, `bairro`, `complemento`, `residenciat`, `altitudet` — sem FK e **sem rua por extenso**; tem `ptref`, `latitude`/`longitude`, `cep`.
  4. **`observacoes.obs` é `bytea`** (BLOB do MyISAM) — 0 linhas; se for usar, migrar para `text`.
- **Chaves:** 6 PK + 1 UNIQUE (`firma (cnpj, ie)`); **nenhuma FK** no schema; `firma_id_seq` = 1 e as outras 5 sequências nunca usadas. Nenhum código do sistema usa o schema (só o importador cita o nome). Privacidade: dado de empresa/terceiro, **só admin**.
- **Provas:** `psql` (`\d`, `pg_constraint`, `pg_index`, `information_schema.columns`, contagem, `pg_sequences`, `LEFT JOIN public.pessoas`), DDL do dump `juridico.sql.gz`, `SELECT`s nos domínios `auxiliar`.
- **Modificados:** `docs/BANCOS_RASP_TABELAS.md` (§16 Tabela 13, §1), `docs/BANCOS_RASP_ANALISE.md` (§2.6, panorama), `docs/CHANGELOG.md` ([1.49.21]), `iniciar/session.json` (`juridico_2026_12_20`), `iniciar/ATRIBUICOES.md`, `txt.txt`, esta transcrição.
- **Estado:** entregue; **nada alterado no banco, sem mudança de código, testes não rodaram**. Próxima da ordem (§1): **9. `auxiliar`** (50 tabelas de domínio; o item 8 já saiu com o `DROP SCHEMA pessoal`).

## 89ª parte — `auxiliar` analisado: os dicionários de padrão (2026-12-20, 17h30)

- **Autor:** OpenCode (MiMo).
- **Pedido do dono:** ele mesmo explica o propósito — *"uso as tabelas auxiliares para não ter que ficar digitando coisas repetidas e para manter o padrão, por exemplo: Rua General Osório, outros podem digitar R no lugar de rua ou gal no lugar de general e isso poderia parecer endereços diferentes"*.
- **Feito:** SQL `auxiliar` — **50 tabelas, 253 linhas, 0 vazias** (máx. 13: `familiavinculo`; mín. 1: `cidade`, `delito`). Desenho **idêntico nas 50**: 2 colunas (`id` + valor), **PK + UNIQUE na coluna de valor** — é exatamente a trava contra a digitação livre que o dono descreveu (o termo repetido não passa); sem FK, sem índice. `id` `varchar` em 48 (código alfanumérico, ex.: `F`, `19400-000`) e `integer` em 2.
- **Consumidores:** `public.pessoas` (sexo, sangue, religião, escolaridade, situação, privilégio) e `juridico` (13 campos de endereço/contato, por nome de coluna **sem FK**; tabelas vazias). **0 código do sistema lê `auxiliar`** (grep: só o importador cita o nome).
- **Achados:**
  1. `pessoas.sexo` com **1 valor fora do domínio: `Ma`** (domínio aceita `0`/`F`/`M`) — 7 preenchidos, 6 conformes.
  2. `pessoas.privilegio` **não bate** com `auxiliar.privilegio` — domínio `0`/`P`/`U`, dados **`0`–`9`** (**18 de 19 fora**; `9` 10×): o cadastro antigo usava escala própria; hoje quem manda é `role` (113× `user`).
  3. **Preenchimento baixíssimo** em `pessoas` (113 linhas): sexo 7, situação 19, privilégio 19, sangue/religião/escolaridade **1 cada**.
  4. **~30 domínios órfãos** do cadastro antigo (`delito`, `armatipo`, `dms`, `cnhcat`…) — nenhum campo os referencia.
  5. **0 valores repetidos** dentro das 50 tabelas (a UNIQUE já impedia; bate com a varredura da 87ª).
- **Provas:** `psql` (`information_schema.columns`, `pg_constraint`, contagem por `query_to_xml`, varredura de valor repetido, comparação `pessoas` × domínio com `NOT EXISTS`), grep de código.
- **Modificados:** `docs/BANCOS_RASP_TABELAS.md` (§17 Tabela 14, §1 item 9), `docs/BANCOS_RASP_ANALISE.md` (§2.8, panorama), `docs/CHANGELOG.md` ([1.49.22]), `iniciar/session.json` (`auxiliar_2026_12_20`), `iniciar/ATRIBUICOES.md`, `txt.txt`, esta transcrição.
- **Estado:** entregue; **nada alterado no banco, sem mudança de código, testes não rodaram**. Próxima da ordem (§1): **10. `usuario`** (2 tabelas de teste) e **11. `veiculo`** (7 vazias) — com isso a ordem §1 fecha.

## 90ª parte — `usuario` + `veiculo`: ordem §1 FECHADA (2026-12-20, 18h00)

- **Autor:** OpenCode (MiMo).
- **Pedido do dono:** *"sim"* — seguir com `usuario` (item 10) e `veiculo` (item 11).
- **Feito:**
  - **`usuario` — 2 tabelas, 2 linhas:** estrutura idêntica nas duas (`id` identity PK, `lista` NOT NULL, `completo`, `prioridade`; só PK): `ALEX PROJETI_bíblia` **0 linhas**, `ALEX PROJETI_teste` **2** (teste, não copiado). **Nome por usuário** (`ALEX PROJETI_<algo>`) — o app antigo criava tabela por pessoa e por lista; mesmo formato dos logs de chat. Sequência parada em 2. Sem uso no sistema.
  - **`veiculo` — 7 tabelas vazias e sempre vazias:** `veiculo`, `revisao`, `pneus`, `bateria`, `motor`, `acidente`, `opcionais` (32 campos smallint — airbag, 4x4, GPS, teto solar…; a única sem `id`). **0 linhas hoje e 0 `INSERT INTO` no dump original** — nunca teve dado. **0 constraints em todo o schema — nem PK** (a palavra `primary` não existe no dump); ligação por convenção, sem FK. Sem uso no sistema. Se reviver: `cor` cobre `auxiliar.cores`, mas combustível/marca/modelo **não têm domínio**.
- **Achados:** (1) **ordem §1 FECHADA — 11 de 11**; (2) `veiculo` separa-se de `estacao`/`computador` por ser sempre vazio **e** sempre sem PK; (3) `usuario` é o único schema por-usuário — modelo certo hoje seria coluna `user_id`; (4) 0 dado real nos dois — nada a preservar, nada a limpar, 0 duplicidade possível.
- **Provas:** `psql` (`\d`, `pg_constraint`, `pg_index`, `pg_sequences`, contagens, estrutura), DDL dos dumps `usuario.sql.gz`/`veiculo.sql.gz` (grep `primary` = 0, `INSERT INTO` = 0 em veiculo), grep de código.
- **Modificados:** `docs/BANCOS_RASP_TABELAS.md` (§18 Tabela 15, §1 itens 10–11 + nota de fechamento), `docs/BANCOS_RASP_ANALISE.md` (§2.7, §2.8, panorama), `docs/CHANGELOG.md` ([1.49.23]), `iniciar/session.json` (`usuario_veiculo_2026_12_20`), `iniciar/ATRIBUICOES.md`, `txt.txt`, esta transcrição.
- **Estado:** entregue; **nada alterado no banco, sem mudança de código, testes não rodaram**. **Ordem §1 completa (11/11).** Próximo passo **só com ordem do dono**: `usuario`/`veiculo` candidatos a backup ou manutenção; pendência nº 22 (duplicatas) espera ele.

## 91ª parte — `usuario` + `veiculo` para backup; `veiculo` vira pendência (2026-12-20, 18h30)

- **Autor:** OpenCode (MiMo).
- **Pedido do dono:** *"essas duas tabelas pode colocar em backup, veiculos estava montando para os meus carros, vamos terminar ela depois"*.
- **Feito (mudança no banco, com ordem):**
  - **Backup:** `pg_dump -n usuario -n veiculo` → `data/legado_cartao_drakon_2026-12-19/bancos_retirados/usuario_veiculo_2026-12-20.sql.gz` (600, fora do Git). **Conferido:** 2 `CREATE SCHEMA`, 9 `CREATE TABLE`, 9 `COPY` = **2 linhas** (as de teste; as outras 8 vazias).
  - **`DROP SCHEMA usuario CASCADE` + `DROP SCHEMA veiculo CASCADE`.** **Banco: 5 schemas, 79 tabelas** (`public` 13, `auxiliar` 50, `biblia` 7, `juridico` 6, `exames` 3) — era 7/88.
- **Achado:** o `veiculo` era **do dono** — ele *estava montando o cadastro para os seus carros* (não gravou nada). Virou **pendência nº 23** (abertas 12 → 13) + bloco no TODO §9, com o que acertar antes de recriar: **PK/índices** (o original não tinha nem `primary`), **`veiculo_id` + FK** nas 6 filhas, **domínios que faltam** em `auxiliar` (combustível/marca/modelo/especietipo — só `cor` existe) e **`opcionais`** (32 colunas `smallint` → par (veiculo, opcional) ou JSON). Nada migrado: começa do zero, só com ordem dele.
- **`usuario` sem tarefa** (era teste; modelo tabela-por-pessoa → hoje seria `user_id`).
- **Provas:** `psql` (contagens pós-drop, schemas restantes), `zcat` do dump (CREATE/COPY/linhas).
- **Modificados:** `docs/BANCOS_RASP_TABELAS.md` (§18, §1 itens 10–11 + nota), `docs/BANCOS_RASP_ANALISE.md` (§2.7, §2.8, panorama), `docs/ANALISE_SISTEMA_TODO.md` (§9, 2 blocos), `docs/PENDENCIAS.md` (nº 23), `docs/CHANGELOG.md` ([1.49.24]), `iniciar/session.json` (`backup_usuario_veiculo_2026_12_20`), `iniciar/ATRIBUICOES.md`, `txt.txt`, esta transcrição.
- **Estado:** ordem §1 completa e schemas de teste/uso pessoal fora do banco. **Só com ordem do dono:** pendência **22** (duplicatas) e **23** (terminar os veículos).

## 92ª parte — Conferência: os 100 tabelas foram todas analisadas (2026-12-20, 19h00)

- **Autor:** OpenCode (MiMo).
- **Pedido do dono:** *"ja olhamos todos os bancos, voce disse que tinha 100"* — pediu conferência de cobertura.
- **Conferido (prova: `bancos.txt`/`CARTAO_DRAKON_ANTIGO.md` + registro da importação de 19/12):** 10 bancos = **100 tabelas, 421.743 linhas** (65 com dados, 35 vazias) e **100/100 analisadas** na ordem §1 — `nicky` 1 (backup 19/12), `pessoal` 22 (unificada; 21 vazias → backup 20/12), `biblia` 7 (fechado), `estacao` 1 e `computador` 1 (backup 20/12), `exames` 3 (viva), `juridico` 6, `auxiliar` 50, `usuario` 2 e `veiculo` 7 (backup 20/12).
- **Destino hoje:** **66 no banco** (`biblia` 7, `exames` 3, `juridico` 6, `auxiliar` 50), **34 em backup** (`bancos_retirados/`, dumps conferidos), **13 `public`** do sistema atual (fora dos 100). **Banco: 5 schemas, 79 tabelas.**
- **Aberto, só com ordem do dono:** pendência **22** (duplicatas) e **23** (veículos dos carros dele).
- **Modificados:** `iniciar/session.json` (`conferencia_100_tabelas_2026_12_20`), `iniciar/ATRIBUICOES.md`, esta transcrição. Sem mudança de código e **nada alterado no banco**.

## 93ª parte — Avaliação: `juridico` e `auxiliar` precisam ser refeitos? (2026-12-20, 19h30)

- **Autor:** OpenCode (MiMo).
- **Pedido do dono:** *"os bancos juridico e auxiliares não precisam ser refeitos? estão bem assim?"*.
- **Resposta — `auxiliar`: está bem, não refazer.** PK + UNIQUE na coluna de valor é exatamente a proteção dele contra digitação livre; 0 duplicatas; dicionário cresce quando usa (`cidade` 1, `logra` 7 não são defeito). Opcionais futuros (não agora): FK de verdade e destino dos ~30 órfãos. As 2 sujeiras estão em `pessoas` (`sexo` `Ma`, `privilegio` `0`–`9` fora do domínio).
- **Resposta — `juridico`: não está pronto** para o uso que ele descreveu (firmas com e-mail/telefone). 3 problemas medidos: (1) **nenhuma coluna liga as 5 tabelas à `firma`** (sem `firma_id`; era modelo de firma única); (2) **a `UNIQUE (cnpj, ie)` não protege o CNPJ** — **provado nesta sessão com tabela temporária**: `ie` é NULL na firma real e no PostgreSQL `NULL ≠ NULL`, então o mesmo CNPJ entra 2× (a única proteção do schema vale zero); (3) `observacoes.obs` é `bytea`. O resto está bom e coerente com o padrão dele (e-mail/telefone/endereço por código com domínio `auxiliar`).
- **Contexto:** nenhum código usa os 2 schemas hoje (sem urgência) e `juridico` **ainda está no banco** (não foi para backup).
- **Opções dadas:** A) deixar guardado e refazer na hora de usar; B) refazer `juridico` com modelo certo agora (`firma_id` + FK, CNPJ único de verdade, `bytea` → `text`) com dump antes. `auxiliar`: nenhuma opção necessária.
- **Modificados:** `iniciar/session.json` (`avaliacao_refazer_juridico_auxiliar_2026_12_20`), `iniciar/ATRIBUICOES.md`, esta transcrição. **Nada alterado no banco** (a prova da UNIQUE rodou em **tabela temporária**, descartada com a sessão); sem mudança de código.
- **Nota do dono (logo em seguida):** *"inscrição estadual = ie"* — confirmou a leitura: firma tem **um CNPJ** (nacional), a IE é **por estado** e pode não existir (isentas); logo a chave de negócio é o **CNPJ** e a `UNIQUE (cnpj, ie)` nunca segurou isso com `ie` NULL. Na opção B o certo é **`UNIQUE (cnpj)`** — uma linha = uma firma. Registrado em `session.json` (campo `nota_dono`).

## 94ª parte — Opção B no `juridico` + `sexo` numérico + bug do pool (2026-12-20, 18h10)

- **Autor:** OpenCode (MiMo).
- **Pedido do dono:** *"sexo Ma fi onde percebi que precisava padronizar. e deveria ser numero, onde não definido, masculino e feminino vem do auxiliar como 0,1,2. privilégio é uma escala numérica, não tem no auxiliar pr ser apenas isso, nivel 9 usuário comum, 8 usuário com senha,… 0 master.. **Opção B**"*.
- **Aplicado — `juridico` (Opção B):** dump de segurança **antes** (`bancos_retirados/juridico_2026-12-20.sql.gz`, 600, conferido com a linha da `firma`); depois (1) **`firma_id integer NOT NULL` + FK + índice** em `fone`, `contatoout`, `contatos`, `anexo`, `observacoes` — as 5 agora pertencem a uma `firma`; (2) `UNIQUE (cnpj, ie)` → **`UNIQUE (cnpj)`** (`ie` NULL fazia a antiga valer zero — provado na 93ª; `cnpj` NOT NULL → único de verdade); (3) `observacoes.obs` **`bytea` → `text`**. Verificado: 12 constraints (6 PK, 5 FK, 1 UNIQUE), `firma` intacta (1 linha). `responsavel` segue **sem FK** para `pessoas` (pendente de ordem).
- **Aplicado — `sexo` numérico:** antes medido **0 referências a `sexo` em código/testes** (grep py/html/js). `auxiliar.sexo`: `F`/`M` → **`2` Feminino / `1` Masculino**, `0` → Não definido. `pessoas.sexo` `text` → **`smallint NOT NULL DEFAULT 0`** (`M`/`MA` → 1, `F` → 2, resto → 0). Distribuição: **0 × 106, 1 × 5, 2 × 2**; o `Ma` (id 105) → 1, batendo com o id 95 (mesmo titular).
- **`privilegio` — confirmado pelo dono:** escala numérica sem domínio (9 usuário comum, 8 usuário com senha, … 0 master). `pessoas.privilegio` `0`–`9` está **correto**; **`auxiliar.privilegio` (`0`/`P`/`U`) é que está errada** — decisão pendente (apagar ou guardar).
- **Bug medido durante o DDL (vira pendência nº 24):** o `ALTER` em `pessoas` ficou **2 min esperando lock** — **2 conexões `idle in transaction`** desde **10h04 (7h27!)** e **12h33 (4h59)** segurando `AccessShareLock` (dono: `runtime.launcher all`, pid 951114; SELECTs de `auth.py` por `api_key`/`username`). **Causa raiz medida:** `storage/database.py` — **`release()` devolve a conexão pg8000 ao pool sem `rollback()`**; `query()` faz SELECT (pg8000 abre transação) e devolve; `_begin()` limpa, mas o caminho comum não. Liberado com `pg_terminate_backend` nos 2; serviço verificado (`od-core` active, `/health` respondendo 401 normal, 0 erros de DB) e **nova conexão vazia apareceu em seguida** → o **vazamento continua**. Correção proposta pronta (`rollback()` no `release()`), **falta ordem do dono** → pendência 24 (abertas 13 → 14).
- **Modificados:** `docs/BANCOS_RASP_TABELAS.md` §16 (nota 94ª) e §17 (achados 2–3 resolvidos), `docs/BANCOS_RASP_ANALISE.md` §2.6, §2.8, `docs/CHANGELOG.md` ([1.49.25]), `docs/PENDENCIAS.md` (nº 24), `iniciar/session.json` (`opcao_b_juridico_sexo_numerico_2026_12_20`), `iniciar/ATRIBUICOES.md`, `txt.txt`, esta transcrição. **Banco alterado (com ordem do dono)**; sem mudança de código (sem bump).

## 95ª parte — Retomada por checkpoint e árvore suja registrada (2026-12-20, 18h30)

- **Autor:** Antigravity (Gemini Helium High).
- **Pedido do dono:** *"leia iniciar"* (regra 3). Nenhuma mudança de código — leitura, medição e registro.
- **Estado medido:** `brief_multi_ia.py` → versão 1.48.1, **HEAD == `origin/master` == `15e7eb5`**; serviços `od-core`, `od-llm`, `od-migracao-temp`, `od-vigia-do-pi` e `od-backup-pi.timer` **`active`**; `/health` → **`ok=true`, `status=up`, 37 checks, 0 não-up**; `/home/alex/analise` **vazia** (regra 22); `txt.txt` (última linha = 94ª parte, 18h10) **sem pedido novo**.
- **Árvore suja (origem não identificada — preservada, regra 24.3):** `storage/database.py` e `tests/test_database.py` têm alteração parcial não commitada referente ao **bug nº 24** (`rollback()` em `release()` dos pools SQLite e Postgres + `TestPoolSemTransacaoVazada`). Não testada, não revertida e não commitada nesta retomada.
- **Modificados:** `iniciar/session.json` (`retomada_2026_12_20_1830`), `iniciar/ATRIBUICOES.md`, esta transcrição.
- **Estado:** pronto; aguardando ordem do dono sobre como seguir (concluir/validar o bug nº 24 na árvore, decidir `auxiliar.privilegio` e FK de `responsavel` em `juridico.firma`, ou outra pendência de `docs/PENDENCIAS.md`).

## 96ª parte — Pendência 24 fechada: pool com rollback (2026-12-22, 09h55)

- **Autor:** OpenCode (MiMo).
- **Pedido do dono:** *"uma por vez, corrija pool agora"* — ordem para a pendência **nº 24** (bug do pool medido na 94ª). **Responde à retomada da Antigravity (95ª):** a "origem não identificada" da árvore suja era **este trabalho** (mesma sessão, interrompida antes do registro) — validado, concluído e provado abaixo.
- **Causa raiz (já medida na 94ª):** `PostgresConnectionPool.release()` devolvia a conexão pg8000 ao pool **sem `rollback()`** — o pg8000 abre transação em **toda** operação (inclusive `SELECT`), então toda query deixava a conexão voltando **`idle in transaction`** e segurando `AccessShareLock`.
- **Correção (`storage/database.py`):** `release()` do pool **PG** agora faz `rollback()` antes de devolver (no-op seguro — todas as chamadas são pós-commit/pós-rollback) e **descarta** a conexão se o rollback falhar; `release()` do pool **SQLite** fecha transação aberta (`conn.in_transaction → rollback`) com o mesmo descarte defensivo.
- **Regressão:** `TestPoolSemTransacaoVazada` em `tests/test_database.py` — **5 testes** (rollback antes da fila; descarte em falha; no-op pós-commit; SELECT sem transação aberta no pool SQLite; `with db.transaction()` continua correto). Arquivo: **34 passed**.
- **Prova viva (banco real):** script com **33 consultas + 2 escritas** pelo caminho do vazamento → **0 `idle in transaction`**; `od-core` **reiniciado** (novo pid 3624815, `/health` ok, 0 erros de DB) e conferido após **3min31s: 0 `idle in transaction`** — o código antigo produzia **3 conexões vazias em ~5 s** (também medido). `od-vigia-do-pi` e timers **não usam o pool** (grep). Conexões vazias antigas morreram com o restart.
- **Suíte:** **6371 passed, 17 skipped, 0 falhas** (4min27, tudo exceto `test_api`); `test_api` = 253 passed + **2 falhas PRÉ-EXISTENTES desde 20/12** (não relacionadas): `site/releases.html` (parado no 15/12) e `README` sem as seções `1.49.x` do CHANGELOG — **relatadas ao dono, decisão pendente**.
- **Modificados:** `storage/database.py` (`release` dos 2 pools), `tests/test_database.py` (5 testes + `_FakePgConn` com `rollback`), `docs/CHANGELOG.md` ([1.49.26] — bump, mudança de código), `docs/PENDENCIAS.md` (nº 24 **fechada**; abertas 14 → 13), `iniciar/session.json` (`correcao_pool_rollback_2026_12_22`), `iniciar/ATRIBUICOES.md`, `txt.txt`, esta transcrição. **Banco não alterado** (só leituras de conferência).

## 97ª parte — Queda de energia investigada; restore, vigia, docs e versão concluídos (2026-12-22, 11h00)

- **Autor:** OpenCode (MiMo).
- **Pedido do dono:** *"acabou a energia elétrica ontem, o rasp esta direto na rede, deve ter reiniciado, verifique se isso foi registrado e como reagio. Quanto aos erros corrija todos, pode pegar os serviçoes parciais das outras IAs e concluir, deixe o sistema 100%"*.
- **Queda de energia (medida):** o **servidor não reiniciou** (uptime 11 dias desde 10/12); o que reiniciou foi o **Raspberry Pi em 21/12 06:17** (journal do Pi: boot limpo, `eth0` subindo normal, **0 erros de filesystem** no boot anterior). O vigia registrou `estado=alerta falhas=3` às 06:32 e o aviso saiu **`telegram=falhou ntfy=ok`** — o ntfy é local (`192.168.0.205`) e o Telegram depende da internet, que caiu junto com a energia: **o sistema reagiu exatamente como projetado**. Backups diários (`od-backup-pi`) OK em 21/12 e 22/12; o Pi voltou sozinho, sem dano registrado. **Como reagir da próxima vez:** nada a corrigir no fluxo (vigia → alerta → ntfy local já cobre a janela de queda); o que faltava era visibilidade do log — corrigido abaixo.
- **Vigia do Pi — log preso no buffer (corrigido):** a mensagem `Pi voltou apos…` de 06:58 nunca chegou ao journal: `self.log` usava `print` **sem `flush=True`** enquanto os prints do loop tinham flush — o processo mantém o buffer. Corrigido em `tools/monitor/vigia_do_pi.py` (`_log_flush` como `log` padrão); `od-vigia-do-pi` reiniciado (`active`).
- **`od-pg-restore` em `failed` (corrigido):** desde a importação dos bancos do cartão (19/12) o dump tem **5 schemas**, mas `tools/testar_restauracao_pg.py` descartava o schema no `COPY` (`split(".")[-1]`) e consultava `from "sexo"` sem qualificar — as **66 tabelas legadas** falhavam e um restore bom era reprovado (*"não existe no restaurado"* — era o ERROR de 06/12 em toda rodada). Correções: chave `schema.tabela` no parsing (inclui `exames."Hemograma"`), consultas qualificadas na fidelidade e no drift, `comparar()` em **todos** os schemas (antes só `public`). **Prova:** `RESTORE OK · 79 tabelas · FIDELIDADE OK: 405535 linhas em 79 tabelas` (exit 0) e o serviço rodou limpo (`INFO restore do Postgres OK`, sem ERROR).
- **Docs de versão sincronizados (os 2 vermelhos do `test_api` fechados):** a série **1.49.0 → 1.49.26** entrou no CHANGELOG em 20/12 sem passar pelos "irmãos". Agora: **27 seções `1.49.x` copiadas para `docs/README_VERSAO.md`** (conjuntos iguais); **`site/releases.html`** ganhou a **Era 10 · "O Cartão Drakon importado"** com as **28 entradas** (as 27 + a `1.49.27` desta entrega — todo release da fonte precisa estar listado) e contagens **85 → 113**; `site/index.html` e `site/historico.html` anunciando **113 Lançamentos**.
- **Bump `1.49.27` — trabalho parcial das outras IAs concluído:** o CHANGELOG estava em `1.49.26` e o `.env` em `1.48.1` (`test_docs_de_versao` falhava em `max(secoes) == OD_VERSION`); o **app mudou sem rebuild** (commit `f67c109` tocou `app/lib/screens/conteudo_screen.dart` após o build de 15/12). Aplicado: `OD_VERSION=1.49.27` (`.env` + fallback em `core/capabilities.py`), `app/pubspec.yaml` `1.49.27+2094`, `_APP_VERSION_CODE = 2094`, badge do hero e card do APK em `v1.49.27`, **APK recompilado** (`build_apk.sh` com `JAVA_HOME=/home/alex/jdk` — o ambiente não tinha Java no PATH) e republicado em `site/` (`aapt` confere `1.49.27+2094` nos dois).
- **Suíte completa: 6628 passed, 17 skipped, 0 falhas** (sem `test_api`: 6373 passed em 5min14 — eram 6371 + 2 regressões novas; `test_api`: **255 passed, 0 falhas** em 17,59s — os 2 vermelhos de 20/12 fechados).
- **Modificados:** `tools/testar_restauracao_pg.py`, `tests/test_restauracao_pg.py` (2 regressões + contrato), `tools/monitor/vigia_do_pi.py`, `site/releases.html`, `site/index.html`, `site/historico.html`, `docs/README_VERSAO.md` (27 seções + nota), `docs/CHANGELOG.md` ([1.49.27] — bump), `.env`, `core/capabilities.py`, `app/pubspec.yaml`, `integrations/api/server.py`, `site/*.apk` (gitignored, republicados), `iniciar/session.json` (`queda_energia_restore_vigia_docs_2026_12_22`), `iniciar/ATRIBUICOES.md`, `txt.txt`, esta transcrição. **Banco não alterado.**
- **Estado:** serviços verdes (0 unidades `failed`: `od-pg-restore` limpo, vigia `active`, `od-core` `active`), site e docs coerentes, APK publicado, suíte total verde.

## 98ª parte — Pendência 23 fechada: schema `veiculo` com o modelo certo (2026-12-22, 11h40)

- **Autor:** OpenCode (MiMo).
- **Pedido do dono:** *"prossiga"* — ordem para a fila listada na 97ª (nº 22 duplicatas, nº 23 carros, `auxiliar.privilegio`, FK `responsavel`); executada a **nº 23** (a que ele mesmo adiou: *"vamos terminar ela depois"*).
- **Medido antes (§18 do TABELAS):** o schema `veiculo` do cartão antigo tinha **7 tabelas sempre vazias** (0 `INSERT` no dump original) e **0 constraints** — nem PK (no dump não existe a palavra `primary`); as colunas `veiculo integer` nas filhas apontavam para `veiculo.id` **por convenção, sem FK**. Dump de backup intacto (`bancos_retirados/usuario_veiculo_2026-12-20.sql.gz`).
- **Recriado com o modelo pedido (PK, FK, domínios) — 19 statements:**
  - **11 tabelas** — as 7 originais (`veiculo`, `revisao`, `pneus`, `bateria`, `motor`, `acidente`, `opcionais`) + **4 domínios novos** (`combustivel`, `marca`, `modelo` com FK `marca`, `especietipo`) — o `auxiliar` só tem `cores`/`cidade` para veículos;
  - **11 PKs** (`id` identity; `opcionais` com PK no próprio `veiculo`, como manda o modelo);
  - **14 FKs**: 6 filhas/cadastro → `veiculo.veiculo(id)` **ON DELETE CASCADE**; `acidente.condutor` → `public.pessoas(id)`; `cor` → `auxiliar.cores(id)` e `municipio` → `auxiliar.cidade(id)` — os dois **varchar** no domínio (o legado tinha `integer`, corrigido); `marca`/`modelo`/`combustivel`/`especietipo` → domínios novos;
  - **31 CHECKs** `IN (0,1)` nas flags de `opcionais` com **DEFAULT 0** — defeito achado pela própria prova viva (sem default, todo insert exigia as 31 flags) e corrigido na hora;
  - `UNIQUE (placa)`; `bateria.marca`/`pneus.marca` `integer` → **`text`** (marca do item — Pirelli/Bosch — não é marca de veículo); índices nas FKs de maior uso.
- **Prova viva (banco real):** insert com cor/cidade válidas ✓; `opcionais` parcial com defaults ✓; **4 violações corretas** — FK `condutor` inexistente, CHECK `airbag=7`, `UNIQUE` de placa duplicada, FK `cor` inexistente ✓; JOIN das 6 tabelas com domínios ✓; `DELETE` **ON DELETE CASCADE** zerando tudo ✓. **Estado final: 0 linhas nas 11 tabelas** — pronto para o dono cadastrar os carros dele. Banco: **6 schemas, 90 tabelas** (era 5/79).
- **Bump `1.49.28`:** `OD_VERSION` (`.env` + fallback), pubspec `1.49.28+2095`, `_APP_VERSION_CODE=2095`, badge e card do `site/index.html`, `releases.html` Era 10 → **29 entradas**, contagens **113 → 114** nos 3 arquivos, APK recompilado.
- **Testes:** `test_version_policy` + 2 docs do `test_api` = **11 passed**; suíte completa ao final da entrega.
- **Modificados:** `docs/CHANGELOG.md` ([1.49.28]), `docs/README_VERSAO.md`, `docs/PENDENCIAS.md` (nº 23 **fechada**; abertas 13 → 12), `docs/BANCOS_RASP_TABELAS.md` §18, `.env`, `core/capabilities.py`, `app/pubspec.yaml`, `integrations/api/server.py`, `site/releases.html`, `site/index.html`, `site/historico.html`, `iniciar/session.json` (`schema_veiculo_modelo_certo_2026_12_22`), `iniciar/ATRIBUICOES.md`, `txt.txt`, esta transcrição. **Banco alterado (com ordem do dono)** — schema novo, nada preexistente tocado.
- **Estado:** pendência 23 fechada; restam da fila da 97ª: nº 22 (duplicatas, adiado pelo dono), `auxiliar.privilegio` (binário: apagar/guardar) e FK `responsavel` (`firma` tem 1 linha com `responsavel` NULL — criaria sem violação, é só detalhe).

## 99ª parte — Pendência 22 fechada: duplicatas com causa raiz provada, 59 linhas removidas e `pessoas` fundida (2026-12-22, 15h10)

- **Autor:** OpenCode (MiMo).
- **Pedido do dono:** *"1. investigue sim … c> mesmo do 1. 2. pode executar. 3. fusão"* — as três ordens sobre a pendência **nº 22** (dados repetidos).
- **Causa raiz (com prova):** o servidor grava **1× por requisição** — caminhos lidos (`process`, `process_stream` linear, grafo `OD_ORCHESTRATOR_GRAPH=1`), `_memorizar` nunca lança, retry de nó = **0 em 60 dias**. O mesmo texto chega em **requisições independentes**: journal de 08/12 08:34:49 com **3 trace_ids** em ~1,5s para o mesmo turno (`llm` 1611ms → `cache` 21ms → `semantic_cache`), cada uma gravando. Clientes reenviam por construção: **chat web cai de WS → REST com a mensagem já enviada** (o próprio código: *"o REST repetiria a mensagem"* — evitado só no `human_loop_pending`); **app** reenvia na URI WS alternativa e em `on OdNetworkError → pickBestUrl()`. Servidor sem idempotência. Achado de medição: `ts` é `real` (float4) → **~128s de granularidade** (contagem de 59 válida; muda a leitura).
- **Correção (a guarda):** `memory/history.py::add_interaction` idempotente em **`DEDUP_JANELA_S`=300s + `DEDUP_MARGEM_S`=64** (janela cobre o timeout de 240s do streaming; margem cobre o arredondamento do float4), check + insert **serializados pelo lock** (fecha a corrida de reenvios concorrentes), reenvio descartado com log `Interaction skipped (duplicate)`, falha na checa vira "não é duplicado" — auditoria nunca bloqueia a gravação. **3 testes novos** (`test_memory_db.py`): reenvio descartado, janela expirada grava de novo, isolamento por usuário/perfil.
- **Limpeza (ordem "2. pode executar"):** dump antes `backups/conversation_messages_antes_dedupe_20261222.sql` (382 INSERTs, fora do git) → **59 excedentes removidos** (1ª cópia de cada grupo; 5 grupos com `llm_used` divergente — explicação do dono: *"pode ser por causa das múltiplas entidades"*). **382 → 323 linhas, excedentes = 0.**
- **Fusão (ordem "3. fusão"):** dump antes `backups/pessoas_antes_fusao_20261222.sql` (113 linhas) → **sobreviventes 1 (`alex`) e 2 (`teste`)** — as linhas `conta`, com username/senha/api_key que o auth usa; doadores `pessoal` 105/107 só doaram **campos vazios** (alex: `sexo`, `situacao`, `privilegio`, `bot`, `alteradoem`; teste: + `nascimento`, `cpf` — 0 = não informado em 106/113 linhas; `email`/`nome`/credenciais do doador eram placeholder). **105/107 excluídas**; `veiculo.acidente.condutor` repontado (tabela vazia, no-op), `juridico.firma.responsavel` = NULL. **113 → 111 linhas**, 0 órfãos, FK `convalidated=true`, credenciais intactas.
- **Prova viva da guarda (banco real, após restart do od-core):** `add_interaction` 1ª chamada = **2**, reenvio = **0**, 2 linhas no banco, log `Interaction skipped (duplicate)` emitido; linhas da prova removidas (total 323).
- **Bump `1.49.29`:** `.env` + fallback `capabilities`, pubspec `1.49.29+2096`, `_APP_VERSION_CODE=2096`, badge/card do `site/index.html`, `releases.html` Era 10 → **30 entradas** (ordem crescente corrigida — a suíte pegou a entrada antes da 1.49.28), contagens **114 → 115** (e o "85" velho do cabeçalho), `historico.html`, APK recompilado e publicado (aapt confere `1.49.29+2096`).
- **Testes:** 3 novos + `test_version_policy` + `test_api::TestAPISite` 14 passed; **suíte completa: 6631 passed, 17 skipped, 0 falhas**.
- **Registros:** `docs/CHANGELOG.md` ([1.49.29]), `docs/README_VERSAO.md`, `docs/PENDENCIAS.md` (nº 22 **fechada**; abertas 12 → 11), `iniciar/session.json` (`pendencia_22_duplicatas_causa_limpeza_fusao_2026_12_22`), `ATRIBUICOES.md`, `txt.txt`. **Banco alterado (com ordem do dono)** — dumps de backup antes de cada operação.
- **Estado:** causa fechada com guarda idempotente (od-core reiniciado, pid 3936761); histórico 382 → 323 (0 excedentes); 2 pares de `pessoas` fundidos (113 → 111).

## 100ª parte — `privilegio` virou domínio 0–9, coluna legada removida e FK `responsavel` criada (2026-12-22, 16h05)

- **Autor:** OpenCode (MiMo).
- **Pedido do dono:** *"crie uma nova tabela. analisando os dois o que voce consegue fazer"* — opções escolhidas: **"Domínio de privilégios 0–9"** + *"apagar `pessoas.privilegio` e usar `auxiliar.privilegio` no lugar + criar o FK"*.
- **Medido antes (só leitura):** `auxiliar.privilegio` legada (`0`/`P`/`U`, 3 linhas) com **zero referências** (0 em `.py`/`.dart`, 0 UI, 0 FK); `pessoas.privilegio` (`text`, 10 valores de 111) também **nunca lida por código**; escala real = a do dono (94ª): **0 master … 8 usuário com senha, 9 usuário comum**; `juridico.firma` 1 linha `responsavel` NULL, tipos `integer` batem com `pessoas.id`, modelo de FK = `acidente_condutor_fkey`.
- **Executado (dump antes: `backups/antes_norm_privilegio_firma_20261222.sql`, 115 INSERTs, fora do git):**
  1. **Nova tabela:** `auxiliar.privilegio` **recriada como domínio canônico 0–9** (shape dos irmãos: `id varchar PK`, `privilegio varchar NOT NULL UNIQUE`) com 10 linhas — **0 Master, 9 Usuário comum, 8 Usuário com senha**, 1–7 `Nível N` (rótulos não definidos por ele, sem inventar significado);
  2. **`ALTER TABLE public.pessoas DROP COLUMN privilegio`** — vocabulário só no domínio (fonte única); auth usa `role`; **10 valores preservados no dump** (basta recriar a coluna como FK se ele quiser valor por pessoa no futuro);
  3. **FK `firma_responsavel_fkey`:** `juridico.firma.responsavel → public.pessoas(id)` (mesmo modelo da `acidente_condutor_fkey`).
- **Prova viva:** domínio 10 linhas ✓; coluna fora (28 colunas, 111 linhas intactas) ✓; `convalidated=true` ✓; **FK bloqueou id inexistente (`23503`)** ✓; firma 1 linha `NULL` ✓; **90 tabelas** inalterado; `od-core` active após o ALTER, `/health` 401 normal, 0 erros; **0 `SELECT *` em `pessoas`** (grep).
- **Bump `1.49.30`:** `.env` + fallback, pubspec `1.49.30+2097`, `_APP_VERSION_CODE=2097`, badge/card do `index`, `releases.html` Era 10 → **31 entradas**, contagens **115 → 116**, `historico.html`, APK recompilado (aapt confere) e publicado.
- **Testes:** `test_version_policy` + `TestAPISite` 23 passed; **suíte completa: 6631 passed, 17 skipped, 0 falhas**.
- **Registros:** `docs/CHANGELOG.md` ([1.49.30]), `docs/README_VERSAO.md`, `docs/BANCOS_RASP_TABELAS.md` (decisão de 20/12 resolvida), `iniciar/session.json` (`norm_privilegio_dominio_0a9_fk_responsavel_2026_12_22`), `ATRIBUICOES.md`, `txt.txt`. **Banco alterado (com ordem do dono)** — dump antes; decisões **`auxiliar.privilegio`** e **FK `responsavel`** resolvidas.
- **Estado:** domínio 0–9 único, coluna legada fora de `pessoas`, FK `responsavel` no ar; PENDENCIAS abertas: 11.

## 101ª parte — PWA offline no ar e queda do servidor testada em campo; nº 1 fechada (2026-12-22, 17h00)

- **Autor:** OpenCode (MiMo).
- **Pedido do dono:** *"a numero 1, segundo nó não seria o rasp que instalamos, o que falta para fechar?"* → *"faça. ok pwa, habilitar via tailscale mkcert, faça o teste de queda, pode rodar o teste"*.
- **(A) Teste de queda (1ª prova em campo):** `od-core` **parado 16:12:29** → vigia do Pi `falhas=1` (16:12:52) → `falhas=2` (16:13:52) → **`alerta enviado: 3 falhas seguidas` 16:14:58** (`telegram=ok ntfy=ok` — mensagem no Telegram do dono) → **religado 16:15:59** → **aviso de volta na hora**. **Queda total 3min30s**; jornada `ok → falhas → alerta → volta` provada em produção (logs `journalctl -u od-vigia` via ssh no Pi).
- **(B) HTTPS:** o **Tailscale Funnel já estava ligado** (`https://nicky-server.tail1b1f51.ts.net/` → `127.0.0.1:8000`, certificado público, 200). **`mkcert` não foi usado de propósito** — exigiria instalar a CA em cada aparelho; o Funnel dá HTTPS em qualquer lugar sem instalar nada.
- **(C) PWA criado (medido: 0 manifest, 0 service worker):** `site/manifest.json` (standalone, cores canônicas, 3 ícones), `site/icon-192.png`/`icon-512.png` gerados do `logo.png` (Pillow, fundo azul, safe zone do maskable), `site/sw.js` (cache `od-pwa-v1` com o shell; navegação network-first com refúgio no cache; asset cache-first; só `GET` mesma origem — API/auth nunca cacheia; escopo `/site/`), registro no `site/od-nav.js` **só em contexto seguro** (`isSecureContext`), `manifest` + `theme-color` + `apple-touch-icon` no `index.html`.
- **(D) Prova viva (Chromium headless via CDP na página real pelo Funnel):** `isSecureContext=true`, SW registrado no escopo `…/site/` com estado **`activated`**, cache **`od-pwa-v1`** com o shell, manifest **200 `application/json`**. **Prova de offline:** rede **emulada como morta** + recarga → **página servida do cache** (título, menu, CSS `200`, fundo `#0A0A0A`).
- **(E) A própria suíte achou 2 defeitos meus (corrigidos na hora):** o registro no `od-nav.js` derrubou o teste que roda o arquivo num VM do Node **sem `navigator`** (`typeof` passou a guardar); a guarda *"IP da LAN fora de JS público"* pegou o `192.168.0.205` do **meu comentário** em `od-nav.js` e `sw.js` (comentários reescritos sem o IP).
- **(F) Reparo de edição:** ao marcar o item no TODO §Continuidade, uma edição apagou por engano o título histórico do ntfy (`**08/12 — CANAL LOCAL ENTREGUE…**`) — restaurado; diff final do arquivo **só aditivo (+18)**.
- **Bump `1.49.31`:** `.env` + fallback, pubspec `1.49.31+2098`, `_APP_VERSION_CODE=2098`, badge/card do `index`, `releases.html` Era 10 → **32 entradas**, contagens **116 → 117**, APK recompilado (aapt confere) e publicado.
- **Testes:** `tests/test_pwa.py` **7 novos** + 52 de site re-verdes + **suíte completa: 6638 passed, 17 skipped, 0 falhas**.
- **Registros:** `docs/CHANGELOG.md` ([1.49.31]), `docs/README_VERSAO.md`, `docs/PENDENCIAS.md` (**nº 1 FECHADA**, abertas 11 → 10), `docs/ANALISE_SISTEMA_TODO.md`, `iniciar/session.json` (`pwa_offline_e_teste_de_queda_2026_12_22`), `ATRIBUICOES.md`, `txt.txt`. **Teste destrutivo controlado (ordem do dono):** `od-core` parado 3min30s e religado — serviço ativo ao final.
- **Estado:** nº 1 fechada — segundo nó provado em campo + PWA instalável/offline. Continuam abertos (fora do escopo): chave SSH no Pi (espera chave do dono) e rádio LoRa (`COMPRAS.md` #4).
