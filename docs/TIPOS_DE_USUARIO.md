# Tipos de usuário do sistema — papéis e permissões

> **Origem:** pendência nº 14 da `docs/PENDENCIAS.md` (13/12): *"documentar
> tipos de usuários do sistema — listar papéis/permissões; onde são
> definidos"*. Os caminhos sugeridos na pendência (`core/auth.py`,
> `core/security.py`, `storage/schema.sql`) **não existem** — este documento
> registra onde as coisas **realmente** estão, medido em 14/12/2026.
>
> **Autor:** OpenCode (MiMo). Tudo abaixo foi lido do código; nada foi
> suposto. Onde a lista de papéis diverge do que a pendência **chutou**
> (`guest`, `api`, `scheduler`, `radio_listener`), §6 explica.

---

## 1. Os 6 papéis reais

O Permission Engine (`core/security/permissions.py`) define **5 papéis**
em `DEFAULT_ROLE_PERMISSIONS` + **1 papel de chat anônimo** que existe só
na orquestração:

| Papel | Quem é | Como nasce | Pode (resumo) |
|---|---|---|---|
| **`admin`** | O **dono** | Conta `OD_OWNER_USERNAME`; ou uso da `OD_API_KEY` (chave do servidor); ou conta promovida pelo admin no painel | `["*"]` — tudo; ações **destrutivas** pedem aprovação humana (Approval Engine) |
| **`familia`** | Conta de casa (frente C, 23/10) | Coluna `users.role = 'familia'`, atribuída pelo dono no painel | Herda **tudo do `user`** (por código — `ROLE_HIERARQUIA`) + a ÚNICA escrita do lar: `ha_device_control` (alvo específico + confirmação de 2 passos) |
| **`user`** | Conta comum (default de toda conta nova) | `users.role` com default `'user'`; é o fallback de papel desconhecido/fora da allowlist | Conversa + ações de **leitura** (relógio, disco, clima, cotação, pesquisa web, `ha_weather`/`ha_lights`, `role_list`…) — **sem** escrita, sem segredo, sem topologia de rede |
| **`agent`** | O agente interno que executa actions em nome do orquestrador | Interno (`core/security/manager.py` nasce com `role="agent"`) | Leitura de sistema/arquivos/conhecimento (`system.*`, `filesystem.read|list|info|search|exists`, `memory.*`, `knowledge.*`, `config.read|get`) |
| **`router`** | O Query Router (I4) | Interno (`source="router"`) | `router.*` só |
| **`anonymous`** | Chat **sem conta** (visitante) | Rota de chat anônimo do servidor (`server.py`, `role="anonymous", persist=False`, usuário `"anonimo"`) | Só conversa; **nada é persistido** (sem memória/histórico) |

**Hierarquia** (`ROLE_HIERARQUIA`): `familia → user` — o filho recebe os
padrões do pai **por código** (leitura nova que o `user` ganha chega ao
`familia` sozinha). Não há hierarquia para `admin` (ele é `["*"]`).

**Política do desconhecido:** `UNKNOWN_ROLE_POLICY = "deny"` — papel fora
da tabela não faz nada (fail-safe).

### Telegram é outra porta com os MESMOS papéis

O bot do Telegram (`integrations/telegram/bot.py:502`) resolve
`role="admin" if is_admin else "user"` — `is_admin` = ID em
`OD_TELEGRAM_ADMINS` (o dono). Comandos `admin_only` exigem esse papel.

---

## 2. Como o papel é resolvido em cada chamada

`integrations/api/server.py::_role()` (~linha 6371), nesta ordem:

1. **Sem conta** (chamada autenticada só pela chave do servidor) → **`admin`**
   (chave de operador — comportamento histórico preservado);
2. Conta cujo username é o **dono** (`OD_OWNER_USERNAME`, inclusive a conta
   assumida pela `OD_API_KEY`) → **`admin`**;
3. Conta com papel na allowlist `PAPEIS_CONTA_VALIDOS = ("user", "familia")`
   (`integrations/api/auth.py:109`) → esse papel;
4. Qualquer outra coisa (banco editado à mão, papel fora da allowlist) →
   **`user`** (fail-safe, nunca levanta).

---

## 3. Onde a conta mora

- Tabela **`users`** com coluna **`role TEXT NOT NULL DEFAULT 'user'`** —
  definida em `integrations/api/auth.py` (linha ~177) e garantida pela
  migração idempotente `_migra_coluna_role()` (mesmo arquivo, linha 219);
- **Conta nova sempre começa `user`** (`auth.py:285`) — *"papel é atribuído
  pelo dono"*: a troca é feita pelo admin no painel (`server.py:~9325`,
  *"Papel atribuído pelo admin"*);
- `admin` **não mora na coluna**: ele é resolvido pelo dono/chave (§2);
- Não há `storage/schema.sql` — o schema vive no Python.

---

## 4. Mecanismos de autenticação (quem é quem antes do papel)

| Mecanismo | Onde | Observação |
|---|---|---|
| **`X-API-Key`** (`OD_API_KEY`) | header de qualquer rota de API | chave do **servidor/dono** → papel `admin`; vazia = sem auth (dev local) |
| **Cookie de sessão `od_sessao`** | `/auth/login` (POST) e `/auth/register` | login com **freio contra força bruta** (`server.py:~390`); navegador não manda chave |
| **Bearer** | header `Authorization` | alternativa ao cookie nos handlers |
| **Telegram** | `OD_TELEGRAM_ADMINS` | admin por ID de usuário |
| **Anônimo** | rota de chat sem sessão | `role="anonymous"`, sem persistência |

Rotas de **páginas** (`PAGE_PATHS`: `/`, `/chat`, `/dashboard`, `/admin`,
`/site/*`…) não exigem `X-API-Key` — o gate nelas é o **cookie + papel no
handler** (`/admin` e `/homebox` exigem `admin`).

---

## 5. Security Layer (as 5 camadas por trás do papel)

`core/security/` — pipeline montado pelo `SecurityManager`
(`core/security/manager.py`), **em produção `mode="strict"`**
(`runtime/launcher.py:1274` e `:2327`):

| Arquivo | Camada |
|---|---|
| `policy.py` | **Policy Engine** — regras globais do projeto |
| `permissions.py` | **Permission Engine** — o que o papel pode (§1) |
| `scope.py` | **Scope Engine** — escopo estrito, caminhos protegidos (spec §7.1) |
| `approval.py` | **Approval Engine** — aprovação humana p/ ações destrutivas (spec §7.2) |
| `audit.py` | **Audit Engine** — registro de tudo (sinks) |
| `models.py` | `ActionRequest`, `CheckResult`, `EnforcementMode` |

**Modos de enforcement** (`models.py`): `COMPATIBILITY` (só audita — é o
default do construtor), `SOFT` (audita + warning), `STRICT` (**fail-closed,
bloqueia** — o que o launcher usa). O modo é trocável em runtime
(`manager.set_mode`).

**Autoconhecimento:** a action **`role_list`**
(`tools/actions/actions.py:132`) devolve os papéis do sistema — nasceu
justamente para a pergunta *"quais os tipos de usuário do OD"* não cair em
`permission denied` (14/11).

**Testes:** `tests/test_security.py` (Security Layer) e
`tests/test_auth.py` (contas/login/papel).

---

## 6. O que a pendência nº 14 supôs e não existe

A pendência chutou: `admin`, `user`, `guest`, `api`, `scheduler`,
`radio_listener`. Medido em 14/12:

- ✅ **`admin`**, ✅ **`user`** existem;
- ❌ **`guest`** — o mais próximo é o chat `anonymous` (§1), que não é
  conta e não persiste;
- ❌ **`api`** — não é papel: é o mecanismo `X-API-Key` que **resolve para
  `admin`** (§4);
- ❌ **`scheduler`** — não existe como papel; tarefas agendadas rodam no
  processo do `od-core` (sem papel próprio no Permission Engine);
- ❌ **`radio_listener`** — não existe como papel; a área do ouvinte
  (`/radio-pro`) é gate de **sessão** (`od_sessao`), não de papel.

Faltam na tabela e **existem de verdade**: **`familia`** (conta de casa),
**`agent`** (executor interno), **`router`** (Query Router).

---

## 7. Como conferir (sem adivinhar)

```bash
# a tabela de papéis lida do código:
grep -n "DEFAULT_ROLE_PERMISSIONS\|ROLE_HIERARQUIA" core/security/permissions.py
# o resolvedor de papel por chamada:
grep -n "def _role" -A 20 integrations/api/server.py
# no sistema vivo (action de autoconhecimento):
#   POST /api/... action role_list  (ou pelo chat: pergunte os papéis)
```
