# conhecimento/planos — planejamento do OmegaDrakon

> **Regra do dono (01/01/2027):** *"planos é onde discutimos um projeto e
> decidimos se será feito ou não. é uma conversa paralela fora do
> desenvolvimento de OD que vai auxiliá-lo no futuro"* e *"tire os documentos
> de docs e coloque em planos dentro de conhecimento. docs é apenas para
> documentação do sistema"*.

- **`conhecimento/planos/`** é onde se **discute um projeto** (construção,
  estudo, fases futuras, listas de materiais, guias de montagem) e se
  **decide se será feito ou não**. É conversa **paralela ao desenvolvimento do
  OD** — o que sai daqui ajuda o OD no futuro, mas não é fila de código nem
  backlog.
- **`docs/`** guarda **só documentação do sistema** (arquitetura, API, tabelas,
  versão, operação).
- **`/compras`** (lista no banco, página `/compras`) guarda o que é **compra**;
  `conhecimento/` guarda o **conhecimento** e o planejamento.

## Planos registrados

| Plano | Documento | Status |
|---|---|---|
| Estação meteorológica (sensores ESP) | `ESTACAO_METEOROLOGICA_CONSTRUCAO.md` | planejamento em 01/01/2027; faltas na lista `/compras` ids 8–16 |
| Sistema offgrid de energia para o servidor (Fase Nicky) | `ENERGIA_OFFGRID_SERVIDOR.md` | planejamento de 21/11/2026 consolidado em 01/01/2027; faltas na lista `/compras` ids 4–7 |

## Pasta ainda não migrada

Documentos de `docs/` que são de planejamento e serão migrados para cá quando
o dono confirmar o escopo (têm referências em código que precisam ser
atualizadas no mesmo passo): `docs/ANALISE_SISTEMA_TODO.md`,
`docs/PENDENCIAS.md`, `docs/ROADMAP_V1.md`, `docs/ROADMAP_ABSORCAO.md`,
`docs/V1_0_0_ESCOPO.md`, `docs/CONTINUIDADE.md`.
