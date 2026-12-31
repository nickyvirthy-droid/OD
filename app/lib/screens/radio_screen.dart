import 'dart:async';
import 'dart:typed_data';

import 'package:audioplayers/audioplayers.dart';
import 'package:flutter/material.dart';

import '../services/od_api.dart';
import 'radio_ouvinte_tab.dart';

/// Tela **Rádio** do app (pedido do dono, 02/12): as opções da rádio do site
/// no celular, com o player que ele não tinha.
///
/// Três abas:
/// - **Ao vivo** — o stream (`/radio.mp3`), "tocando agora" com a
///   curiosidade, a próxima e as últimas 5 do `GET /api/radio/agora`
///   (público; o painel atualiza a cada 15 s enquanto a tela está aberta).
/// - **Quarentena** — a fila de `revisar/`/`reprovadas/` com pré-escuta:
///   ouvir a faixa (baixada COM credencial, porque a lib de áudio não manda
///   header), filtrar por motivo, ordenar pelas maiores, **aprovar** (com
///   gênero), **corrigir** artista/título e **apagar** com confirmação.
///   É o que destrava o dono ouvir as 30 faixas uma por vez quando o PC
///   está sem som.
/// - **Ouvinte** — a Área do ouvinte (`/radio-pro` do site, nº 7, 31/12):
///   letra da música do ar, tradução sob demanda e pedido de música (do
///   acervo ou por link do YouTube), só com conta.
///
/// A curadoria do acervo continua na tela própria, empurrada pelo Painel.
class RadioScreen extends StatefulWidget {
  const RadioScreen({super.key, required this.api});

  final OdApi api;

  @override
  State<RadioScreen> createState() => _RadioScreenState();
}

class _RadioScreenState extends State<RadioScreen>
    with SingleTickerProviderStateMixin {
  late final TabController _tabs;

  @override
  void initState() {
    super.initState();
    _tabs = TabController(length: 3, vsync: this);
  }

  @override
  void dispose() {
    _tabs.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Material(
          color: Theme.of(context).colorScheme.surfaceContainerHighest,
          child: TabBar(
            controller: _tabs,
            tabs: const [
              Tab(icon: Icon(Icons.radio), text: 'Ao vivo'),
              Tab(icon: Icon(Icons.playlist_play), text: 'Quarentena'),
              Tab(icon: Icon(Icons.lyrics), text: 'Ouvinte'),
            ],
          ),
        ),
        Expanded(
          child: TabBarView(
            controller: _tabs,
            children: [
              _AoVivoTab(api: widget.api),
              _QuarentenaTab(api: widget.api),
              RadioOuvinteTab(api: widget.api),
            ],
          ),
        ),
      ],
    );
  }
}

// ===========================================================================
//  Aba 1 — Ao vivo
// ===========================================================================

class _AoVivoTab extends StatefulWidget {
  const _AoVivoTab({required this.api});

  final OdApi api;

  @override
  State<_AoVivoTab> createState() => _AoVivoTabState();
}

class _AoVivoTabState extends State<_AoVivoTab> {
  /// Player criado na primeira reprodução: abrir a tela (ou um teste de
  /// widget) não pode tocar no plugin de áudio sem precisar.
  AudioPlayer? _playerCriado;
  AudioPlayer get _player => _playerCriado ??= _criarPlayer();
  OdRadioAgora? _agora;
  String? _erro;
  bool _carregando = true;
  bool _tocando = false;
  bool _conectando = false;
  Timer? _timer;
  StreamSubscription<void>? _fim;
  StreamSubscription<PlayerState>? _estado;

  @override
  void initState() {
    super.initState();
    _carregar();
    // "Tocando agora" muda sozinho: 15 s é a mesma cadência de site/radio.html.
    _timer = Timer.periodic(const Duration(seconds: 15), (_) => _carregar());
  }

  AudioPlayer _criarPlayer() {
    final player = AudioPlayer();
    _estado = player.onPlayerStateChanged.listen((estado) {
      if (!mounted) return;
      setState(() {
        _tocando = estado == PlayerState.playing;
        if (estado == PlayerState.completed ||
            estado == PlayerState.stopped) {
          _tocando = false;
        }
      });
    });
    _fim = player.onPlayerComplete.listen((_) {
      if (mounted) setState(() => _tocando = false);
    });
    return player;
  }

  @override
  void dispose() {
    _timer?.cancel();
    _fim?.cancel();
    _estado?.cancel();
    _playerCriado?.dispose();
    super.dispose();
  }

  Future<void> _carregar() async {
    try {
      final agora = await widget.api.getRadioAgora();
      if (!mounted) return;
      setState(() {
        _agora = agora;
        _erro = null;
        _carregando = false;
      });
    } on OdApiError catch (e) {
      if (!mounted) return;
      setState(() {
        _erro = e.message;
        _carregando = false;
      });
    }
  }

  Future<void> _alternar() async {
    if (_tocando) {
      await _player.pause();
      return;
    }
    setState(() => _conectando = true);
    try {
      await _player.setSource(UrlSource(widget.api.radioStreamUri.toString()));
      await _player.resume();
    } on Object catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Não deu para abrir o stream: $e')),
        );
      }
    } finally {
      if (mounted) setState(() => _conectando = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_carregando && _agora == null) {
      return const Center(child: CircularProgressIndicator());
    }
    final agora = _agora;
    final tema = Theme.of(context);
    return RefreshIndicator(
      onRefresh: _carregar,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          if (_erro != null)
            Card(
              color: tema.colorScheme.errorContainer,
              child: Padding(
                padding: const EdgeInsets.all(12),
                child: Text(_erro!, style: TextStyle(color: tema.colorScheme.onErrorContainer)),
              ),
            ),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(20),
              child: Column(
                children: [
                  Text('Tocando agora', style: tema.textTheme.labelLarge),
                  const SizedBox(height: 8),
                  Text(
                    agora?.nome.isNotEmpty == true
                        ? agora!.nome
                        : 'Rádio sem informação agora',
                    textAlign: TextAlign.center,
                    style: tema.textTheme.titleLarge,
                  ),
                  if (agora != null && agora.curiosidade.isNotEmpty) ...[
                    const SizedBox(height: 8),
                    Text(
                      agora.curiosidade,
                      textAlign: TextAlign.center,
                      style: tema.textTheme.bodySmall
                          ?.copyWith(color: tema.colorScheme.onSurfaceVariant),
                    ),
                  ],
                  const SizedBox(height: 16),
                  FilledButton.icon(
                    onPressed: _conectando ? null : _alternar,
                    icon: _conectando
                        ? const SizedBox(
                            width: 16,
                            height: 16,
                            child: CircularProgressIndicator(strokeWidth: 2),
                          )
                        : Icon(_tocando ? Icons.pause : Icons.play_arrow),
                    label: Text(_tocando ? 'Pausar' : 'Ouvir ao vivo'),
                  ),
                  const SizedBox(height: 8),
                  Text(
                    agora == null
                        ? ''
                        : '${agora.ouvintes} ouvinte(s) agora'
                            '${agora.aoVivo ? ' · locução ao vivo' : ''}',
                    style: tema.textTheme.bodySmall
                        ?.copyWith(color: tema.colorScheme.onSurfaceVariant),
                  ),
                ],
              ),
            ),
          ),
          if (agora != null && agora.proximaNome.isNotEmpty)
            ListTile(
              leading: const Icon(Icons.skip_next),
              title: const Text('A seguir'),
              subtitle: Text(agora.proximaNome),
            ),
          if (agora != null && agora.ultimas.isNotEmpty) ...[
            const SizedBox(height: 8),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 4),
              child: Text('Tocaram antes', style: tema.textTheme.labelLarge),
            ),
            for (final u in agora.ultimas)
              ListTile(
                dense: true,
                leading: Text(u.hora),
                title: Text(u.nome),
              ),
          ],
          if (agora != null && agora.atualizadoEm.isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(top: 12),
              child: Text(
                'Atualizado às ${agora.atualizadoEm.substring(11)}',
                textAlign: TextAlign.center,
                style: tema.textTheme.bodySmall
                    ?.copyWith(color: tema.colorScheme.onSurfaceVariant),
              ),
            ),
        ],
      ),
    );
  }
}

// ===========================================================================
//  Aba 2 — Quarentena (pré-escuta + decisão)
// ===========================================================================

class _QuarentenaTab extends StatefulWidget {
  const _QuarentenaTab({required this.api});

  final OdApi api;

  @override
  State<_QuarentenaTab> createState() => _QuarentenaTabState();
}

class _QuarentenaTabState extends State<_QuarentenaTab> {
  AudioPlayer? _playerCriado;
  AudioPlayer get _player => _playerCriado ??= _criarPlayer();
  OdQuarentena? _dados;
  String? _erro;
  String? _aviso;
  bool _carregando = true;
  bool _ocupado = false;
  String _motivo = '';
  bool _maioresPrimeiro = false;
  String? _tocandoId;
  bool _baixando = false;

  @override
  void initState() {
    super.initState();
    _carregar();
  }

  AudioPlayer _criarPlayer() {
    final player = AudioPlayer();
    player.onPlayerComplete.listen((_) {
      if (mounted) setState(() => _tocandoId = null);
    });
    return player;
  }

  @override
  void dispose() {
    _playerCriado?.dispose();
    super.dispose();
  }

  Future<void> _carregar() async {
    setState(() => _carregando = true);
    try {
      final dados = await widget.api.getQuarentena(
        motivo: _motivo,
        ordenar: _maioresPrimeiro ? 'tamanho' : '',
      );
      if (!mounted) return;
      setState(() {
        _dados = dados;
        _erro = null;
        _carregando = false;
      });
    } on OdApiError catch (e) {
      if (!mounted) return;
      setState(() {
        _erro = e.message;
        _carregando = false;
      });
    }
  }

  void _filtrar(String motivo) {
    setState(() => _motivo = motivo);
    _carregar();
  }

  Future<void> _ouvir(OdFaixaQuarentena faixa) async {
    if (_tocandoId == faixa.id) {
      await _player.pause();
      setState(() => _tocandoId = null);
      return;
    }
    setState(() => _baixando = true);
    try {
      final Uint8List bytes = await widget.api.getQuarentenaAudio(faixa.id);
      await _player.setSource(BytesSource(bytes));
      await _player.resume();
      if (mounted) setState(() => _tocandoId = faixa.id);
    } on OdApiError catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(e.message)));
      }
    } finally {
      if (mounted) setState(() => _baixando = false);
    }
  }

  /// Toca a versão que já está no acervo (o `parece` do pareamento), para o
  /// dono comparar com a faixa da quarentena antes de aprovar/apagar.
  ///
  /// A pré-escuta da quarentena baixa a faixa COM credencial; esta usa
  /// `GET /api/radio/quarentena/acervo-audio?caminho=...`, que só serve
  /// caminho registrado no `acervo.db`. O caminho do acervo é a chave do
  /// player (`acervo:<caminho>`) para o botão saber que está tocando.
  Future<void> _ouvirAcervo(String caminho) async {
    final chave = 'acervo:$caminho';
    if (_tocandoId == chave) {
      await _player.pause();
      setState(() => _tocandoId = null);
      return;
    }
    setState(() => _baixando = true);
    try {
      final Uint8List bytes = await widget.api.getAcervoAudio(caminho);
      await _player.setSource(BytesSource(bytes));
      await _player.resume();
      if (mounted) setState(() => _tocandoId = chave);
    } on OdApiError catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(e.message)));
      }
    } finally {
      if (mounted) setState(() => _baixando = false);
    }
  }

  /// Um parecido só toca direto; vários abrem a escolha (o pareamento pode
  /// devolver até 3 originais e o dono decide qual é o certo).
  Future<void> _escolherAcervo(List<String> caminhos) async {
    if (caminhos.length == 1) {
      await _ouvirAcervo(caminhos.first);
      return;
    }
    final escolhido = await showModalBottomSheet<String>(
      context: context,
      builder: (context) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const ListTile(
              dense: true,
              title: Text('Qual original do acervo ouvir?'),
            ),
            for (final caminho in caminhos)
              ListTile(
                leading: const Icon(Icons.play_circle),
                title: Text(caminho.split('/').last),
                subtitle: Text(caminho),
                onTap: () => Navigator.pop(context, caminho),
              ),
          ],
        ),
      ),
    );
    if (escolhido != null) await _ouvirAcervo(escolhido);
  }

  Future<void> _executar(Future<OdQuarentena> Function() acao) async {
    setState(() => _ocupado = true);
    try {
      final dados = await acao();
      if (!mounted) return;
      setState(() {
        _dados = dados;
        _aviso = null;
      });
      // Só para o player que já existe: criar um aqui (só para parar) abriria
      // o plugin de áudio à toa e prendia a tela em "ocupado".
      await _playerCriado?.stop();
      if (mounted) setState(() => _tocandoId = null);
    } on OdApiError catch (e) {
      if (mounted) {
        setState(() => _aviso = e.message);
      }
    } finally {
      if (mounted) setState(() => _ocupado = false);
    }
  }

  Future<void> _aprovar(OdFaixaQuarentena faixa) async {
    final genero = await _pedirTexto(
      titulo: 'Aprovar faixa',
      rotulo: 'Gênero (ex.: Gospel, Rock)',
      inicial: '',
      textoOk: 'Aprovar',
    );
    if (genero == null) return;
    await _executar(() => widget.api.aprovarQuarentena(faixa.id, genero: genero));
  }

  Future<void> _corrigir(OdFaixaQuarentena faixa) async {
    final artista = await _pedirTexto(
      titulo: 'Corrigir cantor',
      rotulo: 'Artista',
      inicial: faixa.artista,
      textoOk: 'Salvar',
    );
    if (artista == null) return;
    final titulo = await _pedirTexto(
      titulo: 'Corrigir título',
      rotulo: 'Título',
      inicial: faixa.titulo,
      textoOk: 'Salvar',
    );
    if (titulo == null) return;
    await _executar(
      () => widget.api.editarQuarentena(faixa.id, artista: artista, titulo: titulo),
    );
  }

  Future<void> _apagar(OdFaixaQuarentena faixa) async {
    final confirmou = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Apagar a faixa?'),
        content: Text(
          '${faixa.nomeExibido}\n\nIsso apaga o arquivo da quarentena. '
          'Não vai para o acervo.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Cancelar'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Apagar'),
          ),
        ],
      ),
    );
    if (confirmou != true) return;
    await _executar(() => widget.api.apagarQuarentena(faixa.id));
  }

  Future<String?> _pedirTexto({
    required String titulo,
    required String rotulo,
    required String inicial,
    required String textoOk,
  }) =>
      showDialog<String>(
        context: context,
        builder: (_) => _DialogoTexto(
          titulo: titulo,
          rotulo: rotulo,
          inicial: inicial,
          textoOk: textoOk,
        ),
      );

  @override
  Widget build(BuildContext context) {
    final dados = _dados;
    final tema = Theme.of(context);
    if (_carregando && dados == null) {
      return const Center(child: CircularProgressIndicator());
    }
    if (dados == null) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(_erro ?? 'Quarentena indisponível.'),
              const SizedBox(height: 12),
              FilledButton(onPressed: _carregar, child: const Text('Tentar de novo')),
            ],
          ),
        ),
      );
    }
    return Column(
      children: [
        if (_aviso != null)
          MaterialBanner(
            content: Text(_aviso!),
            actions: [
              TextButton(
                onPressed: () => setState(() => _aviso = null),
                child: const Text('Fechar'),
              ),
            ],
          ),
        if (_ocupado) const LinearProgressIndicator(minHeight: 2),
        SizedBox(
          height: 48,
          child: ListView(
            scrollDirection: Axis.horizontal,
            padding: const EdgeInsets.symmetric(horizontal: 12),
            children: [
              Padding(
                padding: const EdgeInsets.only(right: 8, top: 8, bottom: 8),
                child: ChoiceChip(
                  label: Text('Todas (${dados.total})'),
                  selected: _motivo.isEmpty,
                  onSelected: (_) => _filtrar(''),
                ),
              ),
              for (final m in dados.motivos)
                if (m.total > 0)
                  Padding(
                    padding: const EdgeInsets.only(right: 8, top: 8, bottom: 8),
                    child: ChoiceChip(
                      label: Text('${m.rotulo} (${m.total})'),
                      selected: _motivo == m.chave,
                      onSelected: (_) => _filtrar(m.chave),
                    ),
                  ),
            ],
          ),
        ),
        Row(
          children: [
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 12),
              child: Text(
                '${dados.totalFiltrado} de ${dados.total}',
                style: tema.textTheme.bodySmall,
              ),
            ),
            const Spacer(),
            FilterChip(
              label: const Text('Maiores primeiro'),
              selected: _maioresPrimeiro,
              onSelected: (valor) {
                setState(() => _maioresPrimeiro = valor);
                _carregar();
              },
            ),
            const SizedBox(width: 12),
          ],
        ),
        Expanded(
          child: RefreshIndicator(
            onRefresh: _carregar,
            child: dados.faixas.isEmpty
                ? ListView(
                    children: const [
                      Padding(
                        padding: EdgeInsets.all(32),
                        child: Text(
                          'Nada por aqui neste filtro.',
                          textAlign: TextAlign.center,
                        ),
                      ),
                    ],
                  )
                : ListView.separated(
                    itemCount: dados.faixas.length,
                    separatorBuilder: (_, __) => const Divider(height: 1),
                    itemBuilder: (context, indice) {
                      final faixa = dados.faixas[indice];
                      final tocando = _tocandoId == faixa.id;
                      return ListTile(
                        leading: IconButton(
                          tooltip: tocando ? 'Pausar' : 'Ouvir',
                          icon: _baixando && !tocando
                              ? const SizedBox(
                                  width: 20,
                                  height: 20,
                                  child: CircularProgressIndicator(strokeWidth: 2),
                                )
                              : Icon(tocando
                                  ? Icons.pause_circle
                                  : Icons.play_circle),
                          onPressed: _ocupado ? null : () => _ouvir(faixa),
                        ),
                        title: Text(
                          faixa.nomeExibido,
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                        ),
                        subtitle: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(faixa.detalhe),
                            if (faixa.parece.isNotEmpty)
                              TextButton.icon(
                                style: TextButton.styleFrom(
                                  padding: EdgeInsets.zero,
                                  minimumSize: const Size(0, 32),
                                  tapTargetSize:
                                      MaterialTapTargetSize.shrinkWrap,
                                ),
                                onPressed: _ocupado || _baixando
                                    ? null
                                    : () => _escolherAcervo(faixa.parece),
                                icon: Icon(
                                  faixa.parece.any((c) =>
                                          _tocandoId == 'acervo:$c')
                                      ? Icons.pause_circle_outline
                                      : Icons.compare_arrows,
                                  size: 18,
                                ),
                                label: Text(
                                  faixa.parece.length == 1
                                      ? 'Ouvir original do acervo'
                                      : 'Ouvir originais do acervo '
                                          '(${faixa.parece.length})',
                                ),
                              ),
                          ],
                        ),
                        trailing: PopupMenuButton<String>(
                          enabled: !_ocupado,
                          onSelected: (acao) {
                            switch (acao) {
                              case 'aprovar':
                                _aprovar(faixa);
                              case 'corrigir':
                                _corrigir(faixa);
                              case 'apagar':
                                _apagar(faixa);
                            }
                          },
                          itemBuilder: (_) => const [
                            PopupMenuItem(
                              value: 'aprovar',
                              child: Text('Aprovar (entra no acervo)'),
                            ),
                            PopupMenuItem(
                              value: 'corrigir',
                              child: Text('Corrigir artista/título'),
                            ),
                            PopupMenuItem(
                              value: 'apagar',
                              child: Text('Apagar…'),
                            ),
                          ],
                        ),
                      );
                    },
                  ),
          ),
        ),
      ],
    );
  }
}

/// Diálogo de um campo só (gênero para aprovar, artista/título para corrigir).
///
/// É um StatefulWidget porque o `TextEditingController` precisa viver até o
/// fim da animação de saída: descartá-lo assim que `showDialog` retorna
/// derruba a árvore em "used after being disposed".
class _DialogoTexto extends StatefulWidget {
  const _DialogoTexto({
    required this.titulo,
    required this.rotulo,
    required this.inicial,
    required this.textoOk,
  });

  final String titulo;
  final String rotulo;
  final String inicial;
  final String textoOk;

  @override
  State<_DialogoTexto> createState() => _DialogoTextoState();
}

class _DialogoTextoState extends State<_DialogoTexto> {
  late final TextEditingController _controle =
      TextEditingController(text: widget.inicial);

  @override
  void dispose() {
    _controle.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: Text(widget.titulo),
      content: TextField(
        controller: _controle,
        autofocus: true,
        decoration: InputDecoration(labelText: widget.rotulo),
        onSubmitted: (valor) => Navigator.pop(context, valor.trim()),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context),
          child: const Text('Cancelar'),
        ),
        FilledButton(
          onPressed: () => Navigator.pop(context, _controle.text.trim()),
          child: Text(widget.textoOk),
        ),
      ],
    );
  }
}
