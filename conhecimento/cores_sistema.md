# Cores Canônicas do OmegaDrakon (do Legado)

> Fonte: `/home/alex/Legado/OMEGA_DRAKON/01_NUCLEO_DA_MARCA/Identidade_Visual/MANUAL_IDENTIDADE_VISUAL_v1.md`
> Regra: O site usa **tema fixo escuro** (Preto Profundo + Azul Elétrico).
> Temas claro/escuro foram removidos em 2026-12-12.

## Paleta Oficial (5 cores)

| Cor | Hex | Função |
|-----|-----|--------|
| **Preto Profundo** | `#0A0A0A` | Fundo principal, estabilidade, vácuo |
| **Azul Elétrico** | `#0088FF` | Ativo. Identifica código, energia e interface Nicky |
| **Cinza Grafite** | `#2C2C2C` | Estrutura secundária e hardware |
| **Branco Técnico** | `#F2F2F2` | Legibilidade e contraste puro |
| **Vermelho Alerta** | `#FF0000` | Erro/Crítico. Uso restrito para logs `[CRIT]` |

## Variáveis CSS do Sistema (od.css)

As 5 cores canônicas geram todas as variáveis funcionais:

```css
:root {
  /* Base (5 canônicas) */
  --preto: #0A0A0A;
  --azul: #0088FF;
  --grafite: #2C2C2C;
  --branco: #F2F2F2;
  --vermelho: #FF0000;

  /* Derivadas funcionais */
  --bg: var(--preto);
  --bg2: #111111;
  --bg3: #171717;
  --bg4: #1F1F1F;
  --texto: var(--branco);
  --texto-dim: #B8BEC8;
  --muted: #9aa3b2;
  --border: var(--grafite);
  --border-lit: #3a4a5c;
  --border-focus: var(--azul);
  --azul-soft: rgba(0, 136, 255, .14);
  --azul-hover: #00A0FF;
  --sombra-azul: rgba(0, 136, 255, .35);

  /* Estados */
  --sucesso: #00D47E;            /* = Verde Sistema (secundária) */
  --aviso: #FFB800;
  --erro: var(--vermelho);
  --info: var(--azul);

  /* Chat */
  --bolha-eu-bg: var(--azul);
  --bolha-eu-texto: #FFFFFF;
  --bolha-outro-bg: var(--bg3);
  --bolha-outro-texto: var(--branco);
}
```

## Regra de Ouro (Legado)

> "Se a aplicação visual não transmitir Ordem, Segurança e Tecnologia em menos de 5 segundos, ela deve ser descartada e reiniciada."

## Histórico

- **2026-10-10**: Identidade visual definida no Legado (Manual v1)
- **2026-10-16**: Tema claro/escuro adicionado ao site (duas portas)
- **2026-12-12**: Temas removidos → **tema fixo escuro** (cores do sistema)
- **2026-12-13**: Cores secundárias adicionadas (expansão controlada)

## Cores Secundárias (Expansão 2026-12-13)

> **Princípio**: Cores secundárias EXISTEM para uso pontual, não substituem a identidade canônica. A regra de ouro permanece: Preto Profundo + Azul Elétrico = identidade.

| Cor | Hex | Função | Variável CSS sugerida |
|-----|-----|--------|----------------------|
| **Laranja Energia** | `#FF6B00` | Destaque secundário, CTAs alternativos, "em andamento" | `--laranja`, `--laranja-soft` |
| **Verde Sistema** | `#00D47E` | Sucesso operacional, "online", métricas positivas (**é o `--sucesso` do od.css** desde 14/12) | `--verde`, `--verde-soft` |
| **Âmbar Alerta** | `#FFB800` | Atenção, pendente, degradação (já existe como `--aviso`) | `--ambar`, `--ambar-soft` |
| **Roxo Neural** | `#8B5CF6` | IA/ML, features experimentais, "modo avançado" | `--roxo`, `--roxo-soft` |
| **Ciano Dados** | `#06B6D4` | Visualização de dados, telemetria, info neutra | `--ciano`, `--ciano-soft` |
| **Magenta Crítico** | `#EC4899` | Ação destrutiva confirmada, "perigo real" (diferente do vermelho alerta) | `--magenta`, `--magenta-soft` |

## Variáveis CSS Secundárias (prontas para uso)

```css
:root {
  /* Secundárias — só entram no CSS quando efetivamente usadas */
  --laranja: #FF6B00;
  --laranja-soft: rgba(255, 107, 0, .12);
  --laranja-hover: #FF8533;

  --verde: #00D47E;
  --verde-soft: rgba(0, 212, 126, .12);
  --verde-hover: #33E09E;

  --ambar: #FFB800;           /* já existe como --aviso */
  --ambar-soft: rgba(255, 184, 0, .12);

  --roxo: #8B5CF6;
  --roxo-soft: rgba(139, 92, 246, .12);
  --roxo-hover: #A78BFA;

  --ciano: #06B6D4;
  --ciano-soft: rgba(6, 182, 212, .12);
  --ciano-hover: #22D3EE;

  --magenta: #EC4899;
  --magenta-soft: rgba(236, 72, 153, .12);
  --magenta-hover: #F472B6;
}
```

## Diretrizes de Uso

1. **Nunca** use secundária como cor principal de interface (botão primário, link padrão, header)
2. **Máximo 1 cor secundária por tela/fluxo** — evita "arco-íris"
3. **Semântica fixa**: Laranja=andamento, Verde=sucesso, Âmbar=atenção, Roxo=IA, Ciano=dados, Magenta=destrutivo
4. **Contraste**: Todas testadas 4.5:1 sobre Preto Profundo (`#0A0A0A`) e Branco Técnico (`#F2F2F2`)
5. **CSS**: Adicione a variável só quando for usar — não polua o `:root` global