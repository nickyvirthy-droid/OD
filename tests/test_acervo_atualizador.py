"""Atualizador do acervo pelo painel: estado, disparo e rotas (30/11)."""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import pytest

from integrations import acervo_atualizador as ac


class _PopenFalso:
    """Popen de mentira: registra o comando e devolve um pid qualquer."""

    def __init__(self, registro: dict, pid: int = 4321) -> None:
        self.registro = registro
        self.pid = pid

    def __call__(self, comando, **kwargs):
        self.registro["comando"] = comando
        self.registro["kwargs"] = kwargs
        return self


def _sem_processo_real(monkeypatch, registro: dict | None = None) -> dict:
    """Troca o `subprocess` do módulo: nenhum teste sobe um ciclo de verdade."""
    import subprocess

    registro = {} if registro is None else registro
    monkeypatch.setattr(
        ac, "subprocess",
        SimpleNamespace(Popen=_PopenFalso(registro),
                        DEVNULL=subprocess.DEVNULL,
                        STDOUT=subprocess.STDOUT),
    )
    return registro


@pytest.fixture()
def estado_tmp(tmp_path, monkeypatch):
    """Estado e log em tmp e Popen falso: nada toca o data/ real."""
    monkeypatch.setattr(ac, "ESTADO_FILE", tmp_path / "estado.json")
    monkeypatch.setattr(ac, "LOG_FILE", tmp_path / "log.txt")
    _sem_processo_real(monkeypatch)
    return tmp_path


def _estado(dados: dict) -> None:
    ac.ESTADO_FILE.write_text(json.dumps(dados), encoding="utf-8")


class TestEstado:
    def test_sem_arquivo_e_parado(self, estado_tmp) -> None:
        dados = ac.estado()
        assert dados["ativo"] is False and dados["resultado"] is None
        assert dados["limite"] == ac.LIMITE_PADRAO

    def test_le_o_que_foi_gravado(self, estado_tmp) -> None:
        _estado({"ativo": False, "resultado": {"sync": True}})
        assert ac.estado()["resultado"] == {"sync": True}

    def test_json_quebrado_nao_estoura(self, estado_tmp) -> None:
        ac.ESTADO_FILE.write_text("{nao e json", encoding="utf-8")
        assert ac.estado()["ativo"] is False

    def test_processo_morto_sem_resultado_fecha_com_erro(
            self, estado_tmp, monkeypatch) -> None:
        _estado({"ativo": True, "pid": 123, "resultado": None})
        monkeypatch.setattr(ac, "_pid_vivo", lambda pid: False)
        dados = ac.estado()
        assert dados["ativo"] is False
        assert dados["erro"] == "processo_encerrou_sem_resultado"
        # Ficou gravado: a tela não volta a dizer "rodando" no próximo GET.
        assert json.loads(ac.ESTADO_FILE.read_text())["ativo"] is False

    def test_processo_vivo_continua_ativo(self, estado_tmp, monkeypatch) -> None:
        _estado({"ativo": True, "pid": 123, "resultado": None})
        monkeypatch.setattr(ac, "_pid_vivo", lambda pid: True)
        assert ac.estado()["ativo"] is True

    def test_resultado_gravado_nao_vira_erro(self, estado_tmp,
                                            monkeypatch) -> None:
        _estado({"ativo": True, "pid": 123, "resultado": {"ok": True}})
        monkeypatch.setattr(ac, "_pid_vivo", lambda pid: False)
        dados = ac.estado()
        assert dados["erro"] == ""


class TestIniciar:
    def test_dispara_processo_separado_e_grava_estado(
            self, estado_tmp, monkeypatch) -> None:
        chamadas = _sem_processo_real(monkeypatch)

        dados = ac.iniciar(limite=12, letras=False)
        assert dados["ok"] is True and dados["ativo"] is True
        assert dados["pid"] == 4321 and dados["limite"] == 12
        assert chamadas["comando"][1:] == [
            "-m", "integrations.acervo_atualizador", "--executar",
            "--limite", "12", "--sem-letras",
        ]
        assert chamadas["kwargs"]["cwd"] == str(ac.REPO_ROOT)
        assert chamadas["kwargs"]["start_new_session"] is True
        gravado = json.loads(ac.ESTADO_FILE.read_text(encoding="utf-8"))
        assert gravado["ativo"] is True and gravado["letras"] is False

    def test_recusa_quando_ja_existe_ciclo_rodando(
            self, estado_tmp, monkeypatch) -> None:
        _estado({"ativo": True, "pid": 123})
        monkeypatch.setattr(ac, "_pid_vivo", lambda pid: True)

        def boom(*a, **k):
            raise AssertionError("não devia subir um segundo processo")

        monkeypatch.setattr(ac.subprocess, "Popen", boom)
        dados = ac.iniciar()
        assert dados["ok"] is False and dados["error"] == "ja_em_execucao"

    def test_limite_fora_da_faixa_e_aparado(self, estado_tmp, monkeypatch) -> None:
        # Sem processo vivo: o estado anterior fecha sozinho entre as chamadas.
        monkeypatch.setattr(ac, "_pid_vivo", lambda pid: False)
        assert ac.iniciar(limite=9999)["limite"] == 500
        assert ac.iniciar(limite=0)["limite"] == 1
        assert ac.iniciar(limite=None)["limite"] == ac.LIMITE_PADRAO

    def test_falha_do_popen_devolve_erro(self, estado_tmp, monkeypatch) -> None:
        def explode(*a, **k):
            raise OSError("sem espaco")

        monkeypatch.setattr(ac.subprocess, "Popen", explode)
        dados = ac.iniciar()
        assert dados["ok"] is False and dados["error"] == "falha_ao_iniciar"


class TestExecutar:
    def test_grava_o_resultado_do_ciclo(self, estado_tmp, monkeypatch) -> None:
        from tools import atualizar_acervo as aa

        visto = {}
        monkeypatch.setattr(aa, "rodar", lambda **k: visto.update(k) or
                            {"ok": True, "sync": True})
        _estado({"ativo": True, "pid": 1, "iniciado_em": "10:00:00"})

        dados = ac.executar(limite=5, letras=False)
        assert visto == {"limite": 5, "letras": False}
        assert dados["ativo"] is False and dados["resultado"]["sync"] is True
        assert dados["iniciado_em"] == "10:00:00"
        assert json.loads(ac.ESTADO_FILE.read_text())["resultado"]["ok"] is True

    def test_excecao_do_ciclo_vira_erro_gravado(self, estado_tmp,
                                                monkeypatch) -> None:
        from tools import atualizar_acervo as aa

        def explode(**k):
            raise RuntimeError("Gemini fora")

        monkeypatch.setattr(aa, "rodar", explode)
        dados = ac.executar()
        assert dados["ativo"] is False
        assert dados["resultado"] is None
        assert "Gemini fora" in dados["erro"]

    def test_main_json_imprime_estado(self, estado_tmp, capsys) -> None:
        _estado({"ativo": False, "resultado": {"sync": True}})
        assert ac.main(["--json"]) == 0
        assert json.loads(capsys.readouterr().out)["resultado"] == {"sync": True}

    def test_main_executar_roda_o_ciclo(self, estado_tmp, monkeypatch) -> None:
        visto = {}
        monkeypatch.setattr(ac, "executar",
                            lambda **k: visto.update(k) or {"ativo": False})
        assert ac.main(["--executar", "--limite", "3", "--sem-letras"]) == 0
        assert visto == {"limite": 3, "letras": False}


# ---------------------------------------------------------------------------
#  Rotas do painel
# ---------------------------------------------------------------------------

class _StoreFalso:
    def __init__(self, usuarios: dict[str, SimpleNamespace]) -> None:
        self.usuarios = usuarios

    def login_with_api_key(self, chave: str):
        return self.usuarios.get(chave)

    def validate_session(self, token: str):
        return self.usuarios.get(token)


@pytest.fixture()
def servidor(estado_tmp):
    from integrations.api import APIConfig, APIServer

    store = _StoreFalso({
        "chave-dono": SimpleNamespace(username="alex", role="admin"),
        "chave-comum": SimpleNamespace(username="fulano", role="user"),
    })
    cfg = APIConfig(port=0, rate_limit_max=0, user_store=store,
                    owner_username="alex")
    srv = APIServer(None, config=cfg)
    srv.serve_background()
    yield srv
    srv.stop()


def _request(port: int, path: str, metodo: str = "GET", api_key: str = "",
             corpo: dict | None = None):
    dados = json.dumps(corpo).encode() if corpo is not None else None
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}",
                                 data=dados, method=metodo)
    if api_key:
        req.add_header("X-API-Key", api_key)
    if dados is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read() or b"{}")


class TestRotas:
    def test_get_estado(self, servidor) -> None:
        _estado({"ativo": False, "resultado": {"sync": True}})
        status, dados = _request(servidor.bound_port,
                                 "/api/radio/acervo/atualizar", api_key="chave-dono")
        assert status == 200 and dados["ok"] is True
        assert dados["resultado"] == {"sync": True}

    def test_get_sem_chave_401(self, servidor) -> None:
        status, dados = _request(servidor.bound_port,
                                 "/api/radio/acervo/atualizar")
        assert status == 401 and dados["ok"] is False

    def test_get_conta_comum_403(self, servidor) -> None:
        status, _ = _request(servidor.bound_port,
                             "/api/radio/acervo/atualizar", api_key="chave-comum")
        assert status == 403

    def test_post_dispara_e_responde_202(self, servidor) -> None:
        status, dados = _request(servidor.bound_port,
                                 "/api/radio/acervo/atualizar", "POST",
                                 "chave-dono", {"limite": 4, "letras": False})
        assert status == 202 and dados["ok"] is True and dados["ativo"] is True
        assert dados["limite"] == 4 and dados["letras"] is False

    def test_post_com_ciclo_rodando_409(self, servidor, monkeypatch) -> None:
        _estado({"ativo": True, "pid": 123})
        monkeypatch.setattr(ac, "_pid_vivo", lambda pid: True)
        status, dados = _request(servidor.bound_port,
                                 "/api/radio/acervo/atualizar", "POST",
                                 "chave-dono", {})
        assert status == 409 and dados["error"] == "ja_em_execucao"

    def test_pagina_curadoria_tem_o_botao(self) -> None:
        """31/12/2026 (135ª): o botão do atualizador saiu do /admin (antiga
        seção "Rádio — acervo e cantores") e vive na página
        /radio-curadoria, mesclado com a curadoria."""
        from pathlib import Path

        from integrations.api.server import _ADMIN_PAGE_HTML

        assert 'id="acervo-atualizar"' not in _ADMIN_PAGE_HTML
        raiz = Path(__file__).resolve().parents[1]
        html = (raiz / "site_admin" / "radio-curadoria.html").read_text(
            encoding="utf-8")
        assert 'id="crAcervoAtualizar"' in html
        assert 'id="crAcervoEstado"' in html
        assert "acervoDisparar" in html
