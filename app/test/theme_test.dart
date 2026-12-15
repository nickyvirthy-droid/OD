import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:omegadrakon/services/od_api.dart';
import 'package:omegadrakon/tema.dart';

/// Tema FIXO ESCURO (15/12/2026) — o ciclo claro/escuro foi removido do app,
/// igual ao site e ao painel (12/12). O que este arquivo trava:
///
/// 1. as **5 cores canônicas** são exatamente as do `cores_sistema.md`;
/// 2. o `ThemeData` é escuro e pinta fundo/superfície/texto com elas;
/// 3. o contrato de `/profile/preferences` continua existindo no cliente
///    (o app não escolhe mais tema, mas a rota do servidor é a mesma).

http.Response jsonResponse(Object body, {int status = 200}) => http.Response(
      jsonEncode(body),
      status,
      headers: {'content-type': 'application/json; charset=utf-8'},
    );

OdApi apiWith(MockClient client) =>
    OdApi(baseUrl: 'http://od.test:8000', client: client);

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  group('Tema fixo — cores canônicas', () {
    test('as 5 canônicas são as do manual', () {
      expect(OdCores.preto, const Color(0xFF0A0A0A));
      expect(OdCores.azul, const Color(0xFF0088FF));
      expect(OdCores.grafite, const Color(0xFF2C2C2C));
      expect(OdCores.branco, const Color(0xFFF2F2F2));
      expect(OdCores.vermelho, const Color(0xFFFF0000));
      // Secundária do sistema (Verde Sistema): um verde só.
      expect(OdCores.sucesso, const Color(0xFF00D47E));
    });

    test('o ThemeData é escuro e usa as cores do sistema', () {
      final tema = temaOd();
      expect(tema.useMaterial3, isTrue);
      expect(tema.brightness, Brightness.dark);
      expect(tema.scaffoldBackgroundColor, OdCores.preto);
      expect(tema.canvasColor, OdCores.preto);
      expect(tema.dividerColor, OdCores.grafite);
      expect(tema.colorScheme.brightness, Brightness.dark);
      expect(tema.colorScheme.primary, OdCores.azul);
      expect(tema.colorScheme.surface, OdCores.preto);
      expect(tema.colorScheme.onSurface, OdCores.branco);
      expect(tema.colorScheme.error, OdCores.vermelho);
      expect(tema.colorScheme.surfaceContainer, OdCores.bg3);
    });

    testWidgets('MaterialApp com o tema pinta o Scaffold de Preto Profundo',
        (tester) async {
      await tester.pumpWidget(MaterialApp(
        theme: temaOd(),
        home: const Scaffold(body: Text('ok')),
      ));

      final ctx = tester.element(find.text('ok'));
      final theme = Theme.of(ctx);
      expect(theme.brightness, Brightness.dark);
      expect(theme.scaffoldBackgroundColor, OdCores.preto);

      final scaffold = tester.widget<Scaffold>(find.byType(Scaffold));
      expect(scaffold.backgroundColor ?? theme.scaffoldBackgroundColor,
          OdCores.preto);
    });
  });

  group('OdApi — preferências', () {
    test('getPreferences devolve o mapa do servidor', () async {
      final api = apiWith(MockClient((request) async {
        expect(request.method, 'GET');
        expect(request.url.path, '/profile/preferences');
        return jsonResponse({
          'ok': true,
          'preferences': {'theme': 'light'},
        });
      }));
      expect(await api.getPreferences(), {'theme': 'light'});
    });

    test('setPreferences envia o tema e devolve o resultado', () async {
      final api = apiWith(MockClient((request) async {
        expect(request.method, 'PUT');
        expect(jsonDecode(request.body), {'theme': 'dark'});
        return jsonResponse({'ok': true, 'preferences': {'theme': 'dark'}});
      }));
      expect(await api.setPreferences(theme: 'dark'), {'theme': 'dark'});
    });

    test('valor recusado pelo servidor vira OdApiError com o motivo',
        () async {
      final api = apiWith(MockClient((_) async => jsonResponse(
            {'ok': false, 'error': 'valor inválido para theme: roxo'},
            status: 400,
          )));
      expect(
        () => api.setPreferences(theme: 'roxo'),
        throwsA(isA<OdApiError>()
            .having((e) => e.message, 'message', contains('theme'))),
      );
    });
  });
}
