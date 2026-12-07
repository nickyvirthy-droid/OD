#!/usr/bin/env python3
"""
OMEGA DRAKON • TESTS
Módulo: tests/test_io_monitor.py
Descrição: Monitor periódico de latência (F3): gravação/merga do JSON pela
           sonda (tools/monitor/io_probe.py) e o check `latencia` do /health
           (runtime/launcher.py) — ausente, fresco, velho, p95 alto e ilegível.
Interface Viva: Nicky Virthy
Arquiteto: Alex Projeti

Baseado em:
  - docs/ANALISE_SISTEMA_TODO.md §F3 (fatias 1 e 2) e docs/TELEMETRIA.md
  - tools/monitor/io_probe.py · runtime/launcher.py (check_latencia)
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from runtime import launcher
from runtime.launcher import check_latencia
from tools.monitor import io_probe


def _gravar(caminho: Path, rotulo: str, p50: float, p95: float, ts: float | None = None) -> None:
    io_probe.gravar_resultado(
        caminho,
        rotulo,
        f"http://127.0.0.1:8000/{rotulo.strip('/')}",
        {"n": 10, "p50_ms": p50, "p95_ms": p95, "max_ms": p95, "codigos": {200: 10}},
        {},
    )
    if ts is not None:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
        dados["ts"] = ts
        caminho.write_text(json.dumps(dados), encoding="utf-8")


@pytest.fixture()
def arquivo(tmp_path, monkeypatch):
    caminho = tmp_path / "io_monitor.json"
    monkeypatch.setenv("OD_IO_MONITOR_PATH", str(caminho))
    monkeypatch.delenv("OD_IO_MONITOR_MAX_IDADE_S", raising=False)
    monkeypatch.delenv("OD_IO_MONITOR_P95_MS", raising=False)
    return caminho


class TestGravacao:
    def test_grava_json_com_alvo_e_timestamp(self, arquivo: Path) -> None:
        _gravar(arquivo, "site", 1.0, 2.0)
        dados = json.loads(arquivo.read_text(encoding="utf-8"))
        assert dados["versao"] == 1
        assert dados["ts"] > 0 and dados["iso"]
        assert dados["alvos"]["site"]["serie"]["p95_ms"] == 2.0

    def test_segunda_execucao_preserva_o_outro_alvo(self, arquivo: Path) -> None:
        _gravar(arquivo, "site", 1.0, 2.0)
        _gravar(arquivo, "health", 10.0, 20.0)
        dados = json.loads(arquivo.read_text(encoding="utf-8"))
        assert set(dados["alvos"]) == {"site", "health"}

    def test_arquivo_corrompido_e_sobrescrito(self, arquivo: Path) -> None:
        arquivo.write_text("{lixo", encoding="utf-8")
        _gravar(arquivo, "site", 1.0, 2.0)
        assert json.loads(arquivo.read_text(encoding="utf-8"))["alvos"]["site"]

    def test_nao_deixa_arquivo_temporario(self, arquivo: Path) -> None:
        _gravar(arquivo, "site", 1.0, 2.0)
        assert not list(arquivo.parent.glob("*.tmp"))


class TestAquecimento:
    """A primeira amostra depois de uma rajada não representa a latência.

    Causa medida em 29/11: o timer roda o alvo `site` (20 concorrentes) antes
    do `health`; com `--series 5` o p95 é praticamente o máximo, então a única
    amostra fria (1914 ms contra 4–27 ms) deixava o `/health` em `degraded`.
    """

    @staticmethod
    def _falso(monkeypatch, lenta_ms: float = 1900.0, normal_ms: float = 12.0):
        chamadas: list[str] = []

        def fake(url: str, api_key: str, timeout: float):
            chamadas.append(url)
            return (lenta_ms if len(chamadas) == 1 else normal_ms), 200, True

        monkeypatch.setattr(io_probe, "_uma_requisicao", fake)
        return chamadas

    def test_descarta_a_primeira_amostra(self, monkeypatch) -> None:
        chamadas = self._falso(monkeypatch)
        r = io_probe.serie("http://127.0.0.1:8000/health", "", 5, 5.0, 0.0, 1)
        assert r["n"] == 5
        assert r["p95_ms"] == 12.0 and r["max_ms"] == 12.0
        assert r["aquecimento"] == 1 and r["aquecimento_ms"] == [1900.0]
        assert len(chamadas) == 6

    def test_sem_aquecimento_mantem_o_comportamento_antigo(self, monkeypatch) -> None:
        chamadas = self._falso(monkeypatch)
        r = io_probe.serie("http://127.0.0.1:8000/health", "", 5, 5.0, 0.0, 0)
        assert r["n"] == 5 and r["p95_ms"] == 1900.0
        assert "aquecimento" not in r
        assert len(chamadas) == 5

    def test_mais_de_uma_amostra_descartada(self, monkeypatch) -> None:
        self._falso(monkeypatch)
        r = io_probe.serie("http://127.0.0.1:8000/health", "", 3, 5.0, 0.0, 2)
        assert r["aquecimento"] == 2 and len(r["aquecimento_ms"]) == 2
        assert r["n"] == 3

    def test_cli_usa_aquecimento_1_por_padrao(self, monkeypatch, capsys) -> None:
        chamadas = self._falso(monkeypatch)
        assert io_probe.main(["--series", "3", "--concurrentes", "0", "--json"]) == 0
        dados = json.loads(capsys.readouterr().out)
        assert dados["serie"]["aquecimento"] == 1
        assert dados["serie"]["p95_ms"] == 12.0
        assert len(chamadas) == 4

    def test_cli_aquecimento_zero_desliga(self, monkeypatch, capsys) -> None:
        chamadas = self._falso(monkeypatch)
        assert io_probe.main(
            ["--series", "3", "--concurrentes", "0", "--aquecimento", "0", "--json"]
        ) == 0
        assert len(chamadas) == 3

    def test_lentidao_real_ainda_degrada(self, arquivo: Path, monkeypatch) -> None:
        """Só a amostra de aquecimento sai: lentidão sustentada continua aparecendo."""
        chamadas: list[str] = []

        def fake(url: str, api_key: str, timeout: float):
            chamadas.append(url)
            return (1900.0 if len(chamadas) == 1 else 400.0), 200, True

        monkeypatch.setattr(io_probe, "_uma_requisicao", fake)
        serie_res = io_probe.serie(
            "http://127.0.0.1:8000/health", "", 5, 5.0, 0.0, 1
        )
        assert serie_res["p95_ms"] == 400.0
        io_probe.gravar_resultado(
            arquivo, "health", "http://127.0.0.1:8000/health", serie_res, {}
        )
        r = check_latencia(None)
        assert r["ok"] is False and r["status"] == "degraded"

    def test_health_fica_ok_com_a_amostra_fria_descartada(
        self, arquivo: Path, monkeypatch
    ) -> None:
        self._falso(monkeypatch)
        serie_res = io_probe.serie(
            "http://127.0.0.1:8000/health", "", 5, 5.0, 0.0, 1
        )
        io_probe.gravar_resultado(
            arquivo, "health", "http://127.0.0.1:8000/health", serie_res, {}
        )
        r = check_latencia(None)
        assert r["ok"] is True, r["detail"]
        assert "p95=12.00ms" in r["detail"]


class TestCheckLatencia:
    def test_sem_sonda_ainda_e_ok(self, arquivo: Path) -> None:
        r = check_latencia(None)
        assert r["ok"] is True and "não rodou" in r["detail"]

    def test_fresco_e_ok_com_p50_e_p95(self, arquivo: Path) -> None:
        _gravar(arquivo, "site", 1.25, 3.5)
        r = check_latencia(None)
        assert r["ok"] is True
        assert "p50=1.25ms" in r["detail"] and "p95=3.50ms" in r["detail"]

    def test_p95_usa_o_pior_alvo(self, arquivo: Path) -> None:
        _gravar(arquivo, "site", 1.0, 2.0)
        _gravar(arquivo, "health", 20.0, 30.0)
        r = check_latencia(None)
        assert "p95=30.00ms" in r["detail"] and "alvos=2" in r["detail"]

    def test_sonda_velha_degrada(self, arquivo: Path, monkeypatch) -> None:
        # Máquina de pé há mais tempo que a amostra: a sonda parou neste boot.
        monkeypatch.setattr(launcher, "_uptime_s", lambda: 10000.0)
        _gravar(arquivo, "site", 1.0, 2.0, ts=time.time() - 5000)
        r = check_latencia(None)
        assert r["ok"] is False and r["status"] == "degraded"
        assert "parada" in r["detail"]

    def test_amostra_do_boot_anterior_nao_degrada(self, arquivo: Path, monkeypatch) -> None:
        """Arquivo de antes do reboot não é "sonda parada" (boot de 07/12)."""
        monkeypatch.setattr(launcher, "_uptime_s", lambda: 42.0)
        _gravar(arquivo, "site", 1.0, 2.0, ts=time.time() - 5000)
        r = check_latencia(None)
        assert r["ok"] is True, r["detail"]
        assert "não rodou neste boot" in r["detail"]

    def test_p95_acima_do_limite_degrada(self, arquivo: Path, monkeypatch) -> None:
        monkeypatch.setenv("OD_IO_MONITOR_P95_MS", "10")
        _gravar(arquivo, "site", 5.0, 40.0)
        r = check_latencia(None)
        assert r["ok"] is False and "p95 acima" in r["detail"]

    def test_limite_configuravel_por_env(self, arquivo: Path, monkeypatch) -> None:
        monkeypatch.setenv("OD_IO_MONITOR_P95_MS", "500")
        _gravar(arquivo, "site", 5.0, 400.0)
        assert check_latencia(None)["ok"] is True

    def test_ilegivel_degrada(self, arquivo: Path) -> None:
        arquivo.write_text("{nao-e-json", encoding="utf-8")
        r = check_latencia(None)
        assert r["ok"] is False and "ilegível" in r["detail"]

    def test_json_sem_alvos_degrada(self, arquivo: Path) -> None:
        arquivo.write_text(json.dumps({"ts": time.time()}), encoding="utf-8")
        r = check_latencia(None)
        assert r["ok"] is False and "sem alvos" in r["detail"]

    # --- aquecimento visível no check (sugestão de 29/11) ------------------

    @staticmethod
    def _gravar_com_aquecimento(caminho: Path, rotulo: str, p50: float,
                                p95: float, descartadas: int,
                                ms: list[float]) -> None:
        io_probe.gravar_resultado(
            caminho, rotulo, f"http://127.0.0.1:8000/{rotulo}/",
            {"n": 5, "p50_ms": p50, "p95_ms": p95, "max_ms": p95,
             "codigos": {200: 5}, "aquecimento": descartadas,
             "aquecimento_ms": ms},
            {},
        )

    def test_diz_quantas_amostras_foram_descartadas(self, arquivo: Path) -> None:
        self._gravar_com_aquecimento(arquivo, "health", 12.81, 13.48, 1,
                                     [50.71])
        r = check_latencia(None)
        assert r["ok"] is True
        assert "aquecimento 1 descartada(s)" in r["detail"]
        assert "pior 50.7ms (health)" in r["detail"]

    def test_sem_aquecimento_diz_zero(self, arquivo: Path) -> None:
        """JSON de sonda antiga (sem o campo) também diz o número: 0."""
        _gravar(arquivo, "site", 1.25, 3.5)
        r = check_latencia(None)
        assert "aquecimento 0 descartada(s)" in r["detail"]

    def test_soma_os_alvos_e_aponta_o_pior(self, arquivo: Path) -> None:
        self._gravar_com_aquecimento(arquivo, "site", 1.0, 2.0, 1, [29.81])
        self._gravar_com_aquecimento(arquivo, "health", 12.0, 14.0, 2,
                                     [32.31, 50.71])
        r = check_latencia(None)
        assert "aquecimento 3 descartada(s)" in r["detail"]
        assert "pior 50.7ms (health)" in r["detail"]

    def test_aquecimento_aparece_tambem_no_degraded(self, arquivo: Path,
                                                    monkeypatch) -> None:
        """No p95 acima do limite é justamente ali que o artefato importa."""
        monkeypatch.setenv("OD_IO_MONITOR_P95_MS", "10")
        self._gravar_com_aquecimento(arquivo, "health", 12.0, 1914.4, 1,
                                     [1914.4])
        r = check_latencia(None)
        assert r["ok"] is False and "p95 acima" in r["detail"]
        assert "aquecimento 1 descartada(s)" in r["detail"]

    def test_registrado_no_build_health(self) -> None:
        from runtime.launcher import build_health

        monitor = build_health()
        assert "latencia" in monitor._checks
