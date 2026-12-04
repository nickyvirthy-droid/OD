# 2026-12-03 — Conversa OmegaDrakon

> Registro da sessão (regra 3/4/23 de `iniciar/RULES.md`).

---

## §1 — Botão "Reconhecer segurança" no app e no painel `/admin`

**Pedido do dono (`txt.txt`):** *"onde foi parar o botão reconhece a seguranca no app"*.

### Diagnóstico medido

1. O backend já possuía `ack_seguranca()` (`tools/monitor/network_watchdog.py`),
   `network_conhecer(alvo="seguranca")` (`tools/actions/actions.py`), intent no
   chat `"reconhece a segurança"` (`core/intents.py`) e `POST /admin/vigia/conhecer`
   (`integrations/api/server.py`).
2. Porém `GET /admin/vigia` (`admin_vigia_status`) devolvia apenas
   `pendentes` (`pendentes_novos`, dispositivos desconhecidos), omitindo
   `pendentes_seguranca`.
3. Em `logs/network_watchdog_estado.json` havia **0** dispositivos em
   `pendentes_novos` e **2** eventos `sshd` pendentes em `pendentes_seguranca`
   (de `2026-12-02T14:37:55-03:00`). Assim, o card **Vigia da Rede** no app
   exibia *"Nenhum dispositivo desconhecido pendente."* e nenhum botão.
4. Também encontrado lote não commitado de origem não identificada (`1.47.3+2088`,
   páginas de conteúdo no app), preservado conforme regra 24; `site/*.apk` ainda
   estava em `1.47.2+2087`.

### O que foi implementado

- `integrations/api/server.py`: `GET /admin/vigia` inclui `pendentes_seguranca`
  e `total_seguranca`; painel `/admin` exibe banner de segurança com botão
  `data-acao="conhecer" data-alvo="seguranca"`.
- `integrations/notifier.py`: `net:seguranca` informa o botão no Painel do
  app/admin além do chat.
- `app/lib/services/od_api.dart`: `OdEventoSeguranca`, `OdVigiaEstado`,
  `getVigiaEstado()`, `conhecerSeguranca()` e `_tempoRelativo`.
- `app/lib/screens/dashboard_screen.dart`: card **Vigia da Rede** mostra
  eventos de segurança pendentes e o botão **Reconhecer segurança**.
- `tests/test_api.py` e `app/test/vigia_rede_test.dart`: cobertura REST e de
  widget.

### Pendência operacional (fora do escopo deste turno sem deploy/restart)

- O APK `1.47.3+2088` foi buildado/publicado em `site/` (arquivos de 21:32,
  origem não identificada; verificado por `tools/verificar_apk_versao.py`) —
  falta o dono instalar por cima.
- `systemctl --user restart od-core` para ativar `GET /admin/vigia` e o botão
  do `/admin` em produção: o processo vivo é de 02/12 15:56 (MainPID 99721).

---

## §2 — O vermelho da suíte tinha duas camadas (6 e depois 8 falhas)

**Autor:** OpenCode (DeepSeek V4.1 Flash Free) — revisão, reprodução no HEAD e
evidência. As edições de isolamento em `tests/test_notifier.py` e
`tests/test_embed_hybrid_cobertura.py` já estavam na árvore (CLIs anteriores da
cascata, origem individual não identificada); esta sessão as conferiu e provou
que o defeito é do host, não do produto.

### Camada 1 — 6 guardas de versão (16:10)

O ambiente do processo que inicia a sessão exporta `OD_VERSION=1.47.2`.
`core/capabilities.py` prioriza `os.environ` (correto para produção), então a
suíte lia `1.47.2` mesmo com `.env`, fallback, `pubspec.yaml`,
`_APP_VERSION_CODE`, `site/index.html`, CHANGELOG e README já em `1.47.3`.
Resultado: 5 falhas em `tests/test_version_policy.py` + 1 em
`tests/test_api.py::TestAPISite::test_docs_de_versao_completos_e_irmãos` —
exatamente as 6 do relatório do orquestrador das 16:10.

**Correção:** `tests/conftest.py` remove `OD_VERSION` do ambiente antes dos
módulos de teste, mesmo padrão já usado para `OD_ORCHESTRATOR_GRAPH`,
`OD_CHAT_PROVIDERS` e `OD_IA_ORDEM`. A suíte valida a fonte da verdade do
repositório (`.env`), sem alterar a precedência de produção. Focado das 6
guardas: **10 passed**.

### Camada 2 — 8 falhas dependentes do host (20:35)

Depois da correção acima, a validação do orquestrador ainda acusou **8
failed, 6206 passed, 17 skipped**. As 8 estavam em `tests/test_notifier.py`
(`test_llm_alert_only_after_threshold`, `test_problem_cleared_when_llm_returns`,
`test_metrics_counters`, `test_checks_run_counted_for_offline`, os 2 de
`TestAlertaDeRestartPorBoot`, `test_reenvio_apos_cooldown` e
`test_quando_volta_ao_up_limpa_o_problema`). **Causa medida:** a máquina estava
com RAM ≈86%, swap 100% e PSI ativo; `_check_memoria` emitia
`memoria:pressao`, somando alerta/contagem que os testes não esperavam. Não
era defeito do produto nem do botão.

**Correção:** os testes de tick/restart/anti-spam/ponte injetam
`checks=[_check_orchestrator, _check_llm, ...]` e deixam o check de memória
fora — a asserção de produto continua a mesma. Também foi criado o namespace
`google` no dublê de `tests/test_embed_hybrid_cobertura.py`, que falhava
conforme a ordem de importação da suíte completa. No HEAD `b577e11` (worktree
limpo) o mesmo gate reproduz **9 falhas** (as 8 do notifier +
`test_restauracao_pg`), confirmando que eram de host, não desta árvore.

### Prova final

- Suíte completa **6214 passed / 17 skipped / 0 failed** em três execuções:
  320 s (ambiente simples), 282 s (com o `.env` todo exportado) e 426 s (gate
  com `--cov`).
- Gate de cobertura `--cov-fail-under=90`: testes verdes, mas **88,73%** de
  cobertura. É **pré-existente**: no HEAD o mesmo gate dá **88,69%**. Não foi
  introduzido por este turno e não foi mascarado.
- `flutter analyze`: **No issues found**; `flutter test`: **283 passed / 2
  skipped / 0 failed**.
- `tools/verificar_apk_versao.py`: **OK: 2 APK(s) com 1.47.3+2088** (o build
  em `site/` é de origem não identificada e foi preservado; não recompilado
  aqui).


---

## §3 — Terceiro vermelho: o gate de cobertura (88,73% → 90,09%)

**Autor:** OpenCode (DeepSeek V4.1 Flash Free).

O orquestrador continuou reprovando a sessão mesmo com **0 falhas** nos testes.
A causa não era um teste vermelho: o comando canônico de validação
(`orquestrador.SUITE_CANONICA`) roda `pytest --cov --cov-config=.coveragerc
--cov-fail-under=90` e a árvore fechava em **88,73%** (no HEAD `b577e11`,
88,69% — lacuna pré-existente).

**Decisão:** não afrouxar o piso, não omitir arquivos do `.coveragerc` e não
desativar teste. A lacuna foi fechada cobrindo de verdade as ferramentas que
estavam em 0% ou com blocos grandes sem teste, usando dublês determinísticos
(sem rede, sem Docker/PostgreSQL real e sem tocar em produção):

- `tests/test_medir_cascata_ias.py` (novo) — `_classificar`, `ordenar`,
  `medir_cli`, `medir_freebuff` (ok/falha/timeout/ausente) e `main` (tabela,
  `--json`, caminho relativo).
- `tests/test_medir_rag_hibrido.py` (novo) — `_rodar`, `medir()` antes/depois,
  `_resumo` com mudança de fontes e `main` texto/JSON.
- `tests/test_recalibrar_piso_hibrido.py` (novo) — `_pipeline`, `_coletar`
  (denso × só-lexical, documento ausente, namespace errado), `_grade`,
  `_pior_irrelevante`, `medir()` com e sem região válida, `_resumo` e CLI.
- `tests/test_validar_pos_reboot.py` — `/proc/uptime`, `_cmd` com exceção,
  `_env`, `_ler_health`, `esperar_health` (sucesso e esgotamento),
  `aguardar_transitorios` quando o `/health` cai, timer inativo, Telegram e
  `main` com envio.
- `tests/test_restauracao_pg.py` — `achar_bin`, `porta_livre`, `_gzip_valido`,
  `comparar` e o fluxo completo do restore com cluster dublado: sucesso,
  drift, divergência de fidelidade, tabela ausente, falha em cada etapa e
  `--manter`.
- `tests/test_control_bridge.py` — `_send`, `do_GET`, `do_POST` (200, 403,
  404, 408 e JSON inválido), `log_message` e `main` (root recusado, servidor
  fechado no `finally`).
- `tests/test_multi_ia.py` — resiliência do brief: JSON inválido, arquivos
  ausentes, árvore limpa, truncamento, `_idade_s`, painel com/sem
  `session.json` e `--json`.

**Prova final (comando canônico):** **6292 passed / 17 skipped / 0 failed**
em 421 s; cobertura **90,09%** (35.930 linhas, 3.559 descobertas) e
`Required test coverage of 90% reached`. Nada de commit/push nem restart por
esta sessão; seguem valendo as pendências operacionais do §1 (dono instalar o
APK `1.47.3+2088` e autorizar o restart do `od-core`).
