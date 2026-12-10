# OMEGA DRAKON — PLANO DE CONTINUIDADE (RESISTIR AO COLAPSO)

> **Status:** Documento de Planejamento — v1
> **Data:** 2026-11-12
> **Origem:** `txt.txt` do dono (12/11): *"vários países pediram kits de 72
> horas... devemos nos preparar... faça o OD utilizar o máximo da internet
> enquanto ela está disponível e prepare-o para quando tudo colapsar... o que
> precisa ser feito? o que precisa ser comprado? o que precisa ser criado ou
> produzido?"*
> **Assinatura:** `OD // CORE`
> **Regra deste documento:** todo número aqui foi **medido** na máquina em
> 12/11 às 10h30 — nada de estimativa apresentada como certeza. Preços são
> faixas de mercado para orientar a compra, não cotações.

---

## 1. Princípio: soberania local com degradação declarada

O OD não precisa "sobreviver à internet acabar" — ele precisa **continuar
útil** quando a internet, a energia ou os dois falharem. Isso exige três coisas:

1. **O que dá para baixar, baixa AGORA.** Conteúdo, modelos, mapas e pacotes
   são bens perecíveis: só existem enquanto há rede.
2. **O que depende de nuvem precisa de substituto local**, e o substituto tem
   que ser **honesto**: se não sabe, diz que não sabe — nunca inventa (foi
   assim que o 3B local virou "criatura mitológica grega").
3. **A prontidão tem que ser medida, não sentida.** `readiness_report` (ação
   nova em 12/11) devolve o estado real: hoje **6/9**.

> **Pergunte no chat:** *"como está a prontidão?"* — a resposta vem do sistema,
> não do modelo.

---

## 2. Inventário medido (12/11/2026)

| Item | Estado real | Depende de internet? |
|---|---|---|
| Hardware | i5-6500, **7,7 GB RAM** (4,4 GB disponíveis), disco **232 GB — 76 GB livres (62,7% usado)** | não |
| Energia | **Nenhum UPS/bateria visível ao SO** (`/sys/class/power_supply` vazio) | — |
| Conhecimento offline | Kiwix com **2 ZIMs = 15,0 GB** (`wikipedia_en_all_mini`, `wikipedia_pt_all_mini_2026-05`) | não |
| IA | local `qwen2.5-coder-3b` (llama.cpp :8081) + Gemini/Groq na nuvem | **parcial** |
| Voz | `whisper ggml-base` local (STT) | não |
| Serviços | **11 containers**: Kiwix, Stirling PDF, FileBrowser, Calibre-Web, FlatNotes, Vaultwarden, Homebox, IT-Tools, CyberChef, AzuraCast, Home Assistant | não |
| Dados | Postgres 16 local; `data/` 517 MB (checkpoints 7,5 MB, memória, rádio) | não |
| Backup | pasta `backups/` com histórico de APK + `auto/` (último arquivo há **7 h**) — **tudo na mesma máquina** | não |
| Comunicação | Telegram (API na nuvem), chat web/API **só na LAN**, Tailscale com **0 nós online além deste** | **sim** |
| Malha privada | Tailscale: 5 nós cadastrados, todos offline (327, 164, 28, 3 dias) | coordenação na nuvem |
| Rádio | `ffplay` + `pactl` local, stream do AzuraCast local | não |
| Casa | Home Assistant local (switches, luzes, clima) | não |
| Nuvem | 3 chaves de IA no `.env` (Gemini, Groq, OpenAI) — só o Gemini com cota livre | **sim** |

**Leitura:** o núcleo de dados já é local (bom). O que **quebra** no colapso é
**energia** (sem UPS), **comunicação** (Telegram é o único canal e vive na
nuvem) e **acervo** (15 GB é uma fração do que dá para ter).

---

## 3. O que fazer AGORA, enquanto a internet existe (0–7 dias)

### 3.1 Baixar acervo offline (cabe nos 76 GB livres)

Ordem de valor para sobrevivência — biblioteca Kiwix (`.zim`), da
[download.kiwix.org/zim](https://download.kiwix.org/zim/):

| Acervo | Por que primeiro | Tamanho aprox. |
|---|---|---|
| `wikipedia_pt_all_nopic` (completa, sem imagens) | 1 M+ artigos em PT, base de tudo | ~25 GB |
| `wikimed` / `wikipedia_pt_medicine` (WikiMed) | primeiros socorros, doenças, medicamentos | 1–3 GB |
| `wikihow_pt` / `wikihow_en` | reparo, plantio, construção, receitas | 1–5 GB |
| `ifixit` / `based.cooking` / `appropedia` | conserto de eletrônicos, comida, tecnologia apropriada | 1–4 GB |
| `gutenberg_pt` / `gutenberg_en` | literatura e manuais clássicos | 5–60 GB (escolher) |
| Mapas: `Organic Maps` (região Sul/BR) ou PMTiles do estado | navegar sem GPS online | 1–8 GB |
| Manuais do próprio OD (docs/, `knowledge/`) | operar o sistema sem assistência | < 1 GB |

**Meta mínima:** 40 GB de acervo baixado e **verificado** (abrir no Kiwix).
Hoje: 15 GB. **Faltam ~25 GB.**

### 3.2 Modelos locais melhores (hoje o local é 3B — o mais fraco da cadeia)

- ~~Testar `Qwen2.5-7B-Instruct` q4_K_M (~4,4 GB)~~ **MEDIDO 12/11**: 5/6 × 3/6
  em qualidade, mas p50 60,15 s × 16,26 s (3,7× mais lento) e só 2,3 GB de RAM
  disponíveis durante o teste. **Não promovido** — manter o 3B até haver mais
  RAM (ou um quant menor com `-c 4096`). Números em `docs/IAS_DISPONIVEIS.md` §5.
- `whisper small` (~500 MB) para transcrição melhor sem rede.
- Guardar os `.gguf` **e** o binário do llama.cpp no mesmo diretório de acervo.

### 3.3 Pacotes e imagens (reinstalar sem internet)

**FEITO em 12/11** — espelho em `/home/alex/dados/od-mirror` (HD USB, fora do
repo), **3,3 GB** no total, com `README.md` de restauração e `MANIFEST.txt`
com `sha256` verificado:

- `pip/`: **47 wheels** de `requirements.txt` (cp312 manylinux x86_64),
  **71 MB**. Resolução offline testada com `pip install --no-index
  --find-links … --dry-run` (47 pacotes resolvidos, nenhuma rede).
- `docker/`: **12 imagens** em `docker save` — os 11 containers em uso +
  `postgres:16-alpine`, **3,2 GB** (camadas compartilhadas; a soma nominal é
  maior). Todos os tar têm `manifest.json` e checksum conferido.
- `requirements.txt` + `tools-compose.yaml` copiados junto: se o repo se
  perder, a restauração continua possível.
- `apt` segue fora de escopo (espelho completo é caro); prioridade é o que o
  OD usa em Python/Docker.

Restaurar: `python3.12 -m venv .venv && .venv/bin/pip install --no-index
--find-links …/pip -r requirements.txt`; `for f in …/docker/*.tar; do docker
load -i "$f"; done`. Detalhes no README do espelho.

### 3.4 Credenciais e dados que só existem aqui

- Exportar o cofre do Vaultwarden (JSON criptografado) para **mídia offline**
  (pendrive/SSD guardado fora da máquina).
- Snapshot do Postgres + `data/` **fora da máquina** (hoje o backup é local).
- Imprimir (papel!) a folha de contatos e o runbook da §6 — colapso não pede
  senha, mas pede bateria.

---

## 4. O que comprar (em ordem de risco, não de preço)

> Faixas aproximadas em BRL (11/2026) só para dimensionar a decisão.
>
> **08/12/2026 — a lista canônica de compras passou a ser `docs/COMPRAS.md`**
> (regra 31: compra não é pendência). As fases abaixo continuam como plano de
> origem e dimensionamento de preço; o estado de agora (aberto/condicionado/
> suspenso) vive naquela página.

### Fase 1 — o que dói primeiro (essencial, ~R$ 2.000–3.500)

| Item | Por que | Faixa |
|---|---|---|
| **Nobreak 1200–1500 VA com USB** (senoidal) | apagão hoje desliga o servidor no meio da escrita; com USB o OD faz shutdown gracioso e volta sozinho | R$ 700–1.200 |
| **1 SSD externo 1 TB** | primeira cópia **fora** da máquina (hoje não existe) | R$ 400–700 |
| **Roteador 4G/5G + chip de dados** | internet alternativa quando o cabo/ISP cair | R$ 400–900 (+ plano) |
| **Pendrive/SSD criptografado pequeno** | cofre de senhas + documentos fora da casa | R$ 80–200 |

> **08/12/2026 — o nobreak sai desta lista (decisão do dono).** O dono já tem
> um **Intelbras Attiv 1500 VA Bivolt** (750 W, 8 tomadas) em uso, com
> servidor, roteador e AP ligados nele, e fechou o item como **concluído**: não
> se compra outro nobreak. O Attiv não tem USB/serial, então o que falta não é
> mais hardware de backup — é **saber que a rede caiu**. Esse item é outro e
> está abaixo, como compra futura.

### Fase 2 — comunicação que não depende de nuvem (~R$ 600–1.500)

| Item | Por que | Faixa |
|---|---|---|
| **2 rádios LoRa Meshtastic** (com antena) | mensagem de texto por rádio, **sem operadora e sem internet**, 2–15 km conforme terreno | R$ 250–450 cada |
| **Nobreak pequeno para o roteador** | manter a malha viva mesmo com a casa sem luz | R$ 200–400 |

> Alternativa de software antes de comprar: segundo nó (notebook/PC) na LAN
> com `ntfy`/Matrix local + PWA offline. **Custo zero** e resolve casa↔quintal.

### Fase 3 — energia e acervo maiores (R$ 4.000–10.000)

| Item | Por que |
|---|---|
| **Painel solar 400–600 W + controlador MPPT + bateria LiFePO4 100 Ah** | dias de autonomia para o servidor + roteador (consumo medido: ~60–100 W) |
| **HD externo 4 TB** (ou 2×2 TB) | acervo completo (Wikipédia PT com imagens, mapas, Gutenberg) |
| **Segundo SSD de backup rotativo** | ciclo 3-2-1 sem sobrescrever a única cópia |

### Compra futura — medidores de energia (08/12/2026) — canônico em `docs/COMPRAS.md` #2

Aberto como **compra futura, não agora**: como o Attiv não comunica, o OD só
sabe da queda por um sensor numa tomada **fora do nobreak**.

| Opção | O que entrega | Faixa |
|---|---|---|
| **Sensor de tomada Wi-Fi/Zigbee** (ESP32, Shelly Plus, Sonoff) | queda e retorno da rede da casa, por MQTT local — avisa e serve de gatilho para desligar o servidor | R$ 40–150 |
| **Shelly EM / medidor com alicate** | corrente e consumo por circuito, além da queda | R$ 250–350 |

**Antes de comprar:** o dono informou que **pode já ter as peças na oficina**.
O cadastro por foto (APK → Homebox) vai dizer o que existe; a compra é só do
que faltar. Até o inventário fechar, **nada a comprar**.

### Compra futura — adaptador Bluetooth 4.0+/5.x (08/12/2026) — canônico em `docs/COMPRAS.md` #1

O dongle em uso (`0a12:0001` clone, **HCI 2.0**, `bcdDevice=3164`) **não pareia
com o celular**: o `pair` falha em ~1 s com `AuthenticationFailed` sem pedir PIN
e o kernel registra `hci0: hardware error 0x2d` (teste de 08/12, celular do dono).
Um adaptador 4.0+/5.x real (Realtek RTL8761BU ou similar) resolve pareamento e
áudio. **Antes de comprar:** conferir o chip — muitos `0a12:0001` se anunciam
como 4.0 e respondem 2.0 no `hciconfig`. Detalhes em
`docs/ARCHITECTURE_v2.md` §4.4.

### HD Backups — a terceira HD, identificada ao vivo (10/12/2026)

O dono a tem e usa como mídia de backup; **fica fora da máquina** (na mesa
dele, conectada sob demanda) — por isso some das listas de discos quando ele
está sem ela. Não é a HD `Arquivos` nem a HD `Midia` (as duas Seagate
Expansion 1 TB sempre plugadas).

| Campo | Valor medido em 10/12/2026 |
|---|---|
| Dispositivo | `sdd` — Seagate Expansion HDD, 931,5 GB, USB (porta frontal preta, mais lenta) |
| Partição | `sdd1` — **NTFS**, rótulo **`Backups`**, UUID `E80425C804259B18` |
| Montagem | **manual** (não está no `fstab`): `sudo mount -t ntfs3 -o uid=alex,gid=alex,umask=022 /dev/sdd1 /home/alex/HD_Backups` |
| Espaço | 932 G totais — **454 G usados / 479 G livres** |
| Conteúdo | `Projeti PM/` (documentos da Polícia Militar) e `Servidor/` (backups do servidor, APKs, `arquivo_analise_*`) |

**Inventário completo (pedido do dono em 10/12):** listagem de **68.136
arquivos / 452,08 GB** gerada com o equivalente do `Listar.bat` da própria HD
(`dir E:\ /s /b`). Duas cópias: **`Servico.txt` na raiz da HD** (viaja com o
disco, como o `.bat` fazia) e **`data/inventarios/HD_Backups_2026-12-10.txt`**
no servidor (10 MB, fora do Git por estar em `data/`) com ficha do dispositivo,
resumo por pasta e listagem completa (caminho | tamanho | data). Resumo:
`Projeti PM/` **301,70 GB** (25.507 arquivos) + `Servidor/` **150,38 GB**
(42.627). Exclui `$RECYCLE.BIN` e `System Volume Information`.

**Uso em10/12:** os3 zips da limpeza da `analise/` foram para cá
(`Projeti PM/documentos_PM_…` + `Servidor/marcas_…` e `Servidor/sobras_…`),
com `unzip -t` OK nos três. **Pendência:** se quiser montagem automática,
entra no `fstab` com `nofail` (recomendado para quem conecta/desconecta).

### Não comprar ainda

- Servidor reserva / mini PC extra: o gargalo hoje **não é CPU**, é energia e
  comunicação. Um segundo servidor sem UPS só multiplica o problema.
- Antena/radioamador (HF/VHF) sem licença e sem operador: LoRa resolve o caso
  de uso do dono com muito menos custo e nenhuma burocracia.

---

## 5. O que criar/produzir em software (ordem sugerida)

| # | Entrega | Estado | Ganho |
|---|---|---|---|
| 1 | **`readiness_report`** — prontidão medida no chat | ✅ **FEITO 12/11** | transforma "estamos preparados?" em número |
| 2 | **Modo colapso declarado** — ao perder a internet (ou por ordem), o OD troca a cadeia para o local, avisa no chat/UI e para de tentar nuvem | a fazer | fim da espera de 429/timeout e do silêncio |
| 3 | **Fila de download de acervo** (resumable, progresso por SSE, dedup — padrão NOMAD) | a fazer | baixar os 25 GB sem perder progresso |
| 4 | **Mapas offline integrados** (PMTiles + página no site/app) | a fazer | navegar sem rede |
| 5 | **RAG de campo** — manuais (PDF/DjVu) em `knowledge/` com citação de página | a fazer | "como tratar queimadura?" respondido da fonte |
| 6 | **Backup verificado + offsite** (restauração testada; cópia em SSD/pendrive) | a fazer | colapso deixa de significar perda |
| 7 | **Espelho de pacotes** (pip/Docker) no host | a fazer | reinstalar o OD sem internet |
| 8 | **Ponte LoRa ↔ OD** (Meshtastic → MQTT local → action de mensagem) | a fazer (depende da Fase 2) | comunicação sem operadora |
| 9 | **Kit 72 h no app** — checklist com validade, água, comida, remédios, documentos | a fazer | o "kit de 72 horas" com inventário e alerta de vencimento |
| 10 | **Monitor de UPS** (`upsc` → `/health` + shutdown gracioso) | a fazer (depende da Fase 1) | apagão não corrompe mais nada |

> **08/12/2026:** o nobreak em uso (**Attiv 1500 VA**) não tem USB, então `upsc`
> **não é caminho** — o monitor passa a ser por **sensor de queda** (compra
> futura, §4) somado ao vigia local `core/energia.py`. Ver
> `docs/ANALISE_SISTEMA_TODO.md`, §Continuidade (item fechado em 08/12).

---

## 6. Runbook — "modo colapso" (o que fazer, em ordem)

**Primeiros 10 minutos**

1. Confirmar o escopo: só internet caiu, só energia caiu, ou os dois?
2. Internet fora: o OD já responde pelo local (`qwen2.5`); conferir
   `readiness_report` para saber o que ficou mudo.
3. Energia fora: desligar containers não essenciais (Stirling, CyberChef,
   Calibre, Azuracast) para esticar a bateria; manter OD + roteador.
4. Avisar a rede: mensagem no canal alternativo (LoRa ou nó LAN).

**Primeira hora**

5. Backup imediato do Postgres + `data/` para o SSD (antes de qualquer
   tentativa de conserto).
6. Se a energia voltou instável, religar só o essencial e monitorar.

**24 horas**

7. Consultar o acervo offline (Kiwix) em vez de tentar internet.
8. Registrar no `iniciar/` o que funcionou e o que faltou — vira backlog.

**72 horas**

9. Racionar energia por prioridade: OD core → roteador → restante.
10. Revisar a prontidão: cada item que reprovou é uma compra ou uma tarefa.

---

## 7. Decisões que dependem do dono

1. **Energia:** **resolvida em 08/12** — o dono tem o Attiv 1500 VA em uso e
   fechou a compra de nobreak. Falta escolher a **compra futura de medidores**
   (sensor de tomada × Shelly EM), depois do inventário da oficina.
2. **Comunicação:** LoRa (rádio, sem operadora) **ou** 4G/5G (depende de
   operadora, mas alcança longe)? Sugestão: os dois, LoRa primeiro pelo custo.
3. **Acervo:** quais ZIMs entram nos 40 GB (Wikipédia PT completa + WikiMed +
   WikiHow + mapas é o mínimo defensável).
4. **Offsite:** onde guardar a cópia fora da máquina (casa de familiar, cofre,
   trabalho) — o local importa mais que a mídia.
5. **Modo colapso automático:** o OD deve trocar sozinho para local após N
   falhas de nuvem, ou só quando o dono mandar?

---

## 8. Resumo em uma frase

Já somos **locais em dados e serviços** (6/9 na prontidão); faltam **energia
com UPS**, **um canal de comunicação que não passe pela nuvem** e **25 GB de
acervo** — e, enquanto a internet existe, o relógio corre a favor de baixar,
não de decidir.

**Sem bump:** app segue **1.44.0/2080** (ação nova de servidor; nada de app).
