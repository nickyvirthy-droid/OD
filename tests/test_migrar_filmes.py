#!/usr/bin/env python3
"""
OMEGA DRAKON • TESTS
Módulo: tests/test_migrar_filmes.py
Descrição: Pipeline de migração Filmes → MKV+h264: classificação por codec,
           caminho de destino, verificação da saída, as quatro operações e as
           guardas de host (ffmpeg em prioridade baixa + espera por pressão de
           memória) que nasceram do travamento de 07/12/2026.
Interface Viva: Nicky Virthy
Arquiteto: Alex Projeti
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from tools import migrar_filmes as mf


def _proc(argv, rc=0, out="", err=""):
    return subprocess.CompletedProcess(argv, rc, out, err)


@pytest.fixture()
def amb(tmp_path, monkeypatch):
    """Isola SRC/DST/estado em tmp_path (nada toca as HDs reais)."""
    src = tmp_path / "src"
    dst = tmp_path / "dst"
    estado = tmp_path / "estado"
    src.mkdir()
    dst.mkdir()
    monkeypatch.setattr(mf, "SRC", src)
    monkeypatch.setattr(mf, "DST", dst)
    monkeypatch.setattr(mf, "ESTADO_DIR", estado)
    monkeypatch.setattr(mf, "STATE_PATH", estado / "state.json")
    monkeypatch.setattr(mf, "LOG_PATH", estado / "log.txt")
    return src, dst, estado


def _arquivo(base: Path, rel: str, conteudo: bytes = b"x" * 70000) -> Path:
    caminho = base / rel
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_bytes(conteudo)
    return caminho


# ---------------------------------------------------------------------------
#  Prioridade baixa / memória
# ---------------------------------------------------------------------------

def test_prefixo_de_prioridade_baixa_usa_nice_e_ionice(monkeypatch) -> None:
    monkeypatch.setattr(mf.shutil, "which", lambda nome: f"/usr/bin/{nome}")
    prefixo = mf._prefixo_prioridade_baixa()
    assert prefixo[:3] == ["ionice", "-c", "3"]
    assert prefixo[3:6] == ["nice", "-n", "10"]


def test_prefixo_sem_ferramenta_nao_quebra(monkeypatch) -> None:
    monkeypatch.setattr(mf.shutil, "which", lambda nome: None)
    assert mf._prefixo_prioridade_baixa() == []


def test_ffmpeg_roda_com_prioridade_baixa(monkeypatch) -> None:
    capturado: dict = {}

    def fake_run(argv, **kwargs):
        capturado["argv"] = argv
        return _proc(argv)

    monkeypatch.setattr(mf.subprocess, "run", fake_run)
    mf._ffmpeg(["-i", "entrada.mp4", "saida.mkv"])
    assert "ffmpeg" in capturado["argv"]
    assert capturado["argv"][0] in ("nice", "ionice")


def test_esperar_memoria_nao_trava_quando_pressao_esta_baixa(monkeypatch) -> None:
    monkeypatch.setattr(mf, "pressao_memoria", lambda: 1.0)
    assert mf.esperar_memoria(limite=25.0, espera_max_s=0) is True


def test_esperar_memoria_desiste_quando_pressao_nao_cai(monkeypatch) -> None:
    monkeypatch.setattr(mf, "pressao_memoria", lambda: 80.0)
    monkeypatch.setattr(mf.time, "sleep", lambda s: None)
    assert mf.esperar_memoria(limite=25.0, espera_max_s=0) is False


def test_pressao_memoria_le_o_psi(tmp_path) -> None:
    arquivo = tmp_path / "pressure"
    arquivo.write_text(
        "some avg10=12.50 avg60=1.00 avg300=0.10 total=1\n"
        "full avg10=9.00 avg60=1.00 avg300=0.10 total=1\n",
        encoding="utf-8",
    )
    assert mf.pressao_memoria(arquivo) == 12.5


def test_pressao_memoria_sem_psi_devolve_zero(tmp_path) -> None:
    assert mf.pressao_memoria(tmp_path / "nao-existe") == 0.0


# ---------------------------------------------------------------------------
#  Diagnóstico e classificação
# ---------------------------------------------------------------------------

class TestFfprobe:
    def test_le_codec_resolucao_e_duracao(self, monkeypatch) -> None:
        def fake_run(argv, **kwargs):
            if "stream=codec_name,width,height" in argv:
                return _proc(argv, out="h264,1920,1080\n")
            return _proc(argv, out="7200.5\n")

        monkeypatch.setattr(mf.subprocess, "run", fake_run)
        assert mf.ffprobe_info(Path("x.mp4")) == {
            "codec": "h264", "w": 1920, "h": 1080, "dur": 7200.5,
        }

    def test_virgula_sobrando_no_csv_nao_quebra(self, monkeypatch) -> None:
        # Caso real de 15/12/2026: 'Nicoly/.../Sequência jazz lenta invertida.mov'
        # devolve "h264,750,1334," e o partition deixava '1334,' no height.
        def fake_run(argv, **kwargs):
            if "stream=codec_name,width,height" in argv:
                return _proc(argv, out="h264,750,1334,\n")
            return _proc(argv, out="120.0\n")

        monkeypatch.setattr(mf.subprocess, "run", fake_run)
        assert mf.ffprobe_info(Path("x.mov")) == {
            "codec": "h264", "w": 750, "h": 1334, "dur": 120.0,
        }

    def test_saida_vazia_nao_e_info(self, monkeypatch) -> None:
        monkeypatch.setattr(mf.subprocess, "run", lambda *a, **k: _proc(a, out=""))
        assert mf.ffprobe_info(Path("x.mp4")) is None

    def test_duracao_ilegivel_vira_menos_um(self, monkeypatch) -> None:
        def fake_run(argv, **kwargs):
            if "stream=codec_name,width,height" in argv:
                return _proc(argv, out="hevc,1280,720\n")
            return _proc(argv, out="N/A\n")

        monkeypatch.setattr(mf.subprocess, "run", fake_run)
        assert mf.ffprobe_info(Path("x.mkv"))["dur"] == -1.0

    def test_ffprobe_ausente_devolve_none(self, monkeypatch) -> None:
        def explode(*a, **k):
            raise OSError("sem ffprobe")

        monkeypatch.setattr(mf.subprocess, "run", explode)
        assert mf.ffprobe_info(Path("x.mp4")) is None


class TestVerificacao:
    def _saida(self, tmp_path: Path, tamanho: int = 70000) -> Path:
        p = tmp_path / "saida.mkv"
        p.write_bytes(b"x" * tamanho)
        return p

    def test_saida_valida(self, tmp_path, monkeypatch) -> None:
        monkeypatch.setattr(mf, "ffprobe_info",
                            lambda p: {"codec": "h264", "w": 640, "h": 480, "dur": 100.0})
        assert mf.verificacao_ok(self._saida(tmp_path), {"dur": 100.4}) is None

    def test_ilegivel(self, tmp_path, monkeypatch) -> None:
        monkeypatch.setattr(mf, "ffprobe_info", lambda p: None)
        assert "não lê" in mf.verificacao_ok(self._saida(tmp_path), {"dur": 1.0})

    def test_sem_video(self, tmp_path, monkeypatch) -> None:
        monkeypatch.setattr(mf, "ffprobe_info",
                            lambda p: {"codec": "h264", "w": 0, "h": 0, "dur": 1.0})
        assert "sem stream" in mf.verificacao_ok(self._saida(tmp_path), {"dur": 1.0})

    def test_duracao_divergente(self, tmp_path, monkeypatch) -> None:
        monkeypatch.setattr(mf, "ffprobe_info",
                            lambda p: {"codec": "h264", "w": 640, "h": 480, "dur": 130.0})
        assert "divergente" in mf.verificacao_ok(self._saida(tmp_path), {"dur": 100.0})

    def test_saida_minuscula(self, tmp_path, monkeypatch) -> None:
        monkeypatch.setattr(mf, "ffprobe_info",
                            lambda p: {"codec": "h264", "w": 640, "h": 480, "dur": 100.0})
        assert "minúscula" in mf.verificacao_ok(
            self._saida(tmp_path, 100), {"dur": 100.0}
        )


class TestClassificacao:
    def test_por_codec_e_extensao(self, amb, monkeypatch) -> None:
        src, _dst, _estado = amb
        _arquivo(src, "a.mkv")
        _arquivo(src, "b.mp4")
        _arquivo(src, "c.avi")
        _arquivo(src, "legenda.srt")
        _arquivo(src, "pronto.migrado")
        _arquivo(src, "leia.txt")

        infos = {
            "a.mkv": {"codec": "h264", "w": 1, "h": 1, "dur": 1.0},
            "b.mp4": {"codec": "hevc", "w": 1, "h": 1, "dur": 1.0},
            "c.avi": {"codec": "mpeg4", "w": 1, "h": 1, "dur": 1.0},
        }
        monkeypatch.setattr(mf, "ffprobe_info", lambda p: infos.get(p.name))
        tarefas, quebrados = mf.classificar(src, {"probed": {}})
        por_nome = {t.fonte.name: t.op for t in tarefas}
        assert por_nome == {
            "a.mkv": "mover", "b.mp4": "remux", "c.avi": "reencode",
            "legenda.srt": "lado_a_lado",
        }
        assert quebrados == []

    def test_ilegivel_vira_quebrado(self, amb, monkeypatch) -> None:
        src, _dst, _estado = amb
        _arquivo(src, "ruim.mp4")
        monkeypatch.setattr(mf, "ffprobe_info", lambda p: None)
        tarefas, quebrados = mf.classificar(src, {"probed": {}})
        assert tarefas == []
        assert quebrados == ["ruim.mp4"]

    def test_estado_evita_reprobe(self, amb, monkeypatch) -> None:
        src, _dst, _estado = amb
        _arquivo(src, "a.mp4")
        chamou = {"n": 0}

        def fake(p):
            chamou["n"] += 1
            return {"codec": "h264", "w": 1, "h": 1, "dur": 1.0}

        monkeypatch.setattr(mf, "ffprobe_info", fake)
        tarefas, _ = mf.classificar(
            src, {"probed": {"a.mp4": {"codec": "h264", "w": 1, "h": 1, "dur": 1.0}}}
        )
        assert chamou["n"] == 0
        assert tarefas[0].op == "remux"


class TestCaminhoDestino:
    def test_solto_vai_para_geral(self, amb) -> None:
        _src, dst, _ = amb
        t = mf.Tarefa(Path("/x/a.mp4"), "a.mp4", "mover")
        assert mf.caminho_destino(t) == dst / "Geral" / "a.mp4"

    def test_arvore_espelhada(self, amb) -> None:
        _src, dst, _ = amb
        t = mf.Tarefa(Path("/x/A/b.mp4"), "A/b.mp4", "mover")
        assert mf.caminho_destino(t) == dst / "A" / "b.mp4"

    def test_remux_e_reencode_trocam_para_mkv(self, amb) -> None:
        _src, dst, _ = amb
        for op in ("remux", "reencode"):
            t = mf.Tarefa(Path("/x/A/b.avi"), "A/b.avi", op)
            assert mf.caminho_destino(t) == dst / "A" / "b.mkv"


# ---------------------------------------------------------------------------
#  Operações
# ---------------------------------------------------------------------------

class TestExecutar:
    def _fonte(self, tmp_path: Path) -> Path:
        return _arquivo(tmp_path, "fonte.avi")

    def test_lado_a_lado_copia(self, amb, tmp_path) -> None:
        _src, dst, _ = amb
        fonte = _arquivo(tmp_path, "legenda.srt", b"1\n00:00 --> 00:01\nOi\n")
        destino = dst / "legenda.srt"
        assert mf.executar(mf.Tarefa(fonte, "legenda.srt", "lado_a_lado", {}), destino) is None
        assert destino.read_bytes() == fonte.read_bytes()

    def test_mover_verifica_e_renomeia_tmp(self, amb, tmp_path, monkeypatch) -> None:
        _src, dst, _ = amb
        monkeypatch.setattr(mf, "ffprobe_info",
                            lambda p: {"codec": "h264", "w": 1, "h": 1, "dur": 10.0})
        fonte = self._fonte(tmp_path)
        destino = dst / "fonte.mkv"
        assert mf.executar(mf.Tarefa(fonte, "fonte.avi", "mover",
                                     {"codec": "h264", "dur": 10.0}), destino) is None
        assert destino.exists()
        assert not destino.with_name(destino.name + ".tmp").exists()

    def test_mover_saida_invalida_nao_publica(self, amb, tmp_path, monkeypatch) -> None:
        _src, dst, _ = amb
        monkeypatch.setattr(mf, "ffprobe_info", lambda p: None)
        fonte = self._fonte(tmp_path)
        destino = dst / "fonte.mkv"
        motivo = mf.executar(
            mf.Tarefa(fonte, "fonte.avi", "mover", {"codec": "h264", "dur": 1.0}), destino
        )
        assert motivo == "ffprobe não lê a saída"
        assert not destino.exists()

    def test_remux_usa_copia_sem_reencode(self, amb, tmp_path, monkeypatch) -> None:
        _src, dst, _ = amb
        chamadas: list[list[str]] = []

        def fake_ffmpeg(args):
            chamadas.append(args)
            Path(args[-1]).write_bytes(b"x" * 70000)
            return _proc(args)

        monkeypatch.setattr(mf, "_ffmpeg", fake_ffmpeg)
        monkeypatch.setattr(mf, "ffprobe_info",
                            lambda p: {"codec": "h264", "w": 1, "h": 1, "dur": 10.0})
        fonte = self._fonte(tmp_path)
        destino = dst / "fonte.mkv"
        assert mf.executar(
            mf.Tarefa(fonte, "fonte.avi", "remux", {"codec": "h264", "dur": 10.0}), destino
        ) is None
        assert "copy" in chamadas[0]
        assert destino.exists()

    def test_reencode_com_fallback_de_audio(self, amb, tmp_path, monkeypatch) -> None:
        _src, dst, _ = amb
        chamadas: list[list[str]] = []

        def fake_ffmpeg(args):
            chamadas.append(args)
            if len(chamadas) == 1:
                return _proc(args, rc=1)  # áudio que o mkv não copia
            Path(args[-1]).write_bytes(b"x" * 70000)
            return _proc(args)

        monkeypatch.setattr(mf, "_ffmpeg", fake_ffmpeg)
        monkeypatch.setattr(mf, "ffprobe_info",
                            lambda p: {"codec": "h264", "w": 1, "h": 1, "dur": 10.0})
        fonte = self._fonte(tmp_path)
        destino = dst / "fonte.mkv"
        assert mf.executar(
            mf.Tarefa(fonte, "fonte.avi", "reencode", {"codec": "mpeg4", "dur": 10.0}),
            destino,
        ) is None
        assert len(chamadas) == 2
        assert "aac" in chamadas[1]
        assert destino.exists()

    def test_ffmpeg_falhando_devolve_motivo(self, amb, tmp_path, monkeypatch) -> None:
        _src, dst, _ = amb
        monkeypatch.setattr(mf, "_ffmpeg", lambda args: _proc(args, rc=1, err="boom"))
        fonte = self._fonte(tmp_path)
        motivo = mf.executar(
            mf.Tarefa(fonte, "fonte.avi", "remux", {"codec": "h264", "dur": 1.0}),
            dst / "fonte.mkv",
        )
        assert "ffmpeg remux" in motivo

    def test_operacao_desconhecida(self, amb, tmp_path) -> None:
        _src, dst, _ = amb
        fonte = self._fonte(tmp_path)
        assert "desconhecida" in mf.executar(
            mf.Tarefa(fonte, "fonte.avi", "magia", {}), dst / "x.mkv"
        )


def test_plano_conta_arquivos_e_gb(tmp_path) -> None:
    fonte = _arquivo(tmp_path, "a.mp4", b"x" * 1024)
    plano = mf.plano([mf.Tarefa(fonte, "a.mp4", "remux")])
    assert plano["remux"][0] == 1
    assert plano["remux"][1] > 0


# ---------------------------------------------------------------------------
#  Fluxo principal
# ---------------------------------------------------------------------------

class TestMain:
    def test_fonte_ausente_devolve_2(self, amb, monkeypatch) -> None:
        src, _dst, _ = amb
        monkeypatch.setattr(mf, "SRC", src / "nao-existe")
        monkeypatch.setattr("sys.argv", ["migrar_filmes.py"])
        assert mf.main() == 2

    def test_dry_run_nao_altera_nada(self, amb, monkeypatch, capsys) -> None:
        src, _dst, _ = amb
        _arquivo(src, "a.mp4")
        monkeypatch.setattr(mf, "ffprobe_info",
                            lambda p: {"codec": "h264", "w": 1, "h": 1, "dur": 1.0})
        monkeypatch.setattr("sys.argv", ["migrar_filmes.py", "--dry-run"])
        assert mf.main() == 0
        assert (src / "a.mp4").exists()

    def test_sem_espaco_devolve_3(self, amb, monkeypatch) -> None:
        src, _dst, _ = amb
        _arquivo(src, "a.mp4")
        monkeypatch.setattr(mf, "ffprobe_info",
                            lambda p: {"codec": "h264", "w": 1, "h": 1, "dur": 1.0})
        monkeypatch.setattr(mf.shutil, "disk_usage",
                            lambda p: type("U", (), {"free": 0})())
        monkeypatch.setattr("sys.argv", ["migrar_filmes.py"])
        assert mf.main() == 3

    def test_pressao_de_memoria_para_o_turno_devolve_4(self, amb, monkeypatch) -> None:
        src, dst, _ = amb
        _arquivo(src, "a.mp4")
        monkeypatch.setattr(mf, "ffprobe_info",
                            lambda p: {"codec": "h264", "w": 1, "h": 1, "dur": 1.0})
        monkeypatch.setattr(mf, "esperar_memoria", lambda: False)
        monkeypatch.setattr("sys.argv", ["migrar_filmes.py"])
        assert mf.main() == 4
        assert not (dst / "Geral" / "a.mkv").exists()

    def test_apagar_fontes_remove_so_migrado(self, amb, monkeypatch) -> None:
        src, _dst, _ = amb
        migrado = _arquivo(src, "a.mp4.migrado")
        original = _arquivo(src, "b.mp4")
        monkeypatch.setattr("sys.argv", ["migrar_filmes.py", "--apagar-fontes"])
        assert mf.main() == 0
        assert not migrado.exists()
        assert original.exists()

    def test_ciclo_completo_move_e_registra(self, amb, monkeypatch) -> None:
        src, dst, estado = amb
        _arquivo(src, "a.mkv")
        monkeypatch.setattr(mf, "ffprobe_info",
                            lambda p: {"codec": "h264", "w": 1, "h": 1, "dur": 1.0})
        monkeypatch.setattr("sys.argv", ["migrar_filmes.py"])
        assert mf.main() == 0
        assert (dst / "Geral" / "a.mkv").exists()
        assert (src / "a.mkv.migrado").exists()
        salvo = json.loads((estado / "state.json").read_text(encoding="utf-8"))
        assert str(src / "a.mkv") in salvo["prontos"]
