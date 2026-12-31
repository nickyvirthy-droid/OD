import 'package:flutter/material.dart';

import '../services/od_api.dart';

/// Aba **Área do ouvinte** da tela Rádio (nº 7, ordem do dono 31/12: opção A
/// do estudo — a página `/radio-pro` do site levada ao app).
///
/// É a mesma página do site, nativa, com as mesmas rotas:
/// - `GET /api/radio/pro/dados` — tocando agora, letra do ar, catálogo do
///   acervo (busca `?q=`) e os meus últimos pedidos;
/// - `GET /api/radio/pro/traducao` — a lista paralela da letra, sob demanda;
/// - `POST /api/radio/pro/pedido` — pedir música do catálogo OU por link do
///   YouTube, com recado opcional para a locutora.
///
/// Só funciona com conta: sem sessão o servidor responde 401 e a aba mostra
/// o aviso para entrar pela aba Config.
class RadioOuvinteTab extends StatefulWidget {
  const RadioOuvinteTab({super.key, required this.api});

  final OdApi api;

  @override
  State<RadioOuvinteTab> createState() => _RadioOuvinteTabState();
}

class _RadioOuvinteTabState extends State<RadioOuvinteTab> {
  final TextEditingController _busca = TextEditingController();
  final TextEditingController _link = TextEditingController();
  final TextEditingController _recado = TextEditingController();

  OdRadioOuvinte? _dados;
  OdRadioTraducao? _traducao;
  String? _erro;
  String? _avisoPedido;
  bool _carregando = true;
  bool _enviando = false;
  bool _traduzindo = false;
  String? _selecionada;

  @override
  void initState() {
    super.initState();
    _carregar();
  }

  @override
  void dispose() {
    _busca.dispose();
    _link.dispose();
    _recado.dispose();
    super.dispose();
  }

  Future<void> _carregar({String? termo}) async {
    final q = termo ?? _busca.text;
    setState(() {
      _carregando = true;
      _erro = null;
    });
    try {
      final dados = await widget.api.getRadioOuvinte(busca: q);
      if (!mounted) return;
      setState(() {
        _dados = dados;
        _erro = null;
        _carregando = false;
        // A seleção só vale se a música continua no catálogo devolvido.
        if (_selecionada != null &&
            !dados.catalogo.any((m) => m.caminho == _selecionada)) {
          _selecionada = null;
        }
        // Música do ar mudou: a tradução antiga não vale mais.
        if (_traducao != null) _traducao = null;
      });
    } on OdApiError catch (e) {
      if (!mounted) return;
      setState(() {
        _erro = e.message;
        _carregando = false;
      });
    }
  }

  Future<void> _traduzir() async {
    if (_traduzindo) return;
    setState(() => _traduzindo = true);
    try {
      final trad = await widget.api.getRadioTraducao();
      if (mounted) setState(() => _traducao = trad);
    } on OdApiError catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(e.message)));
      }
    } finally {
      if (mounted) setState(() => _traduzindo = false);
    }
  }

  Future<void> _enviarPedido() async {
    if (_enviando) return;
    final link = _link.text.trim();
    final caminho = _selecionada ?? '';
    if (caminho.isEmpty && link.isEmpty) {
      setState(() =>
          _avisoPedido = 'Escolha uma música ou cole um link do YouTube.');
      return;
    }
    setState(() {
      _enviando = true;
      _avisoPedido = 'Enviando…';
    });
    try {
      final resposta = await widget.api.pedirMusica(
        caminho: link.isEmpty ? caminho : '',
        link: link,
        recado: _recado.text,
      );
      if (!mounted) return;
      setState(() {
        _avisoPedido = resposta.mensagem;
        _dados = _dados == null
            ? _dados
            : OdRadioOuvinte(
                usuario: _dados!.usuario,
                agora: _dados!.agora,
                letra: _dados!.letra,
                catalogo: _dados!.catalogo,
                pedidos: resposta.pedidos,
              );
        _link.clear();
        _recado.clear();
      });
    } on OdApiError catch (e) {
      if (mounted) setState(() => _avisoPedido = e.message);
    } finally {
      if (mounted) setState(() => _enviando = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final tema = Theme.of(context);
    if (_carregando && _dados == null) {
      return const Center(child: CircularProgressIndicator());
    }
    final dados = _dados;
    if (dados == null) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(
                _erro ?? 'Área do ouvinte indisponível.',
                textAlign: TextAlign.center,
              ),
              const SizedBox(height: 12),
              FilledButton(
                onPressed: _carregar,
                child: const Text('Tentar de novo'),
              ),
            ],
          ),
        ),
      );
    }

    final agora = dados.agora;
    final letra = dados.letra;
    return RefreshIndicator(
      onRefresh: () => _carregar(),
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('Tocando agora', style: tema.textTheme.labelLarge),
                  const SizedBox(height: 6),
                  Text(
                    agora.nome.isEmpty ? 'Nada tocando no momento' : agora.nome,
                    style: tema.textTheme.titleMedium,
                  ),
                  if (agora.curiosidade.isNotEmpty) ...[
                    const SizedBox(height: 6),
                    Text(
                      agora.curiosidade,
                      style: tema.textTheme.bodySmall?.copyWith(
                        color: tema.colorScheme.onSurfaceVariant,
                      ),
                    ),
                  ],
                  if (agora.proximaNome.isNotEmpty) ...[
                    const SizedBox(height: 6),
                    Text('Próxima: ${agora.proximaNome}'),
                  ],
                  const SizedBox(height: 4),
                  Text(
                    '${agora.ouvintes} ouvinte(s) agora',
                    style: tema.textTheme.bodySmall?.copyWith(
                      color: tema.colorScheme.onSurfaceVariant,
                    ),
                  ),
                ],
              ),
            ),
          ),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('Letra da música', style: tema.textTheme.labelLarge),
                  const SizedBox(height: 8),
                  if (letra.ok) ...[
                    SelectableText(
                      letra.letra,
                      style: tema.textTheme.bodyMedium,
                    ),
                    const SizedBox(height: 8),
                    if (_traduzindo)
                      const LinearProgressIndicator(minHeight: 2)
                    else
                      OutlinedButton.icon(
                        onPressed: _traduzir,
                        icon: const Icon(Icons.translate),
                        label: Text(
                          _traducao == null ? 'Traduzir letra' : 'Traduzir de novo',
                        ),
                      ),
                    if (_traducao != null) ...[
                      const SizedBox(height: 12),
                      if (_traducao!.ok && _traducao!.texto.isNotEmpty) ...[
                        Text('Tradução', style: tema.textTheme.labelLarge),
                        const SizedBox(height: 6),
                        SelectableText(
                          _traducao!.texto,
                          style: tema.textTheme.bodyMedium,
                        ),
                      ] else
                        Text(
                          switch (_traducao!.motivo) {
                            'ja_em_portugues' =>
                              'A letra já está em português.',
                            'letra_longa' =>
                              'Letra longa demais para traduzir agora.',
                            _ => 'Tradução indisponível no momento.',
                          },
                          style: tema.textTheme.bodySmall,
                        ),
                    ],
                  ] else
                    Text(letra.mensagem, style: tema.textTheme.bodySmall),
                ],
              ),
            ),
          ),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('Pedir uma música', style: tema.textTheme.labelLarge),
                  const SizedBox(height: 6),
                  Text(
                    'Escolha entre as músicas do servidor ou cole o link de um '
                    'vídeo ou lista do YouTube. O recado é opcional (até 200 '
                    'caracteres) — a locutora lê antes de tocar.',
                    style: tema.textTheme.bodySmall?.copyWith(
                      color: tema.colorScheme.onSurfaceVariant,
                    ),
                  ),
                  const SizedBox(height: 10),
                  Row(
                    children: [
                      Expanded(
                        child: TextField(
                          controller: _busca,
                          decoration: const InputDecoration(
                            labelText: 'Buscar por artista ou música',
                            isDense: true,
                          ),
                          onSubmitted: (valor) => _carregar(termo: valor),
                        ),
                      ),
                      const SizedBox(width: 8),
                      FilledButton.tonal(
                        onPressed: _carregando ? null : () => _carregar(),
                        child: const Text('Buscar'),
                      ),
                    ],
                  ),
                  const SizedBox(height: 8),
                  if (dados.catalogo.isEmpty)
                    Padding(
                      padding: const EdgeInsets.symmetric(vertical: 8),
                      child: Text(
                        'Nenhuma música encontrada.',
                        style: tema.textTheme.bodySmall,
                      ),
                    )
                  else
                    ConstrainedBox(
                      constraints: const BoxConstraints(maxHeight: 260),
                      child: ListView.builder(
                        shrinkWrap: true,
                        itemCount: dados.catalogo.length,
                        itemBuilder: (context, indice) {
                          final musica = dados.catalogo[indice];
                          final escolhida =
                              _selecionada == musica.caminho;
                          return ListTile(
                            dense: true,
                            contentPadding: EdgeInsets.zero,
                            leading: Icon(
                              escolhida
                                  ? Icons.radio_button_checked
                                  : Icons.radio_button_off,
                              size: 20,
                            ),
                            title: Text(musica.nome),
                            subtitle: musica.genero.isEmpty
                                ? null
                                : Text(musica.genero),
                            selected: escolhida,
                            onTap: () => setState(() =>
                                _selecionada =
                                    escolhida ? null : musica.caminho),
                          );
                        },
                      ),
                    ),
                  const SizedBox(height: 8),
                  TextField(
                    controller: _link,
                    maxLength: 500,
                    decoration: const InputDecoration(
                      labelText: '…ou cole o link do YouTube (vídeo ou playlist)',
                      isDense: true,
                    ),
                  ),
                  TextField(
                    controller: _recado,
                    maxLength: 200,
                    decoration: const InputDecoration(
                      labelText: 'Recado para a locutora (opcional)',
                      isDense: true,
                    ),
                  ),
                  const SizedBox(height: 8),
                  Row(
                    children: [
                      FilledButton.icon(
                        onPressed: _enviando ? null : _enviarPedido,
                        icon: _enviando
                            ? const SizedBox(
                                width: 16,
                                height: 16,
                                child: CircularProgressIndicator(strokeWidth: 2),
                              )
                            : const Icon(Icons.send),
                        label: const Text('Enviar pedido'),
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Text(
                          _avisoPedido ?? '',
                          style: tema.textTheme.bodySmall,
                        ),
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ),
          if (dados.pedidos.isNotEmpty)
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'Seus últimos pedidos',
                      style: tema.textTheme.labelLarge,
                    ),
                    const SizedBox(height: 6),
                    for (final p in dados.pedidos)
                      Padding(
                        padding: const EdgeInsets.symmetric(vertical: 3),
                        child: Text('• ${p.resumo}'),
                      ),
                  ],
                ),
              ),
            ),
        ],
      ),
    );
  }
}
