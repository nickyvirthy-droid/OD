import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';
import 'package:webview_flutter/webview_flutter.dart';

/// Leitor de uma página do site DENTRO do app (02/12).
///
/// O dono pediu "todas as opções do site no app" e topou rever decisões
/// antigas quando elas não servem mais: a regra de 19/10 (sem webview) foi
/// tomada para a Caixa de arquivos e o Calibre, que têm login/fluxo próprios.
/// Para as páginas de conteúdo (legado, ecossistema, avatares, histórico e
/// mapa) o melhor agora é ler aqui dentro — sem trocar de app no meio da
/// leitura. O menu continua oferecendo "Abrir no navegador" quando o WebView
/// não servir (ex.: Tailscale desligado, página pesada).
class PaginaSiteScreen extends StatefulWidget {
  const PaginaSiteScreen({
    super.key,
    required this.uri,
    required this.titulo,
  });

  final Uri uri;
  final String titulo;

  @override
  State<PaginaSiteScreen> createState() => _PaginaSiteScreenState();
}

class _PaginaSiteScreenState extends State<PaginaSiteScreen> {
  late final WebViewController _controller;
  int _progresso = 0;
  String? _erro;

  @override
  void initState() {
    super.initState();
    _controller = WebViewController()
      ..setJavaScriptMode(JavaScriptMode.unrestricted)
      ..setBackgroundColor(const Color(0xFF06080F))
      ..setNavigationDelegate(
        NavigationDelegate(
          onProgress: (progresso) {
            if (mounted) setState(() => _progresso = progresso);
          },
          onPageStarted: (_) {
            if (mounted) setState(() => _erro = null);
          },
          onWebResourceError: (erro) {
            // Só o frame principal derruba a leitura; um tile/recurso que
            // falha (mapa, fonte) não pode esconder a página inteira.
            if ((erro.isForMainFrame ?? true) && mounted) {
              setState(() => _erro = erro.description);
            }
          },
        ),
      )
      ..loadRequest(widget.uri);
  }

  Future<void> _abrirNoNavegador() async {
    try {
      final abriu = await launchUrl(
        widget.uri,
        mode: LaunchMode.externalApplication,
      );
      if (!abriu) _avisar('Não abriu — confere se o Tailscale está ligado.');
    } catch (_) {
      _avisar('Não abriu — confere se o Tailscale está ligado.');
    }
  }

  void _avisar(String texto) {
    if (!mounted) return;
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(texto)));
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Text(widget.titulo, maxLines: 1, overflow: TextOverflow.ellipsis),
        actions: [
          IconButton(
            tooltip: 'Recarregar',
            icon: const Icon(Icons.refresh),
            onPressed: () => _controller.reload(),
          ),
          PopupMenuButton<String>(
            onSelected: (acao) {
              if (acao == 'navegador') _abrirNoNavegador();
            },
            itemBuilder: (_) => const [
              PopupMenuItem(
                value: 'navegador',
                child: Text('Abrir no navegador'),
              ),
            ],
          ),
        ],
        bottom: _progresso < 100
            ? PreferredSize(
                preferredSize: const Size.fromHeight(2),
                child: LinearProgressIndicator(
                  value: _progresso <= 0 ? null : _progresso / 100,
                  minHeight: 2,
                ),
              )
            : null,
      ),
      body: Stack(
        children: [
          WebViewWidget(controller: _controller),
          if (_erro != null)
            MaterialBanner(
              content: Text(
                'Não carregou: $_erro\nConfere se o Tailscale está ligado.',
              ),
              actions: [
                TextButton(
                  onPressed: () => _controller.reload(),
                  child: const Text('Tentar de novo'),
                ),
                TextButton(
                  onPressed: _abrirNoNavegador,
                  child: const Text('Abrir no navegador'),
                ),
              ],
            ),
        ],
      ),
    );
  }
}
