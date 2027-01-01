# Planejamento — Sistema offgrid de energia para o servidor

> **Pasta:** `conhecimento/planos/` — aqui se discute o projeto e se decide se
> será feito ou não; é conversa paralela ao desenvolvimento do OD e serve para
> o futuro (definição do dono, 01/01/2027).
> **Status:** planejamento (Fase Nicky, registrado em 21/11/2026) — **nada
> comprado** dos itens desta fase; o que o dono já tem está no Homebox.
> **Consolidação:** 01/01/2027, Freebuff (Buffy), a partir do Homebox (lido ao
> vivo), da lista `/compras` (ids 4–7) e do histórico (TODO §Inventário / notas
> da Fase Nicky). Nenhuma peça nova, nenhum preço novo.

## 1. Resumo

A **Fase Nicky** é o plano de tirar o servidor (Nicky) e a rede da tomada, com
um **sistema offgrid de energia**: bateria LiFePO4 + controlador solar +
painel + inversor, com o nobreak atual como escudo de transição. O objetivo
final é a **casa em 24 V** (parte futura, sem data). Hoje este plano vive
espalhado em três lugares — fichas do Homebox (com as regras de ouro nas
notas), itens da lista `/compras` e o histórico. Este documento junta tudo.

**Antes estava só em:** Homebox (notas), `/compras` ids 4–7 e
`docs/ANALISE_SISTEMA_TODO.md` §Inventário (nº 3, fechado como compra em
24/12/2026). **Não havia documento de planejamento** — este é o primeiro.

## 2. O que o dono JÁ TEM (Homebox, lido em 01/01/2027)

| Item no Homebox | Quantidade | Local | Papel no plano | Preço |
|---|---|---|---|---|
| Bateria LiFePO4 Felicity Solar FLA12100 (12,8 V / 100 Ah / 1,28 kWh) | 1 | Energia — Fase 1 | **Bateria principal**; comprada 24/11/2026 (NF 57180), com cabos de potência, cabo RS485 e manual | R$ 1.699 |
| Controlador de carga PWM 30 A 12/24 V | 1 | Energia — Fase 1 | Carrega a bateria; **temporário** (PWM desperdiça 25–30 % do sol) | R$ 44 |
| Nobreak Intelbras Attiv 1500 VA Bivolt (750 W, 8 tomadas) | 1 | Energia — Fase 1 | **Escudo** de ~15 min entre a bateria e a Nicky; sem porta de dados (não monitora); 3 tomadas em uso: servidor, roteador, AP | — |
| Servidor Dell OptiPlex 3040 (Nicky), roteador da casa e ponto de acesso Wi-Fi | 1 cada | Nicky — Servidor / Rede | Cargas no nobreak: a rede sobrevive à queda | — |

Detalhes medidos nas notas do Homebox:

- **Bateria:** 1250 W / 100 A, 6.000 ciclos, garantia 5 anos, caixa
  357×263×261 mm, 13 kg. Comunicação **RS485/CAN**, sem Wi-Fi embutido.
  **Regra 1:** **nunca ligar em série** (o BMS trava e perde a garantia); só
  paralelo (2× = 12 V, 2,56 kWh). Para a casa em **24 V** é preciso bateria
  que já nasce 24 V (ex.: ALFX 24 V 100 Ah).
- **Controlador PWM:** genérico (azul), nunca usado. **Regra 2:** vem de
  fábrica para chumbo (14,7 V) — mudar para **B03/LiFePO4** ou USER com carga
  **14,4 V**, flutuação **13,6 V** e corte **11,2 V** antes de usar, senão
  estufa a bateria. **Regra 3:** ligar **sempre bateria primeiro** e painel
  depois; o **inversor vai direto na bateria**, nunca na saída de lâmpada.
  Troca por **MPPT (~R$ 220)** só quando for o painel grande da casa.
- **Nobreak:** fabricado 26/11/2025; 2 baterias 12 V 7 Ah; etiqueta diz ~15
  min (autonomia real **não medida**); o datasheet desaconselha fontes com PFC
  ativo. Serve como buffer, **não** como telemetria.
- **Telemetria real da Fase Nicky:** o **BMS RS485/CAN da Felicity** — precisa
  de adaptador USB-RS485. O monitor de UPS (`_upsc_status`, pronto em 28/11)
  só lê nobreak com USB, que o Attiv não tem.

## 3. O que FALTA comprar (lista `/compras`, categoria `energia`)

| Id | Item | Previsão planejada em 21/11 | Função |
|---|---|---|---|
| #4 | Cabos 16 mm, fusível e terminais | **dez/26** | Ligação bateria ↔ controlador ↔ inversor, com proteção |
| #5 | Inversor 12 V → 127 V 600 W | **jan/27** | Tomada 127 V a partir da bateria de 12 V |
| #6 | Painel solar 100 W DIY | **fev/27** | Geração que carrega a bateria pelo PWM |
| #7 | Materiais da casa 24 V | sem data | Parte futura: a casa em 24 V |

> **As datas foram planejadas em 21/11/2026 — confirmar com o dono na hora de
> comprar.** Compra é decisão do dono (regras 7/31). Quando a peça chegar:
> `homebox_criar` no local **Energia** (tags `energia`/`solar`), atualizar a
> linha em `/compras` com data/modelo/valor (marcar comprado) e fechar. Nada de
> pré-cadastrar peça que ainda não existe.

## 4. Mapa mental

```text
Sistema offgrid de energia (servidor / Fase Nicky)
├── Já tem (Homebox)
│   ├── Bateria LiFePO4 Felicity FLA12100 — 12,8 V, 100 Ah, 1,28 kWh (R$ 1.699)
│   ├── Controlador PWM 30 A 12/24 V — temporário (R$ 44)
│   ├── Nobreak Attiv 1500 VA — escudo de ~15 min (sem dados)
│   └── Cargas no nobreak: servidor, roteador, AP
├── Falta (lista /compras)
│   ├── #4 Cabos 16 mm, fusível e terminais — dez/26*
│   ├── #5 Inversor 12 V → 127 V 600 W — jan/27*
│   ├── #6 Painel solar 100 W DIY — fev/27*
│   └── #7 Materiais da casa 24 V — sem data*
├── Regras de ouro (notas do Homebox)
│   ├── Bateria: NUNCA em série; só paralelo; 24 V = bateria 24 V
│   ├── PWM: configurar LiFePO4/B03 ou USER (14,4 / 13,6 / 11,2 V)
│   └── Ligação: bateria primeiro, painel depois; inversor direto na bateria
├── Telemetria (futuro)
│   └── BMS RS485/CAN da Felicity + adaptador USB-RS485
└── Casa em 24 V (futuro, sem data)
    ├── Bateria que nasça 24 V (ex.: ALFX 24 V 100 Ah)
    └── MPPT (~R$ 220) quando for o painel grande
* planejado em 21/11/2026 — confirmar com o dono
```

```mermaid
mindmap
  root((Energia offgrid — servidor))
    Já tem
      Bateria Felicity FLA12100 12,8 V 100 Ah
      PWM 30 A 12/24 V (temporário)
      Nobreak Attiv 1500 VA
      Servidor + roteador + AP no nobreak
    Falta (/compras)
      Cabos 16 mm, fusível, terminais (dez/26)
      Inversor 12 V→127 V 600 W (jan/27)
      Painel solar 100 W DIY (fev/27)
      Casa 24 V (sem data)
    Regras
      Bateria nunca em série
      PWM em LiFePO4 (14,4 / 13,6 / 11,2 V)
      Bateria primeiro, painel depois
      Inversor direto na bateria
    Futuro
      Telemetria BMS RS485/CAN
      Casa em 24 V + MPPT
```

## 5. Fluxo de energia (desenho do plano)

```text
  Painel 100 W DIY (#6)
          │  DC (2 fios)
          ▼
  Controlador PWM 30 A ──► Bateria LiFePO4 FLA12100 (12,8 V 100 Ah)
  (configurado LiFePO4)              │
                                     ├──► Inversor 12 V→127 V 600 W (#5)
                                     │           │ 127 V
                                     │           ▼
                                     │     Nobreak Attiv 1500 VA
                                     │           ├── Servidor (Nicky)
                                     │           ├── Roteador
                                     │           └── AP Wi-Fi
                                     └── cabos 16 mm + fusível + terminais (#4)
```

- O **inversor** vai **direto na bateria** (regra 3), com fusível.
- O nobreak continua como escudo: o que está nele não cai na troca de fonte.
- A **casa em 24 V** (#7) é outro desenho (bateria 24 V + MPPT) — não usa a
  bateria de 12 V em série (regra 1).

## 6. Fases

| Fase | O que entrega | Estado |
|---|---|---|
| **0 — inventário** | Homebox com o que já existe (bateria, PWM, nobreak, cargas) | feito (21/11, atualizado 04/12 e 24/12) |
| **1 — banco de energia** | Bateria + cabos/fusível + inversor + painel 100 W DIY | planejado — itens #4, #5, #6 na lista (datas de 21/11 a confirmar) |
| **2 — telemetria** | BMS RS485/CAN da Felicity (adaptador USB-RS485) | ideia; sem compra registrada |
| **3 — casa 24 V** | Bateria 24 V + MPPT + painel grande | ideia; item #7 na lista, sem data |

## 7. Riscos e limites

- **PWM é temporário:** desperdiça 25–30 % do sol (painel de 100 W entrega
  ~70 W). Trocar por MPPT (~R$ 220) só quando for o painel grande da casa.
- **PWM mal configurado estufa a bateria LiFePO4** (regra 2) — conferir
  B03/LiFePO4 ou USER (14,4 / 13,6 / 11,2 V) antes de usar.
- **Nunca ligar baterias em série** (regra 1): BMS trava e perde a garantia.
- **Sem telemetria:** o nobreak Attiv não tem USB/serial; o BMS RS485/CAN da
  Felicity ainda não tem adaptador. O vigia de queda atual (`core/energia.py`)
  deduz a queda por inferência (sumiço dos aparelhos da LAN).
- **Autonomia real do nobreak não medida**; etiqueta diz ~15 min.
- **Datas de 21/11 não confirmadas** pelo dono.
- **Compra é decisão do dono** (regras 7/31): o plano só registra e justifica.

## 8. Decisões pendentes do dono

1. Confirmar as datas de compra de #4 (dez/26), #5 (jan/27) e #6 (fev/27) —
   as datas são de 21/11/2026.
2. Definir se o sistema fica em **12 V** (com a bateria atual) ou já migra
   para **24 V** (exige bateria nova 24 V, ex. ALFX 24 V 100 Ah).
3. Comprar o **painel 100 W DIY** (#6) — montagem própria ou painel pronto?
4. Decidir quando entra o **MPPT** (~R$ 220) e a **telemetria** do BMS
   (adaptador USB-RS485).
5. Definir o escopo e o prazo da **casa em 24 V** (#7).

## 9. Fontes

- Homebox (lido ao vivo em 01/01/2027): fichas `Bateria LiFePO4 Felicity Solar
  FLA12100`, `Controlador de carga PWM 30 A 12/24 V`, `Nobreak Intelbras Attiv
  1500 VA Bivolt`, `Ponto de acesso Wi-Fi (AP)`, `Roteador da casa` — as notas
  trazem as regras de ouro e os dados de compra.
- Lista `/compras` (tabela `public.lista_compras`, PostgreSQL do sistema):
  ids 4–7, categoria `energia`.
- `docs/ANALISE_SISTEMA_TODO.md` §Inventário (21/11; nº 3 fechado como compra
  em 24/12) e §Continuidade (monitor de UPS/BMS).
- `backups/COMPRAS_2027-01-01.md` (lista canônica anterior, linhas 6–9).
- Registros: `iniciar/2026-11-21` (não existe transcrição própria; o plano está
  citado em `iniciar/2026-12-24_conversa_omegadrakon.md` §2–§3).
