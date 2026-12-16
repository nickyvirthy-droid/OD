"""
OMEGA DRAKON • CORE
Tecnologia que respira.
Módulo: core/registry.py
Descrição: Registro Mestre de peças físicas (tabela registry_items) —
           autenticidade pública verificável + posse por QR (item 2 da
           pauta de divergências, 2026-10-09).

Modelo (decisões do dono, 09/10; formato unificado 16/10 — §8.4 da
pauta de divergências fechada):
- Toda peça tem um ID PESQUISÁVEL por qualquer um (a pessoa está com a
  PEÇA na mão, não com o cartão). Padrão canônico ÚNICO cobrindo todas
  as frentes do ecossistema, SEM prefixo OD (pedido do dono):

      FRENTE-TIPO-AAAA-NNNN     ex.: NV-SJ-2026-0001
      │  │   │   └── sequência por frente+tipo+ano
      │  │   └────── ano (4 dígitos)
      │  └────────── tipo: SJ semi-joia · PE peça especial · COD códice
      │                MAN manual · AUTH protocolo · COL coleção · EMB/CART
      └───────────── frente: NV joias · PROD produtos · SYS sistemas
                      NUC núcleo · SUP suportes (livre, 2–4 letras)

- Joias são pequenas: toda peça EXCLUSIVA ganha também um CÓDIGO CURTO
  gravado (engraved_code) no padrão do Protocolo NV do Legado —
  FRENTE-SIGLA-HEX4, ex.: NV-ABI-7F3A (sem hífens: 9 caracteres).
  Auto-gerado quando o cadastro não informa; coleção vira a sigla.
  Peças públicas não exigem curto (o dono pode cadastrar um à mão).
- Consulta pública mostra o USERNAME de quem registrou (não o nome
  real) — prova de que tem dono, sem expor dados privados.
- QR = símbolo de propriedade (entregue na compra; quem tem é o dono).
  A gravação/entrega do QR vem numa etapa posterior; este módulo guarda
  o banco e a consulta.
- Peças públicas (chaveiros etc.): kind=publica, sem QR/registro de dono.

Etapa 4 — POSSE POR QR/CÓDIGO (2026-10-15, DECISÃO FINAL a–e da
ANALISE_PROJECT_NOMAD §item 2): cada peça EXCLUSIVA ganha um
`POSSE-XXXX-XXXX-XXXX-XXXX` (64 bits, `secrets`) entregue na compra
(impresso no cartão via QR). O comprador registra no APP com conta
própria (`registrar_posse`); o código é guardado SOMENTE como hash
sha256 (nunca em claro no banco — banco vazado não vira domínio). O
mesmo código destrava a regressão `registrada → vendida/estoque` no
`update()` — o bloqueio "registro_pendente_codigo_secreto" da etapa 1
nasceu esperando esta peça. Peças `publica` não têm posse (sem dono).

Evolução 1.23.0 (mesmo dia, pedido do dono "vamos melhorar"):
- Busca TOLERANTE A HÍFEN: digitar "odprod20260001" ou "nvabi7f3a"
  acha a peça igual (comparação normalizada, sem separadores).
- FOTO do produto: arquivo em photo_dir/{public_id}.{jpg|png|webp},
  servida publicamente por GET /registry/{codigo}/photo; o payload
  público traz a URL quando existe.
- SALA DE BATE-PAPO por peça: tabela registry_chat — interessados
  conversam com quem tem a peça (estoque → dono do sistema; registrada →
  @dono). Leitura pública, escrita só com conta (username), moderação
  pelo admin. Avisos ao dono no Telegram (com cooldown por peça).

Interface Viva: Nicky Virthy
Arquiteto: Alex Projeti
"""

from __future__ import annotations

import hashlib
import re
import secrets
import time
from pathlib import Path
from typing import Any, Optional

from storage import Database

__signature__ = "OD // CORE"

REGISTRY_ITEMS_SCHEMA: dict[str, str] = {
    "id": "INTEGER PRIMARY KEY",
    "public_id": "TEXT UNIQUE NOT NULL",      # NV-SJ-2026-0001 (FRENTE-TIPO-AAAA-NNNN)
    "engraved_code": "TEXT UNIQUE",           # código curto gravado na peça
    "name": "TEXT NOT NULL",
    "collection": "TEXT",                     # ex.: ABISSAL, DRAKONIS, LUMEN NOX
    "kind": "TEXT NOT NULL",                  # exclusiva | publica
    "status": "TEXT NOT NULL",                # estoque | vendida | registrada
    "price_brl": "REAL",                      # só o dono do sistema vê
    "owner_username": "TEXT",                 # username público do registrante
    "notes": "TEXT",                          # internas — nunca públicas
    "photo": "TEXT",                          # nome do arquivo da foto (ou None)
    "posse_code_hash": "TEXT",                # sha256(POSSE-…) — Etapa 4 (nunca em claro)
    "created_at": "REAL NOT NULL",
    "sold_at": "REAL",
    "registered_at": "REAL",
}

# Sala de bate-papo da peça (leitura pública / escrita com conta).
REGISTRY_CHAT_SCHEMA: dict[str, str] = {
    "id": "INTEGER PRIMARY KEY",
    "public_id": "TEXT NOT NULL",
    "username": "TEXT NOT NULL",
    "text": "TEXT NOT NULL",
    "created_at": "REAL NOT NULL",
}

# Frente NV — COLEÇÕES COM CICLO FECHADO (16/10, ordem do dono "prossiga";
# regra do PROTOCOLO_NV.md do Legado: "Coleções são ciclos fechados. Uma vez
# Encerrada, nunca é reeditada"). A ciclo é IMUTÁVEL por desenho: só existe
# criar e encerrar — sem reabrir, sem renomear, sem apagar (o histórico da
# escassez é a garantia de valor da linha).
REGISTRY_COLLECTIONS_SCHEMA: dict[str, str] = {
    "id": "INTEGER PRIMARY KEY",
    "name": "TEXT UNIQUE NOT NULL",   # ABISSAL (maiúsculas, 3–40 chars)
    "created_at": "REAL NOT NULL",
    "closed_at": "REAL",              # NULL = aberta · preenchido = encerrada (para sempre)
}

KINDS = ("exclusiva", "publica")
STATUSES = ("estoque", "vendida", "registrada")

# Formato unificado de ID (16/10 — pauta §8.4): FRENTE-TIPO-AAAA-NNNN.
# Frentes/tipos do Legado (CONSULTA RÁPIDA + REGISTRO_MESTRE + PROTOCOLO_NV)
# mais os novos do ecossistema — vocabulário livre de 2–4 letras, com os
# nomes canônicos documentados para o dono não inventar sigla duplicada.
FRENTE_PADRAO = "PROD"
TIPO_PADRAO = "PE"
FRENTES_CANONICAS = ("NV", "PROD", "SYS", "NUC", "SUP")
TIPOS_CANONICOS = ("SJ", "PE", "COD", "MAN", "AUTH", "COL", "EMB", "CART")
_SIGLA = re.compile(r"^[A-Z]{2,4}$")

# ID antigo (v1.22.0–1.32.x): OD-PROD-AAAA-NNNN — migração automática.
_LEGADO_PUBLIC_ID = re.compile(r"^OD-PROD-(\d{4})-(\d{4})$")

# Limites (foto chega em base64 JSON; texto é mensagem de bate-papo).
PHOTO_MAX_BYTES = 6 * 1024 * 1024          # 6 MB de binário decodificado
PHOTO_MIME_EXT = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
CHAT_TEXT_MAX = 2000
CHAT_PAGE_LIMIT = 200

# Campos que NUNCA saem na consulta pública (preço, anotações, PK interna,
# hash do código de posse — o hash não revela o código, mas é interno).
_PRIVATE_FIELDS = frozenset({"id", "price_brl", "notes", "posse_code_hash"})

# Campos aceitos no update administrativo (whitelist — nunca id/public_id).
_UPDATABLE = frozenset({
    "name", "collection", "kind", "status", "price_brl",
    "owner_username", "notes", "engraved_code", "sold_at", "registered_at",
})

# Código de posse (Etapa 4): POSSE- + 16 hex de `secrets` em 4 grupos de 4
# (64 bits). Guardado como sha256 da forma NORMALIZADA (maiúscula, sem
# hífens) — o comprador digita com ou sem hífen/espaço e funciona.
POSSE_PREFIXO = "POSSE"
POSSE_GRUPOS = 4          # 4 grupos de 4 caracteres hex
POSSE_TAMANHO_MIN = 10    # "POSSE" + pelo menos 5 (chute grosseiro falha)


def normalize_code(codigo: str) -> str:
    """Normaliza um código para busca tolerante: maiúsculas sem separadores.

    "od-prod-2026-0001", "OD PROD 2026 0001" e "odprod20260001" viram o
    mesmo alvo — a pessoa muitas vezes lê o número gravado e re-digita
    sem os hífens.
    """
    return re.sub(r"[^A-Z0-9]", "", str(codigo or "").upper())


def normalize_posse(codigo_posse: str) -> str:
    """Normaliza o código de posse para comparação: maiúsculas sem hífens.

    "posse-abcd-efgh-jkkl-mnop", "posse abcd efgh…" e a forma crua
    "posseabcdefgh…" viram o MESMO alvo — o hash é gravado desta forma,
    então o comprador digita/cola do jeito que conseguir.
    """
    return re.sub(r"[^A-Z0-9]", "", str(codigo_posse or "").upper())


def _posse_hash(codigo_normalizado: str) -> str:
    """sha256 hex da forma normalizada — o banco guarda SÓ isto."""
    return hashlib.sha256(codigo_normalizado.encode("utf-8")).hexdigest()


class RegistryStore:
    """Registro Mestre de peças sobre o Database do sistema."""

    def __init__(self, database: Database, photo_dir: Optional[Path] = None) -> None:
        self._db = database
        self._photo_dir = Path(photo_dir) if photo_dir else None
        database.create_table("registry_items", REGISTRY_ITEMS_SCHEMA)
        database.create_table("registry_chat", REGISTRY_CHAT_SCHEMA)
        # Frente NV — coleções com ciclo fechado (16/10).
        database.create_table("registry_collections",
                              REGISTRY_COLLECTIONS_SCHEMA)
        # Migração da coluna photo: a tabela nasceu antes dela (1.23.0) e
        # create_table é IF NOT EXISTS — sozinho não adiciona coluna nova.
        self._ensure_column("registry_items", "photo", "TEXT")
        # Etapa 4 (2026-10-15): hash do código de posse (QR) — mesma
        # mecânica da photo (coluna nova em tabela antiga).
        self._ensure_column("registry_items", "posse_code_hash", "TEXT")
        if self._photo_dir is not None:
            self._photo_dir.mkdir(parents=True, exist_ok=True)

    def _ensure_column(self, table: str, column: str, type_sql: str) -> None:
        cols = {str(c.get("name") or c.get("column_name") or "")
                for c in self._db.table_info(table)}
        if column not in cols:
            self._db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {type_sql}")

    # ------------------------------------------------------------------#
    # Identificação (formato unificado 16/10)                            #
    # ------------------------------------------------------------------#
    @staticmethod
    def _validar_sigla(valor: str, campo: str) -> str:
        """Frente/tipo: 2–4 letras maiúsculas (livre, mas com forma fixa)."""
        sigla = str(valor or "").strip().upper()
        if not _SIGLA.match(sigla):
            raise ValueError(f"{campo}_invalido")
        return sigla

    def _next_public_id(self, frente: str, tipo: str) -> str:
        """Próximo ID canônico: FRENTE-TIPO-AAAA-NNNN do ano corrente.

        A sequência é POR frente+tipo+ano (NV-SJ-2026-0001 não consome
        o número de PROD-PE-2026-0001).
        """
        year = time.localtime().tm_year
        prefix = f"{frente}-{tipo}-{year}-"
        seq = 0
        for row in self._db.query(
            "SELECT public_id FROM registry_items WHERE public_id LIKE ?",
            (prefix + "%",),
        ):
            tail = str(row.get("public_id") or "").rsplit("-", 1)[-1]
            if tail.isdigit():
                seq = max(seq, int(tail))
        return f"{prefix}{seq + 1:04d}"

    def _proximo_curto(self, frente: str, sigla: str) -> str:
        """Código curto gravado no padrão do Protocolo NV: FRENTE-SIGLA-HEX4.

        4 hex = 65k combinações por sigla; colisão (improvável) tenta de
        novo — o UNIQUE do banco é a garantia final.
        """
        for _ in range(50):
            curto = f"{frente}-{sigla}-{secrets.token_hex(2).upper()}"
            if self.get(curto) is None:
                return curto
        raise ValueError("curto_sem_sorte")  # pragma: no cover

    # ------------------------------------------------------------------#
    # Migração do ID antigo (OD-PROD-AAAA-NNNN → FRENTE-TIPO-AAAA-NNNN)  #
    # ------------------------------------------------------------------#
    def migrar_ids_legados(self) -> list[tuple[str, str]]:
        """Reescreve IDs no formato antigo v1.22–1.32 para o unificado.

        Regra determinística (as 6 peças de teste são todas do dono):
        exclusiva → NV-SJ (joia) e pública → PROD-PE (produto comum) —
        a frente/tipo correta de cada peça pode ser ajustada depois pelo
        admin (update nunca mexe em public_id; regenerar não existe).

        Idempotente: rodar de novo não encontra nada. Retorna os pares
        (antes, depois) para o log/registro.
        """
        mudancas: list[tuple[str, str]] = []
        for row in self._db.query("SELECT * FROM registry_items ORDER BY id"):
            antigo = str(row.get("public_id") or "")
            match = _LEGADO_PUBLIC_ID.match(antigo)
            if match is None:
                continue
            ano, seq = match.groups()
            frente, tipo = (
                ("NV", "SJ") if row.get("kind") == "exclusiva"
                else ("PROD", "PE")
            )
            novo = f"{frente}-{tipo}-{ano}-{seq}"
            # Foto segue o public_id no nome do arquivo.
            foto = str(row.get("photo") or "")
            if foto and foto.startswith(f"{antigo}."):
                ext = foto.rsplit(".", 1)[-1]
                nova_foto = f"{novo}.{ext}"
                origem = self._photo_dir / foto if self._photo_dir else None
                if origem is not None and origem.is_file():
                    (self._photo_dir / nova_foto).write_bytes(origem.read_bytes())
                    origem.unlink(missing_ok=True)
                self._db.execute(
                    "UPDATE registry_items SET photo = ? WHERE public_id = ?",
                    (nova_foto, antigo),
                )
            self._db.execute(
                "UPDATE registry_items SET public_id = ? WHERE public_id = ?",
                (novo, antigo),
            )
            self._db.execute(
                "UPDATE registry_chat SET public_id = ? WHERE public_id = ?",
                (novo, antigo),
            )
            mudancas.append((antigo, novo))
        return mudancas

    # ------------------------------------------------------------------#
    # Coleções da frente NV — CICLO FECHADO (16/10)                     #
    # ------------------------------------------------------------------#
    @staticmethod
    def _normalizar_colecao(name: str) -> str:
        nome = str(name or "").strip().upper()
        if not (3 <= len(nome) <= 40) or not all(
            c.isalnum() or c in " -'" for c in nome
        ) or not any(c.isalnum() for c in nome):
            raise ValueError("colecao_nome_invalido")
        return nome

    def get_colecao(self, name: str) -> Optional[dict[str, Any]]:
        """Coleção por nome normalizado (None se não existe como entidade)."""
        rows = self._db.query(
            "SELECT * FROM registry_collections WHERE name = ?",
            (self._normalizar_colecao(name),),
        )
        return dict(rows[0]) if rows else None

    def criar_colecao(self, name: str) -> dict[str, Any]:
        """Abre um novo ciclo de coleção (estado: aberta).

        Regra do PROTOCOLO_NV.md (Legado): "Coleções são ciclos fechados".
        Nome único — duplicada = erro (não existe 'reabrir' ciclo velho).
        """
        nome = self._normalizar_colecao(name)
        if self.get_colecao(nome) is not None:
            raise ValueError("colecao_ja_existe")
        row = {"name": nome, "created_at": time.time(), "closed_at": None}
        self._db.execute(
            "INSERT INTO registry_collections (name, created_at, closed_at) "
            "VALUES (?,?,?)",
            (row["name"], row["created_at"], None),
        )
        return row

    def encerrar_colecao(self, name: str) -> dict[str, Any]:
        """Encerra o ciclo — PARA SEMPRE (regra do Legado: nunca reeditada).

        Não existe reabrir: a segunda tentativa é erro `colecao_ja_encerrada`.
        A escassez é a garantia de valor da linha; o histórico não se mexe.
        """
        col = self.get_colecao(name)
        if col is None:
            raise ValueError("colecao_inexistente")
        if col["closed_at"] is not None:
            raise ValueError("colecao_ja_encerrada")
        fechada_em = time.time()
        self._db.execute(
            "UPDATE registry_collections SET closed_at = ? WHERE name = ?",
            (fechada_em, col["name"]),
        )
        col["closed_at"] = fechada_em
        return col

    def listar_colecoes(self) -> list[dict[str, Any]]:
        """Todas as coleções (abertas primeiro) com contagem de peças."""
        saida: list[dict[str, Any]] = []
        for row in self._db.query(
            "SELECT * FROM registry_collections ORDER BY closed_at IS NOT NULL,"
            " created_at"
        ):
            col = dict(row)
            col["pecas"] = int(self._db.query(
                "SELECT COUNT(*) AS n FROM registry_items WHERE collection = ?",
                (col["name"],),
            )[0]["n"])
            col["aberta"] = col["closed_at"] is None
            saida.append(col)
        return saida

    def colecao_de_peca(self, colecao: Optional[str]) -> Optional[str]:
        """Status do ciclo da coleção de uma peça: aberta | encerrada | None.

        Peça sem coleção ou com coleção que nunca virou entidade (criadas
        antes desta frente) devolve None — a verificação não mente.
        """
        if not colecao:
            return None
        try:
            col = self.get_colecao(str(colecao))
        except ValueError:
            # Nome fora da regra de coleção (3–40 alfanuméricos, ex.: "OD"
            # cadastrado antes desta frente) não é entidade: devolve None em
            # vez de derrubar a consulta pública (verify_public e a loja
            # chamam este método para toda peça do catálogo). Medido em
            # 16/12: PROD-PE-2026-0004 com collection "OD" fazia GET /registry
            # responder 500 ValueError e a loja dizia "Catálogo indisponível".
            return None
        if col is None:
            return None
        return "aberta" if col["closed_at"] is None else "encerrada"

    def criar_colecoes_de_pecas(self) -> list[str]:
        """Migração de boot: toda coleção citada por peça NV que ainda não é
        entidade vira uma coleção ABERTA (idempotente). As peças anteriores
        a esta frente não podem ficar órfãs — o dono encerra o ciclo quando
        quiser. Devolve os nomes criados (para o log)."""
        criadas: list[str] = []
        for row in self._db.query(
            "SELECT DISTINCT collection FROM registry_items "
            "WHERE collection IS NOT NULL AND public_id LIKE 'NV-%'"
        ):
            nome = str(row["collection"])
            if self.get_colecao(nome) is None:
                self.criar_colecao(nome)
                criadas.append(nome)
        return sorted(criadas)

    # ------------------------------------------------------------------#
    # CRUD (admin)                                                       #
    # ------------------------------------------------------------------#
    def create(
        self,
        *,
        name: str,
        kind: str,
        frente: Optional[str] = None,
        tipo: Optional[str] = None,
        collection: Optional[str] = None,
        engraved_code: Optional[str] = None,
        price_brl: Optional[float] = None,
        notes: Optional[str] = None,
    ) -> dict[str, Any]:
        """Cadastra uma peça nova (estado inicial: estoque).

        `frente`/`tipo` montam o ID canônico (FRENTE-TIPO-AAAA-NNNN);
        padrão PROD-PE. Peça EXCLUSIVA sem `engraved_code` ganha um
        código curto auto-gerado (FRENTE-SIGLA-HEX4) — joia pequena
        sempre tem algo gravável. Código informado duplicado = 400.

        Frente NV (ciclo fechado do PROTOCOLO_NV): a coleção é OBRIGATÓRIA
        e precisa existir como entidade ABERTA — peça não entra em ciclo
        encerrado (`colecao_ausente` / `colecao_encerrada`).
        """
        name = str(name or "").strip()
        if not name:
            raise ValueError("nome_obrigatorio")
        kind = str(kind or "").strip().lower()
        if kind not in KINDS:
            raise ValueError("kind_invalido")
        frente_nova = self._validar_sigla(frente or FRENTE_PADRAO, "frente")
        tipo_novo = self._validar_sigla(tipo or TIPO_PADRAO, "tipo")
        code = (str(engraved_code).strip().upper() or None) if engraved_code else None
        if code is not None and self.get(code) is not None:
            raise ValueError("codigo_duplicado")
        colecao = (str(collection).strip().upper() or None) if collection else None
        if frente_nova == "NV":
            if colecao is None:
                raise ValueError("colecao_obrigatoria_nv")
            if self.colecao_de_peca(colecao) is None:
                raise ValueError("colecao_ausente")
            if self.colecao_de_peca(colecao) != "aberta":
                raise ValueError("colecao_encerrada")
        elif colecao is not None and \
                self.colecao_de_peca(colecao) == "encerrada":
            # não-NV: coleção continua livre (texto) — mas um ciclo já
            # ENCERRADO não recebe peça nova, de linha nenhuma.
            raise ValueError("colecao_encerrada")
        if code is None and kind == "exclusiva":
            sigla = (colecao or name)[:3].upper()
            sigla = re.sub(r"[^A-Z]", "", sigla) or "GEN"
            code = self._proximo_curto(frente_nova, sigla)
        row = {
            "public_id": self._next_public_id(frente_nova, tipo_novo),
            "engraved_code": code,
            "name": name,
            "collection": colecao,
            "kind": kind,
            "status": "estoque",
            "price_brl": float(price_brl) if price_brl is not None else None,
            "owner_username": None,
            "notes": str(notes) if notes else None,
            "created_at": time.time(),
            "sold_at": None,
            "registered_at": None,
        }
        self._db.execute(
            "INSERT INTO registry_items (public_id, engraved_code, name, "
            "collection, kind, status, price_brl, owner_username, notes, "
            "created_at, sold_at, registered_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                row["public_id"], row["engraved_code"], row["name"],
                row["collection"], row["kind"], row["status"], row["price_brl"],
                row["owner_username"], row["notes"], row["created_at"],
                row["sold_at"], row["registered_at"],
            ),
        )
        return dict(row)

    def get(self, codigo: str) -> Optional[dict[str, Any]]:
        """Busca por public_id OU código gravado — tolerante a hífens.

        Primeiro tenta exato (rápido, índice UNIQUE); sem match, compara
        a versão NORMALIZADA (maiúsculas, sem separadores) de todos os
        cadastros — "odprod20260001" e "NVABI7F3A" acham a peça.
        """
        cod = str(codigo or "").strip().upper()
        if not cod:
            return None
        rows = self._db.query(
            "SELECT * FROM registry_items WHERE public_id = ? OR engraved_code = ?",
            (cod, cod),
        )
        if rows:
            return dict(rows[0])
        alvo = normalize_code(cod)
        if not alvo:
            return None
        for row in self._db.query("SELECT * FROM registry_items"):
            if alvo in (normalize_code(row.get("public_id")),
                        normalize_code(row.get("engraved_code"))):
                return dict(row)
        return None

    def list_all(self) -> list[dict[str, Any]]:
        """Lista completa (admin — inclui preço e notas)."""
        return [dict(r) for r in self._db.query(
            "SELECT * FROM registry_items ORDER BY id"
        )]

    def delete(self, codigo: str) -> bool:
        """Remove uma peça (admin — limpeza de cadastros de teste).

        Leva junto a foto (arquivo) e a sala de bate-papo da peça.

        Returns:
            True se removeu; False se o código não existe.
        """
        item = self.get(codigo)
        if item is None:
            return False
        self._db.execute(
            "DELETE FROM registry_items WHERE public_id = ?",
            (item["public_id"],),
        )
        self._db.execute(
            "DELETE FROM registry_chat WHERE public_id = ?",
            (item["public_id"],),
        )
        path = self._photo_file(item)
        if path is not None:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
        return True

    def update(self, codigo: str, **fields: Any) -> Optional[dict[str, Any]]:
        """Atualiza campos permitidos (whitelist) e coerência de estados.

        `codigo` identifica a peça (public_id ou engraved_code); campos
        fora da whitelist (id, public_id) são ignorados — nunca mudam.

        Transições (pedido do dono, 09/10):
        - vendida → estoque = DESFAZER VENDA (o comprador desistiu antes
          de concluir): volta para o estoque e o carimbo sold_at é
          apagado — a peça não foi vendida de verdade.
        - registrada → qualquer coisa ABAIXO exige o **código de posse**
          da peça (`posse_code` no body, Etapa 4): a prova secreta que o
          bloqueio "registro_pendente_codigo_secreto" esperava. Sem o
          código válido o registro nunca é apagado (nem por acidente);
          com ele, o dono desfaz e o username/carimbos são limpos.
        """
        item = self.get(codigo)
        if item is None:
            return None
        posse_code = fields.pop("posse_code", None)  # não é coluna
        novo_status = fields.get("status")
        if isinstance(novo_status, str):
            novo_status = novo_status.strip().lower()
        # Ciclo fechado (frente NV): peça NV só muda de coleção para um
        # ciclo ABERTO — e peça já dentro de ciclo ENCERRADO não sai (o
        # histórico da escassez não se mexe). Não-NV mantém coleção livre
        # (texto), exceto se nomear um ciclo já encerrado: encerrada não
        # recebe peça nova, de frente nenhuma.
        if "collection" in fields:
            nova_colecao = (str(fields["collection"]).strip().upper()
                            or None) if fields["collection"] else None
            fields["collection"] = nova_colecao  # grava o valor testado
            eh_nv = str(item.get("public_id") or "").startswith("NV-")
            if eh_nv:
                if nova_colecao is None:
                    raise ValueError("colecao_obrigatoria_nv")
                status_ciclo = self.colecao_de_peca(nova_colecao)
                if status_ciclo is None:
                    raise ValueError("colecao_ausente")
                if status_ciclo != "aberta":
                    raise ValueError("colecao_encerrada")
                if item.get("collection") and \
                        self.colecao_de_peca(item["collection"]) == "encerrada":
                    raise ValueError("peca_em_ciclo_encerrado")
            elif nova_colecao is not None and \
                    self.colecao_de_peca(nova_colecao) == "encerrada":
                raise ValueError("colecao_encerrada")
        # Posse registrada só cai com o código secreto da peça (Etapa 4).
        if item.get("status") == "registrada" and novo_status in (
            "estoque", "vendida",
        ):
            if not self.posse_valida(item, posse_code):
                raise ValueError("registro_pendente_codigo_secreto")
        sets: list[str] = []
        params: list[Any] = []
        for key, value in fields.items():
            if key not in _UPDATABLE:
                continue
            if key == "kind":
                value = str(value or "").strip().lower()
                if value not in KINDS:
                    raise ValueError("kind_invalido")
            if key == "status":
                value = str(value or "").strip().lower()
                if value not in STATUSES:
                    raise ValueError("status_invalido")
                # Coerência: registrar exige dono (username).
                if value == "registrada" and not (
                    fields.get("owner_username") or item.get("owner_username")
                ):
                    raise ValueError("registrada_sem_dono")
            if key == "engraved_code" and value:
                value = str(value).strip().upper()
            sets.append(f"{key} = ?")
            params.append(value)
        if not sets:
            return item
        # Coerência de tempo: a transição grava o carimbo sozinha.
        if novo_status == "vendida" and not item.get("sold_at") \
                and not fields.get("sold_at"):
            sets.append("sold_at = ?")
            params.append(time.time())
        elif novo_status == "registrada" and not item.get("registered_at") \
                and not fields.get("registered_at"):
            sets.append("registered_at = ?")
            params.append(time.time())
        elif novo_status == "estoque" and item.get("status") != "estoque":
            # Desfazer venda: a peça nunca saiu de fato — apaga os
            # carimbos de venda/registro junto (nada de estoque "vendido").
            sets.append("sold_at = NULL")
            sets.append("registered_at = NULL")
        # Desfazer REGISTRO (Etapa 4, com código de posse): a peça deixa
        # de ter dono — username e carimbo de registro não sobrevivem à
        # regressão (estoque E vendida; sold_at fica quando é "vendida",
        # a venda continua sendo a mesma).
        if item.get("status") == "registrada" and novo_status in (
            "estoque", "vendida",
        ):
            sets.append("owner_username = NULL")
            if "registered_at = NULL" not in sets:
                sets.append("registered_at = NULL")
            if novo_status == "estoque":
                sets.append("sold_at = NULL")
        params.append(item["public_id"])
        self._db.execute(
            f"UPDATE registry_items SET {', '.join(sets)} WHERE public_id = ?",
            tuple(params),
        )
        return self.get(item["public_id"])

    # ------------------------------------------------------------------#
    # Posse por QR/código (Etapa 4 — 2026-10-15)                        #
    # ------------------------------------------------------------------#
    def gerar_posse(self, public_id: str) -> dict[str, Any]:
        """Gera (ou regenera) o código de posse de uma peça EXCLUSIVA.

        O código sai em claro UMA vez (o dono imprime no cartão/QR);
        o banco guarda só o sha256 normalizado. Regenerar invalida o
        anterior na hora — cartão perdido vira código novo.

        Raises:
            ValueError: "peca_inexistente" ou "publica_sem_posse"
                (peça pública é linha sem dono — não tem QR de posse).
        """
        item = self.get(public_id)
        if item is None:
            raise ValueError("peca_inexistente")
        if item.get("kind") != "exclusiva":
            raise ValueError("publica_sem_posse")
        bruto = secrets.token_hex(8).upper()  # 16 hex = 64 bits
        grupos = "-".join(
            bruto[i:i + 4] for i in range(0, len(bruto), 4)
        )
        codigo = f"{POSSE_PREFIXO}-{grupos}"
        self._db.execute(
            "UPDATE registry_items SET posse_code_hash = ? "
            "WHERE public_id = ?",
            (_posse_hash(normalize_posse(codigo)), item["public_id"]),
        )
        return {
            "public_id": item["public_id"],
            "codigo_posse": codigo,
            "regenerado": bool(item.get("posse_code_hash")),
        }

    def posse_valida(self, item: dict[str, Any],
                     codigo_posse: Any) -> bool:
        """O código bate com o hash da peça? (False para vazio/bizarro.)"""
        if not codigo_posse or not item.get("posse_code_hash"):
            return False
        norm = normalize_posse(codigo_posse)
        if not norm.startswith(POSSE_PREFIXO) or len(norm) < POSSE_TAMANHO_MIN:
            return False
        return _posse_hash(norm) == item["posse_code_hash"]

    def registrar_posse(self, codigo_posse: str,
                        username: str) -> dict[str, Any]:
        """Comprador registra a peça no PRÓPRIO nome com o código do QR.

        Qualquer status abaixo de "registrada" aceita (estoque ou
        vendida — a peça está fisicamente com o comprador; a realidade
        vence o fluxo). Peça pública não registra (não tem dono).

        Returns:
            A projeção PÚBLICA da peça (o comprador vê o selo novo).

        Raises:
            ValueError: "posse_invalida" (código não existe — mesma
                resposta para chute e para peça sem código, sem oráculo)
                ou "ja_registrada" (já tem dono; só sai com o código no
                update do admin).
        """
        username = str(username or "").strip().lstrip("@")
        if not username:
            raise ValueError("username_obrigatorio")
        norm = normalize_posse(codigo_posse)
        alvo = None
        if norm.startswith(POSSE_PREFIXO) and len(norm) >= POSSE_TAMANHO_MIN:
            digest = _posse_hash(norm)
            rows = self._db.query(
                "SELECT * FROM registry_items WHERE posse_code_hash = ?",
                (digest,),
            )
            if rows:
                alvo = dict(rows[0])
        if alvo is None or alvo.get("kind") != "exclusiva":
            raise ValueError("posse_invalida")
        if alvo.get("status") == "registrada":
            raise ValueError("ja_registrada")
        self._db.execute(
            "UPDATE registry_items SET status = 'registrada', "
            "owner_username = ?, registered_at = ? "
            "WHERE public_id = ?",
            (username, time.time(), alvo["public_id"]),
        )
        return self.verify_public(alvo["public_id"])

    # ------------------------------------------------------------------#
    # Consulta pública                                                   #
    # ------------------------------------------------------------------#
    def verify_public(self, codigo: str) -> Optional[dict[str, Any]]:
        """Projeção PÚBLICA de uma peça: nunca expõe preço/notas/PK."""
        item = self.get(codigo)
        if item is None:
            return None
        public = {k: v for k, v in item.items() if k not in _PRIVATE_FIELDS}
        # Username só aparece quando a peça foi registrada (comprador dono).
        if item.get("status") != "registrada":
            public["owner_username"] = None
        public["registered"] = item.get("status") == "registrada"
        # Ciclo da coleção (frente NV): aberta | encerrada — a peça mostra
        # se o ciclo ainda aceita irmãs (escassez visível a quem verifica).
        public["collection_status"] = self.colecao_de_peca(item.get("collection"))
        # Foto: o público recebe a URL de serviço, nunca o nome do arquivo.
        public["photo"] = (
            f"/registry/{item['public_id']}/photo" if item.get("photo") else None
        )
        return public

    # ------------------------------------------------------------------#
    # Foto do produto                                                    #
    # ------------------------------------------------------------------#
    def _photo_file(self, item: dict[str, Any]) -> Optional[Path]:
        """Arquivo da foto de uma peça (None se sem foto ou sem diretório)."""
        if self._photo_dir is None or not item.get("photo"):
            return None
        return self._photo_dir / str(item["photo"])

    def save_photo(self, codigo: str, data: bytes, mime: str) -> Optional[str]:
        """Grava/substitui a foto da peça. Retorna o nome do arquivo.

        Raises:
            ValueError: peça inexistente, mime não suportado ou grande demais.
        """
        item = self.get(codigo)
        if item is None:
            raise ValueError("peca_inexistente")
        if self._photo_dir is None:
            raise ValueError("foto_indisponivel")
        mime = str(mime or "").strip().lower()
        ext = PHOTO_MIME_EXT.get(mime)
        if ext is None:
            raise ValueError("formato_invalido")
        if len(data) > PHOTO_MAX_BYTES:
            raise ValueError("foto_grande_demais")
        if not data:
            raise ValueError("foto_vazia")
        # Nome de arquivo segue o public_id — troca de foto substitui o arquivo.
        filename = f"{item['public_id']}{ext}"
        (self._photo_dir / filename).write_bytes(data)
        antigo = item.get("photo")
        self._db.execute(
            "UPDATE registry_items SET photo = ? WHERE public_id = ?",
            (filename, item["public_id"]),
        )
        if antigo and antigo != filename:
            try:
                (self._photo_dir / str(antigo)).unlink(missing_ok=True)
            except OSError:
                pass
        return filename

    def photo_path(self, codigo: str) -> Optional[Path]:
        """Arquivo da foto para servir (None: sem foto/desativada)."""
        item = self.get(codigo)
        if item is None:
            return None
        path = self._photo_file(item)
        if path is not None and not path.is_file():
            return None
        return path

    # ------------------------------------------------------------------#
    # Sala de bate-papo da peça                                          #
    # ------------------------------------------------------------------#
    def chat_post(self, codigo: str, username: str, text: str) -> dict[str, Any]:
        """Publica uma mensagem na sala da peça.

        Raises:
            ValueError: peça inexistente, texto vazio/grande ou sem sala.
        """
        item = self.get(codigo)
        if item is None:
            raise ValueError("peca_inexistente")
        username = str(username or "").strip()
        text = str(text or "").strip()
        if not username:
            raise ValueError("username_obrigatorio")
        if not text:
            raise ValueError("texto_vazio")
        if len(text) > CHAT_TEXT_MAX:
            raise ValueError("texto_longo")
        created = time.time()
        self._db.execute(
            "INSERT INTO registry_chat (public_id, username, text, created_at) "
            "VALUES (?,?,?,?)",
            (item["public_id"], username, text, created),
        )
        rows = self._db.query(
            "SELECT * FROM registry_chat WHERE public_id = ? ORDER BY id DESC "
            "LIMIT 1",
            (item["public_id"],),
        )
        return dict(rows[0]) if rows else {
            "public_id": item["public_id"], "username": username,
            "text": text, "created_at": created,
        }

    def chat_messages(
        self, codigo: str, since_id: int = 0, limit: int = CHAT_PAGE_LIMIT,
    ) -> Optional[list[dict[str, Any]]]:
        """Mensagens da sala (cronológica). None se a peça não existe."""
        item = self.get(codigo)
        if item is None:
            return None
        limit = max(1, min(int(limit or CHAT_PAGE_LIMIT), CHAT_PAGE_LIMIT))
        rows = self._db.query(
            "SELECT * FROM registry_chat WHERE public_id = ? AND id > ? "
            "ORDER BY id LIMIT ?",
            (item["public_id"], int(since_id or 0), limit),
        )
        return [dict(r) for r in rows]

    def chat_delete(self, codigo: str, msg_id: int) -> bool:
        """Apaga uma mensagem da sala (moderação do admin)."""
        item = self.get(codigo)
        if item is None:
            return False
        removed = self._db.execute(
            "DELETE FROM registry_chat WHERE public_id = ? AND id = ?",
            (item["public_id"], int(msg_id)),
        )
        return bool(removed)
