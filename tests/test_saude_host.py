"""
OMEGA DRAKON • TESTS
Módulo: tests/test_saude_host.py
Descrição: Testes da saúde do host (core/saude_host.py) e das sondas
           `memoria`/`discos_usb` do notifier (02/12/2026). Cobre leitura de
           /proc/meminfo e do PSI, limiares ok/warn/crit, parsing dos eventos
           de disco do journal (com falso positivo de USB genérico),
           cache/falha do journalctl e a tradução para alerta no Telegram.
Interface Viva: Nicky Virthy
Arquiteto: Alex Projeti
"""

from __future__ import annotations

from pathlib import Path

import pytest

from core import saude_host
from core.saude_host import (
    avaliar_memoria,
    eventos_recentes,
    extrair_eventos,
    ler_meminfo,
    ler_pressao,
    resumo_discos,
)
from integrations.notifier import (
    SEVERITY_CRIT,
    SEVERITY_WARN,
    _check_discos_usb,
    _check_memoria,
)

MEMINFO_OK = """\
MemTotal:        8033460 kB
MemFree:          407792 kB
MemAvailable:    3892176 kB
SwapTotal:       8388604 kB
SwapFree:        6100000 kB
"""

PRESSAO_OK = """\
some avg10=0.00 avg60=0.00 avg300=0.00 total=6019270
full avg10=0.00 avg60=0.00 avg300=0.00 total=4281088
"""


class TestMemoria:
    def test_le_meminfo_e_calcula_percentuais(self, tmp_path: Path) -> None:
        caminho = tmp_path / "meminfo"
        caminho.write_text(MEMINFO_OK, encoding="utf-8")
        mem = ler_meminfo(caminho)
        assert mem is not None
        assert mem["total_kb"] == 8033460
        assert mem["disponivel_kb"] == 3892176
        assert mem["usado_pct"] == pytest.approx(51.6, abs=0.2)
        assert mem["swap_usado_pct"] == pytest.approx(27.3, abs=0.2)

    def test_meminfo_ausente_devolve_none(self, tmp_path: Path) -> None:
        assert ler_meminfo(tmp_path / "nao-existe") is None

    def test_meminfo_sem_total_devolve_none(self, tmp_path: Path) -> None:
        caminho = tmp_path / "meminfo"
        caminho.write_text("MemFree: 10 kB\n", encoding="utf-8")
        assert ler_meminfo(caminho) is None

    def test_le_psi_some(self, tmp_path: Path) -> None:
        caminho = tmp_path / "pressure"
        caminho.write_text(PRESSAO_OK, encoding="utf-8")
        pressao = ler_pressao(caminho)
        assert pressao is not None
        assert pressao["avg10"] == 0.0
        assert pressao["avg300"] == 0.0

    def test_sem_psi_devolve_none(self, tmp_path: Path) -> None:
        assert ler_pressao(tmp_path / "pressure") is None

    def test_uso_normal_fica_verde(self) -> None:
        mem = {
            "usado_pct": 51.4, "disponivel_pct": 48.6,
            "disponivel_kb": 3892176, "total_kb": 8033460,
            "swap_usado_pct": 26.2,
        }
        r = avaliar_memoria(mem, {"avg10": 0.0})
        assert r["ok"] is True
        assert r["nivel"] == "ok"
        assert "3.7 GB" in r["detail"]
        assert "pressão 10s 0.0%" in r["detail"]

    def test_swap_quase_cheio_vira_warn(self) -> None:
        mem = {
            "usado_pct": 90.0, "disponivel_pct": 10.0,
            "disponivel_kb": 800000, "total_kb": 8033460,
            "swap_usado_pct": 88.0,
        }
        r = avaliar_memoria(mem, {"avg10": 1.0})
        assert r["ok"] is False
        assert r["nivel"] == "warn"

    def test_pressao_alta_vira_crit(self) -> None:
        mem = {
            "usado_pct": 70.0, "disponivel_pct": 30.0,
            "disponivel_kb": 2400000, "total_kb": 8033460,
            "swap_usado_pct": 10.0,
        }
        r = avaliar_memoria(mem, {"avg10": 55.0})
        assert r["ok"] is False
        assert r["nivel"] == "crit"

    def test_memoria_indisponivel_nao_alerta(self) -> None:
        r = avaliar_memoria(None)
        assert r["ok"] is True
        assert "indisponível" in r["detail"]


class TestDiscos:
    LINHAS = (
        "xhci_hcd 0000:00:14.0: ERROR Transfer event for disabled endpoint slot 4 ep 4\n"
        "device offline error, dev sdc, sector 0 op 0x1:(WRITE) flags 0x800\n"
        "EXT4-fs (sdc1): shut down requested (2)\n"
        "Aborting journal on device sdc1-8.\n"
        "Buffer I/O error on dev sdc1, logical block 121667584, lost sync page write\n"
        "usb 1-8: USB disconnect, device number 9\n"
    )

    def test_extrai_eventos_de_disco(self) -> None:
        eventos = extrair_eventos(self.LINHAS)
        assert eventos is not None
        assert {e["dev"] for e in eventos} == {"sdc"}
        assert "offline" in {e["tipo"] for e in eventos}
        assert "journal" in {e["tipo"] for e in eventos}
        # USB disconnect genérico (webcam/bluetooth) NÃO é evento de disco.
        assert len(eventos) == 4

    def test_journal_ilegivel_nao_vira_evento(self) -> None:
        assert extrair_eventos(None) is None

    def test_sem_eventos_fica_verde(self) -> None:
        r = resumo_discos([])
        assert r["ok"] is True
        assert "nenhuma queda" in r["detail"]

    def test_journal_indisponivel_fica_verde(self) -> None:
        r = resumo_discos(None)
        assert r["ok"] is True
        assert "indisponível" in r["detail"]

    def test_journal_abortado_vira_crit_com_montagem(self, monkeypatch) -> None:
        monkeypatch.setattr(saude_host, "_montagens", lambda *a, **k: {"sdc": "/home/alex/Arquivos"})
        eventos = extrair_eventos(self.LINHAS)
        r = resumo_discos(eventos)
        assert r["ok"] is False
        assert r["nivel"] == "crit"
        assert r["discos"][0]["dev"] == "sdc"
        assert "/home/alex/Arquivos" in r["detail"]

    def test_um_io_isolado_vira_warn(self) -> None:
        eventos = extrair_eventos("I/O error, dev sdb, sector 42\n")
        r = resumo_discos(eventos)
        assert r["ok"] is False
        assert r["nivel"] == "warn"

    # Linhas REAIS do boot de 06/12/2026 (112 eventos no sdb1, 11:23-16:11).
    # Os padrões antigos só reconheciam `device offline` e `Buffer I/O error`:
    # as 97 linhas `EXT4-fs warning (device sdb1) ... error -5 reading
    # directory block` e a de `JBD2: I/O error when updating journal
    # superblock` não geravam evento nenhum — 98 de 112 erros invisíveis.
    LINHAS_EIO_06_12 = (
        "sd 4:0:0:0: [sdb] Synchronize Cache(10) failed: Result: "
        "hostbyte=DID_ERROR driverbyte=DRIVER_OK\n"
        "device offline error, dev sdb, sector 2048 op 0x1:(WRITE) flags 0x0\n"
        "Buffer I/O error on dev sdb1, logical block 121667584, lost sync page write\n"
        "JBD2: I/O error when updating journal superblock for sdb1-8.\n"
        "EXT4-fs warning (device sdb1): htree_dirblock_to_tree:1083: "
        "inode #28049411: lblock 0: comm php: error -5 reading directory block\n"
        "usb 1-8: USB disconnect, device number 9\n"
    )

    def test_eio_do_boot_de_06_12_e_detectado(self) -> None:
        eventos = extrair_eventos(self.LINHAS_EIO_06_12)
        assert eventos is not None
        assert {e["dev"] for e in eventos} == {"sdb"}
        tipos = {e["tipo"] for e in eventos}
        # offline + io + journal (JBD2) + ext4 (error -5 lendo diretório).
        assert tipos == {"offline", "io", "journal", "ext4"}
        # USB disconnect genérico segue fora.
        assert len(eventos) == 4

    def test_eio_do_06_12_vira_crit(self) -> None:
        eventos = extrair_eventos(self.LINHAS_EIO_06_12)
        r = resumo_discos(eventos)
        assert r["ok"] is False
        assert r["nivel"] == "crit"
        assert r["discos"][0]["dev"] == "sdb"
        assert r["discos"][0]["grave"] is True

    def test_ext4_error_unico_ja_e_grave(self) -> None:
        eventos = extrair_eventos(
            "EXT4-fs error (device sdb1): ext4_lookup:1815: inode #2: "
            "comm find: deleted inode referenced: 42\n"
        )
        r = resumo_discos(eventos)
        assert r["nivel"] == "crit"


class TestEventosCache:
    def test_falha_do_journalctl_devolve_none(self) -> None:
        chamadas = []

        def fake(args):
            chamadas.append(args)
            return None

        assert eventos_recentes(executar=fake, ttl_s=0) is None
        assert chamadas and chamadas[0][0] == "journalctl"

    def test_cache_evita_nova_varredura(self) -> None:
        chamadas = []
        saida = "device offline error, dev sdc, sector 0\n"

        def fake(args):
            chamadas.append(args)
            return saida

        saude_host.limpar_cache()
        primeiro = eventos_recentes(executar=fake, ttl_s=60)
        segundo = eventos_recentes(executar=fake, ttl_s=60)
        assert primeiro is not None and segundo is not None
        assert len(chamadas) == 1
        # Cópia: mexer no resultado não corrompe o cache.
        segundo.append({"dev": "sdz", "tipo": "io", "linha": ""})
        assert len(eventos_recentes(executar=fake, ttl_s=60)) == 1
        saude_host.limpar_cache()

    def test_ttl_zero_forca_nova_varredura(self) -> None:
        chamadas = []

        def fake(args):
            chamadas.append(args)
            return ""

        saude_host.limpar_cache()
        eventos_recentes(executar=fake, ttl_s=0)
        eventos_recentes(executar=fake, ttl_s=0)
        assert len(chamadas) == 2


class TestSondasNotifier:
    def _notifier(self):
        # As sondas só usam o módulo; um objeto vazio basta.
        return object()

    def test_memoria_verde_e_ok(self, monkeypatch) -> None:
        monkeypatch.setattr(
            saude_host, "resumo_memoria",
            lambda: {"ok": True, "nivel": "ok", "detail": "RAM 51% usada"},
        )
        r = _check_memoria(self._notifier())
        assert r.ok is True
        assert r.source == "memoria"

    def test_memoria_sob_pressao_espera_120s(self, monkeypatch) -> None:
        monkeypatch.setattr(
            saude_host, "resumo_memoria",
            lambda: {"ok": False, "nivel": "crit", "detail": "RAM 97% usada"},
        )
        r = _check_memoria(self._notifier())
        assert r.ok is False
        assert r.severity == SEVERITY_CRIT
        assert r.key == "memoria:pressao"
        assert r.emit_after_s == 120.0

    def test_disco_grave_vira_alerta_por_dispositivo(self, monkeypatch) -> None:
        monkeypatch.setattr(
            saude_host, "resumo_discos",
            lambda: {
                "ok": False,
                "nivel": "crit",
                "detail": "x",
                "discos": [
                    {"dev": "sdc", "montagem": "/home/alex/Arquivos", "n": 4,
                     "tipos": ["ext4", "journal", "offline"], "grave": True},
                ],
            },
        )
        resultados = _check_discos_usb(self._notifier())
        assert len(resultados) == 1
        alerta = resultados[0]
        assert alerta.ok is False
        assert alerta.severity == SEVERITY_CRIT
        assert alerta.key == "disco:usb:sdc"
        assert "/home/alex/Arquivos" in alerta.detail
        assert "backup" in alerta.detail

    def test_disco_isolado_vira_warn(self, monkeypatch) -> None:
        monkeypatch.setattr(
            saude_host, "resumo_discos",
            lambda: {
                "ok": False, "nivel": "warn", "detail": "x",
                "discos": [{"dev": "sdb", "montagem": "", "n": 1,
                            "tipos": ["io"], "grave": False}],
            },
        )
        resultado = _check_discos_usb(self._notifier())[0]
        assert resultado.severity == SEVERITY_WARN

    def test_disco_ok_nao_alerta(self, monkeypatch) -> None:
        monkeypatch.setattr(
            saude_host, "resumo_discos",
            lambda: {"ok": True, "nivel": "ok", "detail": "sem quedas", "discos": []},
        )
        resultado = _check_discos_usb(self._notifier())[0]
        assert resultado.ok is True
        assert resultado.source == "discos_usb"


class TestJournalDecodificacao:
    """O journal do kernel pode ter bytes que não são UTF-8 válido.

    Em 07/12/2026 o check `discos_usb` falhava a cada minuto com
    `'utf-8' codec can't decode byte 0xe3` porque `_executar_journal` usava
    `text=True`. Byte inválido não pode derrubar a medição inteira.
    """

    def test_byte_invalido_nao_derruba_a_leitura(self) -> None:
        import sys

        saida = saude_host._executar_journal([
            sys.executable, "-c",
            "import sys; sys.stdout.buffer.write(b'I/O error, dev sdc, '"
            " + bytes([227, 10]))",
        ])
        assert saida is not None
        assert "I/O error, dev sdc" in saida
        assert isinstance(saida, str)
