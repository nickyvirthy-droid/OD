# `iniciar/corpus/` — âncoras do corpus de frases do dono

> **Por que existe esta pasta (higiene de 04/12/2026):** o dono pediu para
> manter em `iniciar/` apenas as transcrições recentes. Estes **9 arquivos
> antigos ficaram** porque `tests/test_corpus_frases_dono.py` usa cada um
> como **prova de origem** das frases verbatim do dono — a guarda existe para
> o corpus de intenções não virar invenção (regra: toda frase nova entra com
> a origem citada). Remover os arquivos derrubava 15 testes (medido).
>
> **O resto (60 transcrições de 11/09 a 24/11)** está em
> `Backups:/Servidor/historico_iniciar_2026-12-04.zip` e no **histórico do
> git** (`git show <hash>:iniciar/<arquivo>`). Nada se perdeu.
>
> **Ao adicionar frase nova ao corpus:** se a origem cair aqui por higiene,
> mover a âncora para `iniciar/corpus/` e atualizar o caminho no teste —
> nunca apontar o teste para arquivo fora do repositório (o zip está numa HD
> externa que pode não estar plugada).
