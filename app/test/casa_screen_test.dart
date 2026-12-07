import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:omegadrakon/screens/casa_screen.dart';
import 'package:omegadrakon/services/od_api.dart';
import 'package:shared_preferences/shared_preferences.dart';

http.Response _json(Object body, {int status = 200}) => http.Response(
      jsonEncode(body),
      status,
      headers: {'content-type': 'application/json; charset=utf-8'},
    );

OdApi _apiCom(MockClient client) =>
    OdApi(baseUrl: 'http://od.test:8000', client: client);

Widget _wrap(Widget child) => MaterialApp(home: Scaffold(body: child));

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  setUp(() => SharedPreferences.setMockInitialValues({}));

  group('CasaScreen (ha_lights + ha_device_control)', () {
    testWidgets('lista as luzes e tomadas com o estado real do servidor',
        (tester) async {
      final api = _apiCom(MockClient((request) async {
        final body = jsonDecode(request.body);
        expect(body['action'], 'ha_lights');
        return _json({
          'status': 'ok',
          'data': {
            'ok': true,
            'lights': [
              {
                'entity': 'light.sala',
                'name': 'Luz da Sala',
                'state': 'on',
                'on': true,
              },
              {
                'entity': 'switch.cozinha',
                'name': 'Tomada Cozinha',
                'state': 'off',
                'on': false,
              },
            ],
            'total': 2,
            'on': 1,
            'off': 1,
          },
        });
      }));

      await tester.pumpWidget(_wrap(CasaScreen(api: api, userId: '7')));
      await tester.pumpAndSettle();

      expect(find.text('Luz da Sala'), findsOneWidget);
      expect(find.text('Tomada Cozinha'), findsOneWidget);
      final switches = tester.widgetList<Switch>(find.byType(Switch)).toList();
      expect(switches, hasLength(2));
      expect(switches[0].value, isTrue);
      expect(switches[1].value, isFalse);
    });

    testWidgets(
        'ligar passa pela confirmação de 2 passos do servidor e recarrega',
        (tester) async {
      var haLightsCalls = 0;
      var controlCalls = 0;
      final controlParams = <Map<String, dynamic>>[];
      final api = _apiCom(MockClient((request) async {
        final body = jsonDecode(request.body) as Map<String, dynamic>;
        if (body['action'] == 'ha_lights') {
          haLightsCalls++;
          // A releitura PÓS-comando enxerga o estado novo (o servidor é a
          // fonte de verdade; o app não inventa o estado).
          final ligada = controlCalls >= 2;
          return _json({
            'status': 'ok',
            'data': {
              'ok': true,
              'lights': [
                {
                  'entity': 'light.sala',
                  'name': 'Luz da Sala',
                  'state': ligada ? 'on' : 'off',
                  'on': ligada,
                },
              ],
              'total': 1,
              'on': ligada ? 1 : 0,
              'off': ligada ? 0 : 1,
            },
          });
        }
        expect(body['action'], 'ha_device_control');
        controlCalls++;
        controlParams.add(Map<String, dynamic>.from(body['params']));
        if (controlCalls == 1) {
          return _json({
            'status': 'ok',
            'data': {
              'ok': true,
              'needs_confirmation': true,
              'entity': 'light.sala',
            },
          });
        }
        return _json({
          'status': 'ok',
          'data': {
            'ok': true,
            'executed': true,
            'entity': 'light.sala',
            'state_after': 'on',
          },
        });
      }));

      await tester.pumpWidget(_wrap(CasaScreen(api: api, userId: '7')));
      await tester.pumpAndSettle();
      expect(haLightsCalls, 1);
      expect(tester.widget<Switch>(find.byType(Switch)).value, isFalse);

      await tester.tap(find.byType(Switch));
      await tester.pumpAndSettle();

      // 1ª chamada: servidor pede confirmação — nada executou ainda.
      expect(find.text('Ligar Luz da Sala?'), findsOneWidget);
      expect(controlCalls, 1);

      await tester.tap(find.text('Confirmar'));
      await tester.pumpAndSettle();

      expect(controlCalls, 2);
      // As duas chamadas são o MESMO par (chave da confirmação é
      // user+entidade+ação — igual ao fluxo do chat).
      expect(controlParams, hasLength(2));
      expect(controlParams[0]['entity_id'], 'light.sala');
      expect(controlParams[0]['on'], isTrue); // luz apagada → pedido: ligar
      expect(controlParams[0]['user_id'], '7');
      expect(controlParams[1], controlParams[0]);
      // Releitura honesta depois do comando.
      expect(haLightsCalls, greaterThan(1));
      expect(tester.widget<Switch>(find.byType(Switch)).value, isTrue);
    });

    testWidgets('cancelar no diálogo não executa (uma chamada só)',
        (tester) async {
      var controlCalls = 0;
      final api = _apiCom(MockClient((request) async {
        final body = jsonDecode(request.body) as Map<String, dynamic>;
        if (body['action'] == 'ha_lights') {
          return _json({
            'status': 'ok',
            'data': {
              'ok': true,
              'lights': [
                {
                  'entity': 'light.sala',
                  'name': 'Luz da Sala',
                  'state': 'off',
                  'on': false,
                },
              ],
              'total': 1,
              'on': 0,
              'off': 1,
            },
          });
        }
        controlCalls++;
        return _json({
          'status': 'ok',
          'data': {'ok': true, 'needs_confirmation': true},
        });
      }));

      await tester.pumpWidget(_wrap(CasaScreen(api: api, userId: '7')));
      await tester.pumpAndSettle();

      await tester.tap(find.byType(Switch));
      await tester.pumpAndSettle();
      expect(find.text('Ligar Luz da Sala?'), findsOneWidget);

      await tester.tap(find.text('Cancelar'));
      await tester.pumpAndSettle();

      expect(controlCalls, 1); // registrou e parou — sem 2ª chamada
      expect(find.text('Ligar Luz da Sala?'), findsNothing);
      expect(tester.widget<Switch>(find.byType(Switch)).value, isFalse);
    });

    testWidgets('HA fora do ar: erro honesto + "Tentar de novo" recarrega',
        (tester) async {
      var chamadas = 0;
      final api = _apiCom(MockClient((_) async {
        chamadas++;
        if (chamadas == 1) {
          return _json({
            'status': 'ok',
            'data': {
              'ok': false,
              'error': 'Home Assistant não configurado ou inacessível',
            },
          });
        }
        return _json({
          'status': 'ok',
          'data': {
            'ok': true,
            'lights': [
              {
                'entity': 'light.sala',
                'name': 'Luz da Sala',
                'state': 'on',
                'on': true,
              },
            ],
            'total': 1,
            'on': 1,
            'off': 0,
          },
        });
      }));

      await tester.pumpWidget(_wrap(CasaScreen(api: api, userId: '7')));
      await tester.pumpAndSettle();

      expect(find.text('Home Assistant não configurado ou inacessível'),
          findsOneWidget);

      await tester.tap(find.text('Tentar de novo'));
      await tester.pumpAndSettle();

      expect(find.text('Luz da Sala'), findsOneWidget);
      expect(chamadas, 2);
    });
  });
}
