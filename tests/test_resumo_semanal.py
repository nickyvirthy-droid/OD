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


def test_env_inexistente_vira_dicionario_vazio(tmp_path: Path):
    """Sem `.env` o resumo não pode quebrar — devolve `{}` e segue."""
    assert rs.carregar_env(tmp_path / "nao_existe.env") == {}


def test_coletar_junta_tudo_best_effort(monkeypatch, tmp_path: Path):
    """`coletar` é a coluna vertebral do resumo: cada fonte é substituível
    e isolada — git/systemctl/saúde/migração/disco falhando, o resto entra.

    Coberto em 14/12 junto com o fechamento da pendência nº 15 (CI):
    era a maior ilha de linhas sem teste do arquivo (57% de cobertura)."""
    def falso_git(*args, **kwargs):
        if args and args[0] == "rev-parse":
            return "abc1234"          # HEAD e origin/master iguais
        if args and args[0] == "status":
            return " M site/od-nav.js"
        if args and args[0] == "log":
            return "abc1234 commit um\nabc5678 commit dois"
        return ""

    monkeypatch.setattr(rs, "_git", falso_git)
    monkeypatch.setattr(rs, "_systemctl", lambda *a: "active")
    monkeypatch.setattr(rs, "_uptime", lambda: "2d 3h")
    monkeypatch.setattr(rs, "_saude", lambda env: "up (37 checks)")
    monkeypatch.setattr(rs, "_migracao",
                        lambda: {"prontos": 481, "pendentes": "0"})
    monkeypatch.setattr(rs, "DISCOS", {"MIDIA": tmp_path})

    dados = rs.coletar(env={"OD_VERSION": "9.9.9"})

    assert dados["versao"] == "9.9.9"
    assert dados["head"] == "abc1234"
    assert dados["remoto"] == "abc1234"
    assert dados["publicado"] is True
    assert dados["sujeira"] == 1
    assert dados["core_ativo"] is True
    assert dados["uptime"] == "2d 3h"
    assert dados["saude"] == "up (37 checks)"
    assert dados["migracao"] == {"prontos": 481, "pendentes": "0"}
    assert "MIDIA" in dados["discos"]
    assert dados["commits_semana"] == 2
    assert len(dados["ultimos_commits"]) == 2
    assert isinstance(dados["pendencias"], list)
    assert isinstance(dados["proximo"], str)
    # o texto monta a partir do coletado, sem KeyError
    assert "Sync semanal OD" in rs.montar_texto(dados)


def test_coletar_disco_fora_do_ar_nao_derruba_o_resumo(monkeypatch,
                                                       tmp_path: Path):
    """Caminho de disco inexistente (ex.: HD desligado) vira 'fora do ar'."""
    monkeypatch.setattr(rs, "_git", lambda *a, **k: "")
    monkeypatch.setattr(rs, "_systemctl", lambda *a: "")
    monkeypatch.setattr(rs, "DISCOS", {"MIDIA": tmp_path / "nao_monta"})

    dados = rs.coletar(env={})

    assert dados["discos"]["MIDIA"] == "fora do ar"
    assert dados["discos_livres_g"]["MIDIA"] == 0.0
    assert dados["publicado"] is False   # git devolveu vazio
    assert dados["core_ativo"] is False


def test_env_do_dotenv_lido_como_no_launcher(tmp_path: Path):
    arq = tmp_path / ".env"
    arq.write_text(
        "# comentário\nOD_VERSION=9.9.9\n\nTELEGRAM_BOT_TOKEN=\"abc:123\"\n",
        encoding="utf-8",
    )

    env = rs.carregar_env(arq)

    assert env["OD_VERSION"] == "9.9.9"
    assert env["TELEGRAM_BOT_TOKEN"] == "abc:123"  # aspas fora


def _saudavel(agora: datetime) -> dict:
    from datetime import timedelta

    return {
        "quando": agora,
        "versao": "1.48.1",
        "head": "720e42a",
        "remoto": "720e42a",
        "publicado": True,
        "sujeira": 0,
        "core_ativo": True,
        "uptime": "2d 3h",
        "saude": "up (37 checks)",
        "migracao": {
            "prontos": 324,
            "pendentes": "158",
            "ultimo_registro": agora - timedelta(minutes=32),
            "destino_livre_g": 418.0,
        },
        "discos": {"MIDIA": "418 G livres (49% usado)"},
        "discos_livres_g": {"MIDIA": 418.0},
        "discos_pct_livre": {"MIDIA": 45.7},
        "commits_semana": 1,
        "ultimos_commits": [],
        "pendencias": ["Bluetooth"],
        "proximo": "",
    }


def test_semana_sa_nao_gera_alerta_nenhum():
    from datetime import datetime

    agora = datetime(2026, 12, 13, 20, 0)

    assert rs.avaliar_alertas(_saudavel(agora), agora=agora) == []


def test_pendencias_no_todo_nao_sao_anomalia():
    from datetime import datetime

    agora = datetime(2026, 12, 13, 20, 0)
    dados = _saudavel(agora)
    dados["pendencias"] = [f"Item {i}" for i in range(30)]

    assert rs.avaliar_alertas(dados, agora=agora) == []


def test_cada_defeito_vira_um_alerta():
    from datetime import datetime, timedelta

    agora = datetime(2026, 12, 13, 20, 0)
    dados = _saudavel(agora)
    dados.update({
        "head": "abc1234", "remoto": "720e42a", "sujeira": 3,
        "core_ativo": False, "saude": "parado",
        "discos_livres_g": {"Arquivos": 72.0},
        "discos_pct_livre": {"Arquivos": 7.9},
        "migracao": {
            "pendentes": "158",
            "ultimo_registro": agora - timedelta(hours=30),
            "destino_livre_g": 4.0,
        },
    })

    alertas = rs.avaliar_alertas(dados, agora=agora)
    texto = " | ".join(alertas)

    assert "commit abc1234 não publicado" in texto
    assert "árvore suja: 3" in texto
    assert "od-core parado" in texto
    assert "disco Arquivos apertado" in texto
    assert "destino da migração com 4 G" in texto
    assert "migração parada há 30 h" in texto


def test_texto_de_alerta_abre_com_o_aviso():
    from datetime import datetime, timedelta

    agora = datetime(2026, 12, 13, 20, 0)
    dados = _saudavel(agora)
    dados["alertas"] = rs.avaliar_alertas(
        {**dados, "core_ativo": False, "saude": "parado"}, agora=agora
    )

    texto = rs.montar_texto(dados)

    assert texto.startswith("⚠️ Sync semanal OD — 13/12/2026: 1 coisa(s) fora do normal")
    assert "• od-core parado" in texto
    assert "Responda aqui o que priorizar" in texto


def test_main_fica_calado_quando_esta_tudo_normal(monkeypatch, capsys):
    from datetime import datetime

    agora = datetime(2026, 12, 13, 20, 0)
    enviados: list[str] = []
    monkeypatch.setattr(rs, "coletar", lambda env=None: _saudavel(agora))
    monkeypatch.setattr(rs, "montar_telegram", lambda env: enviados.append)

    assert rs.main([]) == 0
    assert enviados == []
    assert "nada fora do normal, sem aviso" in capsys.readouterr().out


def test_main_avisa_quando_ha_anomalia(monkeypatch, capsys):
    from datetime import datetime

    agora = datetime(2026, 12, 13, 20, 0)
    dados = _saudavel(agora)
    dados["core_ativo"] = False
    dados["saude"] = "parado"
    enviados: list[str] = []
    monkeypatch.setattr(rs, "coletar", lambda env=None: dados)
    monkeypatch.setattr(rs, "montar_telegram", lambda env: enviados.append)

    assert rs.main([]) == 0
    assert len(enviados) == 1
    assert "od-core parado" in enviados[0]


def test_main_sempre_manda_mesmo_sem_alerta(monkeypatch):
    from datetime import datetime

    agora = datetime(2026, 12, 13, 20, 0)
    enviados: list[str] = []
    monkeypatch.setattr(rs, "coletar", lambda env=None: _saudavel(agora))
    monkeypatch.setattr(rs, "montar_telegram", lambda env: enviados.append)

    assert rs.main(["--sempre"]) == 0
    assert len(enviados) == 1
    assert enviados[0].startswith("📅 Sync semanal OD")
