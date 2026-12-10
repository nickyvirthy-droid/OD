import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';
import 'package:permission_handler/permission_handler.dart';

import '../services/od_api.dart';

/// Foto escolhida pelo dono: bytes + mime (o servidor só aceita
/// jpeg/png/webp — na prática o picker devolve JPEG).
class FotoEscolhida {
  final Uint8List bytes;
  final String mime;
  const FotoEscolhida(this.bytes, this.mime);
}

/// Selecionador de foto injetável: os testes mandam bytes fixos sem
/// câmera; em produção é o [ImagePicker] do aparelho.
typedef SeletorDeFoto = Future<FotoEscolhida?> Function(ImageSource fonte);

/// Tela do fluxo **foto → identificar → cadastrar no Homebox**
/// (pendência nº 4 — Fase B do APK, 10/12; Fase A do servidor em 08/12).
///
/// Três passos honestos:
///   1. **foto** — câmera ou galeria, reduzida para ≤1600 px / q85;
///   2. **identificação** — `POST /homebox/identifica`: o Gemini propõe
///      nome/tipo/marca e o servidor guarda a foto por 1 h (`foto_token`);
///      o dono EDITA a proposta antes de qualquer gravação;
///   3. **cadastro** — `POST /executa homebox_criar` com o token, 2 passos
///      no servidor (Padrão B): a 1ª chamada só pede confirmação (o resumo
///      aparece no diálogo), a repetição idêntica cria a peça e ANEXA a
///      foto. Foto vencida ou falha de anexo chegam como campo honesto na
///      resposta — nunca sucesso silencioso.
class FotoPecaScreen extends StatefulWidget {
  final OdApi api;

  /// Selecionador injetável (testes usam um falso; produção: ImagePicker).
  final SeletorDeFoto? selecionarFoto;

  const FotoPecaScreen({super.key, required this.api, this.selecionarFoto});

  @override
  State<FotoPecaScreen> createState() => _FotoPecaScreenState();
}

enum _Estado { inicial, identificando, proposta, sucesso, falha }

class _FotoPecaScreenState extends State<FotoPecaScreen> {
  _Estado _estado = _Estado.inicial;
  FotoEscolhida? _foto;
  String? _erro;

  // Proposta editável (o dono corrige o que a visão errou).
  String _fotoToken = '';
  double _confianca = 0;
  final _nome = TextEditingController();
  final _tipo = TextEditingController();
  final _fabricante = TextEditingController();
  final _modelo = TextEditingController();
  final _descricao = TextEditingController();
  final _local = TextEditingController();
  int _quantidade = 1;

  bool _criando = false;
  Map<String, dynamic>? _resultado;

  @override
  void dispose() {
    _nome.dispose();
    _tipo.dispose();
    _fabricante.dispose();
    _modelo.dispose();
    _descricao.dispose();
    _local.dispose();
    super.dispose();
  }

  // -- Passo 1: foto -------------------------------------------------------

  SeletorDeFoto get _selecionar => widget.selecionarFoto ?? _selecionarPadrao;

  Future<FotoEscolhida?> _selecionarPadrao(ImageSource fonte) async {
    if (fonte == ImageSource.camera) {
      // O Manifest DECLARA CAMERA (leitor QR desde v1.44.0) — com a
      // permissão declarada, o Android cobra o grant em runtime também
      // para a intenção de foto; sem ele, SecurityException em parte dos
      // aparelhos. Pede na hora (permission_handler já está no app).
      final status = await Permission.camera.status;
      if (!status.isGranted) {
        final pedido = await Permission.camera.request();
        if (!pedido.isGranted) return null;
      }
    }
    final xfile = await ImagePicker().pickImage(
      source: fonte,
      maxWidth: 1600,
      imageQuality: 85,
    );
    if (xfile == null) return null; // dono voltou atrás — não é erro
    final bytes = await xfile.readAsBytes();
    final ponto = xfile.path.lastIndexOf('.');
    final ext = ponto == -1 ? '' : xfile.path.substring(ponto + 1).toLowerCase();
    final mime = ext == 'png'
        ? 'image/png'
        : ext == 'webp'
            ? 'image/webp'
            : 'image/jpeg';
    return FotoEscolhida(bytes, mime);
  }

  Future<void> _identificar(ImageSource fonte) async {
    setState(() {
      _estado = _Estado.identificando;
      _erro = null;
    });
    FotoEscolhida? foto;
    try {
      foto = await _selecionar(fonte);
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _estado = _Estado.falha;
        _erro = 'Não consegui abrir a câmera ($e).';
      });
      return;
    }
    if (foto == null) {
      // Cancelou o picker: volta ao início sem erro vermelho.
      if (mounted) setState(() => _estado = _Estado.inicial);
      return;
    }
    setState(() => _foto = foto);
    try {
      final r = await widget.api.identificarPeca(
        imageB64: base64Encode(foto.bytes),
        mime: foto.mime,
      );
      if (!mounted) return;
      final proposta = (r['proposta'] as Map?)?.cast<String, dynamic>() ??
          <String, dynamic>{};
      _nome.text = '${proposta['nome'] ?? ''}';
      _tipo.text = '${proposta['tipo'] ?? ''}';
      _fabricante.text = '${proposta['fabricante'] ?? ''}';
      _modelo.text = '${proposta['modelo'] ?? ''}';
      _descricao.text = '${proposta['descricao'] ?? ''}';
      _confianca = (proposta['confianca'] as num?)?.toDouble() ?? 0;
      _fotoToken = '${r['foto_token'] ?? ''}';
      setState(() => _estado = _Estado.proposta);
    } on OdApiError catch (e) {
      if (!mounted) return;
      setState(() {
        _estado = _Estado.falha;
        _erro = e.message;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _estado = _Estado.falha;
        _erro = 'Falha inesperada na identificação ($e).';
      });
    }
  }

  // -- Passo 3: cadastro em 2 chamadas -------------------------------------

  Future<void> _cadastrar() async {
    final nome = _nome.text.trim();
    if (nome.isEmpty) {
      setState(() => _erro = 'Dê um nome para a peça antes de cadastrar.');
      return;
    }
    setState(() {
      _erro = null;
      _criando = true;
    });
    try {
      // Passo 1: o servidor só CONFIRMA (Padrão B) — nada gravado ainda.
      var r = await widget.api.criarPecaComFoto(
        nome: nome,
        fotoToken: _fotoToken,
        quantidade: _quantidade,
        tipo: _tipo.text.trim(),
        descricao: _descricao.text.trim(),
        local: _local.text.trim(),
        fabricante: _fabricante.text.trim(),
        modelo: _modelo.text.trim(),
      );
      if (!mounted) return;
      if (r['needs_confirmation'] == true) {
        final confirma = await showDialog<bool>(
          context: context,
          builder: (ctx) => AlertDialog(
            title: const Text('Cadastrar no Homebox?'),
            content: Text(
              '${r['hint'] ?? 'Confirmar o cadastro da peça COM a foto '
                  'identificada?'}',
            ),
            actions: [
              TextButton(
                onPressed: () => Navigator.of(ctx).pop(false),
                child: const Text('Cancelar'),
              ),
              FilledButton(
                onPressed: () => Navigator.of(ctx).pop(true),
                child: const Text('Confirmar'),
              ),
            ],
          ),
        );
        if (confirma != true) {
          if (mounted) setState(() => _criando = false);
          return; // dono desistiu: a 1ª chamada não gravou nada
        }
        // Passo 2: MESMOS params (a chave da confirmação casa) → cria e
        // anexa a foto.
        r = await widget.api.criarPecaComFoto(
          nome: nome,
          fotoToken: _fotoToken,
          quantidade: _quantidade,
          tipo: _tipo.text.trim(),
          descricao: _descricao.text.trim(),
          local: _local.text.trim(),
          fabricante: _fabricante.text.trim(),
          modelo: _modelo.text.trim(),
        );
        if (!mounted) return;
      }
      if (r['ok'] == false) {
        // foto_ausente (TTL de 1 h) ou recusa honesta do servidor.
        setState(() {
          _criando = false;
          _erro = '${r['message'] ?? r['error'] ?? 'Falha ao cadastrar.'}';
        });
        return;
      }
      setState(() {
        _criando = false;
        _resultado = r;
        _estado = _Estado.sucesso;
      });
    } on OdApiError catch (e) {
      if (!mounted) return;
      setState(() {
        _criando = false;
        _erro = e.message;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _criando = false;
        _erro = 'Falha inesperada no cadastro ($e).';
      });
    }
  }

  void _reiniciar() {
    setState(() {
      _estado = _Estado.inicial;
      _foto = null;
      _erro = null;
      _resultado = null;
      _fotoToken = '';
      _confianca = 0;
      _criando = false;
      _quantidade = 1;
      _nome.clear();
      _tipo.clear();
      _fabricante.clear();
      _modelo.clear();
      _descricao.clear();
      _local.clear();
    });
  }

  // -- UI -------------------------------------------------------------------

  Widget _preview({double altura = 180}) {
    final foto = _foto;
    if (foto == null) return const SizedBox.shrink();
    return ClipRRect(
      borderRadius: BorderRadius.circular(12),
      child: Image.memory(
        foto.bytes,
        height: altura,
        width: double.infinity,
        fit: BoxFit.cover,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Scaffold(
      appBar: AppBar(title: const Text('Cadastrar peça por foto')),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: switch (_estado) {
            _Estado.inicial => _painelInicial(context, scheme),
            _Estado.identificando => _painelIdentificando(context),
            _Estado.proposta => _painelProposta(context, scheme),
            _Estado.sucesso => _painelSucesso(context, scheme),
            _Estado.falha => _painelFalha(context),
          },
        ),
      ),
    );
  }

  List<Widget> _painelInicial(BuildContext context, ColorScheme scheme) {
    return [
      Icon(Icons.photo_camera_outlined, size: 56, color: scheme.primary),
      const SizedBox(height: 12),
      Text(
        'Tire ou escolha uma foto da peça: o OD identifica nome, tipo e '
        'marca, você confere e confirma — a peça entra no inventário '
        '(Homebox) COM a foto anexada.',
        textAlign: TextAlign.center,
        style: Theme.of(context).textTheme.bodyMedium,
      ),
      const SizedBox(height: 20),
      FilledButton.icon(
        onPressed: () => _identificar(ImageSource.camera),
        icon: const Icon(Icons.add_a_photo_outlined),
        label: const Text('Tirar foto'),
      ),
      const SizedBox(height: 10),
      OutlinedButton.icon(
        onPressed: () => _identificar(ImageSource.gallery),
        icon: const Icon(Icons.photo_library_outlined),
        label: const Text('Escolher da galeria'),
      ),
      if (_erro != null) ...[
        const SizedBox(height: 16),
        Text(_erro!,
            textAlign: TextAlign.center,
            style: TextStyle(color: scheme.error)),
      ],
    ];
  }

  List<Widget> _painelIdentificando(BuildContext context) {
    return [
      _preview(),
      const SizedBox(height: 24),
      const Center(child: CircularProgressIndicator()),
      const SizedBox(height: 16),
      Text(
        'Identificando a peça… (leva ~6 s)',
        textAlign: TextAlign.center,
        style: Theme.of(context).textTheme.bodyMedium,
      ),
    ];
  }

  List<Widget> _painelProposta(BuildContext context, ColorScheme scheme) {
    final conf = _confianca;
    final rotulo = conf >= 0.75
        ? 'Alta (${(conf * 100).round()}%)'
        : conf >= 0.5
            ? 'Média (${(conf * 100).round()}%)'
            : 'Baixa (${(conf * 100).round()}%) — confira os campos';
    final corConf = conf >= 0.75
        ? scheme.primary
        : conf >= 0.5
            ? scheme.tertiary
            : scheme.error;
    return [
      _preview(altura: 160),
      const SizedBox(height: 12),
      Row(children: [
        Chip(
          visualDensity: VisualDensity.compact,
          backgroundColor: corConf.withValues(alpha: 0.15),
          side: BorderSide(color: corConf.withValues(alpha: 0.5)),
          label: Text(rotulo,
              style: TextStyle(color: corConf, fontWeight: FontWeight.bold)),
        ),
        const SizedBox(width: 8),
        Expanded(
          child: Text(
            'Edite o que a visão errou — nada é gravado sem você confirmar.',
            style: Theme.of(context).textTheme.bodySmall,
          ),
        ),
      ]),
      const SizedBox(height: 12),
      TextField(
        controller: _nome,
        textCapitalization: TextCapitalization.sentences,
        decoration: const InputDecoration(
          labelText: 'Nome *',
          hintText: 'Ex.: Furadeira de impacto',
          border: OutlineInputBorder(),
          prefixIcon: Icon(Icons.label_outline),
        ),
      ),
      const SizedBox(height: 12),
      Row(children: [
        Expanded(
          child: TextField(
            controller: _tipo,
            textCapitalization: TextCapitalization.sentences,
            decoration: const InputDecoration(
              labelText: 'Tipo',
              hintText: 'Ferramenta elétrica',
              border: OutlineInputBorder(),
            ),
          ),
        ),
        const SizedBox(width: 12),
        Expanded(
          child: TextField(
            controller: _fabricante,
            textCapitalization: TextCapitalization.sentences,
            decoration: const InputDecoration(
              labelText: 'Fabricante',
              hintText: 'Ex.: Bosch',
              border: OutlineInputBorder(),
            ),
          ),
        ),
      ]),
      const SizedBox(height: 12),
      Row(children: [
        Expanded(
          child: TextField(
            controller: _modelo,
            textCapitalization: TextCapitalization.sentences,
            decoration: const InputDecoration(
              labelText: 'Modelo',
              border: OutlineInputBorder(),
            ),
          ),
        ),
        const SizedBox(width: 12),
        Expanded(
          child: TextField(
            controller: _local,
            textCapitalization: TextCapitalization.sentences,
            decoration: const InputDecoration(
              labelText: 'Local',
              hintText: 'Oficina',
              border: OutlineInputBorder(),
            ),
          ),
        ),
      ]),
      const SizedBox(height: 12),
      TextField(
        controller: _descricao,
        maxLines: 2,
        textCapitalization: TextCapitalization.sentences,
        decoration: const InputDecoration(
          labelText: 'Descrição',
          border: OutlineInputBorder(),
        ),
      ),
      const SizedBox(height: 12),
      Row(children: [
        const Text('Quantidade:'),
        const SizedBox(width: 8),
        IconButton.filledTonal(
          onPressed: _quantidade > 1 && !_criando
              ? () => setState(() => _quantidade--)
              : null,
          tooltip: 'Menos uma',
          icon: const Icon(Icons.remove),
        ),
        Text('$_quantidade',
            style: Theme.of(context)
                .textTheme
                .titleMedium
                ?.copyWith(fontWeight: FontWeight.bold)),
        IconButton.filledTonal(
          onPressed: !_criando ? () => setState(() => _quantidade++) : null,
          tooltip: 'Mais uma',
          icon: const Icon(Icons.add),
        ),
      ]),
      if (_erro != null) ...[
        const SizedBox(height: 12),
        Text(_erro!,
            style: TextStyle(color: scheme.error),
            textAlign: TextAlign.center),
      ],
      const SizedBox(height: 16),
      FilledButton.icon(
        onPressed: _criando ? null : _cadastrar,
        icon: _criando
            ? const SizedBox(
                width: 18,
                height: 18,
                child: CircularProgressIndicator(strokeWidth: 2),
              )
            : const Icon(Icons.save_outlined),
        label: Text(_criando ? 'Cadastrando…' : 'Cadastrar no Homebox'),
      ),
    ];
  }

  List<Widget> _painelSucesso(BuildContext context, ColorScheme scheme) {
    final r = _resultado ?? <String, dynamic>{};
    final comFoto = r['foto_anexada'] == true;
    final nome = '${r['nome'] ?? _nome.text.trim()}';
    return [
      Icon(Icons.check_circle_outline, size: 64, color: scheme.primary),
      const SizedBox(height: 12),
      Text(
        "'$nome' cadastrada no Homebox!",
        textAlign: TextAlign.center,
        style: Theme.of(context).textTheme.titleMedium,
      ),
      const SizedBox(height: 8),
      if (comFoto)
        Text('📷 Foto anexada à entidade.',
            textAlign: TextAlign.center,
            style: TextStyle(color: scheme.primary))
      else
        Text(
          '⚠️ Peça criada, mas a foto NÃO anexou '
          '(${r['foto_erro'] ?? 'motivo desconhecido'}). '
          'A foto fica salva por 1 h — tente de novo em seguida.',
          textAlign: TextAlign.center,
          style: TextStyle(color: scheme.tertiary),
        ),
      const SizedBox(height: 24),
      FilledButton.icon(
        onPressed: _reiniciar,
        icon: const Icon(Icons.add_a_photo_outlined),
        label: const Text('Cadastrar outra peça'),
      ),
      const SizedBox(height: 10),
      OutlinedButton(
        onPressed: () => Navigator.of(context).pop(),
        child: const Text('Voltar'),
      ),
    ];
  }

  List<Widget> _painelFalha(BuildContext context) {
    return [
      const Icon(Icons.error_outline, size: 56),
      const SizedBox(height: 12),
      Text(
        _erro ?? 'Algo falhou.',
        textAlign: TextAlign.center,
        style: Theme.of(context).textTheme.bodyMedium,
      ),
      const SizedBox(height: 20),
      FilledButton.icon(
        onPressed: _reiniciar,
        icon: const Icon(Icons.refresh),
        label: const Text('Tentar de novo'),
      ),
    ];
  }
}
