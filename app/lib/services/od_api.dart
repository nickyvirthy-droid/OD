import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:http/http.dart' as http;
import 'package:http/io_client.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Tempo para estabelecer a conexão TCP (contempla o handshake do Tailscale).
/// Curto de propósito: sem rota até o servidor deve falhar em segundos,
/// não em ~2 minutos (errno 110 do kernel).
const Duration odConnectTimeout = Duration(seconds: 8);

/// Timeout padrão por requisição (health, capabilities, execução de ações).
const Duration odRequestTimeout = Duration(seconds: 30);

/// Timeout do chat — a resposta envolve LLM local em CPU no servidor
/// (llama.cpp ~5 tok/s; latências reais de 1–3min). Casado com o
/// OD_LLM_TIMEOUT_S (240s) do servidor.
const Duration odChatTimeout = Duration(seconds: 240);

/// Tentativas para erros transitórios de rede.
const int odMaxAttempts = 3;

/// Janela base do backoff exponencial entre tentativas (400ms, 800ms, ...).
const Duration odRetryDelay = Duration(milliseconds: 400);

/// URLs padrão do OmegaDrakon — ocultas na configuração do usuário.
///
/// O app escolhe sozinho pela LOCALIZAÇÃO da rede ([OdApi.pickBestUrl]):
/// sonda TODOS os caminhos publicados do servidor e usa o primeiro que
/// responder, em ordem de preferência (o mais direto primeiro):
///
///   1. **LAN pura** `http://192.168.0.250:8000` — casa, sem Tailscale;
///   2. **Tailnet direto** `http://100.77.67.53:8000` — Tailscale ativo;
///   3. **Funnel** `https://nicky-server.tail1b1f51.ts.net` — internet,
///      TLS, depende do Tailscale estar logado no celular;
///   4. **DDNS/roteador** `http://nicky.theworkpc.com` — internet sem
///      depender do Tailscale (quando a operadora deixa a porta passar).
///
/// O usuário nunca digita URL.
const String odDefaultLanUrl = 'http://192.168.0.250:8000';
const String odDefaultLocalUrl = 'http://100.77.67.53:8000';
const String odDefaultExternalUrl = 'https://nicky-server.tail1b1f51.ts.net';

/// URI da caixa de arquivos (File Browser) — mesma host do od-core local
/// (IP da tailnet), porta 8410 (bind duplo da caixa desde 19/10: 127.0.0.1
/// para as actions do sistema e a tailnet para o dono abrir de fora).
///
/// Decisão do dono (19/10): o app NÃO embute webview — "com o tailscale
/// funcionando não existe finalidade em embutir, seria melhor apenas um
/// botão que abre o navegador". Este botão fica no card "Meu painel".
final Uri odFileBrowserUri = Uri.parse(odDefaultLocalUrl).replace(port: 8410);

/// URI da biblioteca de e-books do dono (Calibre Web) — mesma host do
/// od-core local (IP da tailnet), porta 8420 (bind duplo desde 19/10,
/// mesma régua da caixa de arquivos: 127.0.0.1 para as actions do
/// sistema, a tailnet para o dono abrir do celular/PC).
final Uri odCalibreUri = Uri.parse(odDefaultLocalUrl).replace(port: 8420);
const String odDefaultRouterUrl = 'http://nicky.theworkpc.com';

/// Ordem de sonda do [OdApi.pickBestUrl]: da rota mais direta (menor
/// latência) para a mais indireta. É a lista COMPLETA de caminhos —
/// qualquer um que responder serve.
const List<String> odDefaultUrls = [
  odDefaultLanUrl,
  odDefaultLocalUrl,
  odDefaultExternalUrl,
  odDefaultRouterUrl,
];

/// Tempo da sonda de localização: curto de propósito — a rede local
/// responde em milissegundos; sem rota, o erro é no timeout e não vale
/// esperar os 8s do connectTimeout padrão.
const Duration odProbeTimeout = Duration(seconds: 4);

/// Cliente da API REST do OmegaDrakon.
///
/// Uso:
///   final api = OdApi(baseUrl: 'http://100.77.67.53:8000');
///   await api.setApiKey('minha-chave');
///   final resp = await api.sendMessage('Olá!');
///
/// Resiliência:
///   - conexão NOVA a cada requisição: sockets keep-alive morrem
///     silenciosamente quando o celular dorme ou o Tailscale troca de rota
///     (Wi-Fi ↔ dados); reusá-los pendura a chamada até estourar errno 110;
///   - connectTimeout curto + timeout total por chamada;
///   - retry apenas quando SEGURO: GET é sempre repetível; POST só quando a
///     conexão nem chegou a estabelecer (recusada/sem rota/DNS) — nesses
///     casos o servidor não processou nada, então repetir não executa uma
///     ação duas vezes.
class OdApi {
  final http.Client? _injectedClient;
  final Duration connectTimeout;
  final Duration requestTimeout;
  final int maxAttempts;
  final Duration retryDelay;
  String baseUrl;

  /// URL de fallback (ex.: externa quando a primária é Tailscale).
  /// Quando definida, o [_tryWithFallback] tenta a URL primária e, se
  /// falhar por rede, repete pela secundária.
  String? fallbackUrl;
  String _apiKey;
  // Sessão de conta (login/registro). Com token, o servidor usa o USUÁRIO
  // autenticado e ignora o user_id do corpo — é o que faz o histórico ser o
  // mesmo no app, no chat e no Telegram.
  String _token;
  String _username;

  OdApi({
    required this.baseUrl,
    this.fallbackUrl,
    http.Client? client,
    this.connectTimeout = odConnectTimeout,
    this.requestTimeout = odRequestTimeout,
    this.maxAttempts = odMaxAttempts,
    this.retryDelay = odRetryDelay,
    String apiKey = '',
    String token = '',
    String username = '',
  })  : _injectedClient = client,
        // Credenciais SÓ em memória (sem SharedPreferences): usado por testes
        // e verificações vivas que rodam sem o binding do Flutter — o binding
        // troca o HttpClient por um dublê que responde 400 e aí não haveria
        // socket real para exercitar. Em produção use setApiKey()/setToken(),
        // que persistem.
        _apiKey = apiKey,
        _token = token,
        _username = username;

  /// API key para autenticação X-API-Key (modo avançado).
  String get apiKey => _apiKey;

  /// Token da sessão de conta (login/registro).
  String get token => _token;

  /// Username da conta logada ("" quando é só API key).
  String get username => _username;

  /// Há alguma credencial utilizável (sessão de conta OU API key).
  bool get hasCredential => _token.isNotEmpty || _apiKey.isNotEmpty;

  /// Troca a URL do servidor em runtime (usada ao salvar as configurações).
  void setBaseUrl(String url) {
    baseUrl = url.trim();
  }

  /// Troca a URL de fallback em runtime (null/vazia limpa o fallback).
  void setFallbackUrl(String? url) {
    fallbackUrl = url?.trim().isEmpty == true ? null : url?.trim();
  }

  /// A URL ativa é de uma rede local de verdade (LAN/tailnet)? É o rótulo
  /// exibido nas Configurações; a URL em si fica oculta.
  ///
  /// Classifica por HOST, não por esquema: o caminho do DDNS do roteador
  /// (`http://nicky.theworkpc.com`) é http mas é INTERNET; o do Funnel é
  /// https e também é internet. Local = 192.168.x (LAN), 100.x (Tailscale)
  /// e loopback.
  bool get usingLocalUrl {
    final host = Uri.parse(baseUrl).host;
    return host.startsWith('192.168.') ||
        host.startsWith('100.') ||
        host == 'localhost' ||
        host == '127.0.0.1';
  }

  /// Escolhe a melhor URL pela LOCALIZAÇÃO da rede.
  ///
  /// Sonda TODOS os caminhos conhecidos do servidor ([odDefaultUrls] —
  /// LAN, tailnet, Funnel e DDNS do roteador) EM PARALELO e usa o PRIMEIRO
  /// que responder na ordem de preferência (rota mais direta primeiro).
  /// O segundo que responde fica de fallback. A escolha é persistida.
  ///
  /// URLs salvas de uso manual (Avançado) entram na frente da lista —
  /// quem configurou algo à mão tem prioridade — mas NUNCA substituem a
  /// lista: os 4 caminhos padrão continuam sendo sondados.
  ///
  /// Sonda paralela de propósito: o pior caso (nada responde) custa UM
  /// timeout de sonda (~4s), não um por URL.
  ///
  /// Nada alcançável: mantém o último caminho usado (é o que tem mais
  /// chance de voltar a funcionar sozinho quando a rede voltar).
  Future<String> pickBestUrl() async {
    final prefs = await SharedPreferences.getInstance();
    final manual = prefs.getString('od_server_url') ?? '';
    final manualFallback = prefs.getString('od_server_url_fallback') ?? '';
    final ordem = <String>{
      // Prioridade manual (Avançado), sem duplicar os padrões.
      if (manual.trim().isNotEmpty) manual.trim(),
      if (manualFallback.trim().isNotEmpty) manualFallback.trim(),
      ...odDefaultUrls,
    };
    final urls = <String>[...ordem];

    final resultados = await Future.wait([
      for (final url in urls) isReachable(url),
    ]);
    final vivos = <String>[
      for (var i = 0; i < urls.length; i++)
        if (resultados[i]) urls[i],
    ];

    if (vivos.isNotEmpty) {
      baseUrl = vivos.first;
      fallbackUrl = vivos.length > 1 ? vivos[1] : null;
    }
    // Nada vivo: mantém o par atual (pode voltar sozinho).
    if (fallbackUrl == baseUrl) fallbackUrl = null;
    await saveUrls();
    return baseUrl;
  }

  /// True quando o servidor respondeu na [url] — QUALQUER status HTTP conta
  /// (o 401 do gate com OD_API_AUTH_ALL=1 prova que a rota existe). Uma
  /// tentativa só, sem retry de rede e com timeout curto ([odProbeTimeout]).
  Future<bool> isReachable(String url) async {
    try {
      final response = await _send(
        'GET',
        Uri.parse('$url/health'),
        attempts: 1,
        timeout: odProbeTimeout,
      );
      return response.statusCode >= 200 && response.statusCode < 600;
    } catch (_) {
      return false;
    }
  }

  /// Salva a API key (persistida em SharedPreferences).
  Future<void> setApiKey(String key) async {
    _apiKey = key;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('od_api_key', key);
  }

  /// Salva (ou limpa, com string vazia) a sessão de conta.
  Future<void> setToken(String token, {String username = ''}) async {
    _token = token;
    _username = token.isEmpty ? '' : username;
    final prefs = await SharedPreferences.getInstance();
    if (token.isEmpty) {
      await prefs.remove('od_session_token');
      await prefs.remove('od_username');
    } else {
      await prefs.setString('od_session_token', token);
      await prefs.setString('od_username', _username);
    }
  }

  /// Entra com usuário e senha (POST /auth/login) e guarda a sessão.
  Future<bool> login(String username, String password) async {
    final response = await _send(
      'POST',
      Uri.parse('$baseUrl/auth/login'),
      body: jsonEncode({'username': username.trim(), 'password': password}),
    );
    final data = _tryJson(response.body);
    final token = (data?['token'] as String?) ?? '';
    if (response.statusCode == 200 && data?['ok'] == true && token.isNotEmpty) {
      await setToken(token, username: (data?['user']?['username'] as String?) ?? username);
      return true;
    }
    throw OdApiError(
      (data?['error'] as String?) ?? 'Falha no login (${response.statusCode})',
      statusCode: response.statusCode,
    );
  }

  /// Cria a conta (POST /auth/register). O login é um passo separado.
  Future<void> register(String username, String email, String password) async {
    final response = await _send(
      'POST',
      Uri.parse('$baseUrl/auth/register'),
      body: jsonEncode({
        'username': username.trim(),
        'email': email.trim(),
        'password': password,
      }),
    );
    final data = _tryJson(response.body);
    if (response.statusCode == 201 && data?['ok'] == true) return;
    throw OdApiError(
      (data?['error'] as String?) ?? 'Falha ao criar a conta (${response.statusCode})',
      statusCode: response.statusCode,
    );
  }

  /// Encerra a sessão no servidor (best-effort) e apaga o token local.
  Future<void> logout() async {
    try {
      if (_token.isNotEmpty) {
        await _send('POST', Uri.parse('$baseUrl/auth/logout'));
      }
    } catch (_) {
      // Best-effort: sair localmente vale mesmo se o servidor não responder.
    }
    await setToken('');
  }

  /// Salva ambas as URLs (primária e fallback) em SharedPreferences.
  Future<void> saveUrls() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('od_server_url', baseUrl);
    if (fallbackUrl != null) {
      await prefs.setString('od_server_url_fallback', fallbackUrl!);
    } else {
      await prefs.remove('od_server_url_fallback');
    }
  }

  /// Carrega a API key e as URLs salvas.
  ///
  /// Retorna `true` se a chave estava configurada (mesmo que as URLs tenham
  /// vindo do default).
  Future<bool> loadSavedApiKey() async {
    final prefs = await SharedPreferences.getInstance();
    _apiKey = prefs.getString('od_api_key') ?? '';
    _token = prefs.getString('od_session_token') ?? '';
    _username = prefs.getString('od_username') ?? '';
    // URL primária salva sobrescreve o default do construtor.
    final savedUrl = prefs.getString('od_server_url');
    if (savedUrl != null && savedUrl.isNotEmpty) {
      baseUrl = savedUrl;
    }
    final savedFallback = prefs.getString('od_server_url_fallback');
    if (savedFallback != null && savedFallback.isNotEmpty) {
      fallbackUrl = savedFallback;
    }
    return hasCredential;
  }

  /// Headers padrão para requisições.
  ///
  /// A sessão de conta tem prioridade; a API key entra só como modo avançado.
  Map<String, String> get _headers => {
        'Content-Type': 'application/json',
        if (_token.isNotEmpty) 'Authorization': 'Bearer $_token',
        if (_token.isEmpty && _apiKey.isNotEmpty) 'X-API-Key': _apiKey,
      };

  /// Executa a requisição com resiliência (ver doc da classe).
  ///
  /// [attempts] sobrescreve o máximo de tentativas (a sonda de localização
  /// usa 1 — retry em sonda só multiplicaria a espera).
  Future<http.Response> _send(
    String method,
    Uri uri, {
    String? body,
    Duration? timeout,
    int? attempts,
  }) async {
    final maxTentativas = attempts ?? maxAttempts;
    var attempt = 0;
    while (true) {
      attempt++;
      // Cliente novo a cada tentativa — nunca reusa socket antigo.
      // connectionTimeout é no nível TCP (HttpClient): sem rota até o
      // servidor falha em segundos, não em ~2min (errno 110 do kernel).
      // Cliente injetado (testes) é reutilizado e NÃO fechado aqui.
      final owned = _injectedClient == null;
      final client = _injectedClient ??
          IOClient(
            HttpClient()
              ..connectionTimeout = connectTimeout
              ..idleTimeout = const Duration(seconds: 5),
          );
      try {
        final request = http.Request(method, uri)
          ..headers.addAll(_headers);
        if (body != null) {
          request.body = body;
        }
        final streamed = await client.send(request).timeout(
              timeout ?? requestTimeout,
              onTimeout: () => throw TimeoutException(
                'sem resposta do servidor em ${(timeout ?? requestTimeout).inSeconds}s',
              ),
            );
        return await http.Response.fromStream(streamed);
      } catch (error) {
        final networkError = _asNetworkError(error, uri);
        // Erro de aplicação (resposta 4xx/5xx etc.): não é rede, não retenta.
        if (networkError == null) rethrow;
        if (attempt >= maxTentativas || !_mayRetry(method, error)) {
          throw networkError;
        }
      } finally {
        if (owned) client.close();
      }
      // Backoff antes da próxima tentativa (com conexão nova).
      await Future<void>.delayed(retryDelay * attempt);
    }
  }

  /// A chamada pode ser repetida sem risco de executar algo duas vezes?
  /// GET (health/capabilities) é idempotente: sempre pode.
  /// POST (/message, /executa) só quando a conexão NEM CHEGOU a estabelecer.
  bool _mayRetry(String method, Object error) {
    if (method.toUpperCase() == 'GET') return true;
    final raw = error.toString();
    return raw.contains('Connection refused') ||
        raw.contains('Network is unreachable') ||
        raw.contains('Failed host lookup') ||
        raw.contains('No address associated');
  }

  /// Mapeia exceções transitórias de transporte para [OdNetworkError].
  /// Retorna null para erros que não são de rede (não devem ser retentados).
  OdNetworkError? _asNetworkError(Object error, Uri uri) {
    final transient = error is IOException || // Socket/Handshake/Http (dart:io)
        error is http.ClientException || // conexão fechada/cancelada (http)
        error is TimeoutException;
    if (!transient) return null;
    return OdNetworkError(_describeNetworkError(error, uri), cause: error);
  }

  /// Mensagem pronta para o usuário, em pt-BR, com a pista provável.
  String _describeNetworkError(Object error, Uri uri) {
    final raw = error.toString();
    if (error is TimeoutException ||
        raw.contains('errno = 110') ||
        raw.contains('Connection timed out')) {
      return 'O servidor em ${uri.host} não respondeu a tempo. '
          'Verifique se o Tailscale está conectado no celular e se o OD '
          '(servidor) está online.';
    }
    if (raw.contains('Connection refused')) {
      return 'O servidor ${uri.host}:${uri.port} recusou a conexão — '
          'o serviço da API está rodando?';
    }
    if (raw.contains('Network is unreachable') ||
        raw.contains('No address associated') ||
        raw.contains('Failed host lookup')) {
      return 'Sem rota de rede até ${uri.host}. '
          'Verifique a internet e se o Tailscale está ativo.';
    }
    return 'Falha de rede ao falar com ${uri.host}: $raw';
  }

  /// Envia uma mensagem e retorna a resposta do assistente.
  ///
  /// Contrato do servidor: POST /message com {user_id, text, profile} —
  /// 'message' é aceito como alias de 'text' e sem user_id vira 'app'.
  /// A resposta do OD vem no campo 'message' do JSON (OrchestrationResult).
  Future<String> sendMessage(String message, {String profile = 'auto'}) async {
    final response = await _send(
      'POST',
      Uri.parse('$baseUrl/message'),
      body: jsonEncode({
        'text': message,
        'user_id': 'app',
        'profile': profile,
      }),
      timeout: odChatTimeout,
    );

    if (response.statusCode == 200) {
      final data = jsonDecode(response.body);
      if (data['ok'] == false && (data['error'] as String?)?.isNotEmpty == true) {
        throw OdApiError(
          'Erro do OD: ${data['error']}',
          statusCode: response.statusCode,
        );
      }
      return data['message'] ?? data['response'] ?? 'Sem resposta';
    } else if (response.statusCode == 401) {
      throw OdAuthError('API key inválida ou ausente');
    } else {
      throw OdApiError(
        'Erro ${response.statusCode}: ${response.body}',
        statusCode: response.statusCode,
      );
    }
  }

  /// Carrega as mensagens recentes da conta (GET /history/{user_id}).
  ///
  /// Com sessão Bearer o servidor usa o usuário autenticado e o [userId] é
  /// ignorado; com API key (modo avançado) usa o balde informado. [me] resolve
  /// para a própria conta. Falha silenciosa (best-effort): histórico é
  /// conveniência — a conversa nova nunca deve depender dele.
  Future<List<OdHistoryMessage>> getHistory({
    String userId = 'me',
    int limit = 50,
  }) async {
    if (!hasCredential) return const [];
    final response = await _send(
      'GET',
      Uri.parse(
        '$baseUrl/history/${Uri.encodeComponent(userId)}'
        '?limit=$limit',
      ),
    );
    if (response.statusCode != 200) return const [];
    final data = _tryJson(response.body);
    final raw = data?['messages'];
    if (raw is! List) return const [];
    return raw
        .whereType<Map>()
        .map((m) => OdHistoryMessage(
              role: (m['role'] as String?) ?? 'user',
              content: (m['content'] as String?) ?? '',
              ts: (m['ts'] as num?)?.toDouble(),
              answeredBy: (m['llm_used'] as String?) ?? '',
              serverId: (m['id'] as num?)?.toInt(),
            ))
        .where((m) => m.content.isNotEmpty)
        .toList(growable: false);
  }

  /// Apaga UMA mensagem do histórico da conta (DELETE /history/me/messages/{message_id}).
  ///
  /// Exige sessão de conta (Bearer). Retorna true se a mensagem foi removida.
  /// Lança [OdApiError] com statusCode 404 se a mensagem não existe ou não
  /// pertence ao usuário, 401 se a sessão é inválida.
  Future<bool> deleteHistoryMessage(int messageId) async {
    if (!hasCredential) throw OdApiError('Credencial necessária para apagar mensagem');
    final response = await _send(
      'DELETE',
      Uri.parse('$baseUrl/history/me/messages/$messageId'),
    );
    if (response.statusCode == 200) {
      final data = _tryJson(response.body);
      return data?['ok'] == true;
    } else if (response.statusCode == 401) {
      throw OdAuthError('Sessão inválida ou ausente');
    } else if (response.statusCode == 404) {
      throw OdApiError('Mensagem não encontrada', statusCode: 404);
    } else {
      throw OdApiError(
        'Falha ao apagar mensagem: ${response.statusCode}',
        statusCode: response.statusCode,
      );
    }
  }

  /// Apaga TODA a conversa da conta (DELETE /history/me).
  ///
  /// Exige sessão de conta (Bearer). Retorna o número de mensagens removidas.
  /// Lança [OdApiError] com statusCode 401 se a sessão é inválida.
  Future<int> clearHistory() async {
    if (!hasCredential) throw OdApiError('Credencial necessária para limpar histórico');
    final response = await _send(
      'DELETE',
      Uri.parse('$baseUrl/history/me'),
    );
    if (response.statusCode == 200) {
      final data = _tryJson(response.body);
      return (data?['removed'] as num?)?.toInt() ?? 0;
    } else if (response.statusCode == 401) {
      throw OdAuthError('Sessão inválida ou ausente');
    } else {
      throw OdApiError(
        'Falha ao limpar histórico: ${response.statusCode}',
        statusCode: response.statusCode,
      );
    }
  }

  /// Resolve o id no servidor da mensagem mais recente do usuário com o
  /// mesmo [content] (DELETE /history/me/messages/{id} precisa do id).
  ///
  /// Mensagens escritas nesta sessão ainda não têm serverId: nem o
  /// streaming (frames `done`) nem o POST /message devolvem ids. Em vez de
  /// trocar o protocolo, o apagar pergunta ao histórico no momento do uso —
  /// a última mensagem do USUÁRIO com texto idêntico é a candidata (ordem
  /// cronológica do servidor). Devolve null quando não há candidata (a
  /// chamada decide remover só localmente).
  Future<int?> resolveUserMessageId(String content) async {
    final alvo = content.trim();
    if (alvo.isEmpty || !hasCredential) return null;
    final history = await getHistory(limit: 100);
    for (var i = history.length - 1; i >= 0; i--) {
      final m = history[i];
      if (m.isUser && m.serverId != null && m.content.trim() == alvo) {
        return m.serverId;
      }
    }
    return null;
  }

  // ------------------------------------------------------------------
  // Voz (v1.17.3): transcrição e síntese pelos endpoints da API.
  // Contratos: POST /transcribe {audio_b64} → {ok, text};
  //            POST /tts {text} → {ok, audio_b64, bytes}.
  // ------------------------------------------------------------------

  /// Transcreve áudio gravado (bytes do MediaRecorder, ex.: audio/webm).
  /// Retorna o texto reconhecido; [OdApiError] quando o servidor não
  /// consegue transcrever (501 = STT ausente no servidor; 400 = áudio
  /// inválido; timeout do whisper pode ser longo — 240s, igual ao chat).
  Future<String> transcribe(List<int> audioBytes) async {
    final response = await _send(
      'POST',
      Uri.parse('$baseUrl/transcribe'),
      body: jsonEncode({'audio_b64': base64Encode(audioBytes)}),
      timeout: odChatTimeout,
    );
    if (response.statusCode == 200) {
      final data = jsonDecode(response.body);
      final text = (data['text'] as String?) ?? '';
      if (data['ok'] == true && text.isNotEmpty) return text;
      throw OdApiError(
        'Não entendi o áudio — fale mais perto do microfone.',
        statusCode: response.statusCode,
      );
    } else if (response.statusCode == 401) {
      throw OdAuthError('API key inválida ou ausente');
    } else if (response.statusCode == 501) {
      throw OdApiError(
        'Transcrição indisponível no servidor (STT ausente).',
        statusCode: response.statusCode,
      );
    }
    throw OdApiError(
      'Erro ${response.statusCode} na transcrição.',
      statusCode: response.statusCode,
    );
  }

  /// Sintetiza a resposta em voz (WAV bytes). [OdApiError] quando o TTS
  /// não está disponível (501) ou a síntese falha (502).
  Future<List<int>> synthesize(String text) async {
    final response = await _send(
      'POST',
      Uri.parse('$baseUrl/tts'),
      body: jsonEncode({'text': text}),
      timeout: odRequestTimeout,
    );
    if (response.statusCode == 200) {
      final data = jsonDecode(response.body);
      final b64 = (data['audio_b64'] as String?) ?? '';
      if (data['ok'] == true && b64.isNotEmpty) return base64Decode(b64);
      throw OdApiError('Síntese veio vazia.', statusCode: response.statusCode);
    } else if (response.statusCode == 401) {
      throw OdAuthError('API key inválida ou ausente');
    }
    throw OdApiError(
      'Voz indisponível (erro ${response.statusCode}).',
      statusCode: response.statusCode,
    );
  }

  // ------------------------------------------------------------------
  // Painéis: mesma funcionalidade do /dashboard e /admin do site.
  // ------------------------------------------------------------------

  /// Quem está logado e com qual papel (GET /auth/me).
  ///
  /// Contrato: `{ok, user{id,username,email}, via, role}` — role 'admin' é
  /// o dono (OD_API_KEY ou sessão própria); 'user' é conta comum;
  /// 'anonymous' é conversa sem conta.
  Future<Map<String, dynamic>> getMe() async {
    final response = await _send('GET', Uri.parse('$baseUrl/auth/me'));
    if (response.statusCode != 200) {
      throw OdApiError(
        'auth/me falhou: ${response.statusCode}',
        statusCode: response.statusCode,
      );
    }
    return jsonDecode(response.body);
  }

  /// GET /profile/preferences — preferências da conta (TODO §3.8).
  ///
  /// Hoje só `theme` (`system` | `light` | `dark`), as MESMAS que o site e o
  /// painel leem. Devolve o mapa completo (padrão + escolhas).
  Future<Map<String, dynamic>> getPreferences() async {
    final response =
        await _send('GET', Uri.parse('$baseUrl/profile/preferences'));
    if (response.statusCode != 200) {
      throw OdApiError(
        'profile/preferences falhou: ${response.statusCode}'
        '${_erroDoServidor(response)}',
      );
    }
    final dados = jsonDecode(response.body);
    final prefs = dados is Map ? dados['preferences'] : null;
    return prefs is Map ? Map<String, dynamic>.from(prefs) : <String, dynamic>{};
  }

  /// PUT /profile/preferences — grava o tema no PERFIL (merge no servidor).
  ///
  /// O servidor valida a allowlist: valor fora de `system|light|dark` volta
  /// 400 — o chamador sabe que NÃO guardou.
  Future<Map<String, dynamic>> setPreferences({required String theme}) async {
    final response = await _send(
      'PUT',
      Uri.parse('$baseUrl/profile/preferences'),
      body: jsonEncode({'theme': theme}),
    );
    if (response.statusCode != 200) {
      throw OdApiError(
        'profile/preferences falhou: ${response.statusCode}'
        '${_erroDoServidor(response)}',
      );
    }
    final dados = jsonDecode(response.body);
    final prefs = dados is Map ? dados['preferences'] : null;
    return prefs is Map ? Map<String, dynamic>.from(prefs) : <String, dynamic>{};
  }

  /// `" — <mensagem do servidor>"` quando o corpo traz `error` (a allowlist
  /// de preferências responde 400 com o motivo; mostrá-lo evita um erro
  /// opaco na tela de Ajustes). Vazio quando não há corpo JSON útil.
  String _erroDoServidor(http.Response response) {
    try {
      final dados = jsonDecode(response.body);
      final erro = dados is Map ? dados['error'] : null;
      return erro is String && erro.isNotEmpty ? ' — $erro' : '';
    } catch (_) {
      return '';
    }
  }

  /// GET /dashboard/stats — agregados do orquestrador (histórico, cache,
  /// vector store, métricas). Disponível para qualquer conta logada.
  Future<Map<String, dynamic>> getDashboardStats() async {
    final response = await _send('GET', Uri.parse('$baseUrl/dashboard/stats'));
    if (response.statusCode != 200) {
      throw OdApiError('dashboard/stats falhou: ${response.statusCode}');
    }
    return jsonDecode(response.body);
  }

  /// POST /account/password — troca a PRÓPRIA senha (exige a atual).
  ///
  /// O servidor encerra TODAS as sessões da conta — inclusive a do app que
  /// fez a troca (resposta `sessions_closed`); quem chama deve deslogar
  /// localmente e voltar ao login.
  Future<int> changePassword(String current, String next) async {
    final response = await _send(
      'POST',
      Uri.parse('$baseUrl/account/password'),
      body: jsonEncode({'current_password': current, 'new_password': next}),
    );
    final data = _tryJson(response.body);
    if (response.statusCode == 200 && data?['ok'] == true) {
      return (data?['sessions_closed'] as num?)?.toInt() ?? 0;
    }
    throw OdApiError(
      (data?['error'] as String?) ??
          'Falha ao trocar a senha (${response.statusCode})',
      statusCode: response.statusCode,
    );
  }

  /// POST /account/api-key — rotaciona a PRÓPRIA API key.
  Future<String> rotateApiKey() async {
    final response = await _send(
      'POST',
      Uri.parse('$baseUrl/account/api-key'),
    );
    final data = _tryJson(response.body);
    if (response.statusCode == 200 && data?['ok'] == true) {
      return (data?['api_key'] as String?) ?? '';
    }
    throw OdApiError(
      (data?['error'] as String?) ??
          'Falha ao rotacionar a API key (${response.statusCode})',
      statusCode: response.statusCode,
    );
  }

  /// GET /admin/users — contas + baldes legados (só admin; 403 fora).
  Future<Map<String, dynamic>> getAdminUsers() async {
    final response = await _send('GET', Uri.parse('$baseUrl/admin/users'));
    if (response.statusCode != 200) {
      throw OdApiError(
        'admin/users falhou: ${response.statusCode}',
        statusCode: response.statusCode,
      );
    }
    return jsonDecode(response.body);
  }

  /// POST /admin/users/{username}/password — reset da senha pelo admin
  /// (sem senha atual; mata as sessões da conta). O dono não é alvo (403).
  Future<void> adminResetPassword(String username, String newPassword) async {
    final response = await _send(
      'POST',
      Uri.parse(
        '$baseUrl/admin/users/${Uri.encodeComponent(username)}/password',
      ),
      body: jsonEncode({'new_password': newPassword}),
    );
    final data = _tryJson(response.body);
    if (response.statusCode == 200 && data?['ok'] == true) return;
    throw OdApiError(
      (data?['error'] as String?) ??
          'Falha no reset (${response.statusCode})',
      statusCode: response.statusCode,
    );
  }

  /// DELETE /admin/users/{username} — remove a conta (mantém o histórico).
  /// O dono não é alvo (403 dono_nao_removivel).
  Future<void> adminDeleteUser(String username) async {
    final response = await _send(
      'DELETE',
      Uri.parse('$baseUrl/admin/users/${Uri.encodeComponent(username)}'),
    );
    final data = _tryJson(response.body);
    if (response.statusCode == 200 && data?['ok'] == true) return;
    throw OdApiError(
      (data?['error'] as String?) ??
          'Falha ao remover a conta (${response.statusCode})',
      statusCode: response.statusCode,
    );
  }

  // -- Sessão de desenvolvimento on-demand + caixa (2026-10-08) -------------

  /// POST /admin/dev/sessao — ativa/para a sessão on-demand.
  ///
  /// `ativar` lê a ideia do DONO no `txt.txt` (erro `sem_ideia` se vazio;
  /// `ja_implementado` com `commit`/`ts` no corpo se a ideia já foi
  /// feita — o painel oferece limpar o txt.txt);
  /// `cli` entra só na ativação (auto = cascata Freebuff→OpenCode→Kilo).
  Future<Map<String, dynamic>> adminDevSessao({
    required String acao,
    String cli = 'auto',
  }) async {
    final response = await _send(
      'POST',
      Uri.parse('$baseUrl/admin/dev/sessao'),
      body: jsonEncode(acao == 'ativar'
          ? {'acao': acao, 'cli': cli}
          : {'acao': acao}),
    );
    final data = _tryJson(response.body);
    if (response.statusCode == 200 && data?['ok'] == true) return data!;
    throw OdApiError(
      (data?['error'] as String?) ??
          'Sessão de desenvolvimento falhou (${response.statusCode})',
      statusCode: response.statusCode,
      details: data,
    );
  }

  /// GET /admin/dev/sessao — estado + log + caixa pendente.
  Future<Map<String, dynamic>> getDevSessao() async {
    final response =
        await _send('GET', Uri.parse('$baseUrl/admin/dev/sessao'));
    if (response.statusCode != 200) {
      throw OdApiError(
        'admin/dev/sessao falhou: ${response.statusCode}',
        statusCode: response.statusCode,
      );
    }
    return jsonDecode(response.body);
  }

  /// GET /admin/dev/caixa — mensagens sistema ↔ dono da sessão.
  Future<Map<String, dynamic>> getDevCaixa() async {
    final response = await _send('GET', Uri.parse('$baseUrl/admin/dev/caixa'));
    if (response.statusCode != 200) {
      throw OdApiError(
        'admin/dev/caixa falhou: ${response.statusCode}',
        statusCode: response.statusCode,
      );
    }
    return jsonDecode(response.body);
  }

  /// POST /admin/dev/caixa — resposta/autorização do dono (a sessão retoma).
  Future<Map<String, dynamic>> adminDevCaixaReply(String texto) async {
    final response = await _send(
      'POST',
      Uri.parse('$baseUrl/admin/dev/caixa'),
      body: jsonEncode({'texto': texto}),
    );
    final data = _tryJson(response.body);
    if (response.statusCode == 200 && data?['ok'] == true) return data!;
    throw OdApiError(
      (data?['error'] as String?) ?? 'Falha ao responder a caixa',
      statusCode: response.statusCode,
    );
  }

  /// DELETE /admin/dev/caixa — limpa a caixa (idempotente).
  Future<void> adminDevCaixaClear() async {
    final response =
        await _send('DELETE', Uri.parse('$baseUrl/admin/dev/caixa'));
    final data = _tryJson(response.body);
    if (response.statusCode == 200 && data?['ok'] == true) return;
    throw OdApiError(
      (data?['error'] as String?) ?? 'Falha ao limpar a caixa',
      statusCode: response.statusCode,
    );
  }

  // -- Ideias do dono + limitações (v1.13.0) -------------------------------

  /// GET /admin/ideias — conteúdo do txt.txt (canal de ideias do dono).
  Future<Map<String, dynamic>> getIdeias() async {
    final response = await _send('GET', Uri.parse('$baseUrl/admin/ideias'));
    if (response.statusCode != 200) {
      throw OdApiError(
        'admin/ideias falhou: ${response.statusCode}',
        statusCode: response.statusCode,
      );
    }
    return jsonDecode(response.body);
  }

  /// PUT /admin/ideias — grava o txt.txt (substitui; vazio é válido).
  Future<void> adminWriteIdeias(String conteudo) async {
    final response = await _send(
      'PUT',
      Uri.parse('$baseUrl/admin/ideias'),
      body: jsonEncode({'conteudo': conteudo}),
    );
    final data = _tryJson(response.body);
    if (response.statusCode == 200 && data?['ok'] == true) return;
    throw OdApiError(
      (data?['error'] as String?) ??
          'Falha ao salvar txt.txt (${response.statusCode})',
      statusCode: response.statusCode,
    );
  }

  /// DELETE /admin/ideias — zera o txt.txt (idempotente).
  Future<void> adminClearIdeias() async {
    final response =
        await _send('DELETE', Uri.parse('$baseUrl/admin/ideias'));
    final data = _tryJson(response.body);
    if (response.statusCode == 200 && data?['ok'] == true) return;
    throw OdApiError(
      (data?['error'] as String?) ??
          'Falha ao zerar txt.txt (${response.statusCode})',
      statusCode: response.statusCode,
    );
  }

  /// GET /admin/limitacoes — o que o sistema NÃO soube responder
  /// (registro automático da Casa de Limitações).
  Future<Map<String, dynamic>> getLimitacoes() async {
    final response =
        await _send('GET', Uri.parse('$baseUrl/admin/limitacoes'));
    if (response.statusCode != 200) {
      throw OdApiError(
        'admin/limitacoes falhou: ${response.statusCode}',
        statusCode: response.statusCode,
      );
    }
    return jsonDecode(response.body);
  }

  /// DELETE /admin/limitacoes — limpa o registro de limitações.
  Future<void> adminClearLimitacoes() async {
    final response =
        await _send('DELETE', Uri.parse('$baseUrl/admin/limitacoes'));
    final data = _tryJson(response.body);
    if (response.statusCode == 200 && data?['ok'] == true) return;
    throw OdApiError(
      (data?['error'] as String?) ??
          'Falha ao limpar limitações (${response.statusCode})',
      statusCode: response.statusCode,
    );
  }

  /// Verifica a saúde do sistema.
  Future<Map<String, dynamic>> getHealth() async {
    final response = await _send(
      'GET',
      Uri.parse('$baseUrl/health'),
    );

    if (response.statusCode == 200) {
      return jsonDecode(response.body);
    }
    throw OdApiError('Health check falhou: ${response.statusCode}');
  }

  /// Retorna as capacidades do sistema.
  Future<Map<String, dynamic>> getCapabilities() async {
    final response = await _send(
      'GET',
      Uri.parse('$baseUrl/capabilities'),
    );

    if (response.statusCode == 200) {
      return jsonDecode(response.body);
    }
    throw OdApiError('Capabilities falhou: ${response.statusCode}');
  }

  /// Estado da supervisão dos loops do núcleo (GET /supervision).
  ///
  /// O OD roda vários loops no MESMO processo (API, Telegram, recovery, MQTT,
  /// presença, visão). Cada um é isolado pelo launcher: um loop que cai é
  /// CONTIDO e reiniciado em vez de derrubar o core — este endpoint conta esse
  /// rastro. `ok=false` + `status=degraded` significam "loop caiu nos últimos
  /// `window_s` segundos" e vêm com **HTTP 200**: degradado não é erro de
  /// requisição, o servidor está de pé.
  ///
  /// Contrato: `{ok, status, window_s, degraded[], restarts, loops[], ts}`,
  /// com cada item de `loops[]` trazendo `name`, `failures`, `restarts`,
  /// `last_kind`, `last_error`, `age_s`, `degraded` e `crash_loop`.
  Future<Map<String, dynamic>> getSupervision() async {
    final response = await _send(
      'GET',
      Uri.parse('$baseUrl/supervision'),
    );

    if (response.statusCode == 200) {
      return jsonDecode(response.body) as Map<String, dynamic>;
    }
    throw OdApiError('Supervisão falhou: ${response.statusCode}');
  }

  /// Catálogo de actions (GET /actions — ActionRegistry com risco).
  Future<List<Map<String, dynamic>>> getActions() async {
    final response = await _send(
      'GET',
      Uri.parse('$baseUrl/actions'),
    );

    if (response.statusCode == 200) {
      final data = jsonDecode(response.body);
      final actions = data['actions'] ?? [];
      return List<Map<String, dynamic>>.from(actions);
    }
    throw OdApiError('Catálogo de ações falhou: ${response.statusCode}');
  }

  /// Executa uma ação específica (POST /executa — paridade do Telegram).
  ///
  /// Ações destrutivas (risk high) exigem [confirm] — sem ele o servidor
  /// responde 422 e aqui lança [OdApiError] com a mensagem do servidor.
  Future<String> executeAction(
    String actionName, {
    Map<String, dynamic>? params,
    bool confirm = false,
  }) async {
    final data = await _executaData(actionName, params: params, confirm: confirm);
    return _formatActionResult(actionName, data);
  }

  /// POST /executa devolvendo o `data` CRUDO da action (sem formatar).
  ///
  /// É a base de [executeAction] e das chamadas estruturadas da aba Casa:
  /// o `data` de `ha_lights` é um MAPA com a lista de aparelhos e o de
  /// `ha_device_control` carrega `needs_confirmation` — serializar em
  /// texto (como o chat faz) destruiria o contrato.
  Future<Object?> _executaData(
    String actionName, {
    Map<String, dynamic>? params,
    bool confirm = false,
  }) async {
    final response = await _send(
      'POST',
      Uri.parse('$baseUrl/executa'),
      body: jsonEncode({
        'action': actionName,
        if (params != null && params.isNotEmpty) 'params': params,
        if (confirm) 'confirm': true,
      }),
    );

    final data = response.statusCode == 200 || response.statusCode >= 400
        ? _tryJson(response.body)
        : null;
    final map = data is Map<String, dynamic> ? data : null;
    if (map != null && map['status'] == 'ok') {
      return map['data'];
    }
    if (map != null && map['error'] != null) {
      throw OdApiError(
        '${map['error']}',
        statusCode: response.statusCode,
      );
    }
    throw OdApiError('Ação falhou: ${response.statusCode}');
  }

  /// Luzes e tomadas do lar (action `ha_lights` — leitura de qualquer papel).
  ///
  /// Contrato do `data`: `{ok, lights:[{entity, name, state, on}], total,
  /// on, off}`; `ok:false` quando o Home Assistant está fora do ar lança
  /// [OdApiError] com a mensagem honesta do servidor.
  Future<List<Map<String, dynamic>>> getHaLights() async {
    final data = await _executaData('ha_lights');
    if (data is! Map<String, dynamic>) {
      throw OdApiError('ha_lights sem retorno');
    }
    if (data['ok'] == false) {
      throw OdApiError('${data['error'] ?? 'ha_lights indisponível'}');
    }
    final lights = data['lights'];
    if (lights is! List) return const [];
    return lights.whereType<Map<String, dynamic>>().toList(growable: false);
  }

  /// Liga/desliga UM aparelho (action `ha_device_control`) com a
  /// confirmação de 2 passos embutida no servidor.
  ///
  /// 1ª chamada devolve `{needs_confirmation: true}` (registrada por
  /// user+entidade+ação, TTL de 120 s); a 2ª com os MESMOS params executa.
  /// [userId] entra no parâmetro `user_id` — mesma chave da confirmação
  /// que o chat usa. Devolve o mapa cru para a tela decidir o próximo passo.
  Future<Map<String, dynamic>> controlHaDevice({
    required String entityId,
    required bool on,
    String userId = '',
  }) async {
    final data = await _executaData(
      'ha_device_control',
      params: {
        'entity_id': entityId,
        'on': on,
        if (userId.isNotEmpty) 'user_id': userId,
      },
    );
    if (data is Map<String, dynamic>) return data;
    throw OdApiError('ha_device_control sem retorno');
  }

  /// Formata o resultado de uma action para exibição no chat da tela.
  // -- Fluxo foto → identificar → cadastrar no Homebox (pendência nº 4) --

  /// POST /homebox/identifica — enxerga a foto da peça e devolve a
  /// PROPOSTA + `foto_token` (Fase B do fluxo foto → cadastrar, 10/12).
  ///
  /// Contrato: `{image_b64, mime}` → `{ok, foto_token, proposta:{nome,
  /// tipo, fabricante, modelo, descricao, confianca}, modelo, latencia_s,
  /// ttl_s}`. O servidor SÓ lê — nada é gravado aqui; a foto bruta morre
  /// sozinha em 1 h (TTL do token). A identificação leva ~6 s (Gemini),
  /// por isso o timeout folgado de 90 s.
  ///
  /// Erro honesto do servidor (foto ruim → 400, cota → 429, visão fora →
  /// 502) chega como [OdApiError] com a `message` de origem.
  Future<Map<String, dynamic>> identificarPeca({
    required String imageB64,
    String mime = 'image/jpeg',
  }) async {
    final response = await _send(
      'POST',
      Uri.parse('$baseUrl/homebox/identifica'),
      body: jsonEncode({'image_b64': imageB64, 'mime': mime}),
      timeout: const Duration(seconds: 90),
    );
    final data = _tryJson(response.body);
    final map = data is Map<String, dynamic> ? data : null;
    if (response.statusCode == 200 && map != null && map['ok'] == true) {
      return map;
    }
    throw OdApiError(
      '${map?['message'] ?? map?['error'] ?? 'identificação falhou'}',
      statusCode: response.statusCode,
    );
  }

  /// POST /executa `homebox_criar` com `foto_token` — devolve o mapa CRU
  /// para a tela conduzir os 2 passos (espelho de [controlHaDevice]):
  /// a 1ª chamada responde `{needs_confirmation: true, hint}` sem gravar
  /// nada; a repetição com os MESMOS params cria a peça E anexa a foto
  /// (`foto_anexada: true`). Foto vencida chega como `ok: false` +
  /// `foto_ausente` — recusa antes de criar, nunca peça sem foto.
  ///
  /// [userId] entra como `user_id` (mesma chave da confirmação); sem ele o
  /// servidor usa `desconhecido`, que também casa entre as duas chamadas.
  Future<Map<String, dynamic>> criarPecaComFoto({
    required String nome,
    required String fotoToken,
    int quantidade = 1,
    String tipo = '',
    String descricao = '',
    String local = '',
    String fabricante = '',
    String modelo = '',
    String userId = '',
  }) async {
    final data = await _executaData(
      'homebox_criar',
      params: {
        'nome': nome,
        'quantidade': quantidade,
        if (tipo.isNotEmpty) 'tipo': tipo,
        if (descricao.isNotEmpty) 'descricao': descricao,
        if (local.isNotEmpty) 'local': local,
        if (fabricante.isNotEmpty) 'fabricante': fabricante,
        if (modelo.isNotEmpty) 'modelo': modelo,
        'foto_token': fotoToken,
        if (userId.isNotEmpty) 'user_id': userId,
      },
    );
    if (data is Map<String, dynamic>) return data;
    throw OdApiError('homebox_criar sem retorno');
  }

  String _formatActionResult(String actionName, Object? data) {
    if (data == null) return '✅ `$actionName` executada (sem retorno)';
    if (data is String) return data;
    if (data is Map) {
      final lines = data.entries
          .map((e) => '${e.key}: ${e.value}')
          .take(30)
          .join('\n');
      return lines.isEmpty ? '✅ `$actionName` executada' : lines;
    }
    return data.toString();
  }

  static Map<String, dynamic>? _tryJson(String body) {
    try {
      final decoded = jsonDecode(body);
      return decoded is Map<String, dynamic> ? decoded : null;
    } catch (_) {
      return null;
    }
  }

  /// Registra o token FCM deste aparelho no servidor (push do OD).
  ///
  /// O OD passa a poder mandar notificação para cá mesmo com o app fechado.
  /// O token é a chave do registro — reenviar só atualiza o aparelho.
  ///
  /// Best-effort de propósito: devolve false (sem lançar) quando não há token
  /// ou chave, ou quando a rede/servidor falha. Push nunca pode atrapalhar o
  /// uso do app.
  Future<bool> registerPushToken(
    String token, {
    String platform = 'android',
    String device = '',
  }) async {
    if (token.isEmpty || !hasCredential) return false;
    try {
      final response = await _send(
        'POST',
        Uri.parse('$baseUrl/push/register'),
        body: jsonEncode({
          'token': token,
          'platform': platform,
          if (device.isNotEmpty) 'device': device,
        }),
      );
      return response.statusCode == 200;
    } catch (_) {
      return false;
    }
  }

  /// Remove este aparelho do push (troca de conta/aparelho).
  Future<bool> unregisterPushToken(String token) async {
    if (token.isEmpty || !hasCredential) return false;
    try {
      final response = await _send(
        'POST',
        Uri.parse('$baseUrl/push/unregister'),
        body: jsonEncode({'token': token}),
      );
      return response.statusCode == 200;
    } catch (_) {
      return false;
    }
  }

  /// Verifica se a API está acessível (health check rápido).
  ///
  /// Se houver [fallbackUrl], tenta a primária e, se falhar, a secundária.
  /// Se AMBAS falharem, re-sonda TODOS os caminhos padrão — a rede pode
  /// ter trocado em pleno uso (Wi-Fi ↔ dados, Tailscale subiu/caiu) e o
  /// par salvo de URLs ficou velho. Achando outro caminho, promove-o a
  /// primário (a escolha é persistida).
  Future<bool> isAvailable() async {
    try {
      final health = await getHealth();
      if (health['ok'] == true) return true;
    } catch (_) {
      // Cai no fallback abaixo.
    }
    // Tenta a URL de fallback se a primária falhou.
    final alt = fallbackUrl;
    if (alt != null && alt != baseUrl) {
      try {
        final prev = baseUrl;
        baseUrl = alt;
        final health = await getHealth();
        if (health['ok'] == true) {
          // Troca as URLs: a que funciona agora é a primária.
          baseUrl = alt;
          fallbackUrl = prev;
          return true;
        }
        baseUrl = prev;
      } catch (_) {
        baseUrl = fallbackUrl ?? baseUrl;
      }
    }
    // Nem primária nem fallback: re-sonda os 4 caminhos do sistema.
    final reescolhida = await pickBestUrl();
    try {
      final prev = baseUrl;
      baseUrl = reescolhida;
      final health = await getHealth();
      if (health['ok'] == true) return true;
      baseUrl = prev;
    } catch (_) {
      // Segue falso — nada respondeu em caminho nenhum.
    }
    return false;
  }

  // ------------------------------------------------------------------
  // Registro Mestre de peças (tela "Verificar" — v1.24.0).
  //
  // Mesma API pública do site /site/verificacao.html: qualquer um consulta
  // autenticidade pelo ID gravado na peça; a sala de bate-papo da peça é
  // leitura pública e escrita com conta (username assina, nome real nunca).
  // ------------------------------------------------------------------

  /// GET /registry/{codigo} — consulta pública de autenticidade.
  ///
  /// Busca tolerante a hífens/espaços (o servidor normaliza). Lança
  /// [OdApiError] com statusCode 404 quando o código não consta.
  Future<OdRegistryItem> verifyPiece(String codigo) async {
    final response = await _send(
      'GET',
      Uri.parse('$baseUrl/registry/${Uri.encodeComponent(codigo.trim())}'),
    );
    final data = _tryJson(response.body);
    if (response.statusCode == 200 && data?['ok'] == true) {
      return OdRegistryItem.fromJson(data!['peca'] as Map<String, dynamic>);
    }
    if (response.statusCode == 404) {
      throw OdApiError('Código não consta no Registro Mestre', statusCode: 404);
    }
    throw OdApiError(
      'Verificação falhou: ${data?['error'] ?? response.statusCode}',
      statusCode: response.statusCode,
    );
  }

  /// POST /registry/posse — registra a peça no PRÓPRIO nome (Etapa 4).
  ///
  /// Código do cartão/QR da compra (POSSE-…): quem TÉM o código é o
  /// dono. Servidor responde 401 sem conta, 400 posse_invalida (código
  /// não existe), 409 ja_registrada (já tem dono). Sucesso devolve a
  /// peça atualizada (status "registrada" com o username de quem tem
  /// conta — o nome real nunca aparece na consulta pública).
  Future<OdRegistryItem> registrarPosse(String codigoPosse) async {
    final response = await _send(
      'POST',
      Uri.parse('$baseUrl/registry/posse'),
      body: jsonEncode({'codigo_posse': codigoPosse.trim()}),
    );
    final data = _tryJson(response.body);
    if ((response.statusCode == 200 || response.statusCode == 201) &&
        data?['ok'] == true) {
      return OdRegistryItem.fromJson(data!['peca'] as Map<String, dynamic>);
    }
    if (response.statusCode == 401) {
      throw OdApiError(
        'Entre com sua conta (aba Config) para registrar no seu nome',
        statusCode: 401,
      );
    }
    if (response.statusCode == 409) {
      throw OdApiError(
        'Esta peça já tem dono registrado',
        statusCode: 409,
      );
    }
    if (response.statusCode == 400 && data?['error'] == 'posse_invalida') {
      throw OdApiError(
        'Código de posse inválido — confira o cartão/QR da compra',
        statusCode: 400,
      );
    }
    throw OdApiError(
      'Registro falhou: ${data?['error'] ?? response.statusCode}',
      statusCode: response.statusCode,
    );
  }

  /// GET /registry/{codigo}/photo — foto pública da peça em bytes.
  /// Null quando a peça não tem foto (404) — nunca é erro.
  Future<Uint8List?> registryPhoto(String codigo) async {
    final response = await _send(
      'GET',
      Uri.parse(
        '$baseUrl/registry/${Uri.encodeComponent(codigo.trim())}/photo',
      ),
    );
    if (response.statusCode == 200 && response.bodyBytes.isNotEmpty) {
      return response.bodyBytes;
    }
    return null;
  }

  /// GET /registry/{codigo}/chat — mensagens da sala (?since= para polling).
  Future<List<OdRegistryMessage>> registryChat(
    String codigo, {
    int since = 0,
  }) async {
    final response = await _send(
      'GET',
      Uri.parse(
        '$baseUrl/registry/${Uri.encodeComponent(codigo.trim())}'
        '/chat?since=$since',
      ),
    );
    final data = _tryJson(response.body);
    if (response.statusCode != 200 || data?['ok'] != true) {
      throw OdApiError('Sala da peça indisponível', statusCode: response.statusCode);
    }
    return ((data!['mensagens'] as List?) ?? [])
        .map((m) => OdRegistryMessage.fromJson(m as Map<String, dynamic>))
        .toList();
  }

  /// POST /registry/{codigo}/chat — publica na sala (conta obrigatória;
  /// o servidor responde 401 sem credencial).
  Future<OdRegistryMessage> registryChatPost(
    String codigo,
    String text,
  ) async {
    final response = await _send(
      'POST',
      Uri.parse(
        '$baseUrl/registry/${Uri.encodeComponent(codigo.trim())}/chat',
      ),
      body: jsonEncode({'text': text}),
    );
    final data = _tryJson(response.body);
    if (response.statusCode == 201 && data?['ok'] == true) {
      return OdRegistryMessage.fromJson(
        data!['mensagem'] as Map<String, dynamic>,
      );
    }
    if (response.statusCode == 401) {
      throw OdApiError(
        'Entre com sua conta para conversar na sala da peça',
        statusCode: 401,
      );
    }
    throw OdApiError(
      'Envio falhou: ${data?['error'] ?? response.statusCode}',
      statusCode: response.statusCode,
    );
  }

  // ---------------------------------------------------------------------//
  // Task Queue (R1 — 14/11)                                              //
  // ---------------------------------------------------------------------//

  /// GET /admin/tasks — tarefas da fila + histórico de concluídas.
  ///
  /// [status] vazio traz tudo; o servidor também aceita
  /// `pending|running|completed|failed|dead_letter`. A fila desligada no
  /// servidor responde 503 (vira mensagem legível, não lista vazia).
  /// [sortByFinished] se true, ordena tasks concluídas/dead_letter por
  /// finished_ts (mais recente primeiro).
  Future<List<OdTask>> listTasks({
    String status = '',
    int limit = 100,
    bool sortByFinished = false,
  }) async {
    final query = <String>[
      if (status.isNotEmpty) 'status=$status',
      'limit=$limit',
      if (sortByFinished) 'sort_by_finished=1',
    ].join('&');
    final response =
        await _send('GET', Uri.parse('$baseUrl/admin/tasks?$query'));
    final data = _tryJson(response.body);
    if (response.statusCode == 200 && data?['ok'] == true) {
      return ((data!['tasks'] as List?) ?? [])
          .map((t) => OdTask.fromJson(t as Map<String, dynamic>))
          .toList();
    }
    throw OdApiError(
      response.statusCode == 503
          ? 'Fila de tarefas desligada no servidor '
              '(OD_TASK_QUEUE_ENABLED=0).'
          : 'Tarefas indisponíveis: ${data?['error'] ?? response.statusCode}',
      statusCode: response.statusCode,
    );
  }

  /// POST /admin/tasks — enfileira uma task NOVA (ação + payload JSON).
  ///
  /// Mesmo contrato do painel (`{action, payload}`): o servidor responde
  /// **201** com a task criada em `pending`; fila desligada responde 503
  /// (mensagem legível, como no listTasks). Payload vazio vira `{}`.
  Future<OdTask> createTask(
    String action, {
    Map<String, dynamic> payload = const {},
  }) async {
    final response = await _send(
      'POST',
      Uri.parse('$baseUrl/admin/tasks'),
      body: jsonEncode({'action': action, 'payload': payload}),
    );
    final data = _tryJson(response.body);
    if (response.statusCode == 201 && data?['ok'] == true) {
      return OdTask.fromJson(data!['task'] as Map<String, dynamic>);
    }
    throw OdApiError(
      response.statusCode == 503
          ? 'Fila de tarefas desligada no servidor '
              '(OD_TASK_QUEUE_ENABLED=0).'
          : 'Criação falhou: ${data?['error'] ?? response.statusCode}',
      statusCode: response.statusCode,
    );
  }

  /// POST /admin/tasks/{id}/retry — reenfileira falha/dead letter.
  ///
  /// O servidor cria uma task NOVA (mesma action/payload/retry_policy) e
  /// devolve o registro novo; a original fica no histórico até a poda.
  Future<OdTask> retryTask(String id) async {
    final response = await _send(
      'POST',
      Uri.parse('$baseUrl/admin/tasks/$id/retry'),
    );
    final data = _tryJson(response.body);
    if (response.statusCode == 200 && data?['ok'] == true) {
      return OdTask.fromJson(data!['task'] as Map<String, dynamic>);
    }
    throw OdApiError(
      'Retry falhou: ${data?['error'] ?? response.statusCode}',
      statusCode: response.statusCode,
    );
  }

  /// DELETE /admin/tasks/{id} — apaga o registro terminal (concluída ou
  /// dead letter). Task ainda ativa responde 409 no servidor.
  Future<void> deleteTask(String id) async {
    final response =
        await _send('DELETE', Uri.parse('$baseUrl/admin/tasks/$id'));
    final data = _tryJson(response.body);
    if (response.statusCode == 200 && data?['ok'] == true) return;
    throw OdApiError(
      response.statusCode == 409
          ? 'Esta tarefa ainda está ativa — espere terminar.'
          : 'Remoção falhou: ${data?['error'] ?? response.statusCode}',
      statusCode: response.statusCode,
    );
  }

  // ---------------------------------------------------------------------//
  // Fila de downloads resumable (Parte D do NOMAD — 14/10)               //
  // ---------------------------------------------------------------------//

  /// GET /admin/downloads — fila inteira (FIFO) + resumo.
  Future<OdDownloads> listDownloads() async {
    final response = await _send('GET', Uri.parse('$baseUrl/admin/downloads'));
    final data = _tryJson(response.body);
    if (response.statusCode == 200 && data?['ok'] == true) {
      return OdDownloads.fromJson(data!);
    }
    throw OdApiError(
      'Fila de downloads indisponível: '
      '${data?['error'] ?? response.statusCode}',
      statusCode: response.statusCode,
    );
  }

  /// POST /admin/downloads — enfileira (servidor valida URL/destino).
  ///
  /// O servidor deduplica por URL+destino: um job ATIVO com a mesma
  /// combinação volta com o MESMO id (o app nunca cria dois workers
  /// disputando o mesmo arquivo).
  Future<OdDownload> createDownload({
    required String url,
    String destino = '',
    String sha256 = '',
  }) async {
    final response = await _send(
      'POST',
      Uri.parse('$baseUrl/admin/downloads'),
      body: jsonEncode({'url': url, 'destino': destino, 'sha256': sha256}),
    );
    final data = _tryJson(response.body);
    if ((response.statusCode == 201 || response.statusCode == 200) &&
        data?['ok'] == true) {
      return OdDownload.fromJson(data!['job'] as Map<String, dynamic>);
    }
    throw OdApiError(
      'Não enfileirou: ${data?['error'] ?? response.statusCode}',
      statusCode: response.statusCode,
    );
  }

  /// POST /admin/downloads/{id}/cancel — cancela; o parcial fica guardado
  /// no servidor (re-enfileirar a mesma URL retoma de onde parou).
  Future<OdDownload> cancelDownload(String id) async {
    final response = await _send(
      'POST',
      Uri.parse('$baseUrl/admin/downloads/$id/cancel'),
    );
    final data = _tryJson(response.body);
    if (response.statusCode == 200 && data?['ok'] == true) {
      return OdDownload.fromJson(data!['job'] as Map<String, dynamic>);
    }
    throw OdApiError(
      'Cancelamento falhou: ${data?['error'] ?? response.statusCode}',
      statusCode: response.statusCode,
    );
  }

  /// DELETE /admin/downloads/{id} — apaga o REGISTRO (arquivos intocados).
  /// 409 quando o job ainda está ativo: espere terminar ou cancele antes.
  Future<void> deleteDownload(String id) async {
    final response = await _send(
      'DELETE',
      Uri.parse('$baseUrl/admin/downloads/$id'),
    );
    final data = _tryJson(response.body);
    if (response.statusCode == 200 && data?['ok'] == true) return;
    throw OdApiError(
      response.statusCode == 409
          ? 'Este download ainda está ativo — cancele antes de apagar.'
          : 'Remoção falhou: ${data?['error'] ?? response.statusCode}',
      statusCode: response.statusCode,
    );
  }

  // ---------------------------------------------------------------------//
  // Rádio — decisões de 24 h (17/11)                                     //
  // ---------------------------------------------------------------------//

  /// GET /api/radio/musicas — só o campo `decisoes` importa aqui.
  ///
  /// Faixa de cantor bloqueado **ou** de música bloqueada que tocou para o
  /// ouvinte e espera o dono: ele decide em 24 h e, sem decisão, o servidor
  /// apaga. Conta comum recebe 403 — a tela só chama para admin.
  Future<List<OdDecisaoRadio>> listRadioDecisoes() async {
    final response =
        await _send('GET', Uri.parse('$baseUrl/api/radio/musicas'));
    final data = _tryJson(response.body);
    if (response.statusCode == 200) {
      return ((data?['decisoes'] as List?) ?? const [])
          .whereType<Map<String, dynamic>>()
          .map(OdDecisaoRadio.fromJson)
          .toList();
    }
    throw OdApiError(
      response.statusCode == 403 || response.statusCode == 401
          ? 'Só o dono vê as decisões da rádio.'
          : 'Decisões da rádio indisponíveis: '
              '${data?['error'] ?? response.statusCode}',
      statusCode: response.statusCode,
    );
  }

  /// POST /api/radio/musicas/decisao — permitir (fica no acervo e vira
  /// exceção) ou apagar agora (sem esperar as 24 h).
  Future<void> decidirRadio(
    String artista,
    String titulo, {
    required bool permitir,
  }) async {
    final response = await _send(
      'POST',
      Uri.parse('$baseUrl/api/radio/musicas/decisao'),
      body: jsonEncode({
        'artista': artista,
        'titulo': titulo,
        'permitir': permitir,
      }),
    );
    final data = _tryJson(response.body);
    if (response.statusCode == 200 && data?['ok'] == true) return;
    final motivo = data?['motivo'];
    throw OdApiError(
      switch (motivo) {
        'nao_encontrado' => 'Essa faixa não está mais esperando decisão.',
        'ja_decidida' => 'Essa faixa já foi decidida.',
        _ => 'Não deu para decidir agora '
            '(${data?['error'] ?? response.statusCode}).',
      },
      statusCode: response.statusCode,
    );
  }

  // ---------------------------------------------------------------------//
  // Vigia da Rede (ordem do dono, 19/11): o aviso de dispositivo novo no   //
  // Telegram/app mandava "responda quando reconhecer" sem botão na tela.    //
  // Estas três rotas são as MESMAS actions do chat e do painel /admin.     //
  // ---------------------------------------------------------------------//

  /// GET /admin/vigia — dispositivos desconhecidos e eventos de segurança
  /// pendentes no Vigia da Rede.
  Future<OdVigiaEstado> getVigiaEstado() async {
    final response = await _send('GET', Uri.parse('$baseUrl/admin/vigia'));
    final data = _tryJson(response.body);
    if (response.statusCode == 200) {
      final pendentes = ((data?['pendentes'] as List?) ?? const [])
          .whereType<Map<String, dynamic>>()
          .map(OdDispositivoPendente.fromJson)
          .toList();
      final seguranca = ((data?['pendentes_seguranca'] as List?) ?? const [])
          .whereType<Map<String, dynamic>>()
          .map(OdEventoSeguranca.fromJson)
          .toList();
      return OdVigiaEstado(
        pendentes: pendentes,
        pendentesSeguranca: seguranca,
      );
    }
    throw OdApiError(
      response.statusCode == 403 || response.statusCode == 401
          ? 'Só o dono vê os dispositivos pendentes da rede.'
          : 'Vigia da Rede indisponível: '
              '${data?['error'] ?? response.statusCode}',
      statusCode: response.statusCode,
    );
  }

  /// GET /admin/vigia — dispositivos desconhecidos pendentes, com nome,
  /// última vista e se estão conectados AGORA.
  Future<List<OdDispositivoPendente>> listVigiaPendentes() async {
    final estado = await getVigiaEstado();
    return estado.pendentes;
  }

  /// POST /admin/vigia/conhecer — reconhece o aparelho (os avisos param).
  Future<String> conhecerDispositivo(String mac, {String nome = ''}) async {
    return _responderVigia('conhecer', {'alvo': mac, 'nome': nome});
  }

  /// POST /admin/vigia/conhecer — reconhece os eventos de segurança pendentes
  /// (mesmo caminho do "reconhece a segurança" no chat).
  Future<String> conhecerSeguranca() async {
    return _responderVigia('conhecer', {'alvo': 'seguranca'});
  }

  /// POST /admin/vigia/bloquear — põe o MAC na lista de negação do roteador
  /// (modo de operador; pode levar até ~2 min).
  Future<String> bloquearDispositivo(String mac) async {
    return _responderVigia('bloquear', {'alvo': mac});
  }

  Future<String> _responderVigia(
    String acao,
    Map<String, dynamic> corpo,
  ) async {
    final response = await _send(
      'POST',
      Uri.parse('$baseUrl/admin/vigia/$acao'),
      body: jsonEncode(corpo),
    );
    final data = _tryJson(response.body);
    if (response.statusCode == 200 && data?['ok'] == true) {
      return (data?['mensagem'] as String?) ??
          (acao == 'conhecer'
              ? 'Dispositivo reconhecido.'
              : 'Bloqueio executado.');
    }
    throw OdApiError(
      response.statusCode == 403 || response.statusCode == 401
          ? 'Só o dono reconhece ou bloqueia dispositivos da rede.'
          : (data?['error'] as String?) ??
              'Não deu para concluir agora '
                  '(${data?['error'] ?? response.statusCode}).',
      statusCode: response.statusCode,
    );
  }

  // ---------------------------------------------------------------------//
  // Curadoria do acervo (pedido do dono, 17/11): excluir música que não     //
  // gosta, impedir que ela volte e liberar músicas escolhidas de cantores //
  // bloqueados. Só o dono (papel admin) — o servidor recusa 403.         //
  // ---------------------------------------------------------------------//

  /// Resposta comum das rotas de curadoria (todas devolvem as listas).
  OdCuradoria _curadoriaDa(http.Response response) {
    final data = _tryJson(response.body);
    if (response.statusCode == 200 && data?['ok'] == true) {
      return OdCuradoria.fromJson(data!);
    }
    throw OdApiError(
      response.statusCode == 403 || response.statusCode == 401
          ? 'Só o dono pode curar o acervo da rádio.'
          : switch (data?['motivo']) {
              'musica_nao_encontrada' => 'Essa faixa não está mais no acervo.',
              'banco_acervo_inexistente' =>
                'O acervo não está acessível agora — tente de novo.',
              _ => switch (data?['error']) {
                  'nao_estava_na_lista' => 'Esse item não está mais na lista.',
                  'artista_e_titulo_obrigatorios' =>
                    'Preencha artista e título.',
                  'caminho_obrigatorio' => 'Escolha a faixa do acervo.',
                  final outro => 'Curadoria falhou '
                      '(${outro ?? response.statusCode}).',
                },
            },
      statusCode: response.statusCode,
    );
  }

  /// GET /api/radio/musicas?q= — acervo filtrado + as três listas.
  Future<OdCuradoria> buscarCuradoria({String termo = '', int limite = 200}) async {
    final params = <String, String>{'limite': '$limite'};
    final busca = termo.trim();
    if (busca.isNotEmpty) params['q'] = busca;
    final response = await _send(
      'GET',
      Uri.parse('$baseUrl/api/radio/musicas').replace(queryParameters: params),
    );
    return _curadoriaDa(response);
  }

  /// POST /api/radio/musicas/excluir — apaga a faixa do acervo.
  ///
  /// `bloquear: true` também grava o par na lista negra (na tela: "Excluir e
  /// bloquear"). Apagar SEM bloquear é a ordem do dono de 17/11 — a faixa
  /// pode ser baixada de novo num pedido futuro.
  Future<OdCuradoria> excluirMusicaDoAcervo(
    String caminho, {
    bool bloquear = false,
  }) async {
    final response = await _send(
      'POST',
      Uri.parse('$baseUrl/api/radio/musicas/excluir'),
      body: jsonEncode({'caminho': caminho, 'bloquear': bloquear}),
    );
    return _curadoriaDa(response);
  }

  /// POST /api/radio/musicas/bloqueadas — a música não toca mais.
  Future<OdCuradoria> bloquearMusica(String artista, String titulo) async {
    final response = await _send(
      'POST',
      Uri.parse('$baseUrl/api/radio/musicas/bloqueadas'),
      body: jsonEncode({'artista': artista, 'titulo': titulo}),
    );
    return _curadoriaDa(response);
  }

  /// DELETE /api/radio/musicas/bloqueadas — devolve a música à rádio.
  Future<OdCuradoria> desbloquearMusica(String artista, String titulo) async {
    final response = await _send(
      'DELETE',
      Uri.parse('$baseUrl/api/radio/musicas/bloqueadas'),
      body: jsonEncode({'artista': artista, 'titulo': titulo}),
    );
    return _curadoriaDa(response);
  }

  /// POST /api/radio/musicas/excecoes — o cantor segue bloqueado, mas ESTA
  /// música não é apagada depois de tocar.
  Future<OdCuradoria> adicionarExcecao(String artista, String titulo) async {
    final response = await _send(
      'POST',
      Uri.parse('$baseUrl/api/radio/musicas/excecoes'),
      body: jsonEncode({'artista': artista, 'titulo': titulo}),
    );
    return _curadoriaDa(response);
  }

  /// DELETE /api/radio/musicas/excecoes — tira a exceção.
  Future<OdCuradoria> removerExcecao(String artista, String titulo) async {
    final response = await _send(
      'DELETE',
      Uri.parse('$baseUrl/api/radio/musicas/excecoes'),
      body: jsonEncode({'artista': artista, 'titulo': titulo}),
    );
    return _curadoriaDa(response);
  }

  // ---------------------------------------------------------------------//
  // Rádio no app (02/12): ao vivo + quarentena auditável. O dono ouve as   //
  // faixas em revisão pelo celular (o PC dele estava sem som) e decide ali  //
  // mesmo: aprovar, corrigir ou apagar. Áudio exige credencial, então as   //
  // faixas são BAIXADAS com o header e tocadas dos bytes (a lib de áudio   //
  // não manda X-API-Key).                                                   //
  // ---------------------------------------------------------------------//

  /// URL do stream ao vivo (`/radio.mp3`).
  ///
  /// Mesma régua do site: por HTTPS (Funnel) o stream sai da própria origem
  /// em `/radio.mp3`; por HTTP (LAN/tailnet) vai direto no AzuraCast, porta
  /// 8600 do mesmo host.
  Uri get radioStreamUri {
    final base = Uri.parse(baseUrl);
    if (base.scheme == 'https') {
      return base.replace(path: '/radio.mp3');
    }
    return base.replace(port: 8600, path: '/radio.mp3');
  }

  /// GET /api/radio/agora — tocando agora, próxima, últimas e ouvintes.
  Future<OdRadioAgora> getRadioAgora() async {
    final response = await _send('GET', Uri.parse('$baseUrl/api/radio/agora'));
    final data = _tryJson(response.body);
    if (response.statusCode == 200 && data != null) {
      return OdRadioAgora.fromJson(data);
    }
    throw OdApiError(
      'Rádio indisponível (${response.statusCode}).',
      statusCode: response.statusCode,
    );
  }

  /// GET /api/mapa/estilo — estilo do mapa nativo MapLibre (nº 7, 31/12).
  ///
  /// O servidor devolve `{ok, modo, fonte, estilo}` já com URLs absolutas
  /// (base no host da requisição). `modo` é `offline` quando o
  /// `site/maps/brasil.pmtiles` existe, ou `online` (raster OSM).
  Future<OdMapaEstilo> getMapaEstilo() async {
    final response = await _send(
      'GET',
      Uri.parse('$baseUrl/api/mapa/estilo'),
    );
    final data = _tryJson(response.body);
    if (response.statusCode == 200 &&
        data != null &&
        data['ok'] == true &&
        data['estilo'] is Map) {
      return OdMapaEstilo.fromJson(data);
    }
    throw OdApiError(
      'Mapa indisponível (${response.statusCode}).',
      statusCode: response.statusCode,
    );
  }

  /// GET /api/radio/pro/dados?q= — Área do ouvinte (nº 7, 31/12):
  /// tocando agora, letra, catálogo do acervo e os meus pedidos.
  ///
  /// Só com sessão do ouvinte: sem login o servidor responde 401.
  Future<OdRadioOuvinte> getRadioOuvinte({String busca = ''}) async {
    final termo = busca.trim();
    final response = await _send(
      'GET',
      Uri.parse('$baseUrl/api/radio/pro/dados')
          .replace(queryParameters: termo.isEmpty ? null : {'q': termo}),
    );
    final data = _tryJson(response.body);
    if (response.statusCode == 200 && data != null && data['ok'] == true) {
      return OdRadioOuvinte.fromJson(data);
    }
    if (response.statusCode == 401) {
      throw OdApiError(
        'Entre com sua conta (aba Config) para usar a área do ouvinte.',
        statusCode: 401,
      );
    }
    throw OdApiError(
      'Área do ouvinte indisponível (${response.statusCode}).',
      statusCode: response.statusCode,
    );
  }

  /// GET /api/radio/pro/traducao — tradução da letra do ar.
  ///
  /// Sem letra (ou fora do ar) devolve `Ok: false` com o motivo; não é erro.
  Future<OdRadioTraducao> getRadioTraducao() async {
    final response = await _send(
      'GET',
      Uri.parse('$baseUrl/api/radio/pro/traducao'),
    );
    final data = _tryJson(response.body);
    if (response.statusCode == 401) {
      throw OdApiError(
        'Entre com sua conta (aba Config) para usar a área do ouvinte.',
        statusCode: 401,
      );
    }
    if (response.statusCode == 200 && data != null && data['ok'] == true) {
      final trad = (data['traducao'] as Map?)?.cast<String, dynamic>() ?? {};
      return OdRadioTraducao(
        ok: trad['ok'] == true,
        texto: (trad['texto'] as String?) ?? '',
        motivo: (trad['motivo'] as String?) ?? '',
      );
    }
    return const OdRadioTraducao(ok: false, texto: '', motivo: 'indisponivel');
  }

  /// POST /api/radio/pro/pedido — pedido do ouvinte logado.
  ///
  /// Manda `caminho` (do catálogo) OU `link` (YouTube), com `recado`
  /// opcional. Erros viram [OdApiError] com a mesma mensagem do site.
  Future<OdRadioPedidoResposta> pedirMusica({
    String caminho = '',
    String link = '',
    String recado = '',
  }) async {
    final corpo = <String, dynamic>{'recado': recado};
    if (link.trim().isNotEmpty) {
      corpo['link'] = link.trim();
    } else {
      corpo['caminho'] = caminho;
    }
    final response = await _send(
      'POST',
      Uri.parse('$baseUrl/api/radio/pro/pedido'),
      body: jsonEncode(corpo),
    );
    final data = _tryJson(response.body);
    if (response.statusCode == 201 && data != null && data['ok'] == true) {
      return OdRadioPedidoResposta(
        ok: true,
        baixando: data['baixando'] == true,
        fila: (data['fila'] as String?) ?? '',
        pedidos: ((data['pedidos'] as List?) ?? const [])
            .whereType<Map<String, dynamic>>()
            .map(OdRadioPedido.fromJson)
            .toList(),
      );
    }
    final erro = (data?['error'] as String?) ?? '';
    final mensagem = switch (erro) {
      'musica_repetida' =>
        'Essa música já está no servidor ou já foi pedida.',
      'link_invalido' =>
        'Link inválido — mande um link de vídeo ou playlist do YouTube.',
      'recado_longo' => 'O recado passa de 200 caracteres.',
      'limite_tempo' =>
        'Você pediu há pouco — espere 30 minutos para pedir de novo.',
      'login_obrigatorio' =>
        'Entre com sua conta (aba Config) para pedir música.',
      _ => response.statusCode == 429
          ? 'Você pediu há pouco — espere 30 minutos para pedir de novo.'
          : response.statusCode == 401
              ? 'Entre com sua conta (aba Config) para pedir música.'
              : 'Não deu para registrar o pedido agora.',
    };
    throw OdApiError(mensagem, statusCode: response.statusCode, details: data);
  }

  /// GET /api/radio/quarentena?motivo=&ordenar= — a fila de revisão.
  Future<OdQuarentena> getQuarentena({
    String motivo = '',
    String ordenar = '',
  }) async {
    final params = <String, String>{};
    if (motivo.isNotEmpty) params['motivo'] = motivo;
    if (ordenar.isNotEmpty) params['ordenar'] = ordenar;
    final response = await _send(
      'GET',
      Uri.parse('$baseUrl/api/radio/quarentena')
          .replace(queryParameters: params.isEmpty ? null : params),
    );
    return _quarentenaDa(response);
  }

  /// Resposta comum das rotas da quarentena (todas devolvem a lista).
  OdQuarentena _quarentenaDa(http.Response response) {
    final data = _tryJson(response.body);
    if (response.statusCode == 200 && data?['ok'] == true) {
      return OdQuarentena.fromJson(data!);
    }
    throw OdApiError(
      response.statusCode == 403 || response.statusCode == 401
          ? 'Só o dono pode rever a quarentena.'
          : switch (data?['error']) {
              'confirmacao_obrigatoria' => 'Confirme a exclusão.',
              'nenhuma_aprovada' => 'Nenhuma faixa foi aprovada.',
              'id_obrigatorio' => 'Escolha a faixa.',
              final outro => 'Quarentena falhou '
                  '(${outro ?? response.statusCode}).',
            },
      statusCode: response.statusCode,
    );
  }

  /// GET /api/radio/quarentena/audio?id=revisar/... — bytes da faixa.
  ///
  /// O servidor serve com `Range` e `no-store`; aqui baixamos a faixa
  /// inteira (as maiores têm ~11 MB) e tocamos da memória — assim o header
  /// de credencial viaja sem depender do player.
  Future<Uint8List> getQuarentenaAudio(String id) async {
    final response = await _send(
      'GET',
      Uri.parse('$baseUrl/api/radio/quarentena/audio')
          .replace(queryParameters: {'id': id}),
    );
    if (response.statusCode == 200) return response.bodyBytes;
    throw OdApiError(
      response.statusCode == 404
          ? 'Essa faixa não está mais na quarentena.'
          : 'Áudio indisponível (${response.statusCode}).',
      statusCode: response.statusCode,
    );
  }

  /// GET /api/radio/quarentena/acervo-audio?caminho=acervo/... — a versão
  /// que já está no acervo, para comparar antes de decidir.
  Future<Uint8List> getAcervoAudio(String caminho) async {
    final response = await _send(
      'GET',
      Uri.parse('$baseUrl/api/radio/quarentena/acervo-audio')
          .replace(queryParameters: {'caminho': caminho}),
    );
    if (response.statusCode == 200) return response.bodyBytes;
    throw OdApiError(
      'Versão do acervo indisponível (${response.statusCode}).',
      statusCode: response.statusCode,
    );
  }

  /// POST /api/radio/quarentena/aprovar — a faixa entra em `acervo/<gênero>`.
  Future<OdQuarentena> aprovarQuarentena(
    String id, {
    String genero = '',
  }) async {
    final response = await _send(
      'POST',
      Uri.parse('$baseUrl/api/radio/quarentena/aprovar'),
      body: jsonEncode({'id': id, if (genero.isNotEmpty) 'genero': genero}),
    );
    return _quarentenaDa(response);
  }

  /// POST /api/radio/quarentena/apagar — apaga a faixa (exige confirmação).
  Future<OdQuarentena> apagarQuarentena(String id) async {
    final response = await _send(
      'POST',
      Uri.parse('$baseUrl/api/radio/quarentena/apagar'),
      body: jsonEncode({'id': id, 'confirmar': true}),
    );
    return _quarentenaDa(response);
  }

  /// POST /api/radio/quarentena/editar — corrige artista/título.
  Future<OdQuarentena> editarQuarentena(
    String id, {
    String? artista,
    String? titulo,
  }) async {
    final response = await _send(
      'POST',
      Uri.parse('$baseUrl/api/radio/quarentena/editar'),
      body: jsonEncode({
        'id': id,
        if (artista != null) 'artista': artista,
        if (titulo != null) 'titulo': titulo,
      }),
    );
    return _quarentenaDa(response);
  }

  // ---------------------------------------------------------------------//
  // Marketplace de plugins (02/12): catálogo assinado, instalação e reviews.//
  // As rotas sempre existiram, mas respondiam 503 porque o servidor nunca   //
  // ligava o serviço (APIConfig sem o campo) — corrigido em 02/12.        //
  // ---------------------------------------------------------------------//

  /// GET /admin/marketplace/catalogo — plugins com filtros.
  Future<OdMarketplaceCatalogo> getMarketplaceCatalogo({
    String categoria = '',
    String tag = '',
    String busca = '',
  }) async {
    final params = <String, String>{};
    if (categoria.isNotEmpty) params['categoria'] = categoria;
    if (tag.isNotEmpty) params['tag'] = tag;
    if (busca.isNotEmpty) params['query'] = busca;
    final response = await _send(
      'GET',
      Uri.parse('$baseUrl/admin/marketplace/catalogo')
          .replace(queryParameters: params.isEmpty ? null : params),
    );
    final data = _tryJson(response.body);
    if (response.statusCode == 200 && data != null) {
      return OdMarketplaceCatalogo.fromJson(data);
    }
    throw OdApiError(_erroMarketplace(response.statusCode, data),
        statusCode: response.statusCode);
  }

  /// GET /admin/marketplace/instalados — ids instalados no servidor.
  Future<Set<String>> getPluginsInstalados() async {
    final response = await _send(
      'GET',
      Uri.parse('$baseUrl/admin/marketplace/instalados'),
    );
    final data = _tryJson(response.body);
    if (response.statusCode == 200 && data != null) {
      return ((data['instalados'] as List?) ?? const [])
          .whereType<Map<String, dynamic>>()
          .map((p) => (p['id'] as String?) ?? '')
          .where((id) => id.isNotEmpty)
          .toSet();
    }
    throw OdApiError(_erroMarketplace(response.statusCode, data),
        statusCode: response.statusCode);
  }

  /// GET /admin/marketplace/reviews/{id} + .../reviews/media/{id}.
  Future<OdPluginReviews> getPluginReviews(String id) async {
    final reviewsResp = await _send(
      'GET',
      Uri.parse('$baseUrl/admin/marketplace/reviews/$id'),
    );
    final dados = _tryJson(reviewsResp.body);
    if (reviewsResp.statusCode != 200 || dados == null) {
      throw OdApiError(_erroMarketplace(reviewsResp.statusCode, dados),
          statusCode: reviewsResp.statusCode);
    }
    var media = 0.0;
    var total = ((dados['reviews'] as List?) ?? const []).length;
    final mediaResp = await _send(
      'GET',
      Uri.parse('$baseUrl/admin/marketplace/reviews/media/$id'),
    );
    final dadosMedia = _tryJson(mediaResp.body);
    if (mediaResp.statusCode == 200 && dadosMedia != null) {
      media = (dadosMedia['media'] as num?)?.toDouble() ?? 0;
      total = (dadosMedia['total'] as num?)?.toInt() ?? total;
    }
    return OdPluginReviews(
      media: media,
      total: total,
      reviews: ((dados['reviews'] as List?) ?? const [])
          .whereType<Map<String, dynamic>>()
          .map(OdPluginReview.fromJson)
          .toList(),
    );
  }

  /// POST /admin/marketplace/instalar/{id}.
  Future<void> instalarPlugin(String id) async {
    final response = await _send(
      'POST',
      Uri.parse('$baseUrl/admin/marketplace/instalar/$id'),
    );
    if (response.statusCode == 200) return;
    throw OdApiError(
      _erroMarketplace(response.statusCode, _tryJson(response.body)),
      statusCode: response.statusCode,
    );
  }

  /// POST /admin/marketplace/desinstalar/{id}.
  Future<void> desinstalarPlugin(String id) async {
    final response = await _send(
      'POST',
      Uri.parse('$baseUrl/admin/marketplace/desinstalar/$id'),
    );
    if (response.statusCode == 200) return;
    throw OdApiError(
      _erroMarketplace(response.statusCode, _tryJson(response.body)),
      statusCode: response.statusCode,
    );
  }

  /// POST /admin/marketplace/reviews/{id} — 1 a 5 estrelas + texto.
  Future<void> avaliarPlugin(
    String id, {
    required int estrelas,
    String texto = '',
  }) async {
    final response = await _send(
      'POST',
      Uri.parse('$baseUrl/admin/marketplace/reviews/$id'),
      body: jsonEncode({'estrelas': estrelas, 'texto': texto}),
    );
    if (response.statusCode == 200) return;
    throw OdApiError(
      _erroMarketplace(response.statusCode, _tryJson(response.body)),
      statusCode: response.statusCode,
    );
  }

  /// Mensagem de erro do marketplace (o 503 é "servidor sem serviço").
  String _erroMarketplace(int status, Map<String, dynamic>? data) {
    if (status == 503) return 'Marketplace indisponível no servidor.';
    if (status == 403 || status == 401) {
      return 'Só o dono usa o marketplace.';
    }
    return switch (data?['error']) {
      'ja_instalado' => 'Esse plugin já está instalado.',
      'plugin_nao_encontrado_no_catalogo' => 'Plugin não está no catálogo.',
      'estrelas_invalidas' => 'Escolha de 1 a 5 estrelas.',
      'nao_instalado' => 'Esse plugin não está instalado.',
      'marketplace_indisponivel' => 'Marketplace indisponível no servidor.',
      final outro => 'Marketplace falhou (${outro ?? status}).',
    };
  }

  /// SSE GET /admin/downloads/events — progresso AO VIVO (Parte D).
  ///
  /// O servidor abre com um evento `snapshot` (fila inteira) e depois
  /// empurra `estado`/`progresso`/`removido` a cada transição, com
  /// `: ping` de 15 s no meio. O timeout vale SÓ para a abertura: depois
  /// disso o stream vive de ping em ping. Quando ele cai (restart do
  /// servidor, troca de rede), o stream termina sozinho — a tela, nesse
  /// caso, volta para o polling de 5 s e tenta reassinar (mesmo contrato
  /// do chat, que cai do WebSocket para o REST).
  Stream<OdDownloadEvent> streamDownloads() async* {
    final owned = _injectedClient == null;
    final client = _injectedClient ??
        IOClient(HttpClient()..connectionTimeout = connectTimeout);
    try {
      final request = http.Request(
        'GET',
        Uri.parse('$baseUrl/admin/downloads/events'),
      )..headers.addAll(_headers);
      final streamed = await client.send(request).timeout(
            requestTimeout,
            onTimeout: () => throw TimeoutException(
              'sem resposta do servidor em ${requestTimeout.inSeconds}s',
            ),
          );
      if (streamed.statusCode != 200) {
        final corpo = await streamed.stream.bytesToString();
        final data = _tryJson(corpo);
        throw OdApiError(
          'Stream de downloads recusado: '
          '${data?['error'] ?? streamed.statusCode}',
          statusCode: streamed.statusCode,
        );
      }
      var buffer = '';
      await for (final pedaco in streamed.stream.transform(utf8.decoder)) {
        buffer += pedaco;
        final partes = buffer.split('\n\n');
        buffer = partes.removeLast();
        for (final parte in partes) {
          final linha = parte
              .split('\n')
              .firstWhere((l) => l.startsWith('data: '), orElse: () => '');
          if (linha.isEmpty) continue; // ": ping" — mantém o canal vivo
          final pacote = _tryJson(linha.substring(6));
          if (pacote != null) {
            yield OdDownloadEvent.fromJson(pacote);
          }
        }
      }
    } finally {
      if (owned) client.close();
    }
  }

  /// SSE da Task Queue (GET /admin/tasks/events).
  ///
  /// Mesmo contrato dos downloads: abre com `snapshot` (fila inteira +
  /// métricas) e depois empurra `task_created`/`task_started`/
  /// `task_completed`/`task_failed`/`task_retried`/`task_dead_letter`
  /// a cada transição; keepalive `: ping` a cada 15 s. Quando o stream
  /// cai (restart do od-core, troca de rede), termina sozinho — a tela
  /// volta para polling de 5 s e tenta reassinar.
  Stream<OdTaskEvent> streamTasks() async* {
    final owned = _injectedClient == null;
    final client = _injectedClient ??
        IOClient(HttpClient()..connectionTimeout = connectTimeout);
    try {
      final request = http.Request(
        'GET',
        Uri.parse('$baseUrl/admin/tasks/events'),
      )..headers.addAll(_headers);
      final streamed = await client.send(request).timeout(
            requestTimeout,
            onTimeout: () => throw TimeoutException(
              'sem resposta do servidor em ${requestTimeout.inSeconds}s',
            ),
          );
      if (streamed.statusCode != 200) {
        final corpo = await streamed.stream.bytesToString();
        final data = _tryJson(corpo);
        throw OdApiError(
          'Stream de tarefas recusado: '
          '${data?['error'] ?? streamed.statusCode}',
          statusCode: streamed.statusCode,
        );
      }
      var buffer = '';
      await for (final pedaco in streamed.stream.transform(utf8.decoder)) {
        buffer += pedaco;
        final partes = buffer.split('\n\n');
        buffer = partes.removeLast();
        for (final parte in partes) {
          final linha = parte
              .split('\n')
              .firstWhere((l) => l.startsWith('data: '), orElse: () => '');
          if (linha.isEmpty) continue; // ": ping" — mantém o canal vivo
          final pacote = _tryJson(linha.substring(6));
          if (pacote != null) {
            yield OdTaskEvent.fromJson(pacote);
          }
        }
      }
    } finally {
      if (owned) client.close();
    }
  }
}

/// Mensagem vinda do histórico da conta (GET /history/{user_id}).
///
/// O servidor grava role 'user'/'assistant' (e 'system' para avisos); o app
/// exibe 'assistant' e 'system' como lado do OD.
class OdHistoryMessage {
  final String role;
  final String content;
  final DateTime timestamp;

  /// Quem/resposta gravada pelo servidor (llm_used do turno).
  final String answeredBy;

  /// ID da mensagem no servidor (PK do banco).
  final int? serverId;

  OdHistoryMessage({
    required this.role,
    required this.content,
    double? ts,
    this.answeredBy = '',
    this.serverId,
  }) : timestamp = ts == null
            ? DateTime.now()
            : DateTime.fromMillisecondsSinceEpoch((ts * 1000).round());

  bool get isUser => role == 'user';
}

/// Peça do Registro Mestre (projeção PÚBLICA de GET /registry/{codigo}).
///
/// Preço e notas internas NUNCA chegam aqui — o servidor não os envia.
class OdRegistryItem {
  final String publicId;
  final String? engravedCode;
  final String name;
  final String? collection;
  final String kind;    // 'exclusiva' | 'publica'
  final String status;  // 'estoque' | 'vendida' | 'registrada'
  final String? ownerUsername;  // só quando status == 'registrada'
  final bool registered;
  final String? photoUrl;       // /registry/{id}/photo quando existe

  OdRegistryItem({
    required this.publicId,
    required this.engravedCode,
    required this.name,
    required this.collection,
    required this.kind,
    required this.status,
    required this.ownerUsername,
    required this.registered,
    required this.photoUrl,
  });

  factory OdRegistryItem.fromJson(Map<String, dynamic> json) {
    return OdRegistryItem(
      publicId: (json['public_id'] as String?) ?? '',
      engravedCode: json['engraved_code'] as String?,
      name: (json['name'] as String?) ?? '',
      collection: json['collection'] as String?,
      kind: (json['kind'] as String?) ?? 'exclusiva',
      status: (json['status'] as String?) ?? 'estoque',
      ownerUsername: json['owner_username'] as String?,
      registered: json['registered'] == true,
      photoUrl: json['photo'] as String?,
    );
  }

  /// Selo para a tela: (texto, éAlerta) — ambar para "vendida" (aguardando
  /// registro), verde para estoque/registrada.
  (String, bool) get selo => switch (status) {
        'vendida' => ('Peça autêntica · vendida', true),
        'registrada' => ('Peça autêntica · registrada', false),
        _ => ('Peça autêntica', false),
      };

  String get statusLabel => switch (status) {
        'vendida' => 'Vendida',
        'registrada' => 'Registrada',
        _ => 'Em estoque',
      };
}

/// Mensagem da sala de bate-papo de uma peça (registry_chat).
class OdRegistryMessage {
  final int id;
  final String username;
  final String text;
  final DateTime createdAt;

  OdRegistryMessage({
    required this.id,
    required this.username,
    required this.text,
    required this.createdAt,
  });

  factory OdRegistryMessage.fromJson(Map<String, dynamic> json) {
    final ts = (json['created_at'] as num?)?.toDouble() ?? 0;
    return OdRegistryMessage(
      id: (json['id'] as num?)?.toInt() ?? 0,
      username: (json['username'] as String?) ?? '?',
      text: (json['text'] as String?) ?? '',
      createdAt: ts <= 0
          ? DateTime.now()
          : DateTime.fromMillisecondsSinceEpoch((ts * 1000).round()),
    );
  }
}

/// Um job da fila de downloads (Parte D do NOMAD).
///
/// Status do servidor (pt-BR): `na_fila` → `baixando` → `concluido`,
/// com `aguardando` (janela de retry com backoff) no meio e `erro`/
/// `cancelado` como desfechos terminais.
class OdDownload {
  final String id;
  final String url;
  final String destino;
  final String nome;
  final String status;
  final int bytesFeitos;

  /// -1 = o servidor não anunciou o tamanho (aí não há barra %).
  final int bytesTotal;
  final double? pct;
  final int tentativas;
  final int maxTentativas;
  final String erro;
  final String sha256;
  final String sha256Real;

  OdDownload({
    required this.id,
    required this.url,
    required this.destino,
    required this.nome,
    required this.status,
    required this.bytesFeitos,
    required this.bytesTotal,
    required this.pct,
    required this.tentativas,
    required this.maxTentativas,
    required this.erro,
    required this.sha256,
    required this.sha256Real,
  });

  factory OdDownload.fromJson(Map<String, dynamic> json) {
    return OdDownload(
      id: (json['id'] as String?) ?? '',
      url: (json['url'] as String?) ?? '',
      destino: (json['destino'] as String?) ?? '',
      nome: (json['nome'] as String?) ?? '',
      status: (json['status'] as String?) ?? 'na_fila',
      bytesFeitos: (json['bytes_feitos'] as num?)?.toInt() ?? 0,
      bytesTotal: (json['bytes_total'] as num?)?.toInt() ?? -1,
      pct: (json['pct'] as num?)?.toDouble(),
      tentativas: (json['tentativas'] as num?)?.toInt() ?? 0,
      maxTentativas: (json['max_tentativas'] as num?)?.toInt() ?? 0,
      erro: (json['erro'] as String?) ?? '',
      sha256: (json['sha256'] as String?) ?? '',
      sha256Real: (json['sha256_real'] as String?) ?? '',
    );
  }

  /// Job ainda em andamento (aceita cancelar / não aceita apagar).
  bool get ativo =>
      status == 'na_fila' || status == 'baixando' || status == 'aguardando';

  bool get terminal => !ativo;

  String get statusLabel => switch (status) {
        'baixando' => 'Baixando',
        'aguardando' => 'Retry agendado',
        'concluido' => 'Concluído',
        'erro' => 'Erro',
        'cancelado' => 'Cancelado',
        _ => 'Na fila',
      };

  String get bytesLabel =>
      '${formatarBytes(bytesFeitos)}'
      '${bytesTotal > 0 ? ' / ${formatarBytes(bytesTotal)}' : ''}';

  String get pctLabel => pct != null ? '${(pct! * 100).round()}%' : '';
}

/// Faixa esperando a decisão de 24 h do dono (GET /api/radio/musicas).
///
/// `motivo` diz por que entrou: `cantor` (artista na lista de indesejados) ou
/// `musica` (só aquela faixa bloqueada). `segundosRestantes` vem pronto do
/// servidor; o app só formata — nada de relógio próprio divergindo do prazo.
/// Faixa do acervo como a curadoria vê (GET /api/radio/musicas).
///
/// `bloqueada` = a MÚSICA está na lista negra; `artistaBloqueado` = o CANTOR
/// está na lista de indesejados. É o que a tela mostra para o dono entender
/// por que aquela faixa sairia do ar.
class OdMusicaAcervo {
  final String caminho;
  final String artista;
  final String titulo;
  final bool bloqueada;
  final bool artistaBloqueado;

  OdMusicaAcervo({
    required this.caminho,
    required this.artista,
    required this.titulo,
    required this.bloqueada,
    required this.artistaBloqueado,
  });

  factory OdMusicaAcervo.fromJson(Map<String, dynamic> json) => OdMusicaAcervo(
        caminho: (json['caminho'] as String?) ?? '',
        artista: (json['artista'] as String?) ?? '',
        titulo: (json['titulo'] as String?) ?? '',
        bloqueada: json['bloqueada'] == true,
        artistaBloqueado: json['artista_bloqueado'] == true,
      );

  String get nome =>
      artista.isEmpty ? titulo : '$artista — $titulo';

  /// Selo curto do estado da faixa ("bloqueada", "cantor bloqueado" ou "").
  String get selo => bloqueada
      ? 'bloqueada'
      : (artistaBloqueado ? 'cantor bloqueado' : '');
}

/// Par Artista/Título das listas de curadoria (bloqueadas e exceções).
class OdParMusica {
  final String artista;
  final String titulo;

  OdParMusica({required this.artista, required this.titulo});

  factory OdParMusica.fromJson(Map<String, dynamic> json) => OdParMusica(
        artista: (json['artista'] as String?) ?? '',
        titulo: (json['titulo'] as String?) ?? '',
      );

  String get nome =>
      artista.isEmpty ? titulo : '$artista — $titulo';
}

/// Resposta inteira da curadoria: o acervo da busca + as três listas.
///
/// Toda rota de curadoria devolve este mesmo bloco (o servidor repinta tudo
/// numa chamada só), então a tela nunca fica com metade velha.
class OdCuradoria {
  final List<OdMusicaAcervo> musicas;
  final List<OdParMusica> bloqueadas;
  final List<OdParMusica> excecoes;
  final List<OdDecisaoRadio> decisoes;
  final int horasDecisao;

  OdCuradoria({
    required this.musicas,
    required this.bloqueadas,
    required this.excecoes,
    required this.decisoes,
    required this.horasDecisao,
  });

  factory OdCuradoria.fromJson(Map<String, dynamic> json) {
    List<OdParMusica> pares(String campo) =>
        ((json[campo] as List?) ?? const [])
            .whereType<Map<String, dynamic>>()
            .map(OdParMusica.fromJson)
            .toList();
    return OdCuradoria(
      musicas: ((json['musicas'] as List?) ?? const [])
          .whereType<Map<String, dynamic>>()
          .map(OdMusicaAcervo.fromJson)
          .toList(),
      bloqueadas: pares('bloqueadas'),
      excecoes: pares('excecoes'),
      decisoes: ((json['decisoes'] as List?) ?? const [])
          .whereType<Map<String, dynamic>>()
          .map(OdDecisaoRadio.fromJson)
          .toList(),
      horasDecisao: (json['horas_decisao'] as num?)?.toInt() ?? 24,
    );
  }
}

class OdDecisaoRadio {
  final String artista;
  final String titulo;
  final String caminho;
  final String motivo;
  final String usuario;
  final int? segundosRestantes;

  OdDecisaoRadio({
    required this.artista,
    required this.titulo,
    required this.caminho,
    required this.motivo,
    required this.usuario,
    required this.segundosRestantes,
  });

  factory OdDecisaoRadio.fromJson(Map<String, dynamic> json) => OdDecisaoRadio(
        artista: (json['artista'] as String?) ?? '',
        titulo: (json['titulo'] as String?) ?? '',
        caminho: (json['caminho'] as String?) ?? '',
        motivo: (json['motivo'] as String?) ?? 'cantor',
        usuario: (json['usuario'] as String?) ?? '',
        segundosRestantes: (json['segundos_restantes'] as num?)?.toInt(),
      );

  String get nome =>
      artista.isEmpty ? titulo : '$artista — $titulo';

  String get motivoLabel =>
      motivo == 'musica' ? 'música bloqueada' : 'cantor bloqueado';

  /// "apaga em 23h 12min", como o painel e a página mostram.
  String get prazoLabel {
    final seg = segundosRestantes;
    if (seg == null) return 'sem prazo';
    if (seg <= 0) return 'prazo vencido — sai na próxima limpeza';
    final h = seg ~/ 3600;
    final m = (seg % 3600) ~/ 60;
    return 'apaga em ${h}h ${m}min';
  }

  String get detalhe {
    final quem = usuario.isEmpty ? '' : ' · pedido de @$usuario';
    return '$motivoLabel$quem · $prazoLabel';
  }
}

/// Formata um timestamp ISO-8601 como tempo relativo ("há X min").
String _tempoRelativo(String iso, {String prefixo = ''}) {
  final quando = DateTime.tryParse(iso);
  if (quando == null) return '';
  final seg = DateTime.now().difference(quando).inSeconds;
  if (seg < 0) return 'agora';
  if (seg < 60) return '${prefixo}agora';
  if (seg < 3600) return '${prefixo}há ${seg ~/ 60} min';
  if (seg < 86400) return '${prefixo}há ${seg ~/ 3600} h';
  return '${prefixo}há ${seg ~/ 86400} d';
}

/// Evento de segurança pendente no Vigia da Rede
/// (GET /admin/vigia → campo `pendentes_seguranca`).
class OdEventoSeguranca {
  final String origem;
  final String msg;
  final String tsEvento;

  const OdEventoSeguranca({
    required this.origem,
    required this.msg,
    required this.tsEvento,
  });

  factory OdEventoSeguranca.fromJson(Map<String, dynamic> json) =>
      OdEventoSeguranca(
        origem: (json['origem'] as String?) ?? '?',
        msg: (json['msg'] as String?) ?? '',
        tsEvento: (json['ts_evento'] as String?) ?? '',
      );

  String get quandoLabel => _tempoRelativo(tsEvento);

  String get rotulo => msg.isEmpty ? origem : '[$origem] $msg';
}

/// Estado combinado do Vigia da Rede (GET /admin/vigia).
class OdVigiaEstado {
  final List<OdDispositivoPendente> pendentes;
  final List<OdEventoSeguranca> pendentesSeguranca;

  const OdVigiaEstado({
    required this.pendentes,
    required this.pendentesSeguranca,
  });
}

/// Dispositivo desconhecido pendente no Vigia da Rede
/// (GET /admin/vigia → campo `pendentes`).
class OdDispositivoPendente {
  final int numero;
  final String mac;
  final String ip;
  final String fabricante;
  final String nome;

  /// `true` conectado agora, `false` fora da rede, `null` sem informação
  /// (linha de estado antiga) — nunca inventa status.
  final bool? conectado;
  final String ultimaVez;
  final String desde;

  const OdDispositivoPendente({
    required this.numero,
    required this.mac,
    required this.ip,
    required this.fabricante,
    required this.nome,
    required this.conectado,
    required this.ultimaVez,
    required this.desde,
  });

  factory OdDispositivoPendente.fromJson(Map<String, dynamic> json) =>
      OdDispositivoPendente(
        numero: (json['n'] as num?)?.toInt() ?? 0,
        mac: (json['mac'] as String?) ?? '?',
        ip: (json['ip'] as String?) ?? '?',
        fabricante: (json['fabricante'] as String?) ?? '?',
        nome: (json['nome'] as String?) ?? '',
        conectado: json['conectado'] as bool?,
        ultimaVez: (json['ultima_vez'] as String?) ?? '',
        desde: (json['desde'] as String?) ?? '',
      );

  /// "A2:E5:… — Galaxy S23 (samsung, 192.168.0.186)"
  String get rotulo {
    final quem = nome.isEmpty ? mac : '$mac — $nome';
    return '$quem ($fabricante, $ip)';
  }

  String get statusLabel {
    if (conectado == true) return 'conectado agora';
    if (conectado == false) return 'fora da rede';
    return 'sem informação de conexão';
  }

  /// "visto há 1 min" a partir do ISO do servidor ('' se ilegível).
  String get ultimaVezLabel => _tempoRelativo(ultimaVez, prefixo: 'visto ');

  /// "pendente desde 16/11" ('' quando não há data).
  String get desdeLabel {
    final quando = DateTime.tryParse(desde);
    if (quando == null) return '';
    final dia = quando.day.toString().padLeft(2, '0');
    final mes = quando.month.toString().padLeft(2, '0');
    return 'pendente desde $dia/$mes';
  }

  String get detalhe => [
        statusLabel,
        ultimaVezLabel,
        desdeLabel,
      ].where((p) => p.isNotEmpty).join(' · ');
}

/// Resumo da fila (GET /admin/downloads → campo `resumo`).
class OdDownloadsResumo {
  final int total;
  final int ativas;
  final int naFila;
  final int baixando;
  final int aguardando;
  final int concluidos;
  final int erros;
  final int cancelados;
  final int bytesBaixados;

  const OdDownloadsResumo({
    required this.total,
    required this.ativas,
    required this.naFila,
    required this.baixando,
    required this.aguardando,
    required this.concluidos,
    required this.erros,
    required this.cancelados,
    required this.bytesBaixados,
  });

  factory OdDownloadsResumo.fromJson(Map<String, dynamic> json) {
    int de(String chave) => (json[chave] as num?)?.toInt() ?? 0;
    return OdDownloadsResumo(
      total: de('total'),
      ativas: de('ativas'),
      naFila: de('na_fila'),
      baixando: de('baixando'),
      aguardando: de('aguardando'),
      concluidos: de('concluidos'),
      erros: de('erros'),
      cancelados: de('cancelados'),
      bytesBaixados: de('bytes_baixados'),
    );
  }
}

/// Fila completa: jobs em ordem FIFO + resumo.
class OdDownloads {
  final List<OdDownload> jobs;
  final OdDownloadsResumo resumo;

  OdDownloads({required this.jobs, required this.resumo});

  factory OdDownloads.fromJson(Map<String, dynamic> json) {
    return OdDownloads(
      jobs: ((json['jobs'] as List?) ?? [])
          .map((j) => OdDownload.fromJson(j as Map<String, dynamic>))
          .toList(),
      resumo: OdDownloadsResumo.fromJson(
        (json['resumo'] as Map<String, dynamic>?) ?? const {},
      ),
    );
  }
}

/// Um pacote do SSE (GET /admin/downloads/events).
///
/// `snapshot` traz a fila inteira na abertura; os demais trazem um job:
/// `estado` (transição de status), `progresso` (bytes novos) e
/// `removido` (registro apagado no painel).
class OdDownloadEvent {
  final String evento;
  final OdDownload? job;
  final List<OdDownload> jobs;
  final OdDownloadsResumo? resumo;

  OdDownloadEvent({
    required this.evento,
    required this.job,
    required this.jobs,
    required this.resumo,
  });

  factory OdDownloadEvent.fromJson(Map<String, dynamic> json) {
    final jobJson = json['job'] as Map<String, dynamic>?;
    return OdDownloadEvent(
      evento: (json['evento'] as String?) ?? '',
      job: jobJson == null ? null : OdDownload.fromJson(jobJson),
      jobs: ((json['jobs'] as List?) ?? [])
          .map((j) => OdDownload.fromJson(j as Map<String, dynamic>))
          .toList(),
      resumo: json['resumo'] == null
          ? null
          : OdDownloadsResumo.fromJson(json['resumo'] as Map<String, dynamic>),
    );
  }
}

/// Um pacote do SSE (GET /admin/tasks/events).
///
/// `snapshot` traz a fila inteira na abertura (+ métricas e queue); os
/// demais trazem uma task: `task_created`, `task_started`,
/// `task_completed`, `task_failed`, `task_retried`, `task_dead_letter`.
class OdTaskEvent {
  final String evento;
  final OdTask? task;
  final List<OdTask> tasks;
  final Map<String, dynamic>? queue;
  final Map<String, dynamic>? metrics;

  OdTaskEvent({
    required this.evento,
    required this.task,
    required this.tasks,
    required this.queue,
    required this.metrics,
  });

  factory OdTaskEvent.fromJson(Map<String, dynamic> json) {
    final taskJson = json['task'] as Map<String, dynamic>?;
    return OdTaskEvent(
      evento: (json['evento'] as String?) ?? '',
      task: taskJson == null ? null : OdTask.fromJson(taskJson),
      tasks: ((json['tasks'] as List?) ?? [])
          .map((j) => OdTask.fromJson(j as Map<String, dynamic>))
          .toList(),
      queue: json['queue'] as Map<String, dynamic>?,
      metrics: json['metrics'] as Map<String, dynamic>?,
    );
  }
}

/// Uma task da Task Queue (R1) — da fila ou do histórico de concluídas.
///
/// O servidor devolve `status` em pt-BR técnico (`pending`, `running`,
/// `completed`, `failed`, `dead_letter`), e o histórico de concluídas é
/// limitado por `OD_TASK_QUEUE_KEEP_COMPLETED` (poda automática).
class OdTask {
  final String id;
  final String actionName;
  final String status;
  final int attempts;
  final int maxRetries;
  final double createdTs;
  final double startedTs;
  final double finishedTs;
  final String lastError;

  /// Retorno do handler (quando `completed`); pode ser objeto, lista ou
  /// escalar — a tela mostra um JSON curto.
  final Object? result;

  OdTask({
    required this.id,
    required this.actionName,
    required this.status,
    required this.attempts,
    required this.maxRetries,
    required this.createdTs,
    required this.startedTs,
    required this.finishedTs,
    required this.lastError,
    required this.result,
  });

  factory OdTask.fromJson(Map<String, dynamic> json) {
    double ts(String chave) => (json[chave] as num?)?.toDouble() ?? 0;
    return OdTask(
      id: (json['task_id'] as String?) ?? '',
      actionName: (json['action_name'] as String?) ?? '',
      status: (json['status'] as String?) ?? 'pending',
      attempts: (json['attempts'] as num?)?.toInt() ?? 0,
      maxRetries: (json['max_retries'] as num?)?.toInt() ?? 0,
      createdTs: ts('created_ts'),
      startedTs: ts('started_ts'),
      finishedTs: ts('finished_ts'),
      lastError: (json['last_error'] as String?) ?? '',
      result: json['result'],
    );
  }

  bool get terminal =>
      status == 'completed' || status == 'failed' || status == 'dead_letter';

  /// Só falha/dead letter viram task nova (o servidor responde 409 fora dai).
  bool get podeRetentar => status == 'failed' || status == 'dead_letter';

  String get statusLabel => switch (status) {
        'running' => 'Rodando',
        'completed' => 'Concluída',
        'failed' => 'Falha',
        'dead_letter' => 'Dead letter',
        _ => 'Pendente',
      };

  /// Duração de execução; em task rodando o relógio continua correndo.
  String get duracaoLabel {
    if (startedTs <= 0) return '—';
    final fim = finishedTs > 0
        ? finishedTs
        : DateTime.now().millisecondsSinceEpoch / 1000.0;
    final segundos = (fim - startedTs).clamp(0, 1e9);
    return segundos < 1
        ? '${(segundos * 1000).round()} ms'
        : '${segundos.toStringAsFixed(1)} s';
  }

  /// Resultado (JSON curto) ou o erro da última tentativa.
  String get detalheLabel {
    if (status == 'failed' || status == 'dead_letter') return lastError;
    if (result == null) return '';
    final bruto = result is String ? result as String : result.toString();
    return bruto.length <= 160 ? bruto : '${bruto.substring(0, 160)}…';
  }
}

/// Formata bytes em unidade legível (B/KB/MB/GB/TB) — mesma régua do painel.
String formatarBytes(int bytes) {
  const unidades = ['B', 'KB', 'MB', 'GB', 'TB'];
  var valor = bytes.toDouble();
  var unidade = 0;
  while (valor >= 1024 && unidade < unidades.length - 1) {
    valor /= 1024;
    unidade++;
  }
  final casas = unidade == 0 || valor >= 100 ? 0 : 1;
  return '${valor.toStringAsFixed(casas)} ${unidades[unidade]}';
}

class OdApiError implements Exception {
  final String message;
  final int? statusCode;

  /// Corpo do erro do servidor (quando existe) — ex.: `ja_implementado`
  /// vem com `commit`/`ts` para o painel montar o aviso de limpeza.
  final Map<String, dynamic>? details;

  OdApiError(this.message, {this.statusCode, this.details});
  @override
  String toString() => 'OdApiError: $message';
}

class OdAuthError extends OdApiError {
  OdAuthError(super.message);
}

/// Falha de transporte (rede/Tailscale/timeout): o servidor não chegou a
/// responder. Diferente de [OdApiError] (resposta HTTP de erro).
/// A mensagem já vem pronta para exibição ao usuário.
class OdNetworkError extends OdApiError {
  final Object? cause;
  OdNetworkError(super.message, {this.cause});
  @override
  String toString() => 'OdNetworkError: $message';
}

// ---------------------------------------------------------------------------
//  Rádio — ao vivo e quarentena (02/12)
// ---------------------------------------------------------------------------

/// "Tocando agora" do `GET /api/radio/agora` (público, sem credencial).
///
/// Contrato real medido em 02/12: `tocando{artista,titulo,curiosidade}`,
/// `proxima{artista,titulo}`, `ultimas[{hora,nome}]`, `ouvintes`, `ao_vivo`.
class OdRadioAgora {
  final String artista;
  final String titulo;
  final String curiosidade;
  final String proximaArtista;
  final String proximaTitulo;
  final List<OdRadioUltima> ultimas;
  final int ouvintes;
  final bool aoVivo;
  final String atualizadoEm;

  const OdRadioAgora({
    required this.artista,
    required this.titulo,
    required this.curiosidade,
    required this.proximaArtista,
    required this.proximaTitulo,
    required this.ultimas,
    required this.ouvintes,
    required this.aoVivo,
    required this.atualizadoEm,
  });

  factory OdRadioAgora.fromJson(Map<String, dynamic> json) {
    final tocando = (json['tocando'] as Map?)?.cast<String, dynamic>() ?? {};
    final proxima = (json['proxima'] as Map?)?.cast<String, dynamic>() ?? {};
    return OdRadioAgora(
      artista: (tocando['artista'] as String?) ?? '',
      titulo: (tocando['titulo'] as String?) ?? '',
      curiosidade: (tocando['curiosidade'] as String?) ?? '',
      proximaArtista: (proxima['artista'] as String?) ?? '',
      proximaTitulo: (proxima['titulo'] as String?) ?? '',
      ultimas: ((json['ultimas'] as List?) ?? const [])
          .whereType<Map<String, dynamic>>()
          .map(OdRadioUltima.fromJson)
          .toList(),
      ouvintes: (json['ouvintes'] as num?)?.toInt() ?? 0,
      aoVivo: json['ao_vivo'] == true,
      atualizadoEm: (json['atualizado_em'] as String?) ?? '',
    );
  }

  String get nome => artista.isEmpty ? titulo : '$artista — $titulo';

  String get proximaNome =>
      proximaArtista.isEmpty ? proximaTitulo : '$proximaArtista — $proximaTitulo';
}

class OdRadioUltima {
  final String hora;
  final String nome;

  const OdRadioUltima({required this.hora, required this.nome});

  factory OdRadioUltima.fromJson(Map<String, dynamic> json) => OdRadioUltima(
        hora: (json['hora'] as String?) ?? '',
        nome: (json['nome'] as String?) ?? '',
      );
}

/// Contagem de um motivo da quarentena (`motivos[{chave,rotulo,total}]`).
class OdMotivoQuarentena {
  final String chave;
  final String rotulo;
  final int total;

  const OdMotivoQuarentena({
    required this.chave,
    required this.rotulo,
    required this.total,
  });

  factory OdMotivoQuarentena.fromJson(Map<String, dynamic> json) =>
      OdMotivoQuarentena(
        chave: (json['chave'] as String?) ?? '',
        rotulo: (json['rotulo'] as String?) ?? '',
        total: (json['total'] as num?)?.toInt() ?? 0,
      );
}

/// Uma faixa da quarentena (`revisar/` ou `reprovadas/`).
class OdFaixaQuarentena {
  final String id;
  final String pasta;
  final String pastaRotulo;
  final String nome;
  final String arquivo;
  final String artista;
  final String titulo;
  final int bytes;
  final double mb;
  final String motivo;
  final String motivoRotulo;
  final String motivoChave;
  final List<String> parece;

  const OdFaixaQuarentena({
    required this.id,
    required this.pasta,
    required this.pastaRotulo,
    required this.nome,
    required this.arquivo,
    required this.artista,
    required this.titulo,
    required this.bytes,
    required this.mb,
    required this.motivo,
    required this.motivoRotulo,
    required this.motivoChave,
    required this.parece,
  });

  factory OdFaixaQuarentena.fromJson(Map<String, dynamic> json) {
    final parece = json['parece'];
    return OdFaixaQuarentena(
      id: (json['id'] as String?) ?? '',
      pasta: (json['pasta'] as String?) ?? '',
      pastaRotulo: (json['pasta_rotulo'] as String?) ?? '',
      nome: (json['nome'] as String?) ?? '',
      arquivo: (json['arquivo'] as String?) ?? '',
      artista: (json['artista'] as String?) ?? '',
      titulo: (json['titulo'] as String?) ?? '',
      bytes: (json['bytes'] as num?)?.toInt() ?? 0,
      mb: (json['mb'] as num?)?.toDouble() ?? 0,
      motivo: (json['motivo'] as String?) ?? '',
      motivoRotulo: (json['motivo_rotulo'] as String?) ?? '',
      motivoChave: (json['motivo_chave'] as String?) ?? '',
      parece: aparece(parece),
    );
  }

  static List<String> aparece(Object? bruto) {
    if (bruto is List) {
      return bruto
          .map((e) => e is Map ? (e['caminho'] ?? e['nome'] ?? '').toString() : '$e')
          .where((e) => e.isNotEmpty)
          .toList();
    }
    return const [];
  }

  String get nomeExibido =>
      artista.isEmpty ? (titulo.isEmpty ? nome : titulo) : '$artista — $titulo';

  String get detalhe {
    final partes = <String>[motivoRotulo.isEmpty ? motivo : motivoRotulo];
    if (mb > 0) partes.add('${mb.toStringAsFixed(1)} MB');
    if (parece.isNotEmpty) partes.add('já no acervo');
    return partes.join(' · ');
  }
}

/// Resposta do `GET /api/radio/quarentena` (a fila inteira + filtro).
class OdQuarentena {
  final int total;
  final int totalFiltrado;
  final String filtro;
  final String ordenar;
  final List<OdMotivoQuarentena> motivos;
  final List<OdFaixaQuarentena> faixas;

  const OdQuarentena({
    required this.total,
    required this.totalFiltrado,
    required this.filtro,
    required this.ordenar,
    required this.motivos,
    required this.faixas,
  });

  factory OdQuarentena.fromJson(Map<String, dynamic> json) => OdQuarentena(
        total: (json['total'] as num?)?.toInt() ?? 0,
        totalFiltrado:
            (json['total_filtrado'] as num?)?.toInt() ?? (json['total'] as num?)?.toInt() ?? 0,
        filtro: (json['filtro'] as String?) ?? '',
        ordenar: (json['ordenar'] as String?) ?? '',
        motivos: ((json['motivos'] as List?) ?? const [])
            .whereType<Map<String, dynamic>>()
            .map(OdMotivoQuarentena.fromJson)
            .toList(),
        faixas: ((json['faixas'] as List?) ?? const [])
            .whereType<Map<String, dynamic>>()
            .map(OdFaixaQuarentena.fromJson)
            .toList(),
      );
}

// ---------------------------------------------------------------------------
//  Mapa nativo MapLibre (31/12, nº 7)
// ---------------------------------------------------------------------------

/// Estilo do mapa nativo (`GET /api/mapa/estilo`).
class OdMapaEstilo {
  final String modo;
  final String fonte;
  final Map<String, dynamic> estilo;

  const OdMapaEstilo({
    required this.modo,
    required this.fonte,
    required this.estilo,
  });

  factory OdMapaEstilo.fromJson(Map<String, dynamic> json) => OdMapaEstilo(
        modo: (json['modo'] as String?) ?? '',
        fonte: (json['fonte'] as String?) ?? '',
        estilo: Map<String, dynamic>.from(json['estilo'] as Map),
      );

  /// `true` com o PMTiles local do Brasil (tiles vetoriais ProtoMaps).
  bool get offline => modo == 'offline';

  String get modoRotulo => offline
      ? 'Offline — tiles ProtoMaps locais'
      : 'Online — tiles OSM';
}

// ---------------------------------------------------------------------------
//  Área do ouvinte da Rádio (31/12, nº 7)
// ---------------------------------------------------------------------------

/// Resposta do `GET /api/radio/pro/dados`.
class OdRadioOuvinte {
  final String usuario;
  final OdRadioAgora agora;
  final OdRadioLetra letra;
  final List<OdRadioMusica> catalogo;
  final List<OdRadioPedido> pedidos;

  const OdRadioOuvinte({
    required this.usuario,
    required this.agora,
    required this.letra,
    required this.catalogo,
    required this.pedidos,
  });

  factory OdRadioOuvinte.fromJson(Map<String, dynamic> json) => OdRadioOuvinte(
        usuario: (json['usuario'] as String?) ?? '',
        agora: OdRadioAgora.fromJson(
            (json['agora'] as Map?)?.cast<String, dynamic>() ?? {}),
        letra: OdRadioLetra.fromJson(
            (json['letra'] as Map?)?.cast<String, dynamic>() ?? {}),
        catalogo: ((json['catalogo'] as List?) ?? const [])
            .whereType<Map<String, dynamic>>()
            .map(OdRadioMusica.fromJson)
            .toList(),
        pedidos: ((json['pedidos'] as List?) ?? const [])
            .whereType<Map<String, dynamic>>()
            .map(OdRadioPedido.fromJson)
            .toList(),
      );
}

/// Letra da música do ar (`letra` do `/api/radio/pro/dados`).
class OdRadioLetra {
  final bool ok;
  final String letra;
  final String motivo;
  final bool cache;

  const OdRadioLetra({
    required this.ok,
    required this.letra,
    required this.motivo,
    required this.cache,
  });

  factory OdRadioLetra.fromJson(Map<String, dynamic> json) => OdRadioLetra(
        ok: json['ok'] == true,
        letra: (json['letra'] as String?) ?? '',
        motivo: (json['motivo'] as String?) ?? '',
        cache: json['cache'] == true,
      );

  String get mensagem => switch (motivo) {
        'indisponivel' =>
          'O serviço de letras está fora do ar agora — tente de novo em instantes.',
        'sem_musica' =>
          'Neste instante a rádio está com a locução no ar, sem música.',
        _ => 'Não encontrei a letra desta música.',
      };
}

/// Música do catálogo para o pedido (`catalogo` do `/api/radio/pro/dados`).
class OdRadioMusica {
  final String caminho;
  final String artista;
  final String titulo;
  final String genero;

  const OdRadioMusica({
    required this.caminho,
    required this.artista,
    required this.titulo,
    required this.genero,
  });

  factory OdRadioMusica.fromJson(Map<String, dynamic> json) => OdRadioMusica(
        caminho: (json['caminho'] as String?) ?? '',
        artista: (json['artista'] as String?) ?? '',
        titulo: (json['titulo'] as String?) ?? '',
        genero: (json['genero'] as String?) ?? '',
      );

  String get nome => artista.isEmpty ? titulo : '$artista — $titulo';
}

/// Pedido do ouvinte (`pedidos` do `/api/radio/pro/dados`).
class OdRadioPedido {
  final String artista;
  final String titulo;
  final String status;
  final String motivo;
  final String recado;
  final String link;

  const OdRadioPedido({
    required this.artista,
    required this.titulo,
    required this.status,
    required this.motivo,
    required this.recado,
    required this.link,
  });

  factory OdRadioPedido.fromJson(Map<String, dynamic> json) => OdRadioPedido(
        artista: (json['artista'] as String?) ?? '',
        titulo: (json['titulo'] as String?) ?? '',
        status: (json['status'] as String?) ?? '',
        motivo: (json['motivo'] as String?) ?? '',
        recado: (json['recado'] as String?) ?? '',
        link: (json['link'] as String?) ?? '',
      );

  static const _rotulos = {
    'baixando': 'baixando e classificando…',
    'pendente': 'aguardando a fila',
    'na_fila': 'na fila ✓',
    'no_ar': 'saindo no ar',
    'tocada': 'tocada',
    'rejeitada': 'não entrou',
  };
  static const _motivos = {
    'musica_repetida': 'já está no acervo',
    'musica_bloqueada': 'música bloqueada pelo dono',
    'link_repetido': 'link já pedido',
    'link_invalido': 'link inválido',
    'falha_download': 'não consegui baixar',
    'falha_agendamento': 'falha ao agendar',
  };

  String get nome => artista.isEmpty && titulo.isEmpty
      ? (link.isEmpty ? 'Pedido' : 'link do YouTube')
      : (artista.isEmpty ? titulo : '$artista — $titulo');

  String get statusRotulo => _rotulos[status] ?? status;
  String get motivoRotulo => _motivos[motivo] ?? motivo;

  String get resumo {
    final partes = <String>[statusRotulo];
    if (motivo.isNotEmpty) partes.add('($motivoRotulo)');
    final linha = '$nome · ${partes.join(' ')}';
    return recado.isEmpty ? linha : '$linha · recado: $recado';
  }
}

/// Tradução da letra (`GET /api/radio/pro/traducao`).
class OdRadioTraducao {
  final bool ok;
  final String texto;
  final String motivo;

  const OdRadioTraducao({
    required this.ok,
    required this.texto,
    required this.motivo,
  });
}

/// Resposta do `POST /api/radio/pro/pedido`.
class OdRadioPedidoResposta {
  final bool ok;
  final bool baixando;
  final String fila;
  final List<OdRadioPedido> pedidos;

  const OdRadioPedidoResposta({
    required this.ok,
    required this.baixando,
    required this.fila,
    required this.pedidos,
  });

  /// A mesma mensagem que o site mostra depois de um 201.
  String get mensagem {
    if (baixando) {
      return 'Link recebido! Baixando e classificando — o pedido entra na fila '
          'assim que a música estiver no acervo.';
    }
    if (fila == 'azuracast') {
      return 'Pedido enviado para a fila da rádio! A locutora avisa antes de tocar.';
    }
    return 'Pedido registrado! A fila está fora do ar agora — o dono foi avisado.';
  }
}

// ---------------------------------------------------------------------------
//  Marketplace de plugins (02/12)
// ---------------------------------------------------------------------------

/// Plugin do catálogo (`GET /admin/marketplace/catalogo`).
class OdPlugin {
  final String id;
  final String nome;
  final String versao;
  final String descricao;
  final String autor;
  final String categoria;
  final List<String> tags;
  final bool assinaturaValida;

  const OdPlugin({
    required this.id,
    required this.nome,
    required this.versao,
    required this.descricao,
    required this.autor,
    required this.categoria,
    required this.tags,
    required this.assinaturaValida,
  });

  factory OdPlugin.fromJson(Map<String, dynamic> json) => OdPlugin(
        id: (json['id'] as String?) ?? '',
        nome: (json['nome'] as String?) ?? '',
        versao: (json['versao'] as String?) ?? '',
        descricao: (json['descricao'] as String?) ?? '',
        autor: (json['autor'] as String?) ?? '',
        categoria: (json['categoria'] as String?) ?? '',
        tags: ((json['tags'] as List?) ?? const [])
            .map((t) => '$t')
            .where((t) => t.isNotEmpty)
            .toList(),
        assinaturaValida: json['assinatura_valida'] != false,
      );
}

/// Resposta do catálogo com os filtros que o servidor conhece.
class OdMarketplaceCatalogo {
  final List<OdPlugin> plugins;
  final List<String> categorias;
  final List<String> tags;

  const OdMarketplaceCatalogo({
    required this.plugins,
    required this.categorias,
    required this.tags,
  });

  factory OdMarketplaceCatalogo.fromJson(Map<String, dynamic> json) =>
      OdMarketplaceCatalogo(
        plugins: ((json['plugins'] as List?) ?? const [])
            .whereType<Map<String, dynamic>>()
            .map(OdPlugin.fromJson)
            .toList(),
        categorias: ((json['categorias'] as List?) ?? const [])
            .map((c) => '$c')
            .toList(),
        tags: ((json['tags'] as List?) ?? const [])
            .map((t) => '$t')
            .toList(),
      );
}

/// Uma avaliação de plugin (`GET /admin/marketplace/reviews/{id}`).
class OdPluginReview {
  final String usuario;
  final int estrelas;
  final String texto;
  final double ts;

  const OdPluginReview({
    required this.usuario,
    required this.estrelas,
    required this.texto,
    required this.ts,
  });

  factory OdPluginReview.fromJson(Map<String, dynamic> json) =>
      OdPluginReview(
        usuario: (json['usuario'] as String?) ?? 'anon',
        estrelas: (json['estrelas'] as num?)?.toInt() ?? 0,
        texto: (json['texto'] as String?) ?? '',
        ts: (json['ts'] as num?)?.toDouble() ?? 0,
      );

  String get quando {
    if (ts <= 0) return '';
    final data = DateTime.fromMillisecondsSinceEpoch((ts * 1000).round());
    return '${data.day.toString().padLeft(2, '0')}/'
        '${data.month.toString().padLeft(2, '0')}/${data.year}';
  }
}

/// Avaliações + média de um plugin.
class OdPluginReviews {
  final double media;
  final int total;
  final List<OdPluginReview> reviews;

  const OdPluginReviews({
    required this.media,
    required this.total,
    required this.reviews,
  });
}
