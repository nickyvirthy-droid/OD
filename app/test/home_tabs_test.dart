import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:omegadrakon/main.dart';
import 'package:omegadrakon/services/od_api.dart';
import 'package:shared_preferences/shared_preferences.dart';

http.Response _json(Object body, {int status = 200}) => http.Response(
      jsonEncode(body),
      status,
      headers: {'content-type': 'application/json; charset=utf-8'},
    );

/// OdApi com `/auth/me` devolvendo [role] (null = 401, sem sessão) e
/// o resto das chamadas respondendo o mínimo inofensivo — a tela
/// selecionada é Config, que só lê preferências.
OdApi _apiComPapel(String? role) => OdApi(
      baseUrl: 'http://od.test:8000',
      client: MockClient((request) async {
        if (request.url.path == '/auth/me') {
          if (role == null) {
            return _json({'error': 'sessão inválida'}, status: 401);
          }
          return _json({
            'ok': true,
            'user': {'id': 7, 'username': 'conta'},
            'role': role,
          });
        }
        if (request.url.path == '/executa') {
          return _json({
            'status': 'ok',
            'data': {
              'ok': true,
              'lights': <Map<String, dynamic>>[],
              'total': 0,
              'on': 0,
              'off': 0,
            },
          });
        }
        return _json({'ok': true});
      }),
    );

/// Rótulo de aba DENTRO da barra (evita falso positivo no corpo da tela).
Finder _label(String texto) => find.descendant(
      of: find.byType(NavigationBar),
      matching: find.text(texto),
    );

Future<void> _pumpHome(WidgetTester tester, OdApi api) async {
  tester.view.physicalSize = const Size(1200, 2400);
  tester.view.devicePixelRatio = 1.0;
  addTearDown(tester.view.reset);
  await tester.pumpWidget(MaterialApp(
    home: OdHome(
      api: api,
      initialTab: 'config',
      onSettingsSaved: () {},
    ),
  ));
  await tester.pumpAndSettle();
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  setUp(() => SharedPreferences.setMockInitialValues({}));

  group('OdHome — abas por papel (item "App por papel")', () {
    testWidgets('admin vê tudo: as 9 de sempre + Casa', (tester) async {
      await _pumpHome(tester, _apiComPapel('admin'));

      expect(_label('Chat'), findsOneWidget);
      expect(_label('Ações'), findsOneWidget);
      expect(_label('Painel'), findsOneWidget);
      expect(_label('Rádio'), findsOneWidget);
      expect(_label('Verificar'), findsOneWidget);
      expect(_label('Status'), findsOneWidget);
      expect(_label('Downloads'), findsOneWidget);
      expect(_label('Tarefas'), findsOneWidget);
      expect(_label('Casa'), findsOneWidget);
      expect(_label('Config'), findsOneWidget);
    });

    testWidgets('família vê Casa e não vê as abas de operação',
        (tester) async {
      await _pumpHome(tester, _apiComPapel('familia'));

      expect(_label('Casa'), findsOneWidget);
      expect(_label('Chat'), findsOneWidget);
      expect(_label('Painel'), findsOneWidget);
      expect(_label('Rádio'), findsOneWidget);
      expect(_label('Verificar'), findsOneWidget);
      expect(_label('Config'), findsOneWidget);
      // Operação é do dono (o servidor nega de qualquer forma — aqui é UX).
      expect(_label('Ações'), findsNothing);
      expect(_label('Status'), findsNothing);
      expect(_label('Downloads'), findsNothing);
      expect(_label('Tarefas'), findsNothing);
    });

    testWidgets('user comum não vê Casa (leitura + Config)', (tester) async {
      await _pumpHome(tester, _apiComPapel('user'));

      expect(_label('Chat'), findsOneWidget);
      expect(_label('Config'), findsOneWidget);
      expect(_label('Casa'), findsNothing);
      expect(_label('Ações'), findsNothing);
    });

    testWidgets('sem sessão (401) = modo avançado: só Chat e Config',
        (tester) async {
      await _pumpHome(tester, _apiComPapel(null));

      expect(_label('Chat'), findsOneWidget);
      expect(_label('Config'), findsOneWidget);
      expect(_label('Casa'), findsNothing);
      expect(_label('Ações'), findsNothing);
      expect(_label('Painel'), findsNothing);
    });

    testWidgets('papel fora do mapa cai no recorte de user (fail-safe)',
        (tester) async {
      await _pumpHome(tester, _apiComPapel('gerente'));

      expect(_label('Chat'), findsOneWidget);
      expect(_label('Config'), findsOneWidget);
      expect(_label('Casa'), findsNothing);
      expect(_label('Ações'), findsNothing);
    });

    testWidgets('família abre a aba Casa e enxerga o estado do lar',
        (tester) async {
      await _pumpHome(tester, _apiComPapel('familia'));

      await tester.tap(_label('Casa'));
      await tester.pumpAndSettle();

      expect(find.text('Nenhuma luz ou tomada encontrada no Home Assistant'),
          findsOneWidget);
    });
  });
}
