"""Verificador de restauração do Postgres — teste da contagem do dump.

A contagem por bloco COPY é a régua de fidelidade: se ela errar, o
verificador aprova um restore incompleto (ou reprova um bom). Por isso é
testada com um dump pequeno e determinístico, sem precisar de PostgreSQL.
"""

from __future__ import annotations

import gzip
from pathlib import Path

import pytest

from tools.testar_restauracao_pg import contar_linhas_do_dump


def _dump(tmp_path: Path, corpo: str) -> Path:
    caminho = tmp_path / "od-teste.sql.gz"
    with gzip.open(caminho, "wt", encoding="utf-8") as fh:
        fh.write(corpo)
    return caminho


def test_conta_linhas_de_cada_bloco_copy(tmp_path: Path) -> None:
    dump = _dump(tmp_path, "\n".join([
        "--",
        "-- PostgreSQL database dump",
        "--",
        "COPY public.llm_cache (id, prompt) FROM stdin;",
        "1\tbom dia",
        "2\tboa noite",
        "\\.",
        "COPY public.conversation_messages (id) FROM stdin;",
        "10",
        "\\.",
    ]))
    assert contar_linhas_do_dump(dump) == {
        "public.llm_cache": 2,
        "public.conversation_messages": 1,
    }


def test_tabela_vazia_conta_zero_e_nao_some(tmp_path: Path) -> None:
    dump = _dump(tmp_path, "\n".join([
        "COPY public.vazia (id) FROM stdin;",
        "\\.",
        "COPY public.cheia (id) FROM stdin;",
        "1",
        "\\.",
    ]))
    assert contar_linhas_do_dump(dump) == {"public.vazia": 0, "public.cheia": 1}


def test_chave_carrega_o_schema_do_copy(tmp_path: Path) -> None:
    """Regressão do bug de 20/12: o dump tem auxiliar/biblia/exames/
    juridico desde a importação de 19/12. Sem o schema na chave, a
    consulta `from "sexo"` falha no restaurado e o verificador reprova
    um restore bom ("não existe no restaurado" × 66 tabelas)."""
    dump = _dump(tmp_path, "\n".join([
        "COPY public.pessoas (id) FROM stdin;",
        "95",
        "\\.",
        "COPY auxiliar.sexo (id) FROM stdin;",
        "1",
        "2",
        "\\.",
        "COPY juridico.fone (id) FROM stdin;",
        "\\.",
    ]))
    assert contar_linhas_do_dump(dump) == {
        "public.pessoas": 1,
        "auxiliar.sexo": 2,
        "juridico.fone": 0,
    }


def test_linha_fora_de_bloco_copy_nao_conta(tmp_path: Path) -> None:
    dump = _dump(tmp_path, "\n".join([
        "-- COPY public.comentario (id) FROM stdin;",
        "SELECT 1;",
        "COPY public.real (id) FROM stdin;",
        "7",
        "\\.",
        "ALTER TABLE public.real OWNER TO od;",
    ]))
    assert contar_linhas_do_dump(dump) == {"public.real": 1}


@pytest.mark.parametrize("nome", ["od-2026-11-19_0250.sql.gz"])
def test_dump_real_conta_todas_as_tabelas(nome: str) -> None:
    """O dump real (se presente) tem as 14 tabelas do banco `od`."""
    caminho = Path("data/pg_dumps") / nome
    if not caminho.is_file():
        pytest.skip("dump real ausente nesta máquina")
    contagem = contar_linhas_do_dump(caminho)
    assert len(contagem) == 14
    assert contagem["public.llm_cache"] > 0


def test_dump_corrompido_e_recusado_com_mensagem_clara(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Gzip inválido não pode virar traceback: o aviso diz o que houve."""
    ruins = tmp_path / "od-corrompido.sql.gz"
    ruins.write_bytes(b"isto nao e um gzip")
    from tools.testar_restauracao_pg import main

    assert main(["--dump", str(ruins)]) == 1
    saida = capsys.readouterr().out
    assert "FALHA: dump ilegível" in saida
    assert str(ruins) in saida


def test_rodar_verificador_repassa_o_dump(monkeypatch, tmp_path: Path) -> None:
    """`--dump` do runner chega ao verificador (teste de falha controlada)."""
    from runtime import verificar_restauracao_pg as v

    capturado: dict = {}

    class Resultado:
        returncode = 0
        stdout = "ok"
        stderr = ""

    def falso_run(comando, **kwargs):
        capturado["comando"] = comando
        return Resultado()

    monkeypatch.setattr(v.subprocess, "run", falso_run)
    codigo, saida = v.rodar_verificador(str(tmp_path / "x.sql.gz"))
    assert codigo == 0 and saida == "ok"
    assert capturado["comando"][-2:] == ["--dump", str(tmp_path / "x.sql.gz")]


# ---------------------------------------------------------------------------
# Funções de apoio e fluxo completo do verificador (sem PostgreSQL real)
# ---------------------------------------------------------------------------

def test_achar_bin_usa_candidato_ou_path(monkeypatch, tmp_path) -> None:
    import tools.testar_restauracao_pg as t

    candidato = tmp_path / "pg16"
    candidato.mkdir()
    (candidato / "initdb").write_text("", encoding="utf-8")
    monkeypatch.setattr(t, "_CANDIDATOS_PG", (str(candidato),))
    assert t.achar_bin() == str(candidato)

    monkeypatch.setattr(t, "_CANDIDATOS_PG", (str(tmp_path / "nao-existe"),))
    monkeypatch.setattr(t.shutil, "which", lambda nome: str(candidato / "initdb"))
    assert t.achar_bin() == str(candidato)

    monkeypatch.setattr(t.shutil, "which", lambda nome: None)
    with pytest.raises(SystemExit):
        t.achar_bin()


def test_porta_livre_e_uma_porta_valida() -> None:
    import tools.testar_restauracao_pg as t

    porta = t.porta_livre()
    assert 1 <= porta <= 65535


def test_rodar_repassa_errors_replace(monkeypatch) -> None:
    import tools.testar_restauracao_pg as t

    capturado = {}

    class R:
        returncode = 0

    def fake(comando, **kwargs):
        capturado["comando"] = comando
        capturado.update(kwargs)
        return R()

    monkeypatch.setattr(t.subprocess, "run", fake)
    t._rodar(["psql"], input="select 1")
    assert capturado["comando"] == ["psql"]
    assert capturado["errors"] == "replace"
    assert capturado["input"] == "select 1"


def test_gzip_valido_detecta_arquivo_ruim(tmp_path) -> None:
    import tools.testar_restauracao_pg as t

    bom = _dump(tmp_path, "COPY public.t (id) FROM stdin;\n1\n\\.\n")
    assert t._gzip_valido(bom) is True

    ruim = tmp_path / "ruim.gz"
    ruim.write_bytes(b"nao e gzip")
    assert t._gzip_valido(ruim) is False


def test_comparar_lista_tabelas_e_divergencias(monkeypatch) -> None:
    import subprocess

    import tools.testar_restauracao_pg as t

    def fake_rodar(cmd, **kwargs):
        sql = cmd[-1]
        if "pg_tables" in sql:
            return subprocess.CompletedProcess(
                cmd, 0, "public.t1\npublic.t2\n", ""
            )
        if 'from "public"."t1"' in sql:
            valor = "3" if "-d" in cmd and cmd[cmd.index("-d") + 1] == "od" else "2"
            return subprocess.CompletedProcess(cmd, 0, valor + "\n", "")
        return subprocess.CompletedProcess(cmd, 0, "2\n", "")

    monkeypatch.setattr(t, "_rodar", fake_rodar)

    tabelas, divergencias = t.comparar(["psql", "-d", "od"], ["psql", "/tmp"], {})

    assert tabelas == ["public.t1", "public.t2"]
    assert divergencias == ["public.t1: produção=3 restaurada=2"]


class _Resultado:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def _mundo_do_restore(**cfg):
    """Dublê de _rodar para o fluxo inteiro; `cfg` força falhas por etapa."""
    chamadas = []

    def fake(comando, **kwargs):
        chamadas.append(list(comando))
        texto = " ".join(comando)
        if comando[0].endswith("initdb"):
            return _Resultado(cfg.get("initdb_rc", 0), stderr="initdb falhou")
        if comando[0].endswith("pg_ctl"):
            return _Resultado(cfg.get("pgctl_rc", 0), stdout="pg_ctl falhou")
        if "CREATE ROLE" in texto:
            return _Resultado(cfg.get("role_rc", 0))
        if "CREATE DATABASE" in texto:
            return _Resultado(cfg.get("db_rc", 0))
        if "pg_tables" in texto:
            return _Resultado(
                0, stdout="\n".join(cfg.get("tabelas", ["public.t1"]))
            )
        if "-tAc" in comando:
            return _Resultado(
                cfg.get("fidelidade_rc", 0),
                stdout=cfg.get("fidelidade_count", "2") + "\n",
            )
        if "-c" in comando and "count(*)" in texto:
            banco = comando[comando.index("-d") + 1]
            valor = cfg.get("prod_count", "2") if banco == "od" else "2"
            return _Resultado(0, stdout=valor + "\n")
        # restore (stdin) ou stop
        return _Resultado(cfg.get("restore_rc", 0), stderr="restore falhou")

    return fake, chamadas


def _preparar_main(monkeypatch, tmp_path, **cfg):
    import dotenv

    import tools.testar_restauracao_pg as t

    pasta = tmp_path / "data" / "pg_dumps"
    pasta.mkdir(parents=True, exist_ok=True)
    dump = _dump(pasta, "COPY public.t1 (id) FROM stdin;\n1\n2\n\\.\n")
    monkeypatch.setattr(t, "RAIZ", tmp_path)
    monkeypatch.setattr(t, "achar_bin", lambda: "/pg")
    monkeypatch.setattr(t, "porta_livre", lambda: 5544)
    monkeypatch.setattr(t, "tempfile", type("T", (), {"mkdtemp": staticmethod(lambda prefix=None: str(tmp_path / "cluster"))}))
    monkeypatch.setattr(t.time, "sleep", lambda s: None)
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **k: None)
    monkeypatch.setenv("OD_DB_URL", "postgresql://od:senha%40x@127.0.0.1:5432/od")
    fake, chamadas = _mundo_do_restore(**cfg)
    monkeypatch.setattr(t, "_rodar", fake)
    return t, dump, chamadas


def test_main_exige_dump_existente(monkeypatch, tmp_path, capsys) -> None:
    import tools.testar_restauracao_pg as t

    monkeypatch.setattr(t, "RAIZ", tmp_path)
    monkeypatch.setattr(t, "achar_bin", lambda: "/pg")

    assert t.main([]) == 1
    assert "nenhum dump" in capsys.readouterr().out

    (tmp_path / "data" / "pg_dumps").mkdir(parents=True)
    (tmp_path / "data" / "pg_dumps" / "od-ok.sql.gz").write_bytes(b"x")
    assert t.main(["--dump", str(tmp_path / "nao-existe.sql.gz")]) == 1
    assert "dump não existe" in capsys.readouterr().out


def test_main_sem_dsn_nao_cria_cluster(monkeypatch, tmp_path, capsys) -> None:
    t, dump, chamadas = _preparar_main(monkeypatch, tmp_path)
    monkeypatch.delenv("OD_DB_URL", raising=False)

    assert t.main(["--dump", str(dump)]) == 1
    assert "OD_DB_URL ausente" in capsys.readouterr().out
    assert chamadas == []


@pytest.mark.parametrize(
    "cfg, trecho",
    [
        ({"initdb_rc": 1}, "FALHA: initdb"),
        ({"pgctl_rc": 1}, "FALHA: pg_ctl start"),
        ({"role_rc": 1}, "FALHA: criar papel od"),
        ({"db_rc": 1}, "FALHA: criar banco od_restore"),
        ({"restore_rc": 1}, "FALHA: restore de"),
    ],
)
def test_main_falhas_de_etapa(monkeypatch, tmp_path, capsys, cfg, trecho) -> None:
    t, dump, _ = _preparar_main(monkeypatch, tmp_path, **cfg)

    assert t.main(["--dump", str(dump)]) == 1
    assert trecho in capsys.readouterr().out


def test_main_restore_fiel_e_limpa_cluster(monkeypatch, tmp_path, capsys) -> None:
    t, dump, chamadas = _preparar_main(monkeypatch, tmp_path)

    assert t.main(["--dump", str(dump)]) == 0

    saida = capsys.readouterr().out
    assert "RESTORE OK" in saida
    assert "FIDELIDADE OK: 2 linhas em 1 tabelas batem com o dump" in saida
    assert "INFO:" not in saida
    # O cluster sempre é derrubado e apagado no finally.
    assert any(c[0].endswith("pg_ctl") and "stop" in c for c in chamadas)
    assert not (tmp_path / "cluster").exists()


def test_main_reporta_drift_do_banco_vivo(monkeypatch, tmp_path, capsys) -> None:
    t, dump, _ = _preparar_main(monkeypatch, tmp_path, prod_count="3")

    assert t.main(["--dump", str(dump)]) == 0

    assert "INFO: 1 tabela(s) avançaram no banco vivo" in capsys.readouterr().out


def test_main_divergencia_de_fidelidade_reprova(monkeypatch, tmp_path, capsys) -> None:
    t, dump, _ = _preparar_main(monkeypatch, tmp_path, fidelidade_count="1")

    assert t.main(["--dump", str(dump)]) == 1

    saida = capsys.readouterr().out
    assert "FALHA DE FIDELIDADE em 1 tabela(s)" in saida
    assert "dump=2 restaurada=1" in saida


def test_main_tabela_ausente_no_restaurado_reprova(monkeypatch, tmp_path, capsys) -> None:
    t, dump, _ = _preparar_main(monkeypatch, tmp_path, fidelidade_rc=1)

    assert t.main(["--dump", str(dump)]) == 1

    assert "t1: não existe no restaurado" in capsys.readouterr().out


def test_main_manter_nao_apaga_cluster(monkeypatch, tmp_path, capsys) -> None:
    t, dump, chamadas = _preparar_main(monkeypatch, tmp_path)

    assert t.main(["--dump", str(dump), "--manter"]) == 0

    assert not any(c[0].endswith("pg_ctl") and "stop" in c for c in chamadas)


def test_fidelidade_consulta_com_schema_qualificado(
    monkeypatch, tmp_path, capsys
) -> None:
    """Regressão do bug de 20/12 (restore FALHOU código 1): a consulta de
    fidelidade precisa virar `from "auxiliar"."sexo"` — sem o schema, o
    psql do restaurado falha para as 66 tabelas legadas e um restore bom
    é reprovado como "não existe no restaurado"."""
    t, dump, chamadas = _preparar_main(monkeypatch, tmp_path)
    _dump(dump.parent, "COPY auxiliar.sexo (id) FROM stdin;\n1\n2\n\\.\n")

    assert t.main(["--dump", str(dump)]) == 0

    fid = [" ".join(c) for c in chamadas if "-tAc" in c]
    assert any('from "auxiliar"."sexo"' in c for c in fid), fid
    assert "FIDELIDADE OK" in capsys.readouterr().out
