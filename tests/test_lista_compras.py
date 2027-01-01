"""
OMEGA DRAKON • TESTS
Módulo: tests/test_lista_compras.py
Descrição: Lista de compras (01/01/2027) — `tools/lista_compras.py`:
           tabela `lista_compras` (DDL PostgreSQL + prova em SQLite), incluir
           produto (soma quantidade do pendente igual), listar, marcar/desmarcar
           comprado, remover, limpar comprados, conferência com o inventário
           do Homebox (o que já tem × o que falta) e CLI. A API e a página
           /compras são testadas com servidor real em loopback e Homebox falso.
Interface Viva: Nicky Virthy
Arquiteto: Alex Projetti
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from storage.database import Database
from tools import lista_compras as lc


class _HomeboxFalso:
    def __init__(self, itens=None, erro=None) -> None:
        self._itens = itens or []
        self._erro = erro

    def publico(self, quantidade: int = 100):
        if self._erro is not None:
            raise self._erro
        return {"total": len(self._itens), "itens": list(self._itens)}


@pytest.fixture()
def db():
    database = Database()
    yield database
    database.close()


# ---------------------------------------------------------------------------
#  Tabela
# ---------------------------------------------------------------------------

class TestTabela:
    def test_ddl_postgres_tem_colunas_check_e_indice(self) -> None:
        criar, indice = lc._ddl("postgres")
        assert "CREATE TABLE IF NOT EXISTS lista_compras" in criar
        assert "bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY" in criar
        assert "nome text NOT NULL" in criar
        assert "quantidade integer NOT NULL DEFAULT 1 CHECK (quantidade > 0)" in criar
        assert "categoria text NOT NULL DEFAULT ''" in criar
        assert "comprado smallint NOT NULL DEFAULT 0 CHECK (comprado IN (0, 1))" in criar
        assert "criado_em timestamptz NOT NULL DEFAULT now()" in criar
        assert "comprado_em timestamptz" in criar
        assert "lista_compras_comprado_idx" in indice

    def test_garantir_tabela_idempotente_e_colunas(self, db) -> None:
        lc.garantir_tabela(db)
        lc.garantir_tabela(db)
        nomes = [c["name"] for c in db.table_info("lista_compras")]
        assert nomes == ["id", "nome", "quantidade", "categoria", "nota",
                         "comprado", "criado_em", "comprado_em"]
        idx = db.scalar(
            "SELECT name FROM sqlite_master WHERE type='index' "
            "AND name='lista_compras_comprado_idx'")
        assert idx == "lista_compras_comprado_idx"


# ---------------------------------------------------------------------------
#  Itens
# ---------------------------------------------------------------------------

class TestItens:
    def test_adicionar_e_listar(self, db) -> None:
        item, criado = lc.adicionar_item(
            db, "  Arroz   tipo 1 ", quantidade=2, categoria="Mercado",
            nota="pacote 5 kg")
        assert criado is True
        assert item["id"] == 1
        assert item["nome"] == "Arroz tipo 1"
        assert item["quantidade"] == 2
        assert item["categoria"] == "Mercado"
        assert item["nota"] == "pacote 5 kg"
        assert item["comprado"] is False
        assert item["comprado_em"] is None
        itens = lc.listar_itens(db)
        assert len(itens) == 1 and itens[0]["id"] == 1

    def test_nome_igual_pendente_soma_quantidade(self, db) -> None:
        a, criado_a = lc.adicionar_item(db, "Leite", quantidade=1)
        b, criado_b = lc.adicionar_item(db, "leite", quantidade=3,
                                        categoria="Mercado")
        assert criado_a is True and criado_b is False
        assert a["id"] == b["id"]
        assert b["quantidade"] == 4
        assert b["categoria"] == "Mercado"
        assert len(lc.listar_itens(db)) == 1

    def test_depois_de_comprado_novo_pedido_cria_outro_item(self, db) -> None:
        item, _ = lc.adicionar_item(db, "Café")
        lc.marcar_item(db, item["id"], comprado=True)
        novo, criado = lc.adicionar_item(db, "Café", quantidade=2)
        assert criado is True and novo["id"] != item["id"]
        assert novo["comprado"] is False

    def test_validacoes(self, db) -> None:
        with pytest.raises(ValueError, match="nome obrigatório"):
            lc.adicionar_item(db, "   ")
        with pytest.raises(ValueError, match="quantidade"):
            lc.adicionar_item(db, "Sal", quantidade=0)
        with pytest.raises(ValueError, match="quantidade"):
            lc.adicionar_item(db, "Sal", quantidade="abc")

    def test_marcar_desmarcar_e_ordem(self, db) -> None:
        a, _ = lc.adicionar_item(db, "Açúcar")
        b, _ = lc.adicionar_item(db, "Sabão")
        c, _ = lc.adicionar_item(db, "Pão")
        marcado = lc.marcar_item(db, b["id"], comprado=True)
        assert marcado is not None and marcado["comprado"] is True
        assert marcado["comprado_em"]
        itens = lc.listar_itens(db)
        assert [i["nome"] for i in itens] == ["Açúcar", "Pão", "Sabão"]
        assert itens[-1]["comprado"] is True
        # desmarcar volta para pendente, sem comprado_em
        volta = lc.marcar_item(db, b["id"], comprado=False)
        assert volta is not None and volta["comprado"] is False
        assert volta["comprado_em"] is None
        assert [i["nome"] for i in lc.listar_itens(db)] == ["Açúcar", "Sabão", "Pão"]
        assert lc.marcar_item(db, 999, comprado=True) is None
        assert c["id"] == 3 and a["id"] == 1

    def test_remover_e_limpar_comprados(self, db) -> None:
        a, _ = lc.adicionar_item(db, "Fósforo")
        b, _ = lc.adicionar_item(db, "Vela")
        lc.marcar_item(db, a["id"], comprado=True)
        assert lc.remover_item(db, b["id"]) is True
        assert lc.remover_item(db, b["id"]) is False
        lc.adicionar_item(db, "Pilha")
        assert lc.limpar_comprados(db) == 1
        assert [i["nome"] for i in lc.listar_itens(db)] == ["Pilha"]


# ---------------------------------------------------------------------------
#  Conferência com o Homebox
# ---------------------------------------------------------------------------

class TestHomebox:
    def test_normalizacao_e_casamento(self) -> None:
        assert lc.normalizar("  Açúcar  Cristal ") == "acucar cristal"
        assert lc._casa_nome("arroz", "arroz tipo 1") is True
        assert lc._casa_nome("cabo hdmi", "cabo hdmi 2m") is True
        assert lc._casa_nome("cabo hdmi", "cabo usb") is False
        assert lc._casa_nome("pa", "pa") is False  # curto demais

    def test_conferir_marca_o_que_ja_tem_e_o_que_falta(self, db) -> None:
        lc.adicionar_item(db, "Cabo HDMI")
        lc.adicionar_item(db, "Arroz")
        lc.adicionar_item(db, "Pilha AA")
        fake = _HomeboxFalso([
            {"nome": "Cabo HDMI 2m", "local": "Oficina", "categoria": "Peça",
             "quantidade": 1},
            {"nome": "Raspberry Pi 4", "local": "Oficina", "categoria": "Peça",
             "quantidade": 1},
        ])
        rel = lc.conferir_homebox(lc.listar_itens(db), cliente=fake)
        assert rel["ok"] is True and rel["erro"] is None
        por_nome = {i["nome"]: i for i in rel["itens"]}
        assert [h["nome"] for h in por_nome["Cabo HDMI"]["homebox"]] == ["Cabo HDMI 2m"]
        assert por_nome["Arroz"]["homebox"] == []
        assert por_nome["Pilha AA"]["homebox"] == []
        r = rel["resumo"]
        assert r["pendentes"] == 3 and r["comprados"] == 0
        assert [j["nome"] for j in r["ja_tem"]] == ["Cabo HDMI"]
        assert r["falta"] == ["Arroz", "Pilha AA"]
        assert r["total_ja_tem"] == 1 and r["total_falta"] == 2

    def test_homebox_fora_do_ar_nao_derruba_a_lista(self, db) -> None:
        lc.adicionar_item(db, "Arroz")
        fake = _HomeboxFalso(erro=RuntimeError("sem conexão"))
        rel = lc.conferir_homebox(lc.listar_itens(db), cliente=fake)
        assert rel["ok"] is False and "sem conexão" in rel["erro"]
        assert rel["itens"][0]["homebox"] == []
        assert rel["resumo"]["falta"] == ["Arroz"]
        assert rel["resumo"]["ja_tem"] == []

    def test_sem_pendentes_nao_consulta_homebox(self, db) -> None:
        item, _ = lc.adicionar_item(db, "Arroz")
        lc.marcar_item(db, item["id"], comprado=True)
        rel = lc.conferir_homebox(lc.listar_itens(db))
        assert rel["ok"] is True
        assert rel["resumo"]["pendentes"] == 0
        assert rel["resumo"]["comprados"] == 1


# ---------------------------------------------------------------------------
#  CLI
# ---------------------------------------------------------------------------

class TestCLI:
    def test_cli_adiciona_lista_marca_remove(self, tmp_path: Path, capsys) -> None:
        arquivo = str(tmp_path / "compras.db")
        assert lc.main(["--db", arquivo, "adicionar", "--nome", "Arroz",
                        "--quantidade", "2", "--json"]) == 0
        saida = json.loads(capsys.readouterr().out)
        assert saida["ok"] is True and saida["criado"] is True
        assert saida["item"]["quantidade"] == 2
        assert lc.main(["--db", arquivo, "listar", "--json"]) == 0
        listado = json.loads(capsys.readouterr().out)
        assert listado["total"] == 1
        assert lc.main(["--db", arquivo, "marcar", "--id", "1", "--json"]) == 0
        marcado = json.loads(capsys.readouterr().out)
        assert marcado["item"]["comprado"] is True
        assert lc.main(["--db", arquivo, "limpar", "--json"]) == 0
        limpo = json.loads(capsys.readouterr().out)
        assert limpo["removidos"] == 1
        assert lc.main(["--db", arquivo, "listar"]) == 0
        assert "vazia" in capsys.readouterr().out

    def test_cli_erro_sai_um(self, tmp_path: Path, capsys) -> None:
        rc = lc.main(["--db", str(tmp_path / "x.db"), "adicionar",
                      "--nome", " ", "--json"])
        assert rc == 1
        assert json.loads(capsys.readouterr().out)["ok"] is False


# ---------------------------------------------------------------------------
#  API + página /compras
# ---------------------------------------------------------------------------

def _request(port, method, path, body=None, headers=None):
    url = f"http://127.0.0.1:{port}{path}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    for nome, valor in (headers or {}).items():
        req.add_header(nome, valor)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, resp.read(), dict(resp.headers)
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), dict(exc.headers)


class _SemRedirecionar(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class TestComprasAPI:
    def _servidor(self, tmp_path: Path):
        from integrations.api import APIConfig, APIServer
        from integrations.api.auth import UserStore

        srv = _Servidores()
        db = Database(tmp_path / "compras-api.db")
        store = UserStore(db)
        store.register("dono", "dono@example.com", "senha-dono-123")
        store.register("comum", "comum@example.com", "senha-comum-123")
        cfg = APIConfig(
            port=0, rate_limit_max=0, user_store=store,
            owner_username="dono", database=db,
        )
        api = APIServer(None, config=cfg)
        api.serve_background()
        srv.adicionar(api, db)
        _s, body, _h = _request(
            api.bound_port, "POST", "/auth/login",
            body={"username": "dono", "password": "senha-dono-123"})
        token = json.loads(body)["token"]
        return api, token, srv

    def test_anonimo_e_conta_comum_negados(self, tmp_path: Path) -> None:
        api, _token, srv = self._servidor(tmp_path)
        try:
            port = api.bound_port
            st, body, _h = _request(port, "GET", "/api/compras")
            assert st == 401
            assert json.loads(body)["ok"] is False
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/compras", method="GET")
            try:
                with urllib.request.build_opener(_SemRedirecionar).open(
                        req, timeout=10):
                    assert False, "deveria redirecionar"
            except urllib.error.HTTPError as exc:
                assert exc.code == 302
                assert exc.headers.get("Location") == "/chat?next=/compras"
            _s, body, _h = _request(
                port, "POST", "/auth/login",
                body={"username": "comum", "password": "senha-comum-123"})
            token_comum = json.loads(body)["token"]
            st, body, _h = _request(
                port, "GET", "/api/compras",
                headers={"Authorization": "Bearer " + token_comum})
            assert st == 403
            assert json.loads(body)["error"] == "acesso_negado"
        finally:
            srv.fechar()

    def test_fluxo_completo_e_homebox_na_resposta(
            self, tmp_path: Path, monkeypatch) -> None:
        api, token, srv = self._servidor(tmp_path)
        try:
            from integrations import homebox as hb
            monkeypatch.setattr(hb, "client_padrao", lambda: _HomeboxFalso([
                {"nome": "Cabo HDMI 2m", "local": "Oficina",
                 "categoria": "Peça", "quantidade": 1},
            ]))
            port = api.bound_port
            auth = {"Authorization": "Bearer " + token}
            # página servida para o dono
            st, body, _h = _request(port, "GET", "/compras", headers=auth)
            html = body.decode("utf-8", "replace")
            assert st == 200
            for marca in ("cmpForm", "/api/compras", "/site/admin.js",
                          "Lista de Compras"):
                assert marca in html, marca
            # adiciona (e soma quando repete pendente)
            st, body, _h = _request(
                port, "POST", "/api/compras",
                body={"nome": "Cabo HDMI", "quantidade": 1,
                      "categoria": "Casa"}, headers=auth)
            r = json.loads(body)
            assert st == 200 and r["ok"] is True and r["criado"] is True
            item_id = r["item"]["id"]
            st, body, _h = _request(
                port, "POST", "/api/compras",
                body={"nome": "cabo hdmi", "quantidade": 2}, headers=auth)
            r = json.loads(body)
            assert st == 200 and r["criado"] is False
            assert r["item"]["quantidade"] == 3
            st, body, _h = _request(
                port, "POST", "/api/compras",
                body={"nome": "Pilha AA"}, headers=auth)
            assert st == 200
            # GET com conferência no Homebox
            st, body, _h = _request(
                port, "GET", "/api/compras?homebox=1", headers=auth)
            data = json.loads(body)
            assert st == 200 and data["ok"] is True
            assert data["homebox"]["ok"] is True
            assert data["total"] == 2
            por_nome = {i["nome"]: i for i in data["itens"]}
            assert por_nome["Cabo HDMI"]["homebox"][0]["nome"] == "Cabo HDMI 2m"
            assert por_nome["Pilha AA"]["homebox"] == []
            assert data["resumo"]["falta"] == ["Pilha AA"]
            assert data["resumo"]["total_ja_tem"] == 1
            # marcar comprado e desmarcar
            st, body, _h = _request(
                port, "POST", "/api/compras/marcar",
                body={"id": item_id}, headers=auth)
            item = json.loads(body)["item"]
            assert st == 200 and item["comprado"] is True
            st, body, _h = _request(
                port, "POST", "/api/compras/marcar",
                body={"id": item_id, "comprado": False}, headers=auth)
            assert json.loads(body)["item"]["comprado"] is False
            # limpar comprados e remover
            _request(port, "POST", "/api/compras/marcar",
                     body={"id": item_id}, headers=auth)
            st, body, _h = _request(
                port, "POST", "/api/compras/limpar", body={}, headers=auth)
            assert st == 200 and json.loads(body)["removidos"] == 1
            st, body, _h = _request(
                port, "GET", "/api/compras?homebox=0", headers=auth)
            restante = json.loads(body)
            assert restante["total"] == 1
            outro_id = restante["itens"][0]["id"]
            st, body, _h = _request(
                port, "POST", "/api/compras/remover",
                body={"id": outro_id}, headers=auth)
            assert st == 200
            st, body, _h = _request(
                port, "POST", "/api/compras/remover",
                body={"id": outro_id}, headers=auth)
            assert st == 404
            # validação de entrada
            st, body, _h = _request(
                port, "POST", "/api/compras", body={"nome": " "}, headers=auth)
            assert st == 400
        finally:
            srv.fechar()

    def test_chave_do_servidor_entra_como_admin(self, tmp_path: Path) -> None:
        from integrations.api import APIConfig, APIServer
        from integrations.api.auth import UserStore

        srv = _Servidores()
        db = Database(tmp_path / "compras-chave.db")
        store = UserStore(db)
        store.register("dono", "dono@example.com", "senha-dono-123")
        cfg = APIConfig(
            port=0, rate_limit_max=0, user_store=store,
            owner_username="dono", database=db, api_key="chave-teste",
        )
        api = APIServer(None, config=cfg)
        api.serve_background()
        srv.adicionar(api, db)
        try:
            st, body, _h = _request(
                api.bound_port, "GET", "/api/compras?homebox=0",
                headers={"X-API-Key": "chave-teste"})
            assert st == 200 and json.loads(body)["ok"] is True
            st, body, _h = _request(
                api.bound_port, "GET", "/api/compras")
            assert st == 401
        finally:
            srv.fechar()


class _Servidores:
    """Derruba servidores e bancos abertos no teste."""

    def __init__(self) -> None:
        self._itens: list[tuple[object, Database]] = []

    def adicionar(self, api, db: Database) -> None:
        self._itens.append((api, db))

    def fechar(self) -> None:
        for api, db in self._itens:
            try:
                api.stop()
            except Exception:
                pass
            try:
                db.close()
            except Exception:
                pass
        self._itens.clear()
