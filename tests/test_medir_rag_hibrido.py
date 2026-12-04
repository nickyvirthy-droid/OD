"""Medição antes/depois do RAG híbrido (tools/medir_rag_hibrido.py).

A ferramenta é o medidor oficial do I2: se ela contar errado ou não imprimir
o relatório, a decisão de ligar/desligar o lado lexical fica sem prova. Os
testes usam um pipeline de mentira — nenhum corpus real é sincronizado.
"""

from __future__ import annotations

import json

from tools import medir_rag_hibrido as m


class _Trecho:
    def __init__(self, source: str, titulo: str | None = None) -> None:
        self.source = source
        self.titulo = titulo


class _Resultado:
    def __init__(self, trechos, candidatos=3, floor=1) -> None:
        self.trechos = trechos
        self.candidatos = candidatos
        self.descartados_floor = floor


class _Store:
    def __init__(self, *, store_dir, provider, top_k) -> None:
        self.store_dir = store_dir
        self.provider = provider
        self.top_k = top_k


class _Pipe:
    criados: list["_Pipe"] = []

    def __init__(self, store, fontes, hibrido: bool) -> None:
        self.store = store
        self.fontes = fontes
        self.hibrido = hibrido
        self._lexicais = 2 if hibrido else 0
        self.consultas: list[str] = []
        _Pipe.criados.append(self)

    def sync(self) -> None:
        self._lexicais = 2 if self.hibrido else 0

    def metricas(self) -> dict:
        return {"lexicais": self._lexicais}

    def dump(self) -> dict:
        return {"docs": 12}

    def consult(self, pergunta: str, papel: str = "admin"):
        assert papel == "admin"
        self.consultas.append(pergunta)
        if self.hibrido and "tempo" in pergunta:
            return _Resultado([_Trecho("doc-b", "Título B")], candidatos=2, floor=1)
        if self.hibrido:
            return _Resultado([_Trecho("doc-a")], candidatos=1, floor=0)
        return _Resultado([], candidatos=1, floor=2)


def test_rodar_guarda_fontes_candidatos_e_floor() -> None:
    pipe = _Pipe(_Store(store_dir="x", provider=None, top_k=3), fontes=[], hibrido=True)

    dados = m._rodar(pipe, ["qual o tempo", "outra pergunta"])

    assert dados[0]["trechos"] == 1
    assert dados[0]["fontes"] == ["Título B"]   # título vence a fonte crua
    assert dados[0]["candidatos"] == 2
    assert dados[0]["floor"] == 1
    assert dados[1]["fontes"] == ["doc-a"]      # sem título usa o source
    assert dados[1]["lexicais"] == 2


def test_medir_compara_desligado_e_ligado(monkeypatch) -> None:
    _Pipe.criados.clear()
    monkeypatch.setattr(m, "VectorStore", _Store)
    monkeypatch.setattr(m, "ProviderSemStopwords", lambda provider: provider)
    monkeypatch.setattr(m, "HashEmbeddingProvider", lambda: {"provider": True})
    monkeypatch.setattr(m, "RAGPipeline", _Pipe)
    monkeypatch.setattr(m, "fontes_padrao", lambda raiz: ["fonte"])

    relatorio = m.medir()

    assert relatorio["corpus"] == 12
    assert relatorio["hibrido"] is True
    assert set(relatorio["grupos"]) == {
        "relevantes", "irrelevantes", "parafrases", "estruturais",
    }
    antes = relatorio["grupos"]["relevantes"]["antes"]
    depois = relatorio["grupos"]["relevantes"]["depois"]
    assert len(antes) == len(m.RELEVANTES)
    assert antes[0]["trechos"] == 0          # desligado, pergunta irrelevante
    assert depois[0]["trechos"] == 1         # ligado resgata pelo lexical
    assert relatorio["lexicais_adicionados"] == 2
    assert relatorio["lexicais_desligado"] == 0
    assert [p.hibrido for p in _Pipe.criados] == [False, True]


def _grupo(antes, depois):
    return {"antes": antes, "depois": depois}


def test_resumo_mostra_mudanca_de_fontes_e_marca_ganho() -> None:
    relatorio = {
        "corpus": 12,
        "lexicais_adicionados": 3,
        "grupos": {
            "relevantes": _grupo(
                [{"pergunta": "pergunta A", "trechos": 0, "floor": 2,
                  "fontes": ["doc-a"], "candidatos": 1, "lexicais": 0}],
                [{"pergunta": "pergunta A", "trechos": 1, "floor": 1,
                  "fontes": ["doc-b"], "candidatos": 2, "lexicais": 3}],
            ),
            "irrelevantes": _grupo(
                [{"pergunta": "pergunta B", "trechos": 0, "floor": 3,
                  "fontes": [], "candidatos": 1, "lexicais": 0}],
                [{"pergunta": "pergunta B", "trechos": 0, "floor": 3,
                  "fontes": [], "candidatos": 1, "lexicais": 0}],
            ),
        },
    }

    texto = m._resumo(relatorio)

    assert "corpus: 12 chunks" in texto
    assert "candidatos lexicais adicionados no total: 3" in texto
    assert "[relevantes] com trecho: antes 0/1 · depois 1/1" in texto
    assert "→ pergunta A" in texto
    assert "antes: ['doc-a']" in texto and "depois: ['doc-b']" in texto
    # Sem mudança o marcador é espaço, não flecha.
    assert "\n  pergunta B" in texto


def test_main_imprime_tabela(monkeypatch, capsys) -> None:
    monkeypatch.setattr(m, "medir", lambda: {
        "corpus": 1, "lexicais_adicionados": 0, "grupos": {},
    })
    monkeypatch.setattr(m.sys, "argv", ["medir_rag_hibrido.py"])

    assert m.main() == 0

    assert "corpus: 1 chunks" in capsys.readouterr().out


def test_main_json_imprime_relatorio_completo(monkeypatch, capsys) -> None:
    relatorio = {"corpus": 2, "lexicais_adicionados": 1, "grupos": {}}
    monkeypatch.setattr(m, "medir", lambda: relatorio)
    monkeypatch.setattr(m.sys, "argv", ["medir_rag_hibrido.py", "--json"])

    assert m.main() == 0

    assert json.loads(capsys.readouterr().out) == relatorio
