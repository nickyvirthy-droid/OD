/// OmegaDrakon • TELA — mapa nativo MapLibre (nº 7, 31/12/2026)
///
/// Pedido do dono: concluir o item 7 com o mapa nativo MapLibre, no lugar
/// do ProtoMaps abrindo em webview (`site/protomaps.html`).
///
/// O estilo vem do servidor (`GET /api/mapa/estilo`): com o
/// `site/maps/brasil.pmtiles` local o modo é **offline** (tiles vetoriais
/// ProtoMaps; o MapLibre Native fala `pmtiles://` desde o Android 11.8) e
/// o visual é o mesmo do site (Preto Profundo #0A0A0A / Azul Elétrico
/// #0088FF). Sem o arquivo, o servidor devolve o raster OSM (**online**).
/// O marcador é a casa (mesmo CASA do site).
library;

import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:maplibre_gl/maplibre_gl.dart';
import 'package:url_launcher/url_launcher.dart';

import '../services/od_api.dart';

/// Localização real da casa (o mesmo CASA do `site/protomaps.html`):
/// Rua General Osório, 640 — Vila Carmem, Presidente Venceslau/SP, CEP
/// 19407-018 (entre as ruas Operários e São Bento). Coordenada do CNEFE
/// 2022 do IBGE (endereço "RUA GENERAL OSORIO, 640", CEP 19407018).
const LatLng kCasaLatLng = LatLng(-21.869759, -51.851196);

/// Centro/zoom do mapa online de reserva (igual ao `protomaps.html`).
const LatLng kBrasilLatLng = LatLng(-20.5, -51.2);

/// Injetável nos testes: substitui o `MapLibreMap` (platform view nativa).
typedef MapaNativoBuilder = Widget Function(
  BuildContext context,
  OdMapaEstilo estilo,
);

class MapaScreen extends StatefulWidget {
  const MapaScreen({
    super.key,
    required this.api,
    this.construirMapa,
    this.abrirNavegador,
  });

  final OdApi api;

  /// Nos testes o mapa nativo (platform view) é trocado por um widget
  /// simples; em produção fica null e o `MapLibreMap` é usado.
  final MapaNativoBuilder? construirMapa;

  /// Injetável nos testes; sem ele, abre o navegador externo.
  final Future<void> Function(Uri)? abrirNavegador;

  @override
  State<MapaScreen> createState() => _MapaScreenState();
}

class _MapaScreenState extends State<MapaScreen> {
  bool _carregando = true;
  String? _erro;
  OdMapaEstilo? _estilo;

  MapLibreMapController? _controller;
  bool _marcadorAdicionado = false;

  @override
  void initState() {
    super.initState();
    _carregar();
  }

  Future<void> _carregar() async {
    setState(() {
      _carregando = true;
      _erro = null;
    });
    try {
      final estilo = await widget.api.getMapaEstilo();
      if (!mounted) return;
      setState(() {
        _estilo = estilo;
        _controller = null;
        _marcadorAdicionado = false;
        _carregando = false;
      });
    } on OdApiError catch (e) {
      if (!mounted) return;
      setState(() {
        _erro = e.message;
        _carregando = false;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _erro = 'Não consegui carregar o mapa. Verifique a conexão.';
        _carregando = false;
      });
    }
  }

  Uri get _uriPaginaMapa {
    final base = widget.api.baseUrl.replaceFirst(RegExp(r'/+$'), '');
    return Uri.parse('$base/site/protomaps.html');
  }

  Future<void> _abrirNoNavegador() async {
    final uri = _uriPaginaMapa;
    try {
      if (widget.abrirNavegador != null) {
        await widget.abrirNavegador!(uri);
        return;
      }
      final ok = await launchUrl(uri, mode: LaunchMode.externalApplication);
      if (!ok && mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Não consegui abrir o navegador.')),
        );
      }
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Não consegui abrir o navegador.')),
        );
      }
    }
  }

  void _aoCriarMapa(MapLibreMapController controller) {
    _controller = controller;
  }

  Future<void> _aoCarregarEstilo() async {
    final controller = _controller;
    if (controller == null || _marcadorAdicionado) return;
    _marcadorAdicionado = true;
    try {
      await controller.addCircle(
        const CircleOptions(
          geometry: kCasaLatLng,
          circleColor: '#0088FF',
          circleRadius: 8,
          circleOpacity: 0.95,
          circleStrokeColor: '#0A0A0A',
          circleStrokeWidth: 2,
        ),
      );
      await controller.addSymbol(
        const SymbolOptions(
          geometry: kCasaLatLng,
          textField: 'Casa',
          textSize: 12,
          textColor: '#0088FF',
          textHaloColor: '#0A0A0A',
          textHaloWidth: 1.5,
          textOffset: Offset(0, 1.4),
        ),
      );
    } catch (_) {
      // O marcador é enfeite: o mapa continua utilizável sem ele.
    }
  }

  Future<void> _voltarParaCasa() async {
    final controller = _controller;
    if (controller == null) return;
    try {
      await controller.animateCamera(
        CameraUpdate.newLatLngZoom(kCasaLatLng, 13),
      );
    } catch (_) {
      // Sem mapa nativo (teste) ou controlador descartado: nada a fazer.
    }
  }

  Future<void> _zoom(bool dentro) async {
    final controller = _controller;
    if (controller == null) return;
    try {
      await controller.animateCamera(
        dentro ? CameraUpdate.zoomIn() : CameraUpdate.zoomOut(),
      );
    } catch (_) {
      // idem
    }
  }

  Widget _mapaNativo(OdMapaEstilo estilo) {
    final offline = estilo.offline;
    return MapLibreMap(
      key: ValueKey('mapa-${estilo.modo}'),
      styleString: jsonEncode(estilo.estilo),
      initialCameraPosition: CameraPosition(
        target: offline ? kCasaLatLng : kBrasilLatLng,
        zoom: offline ? 11 : 4,
      ),
      compassEnabled: true,
      myLocationEnabled: false,
      logoEnabled: false,
      attributionEnabled: true,
      attributionButtonColor: const Color(0xFF0088FF),
      onMapCreated: _aoCriarMapa,
      onStyleLoadedCallback: _aoCarregarEstilo,
    );
  }

  @override
  Widget build(BuildContext context) {
    final tema = Theme.of(context);
    return Scaffold(
      appBar: AppBar(
        title: const Text('Mapa'),
        actions: [
          IconButton(
            icon: const Icon(Icons.open_in_browser),
            tooltip: 'Abrir no navegador',
            onPressed: _abrirNoNavegador,
          ),
          IconButton(
            icon: const Icon(Icons.refresh),
            tooltip: 'Recarregar',
            onPressed: _carregar,
          ),
        ],
      ),
      body: _construirCorpo(tema),
    );
  }

  Widget _construirCorpo(ThemeData tema) {
    if (_carregando) {
      return const Center(child: CircularProgressIndicator());
    }
    final erro = _erro;
    if (erro != null || _estilo == null) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(Icons.map_outlined, size: 56, color: tema.colorScheme.primary),
              const SizedBox(height: 12),
              Text(
                erro ?? 'Não consegui carregar o mapa.',
                textAlign: TextAlign.center,
                style: tema.textTheme.bodyMedium,
              ),
              const SizedBox(height: 16),
              FilledButton.icon(
                icon: const Icon(Icons.refresh),
                label: const Text('Tentar de novo'),
                onPressed: _carregar,
              ),
              const SizedBox(height: 8),
              TextButton(
                onPressed: _abrirNoNavegador,
                child: const Text('Abrir ProtoMaps no navegador'),
              ),
            ],
          ),
        ),
      );
    }
    final estilo = _estilo!;
    return Stack(
      children: [
        Positioned.fill(
          child: widget.construirMapa?.call(context, estilo) ??
              _mapaNativo(estilo),
        ),
        Positioned(
          left: 12,
          top: 12,
          child: SafeArea(
            child: Card(
              margin: EdgeInsets.zero,
              color: tema.colorScheme.surface.withValues(alpha: 0.9),
              child: Padding(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(
                      Icons.circle,
                      size: 10,
                      color: estilo.offline
                          ? tema.colorScheme.primary
                          : tema.colorScheme.tertiary,
                    ),
                    const SizedBox(width: 6),
                    Text(estilo.modoRotulo, style: tema.textTheme.bodySmall),
                  ],
                ),
              ),
            ),
          ),
        ),
        Positioned(
          right: 12,
          bottom: 56,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              FloatingActionButton.small(
                heroTag: 'mapa-casa',
                tooltip: 'Voltar à casa',
                onPressed: _voltarParaCasa,
                child: const Icon(Icons.my_location),
              ),
              const SizedBox(height: 8),
              FloatingActionButton.small(
                heroTag: 'mapa-zoom-in',
                tooltip: 'Aumentar zoom',
                onPressed: () => _zoom(true),
                child: const Icon(Icons.add),
              ),
              const SizedBox(height: 8),
              FloatingActionButton.small(
                heroTag: 'mapa-zoom-out',
                tooltip: 'Diminuir zoom',
                onPressed: () => _zoom(false),
                child: const Icon(Icons.remove),
              ),
            ],
          ),
        ),
      ],
    );
  }
}
