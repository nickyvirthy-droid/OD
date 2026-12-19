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
