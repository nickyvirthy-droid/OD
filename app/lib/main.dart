import 'dart:async';
import 'dart:io';

import 'package:flutter/material.dart';
import 'services/od_api.dart';
import 'services/od_updater.dart';
import 'services/push_service.dart';
import 'services/theme_service.dart';
import 'screens/chat_screen.dart';
import 'screens/actions_screen.dart';
import 'screens/dashboard_screen.dart';
import 'screens/status_screen.dart';
import 'screens/downloads_screen.dart';
import 'screens/tasks_screen.dart';
import 'screens/settings_screen.dart';
import 'screens/radio_screen.dart';
import 'screens/registry_screen.dart';
import 'screens/casa_screen.dart';
import 'screens/login_screen.dart';

/// OmegaDrakon — Interface Viva no bolso 🐉
///
/// App Android para conversar com o OD, executar ações e monitorar
/// o sistema de qualquer lugar via Tailscale.
Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  // Tema (TODO §3.8): lê a cópia local ANTES do primeiro quadro — abrir já
  // no tema escolhido evita o "pisca" de claro/escuro na abertura.
  await ThemeService.instance.carregar();
  // Push FCM é best-effort e NUNCA bloqueia nem derruba o boot: roda em
  // segundo plano, com try/catch em volta de TUDO (inclusive da criação
  // do singleton) — qualquer falha do Firebase, o app abre normal.
  unawaited(_initPushBestEffort());
  runApp(const OdApp());
}

/// Inicializa o push sem nunca deixar exceção escapar para o main().
Future<void> _initPushBestEffort() async {
  try {
    await PushService.instance.init();
  } catch (_) {
    // Best-effort: push falhou, app segue funcionando.
  }
}

class OdApp extends StatelessWidget {
  const OdApp({super.key});

  @override
  Widget build(BuildContext context) {
    // O tema é um ValueNotifier (ThemeService): trocar em Ajustes repinta o
    // app inteiro sem reiniciar — e o valor VEM do perfil quando a conta já
    // escolheu em outro aparelho (sincronizado no boot do OdRoot).
    return ValueListenableBuilder<ThemeMode>(
      valueListenable: ThemeService.instance,
      builder: (context, modo, _) => MaterialApp(
        title: 'OmegaDrakon',
        debugShowCheckedModeBanner: false,
        theme: ThemeData(
          colorSchemeSeed: const Color(0xFF1A237E),
          useMaterial3: true,
          brightness: Brightness.light,
        ),
        darkTheme: ThemeData(
          colorSchemeSeed: const Color(0xFF1A237E),
          useMaterial3: true,
          brightness: Brightness.dark,
        ),
        themeMode: modo,
        home: const OdRoot(),
      ),
    );
  }
}

/// Decide entre a tela de entrada e o app, conforme a credencial salva.
///
/// Sem sessão nenhuma na primeira vez, abre o login (a API key continua
/// acessível pelo "modo avançado", que leva às Configurações).
class OdRoot extends StatefulWidget {
  const OdRoot({super.key});

  @override
  State<OdRoot> createState() => _OdRootState();
}

class _OdRootState extends State<OdRoot> {
  late final OdApi _api;
  bool _ready = false;
  bool _authenticated = false;
  // Chave estável da aba inicial (não índice): o recorte por papel muda a
  // ordem e a quantidade de abas — 'chat'/'config' são achados na lista
  // filtrada do papel de quem entrou.
  String _initialTab = 'chat';

  // Auto-atualização (v1.7.0): o servidor anuncia a versão publicada e o
  // app oferece a troca sem ninguém abrir o site. v1.31.0 (item B): o
  // download começa SOZINHO em background quando a versão nova aparece —
  // o banner acompanha o progresso e o botão vira "Instalar" (arquivo já
  // conferido pelo SHA-256).
  OdUpdateInfo? _update;
  bool _downloading = false;
  double _downloadProgress = 0;
  File? _updateReady;

  @override
  void initState() {
    super.initState();
    // URLs padrão do sistema — o usuário NUNCA configura URL: o app escolhe
    // sozinho pela localização da rede (ver pickBestUrl).
    _api = OdApi(baseUrl: odDefaultLocalUrl, fallbackUrl: odDefaultExternalUrl);
    _bootstrap();
  }

  Future<void> _bootstrap() async {
    // 1) Credenciais salvas + URLs do último uso.
    final has = await _api.loadSavedApiKey();
    // 2) Localização de rede: sonda a rede local (Tailscale) e usa a externa
    //    quando ela não responde. Antes do login, para o login já entrar
    //    pelo caminho que funciona.
    await _api.pickBestUrl();
    if (!mounted) return;
    setState(() {
      _authenticated = has;
      _ready = true;
    });
    if (has) {
      // Sessão/API key válidas: registra o token FCM deste aparelho.
      unawaited(PushService.instance.attach(_api));
      // Tema (TODO §3.8): o PERFIL é a verdade da conta — escolha feita no
      // site/painel/outro aparelho chega aqui. Best-effort: servidor fora
      // deixa o cache local no comando.
      unawaited(ThemeService.instance.sincronizar(_api));
    }
    // Checagem de atualização: best-effort, nunca bloqueia nem derruba o
    // boot (servidor fora / sem rota → simplesmente não há banner).
    unawaited(_checkUpdateBestEffort());
  }

  Future<void> _checkUpdateBestEffort() async {
    final info = await OdUpdater(api: _api).check();
    if (info == null || !info.isNewer || !mounted) return;
    setState(() => _update = info);
    // Download em background (item B, v1.31.0): baixa sozinho enquanto o
    // dono usa o app. Falha de rede é silenciosa — o banner fica com o
    // botão "Atualizar", que tenta pelo mesmo caminho.
    unawaited(_preDownload(info));
  }

  /// Download automático (v1.31.0) — caminho do banner, sem bloquear a UI.
  Future<void> _preDownload(OdUpdateInfo info) async {
    if (_downloading || _updateReady != null || !mounted) return;
    setState(() {
      _downloading = true;
      _downloadProgress = 0;
    });
    try {
      final apk = await OdUpdater(api: _api).download(
        info,
        onProgress: (progress) {
          if (mounted) setState(() => _downloadProgress = progress);
        },
      );
      if (mounted) setState(() => _updateReady = apk);
    } on OdApiError {
      // Best-effort: banner segue com o botão "Atualizar" (mesmo caminho,
      // agora pelo toque) e o próximo boot tenta de novo.
    } finally {
      if (mounted) {
        setState(() {
          _downloading = false;
          _downloadProgress = 0;
        });
      }
    }
  }

  Future<void> _applyUpdate() async {
    final info = _update;
    if (info == null || _downloading) return;
    final pronto = _updateReady;
    if (pronto != null) {
      // Baixado e conferido em background — instala direto, sem rede.
      try {
        await OdUpdater(api: _api).install(pronto);
      } on OdApiError catch (error) {
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            SnackBar(content: Text(error.message)),
          );
        }
      }
      return;
    }
    setState(() {
      _downloading = true;
      _downloadProgress = 0;
    });
    try {
      final apk = await OdUpdater(api: _api).download(
        info,
        onProgress: (progress) {
          if (mounted) setState(() => _downloadProgress = progress);
        },
      );
      await OdUpdater(api: _api).install(apk);
    } on OdApiError catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(error.message)),
        );
      }
    } finally {
      if (mounted) {
        setState(() {
          _downloading = false;
          _downloadProgress = 0;
        });
      }
    }
  }

  /// Banner fino no topo enquanto há atualização disponível/em download.
  Widget? get _updateBanner {
    final info = _update;
    if (info == null) return null;
    return Material(
      color: Theme.of(context).colorScheme.secondaryContainer,
      child: SafeArea(
        bottom: false,
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 8, 8, 8),
          child: Row(
            children: [
              const Icon(Icons.system_update_alt, size: 20),
              const SizedBox(width: 10),
              Expanded(
                child: Text(
                  _downloading
                      ? 'Baixando v${info.version}… '
                          '${(100 * _downloadProgress).toStringAsFixed(0)}%'
                      : _updateReady != null
                          ? 'v${info.version} baixada — pronta para instalar'
                          : 'Nova versão ${info.version} disponível'
                              '${info.sizeMb}',
                ),
              ),
              if (_downloading)
                const SizedBox(
                  width: 16,
                  height: 16,
                  child: CircularProgressIndicator(strokeWidth: 2),
                )
              else TextButton(
                onPressed: _applyUpdate,
                child: Text(_updateReady != null ? 'Instalar' : 'Atualizar'),
              ),
              if (!_downloading)
                IconButton(
                  icon: const Icon(Icons.close, size: 18),
                  onPressed: () => setState(() => _update = null),
                ),
            ],
          ),
        ),
      ),
    );
  }

  void _onAuthenticated() {
    unawaited(PushService.instance.attach(_api));
    setState(() {
      _authenticated = true;
      _initialTab = 'chat';
    });
  }

  void _onAdvanced() {
    // Modo avançado: vai direto às Configurações (API key do servidor).
    // A aba 'config' é chave estável — no modo avançado (sem sessão) o
    // recorte é [chat, config] e a entrada cai nela por construção.
    setState(() {
      _authenticated = true;
      _initialTab = 'config';
    });
  }

  void _onSettingsSaved() {
    unawaited(PushService.instance.attach(_api));
    setState(() => _initialTab = 'chat');
  }

  @override
  Widget build(BuildContext context) {
    if (!_ready) {
      return const Scaffold(
        body: Center(child: CircularProgressIndicator()),
      );
    }
    final Widget home;
    if (!_authenticated) {
      home = LoginScreen(
        api: _api,
        onAuthenticated: _onAuthenticated,
        onAdvanced: _onAdvanced,
      );
    } else {
      home = OdHome(
        api: _api,
        initialTab: _initialTab,
        onSettingsSaved: _onSettingsSaved,
      );
    }
    final banner = _updateBanner;
    if (banner == null) return home;
    return Column(children: [banner, Expanded(child: home)]);
  }
}

/// Aba do OdHome: chave estável (sobrevive à troca de papel), rótulo,
/// ícones e a tela correspondente.
class _Aba {
  const _Aba({
    required this.chave,
    required this.rotulo,
    required this.icone,
    required this.iconeSelecionado,
    required this.tela,
  });

  final String chave;
  final String rotulo;
  final IconData icone;
  final IconData iconeSelecionado;
  final Widget tela;
}

/// Quais abas cada papel vê — o recorte é UX, quem GATE é o servidor
/// (`core/security/permissions.py` + handlers), então esconder aqui não
/// protege nada e mostrar a mais também não: no pior caso a ação é negada
/// na hora com a mensagem do próprio servidor.
///
/// - `admin`: tudo (as 9 de sempre + Casa);
/// - `familia`: herda as leituras do user + a única escrita do lar (Casa);
/// - `user`: leitura (Chat, Painel, Rádio, Verificar) + Config;
/// - `anonymous` (modo avançado, sem sessão): só o suficiente para
///   configurar — Chat e Config.
///
/// Papel fora do mapa (banco editado à mão) cai em `user` — o mesmo
/// fail-safe do `_role()` do servidor.
const Map<String, List<String>> _abasPorPapel = <String, List<String>>{
  'admin': [
    'chat', 'acoes', 'painel', 'radio', 'verificar',
    'status', 'downloads', 'tarefas', 'casa', 'config',
  ],
  'familia': ['chat', 'painel', 'radio', 'verificar', 'casa', 'config'],
  'user': ['chat', 'painel', 'radio', 'verificar', 'config'],
  'anonymous': ['chat', 'config'],
};

class OdHome extends StatefulWidget {
  const OdHome({
    super.key,
    required this.api,
    this.initialTab = 'chat',
    required this.onSettingsSaved,
  });

  final OdApi api;

  /// Chave da aba inicial (`chat`, `config`, …) — resolvida DENTRO das
  /// abas visíveis do papel; se o papel não tiver a aba, cai na primeira.
  final String initialTab;
  final VoidCallback onSettingsSaved;

  @override
  State<OdHome> createState() => _OdHomeState();
}

class _OdHomeState extends State<OdHome> {
  /// Papel vindo de `GET /auth/me`.
  ///
  /// Padrão `admin` enquanto não responde OU quando a chamada falha: as
  /// abas são UX e o gate é do servidor — enxugar a barra do dono por
  /// causa de um 500 na leitura seria pior do que deixar uma aba a mais
  /// que o servidor nega na hora. O recorte só estreita com resposta
  /// explícita do servidor (`user`/`familia`/`anonymous`).
  String _papel = 'admin';

  /// id da conta logado (para a confirmação de 2 passos da aba Casa).
  String _userId = '';

  late String _abaAtual;

  @override
  void initState() {
    super.initState();
    _abaAtual = widget.initialTab;
    _carregarPapel();
  }

  Future<void> _carregarPapel() async {
    String papel;
    String userId = '';
    try {
      final me = await widget.api.getMe();
      papel = '${me['role'] ?? 'user'}';
      final user = me['user'];
      if (user is Map) userId = '${user['id'] ?? ''}';
    } on OdApiError catch (e) {
      if (e.statusCode != 401 && e.statusCode != 403) {
        return; // 5xx/corpo estranho: mantém o padrão (gate é do servidor)
      }
      // 401/403: sessão inválida ou ausente = modo avançado, sem conta.
      papel = 'anonymous';
      userId = '';
    } catch (_) {
      return; // rede fora do ar: idem — as abas que dependem de servidor
      // falham do jeito honesto de sempre
    }
    if (!mounted) return;
    setState(() {
      _papel = papel;
      _userId = userId;
    });
  }

  /// As 10 abas possíveis, na ordem canônica (só as do papel saem na barra).
  List<_Aba> _todasAbas() => [
        _Aba(
          chave: 'chat',
          rotulo: 'Chat',
          icone: Icons.chat_outlined,
          iconeSelecionado: Icons.chat,
          tela: ChatScreen(api: widget.api),
        ),
        _Aba(
          chave: 'acoes',
          rotulo: 'Ações',
          icone: Icons.bolt_outlined,
          iconeSelecionado: Icons.bolt,
          tela: ActionsScreen(api: widget.api),
        ),
        _Aba(
          chave: 'painel',
          rotulo: 'Painel',
          icone: Icons.dashboard_outlined,
          iconeSelecionado: Icons.dashboard,
          tela: DashboardScreen(api: widget.api),
        ),
        _Aba(
          chave: 'radio',
          rotulo: 'Rádio',
          icone: Icons.radio_outlined,
          iconeSelecionado: Icons.radio,
          tela: RadioScreen(api: widget.api),
        ),
        _Aba(
          chave: 'verificar',
          rotulo: 'Verificar',
          icone: Icons.workspace_premium_outlined,
          iconeSelecionado: Icons.workspace_premium,
          tela: RegistryScreen(api: widget.api),
        ),
        _Aba(
          chave: 'status',
          rotulo: 'Status',
          icone: Icons.monitor_heart_outlined,
          iconeSelecionado: Icons.monitor_heart,
          tela: StatusScreen(api: widget.api),
        ),
        _Aba(
          chave: 'downloads',
          rotulo: 'Downloads',
          icone: Icons.download_outlined,
          iconeSelecionado: Icons.download,
          tela: DownloadsScreen(api: widget.api),
        ),
        _Aba(
          chave: 'tarefas',
          rotulo: 'Tarefas',
          icone: Icons.list_alt_outlined,
          iconeSelecionado: Icons.list_alt,
          tela: TasksScreen(api: widget.api),
        ),
        _Aba(
          chave: 'casa',
          rotulo: 'Casa',
          icone: Icons.home_outlined,
          iconeSelecionado: Icons.home,
          tela: CasaScreen(api: widget.api, userId: _userId),
        ),
        _Aba(
          chave: 'config',
          rotulo: 'Config',
          icone: Icons.settings_outlined,
          iconeSelecionado: Icons.settings,
          tela: SettingsScreen(api: widget.api, onSaved: widget.onSettingsSaved),
        ),
      ];

  @override
  Widget build(BuildContext context) {
    final todas = _todasAbas();
    final visiveis = <_Aba>[
      for (final chave in _abasPorPapel[_papel] ?? _abasPorPapel['user']!)
        ...todas.where((aba) => aba.chave == chave),
    ];

    var indice = 0;
    for (var i = 0; i < visiveis.length; i++) {
      if (visiveis[i].chave == _abaAtual) {
        indice = i;
        break;
      }
    }

    return Scaffold(
      body: SafeArea(
        child: visiveis[indice].tela,
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: indice,
        onDestinationSelected: (index) {
          setState(() => _abaAtual = visiveis[index].chave);
        },
        destinations: [
          for (final aba in visiveis)
            NavigationDestination(
              icon: Icon(aba.icone),
              selectedIcon: Icon(aba.iconeSelecionado),
              label: aba.rotulo,
            ),
        ],
      ),
    );
  }
}
