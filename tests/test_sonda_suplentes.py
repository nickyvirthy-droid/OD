"""
OMEGA DRAKON • PYTEST
Módulo: tests/test_sonda_suplentes.py
Descrição: prova periódica dos suplentes (ordem do dono, 28/11) — o laudo do
           `tools/monitor/sonda_suplentes.py`, o alerta só na transição e o
           código de saída alto quando um suplente não prova que funciona.

Nenhuma rede real: o transporte é injetado (`get`/`post`), então os casos
cobrem porta fechada, HTTP de erro, catálogo sem ZIM e geração vazia.
Interface Viva: Nicky Virthy
Arquiteto: Alex Projeti
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tools.monitor import sonda_suplentes as sonda


# ---------------------------------------------------------------------------
#  Apoio
# ---------------------------------------------------------------------------

def _get_falso(mapa: dict[str, tuple[int, str]]):
    """`get(host, porta, caminho)` que responde pelo caminho pedido."""
    def get(host: str, porta: int, caminho: str, timeout_s: float = 6):
        if caminho not in mapa:
            raise OSError("porta fechada")
        return mapa[caminho]
    return get


def _modelos(*nomes: str) -> str:
    return json.dumps({"models": [{"name": n} for n in nomes]})


def _catalogo(zims: int) -> str:
    return "<feed>" + "<entry>zim</entry>" * zims + "</feed>"


# ---------------------------------------------------------------------------
#  llama
# ---------------------------------------------------------------------------

class TestSondaLlama:
    def test_modelo_carregado_prova(self) -> None:
        r = sonda.sondar_llama(get=_get_falso({
            "/v1/models": (200, _modelos("qwen2.5-coder-3b.gguf"))}))
        assert r.ok is True
        assert "qwen2.5-coder-3b.gguf" in r.detalhe

    def test_porta_fechada_falha_alto(self) -> None:
        r = sonda.sondar_llama(get=_get_falso({}))
        assert r.ok is False
        assert "sem resposta" in r.detalhe

    def test_http_de_erro_falha(self) -> None:
        r = sonda.sondar_llama(get=_get_falso({"/v1/models": (500, "")}))
        assert r.ok is False and "HTTP 500" in r.detalhe

    def test_sem_modelo_carregado_falha(self) -> None:
        r = sonda.sondar_llama(get=_get_falso({"/v1/models": (200, '{"models":[]}')}))
        assert r.ok is False and "nenhum modelo" in r.detalhe

    def test_json_ilegivel_falha(self) -> None:
        r = sonda.sondar_llama(get=_get_falso({"/v1/models": (200, "<html>")}))
        assert r.ok is False and "JSON ilegível" in r.detalhe

    def test_geracao_opcional_prova_de_verdade(self) -> None:
        post = lambda *a, **k: (200, json.dumps({"choices": [{"index": 0}]}))
        r = sonda.sondar_llama(
            get=_get_falso({"/v1/models": (200, _modelos("m.gguf"))}),
            post=post, gerar=True)
        assert r.ok is True and "gerou 1 token" in r.detalhe

    def test_geracao_vazia_falha(self) -> None:
        post = lambda *a, **k: (200, "{}")
        r = sonda.sondar_llama(
            get=_get_falso({"/v1/models": (200, _modelos("m.gguf"))}),
            post=post, gerar=True)
        assert r.ok is False and "não devolveu escolha" in r.detalhe

    def test_geracao_estoura_falha(self) -> None:
        def post(*_a, **_k):
            raise TimeoutError("demorou")

        r = sonda.sondar_llama(
            get=_get_falso({"/v1/models": (200, _modelos("m.gguf"))}),
            post=post, gerar=True)
        assert r.ok is False and "não respondeu" in r.detalhe

    def test_sem_gerar_nao_chama_post(self) -> None:
        chamou = []

        def post(*_a, **_k):
            chamou.append(True)
            return 200, "{}"

        sonda.sondar_llama(
            get=_get_falso({"/v1/models": (200, _modelos("m.gguf"))}), post=post)
        assert chamou == []


# ---------------------------------------------------------------------------
#  kiwix
# ---------------------------------------------------------------------------

class TestSondaKiwix:
    def test_acervo_montado_prova(self) -> None:
        r = sonda.sondar_kiwix(get=_get_falso({
            "/catalog/v2/entries?count=-1": (200, _catalogo(14))}))
        assert r.ok is True and "14 ZIM" in r.detalhe

    def test_servidor_de_pe_sem_zim_falha(self) -> None:
        """O caso que "Up 2 days" esconde: processo vivo, acervo não montado."""
        r = sonda.sondar_kiwix(get=_get_falso({
            "/catalog/v2/entries?count=-1": (200, _catalogo(0))}))
        assert r.ok is False and "nenhum ZIM" in r.detalhe

    def test_porta_fechada_falha(self) -> None:
        r = sonda.sondar_kiwix(get=_get_falso({}))
        assert r.ok is False and "sem resposta" in r.detalhe

    def test_http_de_erro_falha(self) -> None:
        r = sonda.sondar_kiwix(get=_get_falso({
            "/catalog/v2/entries?count=-1": (503, "")}))
        assert r.ok is False and "HTTP 503" in r.detalhe


# ---------------------------------------------------------------------------
#  Laudo completo e transições
# ---------------------------------------------------------------------------

def _laudo(*pares: tuple[str, bool]) -> dict:
    return {"ok": all(ok for _n, ok in pares), "quando": "2026-11-28T22:00:00",
            "gerou": False,
            "suplentes": [{"nome": n, "ok": ok, "detalhe": "x",
                           "latencia_ms": 1} for n, ok in pares]}


class TestProvar:
    def test_dois_suplentes_no_laudo(self) -> None:
        laudo = sonda.provar(get=_get_falso({
            "/v1/models": (200, _modelos("m.gguf")),
            "/catalog/v2/entries?count=-1": (200, _catalogo(3)),
        }))
        assert laudo["ok"] is True
        assert [s["nome"] for s in laudo["suplentes"]] == ["llama", "kiwix"]

    def test_um_fora_reprova_o_laudo(self) -> None:
        laudo = sonda.provar(get=_get_falso({
            "/v1/models": (200, _modelos("m.gguf"))}))
        assert laudo["ok"] is False


class TestMudancas:
    def test_sem_estado_anterior_falha_avisa(self) -> None:
        textos = sonda.mudancas({}, _laudo(("llama", False), ("kiwix", True)))
        assert len(textos) == 1 and "NÃO provou" in textos[0]

    def test_sem_estado_anterior_ok_nao_avisa(self) -> None:
        assert sonda.mudancas({}, _laudo(("llama", True), ("kiwix", True))) == []

    def test_falha_persistente_nao_repete(self) -> None:
        antes = _laudo(("llama", False), ("kiwix", True))
        agora = _laudo(("llama", False), ("kiwix", True))
        assert sonda.mudancas(antes, agora) == []

    def test_volta_avisa(self) -> None:
        antes = _laudo(("llama", False), ("kiwix", True))
        agora = _laudo(("llama", True), ("kiwix", True))
        textos = sonda.mudancas(antes, agora)
        assert len(textos) == 1 and "voltou" in textos[0]

    def test_nova_falha_avisa(self) -> None:
        antes = _laudo(("llama", True), ("kiwix", True))
        agora = _laudo(("llama", True), ("kiwix", False))
        textos = sonda.mudancas(antes, agora)
        assert len(textos) == 1 and "kiwix" in textos[0]


# ---------------------------------------------------------------------------
#  CLI: código de saída, JSON, estado e alerta
# ---------------------------------------------------------------------------

class TestCli:
    def _isola(self, monkeypatch, tmp_path: Path, laudo: dict,
               enviados: list[str] | None = None) -> Path:
        monkeypatch.setattr(sonda, "provar", lambda gerar=False: laudo)
        if enviados is not None:
            monkeypatch.setattr(sonda, "montar_enviar",
                                lambda: enviados.append)
        return tmp_path / "estado.json"

    def test_tudo_ok_sai_zero(self, monkeypatch, tmp_path, capsys) -> None:
        estado = self._isola(monkeypatch, tmp_path,
                             _laudo(("llama", True), ("kiwix", True)))
        assert sonda.main(["--estado", str(estado)]) == 0
        assert "todos provados" in capsys.readouterr().out

    def test_falha_sai_um(self, monkeypatch, tmp_path) -> None:
        estado = self._isola(monkeypatch, tmp_path,
                             _laudo(("llama", False), ("kiwix", True)))
        assert sonda.main(["--estado", str(estado), "--sem-alerta"]) == 1

    def test_json_puro(self, monkeypatch, tmp_path, capsys) -> None:
        estado = self._isola(monkeypatch, tmp_path,
                             _laudo(("llama", True), ("kiwix", True)))
        sonda.main(["--json", "--estado", str(estado)])
        laudo = json.loads(capsys.readouterr().out)
        assert laudo["ok"] is True and len(laudo["suplentes"]) == 2

    def test_alerta_na_transicao(self, monkeypatch, tmp_path) -> None:
        enviados: list[str] = []
        estado = self._isola(monkeypatch, tmp_path,
                            _laudo(("llama", False), ("kiwix", True)),
                            enviados)
        sonda.main(["--estado", str(estado)])
        assert len(enviados) == 1 and "llama" in enviados[0]

    def test_sem_alerta_nao_chama_telegram(self, monkeypatch, tmp_path) -> None:
        enviados: list[str] = []
        estado = self._isola(monkeypatch, tmp_path,
                            _laudo(("llama", False), ("kiwix", True)),
                            enviados)
        sonda.main(["--estado", str(estado), "--sem-alerta"])
        assert enviados == []

    def test_estado_e_gravado_e_lido(self, monkeypatch, tmp_path) -> None:
        enviados: list[str] = []
        estado = self._isola(monkeypatch, tmp_path,
                            _laudo(("llama", False), ("kiwix", True)),
                            enviados)
        sonda.main(["--estado", str(estado)])
        assert estado.is_file()
        # segunda rodada com a mesma falha: nada novo a avisar
        sonda.main(["--estado", str(estado)])
        assert len(enviados) == 1

    def test_estado_corrompido_nao_derruba(self, monkeypatch, tmp_path) -> None:
        enviados: list[str] = []
        estado = self._isola(monkeypatch, tmp_path,
                            _laudo(("llama", True), ("kiwix", True)),
                            enviados)
        estado.write_text("{lixo", encoding="utf-8")
        assert sonda.main(["--estado", str(estado)]) == 0
        assert enviados == []


class TestLinha:
    def test_marcas(self) -> None:
        assert sonda.Resultado("kiwix", True, "3 ZIM", 5).linha().startswith("✓")
        assert sonda.Resultado("kiwix", False, "fora", 5).linha().startswith("✗")
