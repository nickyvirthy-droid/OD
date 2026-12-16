# Navegador Chrome/Chromium neste computador (headless)

> **NUNCA mais afirmar "não há Chrome".** Correção registrada em
> `docs/CHANGELOG.md` (02/12/2026): *"o Chromium do Playwright roda
> headless — corrigida a afirmação anterior de que 'não há Chrome': não há
> é display."* O erro se repetiu em 16/12 (entregas das páginas do rádio)
> e o dono cobrou (*"voce esta regredindo também, tem o chrome instalado
> no sistema, voce ja sabe disso"*). Este arquivo é a fonte única.

## O que existe

| Item | Caminho |
|---|---|
| **Binário (funciona)** | `/home/alex/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome` |
| Versão | Google Chrome for Testing **156.0.8078.4** |
| Shell só-headless | `/home/alex/.cache/ms-playwright/chromium-1248/chrome-linux64/headless_shell` (via `chromium_headless_shell-1248/`) |
| Perfis de cache | `~/.config/google-chrome-for-testing`, `~/.cache/google-chrome-for-testing-headless` |
| Python `websockets` | disponível no `.venv` do projeto e no python3 do sistema (cliente CDP) |

**Não há display gráfico** (é servidor; os 15 `.desktop` são terminal/ferramentas).
Chrome **GUI** não está instalado — mas o headless cobre screenshot, PDF e
inspeção (é para isso que serve).

## Como rodar (pegadinhas reais)

```bash
CHROME=/home/alex/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome

# screenshot simples (página pública, sem login):
$CHROME --headless=new --no-sandbox --disable-dev-shm-usage \
  --window-size=1360,900 --screenshot=/tmp/x.png \
  --virtual-time-budget=8000 URL
```

- **`--no-sandbox` é OBRIGATÓRIO aqui** — Ubuntu 24.04 desabilita user
  namespaces não-privilegiados (AppArmor) e o Chrome morre com
  `FATAL:content/browser/zygote_host/... No usable sandbox!` (medido em
  16/12). `--disable-dev-shm-usage` evita estouro do /dev/shm.
- `--headless=new` (o `--headless` legado não existe mais nesta versão).
- Sem `--no-sandbox` o processo morre antes de abrir a porta do CDP — o
  sintoma é "a porta não responde", não o erro (o erro só aparece com
  stderr ligado).

## Páginas com login (cookie `od_sessao` via CDP)

`--screenshot` não aceita cookie. Receita que funciona (usada em 16/12 para
conferir `/radio-pro` e `/radio-curadoria`):

1. `chrome --headless=new --no-sandbox --remote-debugging-port=9333 --user-data-dir=/tmp/perfil about:blank`
2. Pegar `webSocketDebuggerUrl` em `http://127.0.0.1:9333/json/version`.
3. Nesse WebSocket (lib `websockets`, async):
   `Target.createTarget` → `Target.attachToTarget {flatten:true}` →
   nessa `sessionId`: `Network.setCookie {name:"od_sessao", value:<token>,
   url:"http://127.0.0.1:8000/"}` → `Page.navigate` → dormir ~5 s (XHRs) →
   `Page.captureScreenshot {captureBeyondViewport:true}`.
4. Emitir o token com o MESMO código do serviço (banco compartilhado) e
   **apagar em seguida** (`store.logout(token)`):

```python
from storage import Database
from integrations.api.auth import UserStore
db = Database(dsn=<OD_DB_URL do .env>, pool_size=2)
store = UserStore(db)
tok = store._create_session(<id do usuário OD_OWNER_USERNAME>)  # dono = admin
...  # usar tok no cookie
store.logout(tok); db.close()
```

Exemplos prontos usados em 16/12: `/tmp/opencode/shot.py` (screenshots) e
`/tmp/opencode/probe.py` (medição de geometria via `Runtime.evaluate`) —
`/tmp` é apagado; reescrever a partir desta receita se sumir.

## Para que serve no dia a dia

- **Conferir o visual das entregas** (regra: "não olhei no navegador" só
  vale quando o Chrome realmente faltar — ele não falta mais).
- Medir geometria real do DOM (getBoundingClientRect) em vez de estimar
  pixel de imagem.
- Capturar página inteira (`captureBeyondViewport`) e zoom de card (crop
  com PIL, que também está instalado).
