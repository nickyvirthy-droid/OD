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

import importlib.util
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
        assert rq.resolver_faixa("/home/alex/Midia/musicas/revisar/x.mp3") is None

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
        assert ("POST", "/api/radio/quarentena/aprovar-lote") in caminhos
        assert "/api/radio/quarentena" in server.AUTH_EXEMPT_PATHS
        assert "/api/radio/quarentena/audio" in server.AUTH_EXEMPT_PATHS
        assert "/api/radio/quarentena/aprovar-lote" in server.AUTH_EXEMPT_PATHS

    def test_pagina_tem_a_secao(self) -> None:
        pagina = (Path(__file__).resolve().parent.parent
                  / "site_admin" / "radio-curadoria.html").read_text(encoding="utf-8")
        assert 'id="qtPlayer"' in pagina
        assert 'id="qtFaixas"' in pagina
        assert "/api/radio/quarentena/audio?id=" in pagina
        assert "qtCarrega()" in pagina


# ---------------------------------------------------------------------------
#  Filtro por motivo (pedido do dono, 29/11)
# ---------------------------------------------------------------------------

class TestFiltroPorMotivo:
    """Chave derivada da pasta/pareamento, contagem total e filtro no servidor."""

    def test_chave_vem_da_pasta_e_do_pareamento(self, quarentena: Path) -> None:
        d = {f["id"]: f for f in rq.listar_quarentena()["faixas"]}
        # sem acervo.db: revisar solta não tem o que comparar
        assert d["revisar/Raul Seixas - Água Viva (Ao Vivo).mp3"]["motivo_chave"] == "sem_original"
        assert d["revisar/duplicadas/Raul Seixas - Gita.mp3"]["motivo_chave"] == "duplicada"
        assert d["reprovadas/Desconhecido - Caminho II.mp3"]["motivo_chave"] == "qualidade"

    def test_parecida_quando_o_acervo_tem_a_original(self, quarentena: Path) -> None:
        _acervo_db(quarentena, [
            ("acervo/Rock/Raul Seixas - Água Viva.mp3", "Raul Seixas", "Água Viva"),
        ])
        d = {f["id"]: f for f in rq.listar_quarentena()["faixas"]}
        agua = d["revisar/Raul Seixas - Água Viva (Ao Vivo).mp3"]
        assert agua["motivo_chave"] == "parecida"
        assert agua["motivo_rotulo"] == "Parecida no acervo"

    def test_duplicada_vence_parecida(self, quarentena: Path) -> None:
        """Cópia exata também tem parecida (razão 1.0), mas o rótulo é duplicada."""
        _acervo_db(quarentena, [
            ("acervo/Rock/Raul Seixas - Gita.mp3", "Raul Seixas", "Gita"),
        ])
        d = {f["id"]: f for f in rq.listar_quarentena()["faixas"]}
        gita = d["revisar/duplicadas/Raul Seixas - Gita.mp3"]
        assert gita["parece"] and gita["motivo_chave"] == "duplicada"

    def test_contagem_de_todos_os_motivos(self, quarentena: Path) -> None:
        d = rq.listar_quarentena()
        contagem = {m["chave"]: m["total"] for m in d["motivos"]}
        assert contagem == {"duplicada": 1, "parecida": 0,
                            "sem_original": 2, "qualidade": 1}
        assert sum(contagem.values()) == d["total"] == 4
        assert [m["chave"] for m in d["motivos"]] == list(rq.MOTIVOS_ORDEM)

    def test_filtro_traz_so_o_motivo_e_mantem_o_total(self, quarentena: Path) -> None:
        d = rq.listar_quarentena(motivo="duplicada")
        assert d["ok"] is True and d["filtro"] == "duplicada"
        assert d["total"] == 4 and d["total_filtrado"] == 1
        assert [f["id"] for f in d["faixas"]] == [
            "revisar/duplicadas/Raul Seixas - Gita.mp3"]
        assert {m["total"] for m in d["motivos"]} == {1, 0, 2, 1}

    def test_filtro_sem_resultado_nao_quebra(self, quarentena: Path) -> None:
        d = rq.listar_quarentena(motivo="parecida")
        assert d["total_filtrado"] == 0 and d["faixas"] == []
        assert d["total"] == 4

    def test_motivo_desconhecido_recusa(self, quarentena: Path) -> None:
        d = rq.listar_quarentena(motivo="qualquer-coisa")
        assert d["ok"] is False and d["error"] == "motivo_invalido"
        assert d["validos"] == list(rq.MOTIVOS_ORDEM)

    def test_sem_filtro_mantem_a_lista_inteira(self, quarentena: Path) -> None:
        d = rq.listar_quarentena(motivo="")
        assert d["filtro"] == "" and d["total_filtrado"] == d["total"] == 4


class TestRotasDoFiltro:
    def test_rota_filtra(self, servidor) -> None:
        status, corpo, _h = _request(
            servidor.bound_port, "/api/radio/quarentena?motivo=duplicada",
            "chave-dono")
        dados = json.loads(corpo)
        assert status == 200 and dados["filtro"] == "duplicada"
        assert dados["total"] == 4 and len(dados["faixas"]) == 1
        assert len(dados["motivos"]) == 4  # chips continuam com todos os números

    def test_rota_motivo_invalido_400(self, servidor) -> None:
        status, corpo, _h = _request(
            servidor.bound_port, "/api/radio/quarentena?motivo=nada", "chave-dono")
        assert status == 400 and json.loads(corpo)["error"] == "motivo_invalido"

    def test_rota_sem_motivo_200(self, servidor) -> None:
        status, corpo, _h = _request(servidor.bound_port, "/api/radio/quarentena",
                                     "chave-dono")
        assert status == 200 and json.loads(corpo)["total"] == 4

    def test_pagina_tem_os_chips(self) -> None:
        pagina = (Path(__file__).resolve().parent.parent
                  / "site_admin" / "radio-curadoria.html").read_text(encoding="utf-8")
        assert 'id="qtFiltros"' in pagina
        assert "qtPintaFiltros" in pagina
        assert '"/api/radio/quarentena" +' in pagina


class TestOrdenacao:
    """`?ordenar=tamanho` — liberar disco é começar pelas maiores (29/11)."""

    def test_padrao_continua_por_pasta_e_nome(self, quarentena: Path) -> None:
        d = rq.listar_quarentena()
        assert d["ordenar"] == ""
        assert [f["id"] for f in d["faixas"]] == [
            "revisar/Desconhecido - Você.mp3",
            "revisar/Raul Seixas - Água Viva (Ao Vivo).mp3",
            "revisar/duplicadas/Raul Seixas - Gita.mp3",
            "reprovadas/Desconhecido - Caminho II.mp3",
        ]

    def test_tamanho_poe_as_maiores_primeiro(self, quarentena: Path) -> None:
        d = rq.listar_quarentena(ordenar="tamanho")
        assert d["ok"] is True and d["ordenar"] == "tamanho"
        ids = [f["id"] for f in d["faixas"]]
        assert ids == [
            "revisar/Raul Seixas - Água Viva (Ao Vivo).mp3",   # 2048
            "revisar/Desconhecido - Você.mp3",                  # 1024
            "revisar/duplicadas/Raul Seixas - Gita.mp3",        # 1024 (empate)
            "reprovadas/Desconhecido - Caminho II.mp3",         # 512
        ]
        bytes_ = [f["bytes"] for f in d["faixas"]]
        assert bytes_ == sorted(bytes_, reverse=True)

    def test_ordenacao_vale_sobre_o_filtro(self, quarentena: Path) -> None:
        d = rq.listar_quarentena(motivo="sem_original", ordenar="tamanho")
        # sem acervo.db, "Água Viva" e "Você" são as sem_original (2048/1024)
        assert d["total"] == 4 and d["total_filtrado"] == 2
        assert [f["id"] for f in d["faixas"]] == [
            "revisar/Raul Seixas - Água Viva (Ao Vivo).mp3",
            "revisar/Desconhecido - Você.mp3",
        ]

    def test_ordenar_desconhecido_recusa(self, quarentena: Path) -> None:
        d = rq.listar_quarentena(ordenar="data")
        assert d["ok"] is False and d["error"] == "ordenar_invalido"
        assert d["validos"] == ["tamanho"]     # "" é o padrão, não é escolha

    def test_resposta_traz_as_chaves_para_a_pagina(self, quarentena: Path) -> None:
        d = rq.listar_quarentena(ordenar="tamanho")
        assert d["ordenar"] == "tamanho"
        assert [o["chave"] for o in d["ordens"]] == ["", "tamanho"]
        assert {o["chave"]: o["rotulo"] for o in d["ordens"]}["tamanho"] == \
            "Maior primeiro"


class TestRotasDaOrdenacao:
    def test_rota_ordena_por_tamanho(self, servidor) -> None:
        status, corpo, _h = _request(
            servidor.bound_port, "/api/radio/quarentena?ordenar=tamanho",
            "chave-dono")
        dados = json.loads(corpo)
        assert status == 200 and dados["ordenar"] == "tamanho"
        bytes_ = [f["bytes"] for f in dados["faixas"]]
        assert bytes_ == sorted(bytes_, reverse=True)

    def test_rota_ordenar_invalido_400(self, servidor) -> None:
        status, corpo, _h = _request(
            servidor.bound_port, "/api/radio/quarentena?ordenar=qualquer",
            "chave-dono")
        assert status == 400
        assert json.loads(corpo)["error"] == "ordenar_invalido"

    def test_rota_filtro_e_ordenacao_juntos(self, servidor) -> None:
        status, corpo, _h = _request(
            servidor.bound_port,
            "/api/radio/quarentena?motivo=sem_original&ordenar=tamanho",
            "chave-dono")
        dados = json.loads(corpo)
        assert status == 200 and dados["filtro"] == "sem_original"
        assert dados["ordenar"] == "tamanho" and len(dados["faixas"]) == 2
        assert dados["total"] == 4

    def test_pagina_tem_os_controles_de_ordem(self) -> None:
        pagina = (Path(__file__).resolve().parent.parent
                  / "site_admin" / "radio-curadoria.html").read_text(encoding="utf-8")
        assert 'id="qtOrdens"' in pagina
        assert "qtPintaOrdens" in pagina
        assert 'qtOrdenar = ""' in pagina
        assert '"ordenar=" + encodeURIComponent(qtOrdenar)' in pagina
        assert "Maior primeiro" not in pagina  # o rótulo vem do servidor


# ---------------------------------------------------------------------------
#  Pareamento com o acervo (a "outra" da comparação)
# ---------------------------------------------------------------------------

def _acervo_db(base: Path, musicas: list[tuple[str, str, str]]) -> Path:
    import sqlite3
    conn = sqlite3.connect(str(base / "acervo.db"))
    conn.execute("CREATE TABLE musicas (caminho TEXT PRIMARY KEY, artista TEXT,"
                 " titulo TEXT)")
    conn.executemany("INSERT INTO musicas VALUES (?, ?, ?)", musicas)
    conn.commit()
    conn.close()
    return base / "acervo.db"


class TestParecidos:
    def test_nucleo_ignora_ao_vivo(self, tmp_path: Path) -> None:
        indice = [{"caminho": "acervo/Rock/Raul - Água Viva.mp3",
                   "artista": "Raul Seixas", "titulo": "Água Viva"}]
        achados = rq.parecidos_no_acervo("Raul Seixas", "Água Viva (Ao Vivo)", indice)
        assert achados and achados[0]["razao"] == 1.0

    def test_artista_diferente_nao_casa(self) -> None:
        indice = [{"caminho": "x.mp3", "artista": "Outro", "titulo": "Água Viva"}]
        assert rq.parecidos_no_acervo("Raul Seixas", "Água Viva", indice) == []

    def test_desconhecido_casa_com_qualquer_cantor(self) -> None:
        indice = [{"caminho": "x.mp3", "artista": "Raul Seixas", "titulo": "Gita"}]
        achados = rq.parecidos_no_acervo("Desconhecido", "Gita", indice)
        assert achados and achados[0]["artista"] == "Raul Seixas"

    def test_titulo_parecido_pela_razao(self) -> None:
        indice = [{"caminho": "x.mp3", "artista": "Raul Seixas",
                   "titulo": "As Aventuras de Raul Seixas"}]
        achados = rq.parecidos_no_acervo(
            "Raul Seixas", "As Aventuras de Raul Seixas na Cidade de Thor", indice)
        assert achados and achados[0]["razao"] >= 0.85

    def test_indice_do_banco_e_lista_traz_parece(self, quarentena: Path) -> None:
        _acervo_db(quarentena, [
            ("acervo/Rock/Raul Seixas - Água Viva.mp3", "Raul Seixas", "Água Viva"),
            ("acervo/Rock/Raul Seixas - Gita.mp3", "Raul Seixas", "Gita"),
        ])
        d = rq.listar_quarentena()
        agua = next(f for f in d["faixas"] if "Água Viva" in f["titulo"])
        assert agua["parece"] and agua["parece"][0]["titulo"] == "Água Viva"
        gita = next(f for f in d["faixas"] if f["subpasta"] == "duplicadas")
        assert gita["parece"] and gita["parece"][0]["razao"] == 1.0

    def test_sem_banco_nao_quebra(self, quarentena: Path) -> None:
        d = rq.listar_quarentena()
        assert all(f["parece"] == [] for f in d["faixas"])


# ---------------------------------------------------------------------------
#  Corrigir e apagar (ações do dono)
# ---------------------------------------------------------------------------

class TestRenomear:
    def test_so_o_cantor_mantem_o_titulo(self, quarentena: Path) -> None:
        r = rq.renomear_faixa("revisar/Desconhecido - Você.mp3",
                              artista="Raul Seixas")
        assert r["ok"] and r["renomeado"]
        assert r["novo"] == "revisar/Raul Seixas - Você.mp3"
        assert (quarentena / r["novo"]).is_file()
        assert not (quarentena / "revisar" / "Desconhecido - Você.mp3").exists()

    def test_corrige_titulo_e_cantor(self, quarentena: Path) -> None:
        r = rq.renomear_faixa("revisar/Desconhecido - Você.mp3",
                              artista="Raul Seixas", titulo="Você (Ao Vivo)")
        assert r["novo"] == "revisar/Raul Seixas - Você (Ao Vivo).mp3"

    def test_sanitiza_separador_no_nome(self, quarentena: Path) -> None:
        r = rq.renomear_faixa("revisar/Desconhecido - Você.mp3",
                              artista="AC/DC", titulo="A/B")
        assert r["ok"] and "/" not in r["novo"].split("/")[-1]

    def test_destino_existente_nao_sobrescreve(self, quarentena: Path) -> None:
        r = rq.renomear_faixa("revisar/Desconhecido - Você.mp3",
                              artista="Raul Seixas", titulo="Água Viva (Ao Vivo)")
        assert r == {"ok": False, "motivo": "ja_existe",
                     "destino": "Raul Seixas - Água Viva (Ao Vivo).mp3"}

    def test_nada_a_corrigir(self, quarentena: Path) -> None:
        assert rq.renomear_faixa("revisar/Desconhecido - Você.mp3") == {
            "ok": False, "motivo": "nada_a_corrigir"}

    def test_caminho_invalido(self, quarentena: Path) -> None:
        assert rq.renomear_faixa("revisar/../acervo.db",
                                 artista="X")["motivo"] == "faixa_nao_encontrada"

    def test_tags_em_mp3_real_sao_gravadas(self, quarentena: Path) -> None:
        """MP3 válido de verdade: o TPE1/TIT2 acompanham a correção."""
        try:
            from mutagen.id3 import ID3
        except Exception:               # pragma: no cover
            pytest.skip("mutagen ausente")
        import shutil
        import subprocess
        if shutil.which("ffmpeg") is None:
            pytest.skip("ffmpeg ausente (roda o gerador do mp3)")
        alvo = quarentena / "revisar" / "Desconhecido - Tags.mp3"
        subprocess.run(
            ["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
             "sine=frequency=440:duration=0.3", "-b:a", "64k", "-y", str(alvo)],
            check=True)
        r = rq.renomear_faixa("revisar/Desconhecido - Tags.mp3",
                              artista="Raul Seixas", titulo="Tags")
        assert r["ok"] and r["tags"] is True
        novo = quarentena / r["novo"]
        assert str(ID3(novo)["TPE1"].text[0]) == "Raul Seixas"


class TestApagar:
    def test_apaga_o_arquivo(self, quarentena: Path) -> None:
        r = rq.apagar_faixa("reprovadas/Desconhecido - Caminho II.mp3")
        assert r["ok"] and r["bytes"] == 512
        assert not (quarentena / "reprovadas" / "Desconhecido - Caminho II.mp3").exists()

    def test_travessia_de_caminho_recusa(self, quarentena: Path) -> None:
        assert rq.apagar_faixa("../acervo.db")["ok"] is False

    def test_inexistente(self, quarentena: Path) -> None:
        assert rq.apagar_faixa("revisar/nada.mp3")["motivo"] == "faixa_nao_encontrada"


class TestRotasDeDecisao:
    def _post(self, port: int, rota: str, corpo: dict, api_key: str = "chave-dono"):
        dados = json.dumps(corpo).encode()
        req = urllib.request.Request(f"http://127.0.0.1:{port}{rota}",
                                     data=dados, method="POST")
        req.add_header("Content-Type", "application/json")
        if api_key:
            req.add_header("X-API-Key", api_key)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode() or "{}")
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode() or "{}")

    def test_editar_uma(self, servidor, quarentena: Path) -> None:
        status, d = self._post(servidor.bound_port,
                               "/api/radio/quarentena/editar",
                               {"id": "revisar/Desconhecido - Você.mp3",
                                "artista": "Raul Seixas"})
        assert status == 200 and d["ok"] is True and d["corrigidas"] == 1
        assert (quarentena / "revisar" / "Raul Seixas - Você.mp3").is_file()

    def test_editar_em_lote(self, servidor, quarentena: Path) -> None:
        status, d = self._post(servidor.bound_port,
                               "/api/radio/quarentena/editar",
                               {"ids": ["revisar/Desconhecido - Você.mp3",
                                        "reprovas/nao-existe.mp3",
                                        "reprovadas/Desconhecido - Caminho II.mp3"],
                                "artista": "Raul Seixas"})
        assert status == 200 and d["corrigidas"] == 2 and len(d["falhas"]) == 1

    def test_editar_sem_campos_400(self, servidor) -> None:
        status, d = self._post(servidor.bound_port,
                               "/api/radio/quarentena/editar",
                               {"id": "revisar/Desconhecido - Você.mp3"})
        assert status == 400 and d["error"] == "nada_a_corrigir"

    def test_editar_lote_exige_artista(self, servidor) -> None:
        status, d = self._post(servidor.bound_port,
                               "/api/radio/quarentena/editar",
                               {"ids": ["a.mp3", "b.mp3"], "titulo": "X"})
        assert status == 400 and d["error"] == "artista_obrigatorio_em_lote"

    def test_apagar_exige_confirmacao(self, servidor, quarentena: Path) -> None:
        status, d = self._post(servidor.bound_port,
                               "/api/radio/quarentena/apagar",
                               {"id": "reprovas/Desconhecido - Caminho II.mp3"})
        assert status == 400 and d["error"] == "confirmacao_obrigatoria"
        assert (quarentena / "reprovadas" / "Desconhecido - Caminho II.mp3").is_file()

    def test_apagar_com_confirmacao(self, servidor, quarentena: Path) -> None:
        status, d = self._post(servidor.bound_port,
                               "/api/radio/quarentena/apagar",
                               {"id": "reprovadas/Desconhecido - Caminho II.mp3",
                                "confirmar": True})
        assert status == 200 and d["ok"] is True
        assert not (quarentena / "reprovadas" / "Desconhecido - Caminho II.mp3").exists()

    def test_apagar_travessia_404(self, servidor) -> None:
        status, d = self._post(servidor.bound_port,
                               "/api/radio/quarentena/apagar",
                               {"id": "../acervo.db", "confirmar": True})
        assert status == 404 and d["motivo"] == "faixa_nao_encontrada"

    def test_conta_comum_403(self, servidor) -> None:
        status, _ = self._post(servidor.bound_port,
                               "/api/radio/quarentena/apagar",
                               {"id": "reprovadas/Desconhecido - Caminho II.mp3",
                                "confirmar": True}, api_key="chave-comum")
        assert status == 403


class TestContencaoRara:
    """Contenção de título comum não é parecença (medido 29/11)."""

    def test_titulo_comum_contido_nao_casa(self) -> None:
        indice = [
            {"caminho": "a.mp3", "artista": "Amanda Loyola",
             "titulo": "Acredite em Você"},
            {"caminho": "b.mp3", "artista": "Victor e Leo",
             "titulo": "Boa Sorte pra Você"},
            {"caminho": "c.mp3", "artista": "Rayne", "titulo": "Ele Não Desiste de Você"},
        ]
        # "Você" aparece contido em 3 títulos: comum demais para valer como par
        assert rq.parecidos_no_acervo("Desconhecido", "Você", indice) == []

    def test_titulo_raro_contido_casa(self) -> None:
        indice = [{"caminho": "x.mp3", "artista": "Raul Seixas", "titulo": "Gita"}]
        achados = rq.parecidos_no_acervo("Desconhecido", "I Am (Gita)", indice)
        assert achados and achados[0]["titulo"] == "Gita"


# ---------------------------------------------------------------------------
#  Ouvir o acervo e aprovar para o acervo
# ---------------------------------------------------------------------------

class TestAcervoAudio:
    def test_so_serve_o_que_esta_no_banco(self, quarentena: Path) -> None:
        _acervo_db(quarentena, [("acervo/Rock/Raul Seixas - Gita.mp3",
                                 "Raul Seixas", "Gita")])
        alvo = _mp3(quarentena / "acervo" / "Rock" / "Raul Seixas - Gita.mp3")
        assert rq.caminho_do_acervo("acervo/Rock/Raul Seixas - Gita.mp3") == alvo.resolve()
        assert rq.caminho_do_acervo("acervo/Rock/nao-registrada.mp3") is None

    def test_fora_do_acervo_recusa(self, quarentena: Path) -> None:
        _acervo_db(quarentena, [])
        assert rq.caminho_do_acervo("../acervo.db") is None
        assert rq.caminho_do_acervo("revisar/Desconhecido - Você.mp3") is None

    def test_generos_do_acervo(self, quarentena: Path) -> None:
        (quarentena / "acervo" / "Rock").mkdir(parents=True)
        (quarentena / "acervo" / "MPB").mkdir(parents=True)
        assert rq.generos_do_acervo() == ["MPB", "Rock"]


class TestAprovar:
    def test_move_e_sincroniza(self, quarentena: Path) -> None:
        chamou = []
        r = rq.aprovar_faixa("revisar/Raul Seixas - Água Viva (Ao Vivo).mp3",
                             "Rock", ressincronizar=lambda: chamou.append(True) or True)
        assert r["ok"] and r["caminho"] == \
            "acervo/Rock/Raul Seixas - Água Viva (Ao Vivo).mp3"
        assert r["sync"] is True and chamou == [True]
        assert (quarentena / r["caminho"]).is_file()
        assert not (quarentena / "revisar" / "Raul Seixas - Água Viva (Ao Vivo).mp3").exists()

    def test_genero_padrao_outros(self, quarentena: Path) -> None:
        r = rq.aprovar_faixa("revisar/Raul Seixas - Água Viva (Ao Vivo).mp3",
                             ressincronizar=lambda: True)
        assert r["genero"] == "Outros"

    def test_sem_artista_recusa(self, quarentena: Path) -> None:
        _mp3(quarentena / "revisar" / "Desconhecido - Sem Cantor.mp3")
        r = rq.aprovar_faixa("revisar/Desconhecido - Sem Cantor.mp3",
                             ressincronizar=lambda: True)
        assert r == {"ok": False, "motivo": "artista_obrigatorio"}

    def test_destino_existente_nao_sobrescreve(self, quarentena: Path) -> None:
        _mp3(quarentena / "acervo" / "Rock" / "Raul Seixas - Água Viva (Ao Vivo).mp3")
        r = rq.aprovar_faixa("revisar/Raul Seixas - Água Viva (Ao Vivo).mp3",
                             "Rock", ressincronizar=lambda: True)
        assert r["motivo"] == "ja_existe"
        assert (quarentena / "revisar" / "Raul Seixas - Água Viva (Ao Vivo).mp3").is_file()

    def test_sync_que_falha_nao_desfaz(self, quarentena: Path) -> None:
        def quebrado() -> bool:
            raise RuntimeError("azuracast fora")

        r = rq.aprovar_faixa("revisar/Raul Seixas - Água Viva (Ao Vivo).mp3",
                             "Rock", ressincronizar=quebrado)
        assert r["ok"] is True and r["sync"] is False
        assert (quarentena / r["caminho"]).is_file()

    def test_travessia_recusa(self, quarentena: Path) -> None:
        assert rq.aprovar_faixa("../acervo.db", ressincronizar=lambda: True)[
            "motivo"] == "faixa_nao_encontrada"


class TestRotasAcervo:
    def test_acervo_audio_200_e_range(self, servidor, quarentena: Path) -> None:
        _acervo_db(quarentena, [("acervo/Rock/Raul Seixas - Gita.mp3",
                                 "Raul Seixas", "Gita")])
        _mp3(quarentena / "acervo" / "Rock" / "Raul Seixas - Gita.mp3", 4096)
        status, corpo, headers = _request(
            servidor.bound_port,
            "/api/radio/quarentena/acervo-audio?caminho=acervo/Rock/Raul%20Seixas%20-%20Gita.mp3",
            "chave-dono")
        assert status == 200 and len(corpo) == 4096
        assert headers.get("Content-Type") == "audio/mpeg"

    def test_acervo_audio_fora_do_banco_404(self, servidor) -> None:
        status, _, _ = _request(
            servidor.bound_port,
            "/api/radio/quarentena/acervo-audio?caminho=acervo/Rock/x.mp3",
            "chave-dono")
        assert status == 404

    def test_aprovar_rota(self, servidor, quarentena: Path, monkeypatch) -> None:
        from integrations import radio_cantores

        monkeypatch.setattr(radio_cantores, "_ressincronizar", lambda: True)
        dados = json.dumps({"id": "revisar/Raul Seixas - Água Viva (Ao Vivo).mp3",
                            "genero": "Rock"}).encode()
        req = urllib.request.Request(
            f"http://127.0.0.1:{servidor.bound_port}/api/radio/quarentena/aprovar",
            data=dados, method="POST")
        req.add_header("Content-Type", "application/json")
        req.add_header("X-API-Key", "chave-dono")
        with urllib.request.urlopen(req, timeout=10) as resp:
            d = json.loads(resp.read())
        assert resp.status == 200 and d["ok"] and d["sync"] is True
        assert (quarentena / d["caminho"]).is_file()

    def test_aprovar_sem_artista_400(self, servidor, quarentena: Path) -> None:
        _mp3(quarentena / "revisar" / "Desconhecido - Sem Cantor.mp3")
        dados = json.dumps({"id": "revisar/Desconhecido - Sem Cantor.mp3"}).encode()
        req = urllib.request.Request(
            f"http://127.0.0.1:{servidor.bound_port}/api/radio/quarentena/aprovar",
            data=dados, method="POST")
        req.add_header("Content-Type", "application/json")
        req.add_header("X-API-Key", "chave-dono")
        try:
            urllib.request.urlopen(req, timeout=10)
            assert False, "deveria dar 400"
        except urllib.error.HTTPError as exc:
            assert exc.code == 400


def _post(port: int, path: str, corpo: dict, api_key: str = "chave-dono"):
    """POST JSON cru; devolve (status, dicionário) — 4xx não levanta."""
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}",
        data=json.dumps(corpo).encode(), method="POST")
    req.add_header("Content-Type", "application/json")
    if api_key:
        req.add_header("X-API-Key", api_key)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read() or b"{}")


class TestAprovarLote:
    """Aprovação em lote (ordem do dono, 29/11): um sync, recusa por faixa."""

    def test_aprova_varias_com_um_unico_sync(self, quarentena: Path) -> None:
        chamadas: list[int] = []
        r = rq.aprovar_faixas(
            ["revisar/Raul Seixas - Água Viva (Ao Vivo).mp3",
             "revisar/duplicadas/Raul Seixas - Gita.mp3"],
            "Rock", ressincronizar=lambda: chamadas.append(1) or True)
        assert r["ok"] is True and r["movidas"] == 2 and r["total"] == 2
        assert len(chamadas) == 1 and r["sync"] is True
        assert (quarentena / "acervo" / "Rock" /
                "Raul Seixas - Água Viva (Ao Vivo).mp3").is_file()
        assert (quarentena / "acervo" / "Rock" /
                "Raul Seixas - Gita.mp3").is_file()

    def test_recusa_de_uma_nao_derruba_as_outras(self, quarentena: Path) -> None:
        r = rq.aprovar_faixas(
            ["revisar/Desconhecido - Você.mp3",
             "revisar/Raul Seixas - Água Viva (Ao Vivo).mp3"],
            "Rock", ressincronizar=lambda: True)
        assert r["movidas"] == 1 and len(r["recusadas"]) == 1
        assert r["recusadas"][0]["motivo"] == "artista_obrigatorio"
        assert r["recusadas"][0]["id"] == "revisar/Desconhecido - Você.mp3"
        # a recusada continua na quarentena, intacta
        assert (quarentena / "revisar" / "Desconhecido - Você.mp3").is_file()

    def test_id_repetido_conta_uma_vez(self, quarentena: Path) -> None:
        alvo = "revisar/Raul Seixas - Água Viva (Ao Vivo).mp3"
        r = rq.aprovar_faixas([alvo, alvo, f" {alvo} "], "Rock",
                              ressincronizar=lambda: True)
        assert r["total"] == 1 and r["movidas"] == 1

    def test_nada_selecionado(self, quarentena: Path) -> None:
        assert rq.aprovar_faixas([], "Rock")["motivo"] == "nada_selecionado"
        assert rq.aprovar_faixas(None, "Rock")["motivo"] == "nada_selecionado"

    def test_lote_acima_do_teto_recusa(self, quarentena: Path) -> None:
        ids = [f"revisar/x{i}.mp3" for i in range(rq.LIMITE_LOTE + 1)]
        r = rq.aprovar_faixas(ids, "Rock")
        assert r["ok"] is False and r["motivo"] == "lote_grande_demais"
        assert r["limite"] == rq.LIMITE_LOTE

    def test_destino_existente_recusa_uma_e_move_a_outra(
        self, quarentena: Path
    ) -> None:
        _mp3(quarentena / "acervo" / "Rock" / "Raul Seixas - Gita.mp3", 999)
        original = (quarentena / "acervo" / "Rock" /
                    "Raul Seixas - Gita.mp3").read_bytes()
        r = rq.aprovar_faixas(
            ["revisar/duplicadas/Raul Seixas - Gita.mp3",
             "revisar/Raul Seixas - Água Viva (Ao Vivo).mp3"],
            "Rock", ressincronizar=lambda: True)
        assert r["movidas"] == 1
        assert r["recusadas"][0]["motivo"] == "ja_existe"
        assert (quarentena / "acervo" / "Rock" /
                "Raul Seixas - Gita.mp3").read_bytes() == original
        assert (quarentena / "revisar" / "duplicadas" /
                "Raul Seixas - Gita.mp3").is_file()

    def test_sem_aprovadas_nao_roda_sync(self, quarentena: Path) -> None:
        chamadas: list[int] = []
        r = rq.aprovar_faixas(
            ["revisar/Desconhecido - Você.mp3"], "Rock",
            ressincronizar=lambda: chamadas.append(1) or True)
        assert r["ok"] is True and r["movidas"] == 0 and r["sync"] is False
        assert chamadas == []

    def test_rota_lote_200(self, servidor, quarentena: Path, monkeypatch) -> None:
        from integrations import radio_cantores

        monkeypatch.setattr(radio_cantores, "_ressincronizar", lambda: True)
        status, d = _post(servidor.bound_port,
                          "/api/radio/quarentena/aprovar-lote",
                          {"ids": ["revisar/Raul Seixas - Água Viva (Ao Vivo).mp3",
                                    "revisar/duplicadas/Raul Seixas - Gita.mp3"],
                           "genero": "Rock"})
        assert status == 200 and d["ok"] and d["movidas"] == 2
        assert d["sync"] is True
        assert (quarentena / d["aprovadas"][0]["caminho"]).is_file()

    def test_rota_lote_vazio_400(self, servidor) -> None:
        status, d = _post(servidor.bound_port,
                          "/api/radio/quarentena/aprovar-lote", {"ids": []})
        assert status == 400 and d["motivo"] == "nada_selecionado"

    def test_rota_lote_tudo_recusado_400(self, servidor, quarentena: Path) -> None:
        status, d = _post(servidor.bound_port,
                          "/api/radio/quarentena/aprovar-lote",
                          {"ids": ["revisar/Desconhecido - Você.mp3"]})
        assert status == 400 and d["movidas"] == 0
        assert d["ok"] is False and d["motivo"] == "nenhuma_aprovada"
        assert d["recusadas"][0]["motivo"] == "artista_obrigatorio"

    def test_rota_lote_conta_comum_403(self, servidor) -> None:
        status, _d = _post(servidor.bound_port,
                           "/api/radio/quarentena/aprovar-lote",
                           {"ids": ["revisar/x.mp3"]}, api_key="chave-comum")
        assert status == 403

    def test_pagina_tem_o_botao_do_lote(self) -> None:
        pagina = (Path(__file__).resolve().parent.parent
                  / "site_admin" / "radio-curadoria.html").read_text(encoding="utf-8")
        assert "/api/radio/quarentena/aprovar-lote" in pagina
        assert "qtAprovarLote" in pagina
        assert "Aprovar as \"" in pagina

    def test_pagina_lista_as_recusadas_do_lote(self) -> None:
        """O confirm() só mostrava a contagem; a tela lista o que ficou."""
        pagina = (Path(__file__).resolve().parent.parent
                  / "site_admin" / "radio-curadoria.html").read_text(encoding="utf-8")
        assert 'id="qtLoteRecusadas"' in pagina
        assert "qtPintaRecusadas(d.recusadas)" in pagina
        assert "qtIrParaFaixa" in pagina
        assert "linha.dataset.id = f.id" in pagina
        assert "artista_obrigatorio: \"sem artista\"" in pagina


# ---------------------------------------------------------------------------
#  Vinheta (fora do acervo, na playlist da estação)
# ---------------------------------------------------------------------------

class TestVinheta:
    def test_move_para_vinhetas_e_publica(self, quarentena: Path) -> None:
        visto = {}

        def publicar(caminho: Path) -> dict:
            visto["caminho"] = caminho
            return {"publicado": True, "playlist": True}

        r = rq.enviar_para_vinhetas("reprovadas/Desconhecido - Caminho II.mp3",
                                    publicar=publicar)
        assert r["ok"] and r["vinheta"] == "vinhetas/Desconhecido - Caminho II.mp3"
        assert r["publicado"] is True and r["playlist"] is True
        assert visto["caminho"].name == "Desconhecido - Caminho II.mp3"
        assert (quarentena / r["vinheta"]).is_file()
        assert not (quarentena / "reprovadas" / "Desconhecido - Caminho II.mp3").exists()

    def test_nao_entra_no_acervo(self, quarentena: Path) -> None:
        rq.enviar_para_vinhetas("reprovadas/Desconhecido - Caminho II.mp3",
                                publicar=lambda _p: {"publicado": False})
        assert not (quarentena / "acervo").exists()
        assert (quarentena / "vinhetas").is_dir()

    def test_estacao_fora_ainda_move(self, quarentena: Path) -> None:
        r = rq.enviar_para_vinhetas(
            "reprovadas/Desconhecido - Caminho II.mp3",
            publicar=lambda _p: {"publicado": False, "motivo": "docker_indisponivel"})
        assert r["ok"] is True and r["publicado"] is False
        assert (quarentena / r["vinheta"]).is_file()

    def test_ja_existe(self, quarentena: Path) -> None:
        _mp3(quarentena / "vinhetas" / "Desconhecido - Caminho II.mp3")
        r = rq.enviar_para_vinhetas("reprovadas/Desconhecido - Caminho II.mp3",
                                    publicar=lambda _p: {"publicado": True})
        assert r["motivo"] == "ja_existe"

    def test_travessia_recusa(self, quarentena: Path) -> None:
        assert rq.enviar_para_vinhetas("../acervo.db")["motivo"] == "faixa_nao_encontrada"

    def test_rota(self, servidor, monkeypatch) -> None:
        from integrations import radio_quarentena

        chamado = {}

        def falso(identificador: str) -> dict:
            chamado["id"] = identificador
            return {"ok": True, "vinheta": "vinhetas/x.mp3",
                    "publicado": True, "playlist": True}

        monkeypatch.setattr(radio_quarentena, "enviar_para_vinhetas", falso)
        dados = json.dumps({"id": "reprovadas/Desconhecido - Caminho II.mp3"}).encode()
        req = urllib.request.Request(
            f"http://127.0.0.1:{servidor.bound_port}/api/radio/quarentena/vinheta",
            data=dados, method="POST")
        req.add_header("Content-Type", "application/json")
        req.add_header("X-API-Key", "chave-dono")
        with urllib.request.urlopen(req, timeout=10) as resp:
            d = json.loads(resp.read())
        assert resp.status == 200 and d["ok"] is True and d["playlist"] is True
        assert chamado["id"].endswith("Caminho II.mp3")



class TestTconNaAprovacao:
    """Decisão do dono (29/11): a aprovação grava o gênero no TCON.

    Sem a tag, o `atualizar_acervo.py` reclassifica pelo TCON ausente e move a
    faixa para "Outros" no ciclo seguinte — a escolha do dono seria desfeita.
    Medido no acervo real: 27 das 30 faixas da quarentena não tinham TCON.
    """

    def test_arquivo_sem_cabecalho_nao_mente(self, tmp_path: Path) -> None:
        # bytes que não são MP3: a tag não é gravada e o retorno diz False
        alvo = tmp_path / "quebrado.mp3"
        alvo.write_bytes(b"\xff\xfb" + b"\x00" * 100)
        assert rq._gravar_tcon(alvo, "Rock") is False

    def test_aprovacao_repasse_o_genero_para_a_tag(
        self, quarentena: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        chamadas: list[tuple[str, str]] = []
        monkeypatch.setattr(
            rq, "_gravar_tcon",
            lambda caminho, genero: chamadas.append(
                (Path(caminho).name, genero)) or True)
        r = rq.aprovar_faixa(
            "revisar/Raul Seixas - Água Viva (Ao Vivo).mp3", "MPB",
            ressincronizar=lambda: True)
        assert r["ok"] is True and r["genero"] == "MPB" and r["tcon"] is True
        assert chamadas == [("Raul Seixas - Água Viva (Ao Vivo).mp3", "MPB")]

    def test_lote_grava_o_genero_em_cada_faixa(
        self, quarentena: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        chamadas: list[tuple[str, str]] = []
        monkeypatch.setattr(
            rq, "_gravar_tcon",
            lambda caminho, genero: chamadas.append(
                (Path(caminho).name, genero)) or True)
        r = rq.aprovar_faixas(
            ["revisar/Raul Seixas - Água Viva (Ao Vivo).mp3",
             "revisar/duplicadas/Raul Seixas - Gita.mp3"], "Gospel",
            ressincronizar=lambda: True)
        assert r["movidas"] == 2
        assert all(a["tcon"] is True for a in r["aprovadas"])
        assert chamadas == [
            ("Raul Seixas - Água Viva (Ao Vivo).mp3", "Gospel"),
            ("Raul Seixas - Gita.mp3", "Gospel"),
        ]

    def test_falha_da_tag_nao_desfaz_a_movimentacao(
        self, quarentena: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(rq, "_gravar_tcon", lambda caminho, genero: False)
        r = rq.aprovar_faixa(
            "revisar/Raul Seixas - Água Viva (Ao Vivo).mp3", "Rock",
            ressincronizar=lambda: True)
        assert r["ok"] is True and r["tcon"] is False
        assert (quarentena / r["caminho"]).is_file()


@pytest.mark.skipif(
    importlib.util.find_spec("mutagen") is None,
    reason="mutagen só no .venv (o gate roda no python3 do sistema)")
class TestTconReal:
    """Escrita de verdade na tag — provada onde o mutagen existe."""

    @staticmethod
    def _mp3_valido(caminho: Path) -> Path:
        """Um frame MPEG válido — o `_mp3()` falso não passa no `MP3()`."""
        caminho.parent.mkdir(parents=True, exist_ok=True)
        frame = bytes([0xFF, 0xFB, 0x90, 0x64]) + b"\x00" * 413
        caminho.write_bytes(frame * 3)
        return caminho

    @staticmethod
    def _tcon_lido(caminho: Path) -> str:
        from mutagen.id3 import ID3

        return str(ID3(caminho).get("TCON", [""])[0])

    def test_grava_e_le_o_tcon(self, tmp_path: Path) -> None:
        alvo = self._mp3_valido(tmp_path / "prova.mp3")
        assert rq._gravar_tcon(alvo, "MPB") is True
        assert self._tcon_lido(alvo) == "MPB"

    def test_aprovacao_individual_grava_o_genero_escolhido(
        self, quarentena: Path
    ) -> None:
        nome = "revisar/Raul Seixas - Agua Viva.mp3"
        self._mp3_valido(quarentena / nome)
        r = rq.aprovar_faixa(nome, "MPB", ressincronizar=lambda: True)
        assert r["ok"] is True and r["genero"] == "MPB" and r["tcon"] is True
        assert self._tcon_lido(quarentena / r["caminho"]) == "MPB"

    def test_lote_grava_o_genero_em_cada_faixa(self, quarentena: Path) -> None:
        self._mp3_valido(quarentena / "revisar/Raul Seixas - Agua Viva.mp3")
        self._mp3_valido(quarentena / "revisar/Raul Seixas - Gita.mp3")
        r = rq.aprovar_faixas(
            ["revisar/Raul Seixas - Agua Viva.mp3",
             "revisar/Raul Seixas - Gita.mp3"], "Gospel",
            ressincronizar=lambda: True)
        assert r["movidas"] == 2
        assert all(a["tcon"] is True for a in r["aprovadas"])
        for aprovada in r["aprovadas"]:
            assert self._tcon_lido(quarentena / aprovada["caminho"]) == "Gospel"
