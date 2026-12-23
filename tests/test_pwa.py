"""
OMEGA DRAKON * TESTS
Modulo: tests/test_pwa.py
Descricao: Guardas do PWA da pendencia nº 1 (PWA offline) — 101a parte,
           CHANGELOG 1.49.31. O PWA nasceu do registro do dono ("ok pwa,
           habilitar via tailscale mkcert"): manifest, icones, service
           worker e o registro no od-nav.js. As guardas travam as pecas
           que o navegador exige para instalar/offline (manifest valido,
           icones nas dimensoes certas, SW com escopo e politica de cache,
           registro so em contexto seguro) — sem elas o PWA "some" em silencio.
Interface Viva: Nicky Virthy
Arquiteto: Alex Projeti
"""

from __future__ import annotations

import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
SITE = RAIZ / "site"


class TestManifest:
    """site/manifest.json — o navegador exige essas chaves para instalar."""

    def test_manifest_existe_e_e_json_valido(self) -> None:
        dados = json.loads((SITE / "manifest.json").read_text(encoding="utf-8"))
        assert isinstance(dados, dict)

    def test_manifest_tem_as_chaves_obrigatorias(self) -> None:
        dados = json.loads((SITE / "manifest.json").read_text(encoding="utf-8"))
        for chave in ("name", "short_name", "start_url", "scope", "display", "icons"):
            assert chave in dados, f"manifest sem '{chave}'"
        assert dados["display"] in ("standalone", "minimal-ui")
        assert dados["start_url"].startswith("/site/")
        assert dados["scope"].startswith("/site/")

    def test_manifest_tem_iconos_192_e_512_reais(self) -> None:
        """Os dois tamanhos exigidos pelo Android, como PNG de verdade."""
        from PIL import Image

        dados = json.loads((SITE / "manifest.json").read_text(encoding="utf-8"))
        por_tamanho = {i["sizes"]: i for i in dados["icons"]}
        for esperado in ("192x192", "512x512"):
            assert esperado in por_tamanho, f"manifest sem icone {esperado}"
            caminho = RAIZ / por_tamanho[esperado]["src"].lstrip("/")
            assert caminho.is_file(), f"icone {esperado} nao encontrado"
            with Image.open(caminho) as img:
                largura, altura = img.size
            assert (largura, altura) == tuple(
                int(x) for x in esperado.split("x")
            ), f"{caminho.name} e {largura}x{altura}, esperado {esperado}"


class TestServiceWorker:
    """site/sw.js — escopo, politica de cache e higiene de requisicao."""

    def test_sw_define_cache_e_escopo(self) -> None:
        sw = (SITE / "sw.js").read_text(encoding="utf-8")
        assert 'const CACHE = "od-pwa-v1"' in sw, "cache do SW renomeado sem bump"
        assert "/site/od.css" in sw, "shell do cache incompleto"
        assert "addEventListener(\"install\"" in sw.replace("'", '"') or (
            "addEventListener('install'" in sw
        )

    def test_sw_só_cacheia_get_mesma_origem(self) -> None:
        """Dado privado (POST da API, /auth) nunca pode entrar no cache."""
        sw = (SITE / "sw.js").read_text(encoding="utf-8")
        assert 'requisicao.method !== "GET"' in sw or (
            "request.method !== 'GET'" in sw
        ), "SW sem trava de method GET"
        assert "self.location.origin" in sw, "SW sem trava de mesma origem"
        assert "navigate" in sw, "SW sem caminho de navegacao (fallback offline)"


class TestRegistroNoNav:
    """site/od-nav.js — registra o SW so onde o navegador permite."""

    def test_registro_com_trava_de_contexto_seguro(self) -> None:
        nav = (SITE / "od-nav.js").read_text(encoding="utf-8")
        assert 'register("/site/sw.js"' in nav or "register('/site/sw.js'" in nav
        assert "isSecureContext" in nav, (
            "sem isSecureContext o registro falha em silencio em http://"
        )
        # typeof protege o teste que roda este arquivo num VM do Node sem
        # navigator (defeito achado pela suie na 101a e corrigido na hora)
        assert 'typeof navigator !== "undefined"' in nav

    def test_index_vincula_manifest_e_theme_color(self) -> None:
        index = (SITE / "index.html").read_text(encoding="utf-8")
        assert 'rel="manifest" href="/site/manifest.json"' in index
        assert 'name="theme-color"' in index
