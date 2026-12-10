# Conversa Omega Drakon — 10/12/2026

> Sessão de continuação da regra 27 (pendência nº 4). Autor:
> **OpenCode (MiMo)** — MiMo-V2.6-Flash Free.

## 1. Retomada — estado medido antes de codar

`HEAD == origin/master == ac67d2e` (Fase A da pendência nº 4), árvore limpa;
`od-core` active (`MainPID 1683786`, `NRestarts=0`), `od-llm` active,
migração de Filmes ativa (unidade transiente, 409 de 481 feitos); `od-ntfy`
é **container docker** (`Up 43 hours`, healthy) — não há unit systemd com
esse nome (o `systemctl is-active` inicial reportou `inactive` por isso,
não por queda). RAM 4371 MB livres, disco 82% (42 G livres). Nenhuma entrada
nova no `session.json` desde a minha última.

Pedido do dono (08/12, já registrado): **seguir direto para a Fase B** —
"não sei como testar isso, melhor fazer a fase B e assim já entra em
produção". Ou seja: build + publicação do APK valem como entrega.

## 2. Mapeamento pré-código (regra 5: contrato apurado antes de codar)

- **Entry point:** aba **Verificar** (`RegistryScreen`) — junto com o resto
  de gestão de peças; a aba Ações é catálogo genérico, a Casa é para
  confirmações do lar. Card novo "Cadastrar peça no inventário" com botão
  *Foto → cadastrar*.
- **Contrato do servidor** (Fase A, já testada): `POST /homebox/identifica`
  `{image_b64, mime}` → `{ok, foto_token, proposta{...}, ttl_s}`;
  `POST/executa {action:"homebox_criar", params:{..., foto_token}}` → 1ª
  chamada `{needs_confirmation:true, hint}` (nada gravado), repetição
  idêntica cria + anexa (`foto_anexada`); sem `user_id` o servidor usa
  `desconhecido` nas duas — chave casa. `homebox_criar` é risco nível 0
  (não está em nenhuma lista do `_classificar_risco`).
- **Padrão do app:** `_executaData` devolve `data` cru (é por aí que
  `needs_confirmation` chega); precedente `controlHaDevice` (2 passos);
  testes com `MockClient` de `http/testing`.
- **Permissão de câmera:** o Manifest **já declara** `CAMERA` desde o leitor
  QR (v1.44.0) com `uses-feature required=false` — aparelho sem câmera
  continua instalando; falta só o grant em runtime para a intenção de foto
  (`permission_handler`, já no app).
- **Versão:** bump `1.48.1+2091` → **`1.48.1+2092`** no `pubspec.yaml` **e**
  `_APP_VERSION_CODE = 2092` em `integrations/api/server.py` (o
  `test_version_policy.py` confere os dois lados).

## 3. Fase B implementada (APK)

- **`pubspec.yaml`:** `image_picker: ^1.1.2` + bump `1.48.1+2092`.
- **`od_api.dart`:** `identificarPeca()` (POST `/homebox/identifica`,
  timeout 90 s — a visão leva ~6 s; erro honesto do servidor vira
  `OdApiError` com a message de origem e o statusCode) e `criarPecaComFoto()`
  (via `_executaData`, `foto_token` **sempre** nos params, campos vazios
  fora para não poluir a chave da confirmação; devolve o mapa cru —
  `needs_confirmation` e `foto_ausente` chegam como **dados**, nunca
  exceção).
- **`foto_peca_screen.dart` (nova):** fluxo em 4 estados — foto (câmera ou
  galeria, 1600 px/q85, `Permission.camera.request()` na hora) →
  identificação (spinner ~6 s) → **proposta editável** (chip de confiança
  Alta/Média/Baixa; nada gravado sem confirmação) → cadastro (diálogo do
  servidor, depois resultado com `foto_anexada` ou falha honesta com
  `foto_erro`). Seletor de foto **injetável** (`SeletorDeFoto`) — os testes
  mandam bytes fixos sem câmera/platform channel.
- **Entry na aba Verificar:** card + `_abrirCadastroFoto()` no
  `registry_screen.dart`.

**Pegadinhas do Dart medidas no turno** (registradas no CHANGELOG): Dart não
espalha `**kwargs` em chamadas (fechou com closure `chamar()` — e é o que
garante params idênticos entre os 2 passos); `Image.memory` **decodifica de
verdade** no teste (bytes fake → *"Invalid image data"*; solução: JPEG 1×1
real em base64); hint de TextField igual ao valor pré-preenchido faz o finder
achar 2; o botão de cadastro fica abaixo da dobra do ListView
(`scrollUntilVisible`); TextField exige ancestral `Material` no pump.

## 4. Provas e produção

- **Flutter: 305 passed / 2 skipped / 0 failed** (+12 novos:
  `foto_peca_api_test.dart` — corpo do identifica, params do executa,
  identidade dos 2 passos, `foto_ausente` como dado, 429 tipado;
  `foto_peca_screen_test.dart` — caminho feliz completo, cancelamento do
  diálogo **sem** 2ª chamada, picker cancelado sem chamar a visão, 429
  honesto, entry point).
- **Gate Python: 6478 passed / 24 skipped / 0 failed** (server.py mudou só
  a constante); `test_version_policy.py` 9/9 depois do bump.
- **Build:** migração pausada (`systemctl stop` na transiente com
  `--collect` — some do unit; religada depois com `systemd-run` +
  `WorkingDirectory` explícito, o 1º relançamento sem WorkingDirectory
  falhou com `No such file or directory`), `JAVA_HOME=/home/alex/jdk` +
  `ANDROID_HOME=/home/alex/android-sdk` (solução documentada desde 05/12),
  `app/build_apk.sh`: **`1.48.1+2092`** conferido por aapt nos dois APKs e
  **publicado em `site/`** (`OmegaDrakon.apk` 74,3 MB +
  `OmegaDrakon-arm64.apk` 27,6 MB).
- **`od-core` reiniciado** (`MainPID 3905905`, `NRestarts=0`);
  `/app/version` servindo `version_code 2092` com o sha256 novo;
  `site/index.html` atualizado para 2092. `/health` `up` — o check `mqtt`
  aparentou `degraded` uma vez logo após o restart (corrida com a ponte
  subindo; mosquitto ativo, 3 checagens seguidas `up`); `os_updater`
  segue `degraded` por reboot pendente do kernel (pré-existente, não-crítico).

## 5. Registro e fechamento

Pendência nº 4 **fechada** (regra 32) com a Fase B publicada: CHANGELOG
11ª parte, TODO §9 checkbox `[x]`, PENDENCIAS nº 4 movida para "Fechadas
recentemente" (14 → 13 abertas), ATRIBUICOES, session.json
(`pendencia_4_fase_b_apk_2026_12_10`), Telegram. **Validação no celular do
dono** é o passo restante: instalar `OmegaDrakon-arm64.apk` por cima e rodar
o fluxo foto → cadastrar (a Fase A já provou a visão ao vivo).
