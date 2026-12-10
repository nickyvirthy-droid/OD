/// OmegaDrakon • TESTES — Tela do fluxo foto → identificar → cadastrar
/// (Fase B da pendência nº 4 — 10/12/2026) + o entry point na aba
/// Verificar.
///
/// O seletor de foto é INJETADO (bytes fixos, sem câmera/platform channel)
/// e a API é um MockClient roteirizado: identificação devolve a proposta,
/// /executa conta as chamadas (1ª = needs_confirmation, 2ª = cria com foto
/// anexada). Cobre o caminho feliz, o cancelamento do diálogo (que NÃO
/// pode executar o 2º passo), o cancelamento do picker e a falha honesta
/// da visão.
library;

import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:image_picker/image_picker.dart';
import 'package:omegadrakon/screens/foto_peca_screen.dart';
import 'package:omegadrakon/screens/registry_screen.dart';
import 'package:omegadrakon/services/od_api.dart';
import 'package:shared_preferences/shared_preferences.dart';

http.Response _json(Object body, [int status = 200]) => http.Response(
      jsonEncode(body),
      status,
      headers: {'content-type': 'application/json'},
    );

/// JPEG válido de 1×1 px — `Image.memory` DECODIFICA de verdade no teste
/// (bytes aleatórios dão "Invalid image data" e derrubam o caso).
final Uint8List _fotoJpeg = base64Decode(
  '/9j/4AAQSkZJRgABAQEAYABgAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8U'
  'HRofHh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/2wBDAQkJCQwLDBgN'
  'DRgyIRwhMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIy'
  'MjIyMjL/wAARCAABAAEDASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQF'
  'BgcICQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEI'
  'I0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNk'
  'ZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLD'
  'xMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3+Pn6/9oADAMBAAIRAxEAPwD3'
  '+iiigD//2Q==',
);

Future<FotoEscolhida?> _pickerOk(ImageSource _) async =>
    FotoEscolhida(_fotoJpeg, 'image/jpeg');

Future<FotoEscolhida?> _pickerCancelado(ImageSource _) async => null;

/// Roteiro das chamadas: identificação (proposta fixa) e /executa com o
/// contrato de 2 passos do servidor (Padrão B).
class _Roteiro {
  int identifica = 0;
  int executa = 0;
  bool visaoFora = false;
  final List<String> corposExecuta = [];

  OdApi api() => OdApi(
        baseUrl: 'http://od.test:8000',
        client: MockClient((request) async {
          if (request.url.path == '/homebox/identifica') {
            identifica++;
            if (visaoFora) {
              return _json(
                {
                  'ok': false,
                  'error': 'visao_http_429',
                  'message': 'Gemini respondeu HTTP 429.',
                },
                429,
              );
            }
            return _json({
              'ok': true,
              'foto_token': 'f' * 32,
              'proposta': {
                'nome': 'Furadeira de impacto',
                'tipo': 'Ferramenta elétrica',
                'fabricante': 'Bosch',
                'modelo': '',
                'descricao': 'Amarela, com maleta.',
                'confianca': 0.91,
              },
              'modelo': 'gemini-3-flash-preview',
              'latencia_s': 6.4,
              'ttl_s': 3600,
            });
          }
          if (request.url.path == '/executa') {
            executa++;
            corposExecuta.add(request.body);
            if (executa == 1) {
              return _json({
                'status': 'ok',
                'data': {
                  'ok': true,
                  'needs_confirmation': true,
                  'alvo': 'Furadeira de impacto',
                  'hint': "Confirmar: cadastrar 'Furadeira de impacto' no "
                      'inventário COM a foto identificada?',
                },
              });
            }
            return _json({
              'status': 'ok',
              'data': {
                'ok': true,
                'nome': 'Furadeira de impacto',
                'id': 'ent-1',
                'foto_anexada': true,
              },
            });
          }
          return http.Response('not found', 404);
        }),
      );
}

/// Avança o relógio fake sem pumpAndSettle (o spinner da identificação
/// nunca assenta — animação contínua por desenho).
Future<void> _assentar(WidgetTester tester) async {
  for (var i = 0; i < 8; i++) {
    await tester.pump(const Duration(milliseconds: 100));
  }
}

Future<void> _abrirTela(
  WidgetTester tester,
  _Roteiro roteiro, {
  SeletorDeFoto? seletor,
}) async {
  await tester.pumpWidget(MaterialApp(
    home: FotoPecaScreen(
      api: roteiro.api(),
      selecionarFoto: seletor ?? _pickerOk,
    ),
  ));
  await _assentar(tester);
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  setUp(() => SharedPreferences.setMockInitialValues({}));

  group('FotoPecaScreen — fluxo completo', () {
    testWidgets('foto → proposta editável → confirmação → cadastrada com '
        'foto anexada', (tester) async {
      final roteiro = _Roteiro();
      await _abrirTela(tester, roteiro);
      expect(find.text('Tirar foto'), findsOneWidget);

      await tester.tap(find.text('Tirar foto'));
      await _assentar(tester);

      // Proposta chegou e pré-preencheu os campos.
      expect(roteiro.identifica, 1);
      expect(
        find.widgetWithText(TextField, 'Furadeira de impacto'),
        findsOneWidget,
      );
      expect(find.widgetWithText(TextField, 'Bosch'), findsOneWidget);
      expect(find.text('Alta (91%)'), findsOneWidget);

      // Cadastro: 1ª chamada só CONFIRMA (diálogo), 2ª executa.
      // O botão fica abaixo da dobra do ListView — rola até ele.
      await tester.scrollUntilVisible(
        find.text('Cadastrar no Homebox'),
        250,
        scrollable: find.byType(Scrollable).first,
      );
      await tester.tap(find.text('Cadastrar no Homebox'));
      await _assentar(tester);
      expect(roteiro.executa, 1, reason: 'a 1ª chamada não pode criar');
      expect(find.text('Confirmar'), findsOneWidget);

      await tester.tap(find.text('Confirmar'));
      await _assentar(tester);

      expect(roteiro.executa, 2, reason: 'a repetição idêntica cria');
      // Os params das duas chamadas são idênticos (chave da confirmação).
      expect(roteiro.corposExecuta[0], roteiro.corposExecuta[1]);
      expect(roteiro.corposExecuta[0], contains('foto_token'));
      expect(find.textContaining('cadastrada no Homebox'), findsOneWidget);
      expect(find.textContaining('Foto anexada'), findsOneWidget);

      // "Cadastrar outra peça" volta ao início.
      await tester.tap(find.text('Cadastrar outra peça'));
      await _assentar(tester);
      expect(find.text('Tirar foto'), findsOneWidget);
    });

    testWidgets('cancelar o diálogo NÃO executa o 2º passo', (tester) async {
      final roteiro = _Roteiro();
      await _abrirTela(tester, roteiro);

      await tester.tap(find.text('Tirar foto'));
      await _assentar(tester);
      await tester.scrollUntilVisible(
        find.text('Cadastrar no Homebox'),
        250,
        scrollable: find.byType(Scrollable).first,
      );
      await tester.tap(find.text('Cadastrar no Homebox'));
      await _assentar(tester);
      expect(roteiro.executa, 1);

      await tester.tap(find.text('Cancelar'));
      await _assentar(tester);

      expect(roteiro.executa, 1, reason: 'desistiu = nada a mais é chamado');
      expect(find.text('Confirmar'), findsNothing);
      // Continua na proposta, pronta para tentar de novo.
      expect(find.text('Cadastrar no Homebox'), findsOneWidget);
    });

    testWidgets('picker cancelado volta ao início sem chamar a visão',
        (tester) async {
      final roteiro = _Roteiro();
      await _abrirTela(tester, roteiro, seletor: _pickerCancelado);

      await tester.tap(find.text('Tirar foto'));
      await _assentar(tester);

      expect(roteiro.identifica, 0);
      expect(find.text('Tirar foto'), findsOneWidget);
      expect(find.text('Identificando a peça… (leva ~6 s)'), findsNothing);
    });

    testWidgets('visão fora (429 da cota) mostra o erro honesto e sai da '
        'identificação', (tester) async {
      final roteiro = _Roteiro()..visaoFora = true;
      await _abrirTela(tester, roteiro);

      await tester.tap(find.text('Tirar foto'));
      await _assentar(tester);

      expect(roteiro.identifica, 1);
      expect(find.textContaining('429'), findsOneWidget);
      expect(find.text('Tentar de novo'), findsOneWidget);
      expect(find.text('Cadastrar no Homebox'), findsNothing);
    });
  });

  group('Entry point na aba Verificar', () {
    testWidgets('o card "Foto → cadastrar" abre a tela do fluxo',
        (tester) async {
      final roteiro = _Roteiro();
      await tester.pumpWidget(MaterialApp(
        home: Scaffold(body: RegistryScreen(api: roteiro.api())),
      ));
      await _assentar(tester);

      expect(find.text('Cadastrar peça no inventário'), findsOneWidget);

      await tester.tap(find.text('Foto → cadastrar'));
      await _assentar(tester);

      expect(find.text('Cadastrar peça por foto'), findsOneWidget);
      expect(find.text('Tirar foto'), findsOneWidget);
    });
  });
}
