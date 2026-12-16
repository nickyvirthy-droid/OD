/// OmegaDrakon • testes da tela **Conteúdo do site** (02/12).
///
/// Prova o contrato revisto em 02/12: cada página vira uma URL
/// `{base}/site/<arquivo>` e abre no leitor in-app (WebView), empurrado pela
/// tela de conteúdo. O WebView em si não é instanciado no teste — a injeção
/// `abrirPagina` prova a URL e a navegação sem depender do plugin nativo.
library;

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:omegadrakon/screens/conteudo_screen.dart';
import 'package:omegadrakon/services/od_api.dart';

OdApi _api() => OdApi(
      baseUrl: 'http://od.test:8000/',
      apiKey: 'od_dono',
      client: MockClient((_) async => http.Response('{}', 200)),
    );

void main() {
  testWidgets('lista as seções e as páginas de leitura', (tester) async {
    tester.view.physicalSize = const Size(1200, 2400);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.reset);
    await tester.pumpWidget(
      MaterialApp(
        home: ConteudoScreen(api: _api(), abrirPagina: (_, __, ___) {}),
      ),
    );

    // 16/12/2026: Legado é administrativo e não público — saiu do app.
    expect(find.text('A marca'), findsNothing);
    expect(find.text('Legado Omega Drakon'), findsNothing);
    expect(find.text('Ecossistema'), findsOneWidget);
    expect(find.text('Pessoas, história e mapa'), findsOneWidget);
    expect(find.text('Avatares da Plêiade'), findsOneWidget);
    expect(find.text('ProtoMaps — mapa offline'), findsOneWidget);
  });

  testWidgets('tocar numa página monta a URL do site para o leitor in-app',
      (tester) async {
    tester.view.physicalSize = const Size(1200, 2400);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.reset);
    final abertas = <Uri>[];
    await tester.pumpWidget(
      MaterialApp(
        home: ConteudoScreen(
          api: _api(),
          abrirPagina: (_, uri, __) => abertas.add(uri),
        ),
      ),
    );

    await tester.tap(find.text('Avatares da Plêiade'));
    await tester.pumpAndSettle();

    // baseUrl com barra final não pode virar `//site/`.
    expect(abertas.single.toString(), 'http://od.test:8000/site/avatares.html');
  });
}
