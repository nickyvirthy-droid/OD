"""Testes do vigia do servidor que roda no Raspberry Pi (tools/monitor/vigia_pi.py)."""
import importlib.util
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def _carregar():
    caminho = RAIZ / "tools" / "monitor" / "vigia_pi.py"
    spec = importlib.util.spec_from_file_location("vigia_pi", caminho)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


vigia_pi = _carregar()


def _novo(estados, tempos):
    envios = []
    estados_iter = iter(estados)
    tempos_iter = iter(tempos)

    v = vigia_pi.Vigia(
        verificar_fn=lambda: next(estados_iter),
        enviar_fn=lambda texto: envios.append(texto),
        relogio=lambda: next(tempos_iter),
        falhas_limite=3,
        repetir_s=1800.0,
        url="http://192.168.0.205:8000/",
        log=lambda *_a: None,
    )
    return v, envios


def test_servidor_ok_nao_envia_nada():
    v, envios = _novo([True, True], [0.0, 60.0])
    assert v.passo() == "ok"
    assert v.passo() == "ok"
    assert envios == []


def test_tres_falhas_seguidas_alertam_uma_vez():
    v, envios = _novo([False, False, False, False], [0.0, 60.0, 120.0, 180.0])
    assert v.passo() == "falha"
    assert v.passo() == "falha"
    assert envios == []
    assert v.passo() == "alerta"
    assert len(envios) == 1 and "nao respondeu em 3" in envios[0]
    # ainda fora, sem passar o intervalo de repetição: não repete
    assert v.passo() == "falha"
    assert len(envios) == 1


def test_repeticao_do_alerta_respeita_intervalo():
    v, envios = _novo([False] * 5, [0.0, 0.0, 0.0, 1800.0, 3600.0])
    assert v.passo() == "falha"
    assert v.passo() == "falha"
    assert v.passo() == "alerta"
    assert v.passo() == "alerta"  # 1800s depois do primeiro aviso
    assert v.passo() == "alerta"  # 3600s depois
    assert len(envios) == 3


def test_volta_avisa_com_duracao():
    v, envios = _novo([False, False, False, True], [0.0, 60.0, 120.0, 240.0])
    v.passo()
    v.passo()
    v.passo()
    assert v.passo() == "ok"
    assert len(envios) == 2
    assert "voltou" in envios[-1] and "~4 min" in envios[-1]
    assert v.falhas == 0 and v.desde is None


def test_queda_curta_sem_aviso():
    v, envios = _novo([False, False, True], [0.0, 60.0, 120.0])
    assert v.passo() == "falha"
    assert v.passo() == "falha"
    assert v.passo() == "ok"
    assert envios == []


def test_formatar_queda_e_volta():
    assert "3 tentativas" in vigia_pi.formatar_queda("http://x/", 3)
    assert "voltou" in vigia_pi.formatar_volta("http://x/", 90)
    assert "~1 min" in vigia_pi.formatar_volta("http://x/", 20)
