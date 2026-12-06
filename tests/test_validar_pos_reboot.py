"""Validação pós-reboot: o que voltou depois do reboot (26/11).

Motivo: o veredito do retorno não pode depender da sessão do agente sobreviver
ao reboot — uma unit oneshot roda o validador no boot e manda no Telegram.
"""

from __future__ import annotations

import json

import pytest

from tools import validar_pos_reboot as v

# Função real, guardada antes da fixture: os testes de remontagem precisam dela.
_VERIFICAR_MONTAGENS_REAL = v.verificar_montagens


@pytest.fixture(autouse=True)
def _hds_montadas(monkeypatch):
    """O host de teste não manda no resultado: as HDs do fstab aparecem
    montadas, salvo nos testes que exercitam a remontagem de propósito."""
    monkeypatch.setattr(
        v, "verificar_montagens",
        lambda *a, **k: {ponto: "montado" for ponto, _ in v.MONTAGENS},
    )


def _fake_cmd(mapa: dict[str, str], chave=lambda cmd: " ".join(cmd)):
    def fake(cmd, timeout=20):
        return 0, mapa.get(chave(cmd), "active")
    return fake


def test_recem_iniciado_marca_pos_reboot(monkeypatch) -> None:
    monkeypatch.setattr(v, "uptime_s", lambda: 90.0)
    monkeypatch.setattr(v, "esperar_health", lambda timeout_s=180: {
        "status": "up", "checks": {
            "database": {"ok": True}, "orchestrator": {"ok": True},
            "backup": {"ok": True}, "offsite": {"ok": True},
            "units_instaladas": {"ok": True},
        }, "_espera_s": 8.0,
    })
    monkeypatch.setattr(v, "_cmd", _fake_cmd({}))
    monkeypatch.setattr(v, "reboot_pendente", lambda: False)

    r = v.coletar()

    assert r["recem_iniciado"] is True
    assert r["ok"] is True and r["problemas"] == []
    texto = v.texto_relatorio(r)
    assert texto.startswith("🟢 Pós-reboot OK (uptime 1.5 min)")
    assert "34" not in texto and "5 checks" in texto


def test_servico_de_usuario_inativo_vira_problema(monkeypatch) -> None:
    monkeypatch.setattr(v, "uptime_s", lambda: 60.0)
    monkeypatch.setattr(v, "esperar_health", lambda timeout_s=180: {
        "status": "up", "checks": {}, "_espera_s": 1.0,
    })
    monkeypatch.setattr(v, "_is_active_usuario",
                        lambda nome: "inactive" if "azura" in nome else "active")
    monkeypatch.setattr(v, "_cmd", _fake_cmd({}))
    monkeypatch.setattr(v, "reboot_pendente", lambda: False)

    r = v.coletar()

    assert r["ok"] is False
    assert any("od-azura-proxy" in p and "inactive" in p for p in r["problemas"])
    assert "🟠" in v.texto_relatorio(r)


def test_health_fora_do_ar_e_problema(monkeypatch) -> None:
    monkeypatch.setattr(v, "uptime_s", lambda: 30.0)
    monkeypatch.setattr(v, "esperar_health",
                        lambda timeout_s=180: {"_erro": "URLError: refused",
                                               "_espera_s": 180.0})
    monkeypatch.setattr(v, "_is_active_usuario", lambda nome: "active")
    monkeypatch.setattr(v, "_cmd", _fake_cmd({}))
    monkeypatch.setattr(v, "reboot_pendente", lambda: False)

    r = v.coletar()

    assert r["ok"] is False
    assert any("/health não respondeu" in p for p in r["problemas"])


def test_checagem_manual_nao_se_diz_pos_reboot(monkeypatch) -> None:
    """Uptime alto = não foi reboot: o texto tem de dizer isso."""
    monkeypatch.setattr(v, "uptime_s", lambda: 27843 * 60.0)
    monkeypatch.setattr(v, "esperar_health", lambda timeout_s=180: {
        "status": "up", "checks": {}, "_espera_s": 0.1,
    })
    monkeypatch.setattr(v, "_is_active_usuario", lambda nome: "active")
    monkeypatch.setattr(v, "_cmd", _fake_cmd({}))
    monkeypatch.setattr(v, "reboot_pendente", lambda: True)  # reboot pendente

    r = v.coletar()

    assert r["recem_iniciado"] is False
    texto = v.texto_relatorio(r)
    assert "checagem manual" in texto
    assert "reboot pendente: sim" in texto


def test_estado_gravado_em_json(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(v, "ESTADO", tmp_path / "pos_reboot.json")
    monkeypatch.setattr(v, "coletar", lambda: {"ok": True, "problemas": [],
                                               "uptime_s": 60.0})

    assert v.main(["--sem-envio"]) == 0
    assert json.loads((tmp_path / "pos_reboot.json").read_text()) == {
        "ok": True, "problemas": [], "uptime_s": 60.0,
    }


def _checks(**falhando: bool) -> dict[str, dict]:
    nomes = {"database", "orchestrator", "backup", "offsite", "units_instaladas",
             "mqtt", "tool_homebox"}
    mapa = {n: {"ok": True} for n in nomes}
    for nome, ok in falhando.items():
        mapa[nome] = {"ok": ok}
    return mapa


def test_containers_subindo_nao_viram_falha(monkeypatch) -> None:
    """Boot de 26/11: /health 'degraded' só por container começando = OK."""
    monkeypatch.setattr(v, "uptime_s", lambda: 22.0)
    primeiro = {"status": "degraded", "_espera_s": 6.1,
                "checks": _checks(mqtt=False, tool_homebox=False)}
    depois = {"status": "up", "checks": _checks()}
    monkeypatch.setattr(v, "esperar_health", lambda timeout_s=180: primeiro)
    monkeypatch.setattr(v, "_ler_health", lambda timeout=10: depois)
    monkeypatch.setattr(v.time, "sleep", lambda s: None)
    monkeypatch.setattr(v, "_cmd", _fake_cmd({}))
    monkeypatch.setattr(v, "reboot_pendente", lambda: False)

    r = v.coletar()

    assert r["ok"] is True
    assert r["problemas"] == []
    assert r["containers_pendentes"] == []
    assert r["checks_falhando"] == []
    assert r["health_status"] == "up"
    texto = v.texto_relatorio(r)
    assert texto.startswith("🟢 Pós-reboot OK")
    assert "checks falhando" not in texto


def test_container_que_nao_sobe_na_janela_vira_pendencia(monkeypatch) -> None:
    monkeypatch.setattr(v, "JANELA_TRANSITORIOS_S", 0)
    monkeypatch.setattr(v, "uptime_s", lambda: 40.0)
    estado = {"status": "degraded", "_espera_s": 5.0,
              "checks": _checks(tool_homebox=False)}
    monkeypatch.setattr(v, "esperar_health", lambda timeout_s=180: estado)
    monkeypatch.setattr(v, "_ler_health", lambda timeout=10: estado)
    monkeypatch.setattr(v.time, "sleep", lambda s: None)
    monkeypatch.setattr(v, "_cmd", _fake_cmd({}))
    monkeypatch.setattr(v, "reboot_pendente", lambda: False)

    r = v.coletar()

    assert r["ok"] is False
    assert r["containers_pendentes"] == ["tool_homebox"]
    assert any("containers/broker ainda falhando: tool_homebox" in p
               for p in r["problemas"])
    texto = v.texto_relatorio(r)
    assert "🟠" in texto
    assert "containers ainda fora do ar: tool_homebox" in texto


def test_check_real_falhando_nao_ganha_carencia(monkeypatch) -> None:
    """Banco/orchestrator/backup falhou: não espera container, alarma já."""
    def nao_devia_reler(timeout=10):
        raise AssertionError("não devia reler o /health: há falha real")

    dormiu = {"n": 0}
    monkeypatch.setattr(v.time, "sleep", lambda s: dormiu.__setitem__("n", dormiu["n"] + 1))
    monkeypatch.setattr(v, "uptime_s", lambda: 40.0)
    monkeypatch.setattr(v, "esperar_health", lambda timeout_s=180: {
        "status": "degraded", "_espera_s": 5.0,
        "checks": _checks(database=False, tool_homebox=False),
    })
    monkeypatch.setattr(v, "_ler_health", nao_devia_reler)
    monkeypatch.setattr(v, "_cmd", _fake_cmd({}))
    monkeypatch.setattr(v, "reboot_pendente", lambda: False)

    r = v.coletar()

    assert dormiu["n"] == 0
    assert r["ok"] is False
    assert any("check database não está ok" in p for p in r["problemas"])
    assert r["containers_pendentes"] == ["tool_homebox"]


def test_relatorio_conta_a_espera_dos_containers() -> None:
    texto = v.texto_relatorio({
        "ok": True, "problemas": [], "uptime_s": 120.0, "recem_iniciado": True,
        "health_status": "up", "checks": 34, "espera_core_s": 6.1,
        "espera_transitorios_s": 12.0, "containers_pendentes": [],
        "checks_falhando": [], "servicos": {}, "timers": {},
        "kernel": "6.8.0-151-generic", "reboot_pendente": False,
    })

    assert "containers: subiram em ~12.0s (espera do boot)" in texto


# ---------------------------------------------------------------------------
# Funções de apoio (relógio, comandos, ambiente, rede)
# ---------------------------------------------------------------------------

def test_uptime_lido_do_proc(monkeypatch) -> None:
    class FakeProc:
        def read_text(self):
            return "123.45 67.89\n"

    monkeypatch.setattr(v, "Path", lambda _: FakeProc())
    assert v.uptime_s() == 123.45


def test_uptime_ilegivel_devolve_zero(monkeypatch) -> None:
    class FakeProc:
        def read_text(self):
            raise OSError("sem /proc")

    monkeypatch.setattr(v, "Path", lambda _: FakeProc())
    assert v.uptime_s() == 0.0

    class FakeRuim:
        def read_text(self):
            return "nao-numero"

    monkeypatch.setattr(v, "Path", lambda _: FakeRuim())
    assert v.uptime_s() == 0.0


def test_cmd_devolve_saida_ou_erro(monkeypatch) -> None:
    class Resultado:
        returncode = 0
        stdout = " active \n"
        stderr = ""

    monkeypatch.setattr(v.subprocess, "run", lambda *a, **k: Resultado())
    assert v._cmd(["systemctl", "is-active", "od-core"]) == (0, "active")

    def explode(*a, **k):
        raise OSError("sem binario")

    monkeypatch.setattr(v.subprocess, "run", lambda *a, **k: Resultado())
    monkeypatch.setattr(v.subprocess, "run", explode)
    codigo, saida = v._cmd(["inexistente"])
    assert codigo == 1 and "OSError" in saida


def test_reboot_pendente_le_a_flag(monkeypatch) -> None:
    class FakePath:
        def __init__(self, existe: bool) -> None:
            self.existe = existe

        def exists(self) -> bool:
            return self.existe

    monkeypatch.setattr(v, "Path", lambda _: FakePath(True))
    assert v.reboot_pendente() is True
    monkeypatch.setattr(v, "Path", lambda _: FakePath(False))
    assert v.reboot_pendente() is False


def test_is_active_usuario_como_root_usa_runuser(monkeypatch) -> None:
    chamadas = []
    monkeypatch.setattr(v.os, "geteuid", lambda: 0)

    def fake_cmd(cmd, timeout=20):
        chamadas.append(cmd)
        return 0, ""

    monkeypatch.setattr(v, "_cmd", fake_cmd)

    assert v._is_active_usuario("od-core.service") == "erro (0)"
    assert chamadas[0][:3] == ["runuser", "-u", "alex"]
    assert "XDG_RUNTIME_DIR=/run/user/1000" in chamadas[0]


def test_is_active_usuario_como_alex_nao_usa_runuser(monkeypatch) -> None:
    chamadas = []
    monkeypatch.setattr(v.os, "geteuid", lambda: 1000)
    monkeypatch.setattr(v, "_cmd", lambda cmd, timeout=20: chamadas.append(cmd) or (0, "active"))

    assert v._is_active_usuario("od-core.service") == "active"
    assert chamadas == [["systemctl", "--user", "is-active", "od-core.service"]]


def test_env_prefere_ambiente_depois_arquivo(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("OD_CHAVE_TESTE", "do-ambiente")
    assert v._env("OD_CHAVE_TESTE") == "do-ambiente"

    monkeypatch.delenv("OD_CHAVE_TESTE", raising=False)
    monkeypatch.setattr(v, "RAIZ", tmp_path)
    (tmp_path / ".env").write_text(
        'OD_CHAVE_TESTE="do-arquivo"\nOUTRA=1\n', encoding="utf-8"
    )
    assert v._env("OD_CHAVE_TESTE") == "do-arquivo"
    assert v._env("AUSENTE") == ""

    monkeypatch.setattr(v, "RAIZ", tmp_path / "nao-existe")
    assert v._env("OD_CHAVE_TESTE") == ""


def test_ler_health_manda_a_chave(monkeypatch) -> None:
    capturado = {}

    class Resposta:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def read(self):
            return b'{"status":"up"}'

    def fake_urlopen(req, timeout=10):
        capturado["req"] = req
        capturado["timeout"] = timeout
        return Resposta()

    monkeypatch.setattr(v, "_env", lambda chave: "chave-123")
    monkeypatch.setattr(v.urllib.request, "urlopen", fake_urlopen)

    assert v._ler_health(timeout=7) == {"status": "up"}
    assert capturado["req"].get_header("X-api-key") == "chave-123"
    assert capturado["timeout"] == 7


def test_esperar_health_tenta_ate_responder(monkeypatch) -> None:
    respostas = iter([RuntimeError("subindo"), {"status": "up"}])
    monkeypatch.setattr(v, "_ler_health", lambda: next(respostas))
    monkeypatch.setattr(v.time, "sleep", lambda s: None)

    dados = v.esperar_health(timeout_s=5)

    assert dados["status"] == "up"
    assert "_espera_s" in dados


def test_esperar_health_esgotado_guarda_ultimo_erro(monkeypatch) -> None:
    monkeypatch.setattr(v, "_ler_health", lambda: (_ for _ in ()).throw(RuntimeError("recusado")))
    monkeypatch.setattr(v.time, "sleep", lambda s: None)
    monkeypatch.setattr(v.time, "time", iter([0.0, 0.0, 9.0, 9.0]).__next__)

    dados = v.esperar_health(timeout_s=5)

    assert "RuntimeError: recusado" in dados["_erro"]
    assert dados["_espera_s"] == 9.0


def test_aguardar_transitorios_para_quando_health_cai(monkeypatch) -> None:
    saude = {"checks": {"tool_homebox": {"ok": False}}}
    monkeypatch.setattr(v, "_ler_health", lambda: (_ for _ in ()).throw(OSError("caiu")))
    monkeypatch.setattr(v.time, "sleep", lambda s: None)
    monkeypatch.setattr(v, "JANELA_TRANSITORIOS_S", 30)

    # timeout_s alto: só a exceção da releitura encerra a espera.
    resultado = v.aguardar_transitorios(saude, timeout_s=30)

    assert resultado["checks"] == {"tool_homebox": {"ok": False}}
    assert "_espera_transitorios_s" in resultado


def test_coletar_marca_check_real_e_timer_fora(monkeypatch) -> None:
    monkeypatch.setattr(v, "uptime_s", lambda: 60.0)
    monkeypatch.setattr(v, "esperar_health", lambda timeout_s=180: {
        "status": "degraded", "_espera_s": 1.0,
        "checks": {"database": {"ok": True}, "foo": {"ok": False}},
    })
    monkeypatch.setattr(v, "_is_active_usuario", lambda nome: "active")

    def fake_cmd(cmd, timeout=20):
        if cmd[-1] == "od-io-probe.timer":
            return 0, "inactive"
        return 0, "active"

    monkeypatch.setattr(v, "_cmd", fake_cmd)
    monkeypatch.setattr(v, "reboot_pendente", lambda: False)

    r = v.coletar()

    assert any("check foo não está ok" in p for p in r["problemas"])
    assert any("timer od-io-probe.timer: inactive" in p for p in r["problemas"])


def test_verificar_montagens_remonta_hd_que_ficou_fora(monkeypatch) -> None:
    # Boot de 04/12: fsck da MIDIA morto com TERM, /home/alex/Midia vazio.
    estado = {"/home/alex/Midia": False}

    def falso_ismount(ponto):
        return estado[ponto]

    def fake_cmd(cmd, timeout=20):
        # O `systemctl start` monta de verdade: o ponto passa a responder.
        estado["/home/alex/Midia"] = True
        return 0, ""

    monkeypatch.setattr(v, "verificar_montagens", _VERIFICAR_MONTAGENS_REAL)
    monkeypatch.setattr(v, "_montado", falso_ismount)
    monkeypatch.setattr(v, "_cmd", fake_cmd)
    monkeypatch.setattr(v.time, "sleep", lambda s: None)

    resultado = v.verificar_montagens(
        pontos=(("/home/alex/Midia", "home-alex-Midia.mount"),), espera_s=1
    )

    assert resultado["/home/alex/Midia"] == "remontado"


def test_verificar_montagens_disco_ausente_nao_mente(monkeypatch) -> None:
    monkeypatch.setattr(v, "verificar_montagens", _VERIFICAR_MONTAGENS_REAL)
    monkeypatch.setattr(v, "_montado", lambda ponto: False)
    monkeypatch.setattr(v, "_cmd", lambda cmd, timeout=20: (1, "Unit not found"))
    monkeypatch.setattr(v.time, "sleep", lambda s: None)

    resultado = v.verificar_montagens(
        pontos=(("/home/alex/Arquivos", "home-alex-Arquivos.mount"),), espera_s=0
    )

    assert resultado["/home/alex/Arquivos"].startswith("fora do ar")
    assert "Unit not found" in resultado["/home/alex/Arquivos"]


def test_montagem_fora_do_ar_vira_problema_e_aparece_no_relatorio(monkeypatch) -> None:
    monkeypatch.setattr(v, "uptime_s", lambda: 60.0)
    monkeypatch.setattr(v, "esperar_health", lambda timeout_s=180: {
        "status": "up", "checks": {}, "_espera_s": 1.0,
    })
    monkeypatch.setattr(v, "_is_active_usuario", lambda nome: "active")
    monkeypatch.setattr(
        v, "verificar_montagens",
        lambda *a, **k: {"/home/alex/Midia": "fora do ar (exit 32)"},
    )
    monkeypatch.setattr(v, "_cmd", _fake_cmd({}))
    monkeypatch.setattr(v, "reboot_pendente", lambda: False)

    r = v.coletar()

    assert r["ok"] is False
    assert any("HD /home/alex/Midia não montada no boot" in p for p in r["problemas"])
    assert "HDs: Midia=fora do ar (exit 32)" in v.texto_relatorio(r)


def test_enviar_telegram_sem_credencial_nao_chama_rede(monkeypatch) -> None:
    monkeypatch.setattr(v, "_env", lambda chave: "")
    assert v.enviar_telegram("oi") is False


def test_enviar_telegram_sucesso_e_falha(monkeypatch) -> None:
    monkeypatch.setattr(
        v, "_env",
        lambda chave: "token" if chave == "TELEGRAM_BOT_TOKEN" else "123, 456",
    )

    class Resposta:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def read(self):
            return b'{"ok": true}'

    monkeypatch.setattr(v.urllib.request, "urlopen", lambda req, timeout=30: Resposta())
    assert v.enviar_telegram("oi") is True

    def explode(*a, **k):
        raise OSError("sem internet")

    monkeypatch.setattr(v.urllib.request, "urlopen", explode)
    assert v.enviar_telegram("oi") is False


def test_main_com_envio_registra_resultado(monkeypatch, tmp_path, capsys) -> None:
    monkeypatch.setattr(v, "ESTADO", tmp_path / "pos_reboot.json")
    monkeypatch.setattr(v, "coletar", lambda: {
        "ok": True, "problemas": [], "uptime_s": 60.0, "recem_iniciado": True,
        "health_status": "up", "checks": 5, "servicos": {}, "timers": {},
        "kernel": "6.8", "reboot_pendente": False,
    })
    monkeypatch.setattr(v, "enviar_telegram", lambda texto: True)

    assert v.main([]) == 0

    saida = capsys.readouterr().out
    assert "telegram: enviado" in saida
    assert json.loads((tmp_path / "pos_reboot.json").read_text())["telegram"] is True
