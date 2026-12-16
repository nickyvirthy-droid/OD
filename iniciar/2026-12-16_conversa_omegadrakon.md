# Conversa Omega Drakon — 16/12/2026

> Retomada do turno de 15/12. A resposta de 15/12 04h02 (`1258cec`) já
> recompilou o APK do tema fixo escuro; este dia começa com a cobrança
> *"pode recompilar"* — conferido ao vivo, já estava feito.

---

## 1. "Pode recompilar" — já estava recompilado e publicado (09:5x)

**Ordem do dono:** *"pode recompilar"* — resposta ao fim do turno que
entregou o tema fixo escuro no código (`838898c` + registros `867b8c0`).

**Medido antes de refazer nada:** o rebuild **já tinha sido feito** por
**Freebuff (Buffy)** às **15/12 04h02** (commit `1258cec`), logo depois
do commit do tema:

| Verificação | Resultado |
|---|---|
| `app/pubspec.yaml` | `version: 1.48.1+2093` (build 2092 → 2093) |
| `integrations/api/server.py` | `_APP_VERSION_CODE = 2093` |
| `tools/verificar_apk_versao.py` | **OK: 2 APK(s) com 1.48.1+2093**, igual ao pubspec |
| `site/OmegaDrakon.apk` | 73.934.388 B, sha256 `ca594451…` (15/12 03:57) |
| `site/OmegaDrakon-arm64.apk` | 27.501.011 B, sha256 `80d4f2a1…` (15/12 03:57) |
| `/app/version` ao vivo | `version 1.48.1`, `version_code 2093`, `size 73934388`, `sha256 ca594451…` — **bate** com o arquivo |
| `site/index.html` servido | 2× `v1.48.1`, card com `2093` |
| Download ao vivo do arm64 | `http=200`, `27501011` bytes |
| APK em dia com o código? | último commit em `app/` = `838898c` (15/12 03:43) < build 03:57; **nada em `app/` depois do build** |
| Rollback do par anterior | `backups/apk-v1.48.1-2092/` (2 APKs de 11/12) |

**Conclusão:** não há nada a recompilar — o APK do tema escuro já está
publicado, o servidor já anuncia o `versionCode` 2093 e o celular com o
2092 recebe o aviso de atualização. Registro sem commit de código.
