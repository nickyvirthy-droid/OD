# Conversa Omega Drakon — 08/12/2026

> Sessão de retomada por checkpoint (continuação de 07/12). Autor:
> **Freebuff (Buffy)** — DeepSeek V4.1 Flash Efficient.

## 1. "leia iniciar" — estado medido

Boot de 08/12, up 14h58 (o travamento de 07/12 não repetiu); `HEAD ==
origin/master == 0819a10`, árvore limpa; `od-core` active (PID 197160);
MIDIA e Arquivos montadas.

- **`badblocks` da MIDIA terminou limpo** (07/12 ~22:11): `Pass completed, 0
  bad blocks found`, EXIT=0 — 244.189.952 blocos (≈931 GiB) sem defeito. Fecha
  o `error -5` de 06/12 como falha de transporte, não de disco; o
  `e2fsck -cc -y` preventivo perdeu o motivo.
- **Defeito achado e corrigido:** o wrapper `/var/tmp/badblocks_midia.sh` usava
  `$TOKEN`/`$CHAT` sem carregar o `.env` (rodou como root) — o resumo nunca
  chegou ao Telegram. Reenviado (`message_id 5507`).
- **Migração Filmes estava parada** desde o crash de 04:58 (322 de 481).
  Religada como unidade transiente `od-migracao-filmes` (`Linger=yes`,
  `Nice=10`, I/O idle), PID 899791, 159 pendentes. Prova: `A Vida é Bela.avi`
  convertido em 365 s e descanso de 120 min iniciado.
- A `FALHA [remux] Star Wars 6` de 04:58 era o crash matando o ffmpeg no meio;
  fonte íntegra, sem saída — voltou sozinha para a fila.

## 2. Lista de pendências por antiguidade (pedido do dono)

18 itens levantados no `docs/ANALISE_SISTEMA_TODO.md` (checkboxes + tabelas
P2/P3 + fila viva) e no estado do sistema, do mais antigo (10/11) ao mais
novo (07/12). Dois itens foram fechados na hora (badblocks e migração, commit
`b7258fa`) porque os checkboxes ainda diziam "em andamento"/"não iniciado".

## 3. Item nº 1 — I1 Semantic Cache: "instala o redis, se não melhorar nada desliga"

### 3.1 O Redis não entrou, e o motivo é medido

`grep -c redis memory/semantic_cache.py` = **0**. A persistência do módulo é
JSON em `data/semantic_cache/`; o Redis do desenho original nunca foi
implementado (o TODO de 13/11 já dizia "em processo (sem Redis)"). Instalar o
daemon não mudaria nenhum acerto — então **não foi instalado**, e o teste foi
feito ligando o cache que existe.

### 3.2 Números

| Medida | Valor |
|---|---|
| Embedding (regime, 20 chamadas) | **p50 8 ms** (1ª paga ~2 s de carga) |
| Paráfrase "me diga quem descobriu o brasil" | 0,9404 → **miss** |
| Paráfrase "quem foi que descobriu o brasil" | 0,9252 → miss |
| Paráfrase "me explica por que o céu é azul" | 0,9357 → miss |
| Quase-igual "quem descobriu o Brasil mesmo" | 0,9656 → **hit** |
| Entidade diferente (previsão SP × Rio) | 0,8621 |
| Assunto diferente | 0,46–0,49 |
| E2E ligado | LLM 1642 ms · repetição exata **29 ms** · hit semântico **48 ms** · paráfrase 0,9404 pagou **12.473 ms** |
| E2E desligado | LLM 2217 ms · repetição exata **41 ms** · sistema **40 ms** (fastpath) |

**Veredito: desligado.** O ganho que existe já é do `LLMCache` exato; o
semântico só acrescenta superfície de erro (resposta parecida no lugar da
pergunta). Fica no repo, ligável por `OD_SEMANTIC_CACHE_ENABLED=1` — reavaliar
se o provider de embeddings mudar.

### 3.3 Defeito encontrado no caminho — cache vazava entre contas

A chave dos dois caches era prompt + perfil, **sem usuário**, e `guardian` é o
perfil de todo mundo. Prova direta: `LLMCache` e `SemanticCache` devolveram
"Recife" (resposta da conta A) para a conta B. No semântico era pior: a busca
por similaridade filtrava só por perfil, então até a paráfrase de outra pessoa
casava.

Corrigido: `user_id` entra na chave (exato) e vira campo `user` da entrada
semântica, **filtrado na busca**; as quatro chamadas do orquestrador (stream,
pipeline e as duas escritas) passam o usuário autenticado. Entradas antigas
(sem usuário) viram MISS e são regravadas.

### 3.4 Prova e deploy

- `pytest tests`: **6436 passed / 17 skipped / 0 failed** (RC=0, 4m43s).
- Guardas novas: `test_cache_scoped_by_user`, `test_user_isolation`,
  `test_user_isolation_barra_similaridade_entre_contas`.
- `od-core` reiniciado com motivo (PID 942890), loga `Semantic Cache
  desligado (OD_SEMANTIC_CACHE_ENABLED=0)`, `/health` no ar.
- Resíduo do experimento removido (`data/semantic_cache/`).

## 4. Próximo da sequência

Nº 2 **connection pools globais** (fechável por medição) e nº 3 **sync
semanal** (depende do dono escolher dia/hora). Migração Filmes segue rodando em
paralelo (147 re-encodes com 2 h de descanso).
