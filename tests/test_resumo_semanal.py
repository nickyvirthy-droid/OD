"""Resumo semanal (item 3 do TODO): o que o dono recebe todo domingo.

O valor aqui é a linha ser VERDADEIRA: título do TODO sem markdown, árvore
suja contada, `publicado` só quando o HEAD é o do origin, e o texto curto o
bastante para caber na notificação.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from tools import resumo_semanal as rs


TODO_FALSO = """# TODO

- [x] Item já feito — 01/01
- [ ] **Bluetooth: pareamento falha** com `AuthenticationFailed` — desde 11/11
- [ ] Energia:
      nobreak 1.500 VA com 30 min de autonomia
- [ ] Inventário, próximo passo: comprar cabos
- [ ] Sem data nem travessão
"""


def test_titulos_abertos_sem_markdown_e_na_ordem():
    itens = rs._pendentes_do_todo(TODO_FALSO)

    assert len(itens) == 4  # o [x] não entra
    assert itens[0].startswith("Bluetooth: pareamento falha")
    assert "**" not in itens[0]
    assert itens[1] == "Energia: nobreak 1.500 VA com 30 min de autonomia"
    assert itens[2] == "Inventário, próximo passo: comprar cabos"


def test_titulo_que_termina_em_dois_pontos_junta_a_linha_seguinte():
    assert rs._limpar_titulo("**Energia:**") == "Energia:"
    assert rs._pendentes_do_todo("- [ ] Energia:\n\n      nobreak\n") == [
        "Energia: nobreak"
    ]


def test_texto_traz_publicacao_saude_e_pendencias():
    dados = {
        "quando": datetime(2026, 12, 13, 20, 0),
        "versao": "1.48.1",
        "head": "4f0ebfe",
        "remoto": "4f0ebfe",
        "publicado": True,
        "sujeira": 0,
        "core_ativo": True,
        "uptime": "2d 3h",
        "saude": "up (37 checks)",
        "migracao": {"prontos": 324, "pendentes": "158"},
        "discos": {"MIDIA": "418 G livres (49% usado)"},
        "commits_semana": 71,
        "ultimos_commits": ["4f0ebfe Um commit"],
        "pendencias": ["Bluetooth"],
        "proximo": "nº 3 sync semanal",
    }

    texto = rs.montar_texto(dados)

    assert "Sync semanal OD — 13/12/2026" in texto
    assert "HEAD 4f0ebfe publicado, árvore limpa" in texto
    assert "od-core: ativo (uptime 2d 3h) · /health up (37 checks)" in texto
    assert "324 prontos · 158 pendentes" in texto
    assert "Pendências abertas no TODO: 1" in texto
    assert "Responda aqui o que priorizar nesta semana." in texto


def test_head_fora_do_origin_aparece_como_nao_publicado():
    dados = {
        "versao": "1.48.1", "head": "abc1234", "remoto": "4f0ebfe",
        "publicado": False, "sujeira": 2, "core_ativo": False,
        "uptime": "?", "saude": "parado", "migracao": {}, "discos": {},
        "commits_semana": 0, "ultimos_commits": [], "pendencias": [],
        "proximo": "",
    }

    texto = rs.montar_texto(dados)

    assert "NÃO publicado (origin 4f0ebfe)" in texto
    assert "árvore com 2 arquivo(s) alterado(s)" in texto
    assert "od-core: PARADO" in texto


def test_lista_longa_e_cortada_em_oito():
    dados = {
        "pendencias": [f"Item {i}" for i in range(11)],
        "quando": datetime(2026, 12, 13, 20, 0),
    }

    texto = rs.montar_texto(dados)

    assert "Pendências abertas no TODO: 11" in texto
    assert "... e mais 3" in texto


def test_env_do_dotenv_lido_como_no_launcher(tmp_path: Path):
    arq = tmp_path / ".env"
    arq.write_text(
        "# comentário\nOD_VERSION=9.9.9\n\nTELEGRAM_BOT_TOKEN=\"abc:123\"\n",
        encoding="utf-8",
    )

    env = rs.carregar_env(arq)

    assert env["OD_VERSION"] == "9.9.9"
    assert env["TELEGRAM_BOT_TOKEN"] == "abc:123"  # aspas fora
