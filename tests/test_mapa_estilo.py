"""
OMEGA DRAKON • PYTEST
Mapa nativo no app (item 7, 31/12/2026): GET /api/mapa/estilo.

O app usa o MapaLibre nativo (maplibre_gl) e recebe o style JSON do servidor.
O contrato provado aqui:
- rota registrada, pública e isenta do auth_all (o MapLibre Native busca o
  estilo/tiles sem header customizado);
- com site/maps/brasil.pmtiles o estilo é o MESMO visual do protomaps.html,
  com URLs absolutas do host da requisição e a fonte `pmtiles://`;
- sem o arquivo, cai no raster OSM (modo online);
- o Host do header vira base; Host fora do formato cai em config.public_url.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from integrations.api import server
from integrations.api.server import (
    APIConfig,
    _mapa_estilo_offline,
    _mapa_estilo_online,
)
from tests.test_api import _json_response, _request, make_orch


@pytest.fixture()
def serve():
    """Sobe APIServers sob demanda e derruba todos no fim do teste."""
    servers = []

    def _start(orch=None, *, config=None, vector=None):
        cfg = config or APIConfig(port=0, rate_limit_max=0)
        srv = server.APIServer(orch, config=cfg, vector=vector)
        srv.serve_background()
        servers.append(srv)
        return srv

    yield _start
    for srv in servers:
        try:
            srv.stop()
        except Exception:  # pragma: no cover — teardown defensivo
            pass


def _servidor(serve, tmp_path: Path, monkeypatch, *, com_pmtiles: bool):
    """Site temporário (com/sem maps/brasil.pmtiles) + servidor real."""
    from integrations.api import server as srv_mod

    site_dir = tmp_path / "site"
    (site_dir / "maps").mkdir(parents=True)
    if com_pmtiles:
        (site_dir / "maps" / "brasil.pmtiles").write_bytes(b"PMTiles\x03")
    monkeypatch.setattr(srv_mod, "DEFAULT_SITE_DIR", site_dir)
    cfg = APIConfig(port=0, rate_limit_max=0, site_dir=str(site_dir))
    return serve(make_orch(tmp_path), config=cfg)


class TestMapaEstiloRota:
    def test_rota_publica_registrada_e_isenta(self) -> None:
        rotas = [r for r in server.ROUTES if r.path == "/api/mapa/estilo"]
        assert len(rotas) == 1
        rota = rotas[0]
        assert rota.method == "GET" and rota.auth is False
        assert rota.path in server.AUTH_EXEMPT_PATHS
        assert hasattr(server.APIHandler, rota.handler)

    def test_estilo_offline_usa_pmtiles_e_glifos_locais_absolutos(self) -> None:
        estilo = _mapa_estilo_offline("https://od.exemplo:8000")
        assert estilo["version"] == 8
        fonte = estilo["sources"]["protomaps"]
        assert fonte["type"] == "vector"
        assert fonte["url"] == (
            "pmtiles://https://od.exemplo:8000/site/maps/brasil.pmtiles"
        )
        assert estilo["glyphs"] == (
            "https://od.exemplo:8000/site/vendor/fonts/"
            "{fontstack}/{range}.pbf"
        )
        # Mesmas camadas/source-layers plurais do site (protomaps v4).
        camadas = {c["source-layer"] for c in estilo["layers"]
                   if "source-layer" in c}
        assert camadas == {"water", "landuse", "roads", "pois", "places"}
        ids = [c["id"] for c in estilo["layers"]]
        assert ids == ["background", "water", "landuse", "road", "road-label",
                       "poi", "place-label"]
        assert estilo["layers"][0]["paint"]["background-color"] == "#0A0A0A"

    def test_estilo_online_e_raster_osm(self) -> None:
        estilo = _mapa_estilo_online()
        assert estilo["sources"]["osm"]["type"] == "raster"
        assert estilo["sources"]["osm"]["tiles"] == [
            "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
        ]


class TestMapaEstiloHTTP:
    def test_offline_devolve_estilo_com_base_do_host(
            self, serve, tmp_path: Path, monkeypatch) -> None:
        srv = _servidor(serve, tmp_path, monkeypatch, com_pmtiles=True)
        status, body, _ = _request(
            srv.bound_port, "GET", "/api/mapa/estilo",
            headers={"X-Forwarded-Proto": "https"},
        )
        data = _json_response((status, body, {}))
        assert status == 200
        assert data["ok"] is True
        assert data["modo"] == "offline" and data["fonte"] == "pmtiles"
        base = f"https://127.0.0.1:{srv.bound_port}"
        estilo = data["estilo"]
        assert estilo["sources"]["protomaps"]["url"] == (
            f"pmtiles://{base}/site/maps/brasil.pmtiles"
        )
        assert estilo["glyphs"].startswith(f"{base}/site/vendor/fonts/")

    def test_sem_pmtiles_cai_no_osm(self, serve, tmp_path: Path,
                                    monkeypatch) -> None:
        srv = _servidor(serve, tmp_path, monkeypatch, com_pmtiles=False)
        status, body, _ = _request(srv.bound_port, "GET", "/api/mapa/estilo")
        data = _json_response((status, body, {}))
        assert status == 200
        assert data["modo"] == "online" and data["fonte"] == "osm"
        assert data["estilo"]["sources"]["osm"]["type"] == "raster"

    def test_host_invalido_usa_public_url(
            self, serve, tmp_path: Path, monkeypatch) -> None:
        from integrations.api import server as srv_mod

        site_dir = tmp_path / "site"
        (site_dir / "maps").mkdir(parents=True)
        (site_dir / "maps" / "brasil.pmtiles").write_bytes(b"PMTiles\x03")
        monkeypatch.setattr(srv_mod, "DEFAULT_SITE_DIR", site_dir)
        cfg = APIConfig(port=0, rate_limit_max=0, site_dir=str(site_dir),
                        public_url="https://nicky.exemplo")
        srv = serve(make_orch(tmp_path), config=cfg)
        status, body, _ = _request(
            srv.bound_port, "GET", "/api/mapa/estilo",
            headers={"Host": "host invalido com espaco"},
        )
        data = _json_response((status, body, {}))
        assert status == 200
        assert data["estilo"]["sources"]["protomaps"]["url"] == (
            "pmtiles://https://nicky.exemplo/site/maps/brasil.pmtiles"
        )

    def test_auth_all_nao_bloqueia_o_estilo(self, serve, tmp_path: Path,
                                            monkeypatch) -> None:
        from integrations.api import server as srv_mod

        site_dir = tmp_path / "site"
        (site_dir / "maps").mkdir(parents=True)
        monkeypatch.setattr(srv_mod, "DEFAULT_SITE_DIR", site_dir)
        cfg = APIConfig(port=0, rate_limit_max=0, site_dir=str(site_dir),
                        api_key="chave-secreta", auth_all=True)
        srv = serve(make_orch(tmp_path), config=cfg)
        status, body, _ = _request(srv.bound_port, "GET", "/api/mapa/estilo")
        assert status == 200
        assert _json_response((status, body, {}))["ok"] is True
