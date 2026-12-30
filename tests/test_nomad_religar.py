"""Ferramentas estacionadas: estado do container, religar e rotas (30/11).

O dono mandou estacionar 3 das 4 ferramentas ociosas (stirling-pdf,
it-tools, cyberchef — o flatnotes, o caderno, fica) e pediu o botão de
religar no `/admin`. Aqui fica a prova das três peças:

- `core/nomad_tools.estados_containers` lê o `compose ps -a` e nunca
  finge que estacionou (falha do docker = `desconhecido`);
- `core/nomad_tools.religar` roda `compose start` com comando FIXO —
  serviço fora do compose é recusado antes de tocar no docker;
- as rotas `GET /api/nomad/estado` e `POST /api/nomad/religar` têm o
  mesmo portão do resto do painel (401 sem credencial, 403 conta comum)
  e o painel traz o botão.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from types import SimpleNamespace

import pytest

from core import nomad_tools as nt


# ---------------------------------------------------------------------------
#  Runner falso (nenhum teste daqui roda docker de verdade)
# ---------------------------------------------------------------------------

class _RunnerFalso:
    """(argv, timeout) -> (rc, out, err) gravando o comando executado."""

    def __init__(self, rc: int = 0, out: str = "", err: str = "") -> None:
        self.rc, self.out, self.err = rc, out, err
        self.chamadas: list[list[str]] = []

    def __call__(self, argv, timeout_s):
        self.chamadas.append(list(argv))
        return self.rc, self.out, self.err


_SAIDA_PS = (
    "od-stirling-pdf\texited\n"
    "od-it-tools\texited\n"
    "od-cyberchef\trunning\n"
    "od-flatnotes\trunning\n"
    "od-kiwix\trunning\n"
    "linha-estranha-sem-tab\n"
)


class TestEstadosContainers:
    def test_mapeia_od_para_servico_e_mantem_todas_as_nove(self) -> None:
        runner = _RunnerFalso(out=_SAIDA_PS)
        estados = nt.estados_containers(runner=runner)
        # as 9 do catálogo sempre presentes — some com o dado, não com a chave
        assert set(estados) == {f.nome for f in nt.FERRAMENTAS_NOMAD}
        assert estados["stirling-pdf"] == "exited"
        assert estados["it-tools"] == "exited"
        assert estados["cyberchef"] == "running"
        # serviço que o compose nem listou (nunca criado) aparece como ausente
        assert estados["homebox"] == "ausente"

    def test_comando_e_o_compose_do_repo_sem_shell(self) -> None:
        runner = _RunnerFalso(out=_SAIDA_PS)
        nt.estados_containers(runner=runner)
        argv = runner.chamadas[0]
        assert argv[:3] == ["docker", "compose", "-f"]
        assert argv[3] == str(nt.COMPOSE_FILE)
        assert "ps" in argv and "-a" in argv

    def test_falha_do_docker_vira_desconhecido_nas_nove(self) -> None:
        estados = nt.estados_containers(runner=_RunnerFalso(rc=1, err="morto"))
        assert set(estados) == {f.nome for f in nt.FERRAMENTAS_NOMAD}
        assert all(v == "desconhecido" for v in estados.values())

    def test_linha_em_branco_ignorada(self) -> None:
        runner = _RunnerFalso(out="od-kiwix\trunning\n\n\n")
        estados = nt.estados_containers(runner=runner)
        assert estados["kiwix"] == "running"
        assert estados["homebox"] == "ausente"


class TestReligar:
    def test_sucesso_roda_compose_start_no_servico(self) -> None:
        runner = _RunnerFalso(out="Container od-stirling-pdf Started")
        resultado = nt.religar("stirling-pdf", runner=runner)
        assert resultado["ok"] is True
        assert resultado["servico"] == "stirling-pdf"
        argv = runner.chamadas[0]
        assert argv[:3] == ["docker", "compose", "-f"]
        assert argv[3] == str(nt.COMPOSE_FILE)
        assert argv[4:] == ["start", "stirling-pdf"]

    def test_servico_fora_do_compose_e_recusado_sem_chamar_docker(self) -> None:
        runner = _RunnerFalso()
        resultado = nt.religar("../etc; rm -rf /", runner=runner)
        assert resultado["ok"] is False
        assert resultado["error"] == "servico_invalido"
        assert runner.chamadas == []  # docker nem é tocado

    def test_vazio_tambem_e_recusado(self) -> None:
        resultado = nt.religar("", runner=_RunnerFalso())
        assert resultado["error"] == "servico_invalido"

    def test_falha_do_compose_vira_erro_honesto(self) -> None:
        runner = _RunnerFalso(rc=1, err="no such service: x")
        resultado = nt.religar("kiwix", runner=runner)
        assert resultado["ok"] is False
        assert resultado["error"] == "compose_falhou"
        assert "no such service" in resultado["message"]

    def test_todas_as_nove_sao_religaveis(self) -> None:
        for ferramenta in nt.FERRAMENTAS_NOMAD:
            runner = _RunnerFalso()
            assert nt.religar(ferramenta.nome, runner=runner)["ok"] is True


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
def servidor(monkeypatch):
    from integrations.api import APIConfig, APIServer

    # Nenhum teste daqui chama docker de verdade: estado e religação são
    # fake injetados no MESMO módulo que o handler importa.
    monkeypatch.setattr(
        nt, "estados_containers",
        lambda runner=None: {"stirling-pdf": "exited", "it-tools": "exited",
                             "cyberchef": "running", "flatnotes": "running",
                             **{f.nome: "running"
                                for f in nt.FERRAMENTAS_NOMAD
                                if f.nome not in {"stirling-pdf", "it-tools",
                                                  "cyberchef", "flatnotes"}}},
    )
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
    def test_get_estado_dono(self, servidor, monkeypatch) -> None:
        status, dados = _request(servidor.bound_port, "/api/nomad/estado",
                                 api_key="chave-dono")
        assert status == 200 and dados["ok"] is True
        assert set(dados["estacionadas"]) == {"stirling-pdf", "it-tools"}
        por_nome = {f["servico"]: f for f in dados["ferramentas"]}
        assert por_nome["stirling-pdf"]["no_ar"] is False
        assert por_nome["flatnotes"]["no_ar"] is True
        # 30/12: nome padronizado "Português (Ferramenta)" na pílula
        assert por_nome["homebox"]["rotulo"] == "Inventário (HomeBox)"
        assert por_nome["stirling-pdf"]["rotulo"] == "Ferramentas de PDF (Stirling PDF)"

    def test_get_cruza_com_a_sonda_do_monitor(self, servidor) -> None:
        monitor = SimpleNamespace(
            estado=lambda: [{"nome": "stirling-pdf", "ok": False,
                             "detail": "stirling-pdf fora (erro)"}])
        servidor.config.nomad_tools = monitor
        status, dados = _request(servidor.bound_port, "/api/nomad/estado",
                                 api_key="chave-dono")
        assert status == 200
        por_nome = {f["servico"]: f for f in dados["ferramentas"]}
        assert por_nome["stirling-pdf"]["responde"] is False
        assert "fora" in por_nome["stirling-pdf"]["detalhe"]

    def test_get_sem_chave_401(self, servidor) -> None:
        status, dados = _request(servidor.bound_port, "/api/nomad/estado")
        assert status == 401 and dados["ok"] is False

    def test_get_conta_comum_403(self, servidor) -> None:
        status, _ = _request(servidor.bound_port, "/api/nomad/estado",
                             api_key="chave-comum")
        assert status == 403

    def test_post_religa_e_devolve_o_resultado(self, servidor,
                                               monkeypatch) -> None:
        visto = {}

        def _falso(servico, runner=None):
            visto["servico"] = servico
            return {"ok": True, "servico": servico, "output": "Started"}

        monkeypatch.setattr(nt, "religar", _falso)
        status, dados = _request(servidor.bound_port, "/api/nomad/religar",
                                 "POST", "chave-dono",
                                 {"servico": "stirling-pdf"})
        assert status == 200 and dados["ok"] is True
        assert visto["servico"] == "stirling-pdf"

    def test_post_servico_invalido_400(self, servidor) -> None:
        status, dados = _request(servidor.bound_port, "/api/nomad/religar",
                                 "POST", "chave-dono", {"servico": "xyz"})
        assert status == 400 and dados["error"] == "servico_invalido"

    def test_post_sem_chave_401(self, servidor) -> None:
        status, _ = _request(servidor.bound_port, "/api/nomad/religar",
                             "POST", "", {"servico": "kiwix"})
        assert status == 401

    def test_painel_tem_o_botao(self) -> None:
        from integrations.api.server import _ADMIN_PAGE_HTML

        assert 'id="nomad-lista"' in _ADMIN_PAGE_HTML
        assert 'id="nomad-msg"' in _ADMIN_PAGE_HTML
        assert 'id="nomad-refresh"' in _ADMIN_PAGE_HTML
        assert "nomadReligar" in _ADMIN_PAGE_HTML
        assert "/api/nomad/religar" in _ADMIN_PAGE_HTML
        # pílulas usam o rótulo padronizado e o estado em PT
        assert "f.rotulo || f.servico" in _ADMIN_PAGE_HTML
        assert "no ar" in _ADMIN_PAGE_HTML and "estacionada" in _ADMIN_PAGE_HTML
