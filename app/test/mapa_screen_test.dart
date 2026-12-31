/// OmegaDrakon • TESTES — tela nativa do mapa MapLibre (nº 7, 31/12/2026)
///
/// Pedido do dono: concluir o item 7 com o mapa nativo MapLibre.
/// O que este teste prova:
/// - `GET /api/mapa/estilo` é lido pelo `OdApi` (modo, fonte e estilo);
/// - a tela mostra o mapa com o chip do modo (offline/online) e os
///   controles (voltar à casa, zoom, abrir no navegador);
/// - o botão "Abrir no navegador" aponta para `/site/protomaps.html`;
/// - erro do servidor mostra a mensagem e "Tentar de novo" refaz a chamada;
/// - o `MapLibreMap` nativo (platform view) é substituído por `construirMapa`
///   no teste — o widget real não é instanciado sem a plataforma Android.
library;

import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:omegadrakon/screens/mapa_screen.dart';
import 'package:omegadrakon/services/od_api.dart';

http.Response _json(Object body, [int status = 200]) => http.Response(
      jsonEncode(body),
      status,
      headers: {'content-type': 'application/json; charset=utf-8'},
    );

Map<String, dynamic> _estilo({String modo = 'offline', String fonte = 'pmtiles'}) => {
      'version': 8,
      'sources': {
        'protomaps': {
          'type': 'vector',
          'url': 'pmtiles://http://od.test:8000/site/maps/brasil.pmtiles',
        },
      },
      'layers': [
        {
          'id': 'background',
          'type': 'background',
          'paint': {'background-color': '#0A0A0A'},
        },
      ],
    };

Map<String, dynamic> _resposta({
  String modo = 'offline',
  String fonte = 'pmtiles',
}) =>
    {
      'ok': true,
      'modo': modo,
      'fonte': fonte,
      'estilo': _estilo(modo: modo, fonte: fonte),
    };

OdApi _api(Future<http.Response> Function(http.Request) handler) => OdApi(
      baseUrl: 'http://od.test:8000',
      apiKey: '',
      client: MockClient(handler),
    );

void main() {
  test('getMapaEstilo lê modo, fonte e estilo', () async {
    final api = _api((req) async {
      expect(req.url.path, '/api/mapa/estilo');
      return _json(_resposta());
    });
    final estilo = await api.getMapaEstilo();
    expect(estilo.offline, isTrue);
    expect(estilo.fonte, 'pmtiles');
    expect(estilo.modoRotulo, contains('Offline'));
    expect(estilo.estilo['version'], 8);
  });

  testWidgets('mostra o mapa nativo com chip de modo e controles',
      (tester) async {
    final api = _api((req) async => _json(_resposta()));
    await tester.pumpWidget(
      MaterialApp(
        home: MapaScreen(
          api: api,
          construirMapa: (_, estilo) => Text('mapa:${estilo.modo}'),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('mapa:offline'), findsOneWidget);
    expect(find.text('Offline — tiles ProtoMaps locais'), findsOneWidget);
    expect(find.byTooltip('Voltar à casa'), findsOneWidget);
    expect(find.byTooltip('Aumentar zoom'), findsOneWidget);
    expect(find.byTooltip('Diminuir zoom'), findsOneWidget);
    expect(find.byTooltip('Abrir no navegador'), findsOneWidget);

    // Botões de câmera não quebram sem o controlador nativo (teste).
    await tester.tap(find.byTooltip('Voltar à casa'));
    await tester.tap(find.byTooltip('Aumentar zoom'));
    await tester.pump();
  });

  testWidgets('modo online mostra o rótulo do raster OSM', (tester) async {
    final api = _api((req) async =>
        _json(_resposta(modo: 'online', fonte: 'osm')));
    await tester.pumpWidget(
      MaterialApp(
        home: MapaScreen(
          api: api,
          construirMapa: (_, estilo) => Text('mapa:${estilo.modo}'),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('mapa:online'), findsOneWidget);
    expect(find.text('Online — tiles OSM'), findsOneWidget);
  });

  testWidgets('erro mostra a mensagem e "Tentar de novo" refaz a chamada',
      (tester) async {
    var chamadas = 0;
    final api = _api((req) async {
      chamadas++;
      if (chamadas == 1) return _json({'ok': false}, 500);
      return _json(_resposta());
    });
    await tester.pumpWidget(
      MaterialApp(
        home: MapaScreen(
          api: api,
          construirMapa: (_, estilo) => Text('mapa:${estilo.modo}'),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Mapa indisponível (500).'), findsOneWidget);
    await tester.tap(find.text('Tentar de novo'));
    await tester.pumpAndSettle();

    expect(chamadas, 2);
    expect(find.text('mapa:offline'), findsOneWidget);
  });

  testWidgets('"Abrir no navegador" aponta para a página ProtoMaps do site',
      (tester) async {
    final api = _api((req) async => _json(_resposta()));
    final abertas = <Uri>[];
    await tester.pumpWidget(
      MaterialApp(
        home: MapaScreen(
          api: api,
          construirMapa: (_, estilo) => Text('mapa:${estilo.modo}'),
          abrirNavegador: (uri) async => abertas.add(uri),
        ),
      ),
    );
    await tester.pumpAndSettle();

    await tester.tap(find.byTooltip('Abrir no navegador'));
    await tester.pumpAndSettle();

    expect(abertas.single.toString(), 'http://od.test:8000/site/protomaps.html');
  });
}
