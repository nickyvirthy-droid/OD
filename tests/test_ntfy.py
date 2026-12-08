"""Testes do canal local ntfy (08/12/2026).

Cobrem o primitivo `publicar` contra um servidor HTTP real de teste (sem mock
de urllib), o sink devolvido por `montar_ntfy` e a ligação no notifier.
"""
from __future__ import annotations

import asyncio
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest


class _Captura(BaseHTTPRequestHandler):
    """Servidor ntfy falso: guarda a última requisição e responde 200/500."""

    registros: list[dict] = []
    status = 200

    def do_POST(self) -> None:  # noqa: N802 — nome exigido pelo http.server
        tamanho = int(self.headers.get("Content-Length", "0"))
        corpo = self.rfile.read(tamanho).decode("utf-8")
        type(self).registros.append(
            {"path": self.path, "headers": dict(self.headers), "body": corpo}
        )
        self.send_response(type(self).status)
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *args) -> None:  # silencia o stderr do http.server
        pass


@pytest.fixture()
def servidor():
    _Captura.registros = []
    _Captura.status = 200
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Captura)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    porta = httpd.server_address[1]
    yield f"http://127.0.0.1:{porta}", _Captura
    httpd.shutdown()
    httpd.server_close()
    thread.join(timeout=5)


class TestPublicar:
    def test_publica_texto_no_topico(self, servidor) -> None:
        from integrations.ntfy import publicar

        url, captura = servidor
        assert publicar(url, "od", "Alerta de teste") is True
        assert len(captura.registros) == 1
        registro = captura.registros[0]
        assert registro["path"] == "/od"
        assert registro["body"] == "Alerta de teste"
        assert registro["headers"]["Title"] == "OmegaDrakon"
        assert registro["headers"]["Tags"] == "robot"

    def test_token_vira_bearer(self, servidor) -> None:
        from integrations.ntfy import publicar

        url, captura = servidor
        assert publicar(url, "od", "x", token="segredo") is True
        assert captura.registros[0]["headers"]["Authorization"] == "Bearer segredo"

    def test_topico_com_espaco_e_escapado(self, servidor) -> None:
        from integrations.ntfy import publicar

        url, captura = servidor
        assert publicar(url, "casa do alex", "x") is True
        assert captura.registros[0]["path"] == "/casa%20do%20alex"

    def test_trunca_no_limite(self, servidor) -> None:
        from integrations.ntfy import MENSAGEM_MAX, publicar

        url, captura = servidor
        assert publicar(url, "od", "a" * (MENSAGEM_MAX + 500)) is True
        assert len(captura.registros[0]["body"]) == MENSAGEM_MAX

    def test_status_500_devolve_false(self, servidor) -> None:
        from integrations.ntfy import publicar

        url, captura = servidor
        captura.status = 500
        assert publicar(url, "od", "x") is False
        assert len(captura.registros) == 1

    def test_recusa_de_autenticacao_devolve_false(self, servidor) -> None:
        """Com `auth-default-access: deny-all` o ntfy responde 403 — sem token

        o aviso se perde em silêncio (best-effort), não vira exceção no loop.
        """
        from integrations.ntfy import publicar

        url, captura = servidor
        captura.status = 403
        assert publicar(url, "od", "x") is False
        assert "Authorization" not in captura.registros[0]["headers"]

    def test_servidor_fora_devolve_false_sem_levantar(self) -> None:
        from integrations.ntfy import publicar

        # porta fechada de propósito: recusa imediata, sem exceção
        assert publicar("http://127.0.0.1:1", "od", "x", timeout=2.0) is False

    def test_sem_url_ou_topico_nao_chama_rede(self, servidor) -> None:
        from integrations.ntfy import publicar

        url, captura = servidor
        assert publicar("", "od", "x") is False
        assert publicar(url, "", "x") is False
        assert captura.registros == []


class TestMontarNtfy:
    def test_sem_url_devolve_none(self) -> None:
        from integrations.ntfy import montar_ntfy

        assert montar_ntfy(lambda nome, padrao="": padrao) is None

    def test_com_url_devolve_sink_e_publica(self, servidor) -> None:
        from integrations.ntfy import montar_ntfy

        url, captura = servidor
        valores = {"OD_NTFY_URL": url, "OD_NTFY_TOPIC": "od"}
        sink = montar_ntfy(lambda nome, padrao="": valores.get(nome, padrao))
        assert sink is not None
        asyncio.run(sink("alerta do notifier"))
        assert captura.registros[0]["path"] == "/od"
        assert captura.registros[0]["body"] == "alerta do notifier"

    def test_topico_padrao_quando_vazio(self, servidor) -> None:
        from integrations.ntfy import montar_ntfy

        url, captura = servidor
        valores = {"OD_NTFY_URL": url, "OD_NTFY_TOPIC": ""}
        sink = montar_ntfy(lambda nome, padrao="": valores.get(nome, padrao))
        asyncio.run(sink("x"))
        assert captura.registros[0]["path"] == "/od"


class TestLigacaoNoNotifier:
    """`build_notifier` passa a incluir o ntfy quando há `OD_NTFY_URL`."""

    @pytest.fixture(autouse=True)
    def _isolado(self, tmp_path, monkeypatch) -> None:
        from runtime import launcher as launcher_module

        monkeypatch.setattr(launcher_module, "DATA_DIR", tmp_path)
        monkeypatch.delenv("INVOCATION_ID", raising=False)
        cache = dict(launcher_module._ENV_CACHE or {})
        for chave in ("OD_NOTIFIER_ENABLED", "OD_NOTIFIER_HEALTH",
                      "OD_NOTIFIER_NRESTARTS", "OD_NTFY_URL", "OD_NTFY_TOPIC",
                      "OD_NTFY_TOKEN"):
            cache.pop(chave, None)
        monkeypatch.setattr(launcher_module, "_ENV_CACHE", cache)
        yield

    def test_sem_ntfy_nao_cria_sink(self) -> None:
        from runtime.launcher import build_notifier

        notifier = build_notifier(None)
        assert notifier is not None
        assert notifier._sinks == []

    def test_com_ntfy_adiciona_sink(self, monkeypatch) -> None:
        from runtime import launcher as launcher_module
        from runtime.launcher import build_notifier

        cache = dict(launcher_module._ENV_CACHE or {})
        cache["OD_NTFY_URL"] = "http://127.0.0.1:2586"
        cache["OD_NTFY_TOPIC"] = "od"
        monkeypatch.setattr(launcher_module, "_ENV_CACHE", cache)

        notifier = build_notifier(None)
        assert notifier is not None
        assert len(notifier._sinks) == 1
        assert asyncio.iscoroutinefunction(notifier._sinks[0])

    def test_sink_de_telegram_continua_junto(self, monkeypatch) -> None:
        from runtime import launcher as launcher_module
        from runtime.launcher import build_notifier

        cache = dict(launcher_module._ENV_CACHE or {})
        cache["OD_NTFY_URL"] = "http://127.0.0.1:2586"
        monkeypatch.setattr(launcher_module, "_ENV_CACHE", cache)

        telegram = lambda texto: None  # noqa: E731 — sink síncrono de mentira
        notifier = build_notifier(None, sink=telegram)
        assert notifier is not None
        assert notifier._sinks[0] is telegram
        assert len(notifier._sinks) == 2
