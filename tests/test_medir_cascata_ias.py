"""Medição da cascata de IAs (tools/medir_cascata_ias.py).

O resultado dessa ferramenta vira a ORDEM das CLIs do orquestrador, então a
classificação (ok/vazio/falha/timeout/ausente), o desempate por tempo e a
gravação do JSON precisam de régua própria — sem rodar nenhuma CLI de verdade.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from tools import medir_cascata_ias as m


class _Spec:
    def __init__(self, nome: str, binario: str = "") -> None:
        self.nome = nome
        self._binario = binario or nome.lower()

    def comando_base(self) -> list[str]:
        return [self._binario]


# ---------------------------------------------------------------------------
# Classificação e ordenação (funções puras)
# ---------------------------------------------------------------------------

def test_classificar_ok_vazio_falha_timeout() -> None:
    assert m._classificar("resposta: OK", 1.0, 30) == "ok"
    assert m._classificar("não sei", 1.0, 30) == "vazio"
    assert m._classificar(None, 1.0, 30) == "falha"
    # Sem saída mas perto do prazo = a CLI ficou presa, não falhou rápido.
    assert m._classificar(None, 27.5, 30) == "timeout"


def test_ordenar_melhor_resultado_e_desempate_por_tempo() -> None:
    resultados = [
        {"nome": "C", "resultado": "timeout", "segundos": 1.0},
        {"nome": "B", "resultado": "ok", "segundos": 3.0},
        {"nome": "A", "resultado": "ok", "segundos": 1.0},
        {"nome": "D", "resultado": "falha", "segundos": 0.2},
        {"nome": "E", "resultado": "desconhecido", "segundos": 0.1},
    ]

    ordem = [r["nome"] for r in m.ordenar(resultados)]

    assert ordem == ["A", "B", "D", "C", "E"]


# ---------------------------------------------------------------------------
# Medição por CLI e Freebuff (dublês, sem subprocesso real)
# ---------------------------------------------------------------------------

def test_medir_cli_classifica_e_guarda_resposta(monkeypatch) -> None:
    chamadas = []

    def fake_executar(spec, prompt, timeout_s=120):
        chamadas.append((spec.nome, prompt, timeout_s))
        return "  ok  "

    monkeypatch.setattr(m.orquestrador, "executar_cli", fake_executar)

    r = m.medir_cli(_Spec("Kilo", "kilo"), "prompt", 42)

    assert r["nome"] == "Kilo"
    assert r["binario"] == "kilo"
    assert r["resultado"] == "ok"
    assert r["resposta"] == "ok"
    assert r["segundos"] >= 0
    assert chamadas == [("Kilo", "prompt", 42)]


def test_medir_cli_sem_saida_vira_timeout_quando_estoura_prazo(monkeypatch) -> None:
    monkeypatch.setattr(m.orquestrador, "executar_cli", lambda *a, **k: None)
    monkeypatch.setattr(m.time, "monotonic", iter([100.0, 109.5]).__next__)

    r = m.medir_cli(_Spec("Presa"), "p", 10)

    assert r["resultado"] == "timeout"
    assert r["resposta"] == ""


def test_medir_freebuff_ausente_nao_roda_nada(monkeypatch) -> None:
    monkeypatch.setattr(m.shutil, "which", lambda nome: "")

    r = m.medir_freebuff("p", 20)

    assert r["resultado"] == "ausente"
    assert r["segundos"] == 0.0


def test_medir_freebuff_ok_falha_e_timeout(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(m.shutil, "which", lambda nome: "/usr/bin/freebuff")
    monkeypatch.setattr(m.tempfile, "TemporaryDirectory", lambda prefix=None: _TmpDir(tmp_path))

    saidas = [
        subprocess.CompletedProcess(["freebuff"], 0, stdout="ok", stderr=""),
        subprocess.CompletedProcess(["freebuff"], 1, stdout="erro", stderr=""),
    ]

    def fake_run(*a, **k):
        resultado = saidas.pop(0)
        if resultado is None:
            raise subprocess.TimeoutExpired(["freebuff"], 20)
        return resultado

    monkeypatch.setattr(m.subprocess, "run", fake_run)

    assert m.medir_freebuff("p", 20)["resultado"] == "ok"
    assert m.medir_freebuff("p", 20)["resultado"] == "falha"

    saidas.append(None)
    timeout = m.medir_freebuff("p", 20)
    assert timeout["resultado"] == "timeout"
    assert timeout["resposta"] == ""


class _TmpDir:
    """TemporaryDirectory mínimo que devolve um diretório já existente."""

    def __init__(self, caminho: Path) -> None:
        self.caminho = caminho

    def __enter__(self) -> str:
        return str(self.caminho)

    def __exit__(self, *args) -> None:
        return None


# ---------------------------------------------------------------------------
# main() — tabela e JSON
# ---------------------------------------------------------------------------

def test_main_sem_freebuff_imprime_tabela(monkeypatch, capsys) -> None:
    monkeypatch.setattr(m.orquestrador, "CLIS", [_Spec("A"), _Spec("B")])
    monkeypatch.setattr(
        m, "medir_cli",
        lambda spec, prompt, timeout_s: {
            "nome": spec.nome, "binario": spec.nome.lower(),
            "resultado": "ok", "segundos": 1.0, "resposta": "ok",
        },
    )
    chamou = []
    monkeypatch.setattr(m, "medir_freebuff", lambda *a: chamou.append(a))

    assert m.main(["--sem-freebuff"]) == 0
    saida = capsys.readouterr().out
    assert "| 1 | A | ok | 1.0 |" in saida
    assert "| 2 | B | ok | 1.0 |" in saida
    assert chamou == []


def test_main_mede_freebuff_e_grava_json(monkeypatch, tmp_path, capsys) -> None:
    monkeypatch.setattr(m.orquestrador, "CLIS", [_Spec("A")])
    monkeypatch.setattr(
        m, "medir_cli",
        lambda spec, prompt, timeout_s: {
            "nome": spec.nome, "binario": "a",
            "resultado": "falha", "segundos": 2.0, "resposta": "",
        },
    )
    monkeypatch.setattr(
        m, "medir_freebuff",
        lambda prompt, timeout_s: {
            "nome": "Freebuff", "binario": "freebuff",
            "resultado": "ok", "segundos": 0.5, "resposta": "ok",
        },
    )
    destino = tmp_path / "logs" / "medicao.json"

    assert m.main(["--prompt", "diga ok", "--timeout", "7", "--json", str(destino)]) == 0

    dados = json.loads(destino.read_text(encoding="utf-8"))
    assert dados["prompt"] == "diga ok"
    assert dados["timeout_s"] == 7
    assert dados["ordem_medida"] == ["Freebuff", "A"]
    assert [r["resultado"] for r in dados["resultados"]] == ["ok", "falha"]
    assert "| 1 | Freebuff | ok |" in capsys.readouterr().out


def test_main_json_relativo_grava_na_raiz(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(m, "RAIZ", tmp_path)
    monkeypatch.setattr(m.orquestrador, "CLIS", [])
    monkeypatch.setattr(m, "medir_freebuff", lambda *a: {
        "nome": "Freebuff", "binario": "freebuff",
        "resultado": "ausente", "segundos": 0.0, "resposta": "",
    })

    assert m.main(["--json", "saida/medicao.json"]) == 0

    assert (tmp_path / "saida" / "medicao.json").is_file()
