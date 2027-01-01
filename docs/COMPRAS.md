# Lista de compras — OmegaDrakon

> **Regra 31 (08/12/2026, ordem do dono):** *"o que precisa comprar não vai
> ficar mais como pendência e sim como compra"*. Este arquivo é a **lista
> canônica** do que se compra. Item que só se resolve comprando **sai** da
> lista de pendências do `docs/ANALISE_SISTEMA_TODO.md` e entra aqui; o
> checkbox correspondente é fechado apontando para esta página.
>
> Compra é decisão do dono. A sessão **mede, justifica e registra** — não
> compra, não reserva e não instala sem ordem dele.

**Legenda:** 🟢 aberto · 🟡 condicionado/suspenso · ⚪ fechado (não se compra)

| # | Item | Estado | Por que | Onde está o detalhe |
|---|---|---|---|---|
| 1 | **Adaptador Bluetooth 4.0+/5.x** (chip real: Realtek RTL8761BU ou similar) | 🟢 aberto | O dongle em uso não pareia com o celular: `pair` falha em ~1 s com `AuthenticationFailed` **sem pedir PIN** e o kernel registra `hci0: hardware error 0x2d`. É `0a12:0001` clone, `bcdDevice=3164`, **HCI 2.0** (sem SSP/BLE) e sem A2DP/HFP. Nenhum PIN resolve. | `docs/ARCHITECTURE_v2.md` §4.4 (teste real de 08/12 13:51 com o celular do dono) |
| 2 | **Medidores de energia** — sensor de tomada Wi-Fi/Zigbee (~R$ 40–150) **ou** Shelly EM com alicate (~R$ 250–350) | 🟡 suspenso | O nobreak Attiv não comunica; para saber da queda é preciso um sensor numa tomada **fora** do nobreak. **Suspenso até o inventário por foto (APK → Homebox)** dizer o que o dono já tem na oficina: compra só do que faltar. | `docs/CONTINUIDADE.md` §4, "Compra futura — medidores de energia" |
| 3 | ~~Mídia off-site — SSD externo e/ou pendrive criptografado~~ | ⚪ fechado | **Fechado 19/12/2026 por decisão do dono** (*"pode fechar a compra, o backup fora da casa fazemos dentro do telegram"*): o **HD Backups** (931,5 GB NTFS, rótulo `Backups`) que já é usado serve como mídia de backup fora da máquina, e a cópia **fora da casa** fica no canal do Telegram. Riscos aceitos e registrados: o HD fica na mesma casa (não protege contra incêndio/roubo) e é NTFS sem criptografia. | `docs/CONTINUIDADE.md` §4 (Fase 1), `core/hd_backup.py`, histórico abaixo. **Acréscimo 10/12:** HD Backups serve de mídia, mas ficou aberta para volume criptografado. **19/12:** fechada. |
| 4 | **2 rádios LoRa Meshtastic** (com antena) | 🟡 condicionado | Comunicação sem operadora. **Só entra se o dono escolher rádio** para o segundo canal; a alternativa de custo zero (segundo nó na LAN com `ntfy`/Matrix + PWA) segue em aberto no TODO. | `docs/CONTINUIDADE.md` §4 (Fase 2) |
| 5 | ~~Nobreak 1200–1500 VA com USB~~ | ⚪ fechado | O **Intelbras Attiv 1500 VA** em uso fica; decisão do dono em 08/12: não se compra outro nobreak. | `docs/ANALISE_SISTEMA_TODO.md`, §Continuidade (item fechado) |
| 6 | **Cabos 16 mm, fusível e terminais** (Fase Nicky — energia) | 🟡 planejado | Plano da Fase Nicky (21/11): entrada prevista **dez/26**. Entra no Homebox quando chegar. | TODO §Inventário (nº 3, fechado 24/12) |
| 7 | **Inversor 12 V → 127 V 600 W** (Fase Nicky — energia) | 🟡 planejado | Plano da Fase Nicky (21/11): previsto **jan/27**. | TODO §Inventário (nº 3, fechado 24/12) |
| 8 | **Painel solar 100 W DIY** (Fase Nicky — energia) | 🟡 planejado | Plano da Fase Nicky (21/11): previsto **fev/27**. | TODO §Inventário (nº 3, fechado 24/12) |
| 9 | **Materiais da casa 24 V** | 🟡 planejado | Sem data definida; entram no inventário quando o dono comprar (parte do nº 3 original). | TODO §Inventário (nº 3, fechado 24/12) |

> **Nota 24/12 (regra 31):** as linhas 6–9 vieram do pendente nº 3
> (plano da Fase Nicky, registrado em 21/11). As **datas são planejadas em
> 21/11 — confirmar com o dono** quando ele for comprar. O cadastro no
> Homebox acontece **só quando a peça chegar** (princípio do inventário:
> só o que o dono já tem).

## Lista de compras no sistema (`/compras`, 01/01/2027)

Além desta lista canônica de **peças/compras do projeto** (regra 31), o dono
agora tem uma **lista de produtos editável** no sistema, guardada no banco:

- **Página `/compras`** (`site_admin/compras.html`, gate admin no handler):
  adicionar produto (nome, quantidade, categoria, nota), marcar/desmarcar
  como comprado, remover e limpar comprados. O menu do painel ganhou o item
  **Compras** (🛒).
- **Tabela `public.lista_compras`** no PostgreSQL do sistema: `id` identity,
  `nome`, `quantidade` (> 0), `categoria`, `nota`, `comprado` (0/1),
  `criado_em`, `comprado_em`; índice em `comprado`. O DDL é idempotente e
  roda no primeiro uso (`tools/lista_compras.py`).
- **API (admin; cookie de sessão, Bearer ou `X-API-Key`):**
  - `GET /api/compras?homebox=1` → itens (pendentes primeiro), resumo
    (`precisa` × `já tem no Homebox`) e estado do Homebox;
  - `POST /api/compras` → adiciona `{nome, quantidade?, categoria?, nota?}`
    (nome pendente igual soma a quantidade);
  - `POST /api/compras/marcar` → `{id, comprado?}`;
  - `POST /api/compras/remover` → `{id}`;
  - `POST /api/compras/limpar` → remove os comprados.
- **Conferência com o Homebox:** cada item pendente é cruzado com os 100
  primeiros itens do inventário (`HomeboxClient.publico`) e a página mostra
  **Já tem no Homebox: nome (local)** ou **não está no Homebox**. Homebox
  fora do ar não derruba a lista: o aviso aparece e nada é inventado.
- **CLI:** `tools/lista_compras.py` (`listar`, `conferir`, `adicionar`,
  `marcar`, `desmarcar`, `remover`, `limpar`; `--db` para SQLite sandbox).
  É por ele que o assistente consulta **o que falta** e **o que já tem**.

## Como este arquivo é mantido

- **Entrou uma necessidade que só se resolve comprando?** Ela vira linha aqui e
  o checkbox do TODO é fechado com o ponteiro para cá (regra 31).
- **O dono comprou?** Marcar ⚪/🟢 → registrar data, modelo, valor e o número de
  série na ficha do Homebox (regra do inventário) e anotar aqui a data.
- **Mudou o motivo?** Atualizar a linha em vez de criar outra; medição nova entra
  com data.
