/// OmegaDrakon • TESTES — aba "Área do ouvinte" da tela Rádio (nº 7, 31/12)
///
/// Pedido do dono: a página `/radio-pro` do site no app, nativa, com as
/// mesmas rotas:
/// - `GET /api/radio/pro/dados` — tocando agora, letra, catálogo e pedidos;
/// - `GET /api/radio/pro/traducao` — tradução da letra sob demanda;
/// - `POST /api/radio/pro/pedido` — pedido por caminho do acervo ou link.
///
/// O que este teste prova:
/// - a aba lê `/api/radio/pro/dados` e mostra a letra e o catálogo;
/// - a busca refaz a consulta com `?q=`;
/// - "Traduzir letra" chama `/api/radio/pro/traducao` e mostra o texto;
/// - pedir música do catálogo manda `caminho` + `recado`;
/// - pedir por link manda `link`;
/// - 409 de música repetida vira a mensagem do site;
/// - 401 explica que é preciso entrar pela aba Config.
library;

import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:omegadrakon/screens/radio_screen.dart';
import 'package:omegadrakon/services/od_api.dart';
import 'package:shared_preferences/shared_preferences.dart';

http.Response _json(Object body, [int status = 200]) => http.Response(
      jsonEncode(body),
      status,
      headers: {'content-type': 'application/json; charset=utf-8'},
    );

Map<String, dynamic> _agora() => {
      'ok': true,
      'tocando': {
        'artista': 'Ministério Avivah',
        'titulo': 'Maranata',
        'curiosidade': 'Hino congregacional sobre a volta de Cristo.',
      },
      'proxima': {'artista': 'Alicia Castillo', 'titulo': 'Mi Única Virtud'},
      'ultimas': [],
      'ouvintes': 2,
      'ao_vivo': false,
      'atualizado_em': '2026-12-31T08:00:00',
    };

Map<String, dynamic> _dados({String q = ''}) => {
      'ok': true,
      'usuario': 'ouvinte',
      'agora': _agora(),
      'letra': {
        'ok': true,
        'letra': 'Linha 1 da letra\nLinha 2 da letra',
        'fonte': 'lyrics.ovh',
        'cache': false,
      },
      'catalogo': q.isEmpty
          ? [
              {
                'caminho': 'acervo/Gospel/Ministério Avivah - Maranata.mp3',
                'artista': 'Ministério Avivah',
                'titulo': 'Maranata',
                'genero': 'Gospel',
              },
              {
                'caminho': 'acervo/Rock/Alicia Castillo - Mi Única Virtud.mp3',
                'artista': 'Alicia Castillo',
                'titulo': 'Mi Única Virtud',
                'genero': 'Rock',
              },
            ]
          : [
              {
                'caminho': 'acervo/Rock/Alicia Castillo - Mi Única Virtud.mp3',
                'artista': 'Alicia Castillo',
                'titulo': 'Mi Única Virtud',
                'genero': 'Rock',
              },
            ],
      'pedidos': [
        {
          'artista': 'Ministério Avivah',
          'titulo': 'Maranata',
          'status': 'na_fila',
          'motivo': '',
          'recado': '',
          'link': '',
        },
      ],
    };

OdApi _api({
  required List<String> chamadas,
  int dadosStatus = 200,
  int pedidoStatus = 201,
  Map<String, dynamic>? pedidoCorpo,
}) =>
    OdApi(
      baseUrl: 'http://od.test:8000',
      apiKey: 'od_dono',
      client: MockClient((request) async {
        chamadas.add(
            '${request.method} ${request.url.path}'
            '${request.url.query.isEmpty ? '' : '?${request.url.query}'}'
            ' ${request.body}');
        if (request.url.path == '/api/radio/agora') return _json(_agora());
        if (request.url.path == '/api/radio/quarentena') {
          return _json({
            'ok': true,
            'total': 0,
            'total_filtrado': 0,
            'filtro': '',
            'ordenar': '',
            'motivos': [],
            'faixas': [],
          });
        }
        if (request.url.path == '/api/radio/pro/dados') {
          if (dadosStatus != 200) {
            return _json({'ok': false, 'error': 'login_necessario'}, dadosStatus);
          }
          return _json(_dados(q: request.url.queryParameters['q'] ?? ''));
        }
        if (request.url.path == '/api/radio/pro/traducao') {
          return _json({
            'ok': true,
            'artista': 'Ministério Avivah',
            'titulo': 'Maranata',
            'traducao': {'ok': true, 'texto': 'Line 1 of the lyrics'},
          });
        }
        if (request.url.path == '/api/radio/pro/pedido') {
          if (pedidoStatus != 201) {
            return _json(
              pedidoCorpo ?? {'ok': false, 'error': 'musica_repetida'},
              pedidoStatus,
            );
          }
          return _json({
            'ok': true,
            'baixando': false,
            'fila': 'azuracast',
            'pedidos': [
              {
                'artista': 'Alicia Castillo',
                'titulo': 'Mi Única Virtud',
                'status': 'na_fila',
                'motivo': '',
                'recado': '',
                'link': '',
              },
            ],
          }, 201);
        }
        return _json({'ok': false}, 404);
      }),
    );

Widget _tela(OdApi api) => MaterialApp(home: Scaffold(body: RadioScreen(api: api)));

Future<void> _abrirOuvinte(WidgetTester tester, OdApi api) async {
  tester.view.physicalSize = const Size(1200, 2400);
  tester.view.devicePixelRatio = 1.0;
  addTearDown(tester.view.reset);
  await tester.pumpWidget(_tela(api));
  await tester.pumpAndSettle();
  await tester.ensureVisible(find.text('Ouvinte'));
  await tester.tap(find.text('Ouvinte'));
  await tester.pumpAndSettle();
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  setUp(() => SharedPreferences.setMockInitialValues({}));

  testWidgets('aba Ouvinte mostra letra, tocando agora e pedidos', (tester) async {
    final chamadas = <String>[];
    await _abrirOuvinte(tester, _api(chamadas: chamadas));

    expect(chamadas, contains(startsWith('GET /api/radio/pro/dados')));
    expect(find.text('Tocando agora'), findsOneWidget);
    expect(find.textContaining('Linha 1 da letra'), findsOneWidget);
    expect(find.textContaining('Seus últimos pedidos'), findsOneWidget);
    expect(find.textContaining('na fila ✓'), findsOneWidget);
    expect(find.text('Ministério Avivah — Maranata'), findsWidgets);
  });

  testWidgets('busca refaz a consulta com ?q=', (tester) async {
    final chamadas = <String>[];
    await _abrirOuvinte(tester, _api(chamadas: chamadas));

    await tester.enterText(
        find.widgetWithText(TextField, 'Buscar por artista ou música'), 'Alicia');
    await tester.tap(find.text('Buscar'));
    await tester.pumpAndSettle();

    expect(chamadas.last, contains('GET /api/radio/pro/dados?q=Alicia'));
    expect(find.text('Alicia Castillo — Mi Única Virtud'), findsWidgets);
  });

  testWidgets('traduzir letra chama /traducao e mostra o texto', (tester) async {
    final chamadas = <String>[];
    await _abrirOuvinte(tester, _api(chamadas: chamadas));

    await tester.tap(find.text('Traduzir letra'));
    await tester.pumpAndSettle();

    expect(chamadas.last, startsWith('GET /api/radio/pro/traducao'));
    expect(find.text('Line 1 of the lyrics'), findsOneWidget);
  });

  testWidgets('pedir música do catálogo manda caminho e recado', (tester) async {
    final chamadas = <String>[];
    await _abrirOuvinte(tester, _api(chamadas: chamadas));

    await tester.tap(find.text('Alicia Castillo — Mi Única Virtud').last);
    await tester.pumpAndSettle();
    await tester.enterText(
        find.widgetWithText(TextField, 'Recado para a locutora (opcional)'),
        'Para a Nicky');
    await tester.ensureVisible(find.text('Enviar pedido'));
    await tester.tap(find.text('Enviar pedido'));
    await tester.pumpAndSettle();

    final post = chamadas.last;
    expect(post, startsWith('POST /api/radio/pro/pedido'));
    expect(post, contains('acervo/Rock/Alicia Castillo - Mi Única Virtud.mp3'));
    expect(post, contains('Para a Nicky'));
    expect(find.textContaining('Pedido enviado para a fila'), findsOneWidget);
  });

  testWidgets('pedir por link manda link e não caminho', (tester) async {
    final chamadas = <String>[];
    await _abrirOuvinte(tester, _api(chamadas: chamadas));

    await tester.enterText(
        find.widgetWithText(TextField, '…ou cole o link do YouTube (vídeo ou playlist)'),
        'https://www.youtube.com/watch?v=abc123');
    await tester.ensureVisible(find.text('Enviar pedido'));
    await tester.tap(find.text('Enviar pedido'));
    await tester.pumpAndSettle();

    final post = chamadas.last;
    expect(post, startsWith('POST /api/radio/pro/pedido'));
    expect(post, contains('https://www.youtube.com/watch?v=abc123'));
    expect(post, isNot(contains('"caminho"')));
  });

  testWidgets('409 de música repetida vira a mensagem do site', (tester) async {
    final chamadas = <String>[];
    await _abrirOuvinte(tester,
        _api(chamadas: chamadas, pedidoStatus: 409));

    await tester.tap(find.text('Alicia Castillo — Mi Única Virtud').last);
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.text('Enviar pedido'));
    await tester.tap(find.text('Enviar pedido'));
    await tester.pumpAndSettle();

    expect(find.text('Essa música já está no servidor ou já foi pedida.'),
        findsOneWidget);
  });

  testWidgets('401 explica que é preciso entrar pela aba Config', (tester) async {
    final chamadas = <String>[];
    await _abrirOuvinte(tester,
        _api(chamadas: chamadas, dadosStatus: 401));

    expect(
      find.text('Entre com sua conta (aba Config) para usar a área do ouvinte.'),
      findsOneWidget,
    );
    expect(find.text('Tentar de novo'), findsOneWidget);
  });
}
