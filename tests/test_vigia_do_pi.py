"""Testes do vigia do Raspberry Pi que roda no servidor (tools/monitor/vigia_do_pi.py)."""
import importlib.util
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def _carregar(nome, rel):
    caminho = RAIZ / rel
    spec = importlib.util.spec_from_file_location(nome, caminho)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


vigia = _carregar("vigia_do_pi", "tools/monitor/vigia_do_pi.py")
backup = _carregar("backup_para_pi", "tools/backup_para_pi.py")


def _novo(estados, tempos):
    envios = []
    e, t = iter(estados), iter(tempos)
    v = vigia.VigiaPi(
        verificar_fn=lambda: next(e),
        enviar_fn=lambda texto: envios.append(texto),
        alvo="192.168.0.210,192.168.0.211",
        relogio=lambda: next(t),
        falhas_limite=3,
        repetir_s=3600.0,
        log=lambda *_a: None,
    )
    return v, envios


def test_pi_ok_nao_envia():
    v, envios = _novo([True, True], [0.0, 300.0])
    assert v.passo() == "ok" and v.passo() == "ok"
    assert envios == []


def test_tres_falhas_alertam_uma_vez():
    v, envios = _novo([False, False, False, False], [0.0, 300.0, 600.0, 900.0])
    assert v.passo() == "falha"
    assert v.passo() == "falha"
    assert envios == []
    assert v.passo() == "alerta"
    assert len(envios) == 1 and "Pi" in envios[0] and "3 tentativas" in envios[0]
    assert v.passo() == "falha"
    assert len(envios) == 1


def test_repeticao_e_volta():
    v, envios = _novo([False] * 4 + [True], [0.0, 300.0, 600.0, 4200.0, 4500.0])
    v.passo(); v.passo(); v.passo()  # alerta as 600s
    assert v.passo() == "alerta"  # 4200 - 600 = 3600s
    assert v.passo() == "ok"
    assert len(envios) == 3
    assert "voltou" in envios[-1] and "~75 min" in envios[-1]


def test_queda_curta_sem_aviso():
    v, envios = _novo([False, False, True], [0.0, 300.0, 600.0])
    assert v.passo() == "falha"
    assert v.passo() == "falha"
    assert v.passo() == "ok"
    assert envios == []


def test_backup_sha256():
    assert backup.sha256_bytes(b"abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_backup_escolhe_ultimo_dump(tmp_path, monkeypatch):
    d = tmp_path / "data" / "pg_dumps"
    d.mkdir(parents=True)
    for nome in ("od-2026-12-18_0250.sql.gz", "od-2026-12-20_0250.sql.gz", "outro.txt"):
        (d / nome).write_bytes(b"x")
    monkeypatch.setattr(backup, "RAIZ", tmp_path)
    ultimo = backup.coletar_ultimo_dump()
    assert ultimo is not None and ultimo.name == "od-2026-12-20_0250.sql.gz"


def test_backup_confere_sha256(monkeypatch):
    chamadas = []

    class R:
        def __init__(self, rc, out=b"", err=b""):
            self.returncode, self.stdout, self.stderr = rc, out, err

    def fake_ssh(ip, comando, entrada=None, timeout=120):
        chamadas.append(comando)
        if "sha256sum" in comando:
            return R(0, out=b"0" * 64 + b"\n")
        return R(0, out=b"")

    monkeypatch.setattr(backup, "_ssh", fake_ssh)
    ok, detalhe = backup.enviar("1.2.3.4", "env", "env-x", b"dados", 14)
    assert not ok and "sha256 diferente" in detalhe
