/// OmegaDrakon • TESTES — Tela "Rádio" (02/12)
///
/// Pedido do dono: as opções da rádio do site no celular, com o player que
/// resolve o PC sem som — ouvir as faixas da quarentena uma por vez e decidir
/// ali (aprovar com gênero, corrigir artista/título, apagar com confirmação).
///
/// O que este teste prova, sem tocar no plugin de áudio (o player só nasce
/// quando alguém manda tocar):
/// - a aba "Ao vivo" lê `/api/radio/agora` e mostra música, curiosidade,
///   próxima e últimas;
/// - a aba "Quarentena" lê `/api/radio/quarentena` e mostra a contagem real;
/// - o chip de motivo refaz a consulta com `?motivo=`;
/// - "Maiores primeiro" manda `?ordenar=tamanho`;
/// - aprovar pede o gênero e manda `POST /aprovar` com `id` + `genero`;
/// - apagar pede confirmação e manda `confirmar: true`;
/// - 403 vira mensagem clara (só o dono mexe).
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
      'ultimas': [
        {'hora': '11:16', 'nome': 'Adriana Calcanhotto - Fico Assim sem Você'},
      ],
      'ouvintes': 0,
      'ao_vivo': false,
      'atualizado_em': '2026-12-02T11:23:37',
    };

Map<String, dynamic> _quarentena({String filtro = ''}) =>
    {
      'ok': true,
      'total': 30,
      'total_filtrado': filtro.isEmpty ? 30 : 23,
      'filtro': filtro,
      'ordenar': '',
      'motivos': [
        {'chave': 'duplicada', 'rotulo': 'Cópia exata', 'total': 5},
        {'chave': 'parecida', 'rotulo': 'Parecida', 'total': 23},
        {'chave': 'sem_original', 'rotulo': 'Sem original', 'total': 2},
        {'chave': 'qualidade', 'rotulo': 'Qualidade', 'total': 0},
      ],
      'faixas': [
        {
          'id': 'revisar/parecidas/Ana - Sol.mp3',
          'pasta': 'revisar',
          'pasta_rotulo': 'Revisar',
          'nome': 'Ana - Sol',
          'arquivo': 'Ana - Sol.mp3',
          'artista': 'Ana',
          'titulo': 'Sol',
          'bytes': 11534336,
          'mb': 11.0,
          'motivo': 'parecida com uma do acervo',
          'motivo_rotulo': 'Parecida com uma do acervo',
          'motivo_chave': 'parecida',
          'parece': [
            {'caminho': 'acervo/Gospel/Ana - Sol.mp3'},
          ],
        },
      ],
    };

OdApi _api({required List<String> chamadas, int status = 200}) => OdApi(
      baseUrl: 'http://od.test:8000',
      apiKey: 'od_dono',
      client: MockClient((request) async {
        chamadas.add('${request.method} ${request.url.path}${request.url.query.isEmpty ? '' : '?${request.url.query}'} ${request.body}');
        if (status != 200) {
          return _json({'ok': false, 'error': 'acesso_negado'}, status);
        }
        if (request.url.path == '/api/radio/agora') return _json(_agora());
        if (request.url.path == '/api/radio/quarentena') {
          return _json(_quarentena(filtro: request.url.queryParameters['motivo'] ?? ''));
        }
        return _json(_quarentena());
      }),
    );

Widget _tela(OdApi api) => MaterialApp(home: Scaffold(body: RadioScreen(api: api)));

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  setUp(() => SharedPreferences.setMockInitialValues({}));

  testWidgets('aba Ao vivo mostra música, curiosidade e últimas', (tester) async {
    tester.view.physicalSize = const Size(1200, 2400);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.reset);

    final chamadas = <String>[];
    await tester.pumpWidget(_tela(_api(chamadas: chamadas)));
    await tester.pumpAndSettle();

    expect(chamadas.single, startsWith('GET /api/radio/agora'));
    expect(find.text('Ministério Avivah — Maranata'), findsOneWidget);
    expect(find.textContaining('volta de Cristo'), findsOneWidget);
    expect(find.text('Alicia Castillo — Mi Única Virtud'), findsOneWidget);
    expect(find.text('Adriana Calcanhotto - Fico Assim sem Você'), findsOneWidget);
    expect(find.text('Ouvir ao vivo'), findsOneWidget);
  });

  testWidgets('aba Quarentena mostra a fila e filtra por motivo', (tester) async {
    tester.view.physicalSize = const Size(1200, 2400);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.reset);

    final chamadas = <String>[];
    await tester.pumpWidget(_tela(_api(chamadas: chamadas)));
    await tester.pumpAndSettle();

    await tester.tap(find.text('Quarentena'));
    await tester.pumpAndSettle();

    expect(find.text('30 de 30'), findsOneWidget);
    expect(find.text('Ana — Sol'), findsOneWidget);
    expect(find.textContaining('11.0 MB'), findsOneWidget);
    expect(find.textContaining('já no acervo'), findsOneWidget);
    // Comparação antes de decidir (pedido do dono, 02/12): o botão usa o
    // caminho do `parece` para tocar a versão que já está no acervo.
    expect(find.text('Ouvir original do acervo'), findsOneWidget);
    expect(find.text('Todas (30)'), findsOneWidget);
    expect(find.text('Parecida (23)'), findsOneWidget);

    await tester.tap(find.text('Parecida (23)'));
    await tester.pumpAndSettle();

    final ultima = chamadas.last;
    expect(ultima, contains('GET /api/radio/quarentena'));
    expect(ultima, contains('motivo=parecida'));
    expect(find.text('23 de 30'), findsOneWidget);
  });

  testWidgets('maiores primeiro manda ordenar=tamanho', (tester) async {
    tester.view.physicalSize = const Size(1200, 2400);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.reset);

    final chamadas = <String>[];
    await tester.pumpWidget(_tela(_api(chamadas: chamadas)));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Quarentena'));
    await tester.pumpAndSettle();

    await tester.tap(find.text('Maiores primeiro'));
    await tester.pumpAndSettle();

    expect(chamadas.last, contains('ordenar=tamanho'));
  });

  testWidgets('aprovar pede gênero e manda id + genero', (tester) async {
    tester.view.physicalSize = const Size(1200, 2400);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.reset);

    final chamadas = <String>[];
    await tester.pumpWidget(_tela(_api(chamadas: chamadas)));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Quarentena'));
    await tester.pumpAndSettle();

    await tester.tap(find.byIcon(Icons.more_vert).first);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Aprovar (entra no acervo)'));
    await tester.pumpAndSettle();

    expect(find.text('Aprovar faixa'), findsOneWidget);
    await tester.enterText(find.byType(TextField), 'Gospel');
    await tester.tap(find.text('Aprovar'));
    await tester.pumpAndSettle();

    final post = chamadas.last;
    expect(post, startsWith('POST /api/radio/quarentena/aprovar'));
    expect(post, contains('Ana - Sol.mp3'));
    expect(post, contains('Gospel'));
  });

  testWidgets('apagar pede confirmação e manda confirmar true', (tester) async {
    tester.view.physicalSize = const Size(1200, 2400);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.reset);

    final chamadas = <String>[];
    await tester.pumpWidget(_tela(_api(chamadas: chamadas)));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Quarentena'));
    await tester.pumpAndSettle();

    await tester.tap(find.byIcon(Icons.more_vert).first);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Apagar…'));
    await tester.pumpAndSettle();

    expect(find.text('Apagar a faixa?'), findsOneWidget);
    await tester.tap(find.text('Apagar'));
    await tester.pumpAndSettle();

    final post = chamadas.last;
    expect(post, startsWith('POST /api/radio/quarentena/apagar'));
    expect(post, contains('"confirmar":true'));
  });

  testWidgets('403 explica que só o dono revê a quarentena', (tester) async {
    tester.view.physicalSize = const Size(1200, 2400);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.reset);

    final chamadas = <String>[];
    await tester.pumpWidget(_tela(_api(chamadas: chamadas, status: 403)));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Quarentena'));
    await tester.pumpAndSettle();

    expect(find.text('Só o dono pode rever a quarentena.'), findsOneWidget);
    expect(find.text('Tentar de novo'), findsOneWidget);
  });
}
