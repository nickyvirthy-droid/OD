"""Contrato de dependências do `pyproject.toml` (07/12/2026).

O provider local de embeddings (`core/embeddings.py`) importa
`sentence_transformers` **dentro do provider**, com fallback quando o pacote
falta, e os testes falseiam o módulo. Ele nunca foi requisito de instalação:
declarar como dependência dura obrigaria todo mundo a baixar `torch`
(~1,2 GB), inclusive quem só usa o provider remoto.

Por isso ele vive num extra (`local-embeddings`) e **de fora** de `full`.
Estes testes travam essa decisão: se alguém mover o pacote para as
dependências principais ou para `full`, o gate avisa antes do deploy.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

PYPROJECT = Path(__file__).resolve().parents[1] / "pyproject.toml"


@pytest.fixture(scope="module")
def projeto() -> dict:
    with PYPROJECT.open("rb") as arquivo:
        return tomllib.load(arquivo)


def test_extra_local_embeddings_existe(projeto: dict) -> None:
    extras = projeto["project"]["optional-dependencies"]
    assert "local-embeddings" in extras
    assert any(dep.startswith("sentence-transformers") for dep in extras["local-embeddings"])


def test_sentence_transformers_nao_e_dependencia_dura(projeto: dict) -> None:
    deps = projeto["project"]["dependencies"]
    assert not any(dep.startswith("sentence-transformers") for dep in deps)
    assert not any(dep.startswith("torch") for dep in deps)


def test_full_nao_arrasta_torch(projeto: dict) -> None:
    full = projeto["project"]["optional-dependencies"]["full"]
    assert not any(dep.startswith("sentence-transformers") for dep in full)
    assert not any(dep.startswith("torch") for dep in full)
