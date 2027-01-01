# Planejamento de construção — Estação meteorológica (sensores ESP)

> **Pasta:** `conhecimento/planos/` — **planejamento mora aqui**; `docs/` é só
> documentação do sistema (ordem do dono, 01/01/2027).
> **Status:** planejamento (01/01/2027) — nada de hardware comprado ou montado.
> **Autor do plano:** Freebuff (Buffy). **Ordem do dono:** *"verifique o que é
> necessário para criar os medidores da estação meteorológica. O que ja tenho
> deve estar no homebox e que falta inclua na lista de compras. crie uma
> documentação de planejamento de construção da estação. se conseguir criar
> mapas mentais e guias de montagem fica muito melhor"*.
> **Documentação do sistema (tabela, coletor, página):**
> `docs/ESTACAO_METEOROLOGICA.md`.

## 1. Resumo

A estação do OmegaDrakon já funciona **com os dados da internet** que o Home
Assistant recebe (`weather.forecast_casa`), gravados na tabela
`public.estacao_leituras` (PostgreSQL do sistema) e mostrados em `/estacao`.
Este plano descreve o que falta para os **sensores físicos (ESP)** — a parte
"medidores" — usando primeiro o que o dono **já tem** no Homebox e pondo o
resto na **lista de compras** (`/compras`, categoria
`estáção meteorológica`, itens **#8 a #16**).

**Escolha do plano:** o **NodeMCU ESP8266** (que já está no Homebox) é o
cérebro; o **DHT22** (que já está no Homebox, no módulo ESP-01S) e um
**BME280** (falta) dão a Fase 1 (temperatura, umidade, pressão). Vento, chuva
e luz ficam para a Fase 2. O abrigo/escudo solar é **impresso em 3D** na
Bambu Lab A1 (Homebox) com PETG branco (falta).

## 2. O que já existe no sistema (medido em 01/01/2027)

| Peça | Onde | Estado |
|---|---|---|
| Tabela `public.estacao_leituras` | PostgreSQL do sistema | criada; campos: `ts`, `sensor`, `origem` (internet/esp), `temperatura_c`, `umidade_pct`, `vento_kmh`, `chuva_mm`, `pressao_hpa`, `codigo_tempo`, `condicao`, `fonte` |
| Coletor `tools/estacao_coletar.py` | systemd user `od-estacao-coletar.timer` | ativo, a cada 10 min, só grava quando muda |
| Página `/estacao` + API `/api/estacao/dados` | painel | entregues (4 gráficos SVG) |
| Porta de entrada ESP `registrar_leitura_esp(db, sensor, ...)` | `tools/estacao_coletar.py` | pronta e testada (origem `esp`, dedupe por mudança) |
| Broker MQTT | `127.0.0.1:1883` (+ tailnet) | rodando; existe `integrations/mqtt/` |
| Home Assistant | `:8123` | rodando; **não tem** sensor físico de tempo (só `weather.*` da internet) |

## 3. O que o dono JÁ TEM (Homebox, lido em 01/01/2027 — 29 itens)

| Item no Homebox | Quantidade | Local | Uso na estação |
|---|---|---|---|
| NodeMCU ESP8266 | 1 | — | **Cérebro** da estação: WiFi + USB + GPIOs de sobra |
| ESP-01S com DHT22 | 1 | Nicky — Servidor | Sensor de **temperatura e umidade** (DHT22); reserva / segundo nó |
| Placa microcontroladora | 1 | — | Reserva para testes de bancada |
| Raspberry Pi 3 Model B | 1 | — | Opcional: gateway local se o WiFi não chegar |
| Impressora 3D Bambu Lab A1 Combo | 1 | Office | Imprimir o **abrigo/escudo solar** e suportes |
| Bateria LiFePO4 Felicity 12 V 100 Ah | 1 | Energia — Fase 1 | Alimentação solar (Fase 2, junto com o painel #6) |
| Controlador de carga PWM 30 A 12/24 V | 1 | Energia — Fase 1 | Carrega a bateria a partir do painel solar |
| Nobreak Intelbras Attiv 1500 VA | 1 | Energia — Fase 1 | Protege o servidor (referência de energia) |
| Motor DC com caixa de redução | 1 | — | Possível base de anemômetro DIY (não decidido) |
| Espuma expansiva (3), fita de alumínio, selante PU 40, lixa | 1–3 | — | Vedação/tapamento do abrigo e passagem de cabos |
| Ponto de acesso Wi-Fi (AP) e roteador | 1 cada | Rede | Rede para o ESP |

**Conferência medida:** os nomes acima casam com a lista (`_casa_nome`); os 9
itens novos da categoria `estação meteorológica` **não** existem no Homebox.

## 4. O que FALTA comprar (na lista `/compras`, categoria `estação meteorológica`)

| Id | Item | Fase | Função | Estimativa* |
|---|---|---|---|---|
| #8 | Sensor de pressão BME280 (I2C, 3,3 V) | 1 | Pressão (hPa); também temperatura/umidade | R$ 25–50 |
| #9 | Kit jumpers Dupont, protoboard e resistores 10k | 1 | Ligação ao NodeMCU; pull-up do DHT22 | R$ 30–50 |
| #10 | Filamento PETG branco 1,75 mm | 1 | Imprimir o abrigo/escudo solar (Bambu A1) | R$ 120–180/kg |
| #11 | Caixa à prova d'água IP65 com prensa-cabo | 1 | Proteger placa e fonte; entrada de cabos | R$ 50–100 |
| #12 | Fonte USB 5 V 2 A com cabo | 1 | Alimentar o NodeMCU | R$ 20–40 |
| #13 | Sensor DHT22 avulso (ou SHT31) | 1 (opcional) | Evita desmontar o ESP-01S; SHT31 é mais preciso | R$ 20–50 |
| #14 | Anemômetro e catavento (3,3–5 V) | 2 | Velocidade e direção do vento | R$ 150–400 |
| #15 | Pluviômetro basculante (3,3–5 V) | 2 | Chuva em mm (0,2 mm por basculada) | R$ 80–200 |
| #16 | Sensor de luz BH1750 (I2C) | 2 (opcional) | Luminosidade em lux; UV depois | R$ 20–40 |

\* Estimativas para orientar a compra — **confirmar o preço** na hora de
comprar. Compra é decisão do dono (regra 7/31).

**Orçamento estimado:** Fase 1 = **R$ 245–420** (com o DHT22 avulso opcional:
até R$ 470); Fase 2 = **R$ 250–640**. Total das duas fases: **R$ 495–1.060**.

**Campos da tabela × sensores:** a tabela já tem `temperatura_c`,
`umidade_pct`, `vento_kmh`, `chuva_mm`, `pressao_hpa`. **Direção do vento** e
**luz/UV** não têm coluna — ficam para uma expansão futura do schema (só com
ordem do dono; nada de mexer na tabela agora).

## 5. Mapa mental (árvore)

```text
ESTAÇÃO METEOROLÓGICA OD
├── SISTEMA (já existe)
│   ├── Tabela public.estacao_leituras (PostgreSQL)
│   ├── Coletor HA a cada 10 min, só grava quando muda
│   ├── Página /estacao + API /api/estacao/dados
│   └── Porta ESP: registrar_leitura_esp(sensor, origem='esp')
├── JÁ TEM (Homebox)
│   ├── NodeMCU ESP8266 (cérebro)
│   ├── ESP-01S + DHT22 (temperatura e umidade)
│   ├── Raspberry Pi 3 (gateway opcional)
│   ├── Impressora 3D Bambu Lab A1 (abrigo)
│   ├── Bateria LiFePO4 + controlador PWM (energia solar)
│   └── Materiais de oficina (espuma, fita, selante, lixa)
├── FALTA COMPRAR (lista /compras, categoria "estação meteorológica")
│   ├── Fase 1 (mínima)
│   │   ├── #8  BME280 (pressão)
│   │   ├── #9  jumpers + protoboard + resistores 10k
│   │   ├── #10 PETG branco (abrigo)
│   │   ├── #11 caixa IP65 + prensa-cabo
│   │   ├── #12 fonte USB 5 V 2 A
│   │   └── #13 DHT22 avulso (opcional)
│   └── Fase 2 (completa)
│       ├── #14 anemômetro + catavento
│       ├── #15 pluviômetro basculante
│       └── #16 BH1750 (luz)
├── MONTAGEM
│   ├── A) Preparação e ferramentas
│   ├── B) Impressão 3D do abrigo (PETG branco)
│   ├── C) Eletrônica (BME280, DHT22, vento, chuva)
│   ├── D) Firmware no NodeMCU (leitura a cada 60 s)
│   ├── E) Teste na bancada
│   ├── F) Instalação externa (mastro, orientação, vedação)
│   └── G) Integração no OD + conferir em /estacao
└── DADOS
    ├── MQTT local (broker em :1883) ou HTTP para o od-core
    ├── registrar_leitura_esp grava no banco (só quando muda)
    └── /estacao mostra os gráficos
```

## 6. Mapa mental (Mermaid — renderiza no GitHub/VS Code)

```mermaid
mindmap
  root((Estação meteorológica OD))
    Sistema pronto
      Tabela estacao_leituras
      Coletor HA 10 min
      Pagina /estacao
      registrar_leitura_esp
    Ja tenho Homebox
      NodeMCU ESP8266
      ESP-01S com DHT22
      Raspberry Pi 3
      Bambu Lab A1
      Bateria LiFePO4
      Controlador PWM
    Falta comprar
      Fase 1
        BME280 pressao
        Jumpers e resistores
        PETG branco
        Caixa IP65
        Fonte USB 5V
        DHT22 avulso opcional
      Fase 2
        Anemometro e catavento
        Pluviometro
        BH1750 luz
    Montagem
      Preparacao
      Abrigo 3D
      Eletronica
      Firmware
      Teste de bancada
      Instalacao externa
      Integracao no OD
    Dados
      MQTT ou HTTP
      Banco PostgreSQL
      Pagina /estacao
```

## 7. Arquitetura e fluxo dos dados

```mermaid
flowchart LR
    T["DHT22\n(temp/umid)"] --> N["NodeMCU ESP8266"]
    B["BME280\n(pressao)"] --> N
    W["Anemometro +\ncatavento (Fase 2)"] --> N
    R["Pluviometro\n(Fase 2)"] --> N
    L["BH1750\n(luz, opcional)"] --> N
    N -- "WiFi: MQTT 1883\nou HTTP" --> G["od-core\n(bridge / rota)"]
    G --> F["registrar_leitura_esp()"]
    F --> D[("public.estacao_leituras\nPostgreSQL")]
    HA["Home Assistant\nweather.* (internet)"] --> C["od-estacao-coletar\n(10 min, so mudancas)"]
    C --> D
    D --> P["/estacao\n(graficos SVG)"]
```

```text
[BME280]──I2C──┐
[DHT22]──────┐ │
[Anemômetro]─┤ ├──> NodeMCU ESP8266 ──WiFi──> MQTT/HTTP ──> registrar_leitura_esp
[Pluviômetro]┤ │        (leitura 60 s, grava só quando muda)
[Catavento]──┘ │
               └── abrigo 3D + caixa IP65 + fonte 5 V
```

**Transporte recomendado (a decidir na hora do firmware):**
- **MQTT local** — o broker já roda (`127.0.0.1:1883`) e existe
  `integrations/mqtt/bridge.py`; o ESP publica um JSON e a ponte chama
  `registrar_leitura_esp`. O Home Assistant também pode assinar o mesmo tópico.
- **HTTP** — o ESP faz `POST` para uma rota do `od-core` (a criar, com chave do
  dispositivo).
- **ESPHome** — o HA passa a ler o sensor como entidade; o coletor lê do HA.
  Mais simples, mas depende do HA ficar no ar e cria mais uma cópia.

## 8. Esquema de pinos do NodeMCU (proposta)

| Sensor | Sinal | Pino NodeMCU | Observação |
|---|---|---|---|
| BME280 | SDA | D2 (GPIO4) | I2C a 3,3 V |
| BME280 | SCL | D1 (GPIO5) | I2C a 3,3 V |
| DHT22 | DATA | D4 (GPIO2) | resistor 10 k de pull-up para 3,3 V; VCC 3,3 V |
| Pluviômetro (Fase 2) | pulso | D6 (GPIO12) | `INPUT_PULLUP`, conta basculadas (0,2 mm cada) |
| Anemômetro (Fase 2) | pulso | D7 (GPIO13) | `INPUT_PULLUP`, conta rotações por minuto → km/h |
| Catavento (Fase 2) | analógico | A0 | tensão 0–3,3 V (divisor no módulo); calibrar por direção |
| BH1750 (opcional) | SDA/SCL | D2/D1 | mesmo barramento I2C do BME280 (endereços diferentes) |

**Alimentação:** fonte USB 5 V 2 A no NodeMCU (via USB) — o NodeMCU tem
regulador 3,3 V para os sensores. Não ligar os sensores direto na bateria
12 V (queimar).

## 9. Guia de montagem (passo a passo)

### A. Preparação
- [ ] Comprar os itens da Fase 1 que faltam (#8–#12; #13 é opcional).
- [ ] Separar do Homebox: NodeMCU ESP8266, ESP-01S com DHT22 (ou o DHT22
      avulso), impressora Bambu Lab A1 e os materiais de vedação.
- [ ] Ferramentas: ferro de solda (ou jumpers sem solda), multímetro, chave
      de fenda pequena, alicate de corte, parafusos M3/M4.
- [ ] Bancada seca e organizada; não montar com o USB ligado.

### B. Abrigo/escudo solar (impressão 3D na Bambu Lab A1)
- [ ] Fatiar em **PETG branco** (aguenta sol e chuva; branco reflete):
      0,2 mm de altura de camada, 4 paredes, 20–25 % de preenchimento,
      sem suporte onde der.
- [ ] Imprimir **10–12 placas de escudo solar** (discos/quadradas com aba),
      com espaçadores de ~10 mm e furo central para o parafuso M4.
- [ ] Imprimir o **suporte do mastro** e a **tampa/base** do abrigo.
- [ ] Montar a pilha do escudo (placas + espaçadores + parafuso) com o
      sensor de temperatura no centro, ventilado e sem luz direta.
- [ ] Selar as bordas com selante PU 40 (Homebox); deixar curar.

### C. Eletrônica (bancada, sem ligar)
- [ ] BME280 por I2C: VIN → 3V3, GND → GND, SDA → D2, SCL → D1.
- [ ] DHT22: VCC → 3V3, GND → GND, DATA → D4 **com resistor 10 k** entre
      DATA e 3V3.
- [ ] Se usar o ESP-01S+DHT22: aproveitar o DHT22 como sensor avulso (ou
      mantê-lo como segundo nó) — não ligar dois sensores de temperatura no
      mesmo ponto (um deles vai esquentar).
- [ ] Fase 2: pluviômetro → D6 + GND; anemômetro → D7 + GND; catavento → A0 +
      GND (e 3V3, conforme o módulo).
- [ ] Fazer uma revisão de curto com o multímetro antes de ligar o USB.

### D. Firmware no NodeMCU
- [ ] Arduino IDE ou PlatformIO com placa **NodeMCU 1.0 (ESP-12E)**.
- [ ] Bibliotecas: `DHT sensor library` (Adafruit), `Adafruit BME280`,
      `PubSubClient` (MQTT) ou `ESP8266HTTPClient` (HTTP).
- [ ] Ler os sensores a cada **60 s**; enviar ao sistema a cada **10 min** ou
      quando a leitura mudar (mesma regra do coletor: só grava mudança).
- [ ] Formato do envio (JSON):
      `{"sensor":"estacao-01","temperatura_c":24.5,"umidade_pct":55.0,"pressao_hpa":1012.5}`
      (vento e chuva entram na Fase 2).
- [ ] Credenciais de WiFi e senha do MQTT no firmware: escrever num
      `config/secrets.h` local **não rastreado no git** (nunca commitar).
- [ ] Medir em série o consumo: o NodeMCU em WiFi gasta ~70–80 mA em pico;
      a fonte de 2 A sobra.

### E. Teste na bancada (antes de ir para a rua)
- [ ] Abrir o monitor serial (115200) e conferir as leituras.
- [ ] Comparar temperatura com um termômetro conhecido (diferença aceitável
      ±1 °C no DHT22; BME280 ±1 °C).
- [ ] Clicar/derramar um pouco de água no pluviômetro e contar os pulsos
      (1 basculada = 0,2 mm) — Fase 2.
- [ ] Girar o anemômetro com a mão e ver o valor em km/h — Fase 2.
- [ ] Publicar uma leitura de teste e conferir que chegou em
      `estacao_leituras` e que a leitura repetida **não** duplicou.

### F. Instalação externa
- [ ] Abrigo de temperatura/umidade a **1,5–2 m** do chão, em grama/terra,
      **longe de paredes, telhado, ar-condicionado e piso quente** — o sensor
      antigo lia 18–49 °C por causa da posição (ver TODO).
- [ ] Vento (Fase 2): mastro de **~3 m acima do telhado**, o ponto mais alto
      e livre; catavento alinhado ao **norte**.
- [ ] Chuva (Fase 2): pluviômetro aberto, sem árvore/telhado por cima, nível.
- [ ] Caixa IP65 com o NodeMCU presa na sombra (nunca no sol direto), com
      prensa-cabo para o USB e os fios dos sensores.
- [ ] Vedação: passar os cabos pelos prensa-cabos, deixar respiro/algodão
      na entrada para não entrar inseto; prender tudo com abraçadeira.
- [ ] Aterramento/raios: pastilha simples no mastro; não é obrigatório na
      Fase 1, mas evita perda por descarga próxima.

### G. Integração no OmegaDrakon
- [ ] Escolher o transporte (MQTT local recomendado; ou HTTP).
- [ ] MQTT: o ESP publica em `od/estacao/estacao-01` e a ponte
      (`integrations/mqtt/bridge.py`) chama
      `registrar_leitura_esp(db, "estacao-01", ...)`.
- [ ] Conferir no banco (leitura real, nunca inventada):
      `psql "$OD_DB_URL" -c "select * from estacao_leituras where origem='esp' order by id desc limit 5"`
- [ ] Abrir `/estacao` (menu do painel, card do tempo) e ver o ponto no
      gráfico; a leitura só entra quando muda.
- [ ] Registrar em `iniciar/` (autoria, arquivos, provas) e no Telegram.

### H. Manutenção
- [ ] Limpar o pluviômetro a cada 1–2 meses (folhas, areia).
- [ ] Conferir o DHT22 (poeira/umidade) e a vedação da caixa a cada 3 meses.
- [ ] Recalibrar o BME280 se a pressão comparada com a internet divergir
      muito (altitude influencia: ~1 hPa a cada 8 m).
- [ ] Trocar o cabo USB/fonte se o WiFi cair com frequência.

## 10. Fases (ordem sugerida)

| Fase | O que entrega | Precisa comprar | Já tem |
|---|---|---|---|
| **0 (pronto)** | Dados da internet no banco e em `/estacao` | — | — |
| **1 — mínima** | Temperatura, umidade e pressão reais no banco | #8–#12 (+#13 opcional) ~R$ 245–420 | NodeMCU, DHT22, Bambu A1, materiais |
| **2 — completa** | Vento (velocidade e direção), chuva e luz | #14–#16 ~R$ 250–640 | bateria + PWM (se solar) |
| **3 — solar** | Estação na energia solar | #5, #6 (já na lista) | bateria LiFePO4, controlador PWM |

## 11. Riscos e limites

- **DHT22 é lento e de precisão média** (±2 °C, ±5 % UR); SHT31 é melhor. Para
  começar serve; o BME280 cobre a temperatura/umidade do abrigo.
- **Calor do próprio NodeMCU** pode subir a leitura de temperatura: deixar o
  sensor afastado da placa (cabo) e o abrigo ventilado.
- **Openings**: a tabela não tem coluna para direção do vento nem luz/UV;
  isso fica para expansão futura do schema (com ordem do dono).
- **Payload**: o NodeMCU tem pouca memória; firmware simples, sem TLS no
  início (MQTT local na rede interna).
- **Chuva/vento**: comprar sensores de **3,3–5 V**; os de 12 V precisam de
  conversor e interface.
- **Nada de comprar sem o dono** (regra 7/31): este plano e a lista apenas
  registram o que falta.

## 12. Decisões pendentes do dono

1. Aprovar o orçamento e comprar a Fase 1 (#8–#12) ou a Fase 2 inteira.
2. Confirmar se o DHT22 do ESP-01S será **aproveitado** (desmontar o módulo)
   ou se compra o DHT22/SHT31 avulso (#13).
3. Escolher o transporte dos dados: **MQTT local** (recomendado), HTTP ou
   ESPHome.
4. Decidir se a estação será a **tomada** (Fase 1) ou **solar** (Fase 3, com
   os itens #5 e #6 já na lista).
5. Definir o local de instalação (mastro no telhado × quintal) e a altura.
