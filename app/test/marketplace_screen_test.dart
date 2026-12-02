/// OmegaDrakon • TESTES — Tela "Marketplace" (02/12)
///
/// Pedido do dono: levar as opções do site para o app. O Marketplace do site
/// tem catálogo assinado, instalar/desinstalar e avaliações — aqui provamos
/// que a tela lê o contrato real (`/admin/marketplace/*`), filtra, instala,
/// desinstala, envia avaliação e explica o 503 (servidor sem serviço) em vez
/// de mentir que o catálogo está vazio.
library;

import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:omegadrakon/screens/marketplace_screen.dart';
import 'package:omegadrakon/services/od_api.dart';
import 'package:shared_preferences/shared_preferences.dart';

http.Response _json(Object body, [int status = 200]) => http.Response(
      jsonEncode(body),
      status,
      headers: {'content-type': 'application/json; charset=utf-8'},
    );

Map<String, dynamic> _catalogo({List<String> ids = const ['util.alpha']}) => {
      'ok': true,
      'plugins': [
        for (final id in ids)
          {
            'id': id,
            'nome': id == 'util.alpha' ? 'Resumo de links' : 'Outro plugin',
            'versao': '1.2.0',
            'descricao': 'Transforma links em resumo com três linhas.',
            'autor': 'Alex Projeti',
            'categoria': 'texto',
            'tags': ['links', 'resumo'],
            'assinatura_valida': true,
          },
      ],
      'categorias': ['texto'],
      'tags': ['links', 'resumo'],
    };

OdApi _api({
  required List<String> chamadas,
  int status = 200,
  Set<String> instalados = const {},
}) =>
    OdApi(
      baseUrl: 'http://od.test:8000',
      apiKey: 'od_dono',
      client: MockClient((request) async {
        chamadas.add('${request.method} ${request.url.path}'
            '${request.url.query.isEmpty ? '' : '?${request.url.query}'}'
            ' ${request.body}');
        if (status != 200) {
          return _json({'ok': false, 'error': 'marketplace_indisponivel'}, status);
        }
        final caminho = request.url.path;
        if (caminho == '/admin/marketplace/catalogo') {
          return _json(_catalogo());
        }
        if (caminho == '/admin/marketplace/instalados') {
          return _json({
            'ok': true,
            'instalados': [
              for (final id in instalados) {'id': id},
            ],
          });
        }
        if (caminho.endsWith('/reviews/media/util.alpha')) {
          return _json({'ok': true, 'media': 4.0, 'total': 1});
        }
        if (caminho.endsWith('/reviews/util.alpha')) {
          if (request.method == 'POST') return _json({'ok': true});
          return _json({
            'ok': true,
            'reviews': [
              {
                'usuario': 'alex',
                'estrelas': 4,
                'texto': 'Funciona bem.',
                'ts': 1796220000,
              },
            ],
          });
        }
        return _json({'ok': true});
      }),
    );

Widget _tela(OdApi api) => MaterialApp(home: MarketplaceScreen(api: api));

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  setUp(() => SharedPreferences.setMockInitialValues({}));

  testWidgets('lista o catálogo e marca o que já está instalado',
      (tester) async {
    tester.view.physicalSize = const Size(1200, 2400);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.reset);

    final chamadas = <String>[];
    await tester.pumpWidget(_tela(_api(chamadas: chamadas)));
    await tester.pumpAndSettle();

    expect(chamadas.first, startsWith('GET /admin/marketplace/catalogo'));
    expect(find.text('Resumo de links'), findsOneWidget);
    expect(find.text('v1.2.0'), findsOneWidget);
    expect(find.text('Transforma links em resumo com três linhas.'),
        findsOneWidget);
    expect(find.text('Instalar'), findsOneWidget);
  });

  testWidgets('já instalado mostra Desinstalar e a chamada DESINSTALA',
      (tester) async {
    tester.view.physicalSize = const Size(1200, 2400);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.reset);

    final chamadas = <String>[];
    await tester.pumpWidget(_tela(
      _api(chamadas: chamadas, instalados: {'util.alpha'}),
    ));
    await tester.pumpAndSettle();

    expect(find.text('Desinstalar'), findsOneWidget);
    await tester.tap(find.text('Desinstalar'));
    await tester.pumpAndSettle();

    expect(
      chamadas.any((c) => c.startsWith(
          'POST /admin/marketplace/desinstalar/util.alpha')),
      isTrue,
    );
    expect(find.text('Desinstalar'), findsNothing);
  });

  testWidgets('busca refaz a consulta com ?query=', (tester) async {
    tester.view.physicalSize = const Size(1200, 2400);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.reset);

    final chamadas = <String>[];
    await tester.pumpWidget(_tela(_api(chamadas: chamadas)));
    await tester.pumpAndSettle();

    await tester.enterText(find.byType(TextField), 'links');
    await tester.pump(const Duration(milliseconds: 400));
    await tester.pumpAndSettle();

    expect(
      chamadas.where((c) => c.startsWith('GET /admin/marketplace/catalogo')),
      contains(startsWith('GET /admin/marketplace/catalogo?query=links')),
    );
  });

  testWidgets('detalhes mostram avaliações e enviam 5 estrelas',
      (tester) async {
    tester.view.physicalSize = const Size(1200, 2400);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.reset);

    final chamadas = <String>[];
    await tester.pumpWidget(_tela(_api(chamadas: chamadas)));
    await tester.pumpAndSettle();

    await tester.tap(find.text('Detalhes'));
    await tester.pumpAndSettle();

    expect(find.text('Funciona bem.'), findsOneWidget);
    expect(find.text('Avaliar este plugin'), findsOneWidget);

    await tester.enterText(find.widgetWithText(TextField, 'Comentário (opcional)'),
        'Muito bom');
    await tester.tap(find.text('Enviar avaliação'));
    await tester.pumpAndSettle();

    final post = chamadas.lastWhere((c) => c.startsWith('POST'));
    expect(post, startsWith('POST /admin/marketplace/reviews/util.alpha'));
    expect(post, contains('"estrelas":5'));
    expect(post, contains('Muito bom'));
  });

  testWidgets('503 explica que o servidor está sem o serviço',
      (tester) async {
    tester.view.physicalSize = const Size(1200, 2400);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.reset);

    final chamadas = <String>[];
    await tester.pumpWidget(_tela(_api(chamadas: chamadas, status: 503)));
    await tester.pumpAndSettle();

    expect(find.text('Marketplace indisponível no servidor.'), findsOneWidget);
    expect(find.text('Tentar de novo'), findsOneWidget);
  });

  testWidgets('catálogo vazio explica a assinatura Ed25519', (tester) async {
    tester.view.physicalSize = const Size(1200, 2400);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.reset);

    final chamadas = <String>[];
    final api = OdApi(
      baseUrl: 'http://od.test:8000',
      apiKey: 'od_dono',
      client: MockClient((request) async {
        chamadas.add(request.url.path);
        if (request.url.path.endsWith('/instalados')) {
          return _json({'ok': true, 'instalados': []});
        }
        return _json(_catalogo(ids: const []));
      }),
    );
    await tester.pumpWidget(_tela(api));
    await tester.pumpAndSettle();

    expect(find.text('Nenhum plugin publicado ainda.'), findsOneWidget);
    expect(find.textContaining('Ed25519'), findsOneWidget);
  });
}
