#!/usr/bin/env python3
"""
OMEGA DRAKON • TESTS
Módulo: tests/test_migrar_temp.py
Descrição: Pipeline migrar_temp (Temp restante → HD Mídia): classificação por
           codec, arquivo sem extensão, legenda/pôster lado a lado, pasta
           Filmes ignorada, espelho de destino, retomada e limpeza.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from tools import migrar_temp as mt


def _arq(base: Path, rel: str, conteudo: bytes = b"x" * 70000) -> Path:
    caminho = base / rel
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_bytes(conteudo)
    return caminho


@pytest.fixture()
def amb(tmp_path, monkeypatch):
    src = tmp_path / "src"
    dst = tmp_path / "dst"
    estado = tmp_path / "estado"
    src.mkdir()
    dst.mkdir()
    monkeypatch.setattr(mt, "SRC", src)
    monkeypatch.setattr(mt, "DST", dst)
    monkeypatch.setattr(mt, "ESTADO_DIR", estado)
    monkeypatch.setattr(mt, "STATE_PATH", estado / "state.json")
    monkeypatch.setattr(mt, "LOG_PATH", estado / "log.txt")
    return src, dst, estado


@pytest.fixture()
def ffprobe_falso(monkeypatch):
    """Codec pelo nome: 'moderno' → h264, 'antigo' → mpeg4, 'ruim' → None."""
    def fake(caminho: Path):
        if "ruim" in caminho.name:
            return None
        if "antigo" in caminho.name:
            return {"codec": "mpeg4", "w": 640, "h": 480, "dur": 100.0}
        return {"codec": "h264", "w": 1280, "h": 720, "dur": 100.0}
    monkeypatch.setattr(mt.mf, "ffprobe_info", fake)


def test_classificacao_por_codec_e_extensao(amb, ffprobe_falso) -> None:
    src, _, _ = amb
    _arq(src, "Series/halo/moderno.mkv")
    _arq(src, "Series/halo/moderno.mp4")
    _arq(src, "Series/halo/antigo.avi")
    _arq(src, "Series/halo/sem_extensao.mp4")
    _arq(src, "Series/halo/Episodio sem extensao")
    _arq(src, "Series/halo/legenda.srt")
    _arq(src, "Nicoly/poster.jpg")
    _arq(src, "Filmes/ja_migrado.mkv")
    _arq(src, ".device_info_abc")
    _arq(src, "Series/halo/leiame.txt")
    tarefas, quebrados, fora = mt.classificar(src, {"prontos": {}, "probed": {}})
    ops = {t.rel: t.op for t in tarefas}
    assert ops["Series/halo/moderno.mkv"] == "mover"
    assert ops["Series/halo/moderno.mp4"] == "remux"
    assert ops["Series/halo/antigo.avi"] == "reencode"
    assert ops["Series/halo/Episodio sem extensao"] == "remux"
    assert ops["Series/halo/legenda.srt"] == "lado_a_lado"
    assert ops["Nicoly/poster.jpg"] == "lado_a_lado"
    assert "Filmes/ja_migrado.mkv" not in ops
    assert not any(".device_info" in k for k in ops)
    assert fora == ["Series/halo/leiame.txt"]
    assert quebrados == []


def test_arquivo_ilegivel_com_extensao_vai_para_quebrados(amb, ffprobe_falso) -> None:
    src, _, _ = amb
    _arq(src, "Series/ruim.avi")
    tarefas, quebrados, _ = mt.classificar(src, {"prontos": {}, "probed": {}})
    assert tarefas == []
    assert quebrados == ["Series/ruim.avi"]


def test_caminho_destino_espelha_em_midia(amb) -> None:
    src, dst, _ = amb
    t = mt.Tarefa(src / "Series/halo/x.mp4", "Series/halo/x.mp4", "remux")
    assert mt.caminho_destino(t) == dst / "Series/halo/x.mkv"
    t = mt.Tarefa(src / "Series/halo/y.mkv", "Series/halo/y.mkv", "mover")
    assert mt.caminho_destino(t) == dst / "Series/halo/y.mkv"
    t = mt.Tarefa(src / "Series/halo/Ep", "Series/halo/Ep", "reencode")
    assert mt.caminho_destino(t) == dst / "Series/halo/Ep.mkv"
    t = mt.Tarefa(src / "solto.mkv", "solto.mkv", "mover")
    assert mt.caminho_destino(t) == dst / "Geral/solto.mkv"


def test_pipeline_retomavel_e_limpeza(amb, ffprobe_falso, monkeypatch) -> None:
    src, dst, _ = amb
    _arq(src, "Series/halo/ok.mkv")
    _arq(src, "Series/halo/ep.avi")
    _arq(src, "Series/halo/leg.srt")
    chamadas: list[str] = []

    def fake_exec(t, destino):
        chamadas.append(t.rel)
        destino.parent.mkdir(parents=True, exist_ok=True)
        if t.op == "lado_a_lado":
            destino.write_bytes(t.fonte.read_bytes())
        else:
            destino.write_bytes(b"z" * 70000)
        return None

    monkeypatch.setattr(mt.mf, "executar", fake_exec)
    monkeypatch.setattr(mt.mf, "esperar_memoria", lambda *a, **k: True)
    monkeypatch.setattr(sys, "argv", ["migrar_temp.py", "--descanso", "0"])
    assert mt.main() == 0
    assert (dst / "Series/halo/ok.mkv").exists()
    assert (dst / "Series/halo/ep.mkv").exists()
    assert (dst / "Series/halo/leg.srt").exists()
    # fontes de vídeo viraram .migrado; legenda fica como está
    assert (src / "Series/halo/ok.mkv.migrado").exists()
    assert (src / "Series/halo/ep.avi.migrado").exists()
    assert (src / "Series/halo/leg.srt").exists()
    assert not (src / "Series/halo/ok.mkv").exists()

    # segunda rodada não refaz nada
    chamadas.clear()
    assert mt.main() == 0
    assert chamadas == []

    # limpeza final remove só os .migrado
    monkeypatch.setattr(sys, "argv", ["migrar_temp.py", "--apagar-fontes"])
    assert mt.main() == 0
    assert not list(src.rglob("*.migrado"))
    assert (src / "Series/halo/leg.srt").exists()
    assert (dst / "Series/halo/ok.mkv").exists()
