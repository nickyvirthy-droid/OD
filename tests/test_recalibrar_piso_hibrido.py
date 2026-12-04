"""Recalibração do piso lexical do RAG híbrido
(tools/recalibrar_piso_hibrido.py).

O piso `PISO_SCORE_LEXICAL` só pode subir/descer com esta medição. Os testes
cobrem a coleta de candidatos, o grid de validade e o relatório sem tocar no
corpus real nem gravar em produção.
"""

from __future__ import annotations

import json
import types

import numpy as np

from tools import recalibrar_piso_hibrido as r


# ---------------------------------------------------------------------------
# Pipeline e coleta (dublês)
# ---------------------------------------------------------------------------

class _Store:
    pass


class _PipePipeline:
    def __init__(self, store, **kwargs) -> None:
        self.store = store
        self.kwargs = kwargs
        self.sincronizou = False

    def sync(self) -> dict:
        self.sincronizou = True
        return {"chunks": 7}


def test_pipeline_neutraliza_pisos_e_devolve_chunks(monkeypatch, tmp_path) -> None:
    capturado = {}

    def fake_store(**kwargs):
        capturado.update(kwargs)
        return _Store()

    class FakeRag(_PipePipeline):
        def __init__(self, store, **kwargs):
            super().__init__(store, **kwargs)
            capturado["rag_kwargs"] = kwargs

    monkeypatch.setattr(r, "VectorStore", fake_store)
    monkeypatch.setattr(r, "RAGPipeline", FakeRag)
    monkeypatch.setattr(r, "ProviderSemStopwords", lambda p: p)
    monkeypatch.setattr(r, "HashEmbeddingProvider", lambda: object())
    monkeypatch.setattr(r, "fontes_padrao", lambda raiz: ["fonte"])
    monkeypatch.setattr(r.tempfile, "mkdtemp", lambda prefix=None: str(tmp_path))

    rag, chunks = r._pipeline()

    assert chunks == 7
    assert rag.sincronizou is True
    assert capturado["top_k"] == 32
    assert capturado["rag_kwargs"]["hibrido"] is True
    assert capturado["rag_kwargs"]["min_score"] == -1.0
    assert capturado["rag_kwargs"]["min_overlap"] == -1.0
    assert capturado["rag_kwargs"]["min_score_lexical"] == -1.0
    assert capturado["rag_kwargs"]["max_trechos"] == 10_000


class _Provider:
    def embed(self, textos: list[str]) -> list[list[float]]:
        return [[1.0, 0.0] for _ in textos]


class _BM25:
    def __init__(self, resultados) -> None:
        self._resultados = resultados

    def __len__(self) -> int:
        return len(self._resultados)

    def search(self, termos, top_k=None):
        return self._resultados


class _RagDeColeta:
    _namespace = "ns"
    _top_k = 5
    _bm25_top_k = 5

    def __init__(self, docs, densos, bm25) -> None:
        self._store = types.SimpleNamespace(provider=_Provider(), search=self._search,
                                            get=docs.get)
        self._docs = docs
        self._densos = densos
        self._bm25 = bm25

    def _search(self, namespace, consulta, top_k=None):
        assert namespace == "ns" and top_k == 5
        return self._densos

    def _idf(self, termo: str) -> float:
        return 1.0


def _denso(doc_id: str, text: str, score: float):
    return types.SimpleNamespace(doc_id=doc_id, text=text, score=score)


def test_coletar_separa_denso_de_so_lexical() -> None:
    docs = {
        "lex1": {"namespace": "ns", "text": "consulta alfa"},
        "outro_ns": {"namespace": "outro", "text": "consulta alfa"},
        "lex2": {"namespace": "ns", "text": "consulta beta"},
    }
    densos = [_denso("denso1", "consulta alfa", 0.8)]
    bm25 = _BM25([
        ("denso1", 1.0),      # já veio do denso
        ("lex1", 2.0),        # entra como só-lexical
        ("sumiu", 3.0),       # sem documento: ignorado
        ("outro_ns", 4.0),    # namespace errado: ignorado
        ("lex2", 5.0),        # entra como só-lexical
    ])
    rag = _RagDeColeta(docs, densos, bm25)

    dados = r._coletar(rag, ["consulta alfa"])

    candidatos = dados["consulta alfa"]
    assert len(candidatos) == 3
    assert sum(1 for _, _, lexical in candidatos if lexical) == 2
    assert candidatos[0][2] is False
    # denso: combinado(0.8, overlap dos dois termos) e nunca marcado lexical
    assert candidatos[0][0] > 0.8


def test_coletar_sem_bm25_usa_so_o_denso() -> None:
    densos = [_denso("d1", "consulta alfa", 0.5)]
    rag = _RagDeColeta({}, densos, None)

    dados = r._coletar(rag, ["consulta alfa"])

    assert dados == {
        "consulta alfa": [(r.combinado(0.5, 1.0), 1.0, False)]
    }


# ---------------------------------------------------------------------------
# Grid, pior irrelevante e decisão
# ---------------------------------------------------------------------------

def _com_q(monkeypatch, relevantes, irrelevantes, parafrases, estruturais):
    monkeypatch.setattr(r, "RELEVANTES", relevantes)
    monkeypatch.setattr(r, "IRRELEVANTES", irrelevantes)
    monkeypatch.setattr(r, "PARAFRASES", parafrases)
    monkeypatch.setattr(r, "ESTRUTURAIS", estruturais)
    monkeypatch.setattr(r, "GRID_PISO_LEXICAL", np.array([0.5]))
    monkeypatch.setattr(r, "GRID_OVERLAP_LEXICAL", np.array([0.0]))


def test_grade_aceita_regiao_que_passa_nos_quatro_grupos(monkeypatch) -> None:
    _com_q(monkeypatch, ["r"], ["i"], ["p"], ["e"])
    dados = {
        "r": [(0.9, 0.9, False)],
        "i": [],
        "p": [(0.9, 0.9, True)],
        "e": [(0.1, 0.9, False)],
    }

    grade = r._grade(dados)

    assert grade["valido"].shape == (1, 1)
    assert bool(grade["valido"][0, 0]) is True
    assert int(grade["para"][0, 0]) == 1
    assert int(grade["estr"][0, 0]) == 0


def test_grade_invalida_quando_irrelevante_passa(monkeypatch) -> None:
    _com_q(monkeypatch, ["r"], ["i"], ["p"], ["e"])
    dados = {
        "r": [(0.9, 0.9, False)],
        "i": [(0.9, 0.9, True)],   # lexical deixou passar: gate inválido
        "p": [(0.9, 0.9, True)],
        "e": [(0.9, 0.9, True)],
    }

    assert not bool(r._grade(dados)["valido"][0, 0])


def test_grade_exige_todas_as_parafrases(monkeypatch) -> None:
    _com_q(monkeypatch, ["r"], [], ["p1", "p2"], ["e"])
    dados = {
        "r": [(0.9, 0.9, False)],
        "p1": [(0.9, 0.9, True)],
        "p2": [(0.1, 0.0, True)],   # não passa no piso 0.5
        "e": [(0.1, 0.0, False)],
    }

    assert not bool(r._grade(dados)["valido"][0, 0])


def test_pior_irrelevante_escolhe_maior_comb_so_lexical(monkeypatch) -> None:
    monkeypatch.setattr(r, "IRRELEVANTES", ["i1", "i2"])
    dados = {
        "i1": [(0.3, 0.1, True), (0.99, 0.9, False)],
        "i2": [(0.47, 0.2, True)],
    }

    assert r._pior_irrelevante(dados) == (0.47, "i2")


def _dados_para_medir(monkeypatch, piso_lexical=0.9):
    _com_q(monkeypatch, ["r"], ["i"], ["p"], ["e"])
    monkeypatch.setattr(r, "GRID_PISO_LEXICAL", np.array([0.5, piso_lexical]))
    monkeypatch.setattr(r, "GRID_OVERLAP_LEXICAL", np.array([0.0]))
    monkeypatch.setattr(r, "_pipeline", lambda: (object(), 11))
    monkeypatch.setattr(
        r, "_coletar",
        lambda rag, perguntas: {
            "r": [(0.9, 0.9, True)],
            "i": [(0.2, 0.0, True)],
            "p": [(0.9, 0.9, True)],
            "e": [(0.9, 0.9, True)],
        },
    )


def test_medir_escolhe_pior_irrelevante_mais_margem(monkeypatch) -> None:
    _dados_para_medir(monkeypatch)

    relatorio = r.medir()

    assert relatorio["corpus"] == 11
    assert relatorio["faixa_valida_score"] == (0.5, 0.9)
    assert relatorio["pior_irrelevante"]["comb"] == 0.2
    assert relatorio["escolhido"] == 0.22
    assert relatorio["resgates"]["r"] == [0.9]
    assert relatorio["gate_no_escolhido"]["relevantes"] == 1


def test_medir_sem_regiao_valida_nao_inventa_piso(monkeypatch) -> None:
    # Piso 0.95 > 0.9: nem o relevante passa; irrelevante também fica fora.
    _dados_para_medir(monkeypatch, piso_lexical=0.95)
    monkeypatch.setattr(r, "GRID_PISO_LEXICAL", np.array([0.95]))

    relatorio = r.medir()

    assert relatorio["faixa_valida_score"] is None
    assert relatorio["escolhido"] is None
    assert relatorio["gate_no_escolhido"] == {}


# ---------------------------------------------------------------------------
# Relatório e CLI
# ---------------------------------------------------------------------------

def _relatorio(escolhido=0.47):
    base = {
        "corpus": 14,
        "piso_denso": {"score": 0.399, "overlap": 0.036},
        "pior_irrelevante": {"pergunta": "qual a previsão do tempo", "comb": 0.45},
        "faixa_valida_score": (0.47, 0.55),
        "celulas_validas": 42,
        "margem": 0.02,
        "escolhido": escolhido,
        "resgates": {"r": [0.51, 0.49]},
        "gate_no_escolhido": {
            "relevantes": 8, "irrelevantes_bloqueadas": 8,
            "parafrases": 6, "estruturais": 2,
        },
    }
    return base


def test_resumo_com_piso_escolhido() -> None:
    texto = r._resumo(_relatorio())

    assert "corpus: 14 chunks" in texto
    assert "pior irrelevante só-lexical: comb 0.45" in texto
    assert "piso lexical escolhido: 0.47 (pior irrelevante + margem 0.02)" in texto
    assert "8/8 relevantes · 0/8 irrelevantes · 6/6 paráfrases · 2/2 estruturais" in texto
    assert "r" in texto and "[0.51, 0.49]" in texto


def test_resumo_sem_piso_escolhido_omite_decisao() -> None:
    texto = r._resumo(_relatorio(escolhido=None))

    assert "faixa de piso lexical" in texto
    assert "piso lexical escolhido" not in texto


def test_main_json_devolve_zero_quando_ha_piso(monkeypatch, capsys) -> None:
    monkeypatch.setattr(r, "medir", lambda: _relatorio())
    monkeypatch.setattr(r.sys, "argv", ["recalibrar.py", "--json"])

    assert r.main() == 0

    dados = json.loads(capsys.readouterr().out)
    assert dados["escolhido"] == 0.47


def test_main_falha_quando_nao_ha_piso(monkeypatch, capsys) -> None:
    monkeypatch.setattr(r, "medir", lambda: _relatorio(escolhido=None))
    monkeypatch.setattr(r.sys, "argv", ["recalibrar.py"])

    assert r.main() == 1

    assert "faixa de piso lexical" in capsys.readouterr().out
