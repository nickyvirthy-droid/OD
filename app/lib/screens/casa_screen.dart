import 'package:flutter/material.dart';

import '../services/od_api.dart';

/// Aba "Casa" — luzes e tomadas do lar no bolso (frente "App por papel").
///
/// Duas actions do servidor, sem lógica nova do lado de lá:
///   - `ha_lights` (leitura, qualquer papel) lista `switch.*`/`light.*`;
///   - `ha_device_control` (escrita do papel família) liga/desliga UM
///     aparelho com a confirmação de 2 passos do próprio servidor — a 1ª
///     chamada devolve `needs_confirmation` e a 2ª, com os mesmos params,
///     executa (TTL de 120 s, mesma chave `(user, entidade, ação)` do chat).
///
/// O servidor é a fonte de verdade: depois de cada comando a lista é
/// relida (`ha_lights` de novo) — o estado mostrado é o estado real, nunca
/// a expectativa do app.
class CasaScreen extends StatefulWidget {
  const CasaScreen({super.key, required this.api, this.userId = ''});

  final OdApi api;

  /// id da conta logada — entra no `user_id` da confirmação de 2 passos
  /// para o "sim" valer por usuário (mesma semântica do chat).
  final String userId;

  @override
  State<CasaScreen> createState() => _CasaScreenState();
}

class _CasaScreenState extends State<CasaScreen> {
  List<Map<String, dynamic>> _lights = const [];
  bool _carregando = true;
  String? _erro;

  /// Entidades com comando em voo (desliga o switch durante a chamada).
  final Set<String> _ocupados = <String>{};

  @override
  void initState() {
    super.initState();
    _carregar();
  }

  Future<void> _carregar() async {
    setState(() {
      _carregando = true;
      _erro = null;
    });
    try {
      final lights = await widget.api.getHaLights();
      if (!mounted) return;
      setState(() => _lights = lights);
    } on OdApiError catch (e) {
      if (!mounted) return;
      setState(() => _erro = e.message);
    } catch (e) {
      if (!mounted) return;
      setState(() => _erro = '$e');
    } finally {
      if (mounted) setState(() => _carregando = false);
    }
  }

  Future<void> _alternar(Map<String, dynamic> light, bool on) async {
    final entity = '${light['entity']}';
    final nome = '${light['name'] ?? entity}';
    setState(() => _ocupados.add(entity));
    try {
      var r = await widget.api.controlHaDevice(
        entityId: entity,
        on: on,
        userId: widget.userId,
      );
      if (r['needs_confirmation'] == true) {
        final confirmado = await _confirmar(nome, on);
        if (confirmado != true) {
          // Cancelou: nada executa. O pendente do servidor expira sozinho
          // em 120 s (e a lista não muda — o estado continua o real).
          return;
        }
        // 2ª chamada com os MESMOS params = o "sim" do fluxo do servidor.
        r = await widget.api.controlHaDevice(
          entityId: entity,
          on: on,
          userId: widget.userId,
        );
      }
      if (r['executed'] != true && r['ok'] != true) {
        _aviso('${r['error'] ?? 'não confirmou'}: ${r['hint'] ?? nome}');
      }
    } on OdApiError catch (e) {
      _aviso(e.message);
    } catch (e) {
      _aviso('$e');
    } finally {
      // Releitura honesta: o estado exibido passa a ser o do HA.
      await _recarregarEmSilencio();
      if (mounted) setState(() => _ocupados.remove(entity));
    }
  }

  Future<void> _recarregarEmSilencio() async {
    try {
      final lights = await widget.api.getHaLights();
      if (mounted) setState(() => _lights = lights);
    } catch (_) {
      // Falha na releitura não derruba a aba: a lista anterior continua
      // e o próximo pull-to-refresh (ou retomada) tenta de novo.
    }
  }

  Future<bool?> _confirmar(String nome, bool on) {
    return showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text('${on ? 'Ligar' : 'Desligar'} $nome?'),
        content: const Text(
          'A confirmação vale por 2 minutos — é a mesma de 2 passos do chat.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: const Text('Cancelar'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(context).pop(true),
            child: const Text('Confirmar'),
          ),
        ],
      ),
    );
  }

  void _aviso(String mensagem) {
    if (!mounted) return;
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(mensagem)));
  }

  @override
  Widget build(BuildContext context) {
    if (_carregando) {
      return const Center(child: CircularProgressIndicator());
    }
    if (_erro != null) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Icons.home_outlined, size: 40),
              const SizedBox(height: 12),
              Text('$_erro', textAlign: TextAlign.center),
              const SizedBox(height: 12),
              FilledButton.icon(
                onPressed: _carregar,
                icon: const Icon(Icons.refresh),
                label: const Text('Tentar de novo'),
              ),
            ],
          ),
        ),
      );
    }
    if (_lights.isEmpty) {
      return const Center(
        child: Text('Nenhuma luz ou tomada encontrada no Home Assistant'),
      );
    }
    return RefreshIndicator(
      onRefresh: _carregar,
      child: ListView.separated(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.symmetric(vertical: 8),
        itemCount: _lights.length,
        separatorBuilder: (_, __) => const Divider(height: 1),
        itemBuilder: (context, index) {
          final light = _lights[index];
          final entity = '${light['entity']}';
          final nome = '${light['name'] ?? entity}';
          final ligada = light['on'] == true;
          final ocupado = _ocupados.contains(entity);
          return ListTile(
            leading: Icon(
              entity.startsWith('switch.')
                  ? Icons.power_settings_new
                  : Icons.lightbulb_outline,
              color: ligada ? Theme.of(context).colorScheme.primary : null,
            ),
            title: Text(nome),
            subtitle: Text(
              entity.startsWith('switch.') ? 'Tomada · $entity' : 'Luz · $entity',
            ),
            trailing: Switch(
              value: ligada,
              onChanged: ocupado ? null : (on) => _alternar(light, on),
            ),
          );
        },
      ),
    );
  }
}
