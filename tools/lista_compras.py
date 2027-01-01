#!/usr/bin/env python3
"""OMEGA DRAKON • FERRAMENTA
Módulo: tools/lista_compras.py
Descrição: Lista de compras do dono — os PRODUTOS que faltam comprar, guardados
           no banco de dados do sistema (PostgreSQL do OD_DB_URL, tabela
           `lista_compras`), em oposição ao que o dono JÁ TEM (inventário do
           Homebox). A conferência (`conferir_homebox`) cruza cada item
           pendente com o inventário e diz o que já existe e o que falta.

Ordem do dono (01/01/2027):
    "temos alguma lista de compras? quero colocar produtos lá e poder checar
     para as proximas compras, voce também pode me auxiliar avisando do que
     preciso e do que ja tenho. o que tenho esta no homebox mas o que preciso
     comprar ainda não tenho onde ver"
    "use o banco de dados se for a melhor solução"

Relação com `docs/COMPRAS.md` (regra 31): em 01/01/2027 o dono mandou migrar o
conteúdo daquele arquivo para esta lista no banco e mover o arquivo para
`backups/COMPRAS_2027-01-01.md` — agora ela é a lista única de compras
(peças do projeto e produtos do dia a dia), com Homebox.

Tabela `lista_compras` (schema public):
    id           bigint identity (PostgreSQL) / INTEGER PK (SQLite sandbox)
    nome         text NOT NULL
    quantidade   integer NOT NULL DEFAULT 1 CHECK (quantidade > 0)
    categoria    text NOT NULL DEFAULT '' (mercado, higiene, casa...)
    nota         text NOT NULL DEFAULT ''
    comprado     smallint NOT NULL DEFAULT 0 CHECK (comprado IN (0, 1))
    criado_em    timestamptz NOT NULL DEFAULT now()
    comprado_em  timestamptz (preenchido ao marcar comprado; NULL ao desmarcar)
    + índice em `comprado`.

Uso:
    python3 tools/lista_compras.py                       # lista tudo
    python3 tools/lista_compras.py conferir              # lista + Homebox
    python3 tools/lista_compras.py adicionar --nome "Arroz" --quantidade 2
    python3 tools/lista_compras.py marcar --id 1
    python3 tools/lista_compras.py desmarcar --id 1
    python3 tools/lista_compras.py remover --id 1
    python3 tools/lista_compras.py limpar                # remove os comprados
    python3 tools/lista_compras.py --db /tmp/x.db ...    # SQLite (sandbox)

Interface Viva: Nicky Virthy
Arquiteto: Alex Projeti
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from storage.database import BACKEND_POSTGRES, Database, DatabaseError  # noqa: E402

TABELA = "lista_compras"
COLUNAS = (
    "id", "nome", "quantidade", "categoria", "nota", "comprado",
    "criado_em", "comprado_em",
)
TAMANHO_MAX_NOME = 120
TAMANHO_MAX_CATEGORIA = 60
TAMANHO_MAX_NOTA = 300
QUANTIDADE_MAX = 9999


# ---------------------------------------------------------------------------
#  Helpers
# ---------------------------------------------------------------------------

def _agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _limpar(texto: Any) -> str:
    return " ".join(str(texto or "").split())


def normalizar(texto: Any) -> str:
    """Minúsculas, sem acento e sem pontuação — base da comparação de nomes."""
    s = unicodedata.normalize("NFKD", str(texto or ""))
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^a-z0-9]+", " ", s.lower())
    return " ".join(s.split())


def _serializar(linha: dict[str, Any]) -> dict[str, Any]:
    saida = dict(linha)
    for campo in ("criado_em", "comprado_em"):
        valor = saida.get(campo)
        if hasattr(valor, "isoformat"):
            saida[campo] = valor.isoformat()
    saida["comprado"] = bool(saida.get("comprado"))
    return saida


# ---------------------------------------------------------------------------
#  Banco de dados
# ---------------------------------------------------------------------------

def _ddl(backend: str) -> list[str]:
    """DDL idempotente da tabela (PostgreSQL em produção; SQLite no sandbox)."""
    if backend == BACKEND_POSTGRES:
        id_sql = "bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY"
        ts_sql = "timestamptz"
        agora_sql = "now()"
    else:
        id_sql = "INTEGER PRIMARY KEY AUTOINCREMENT"
        ts_sql = "TEXT"
        agora_sql = "CURRENT_TIMESTAMP"
    criar = (
        f"CREATE TABLE IF NOT EXISTS {TABELA} ("
        f"id {id_sql}, "
        "nome text NOT NULL, "
        "quantidade integer NOT NULL DEFAULT 1 CHECK (quantidade > 0), "
        "categoria text NOT NULL DEFAULT '', "
        "nota text NOT NULL DEFAULT '', "
        "comprado smallint NOT NULL DEFAULT 0 CHECK (comprado IN (0, 1)), "
        f"criado_em {ts_sql} NOT NULL DEFAULT {agora_sql}, "
        f"comprado_em {ts_sql}"
        ")"
    )
    indice = (
        f"CREATE INDEX IF NOT EXISTS {TABELA}_comprado_idx "
        f"ON {TABELA} (comprado)"
    )
    return [criar, indice]


def garantir_tabela(db: Any) -> None:
    """Cria a tabela e o índice se ainda não existirem (idempotente)."""
    for sql in _ddl(getattr(db, "backend", "sqlite")):
        db.execute(sql)


def _buscar_item(db: Any, item_id: int) -> Optional[dict[str, Any]]:
    rows = db.query(
        f"SELECT {', '.join(COLUNAS)} FROM {TABELA} WHERE id = ?",
        (int(item_id),),
    )
    return _serializar(rows[0]) if rows else None


def adicionar_item(
    db: Any,
    nome: str,
    *,
    quantidade: int = 1,
    categoria: str = "",
    nota: str = "",
) -> tuple[dict[str, Any], bool]:
    """Adiciona um produto (ou soma a quantidade se já estiver pendente).

    Devolve `(item, criado)`: `criado=False` quando havia um item PENDENTE
    com o mesmo nome (sem diferenciar maiúscula/acento) e a quantidade foi
    somada. Produto já marcado como comprado não bloqueia um novo pedido.
    """
    nome_limpo = _limpar(nome)[:TAMANHO_MAX_NOME]
    if not nome_limpo:
        raise ValueError("nome obrigatório")
    try:
        qtd = int(quantidade)
    except (TypeError, ValueError):
        raise ValueError("quantidade inválida") from None
    if qtd < 1 or qtd > QUANTIDADE_MAX:
        raise ValueError(f"quantidade deve ficar entre 1 e {QUANTIDADE_MAX}")
    categoria_limpa = _limpar(categoria)[:TAMANHO_MAX_CATEGORIA]
    nota_limpa = _limpar(nota)[:TAMANHO_MAX_NOTA]

    garantir_tabela(db)
    existente = db.query(
        f"SELECT {', '.join(COLUNAS)} FROM {TABELA} "
        "WHERE comprado = 0 AND lower(nome) = lower(?) LIMIT 1",
        (nome_limpo,),
    )
    if existente:
        atual = _serializar(existente[0])
        nova_qtd = min(int(atual["quantidade"]) + qtd, QUANTIDADE_MAX)
        db.execute(
            f"UPDATE {TABELA} SET quantidade = ?, "
            "categoria = CASE WHEN ? <> '' THEN ? ELSE categoria END, "
            "nota = CASE WHEN ? <> '' THEN ? ELSE nota END WHERE id = ?",
            (nova_qtd, categoria_limpa, categoria_limpa,
             nota_limpa, nota_limpa, atual["id"]),
        )
        return _buscar_item(db, atual["id"]) or atual, False

    db.execute(
        f"INSERT INTO {TABELA} (nome, quantidade, categoria, nota, comprado) "
        "VALUES (?, ?, ?, ?, 0)",
        (nome_limpo, qtd, categoria_limpa, nota_limpa),
    )
    rows = db.query(
        f"SELECT {', '.join(COLUNAS)} FROM {TABELA} "
        "WHERE comprado = 0 AND lower(nome) = lower(?) ORDER BY id DESC LIMIT 1",
        (nome_limpo,),
    )
    if not rows:  # pragma: no cover — inserção acabou de ocorrer
        raise DatabaseError("item inserido não foi encontrado")
    return _serializar(rows[0]), True


def listar_itens(db: Any, *, incluir_comprados: bool = True) -> list[dict[str, Any]]:
    """Itens da lista: pendentes (ordem de inclusão) e depois comprados."""
    garantir_tabela(db)
    rows = db.query(
        f"SELECT {', '.join(COLUNAS)} FROM {TABELA} ORDER BY id ASC"
    ) or []
    itens = [_serializar(r) for r in rows]
    pendentes = [i for i in itens if not i["comprado"]]
    comprados = [i for i in itens if i["comprado"]]
    # Comprados: mais recente primeiro (comprado_em, com id como desempate).
    comprados.sort(
        key=lambda i: (str(i.get("comprado_em") or ""), int(i["id"])),
        reverse=True,
    )
    if not incluir_comprados:
        return pendentes
    return pendentes + comprados


def marcar_item(
    db: Any, item_id: int, comprado: bool = True
) -> Optional[dict[str, Any]]:
    """Marca/desmarca um item como comprado; None se o id não existe."""
    garantir_tabela(db)
    atual = _buscar_item(db, item_id)
    if atual is None:
        return None
    if comprado:
        db.execute(
            f"UPDATE {TABELA} SET comprado = 1, comprado_em = ? WHERE id = ?",
            (_agora(), int(item_id)),
        )
    else:
        db.execute(
            f"UPDATE {TABELA} SET comprado = 0, comprado_em = NULL WHERE id = ?",
            (int(item_id),),
        )
    return _buscar_item(db, item_id)


def remover_item(db: Any, item_id: int) -> bool:
    """Remove um item da lista; False se o id não existe."""
    garantir_tabela(db)
    return db.execute(
        f"DELETE FROM {TABELA} WHERE id = ?", (int(item_id),)
    ) > 0


def limpar_comprados(db: Any) -> int:
    """Remove todos os itens marcados como comprados; devolve quantos saíram."""
    garantir_tabela(db)
    return db.execute(f"DELETE FROM {TABELA} WHERE comprado = 1")


# ---------------------------------------------------------------------------
#  Conferência com o Homebox (o que o dono JÁ TEM)
# ---------------------------------------------------------------------------

def _casa_nome(item_norm: str, inventario_norm: str) -> bool:
    """True quando o nome do produto corresponde ao nome no inventário.

    Três regras, da mais forte para a mais fraca:
      * um nome contido no outro ("arroz" em "arroz tipo 1");
      * todos os tokens significativos (3+ letras) de um lado estão no outro
        ("cabo hdmi" em "cabo hdmi 2m").
    Nomes com menos de 3 caracteres não casam (evita falso positivo).
    """
    if len(item_norm) < 3 or len(inventario_norm) < 3:
        return False
    if item_norm in inventario_norm or inventario_norm in item_norm:
        return True
    tokens_item = [t for t in item_norm.split() if len(t) >= 3]
    tokens_inv = [t for t in inventario_norm.split() if len(t) >= 3]
    if not tokens_item or not tokens_inv:
        return False
    conj_item, conj_inv = set(tokens_item), set(tokens_inv)
    return conj_item.issubset(conj_inv) or conj_inv.issubset(conj_item)


def conferir_homebox(
    itens: list[dict[str, Any]], *, cliente: Any = None
) -> dict[str, Any]:
    """Cruza os itens pendentes com o inventário do Homebox.

    Devolve `{"ok", "erro", "itens", "resumo"}`. Cada item ganha a chave
    `homebox` (lista de correspondências com nome/local/categoria/quantidade).
    Homebox fora do ar NÃO derruba a lista: `ok=False`, `erro` com o motivo e
    `homebox: []` em todos os itens (nunca inventa correspondência).
    """
    enriquecidos = [dict(i, homebox=[]) for i in itens]
    pendentes = [i for i in enriquecidos if not i.get("comprado")]

    inventario: list[dict[str, Any]] = []
    ok_homebox, erro = True, None
    if pendentes:
        try:
            from integrations.homebox import HomeboxError, client_padrao

            cli = cliente if cliente is not None else client_padrao()
            resposta = cli.publico(100)
            inventario = list(resposta.get("itens") or [])
        except Exception as exc:  # Homebox fora/credencial → degrada honesto
            ok_homebox = False
            erro = getattr(exc, "codigo", None) or type(exc).__name__
            detalhe = getattr(exc, "mensagem", None) or str(exc)
            erro = f"{erro}: {detalhe}"[:200]
            inventario = []

    ja_tem: list[dict[str, Any]] = []
    faltando: list[str] = []
    for item in pendentes:
        norm_item = normalizar(item.get("nome"))
        achados = [
            {
                "nome": inv.get("nome", ""),
                "local": inv.get("local", ""),
                "categoria": inv.get("categoria", ""),
                "quantidade": inv.get("quantidade", 0),
            }
            for inv in inventario
            if _casa_nome(norm_item, normalizar(inv.get("nome")))
        ]
        item["homebox"] = achados
        if achados:
            ja_tem.append({
                "id": item.get("id"),
                "nome": item.get("nome"),
                "quantidade": item.get("quantidade"),
                "homebox": achados,
            })
        else:
            faltando.append(str(item.get("nome") or ""))

    comprados = len(enriquecidos) - len(pendentes)
    resumo = {
        "pendentes": len(pendentes),
        "comprados": comprados,
        "ja_tem": ja_tem,
        "falta": faltando,
        "total_ja_tem": len(ja_tem),
        "total_falta": len(faltando),
    }
    return {
        "ok": ok_homebox,
        "erro": erro,
        "homebox_ok": ok_homebox,
        "itens": enriquecidos,
        "resumo": resumo,
    }


# ---------------------------------------------------------------------------
#  Conexão (mesmo padrão da estação meteorológica)
# ---------------------------------------------------------------------------

def resolver_dsn() -> str:
    """OD_DB_URL do ambiente ou do `.env` (nunca inventa valor)."""
    dsn = (os.environ.get("OD_DB_URL") or "").strip()
    if dsn:
        return dsn
    env = RAIZ / ".env"
    if env.exists():
        for linha in env.read_text(encoding="utf-8", errors="ignore").splitlines():
            if linha.startswith("OD_DB_URL="):
                valor = linha.split("=", 1)[1].strip().strip('"').strip("'")
                if valor:
                    return valor
    raise RuntimeError("OD_DB_URL ausente no ambiente e no .env")


def abrir_db(db_path: str = "") -> Database:
    """SQLite quando `--db` é dado (sandbox/teste); senão PostgreSQL do sistema."""
    if db_path:
        return Database(db_path, pool_size=1)
    return Database(dsn=resolver_dsn(), pool_size=1)


# ---------------------------------------------------------------------------
#  CLI
# ---------------------------------------------------------------------------

def _imprimir_humano(dados: dict[str, Any], acao: str) -> None:
    if acao in ("listar", "conferir"):
        itens = dados.get("itens") or []
        if not itens:
            print("Lista de compras vazia.")
            return
        for item in itens:
            marca = "[x]" if item["comprado"] else "[ ]"
            qtd = item["quantidade"]
            cat = f" ({item['categoria']})" if item.get("categoria") else ""
            linha = f"{marca} #{item['id']} {item['nome']} x{qtd}{cat}"
            if acao == "conferir" and not item["comprado"]:
                achados = item.get("homebox") or []
                if achados:
                    nomes = ", ".join(a["nome"] for a in achados)
                    linha += f" — já tem no Homebox: {nomes}"
                else:
                    linha += " — não está no Homebox"
            print(linha)
        if acao == "conferir":
            if not dados.get("homebox_ok"):
                print(f"Homebox indisponível: {dados.get('erro')}")
            r = dados.get("resumo") or {}
            print(
                f"Falta comprar: {r.get('total_falta', 0)} · "
                f"já tem no Homebox: {r.get('total_ja_tem', 0)} · "
                f"comprados: {r.get('comprados', 0)}"
            )
        return
    if acao == "adicionar":
        item = dados["item"]
        verbo = "Adicionado" if dados.get("criado") else "Quantidade somada"
        print(f"{verbo}: #{item['id']} {item['nome']} x{item['quantidade']}")
        return
    if acao in ("marcar", "desmarcar"):
        item = dados["item"]
        estado = "comprado" if item["comprado"] else "pendente"
        print(f"#{item['id']} {item['nome']} → {estado}")
        return
    if acao == "remover":
        print(f"Removido: #{dados['id']}")
        return
    if acao == "limpar":
        print(f"Removidos {dados['removidos']} item(ns) comprado(s).")


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Lista de compras do dono (banco do sistema)")
    ap.add_argument("acao", nargs="?", default="listar",
                    choices=["listar", "conferir", "adicionar", "marcar",
                             "desmarcar", "remover", "limpar"])
    ap.add_argument("--nome", default="", help="nome do produto (adicionar)")
    ap.add_argument("--quantidade", type=int, default=1)
    ap.add_argument("--categoria", default="")
    ap.add_argument("--nota", default="")
    ap.add_argument("--id", type=int, default=0, help="id do item")
    ap.add_argument("--db", default="", help="SQLite (sandbox/teste); default: Postgres")
    ap.add_argument("--json", action="store_true", help="saída de máquina")
    args = ap.parse_args(argv)

    db: Optional[Database] = None
    try:
        db = abrir_db(args.db)
        if args.acao == "listar":
            itens = listar_itens(db)
            saida: dict[str, Any] = {"ok": True, "itens": itens, "total": len(itens)}
        elif args.acao == "conferir":
            rel = conferir_homebox(listar_itens(db))
            saida = {"ok": True, **rel}
        elif args.acao == "adicionar":
            item, criado = adicionar_item(
                db, args.nome, quantidade=args.quantidade,
                categoria=args.categoria, nota=args.nota)
            saida = {"ok": True, "criado": criado, "item": item}
        elif args.acao in ("marcar", "desmarcar"):
            if not args.id:
                raise ValueError("--id obrigatório")
            item = marcar_item(db, args.id, comprado=(args.acao == "marcar"))
            if item is None:
                saida = {"ok": False, "erro": f"item #{args.id} não encontrado"}
            else:
                saida = {"ok": True, "item": item}
        elif args.acao == "remover":
            if not args.id:
                raise ValueError("--id obrigatório")
            removido = remover_item(db, args.id)
            saida = ({"ok": True, "id": args.id} if removido
                     else {"ok": False, "erro": f"item #{args.id} não encontrado"})
        else:  # limpar
            saida = {"ok": True, "removidos": limpar_comprados(db)}
    except (DatabaseError, RuntimeError, OSError, ValueError) as exc:
        if args.json:
            print(json.dumps({"ok": False, "erro": str(exc)}, ensure_ascii=False))
        else:
            print(f"lista_compras: falhou — {exc}", file=sys.stderr)
        return 1
    finally:
        if db is not None:
            db.close()

    if args.json:
        print(json.dumps(saida, ensure_ascii=False))
    else:
        _imprimir_humano(saida, args.acao)
    return 0 if saida.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
