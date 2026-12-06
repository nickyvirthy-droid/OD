"""Verificador do backup externo: soma de bytes por arquivo (06/12).

Motivo: o backup comparava `du -sb` — que soma diretórios e por isso difere
entre ext4 e NTFS (falso alarme em 04/12) — e gravava `.concluido` mesmo assim.
Aqui se prova a conta nova: arquivos comuns + `st_size`, e o veredito que decide
se o `.concluido` pode ser gravado.
"""

from __future__ import annotations

import json
import os

from tools import verificar_backup_externo as vbe


def _arq(base, nome: str, conteudo: bytes):
    caminho = base / nome
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_bytes(conteudo)
    return caminho


def _par(tmp_path, nome: str, *tamanhos: int):
    raiz = tmp_path / nome
    for i, tam in enumerate(tamanhos):
        _arq(raiz, f"d{i}/f{i}.bin", b"x" * tam)
    return raiz


def _conteudo(raiz, *tamanhos: int):
    """Escreve os arquivos direto na raiz (sem criar subpasta com o nome)."""
    for i, tam in enumerate(tamanhos):
        _arq(raiz, f"d{i}/f{i}.bin", b"x" * tam)
    return raiz


def test_exclusoes_podam_diretorio_e_arquivo(tmp_path) -> None:
    """Mesma régua do rsync: `.venv`, cache e `captures` fora da conta.

    O sistema vive com 6,6 GB de `.venv` e `data/captures`; se a verificação
    contasse esses arquivos, a conta nunca fecharia com o que o rsync copiou.
    """
    raiz = tmp_path / "OmegaDrakon"
    _arq(raiz, "main.py", b"123")
    _arq(raiz, ".venv/lib/x.py", b"x" * 100)
    _arq(raiz, "data/captures/a.png", b"x" * 100)
    _arq(raiz, "pkg/__pycache__/m.pyc", b"x" * 100)

    assert vbe.medir(raiz) == (4, 303)
    assert vbe.medir(raiz, [".venv", "captures", "__pycache__"]) == (1, 3)


def test_ler_excluidos_ignora_comentario(tmp_path) -> None:
    arquivo = tmp_path / "excluir.txt"
    arquivo.write_text("# comentario\n.venv\n\n*.pyc\n", encoding="utf-8")

    assert vbe.ler_excluidos(arquivo) == [".venv", "*.pyc"]
    assert vbe.ler_excluidos(None) == []
    assert vbe.ler_excluidos(tmp_path / "nao-existe.txt") == []


def test_manifesto_padrao_existe_no_repo() -> None:
    """No container o script vira `/verificar.py` (sem `parents[1]`).

    O default era calculado no import e estourava `IndexError` lá dentro; agora
    a busca é por candidato existente.
    """
    padrao = vbe._pares_padrao()

    assert padrao.name == "pares.txt"
    assert padrao.exists()
    # Política de 06/12: o sistema e o que ele usa — nada de ferramenta de IA.
    # Só linhas de configuração (os comentários citam o que saiu, de propósito).
    # 3D=3D foi removido do manifesto (acervo de impressão em HD externa).
    config = [
        l.strip()
        for l in padrao.read_text(encoding="utf-8").splitlines()
        if l.strip() and not l.lstrip().startswith("#")
    ]
    assert "OmegaDrakon=OmegaDrakon" in config
    assert not any(
        "opencode" in l or "llama.cpp" in l or "OpenClaude" in l for l in config
    )


def test_ler_pares_ignora_comentario_e_linha_vazia(tmp_path) -> None:
    manifesto = tmp_path / "pares.txt"
    manifesto.write_text(
        "# comentario\n\n3D=3D\nomegadrakon-tools_zim=omegadrakon-tools/zim\n",
        encoding="utf-8",
    )

    assert vbe.ler_pares(manifesto) == [
        ("3D", "3D"),
        ("omegadrakon-tools_zim", "omegadrakon-tools/zim"),
    ]


def test_ler_pares_recusa_linha_sem_igual(tmp_path) -> None:
    manifesto = tmp_path / "pares.txt"
    manifesto.write_text("3D 3D\n", encoding="utf-8")

    try:
        vbe.ler_pares(manifesto)
    except ValueError as exc:
        assert "sem '='" in str(exc)
    else:  # pragma: no cover - falha explícita
        raise AssertionError("deveria recusar linha sem '='")


def test_medir_conta_so_arquivo_comum_e_soma_o_tamanho(tmp_path) -> None:
    raiz = tmp_path / "origem"
    _arq(raiz, "a.bin", b"12345")
    _arq(raiz, "sub/b.bin", b"123")
    # Diretório não entra na conta (é o que fazia o du -sb divergir).
    (raiz / "vazio").mkdir()
    # Symlink não entra: o rsync -rltD recria como link, não como conteúdo.
    os.symlink("a.bin", raiz / "link.bin")

    assert vbe.medir(raiz) == (2, 8)


def test_medir_caminho_ausente_devolve_zero(tmp_path) -> None:
    assert vbe.medir(tmp_path / "nao-existe") == (0, 0)


def test_medir_leitura_impossivel_levanta_erro(tmp_path, monkeypatch) -> None:
    """Mount FUSE morto deu `Transport endpoint is not connected` em 06/12.

    A primeira versão devolvia 0 arquivos e o log diria "backup vazio" em vez de
    "não consegui ler a HD". Leitura impossível tem de estourar, não virar 0.
    """
    raiz = tmp_path / "montada"
    raiz.mkdir()

    def walk_falho(*args, onerror=None, **kwargs):
        onerror(OSError("Transport endpoint is not connected"))
        return iter(())

    monkeypatch.setattr(vbe.os, "walk", walk_falho)

    try:
        vbe.medir(raiz)
    except OSError as exc:
        assert "Transport endpoint" in str(exc)
    else:  # pragma: no cover - falha explícita
        raise AssertionError("leitura impossível deveria levantar OSError")


def test_main_leitura_impossivel_devolve_dois(tmp_path, monkeypatch, capsys) -> None:
    src, dest, manifesto = _cenario(tmp_path, 5, 5)
    monkeypatch.setattr(
        vbe, "comparar",
        lambda *a, **k: (_ for _ in ()).throw(OSError("I/O error")),
    )

    codigo = vbe.main([
        "--origem-base", str(src), "--destino-base", str(dest),
        "--pares", str(manifesto),
    ])

    assert codigo == 2
    assert "ERRO de leitura" in capsys.readouterr().err


def test_comparar_igual_e_ok(tmp_path) -> None:
    origem = _par(tmp_path, "origem", 10, 20)
    destino = _par(tmp_path, "destino", 10, 20)

    r = vbe.comparar("3D", str(origem), str(destino))

    assert r["ok"] is True and r["situacao"] == "ok"
    assert (r["arq_origem"], r["bytes_origem"]) == (2, 30)


def test_comparar_falta_de_arquivo_e_divergencia(tmp_path) -> None:
    origem = _par(tmp_path, "origem", 10, 20)
    destino = _par(tmp_path, "destino", 10)  # segundo arquivo não copiou

    r = vbe.comparar("OpenClaude-data", str(origem), str(destino))

    assert r["ok"] is False and r["situacao"] == "divergencia"
    assert r["arq_destino"] == 1 and r["bytes_destino"] == 10


def test_fonte_viva_aceita_destino_menor(tmp_path) -> None:
    origem = _par(tmp_path, "origem", 10, 20, 30)  # cresceu depois da cópia
    destino = _par(tmp_path, "destino", 10, 20)

    r = vbe.comparar("opencode", str(origem), str(destino), vivo=True)

    assert r["ok"] is True and r["situacao"] == "viva"


def test_sobra_no_destino_e_ok(tmp_path) -> None:
    """Cópia fria sem `--delete`: arquivo que saiu da origem fica no destino.

    Medido em 06/12 em `OmegaDrakon-backups`: 12 arquivos na HD, 4 na origem,
    porque o `backups/` foi reduzido depois da cópia. Isso não é falha.
    """
    origem = _par(tmp_path, "origem", 10)
    destino = _par(tmp_path, "destino", 10, 20)

    r = vbe.comparar("OmegaDrakon-backups", str(origem), str(destino))

    assert r["ok"] is True and r["situacao"] == "sobra"


def test_fonte_viva_maior_no_destino_tambem_e_sobra(tmp_path) -> None:
    origem = _par(tmp_path, "origem", 10)
    destino = _par(tmp_path, "destino", 10, 20)

    r = vbe.comparar("opencode", str(origem), str(destino), vivo=True)

    assert r["ok"] is True and r["situacao"] == "sobra"


def _cenario(tmp_path, *dest_tamanhos: int):
    _par(tmp_path / "src", "3D", 5, 5)
    _conteudo(tmp_path / "dest" / "3D", *dest_tamanhos)
    manifesto = tmp_path / "pares.txt"
    manifesto.write_text("3D=3D\n", encoding="utf-8")
    return tmp_path / "src", tmp_path / "dest", manifesto


def test_main_ok_devolve_zero(tmp_path, capsys) -> None:
    src, dest, manifesto = _cenario(tmp_path, 5, 5)

    codigo = vbe.main([
        "--origem-base", str(src), "--destino-base", str(dest),
        "--pares", str(manifesto),
    ])

    saida = capsys.readouterr().out
    assert codigo == 0
    assert "situacao" in saida and " ok" in saida


def test_main_divergencia_devolve_um(tmp_path, capsys) -> None:
    src, dest, manifesto = _cenario(tmp_path, 4, 5)

    codigo = vbe.main([
        "--origem-base", str(src), "--destino-base", str(dest),
        "--pares", str(manifesto),
    ])

    assert codigo == 1
    assert "DIVERGENCIA" in capsys.readouterr().err


def test_main_json_lista_as_pastas(tmp_path, capsys) -> None:
    src, dest, manifesto = _cenario(tmp_path, 5, 5)

    codigo = vbe.main([
        "--origem-base", str(src), "--destino-base", str(dest),
        "--pares", str(manifesto), "--json",
    ])

    dados = json.loads(capsys.readouterr().out)
    assert codigo == 0 and dados[0]["pasta"] == "3D"


def test_main_manifesto_ausente_devolve_dois(tmp_path, capsys) -> None:
    src, dest, _ = _cenario(tmp_path, 5, 5)

    codigo = vbe.main([
        "--origem-base", str(src), "--destino-base", str(dest),
        "--pares", str(tmp_path / "nao-existe.txt"),
    ])

    assert codigo == 2
    assert "manifesto" in capsys.readouterr().err


def test_main_origem_ausente_devolve_dois(tmp_path, capsys) -> None:
    _, dest, manifesto = _cenario(tmp_path, 5, 5)

    codigo = vbe.main([
        "--origem-base", str(tmp_path / "nao-existe"), "--destino-base", str(dest),
        "--pares", str(manifesto),
    ])

    assert codigo == 2
    assert "origem inexistente" in capsys.readouterr().err


def test_main_manifesto_apontando_pasta_que_sumiu_e_erro(tmp_path, capsys) -> None:
    """Origem que não existe mais é erro de leitura, não 'backup divergente'."""
    (tmp_path / "src").mkdir()
    (tmp_path / "dest").mkdir()
    manifesto = tmp_path / "pares.txt"
    manifesto.write_text("3D=nao-existe-mais\n", encoding="utf-8")

    codigo = vbe.main([
        "--origem-base", str(tmp_path / "src"),
        "--destino-base", str(tmp_path / "dest"),
        "--pares", str(manifesto),
    ])

    assert codigo == 2
    assert "origem ausente" in capsys.readouterr().err
