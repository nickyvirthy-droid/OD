"""Atualizador do acervo: ordem das etapas, cache de letras e limites."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from tools import atualizar_acervo as aa


def test_rodar_tudo_desligado_nao_chama_nada(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("etapa não devia rodar")

    monkeypatch.setattr(aa, "_rodar_filho", boom)
    monkeypatch.setattr(aa, "aquecer_letras", boom)

    saida = aa.rodar(enriquecer=False, classificar=False,
                     ressincronizar=False, letras=False)
    assert saida == {"ok": True}


def test_rodar_segue_a_ordem_e_repassa_limite(monkeypatch):
    ordem = []

    def filho(codigo, limite, timeout):
        ordem.append("enriquecer" if codigo is aa._ENRIQUECER else "classificar")
        return {"enriquecidas": limite}

    monkeypatch.setattr(aa, "_rodar_filho", filho)
    monkeypatch.setattr(aa, "aquecer_letras",
                        lambda limite: ordem.append("letras") or {"tentadas": limite})
    from integrations import radio_cantores as rc

    monkeypatch.setattr(rc, "_ressincronizar",
                        lambda: ordem.append("sync") or True)

    saida = aa.rodar(limite=7, letras=True, letras_limite=3)
    assert ordem == ["enriquecer", "classificar", "sync", "letras"]
    assert saida["enriquecer"] == {"enriquecidas": 7}
    assert saida["sync"] is True
    assert saida["letras"] == {"tentadas": 3}


def test_filho_sem_venv_do_acervo_devolve_erro(monkeypatch):
    monkeypatch.setattr(aa, "VENV_ACERVO", Path("/nao/existe/python"))
    assert "erro" in aa._rodar_filho("print(1)", 1, timeout=5)


def test_filho_le_resultado_do_stdout(monkeypatch, tmp_path):
    # BASE_MUSICAS vira cwd do filho — em checkout limpo (CI) o caminho
    # real /home/alex/Midia/musicas não existe e o subprocess levanta
    # FileNotFoundError antes de rodar o falso python.
    monkeypatch.setattr(aa, "BASE_MUSICAS", tmp_path)
    falso = tmp_path / "python"
    falso.write_text("#!/bin/sh\necho 'RESULTADO:{\"enriquecidas\": 2}'\n")
    falso.chmod(0o755)
    monkeypatch.setattr(aa, "VENV_ACERVO", falso)
    assert aa._rodar_filho("x", 1, timeout=10) == {"enriquecidas": 2}


def test_filho_sem_resultado_vira_erro(monkeypatch, tmp_path):
    # Mesmo cwd do teste acima: sem isto o FileNotFoundError do cwd
    # ausente faz o teste PASSAR pelo motivo errado ("erro" no dict).
    monkeypatch.setattr(aa, "BASE_MUSICAS", tmp_path)
    falso = tmp_path / "python"
    falso.write_text("#!/bin/sh\nexit 0\n")
    falso.chmod(0o755)
    monkeypatch.setattr(aa, "VENV_ACERVO", falso)
    assert "erro" in aa._rodar_filho("x", 1, timeout=10)


def test_listar_acervo_sem_banco_e_lista_vazia(monkeypatch, tmp_path):
    monkeypatch.setattr(aa, "BASE_MUSICAS", tmp_path)
    assert aa._listar_acervo() == []


def test_listar_acervo_le_artista_e_titulo(monkeypatch, tmp_path):
    banco = tmp_path / "acervo.db"
    conexao = sqlite3.connect(banco)
    conexao.execute("create table musicas (artista text, titulo text)")
    conexao.execute("insert into musicas values ('Raul Seixas', 'Gita')")
    conexao.commit()
    conexao.close()
    monkeypatch.setattr(aa, "BASE_MUSICAS", tmp_path)
    assert aa._listar_acervo() == [{"artista": "Raul Seixas", "titulo": "Gita"}]


def test_aquecer_letras_pula_quem_ja_tem_e_respeita_limite(monkeypatch):
    from integrations import radio_pro as rp

    chamadas = []
    monkeypatch.setattr(aa, "_listar_acervo", lambda: [
        {"artista": "A", "titulo": "Ja Tem"},
        {"artista": "B", "titulo": "Falta 1"},
        {"artista": "C", "titulo": "Falta 2"},
        {"artista": "D", "titulo": "Falta 3"},
    ])
    monkeypatch.setattr(rp, "_le_cache", lambda cache: {
        f"{rp._sem_acento('A')}|{rp._sem_acento('Ja Tem')}":
            {"letra": "sol", "em": 0, "fonte": "lrclib"}})

    def letra(artista, titulo):
        chamadas.append((artista, titulo))
        return {"ok": True, "letra": "..."}

    monkeypatch.setattr(rp, "letra_da_musica", letra)

    saida = aa.aquecer_letras(limite=2)
    assert [c[0] for c in chamadas] == ["B", "C"]
    assert saida == {"tentadas": 2, "achadas": 2, "faltando": 0}


def test_aquecer_letras_conta_nao_encontradas(monkeypatch):
    from integrations import radio_pro as rp

    monkeypatch.setattr(aa, "_listar_acervo",
                        lambda: [{"artista": "X", "titulo": "Y"}])
    monkeypatch.setattr(rp, "_le_cache", lambda cache: {})
    monkeypatch.setattr(rp, "letra_da_musica",
                        lambda a, t: {"ok": False, "motivo": "nao_encontrada"})
    assert aa.aquecer_letras(limite=5) == {"tentadas": 1, "achadas": 0,
                                           "faltando": 1}


def test_aquecer_letras_nao_quebra_com_excecao(monkeypatch):
    from integrations import radio_pro as rp

    monkeypatch.setattr(aa, "_listar_acervo",
                        lambda: [{"artista": "X", "titulo": "Y"}])
    monkeypatch.setattr(rp, "_le_cache", lambda cache: {})

    def explode(a, t):
        raise RuntimeError("rede caiu")

    monkeypatch.setattr(rp, "letra_da_musica", explode)
    assert aa.aquecer_letras(limite=5) == {"tentadas": 1, "achadas": 0,
                                           "faltando": 1}


def test_main_json_imprime_o_resultado(monkeypatch, capsys):
    monkeypatch.setattr(aa, "rodar", lambda **k: {"ok": True, "sync": True})
    assert aa.main(["--json", "--sem-letras"]) == 0
    assert json.loads(capsys.readouterr().out) == {"ok": True, "sync": True}


@pytest.mark.parametrize("flag,chave", [
    ("--sem-letras", "letras"),
    ("--sem-enriquecer", "enriquecer"),
    ("--sem-classificar", "classificar"),
    ("--sem-sync", "ressincronizar"),
])
def test_main_repassa_os_flags(monkeypatch, flag, chave):
    visto = {}
    monkeypatch.setattr(aa, "rodar", lambda **k: visto.update(k) or {"ok": True})
    assert aa.main([flag]) == 0
    assert visto[chave] is False
