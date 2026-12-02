import 'dart:async';

import 'package:flutter/material.dart';

import '../services/od_api.dart';

/// Marketplace de plugins no celular (pedido do dono, 02/12: levar as opções
/// do site para o app).
///
/// Mesmo catálogo de `site/marketplace.html`: busca, filtro por categoria e
/// tag, instalar/desinstalar, detalhes com avaliações e envio de avaliação
/// (1 a 5 estrelas + texto). O catálogo é de plugins **assinados** (Ed25519):
/// publicar continua sendo ato do dono no painel, não do celular.
///
/// A tela é empurrada pelo card do Painel (não é aba): o rodapé já tem nove
/// destinos e isto é ferramenta de dono, como a Curadoria.
class MarketplaceScreen extends StatefulWidget {
  const MarketplaceScreen({super.key, required this.api});

  final OdApi api;

  @override
  State<MarketplaceScreen> createState() => _MarketplaceScreenState();
}

class _MarketplaceScreenState extends State<MarketplaceScreen> {
  final TextEditingController _busca = TextEditingController();
  Timer? _debounce;

  OdMarketplaceCatalogo? _catalogo;
  Set<String> _instalados = {};
  String? _erro;
  bool _carregando = true;
  bool _ocupado = false;
  String _categoria = '';
  String _tag = '';

  @override
  void initState() {
    super.initState();
    _carregar();
  }

  @override
  void dispose() {
    _debounce?.cancel();
    _busca.dispose();
    super.dispose();
  }

  Future<void> _carregar() async {
    setState(() => _carregando = true);
    try {
      final catalogo = await widget.api.getMarketplaceCatalogo(
        categoria: _categoria,
        tag: _tag,
        busca: _busca.text.trim(),
      );
      final instalados = await widget.api.getPluginsInstalados();
      if (!mounted) return;
      setState(() {
        _catalogo = catalogo;
        _instalados = instalados;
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

  void _buscarComEspera(String _) {
    _debounce?.cancel();
    _debounce = Timer(const Duration(milliseconds: 350), _carregar);
  }

  Future<void> _alternar(OdPlugin plugin) async {
    final instalado = _instalados.contains(plugin.id);
    setState(() => _ocupado = true);
    try {
      if (instalado) {
        await widget.api.desinstalarPlugin(plugin.id);
      } else {
        await widget.api.instalarPlugin(plugin.id);
      }
      if (!mounted) return;
      setState(() {
        if (instalado) {
          _instalados.remove(plugin.id);
        } else {
          _instalados.add(plugin.id);
        }
      });
      _avisar(instalado ? 'Plugin removido.' : 'Plugin instalado.');
    } on OdApiError catch (e) {
      if (mounted) _avisar(e.message, erro: true);
    } finally {
      if (mounted) setState(() => _ocupado = false);
    }
  }

  void _avisar(String texto, {bool erro = false}) {
    final tema = Theme.of(context);
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(texto),
        backgroundColor: erro ? tema.colorScheme.errorContainer : null,
      ),
    );
  }

  Future<void> _abrirDetalhes(OdPlugin plugin) async {
    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (_) => _DetalhesPlugin(
        api: widget.api,
        plugin: plugin,
        instalado: _instalados.contains(plugin.id),
        aoAlternar: () => _alternar(plugin),
        aoAvaliar: _carregar,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final tema = Theme.of(context);
    final catalogo = _catalogo;
    return Scaffold(
      appBar: AppBar(
        title: const Text('Marketplace'),
        actions: [
          IconButton(
            tooltip: 'Atualizar',
            onPressed: _carregando ? null : _carregar,
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 12, 16, 8),
            child: TextField(
              controller: _busca,
              onChanged: _buscarComEspera,
              onSubmitted: (_) => _carregar(),
              decoration: InputDecoration(
                prefixIcon: const Icon(Icons.search),
                labelText: 'Buscar plugin',
                border: const OutlineInputBorder(),
                suffixIcon: _busca.text.isEmpty
                    ? null
                    : IconButton(
                        tooltip: 'Limpar',
                        icon: const Icon(Icons.clear),
                        onPressed: () {
                          _busca.clear();
                          _carregar();
                        },
                      ),
              ),
            ),
          ),
          if (catalogo != null &&
              (catalogo.categorias.isNotEmpty || catalogo.tags.isNotEmpty))
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16),
              child: Row(
                children: [
                  Expanded(
                    child: DropdownButtonFormField<String>(
                      initialValue: _categoria.isEmpty ? null : _categoria,
                      isExpanded: true,
                      decoration: const InputDecoration(
                        labelText: 'Categoria',
                        isDense: true,
                      ),
                      items: [
                        const DropdownMenuItem(value: '', child: Text('Todas')),
                        for (final c in catalogo.categorias)
                          DropdownMenuItem(value: c, child: Text(c)),
                      ],
                      onChanged: (valor) {
                        setState(() => _categoria = valor ?? '');
                        _carregar();
                      },
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: DropdownButtonFormField<String>(
                      initialValue: _tag.isEmpty ? null : _tag,
                      isExpanded: true,
                      decoration: const InputDecoration(
                        labelText: 'Tag',
                        isDense: true,
                      ),
                      items: [
                        const DropdownMenuItem(value: '', child: Text('Todas')),
                        for (final t in catalogo.tags)
                          DropdownMenuItem(value: t, child: Text(t)),
                      ],
                      onChanged: (valor) {
                        setState(() => _tag = valor ?? '');
                        _carregar();
                      },
                    ),
                  ),
                ],
              ),
            ),
          if (_ocupado) const LinearProgressIndicator(minHeight: 2),
          Expanded(child: _corpo(tema, catalogo)),
        ],
      ),
    );
  }

  Widget _corpo(ThemeData tema, OdMarketplaceCatalogo? catalogo) {
    if (_carregando && catalogo == null) {
      return const Center(child: CircularProgressIndicator());
    }
    if (catalogo == null) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(Icons.storefront_outlined,
                  size: 48, color: tema.colorScheme.onSurfaceVariant),
              const SizedBox(height: 12),
              Text(
                _erro ?? 'Marketplace indisponível.',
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
    if (catalogo.plugins.isEmpty) {
      return RefreshIndicator(
        onRefresh: _carregar,
        child: ListView(
          children: const [
            Padding(
              padding: EdgeInsets.all(32),
              child: Column(
                children: [
                  Icon(Icons.extension_off_outlined, size: 44),
                  SizedBox(height: 12),
                  Text(
                    'Nenhum plugin publicado ainda.',
                    textAlign: TextAlign.center,
                  ),
                  SizedBox(height: 8),
                  Text(
                    'O catálogo só aceita plugin assinado (Ed25519) — a '
                    'publicação é feita no painel do servidor.',
                    textAlign: TextAlign.center,
                  ),
                ],
              ),
            ),
          ],
        ),
      );
    }
    return RefreshIndicator(
      onRefresh: _carregar,
      child: ListView.separated(
        padding: const EdgeInsets.all(12),
        itemCount: catalogo.plugins.length,
        separatorBuilder: (_, __) => const SizedBox(height: 8),
        itemBuilder: (context, indice) {
          final plugin = catalogo.plugins[indice];
          final instalado = _instalados.contains(plugin.id);
          return Card(
            child: InkWell(
              borderRadius: BorderRadius.circular(12),
              onTap: () => _abrirDetalhes(plugin),
              child: Padding(
                padding: const EdgeInsets.all(14),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Expanded(
                          child: Text(
                            plugin.nome,
                            style: tema.textTheme.titleMedium,
                          ),
                        ),
                        Text(
                          'v${plugin.versao}',
                          style: tema.textTheme.bodySmall?.copyWith(
                            color: tema.colorScheme.onSurfaceVariant,
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 2),
                    Text(
                      plugin.categoria.isEmpty ? 'geral' : plugin.categoria,
                      style: tema.textTheme.labelSmall?.copyWith(
                        color: tema.colorScheme.primary,
                      ),
                    ),
                    const SizedBox(height: 6),
                    Text(
                      plugin.descricao,
                      maxLines: 3,
                      overflow: TextOverflow.ellipsis,
                      style: tema.textTheme.bodySmall,
                    ),
                    if (plugin.tags.isNotEmpty) ...[
                      const SizedBox(height: 8),
                      Wrap(
                        spacing: 6,
                        runSpacing: 4,
                        children: [
                          for (final t in plugin.tags.take(5))
                            Chip(
                              label: Text(t),
                              visualDensity: VisualDensity.compact,
                              materialTapTargetSize:
                                  MaterialTapTargetSize.shrinkWrap,
                            ),
                        ],
                      ),
                    ],
                    const SizedBox(height: 8),
                    Row(
                      children: [
                        TextButton(
                          onPressed: _ocupado ? null : () => _alternar(plugin),
                          child: Text(
                            instalado ? 'Desinstalar' : 'Instalar',
                          ),
                        ),
                        const SizedBox(width: 4),
                        TextButton(
                          onPressed: () => _abrirDetalhes(plugin),
                          child: const Text('Detalhes'),
                        ),
                        const Spacer(),
                        if (!plugin.assinaturaValida)
                          const Tooltip(
                            message: 'Assinatura inválida',
                            child: Icon(Icons.gpp_bad_outlined, size: 18),
                          ),
                      ],
                    ),
                  ],
                ),
              ),
            ),
          );
        },
      ),
    );
  }
}

/// Folha de detalhes: autor, tags, avaliações e formulário de avaliação.
class _DetalhesPlugin extends StatefulWidget {
  const _DetalhesPlugin({
    required this.api,
    required this.plugin,
    required this.instalado,
    required this.aoAlternar,
    required this.aoAvaliar,
  });

  final OdApi api;
  final OdPlugin plugin;
  final bool instalado;
  final Future<void> Function() aoAlternar;
  final Future<void> Function() aoAvaliar;

  @override
  State<_DetalhesPlugin> createState() => _DetalhesPluginState();
}

class _DetalhesPluginState extends State<_DetalhesPlugin> {
  final TextEditingController _texto = TextEditingController();
  OdPluginReviews? _avaliacoes;
  int _estrelas = 5;
  bool _enviando = false;
  String? _erro;

  @override
  void initState() {
    super.initState();
    _carregarAvaliacoes();
  }

  @override
  void dispose() {
    _texto.dispose();
    super.dispose();
  }

  Future<void> _carregarAvaliacoes() async {
    try {
      final dados = await widget.api.getPluginReviews(widget.plugin.id);
      if (mounted) setState(() => _avaliacoes = dados);
    } on OdApiError catch (e) {
      if (mounted) setState(() => _erro = e.message);
    }
  }

  Future<void> _enviar() async {
    setState(() => _enviando = true);
    try {
      await widget.api.avaliarPlugin(
        widget.plugin.id,
        estrelas: _estrelas,
        texto: _texto.text.trim(),
      );
      if (!mounted) return;
      _texto.clear();
      await _carregarAvaliacoes();
      await widget.aoAvaliar();
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Avaliação enviada.')),
        );
      }
    } on OdApiError catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(e.message)));
      }
    } finally {
      if (mounted) setState(() => _enviando = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final tema = Theme.of(context);
    final plugin = widget.plugin;
    final avaliacoes = _avaliacoes;
    return Padding(
      padding: EdgeInsets.only(
        left: 20,
        right: 20,
        bottom: MediaQuery.of(context).viewInsets.bottom + 20,
      ),
      child: SingleChildScrollView(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(plugin.nome, style: tema.textTheme.titleLarge),
            const SizedBox(height: 2),
            Text(
              'v${plugin.versao} · ${plugin.id}',
              style: tema.textTheme.bodySmall
                  ?.copyWith(color: tema.colorScheme.onSurfaceVariant),
            ),
            if (plugin.autor.isNotEmpty) ...[
              const SizedBox(height: 4),
              Text('por ${plugin.autor}', style: tema.textTheme.bodySmall),
            ],
            const SizedBox(height: 12),
            Text(plugin.descricao, style: tema.textTheme.bodyMedium),
            if (plugin.tags.isNotEmpty) ...[
              const SizedBox(height: 10),
              Wrap(
                spacing: 6,
                runSpacing: 4,
                children: [
                  for (final t in plugin.tags)
                    Chip(
                      label: Text(t),
                      visualDensity: VisualDensity.compact,
                    ),
                ],
              ),
            ],
            const SizedBox(height: 12),
            FilledButton.icon(
              onPressed: widget.aoAlternar,
              icon: Icon(widget.instalado
                  ? Icons.delete_outline
                  : Icons.download),
              label: Text(widget.instalado ? 'Desinstalar' : 'Instalar'),
            ),
            const Divider(height: 28),
            Row(
              children: [
                Text('Avaliações', style: tema.textTheme.titleSmall),
                const Spacer(),
                if (avaliacoes != null)
                  Text(
                    '${_estrelasTexto(avaliacoes.media)} '
                    '(${avaliacoes.total})',
                    style: tema.textTheme.bodySmall,
                  ),
              ],
            ),
            const SizedBox(height: 8),
            if (_erro != null)
              Text(_erro!, style: TextStyle(color: tema.colorScheme.error))
            else if (avaliacoes == null)
              const Padding(
                padding: EdgeInsets.symmetric(vertical: 8),
                child: LinearProgressIndicator(minHeight: 2),
              )
            else if (avaliacoes.reviews.isEmpty)
              Text(
                'Nenhuma avaliação ainda.',
                style: tema.textTheme.bodySmall,
              )
            else
              for (final r in avaliacoes.reviews)
                ListTile(
                  dense: true,
                  contentPadding: EdgeInsets.zero,
                  title: Text(r.usuario),
                  subtitle: Text(
                    r.texto.isEmpty ? '(sem comentário)' : r.texto,
                  ),
                  trailing: Text(_estrelasTexto(r.estrelas.toDouble())),
                ),
            const Divider(height: 24),
            Text('Avaliar este plugin', style: tema.textTheme.titleSmall),
            Row(
              children: [
                for (var estrela = 1; estrela <= 5; estrela++)
                  IconButton(
                    tooltip: '$estrela estrela(s)',
                    onPressed: _enviando
                        ? null
                        : () => setState(() => _estrelas = estrela),
                    icon: Icon(
                      estrela <= _estrelas ? Icons.star : Icons.star_border,
                      color: tema.colorScheme.primary,
                    ),
                  ),
              ],
            ),
            TextField(
              controller: _texto,
              maxLines: 2,
              decoration: const InputDecoration(
                labelText: 'Comentário (opcional)',
                border: OutlineInputBorder(),
              ),
            ),
            const SizedBox(height: 10),
            SizedBox(
              width: double.infinity,
              child: FilledButton.tonal(
                onPressed: _enviando ? null : _enviar,
                child: Text(_enviando ? 'Enviando…' : 'Enviar avaliação'),
              ),
            ),
          ],
        ),
      ),
    );
  }

  static String _estrelasTexto(double media) {
    final cheias = media.round().clamp(0, 5);
    return '⭐' * cheias + '☆' * (5 - cheias);
  }
}
