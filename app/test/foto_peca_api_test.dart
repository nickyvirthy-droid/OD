/// OmegaDrakon • TESTES — Fluxo foto → identificar → cadastrar no Homebox
/// (Fase B do APK, pendência nº 4 — 10/12/2026).
///
/// Cobre os DOIS métodos novos do OdApi contra o contrato do servidor:
///   - `identificarPeca` → POST /homebox/identifica: corpo {image_b64,
///     mime}, devolve {foto_token, proposta, ttl_s}; erro honesto do
///     servidor (429 da cota, 400 de foto ruim) vira OdApiError com a
///     message de origem e o statusCode;
///   - `criarPecaComFoto` → POST /executa homebox_criar: params SEMPRE
///     com `foto_token`, idênticos entre as duas chamadas (a chave da
///     confirmação de 2 passos do Padrão B precisa casar); a 1ª resposta
///     needs_confirmation chega como mapa cru, foto_ausente (ok:false)
///     chega como dado — não como exceção.
library;

import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:omegadrakon/services/od_api.dart';
import 'package:shared_preferences/shared_preferences.dart';

http.Response _json(Object body, [int status = 200]) => http.Response(
      jsonEncode(body),
      status,
      headers: {'content-type': 'application/json'},
    );

const _proposta = {
  'nome': 'Furadeira de impacto',
  'tipo': 'Ferramenta elétrica',
  'fabricante': 'Bosch',
  'modelo': 'GSB 13',
  'descricao': 'Amarela, com maleta.',
  'confianca': 0.91,
};

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  setUp(() => SharedPreferences.setMockInitialValues({}));

  group('OdApi.identificarPeca (POST /homebox/identifica)', () {
    test('manda image_b64+mime e devolve token + proposta', () async {
      final api = OdApi(
        baseUrl: 'http://od.test:8000',
        client: MockClient((request) async {
          expect(request.url.path, '/homebox/identifica');
          expect(request.method, 'POST');
          final body = jsonDecode(request.body) as Map<String, dynamic>;
          expect(body['image_b64'], 'YWJjMTIz');
          expect(body['mime'], 'image/jpeg');
          return _json({
            'ok': true,
            'foto_token': 'a' * 32,
            'proposta': _proposta,
            'modelo': 'gemini-3-flash-preview',
            'latencia_s': 6.4,
            'ttl_s': 3600,
          });
        }),
      );

      final r = await api.identificarPeca(imageB64: 'YWJjMTIz');
      expect(r['ok'], isTrue);
      expect(r['foto_token'], 'a' * 32);
      expect(r['ttl_s'], 3600);
      expect((r['proposta'] as Map)['nome'], 'Furadeira de impacto');
      expect((r['proposta'] as Map)['confianca'], 0.91);
    });

    test('cota do Gemini (429) vira OdApiError com a message honesta',
        () async {
      final api = OdApi(
        baseUrl: 'http://od.test:8000',
        client: MockClient((_) async => _json(
              {
                'ok': false,
                'error': 'visao_http_429',
                'message': 'Gemini respondeu HTTP 429.',
              },
              429,
            )),
      );

      expect(
        () => api.identificarPeca(imageB64: 'eA=='),
        throwsA(isA<OdApiError>()
            .having((e) => e.message, 'message', contains('429'))
            .having((e) => e.statusCode, 'statusCode', 429)),
      );
    });

    test('foto ruim (400) também é erro tipado, sem tentar de novo', () async {
      var chamadas = 0;
      final api = OdApi(
        baseUrl: 'http://od.test:8000',
        client: MockClient((_) async {
          chamadas++;
          return _json(
            {'ok': false, 'error': 'base64_invalido',
             'message': 'image_b64 não é base64 válido.'},
            400,
          );
        }),
      );

      expect(
        () => api.identificarPeca(imageB64: '!!!'),
        throwsA(isA<OdApiError>()
            .having((e) => e.message, 'message', contains('base64'))),
      );
      // erro de aplicação não é rede: não retranenta (chamada única).
      await Future<void>.delayed(Duration.zero);
      expect(chamadas, 1);
    });
  });

  group('OdApi.criarPecaComFoto (POST /executa homebox_criar)', () {
    test('1ª chamada devolve needs_confirmation com foto_token nos params',
        () async {
      final corpos = <Map<String, dynamic>>[];
      final api = OdApi(
        baseUrl: 'http://od.test:8000',
        client: MockClient((request) async {
          expect(request.url.path, '/executa');
          final corpo = jsonDecode(request.body) as Map<String, dynamic>;
          corpos.add(corpo);
          return _json({
            'status': 'ok',
            'data': {
              'ok': true,
              'needs_confirmation': true,
              'alvo': 'Furadeira de impacto',
              'hint': "Confirmar: cadastrar 'Furadeira de impacto' ...",
            },
          });
        }),
      );

      final r = await api.criarPecaComFoto(
        nome: 'Furadeira de impacto',
        fotoToken: 'b' * 32,
        tipo: 'Ferramenta elétrica',
        fabricante: 'Bosch',
        local: 'Oficina',
        quantidade: 2,
      );

      expect(r['needs_confirmation'], isTrue);
      expect(r['alvo'], 'Furadeira de impacto');
      final params = corpos.first['params'] as Map<String, dynamic>;
      expect(corpos.first['action'], 'homebox_criar');
      expect(params['nome'], 'Furadeira de impacto');
      expect(params['foto_token'], 'b' * 32);
      expect(params['quantidade'], 2);
      expect(params['local'], 'Oficina');
      // campos vazios não poluem o payload (e a chave da confirmação).
      expect(params.containsKey('descricao'), isFalse);
      expect(params.containsKey('modelo'), isFalse);
    });

    test('as duas chamadas são IDÊNTICAS — é o que faz a chave casar',
        () async {
      final corpos = <String>[];
      final api = OdApi(
        baseUrl: 'http://od.test:8000',
        client: MockClient((request) async {
          corpos.add(request.body);
          if (corpos.length == 1) {
            return _json({
              'status': 'ok',
              'data': {'ok': true, 'needs_confirmation': true, 'alvo': 'X'},
            });
          }
          return _json({
            'status': 'ok',
            'data': {
              'ok': true,
              'nome': 'X',
              'id': 'ent-1',
              'foto_anexada': true,
            },
          });
        }),
      );

      // Os DOIS passos passam pelo MESMO caminho de código: params
      // idênticos é o que faz a chave da confirmação casar.
      Future<Map<String, dynamic>> chamar() => api.criarPecaComFoto(
            nome: 'X',
            fotoToken: 'c' * 32,
            tipo: 'Ferramenta manual',
          );
      final primeira = await chamar();
      final segunda = await chamar();

      expect(primeira['needs_confirmation'], isTrue);
      expect(segunda['foto_anexada'], isTrue);
      expect(corpos, hasLength(2));
      expect(corpos[0], corpos[1], reason: 'params idênticos entre passos');
    });

    test('foto_ausente (ok:false) chega como dado, não como exceção',
        () async {
      final api = OdApi(
        baseUrl: 'http://od.test:8000',
        client: MockClient((_) async => _json({
              'status': 'ok',
              'data': {
                'ok': false,
                'error': 'foto_ausente',
                'message': 'foto_token ausente ou expirado (1 h).',
              },
            })),
      );

      final r = await api.criarPecaComFoto(nome: 'X', fotoToken: 'd' * 32);
      expect(r['ok'], isFalse);
      expect(r['error'], 'foto_ausente');
      expect('${r['message']}', contains('expirado'));
    });

    test('erro do registry (status error) vira OdApiError', () async {
      final api = OdApi(
        baseUrl: 'http://od.test:8000',
        client: MockClient((_) async => _json(
              {'status': 'error', 'error': 'homebox_indisponivel',
               'ok': false},
              500,
            )),
      );

      expect(
        () => api.criarPecaComFoto(nome: 'X', fotoToken: 'e' * 32),
        throwsA(isA<OdApiError>()
            .having((e) => e.message, 'message', contains('homebox'))),
      );
    });
  });
}
