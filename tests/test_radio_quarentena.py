"""
OMEGA DRAKON • PYTEST
Módulo: tests/test_radio_quarentena.py
Descrição: pré-escuta da quarentena no /radio-pro (ordem do dono, 28/11) —
           ouvir as faixas de `revisar/` e `reprovadas/` antes de decidir.

Cobre as duas camadas:
  1. biblioteca — `integrations/radio_quarentena.py` (listagem com motivo,
     separação artista/título e `resolver_faixa` com a trava de caminho);
  2. rotas — `GET /api/radio/quarentena` e `.../audio?id=`, com o gate do
     dono e Range (o `<audio>` do navegador pede pedaços).

Nada do acervo real é tocado: as pastas caem em `tmp_path` e o
`MP3_BASE_DIR` é apontado para lá.
Interface Viva: Nicky Virthy
Arquiteto: Alex Projeti
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import pytest

from integrations import radio_quarentena as rq


# ---------------------------------------------------------------------------
#  Apoio
# ---------------------------------------------------------------------------

def _mp3(caminho: Path, bytes_: int = 1024) -> Path:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_bytes(b"\xff\xfb" + b"\x00" * max(0, bytes_ - 2))
    return caminho


@pytest.fixture()
def quarentena(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Quarentena de mentira com as três naturezas reais do pipeline."""
    _mp3(tmp_path / "revisar" / "Raul Seixas - Água Viva (Ao Vivo).mp3", 2048)
    _mp3(tmp_path / "revisar" / "Desconhecido - Você.mp3")
    _mp3(tmp_path / "revisar" / "duplicadas" / "Raul Seixas - Gita.mp3")
    _mp3(tmp_path / "reprovadas" / "Desconhecido - Caminho II.mp3", 512)
    (tmp_path / "revisar" / "notas.txt").write_text("não é áudio")
    monkeypatch.setenv("MP3_BASE_DIR", str(tmp_path))
    return tmp_path


def _request(port: int, path: str, api_key: str = ""):
    """GET cru; devolve (status, body bytes, headers) — áudio não é JSON."""
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}")
    if api_key:
        req.add_header("X-API-Key", api_key)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, resp.read(), dict(resp.headers)
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), dict(exc.headers)


class _StoreFalso:
    def __init__(self, usuarios: dict[str, SimpleNamespace]) -> None:
        self.usuarios = usuarios

    def login_with_api_key(self, chave: str):
        return self.usuarios.get(chave)

    def validate_session(self, token: str):
        return self.usuarios.get(token)


@pytest.fixture()
def servidor(quarentena: Path):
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


# ---------------------------------------------------------------------------
#  Biblioteca: nomes e listagem
# ---------------------------------------------------------------------------

class TestSepararNome:
    def test_artista_e_titulo(self) -> None:
        assert rq.separar_nome("Raul Seixas - Gita") == ("Raul Seixas", "Gita")

    def test_hifen_no_titulo_nao_quebra(self) -> None:
        assert rq.separar_nome("Banda - Rock - Ao Vivo") == ("Banda", "Rock - Ao Vivo")

    def test_sem_hifen_e_tudo_titulo(self) -> None:
        assert rq.separar_nome("Introdução") == ("", "Introdução")


class TestListagem:
    def test_lista_as_duas_pastas(self, quarentena: Path) -> None:
        d = rq.listar_quarentena()
        assert d["ok"] is True and d["total"] == 4
        assert {f["pasta"] for f in d["faixas"]} == {"revisar", "reprovadas"}

    def test_ignora_o_que_nao_e_audio(self, quarentena: Path) -> None:
        d = rq.listar_quarentena()
        assert all(f["id"].endswith(".mp3") for f in d["faixas"])
        assert not any("notas" in f["id"] for f in d["faixas"])

    def test_metadados_da_faixa(self, quarentena: Path) -> None:
        d = rq.listar_quarentena()
        faixa = next(f for f in d["faixas"] if f["id"].endswith("Água Viva (Ao Vivo).mp3"))
        assert faixa["artista"] == "Raul Seixas"
        assert faixa["titulo"] == "Água Viva (Ao Vivo)"
        assert faixa["pasta_rotulo"] == "Revisar"
        assert faixa["subpasta"] == ""
        assert faixa["mb"] >= 0 and faixa["modificado"]

    def test_subpasta_duplicadas_aparece(self, quarentena: Path) -> None:
        d = rq.listar_quarentena()
        dup = [f for f in d["faixas"] if f["subpasta"] == "duplicadas"]
        assert len(dup) == 1 and dup[0]["id"] == "revisar/duplicadas/Raul Seixas - Gita.mp3"
        assert "cópia exata" in dup[0]["motivo"]

    def test_motivo_por_origem(self, quarentena: Path) -> None:
        d = {f["id"]: f for f in rq.listar_quarentena()["faixas"]}
        assert "versão do acervo" in d["revisar/Raul Seixas - Água Viva (Ao Vivo).mp3"]["motivo"]
        assert "qualidade ou duração" in d["reprovadas/Desconhecido - Caminho II.mp3"]["motivo"]

    def test_ordem_revisar_antes_de_reprovadas(self, quarentena: Path) -> None:
        pastas = [f["pasta"] for f in rq.listar_quarentena()["faixas"]]
        assert pastas == sorted(pastas, key=lambda p: rq.PASTAS.index(p))

    def test_pasta_ausente_nao_e_erro(self, tmp_path: Path) -> None:
        d = rq.listar_quarentena(tmp_path)
        assert d["ok"] is True and d["total"] == 0
        assert [p["existe"] for p in d["pastas"]] == [False, False]

    def test_base_explicita_vence_o_ambiente(self, quarentena: Path,
                                             tmp_path: Path) -> None:
        outra = tmp_path / "outra"
        _mp3(outra / "reprovadas" / "X - Y.mp3")
        assert rq.listar_quarentena(outra)["total"] == 1


# ---------------------------------------------------------------------------
#  Biblioteca: caminho seguro
# ---------------------------------------------------------------------------

class TestResolverFaixa:
    def test_faixa_valida(self, quarentena: Path) -> None:
        alvo = rq.resolver_faixa("revisar/Desconhecido - Você.mp3")
        assert alvo is not None and alvo.is_file()

    def test_travessia_de_pasta(self, quarentena: Path) -> None:
        assert rq.resolver_faixa("revisar/../acervo.db") is None
        assert rq.resolver_faixa("../etc/passwd") is None

    def test_caminho_absoluto(self, quarentena: Path) -> None:
        assert rq.resolver_faixa("/etc/passwd") is None
        assert rq.resolver_faixa("/home/alex/dados/musicas/revisar/x.mp3") is None

    def test_pasta_nao_permitida(self, quarentena: Path) -> None:
        _mp3(quarentena / "acervo" / "Rock" / "A - B.mp3")
        assert rq.resolver_faixa("acervo/Rock/A - B.mp3") is None

    def test_extensao_nao_permitida(self, quarentena: Path) -> None:
        (quarentena / "revisar" / "segredo.txt").write_text("x")
        assert rq.resolver_faixa("revisar/segredo.txt") is None

    def test_arquivo_inexistente(self, quarentena: Path) -> None:
        assert rq.resolver_faixa("revisar/nao-existe.mp3") is None

    def test_vazio_e_lixo(self, quarentena: Path) -> None:
        assert rq.resolver_faixa("") is None
        assert rq.resolver_faixa("   ") is None
        assert rq.resolver_faixa("revisar/" + "a" * 500) is None


# ---------------------------------------------------------------------------
#  Rotas
# ---------------------------------------------------------------------------

class TestRotasQuarentena:
    def test_lista_para_o_dono(self, servidor) -> None:
        status, corpo, _ = _request(servidor.bound_port,
                                    "/api/radio/quarentena", "chave-dono")
        d = json.loads(corpo)
        assert status == 200 and d["ok"] is True and d["total"] == 4

    def test_sem_credencial_401(self, servidor) -> None:
        status, corpo, _ = _request(servidor.bound_port, "/api/radio/quarentena")
        assert status == 401 and json.loads(corpo)["ok"] is False

    def test_conta_comum_403(self, servidor) -> None:
        status, corpo, _ = _request(servidor.bound_port,
                                    "/api/radio/quarentena", "chave-comum")
        assert status == 403 and json.loads(corpo)["ok"] is False

    def test_audio_inteiro(self, servidor) -> None:
        status, corpo, headers = _request(
            servidor.bound_port,
            "/api/radio/quarentena/audio?id=revisar/Desconhecido%20-%20Voc%C3%AA.mp3",
            "chave-dono")
        assert status == 200 and len(corpo) == 1024
        assert headers.get("Content-Type") == "audio/mpeg"
        assert headers.get("Accept-Ranges") == "bytes"

    def test_audio_com_range(self, servidor) -> None:
        req = urllib.request.Request(
            f"http://127.0.0.1:{servidor.bound_port}"
            "/api/radio/quarentena/audio?id=revisar/Raul%20Seixas%20-%20%C3%81gua"
            "%20Viva%20(Ao%20Vivo).mp3")
        req.add_header("X-API-Key", "chave-dono")
        req.add_header("Range", "bytes=0-99")
        with urllib.request.urlopen(req, timeout=10) as resp:
            assert resp.status == 206
            assert len(resp.read()) == 100
            assert resp.headers["Content-Range"] == "bytes 0-99/2048"

    def test_audio_id_invalido_404(self, servidor) -> None:
        status, corpo, _ = _request(
            servidor.bound_port,
            "/api/radio/quarentena/audio?id=../acervo.db", "chave-dono")
        assert status == 404 and json.loads(corpo)["error"] == "faixa_nao_encontrada"

    def test_audio_sem_id_404(self, servidor) -> None:
        status, _, _ = _request(servidor.bound_port,
                                "/api/radio/quarentena/audio", "chave-dono")
        assert status == 404

    def test_audio_sem_credencial_401(self, servidor) -> None:
        status, _, _ = _request(
            servidor.bound_port,
            "/api/radio/quarentena/audio?id=revisar/Desconhecido%20-%20Voc%C3%AA.mp3")
        assert status == 401


# ---------------------------------------------------------------------------
#  Ligação com a página e o roteador (guarda contra sumiço silencioso)
# ---------------------------------------------------------------------------

class TestLigacaoDaPagina:
    def test_rotas_registradas(self) -> None:
        from integrations.api import server

        caminhos = {(r.method, r.path) for r in server.ROUTES}
        assert ("GET", "/api/radio/quarentena") in caminhos
        assert ("GET", "/api/radio/quarentena/audio") in caminhos
        assert "/api/radio/quarentena" in server.AUTH_EXEMPT_PATHS
        assert "/api/radio/quarentena/audio" in server.AUTH_EXEMPT_PATHS

    def test_pagina_tem_a_secao(self) -> None:
        pagina = (Path(__file__).resolve().parent.parent
                  / "site" / "radio-pro.html").read_text(encoding="utf-8")
        assert 'id="qtPlayer"' in pagina
        assert 'id="qtFaixas"' in pagina
        assert "/api/radio/quarentena/audio?id=" in pagina
        assert "qtCarrega()" in pagina
