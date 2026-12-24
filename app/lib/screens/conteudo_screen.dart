import 'package:flutter/material.dart';

import '../services/od_api.dart';
import 'pagina_site_screen.dart';

/// Páginas de conteúdo do site no app (item da sequência, 02/12).
///
/// São páginas de **leitura** (legado, ecossistema, avatares e histórico) e o
/// mapa ProtoMaps. Decisão revista em 02/12 (o dono avisou que decisão antiga
/// não vale para sempre): a regra de 19/10 — "sem webview" — nasceu para a
/// Caixa e o Calibre, que têm login/fluxo próprios. Aqui a melhor experiência
/// é ler **dentro do app** (`PaginaSiteScreen`), com "Abrir no navegador" no
/// menu como saída. O mapa nativo com tiles fica para o fim da sequência.
class ConteudoScreen extends StatelessWidget {
  const ConteudoScreen({super.key, required this.api, this.abrirPagina});

  final OdApi api;

  /// Injetável nos testes; sem ele, empurra a leitura in-app.
  final void Function(BuildContext, Uri, String)? abrirPagina;

  // 16/12/2026 (ordem do dono: *"legado é administrativo e não público"*):
  // o Legado saiu do app — a página vive atrás do login de admin (/legado),
  // não no site público que o leitor in-app abre. A seção "A marca" era só
  // ele e saiu junto.
  static const List<({String titulo, List<_Pagina> paginas})> secoes = [
    (
      titulo: 'Ecossistema',
      paginas: [
        _Pagina(
          titulo: 'Omega Drakon — Marca Mãe',
          resumo: 'O sistema que governa o ecossistema.',
          arquivo: 'ecossistema-omega-drakon.html',
          icone: Icons.dns_outlined,
        ),
        _Pagina(
          titulo: 'Systems — Plataforma Soberana',
          resumo: 'Software, servidores, automação e IoT.',
          arquivo: 'ecossistema-systems.html',
          icone: Icons.hub_outlined,
        ),
        _Pagina(
          titulo: 'Living Systems — Sistemas Vivos',
          resumo: 'A expressão literal de "tecnologia que respira".',
          arquivo: 'ecossistema-living-systems.html',
          icone: Icons.eco_outlined,
        ),
        _Pagina(
          titulo: 'Nicoly Valentina',
          resumo: 'Arte, design e semi-joias autorais em ciclos fechados.',
          arquivo: 'ecossistema-nicoly-valentina.html',
          icone: Icons.diamond_outlined,
        ),
        _Pagina(
          titulo: 'FAB — Manufatura de Precisão',
          resumo: 'Do bit ao átomo, com o mesmo rigor.',
          arquivo: 'ecossistema-fab.html',
          icone: Icons.precision_manufacturing_outlined,
        ),
      ],
    ),
    (
      titulo: 'Pessoas, história e mapa',
      paginas: [
        _Pagina(
          titulo: 'Avatares da Plêiade',
          resumo: 'Fotos e fichas dos sete perfis: Nicky, Regulus, Luma, Vox, '
              'Athenae, Nyx e Nexus.',
          arquivo: 'avatares.html',
          icone: Icons.theater_comedy_outlined,
        ),
        _Pagina(
          titulo: 'Histórico de lançamentos',
          resumo: 'Todos os releases, agrupados nas nove eras do projeto.',
          arquivo: 'historico.html',
          icone: Icons.timeline_outlined,
        ),
        _Pagina(
          titulo: 'ProtoMaps — mapa offline',
          resumo: 'Mapa com MapLibre e tiles ProtoMaps (abre no navegador).',
          arquivo: 'protomaps.html',
          icone: Icons.map_outlined,
        ),
      ],
    ),
    (
      // 24/12/2026 (nº 7 do TODO, ordem do dono "prossiga" + opção A):
      // a Loja nasceu no site em 16/12 — depois da decisão de 07/12 de
      // manter o item aberto — e não tinha ido para o app. Pelo padrão
      // webview a página é a VIVA do site: mudar o site não reabre trabalho.
      titulo: 'Loja e início do site',
      paginas: [
        _Pagina(
          titulo: 'Loja — Peças Omega Drakon',
          resumo: 'Catálogo de peças do sistema, com verificação pelo app.',
          arquivo: 'loja.html',
          icone: Icons.storefront_outlined,
        ),
        _Pagina(
          titulo: 'Início do site',
          resumo: 'A landing page: marca, ecossistema, produtos e sobre.',
          arquivo: 'index.html',
          icone: Icons.home_outlined,
        ),
      ],
    ),
  ];

  void _abrir(BuildContext context, _Pagina pagina) {
    final base = api.baseUrl.replaceFirst(RegExp(r'/+$'), '');
    final uri = Uri.parse('$base/site/${pagina.arquivo}');
    if (abrirPagina != null) {
      abrirPagina!(context, uri, pagina.titulo);
      return;
    }
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => PaginaSiteScreen(uri: uri, titulo: pagina.titulo),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final tema = Theme.of(context);
    return Scaffold(
      appBar: AppBar(title: const Text('Conteúdo do site')),
      body: ListView(
        padding: const EdgeInsets.only(bottom: 24),
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 12, 16, 4),
            child: Text(
              'A leitura acontece aqui dentro. Se alguma página não carregar, '
              'use "Abrir no navegador" no menu.',
              style: tema.textTheme.bodySmall
                  ?.copyWith(color: tema.colorScheme.onSurfaceVariant),
            ),
          ),
          for (final secao in secoes) ...[
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 18, 16, 6),
              child: Text(
                secao.titulo,
                style: tema.textTheme.titleSmall
                    ?.copyWith(color: tema.colorScheme.primary),
              ),
            ),
            for (final pagina in secao.paginas)
              Card(
                margin: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
                child: ListTile(
                  leading: Icon(pagina.icone),
                  title: Text(pagina.titulo),
                  subtitle: Text(pagina.resumo),
                  trailing: const Icon(Icons.open_in_new, size: 20),
                  onTap: () => _abrir(context, pagina),
                ),
              ),
          ],
        ],
      ),
    );
  }
}

class _Pagina {
  const _Pagina({
    required this.titulo,
    required this.resumo,
    required this.arquivo,
    required this.icone,
  });

  final String titulo;
  final String resumo;
  final String arquivo;
  final IconData icone;
}
