"""
OMEGA DRAKON • CORE
Tecnologia que respira.
Módulo: memory/history.py
Descrição: Histórico de conversas por usuário/perfil com persistência JSON
           e formatação ChatML para o LLM local.
Interface Viva: Nicky Virthy
Arquiteto: Alex Projeti

Baseado em:
  - Nicky storage/conversation_history.py
  - ROADMAP_ABSORCAO.md Fase 2, item 2.1
  - Tabela legada conversation_messages (user_id, profile, role, content,
    llm_used, created_at)

Architecture:
    O histórico persiste em arquivos JSON separados por usuário e perfil:
        data/conversations/{user_id}/{profile}.json
    Cada arquivo guarda até `max_entries` mensagens (mais recentes). Em
    memória, tudo é carregado via load_all() no startup. A saída ChatML
    (<|im_start|>/<|im_end|>) é consumida pelo cliente do LLM local.

Usage:
    from memory.history import ConversationHistory

    history = ConversationHistory(base_dir="data/conversations")
    history.load_all()

    history.add_interaction("alex", "guardian", "Bom dia!", "Olá, Alex!")
    msgs = history.get_history("alex", "guardian")
    chatml = history.get_chatml("alex", "guardian", system_prompt="Você é Nicky.")
"""

from __future__ import annotations

import json
from core.logger import make_audit_nicky
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from storage.database import Database

_audit_nicky = make_audit_nicky("omega.memory.history")

__signature__ = "OD // CORE"

# -- Idempotência de turno (pendência 22, causa raiz corrigida em 1.49.29) --
# Clientes reenviam o mesmo texto quando o transporte falha depois de a
# mensagem já ter chegado (chat web: WS → REST; app: URI WS alternativa e
# `on OdNetworkError` → nova URL). Sem guarda, cada reenvio virava um turno
# novo no histórico (59 excedentes medidos na 1.49.20).
DEDUP_JANELA_S = 300.0
# A coluna ts é `real` (float4): em ~1,8e9 a granularidade é ~128s, então o
# valor gravado pode ficar até ~64s "no futuro" do relógio real. A margem
# evita falso negativo na comparação com time.time().
DEDUP_MARGEM_S = 64.0





# ---------------------------------------------------------------------------
# ChatML
# ---------------------------------------------------------------------------

IM_START = "<|im_start|>"
IM_END = "<|im_end|>"


def build_chatml(messages: list[Any], system_prompt: str = "") -> str:
    """Constrói uma string no formato ChatML a partir de mensagens.

    Suporta objetos com atributos `.role`/`.content` (Message) ou dicts
    com chaves "role"/"content". Se `system_prompt` for fornecido, ele é
    prependido como mensagem de sistema.

    Returns:
        String ChatML, ex:
        <|im_start|>system
        Você é Nicky.<|im_end|>
        <|im_start|>user
        Olá!<|im_end|>
    """
    parts: list[str] = []
    if system_prompt:
        parts.append(f"{IM_START}system\n{system_prompt}{IM_END}")
    for msg in messages:
        role = getattr(msg, "role", None) or msg.get("role", "user")
        content = getattr(msg, "content", None) or msg.get("content", "")
        parts.append(f"{IM_START}{role}\n{content}{IM_END}")
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# Message
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class Message:
    """Uma mensagem de conversa (imutável)."""

    role: str  # "system" | "user" | "assistant"
    content: str
    ts: float = field(default_factory=time.time)
    llm_used: str = ""
    id: Optional[int] = None  # PK no banco (None em modo JSON/memória)

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "role": self.role,
            "content": self.content,
            "ts": self.ts,
            "llm_used": self.llm_used,
        }
        if self.id is not None:
            payload["id"] = self.id
        return payload

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Message":
        return cls(
            role=data["role"],
            content=data["content"],
            ts=data.get("ts", time.time()),
            llm_used=data.get("llm_used", ""),
        )


# ---------------------------------------------------------------------------
# ConversationHistory
# ---------------------------------------------------------------------------

class ConversationHistory:
    """Histórico de conversas por usuário/perfil.

    Persiste em JSON (default) ou Database (quando injetada).

    Attributes:
        base_dir:    Diretório raiz dos arquivos de histórico (JSON).
        max_entries: Número máximo de mensagens mantidas por conversa.
        users:       Cache em memória: user_id -> profile -> list[Message].
        _database:   Database Layer opcional (取代 JSON quando presente).
    """

    def __init__(
        self,
        *,
        base_dir: str | Path = "data/conversations",
        max_entries: int = 20,
        database: Optional["Database"] = None,
    ) -> None:
        self._base_dir = Path(base_dir)
        self._max_entries = max(1, max_entries)
        self._users: dict[str, dict[str, list[Message]]] = {}
        self._lock = threading.RLock()
        self._database = database
        if self._database is not None:
            from memory.adapters import CONVERSATION_MESSAGES_SCHEMA
            self._database.create_table(
                "conversation_messages", CONVERSATION_MESSAGES_SCHEMA
            )

    # -- Lifecycle -----------------------------------------------------------

    def load_all(self) -> int:
        """Carrega todo o histórico do disco/DB para a memória.

        Returns:
            Número de conversas (user/profile) carregadas.
        """
        if self._database is not None:
            return self._load_all_db()
        with self._lock:
            self._users.clear()
            count = 0
            if not self._base_dir.exists():
                return 0
            for user_dir in sorted(self._base_dir.iterdir()):
                if not user_dir.is_dir():
                    continue
                for profile_file in sorted(user_dir.glob("*.json")):
                    profile = profile_file.stem
                    messages = self._read_file(user_dir.name, profile)
                    if messages:
                        self._users.setdefault(user_dir.name, {})[profile] = messages
                        count += 1
            _audit_nicky("INFO", "History loaded", conversations=count)
            return count

    def _load_all_db(self) -> int:
        """Carrega histórico do Database para a memória."""
        db = self._database
        with self._lock:
            self._users.clear()
            rows = db.query(
                "SELECT user_id, profile, role, content, ts, llm_used "
                "FROM conversation_messages "
                "ORDER BY ts"
            )
            count = 0
            for row in rows:
                uid = row["user_id"]
                prof = row["profile"]
                msg = Message(
                    role=row["role"],
                    content=row["content"],
                    ts=row["ts"],
                    llm_used=row.get("llm_used", ""),
                )
                conv = self._users.setdefault(uid, {}).setdefault(prof, [])
                conv.append(msg)
            # Trim excesso por conversa
            for uid_profiles in self._users.values():
                for prof, conv in uid_profiles.items():
                    self._trim(conv)
                    if conv:
                        count += 1
            _audit_nicky("INFO", "History loaded (db)", conversations=count)
            return count

    # -- Escrita -------------------------------------------------------------

    def add_message(
        self,
        user_id: str,
        profile: str,
        role: str,
        content: str,
        *,
        llm_used: str = "",
    ) -> Message:
        """Adiciona uma mensagem avulsa à conversa e persiste."""
        msg = Message(role=role, content=content, llm_used=llm_used)
        if self._database is not None:
            self._database.execute(
                "INSERT INTO conversation_messages "
                "(user_id, profile, role, content, ts, llm_used) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (user_id, profile, role, content, msg.ts, llm_used),
            )
            with self._lock:
                conv = self._users.setdefault(user_id, {}).setdefault(profile, [])
                conv.append(msg)
                self._trim(conv)
        else:
            with self._lock:
                conv = self._get_conversation(user_id, profile)
                conv.append(msg)
                self._trim(conv)
                self._write(user_id, profile, conv)
        return msg

    def _duplicado_recente(
        self,
        user_id: str,
        profile: str,
        content: str,
        now: float,
    ) -> bool:
        """True se o MESMO texto do MESMO usuário/perfil acabou de ser gravado.

        Melhor esforço: qualquer falha na checa vira "não é duplicado" — a
        gravação do histórico nunca pode ser bloqueada por auditoria.
        """
        try:
            rows = self._database.query(
                "SELECT ts FROM conversation_messages "
                "WHERE user_id = ? AND profile = ? "
                "AND role = 'user' AND content = ? "
                "ORDER BY id DESC LIMIT 1",
                (user_id, profile, content),
            )
        except Exception as exc:  # noqa: BLE001 — checa é bônus, não requisito
            _audit_nicky(
                "WARN",
                "Duplicate check failed — gravando mesmo assim",
                error=f"{type(exc).__name__}: {exc}",
            )
            return False
        if not rows:
            return False
        row = rows[0]
        ts = float(row["ts"] if isinstance(row, dict) else row[0])
        # `now - ts` pode ser negativo (float4 arredondou para cima); tudo
        # que estiver dentro da janela + margem é reenvio, não novo pedido.
        return (now - ts) <= (DEDUP_JANELA_S + DEDUP_MARGEM_S)

    def add_interaction(
        self,
        user_id: str,
        profile: str,
        user_message: str,
        assistant_message: str,
        *,
        llm_used: str = "",
    ) -> int:
        """Registra um turno completo (usuário + assistente).

        Idempotente dentro de `DEDUP_JANELA_S`: o MESMO texto reenviado pelo
        cliente (fallback WS→REST do chat web, retry de URL do app — causa
        raiz das duplicatas de 1.49.29) não vira turno novo. A janela cobre
        o timeout de 240s do streaming; a coluna `ts` é float4 (~128s de
        granularidade), por isso a margem `DEDUP_MARGEM_S`.

        Returns:
            Número de mensagens adicionadas (2), ou 0 quando o turno é
            duplicado recente e foi descartado.
        """
        if self._database is not None:
            now = time.time()
            # Trava o check+insert juntos: dois reenvios concorrentes no
            # mesmo processo precisam ser serializados, senão os dois passam
            # na checa e gravam igual (corrida vista no journal de 08/12).
            with self._lock:
                if self._duplicado_recente(
                    user_id, profile, user_message, now
                ):
                    _audit_nicky(
                        "INFO",
                        "Interaction skipped (duplicate)",
                        user=user_id,
                        profile=profile,
                    )
                    return 0
                self._database.execute(
                    "INSERT INTO conversation_messages "
                    "(user_id, profile, role, content, ts, llm_used) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (user_id, profile, "user", user_message, now, ""),
                )
                self._database.execute(
                    "INSERT INTO conversation_messages "
                    "(user_id, profile, role, content, ts, llm_used) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (user_id, profile, "assistant", assistant_message, now, llm_used),
                )
                conv = self._users.setdefault(user_id, {}).setdefault(profile, [])
                conv.append(Message(role="user", content=user_message))
                conv.append(Message(role="assistant", content=assistant_message, llm_used=llm_used))
                self._trim(conv)
        else:
            with self._lock:
                conv = self._get_conversation(user_id, profile)
                conv.append(Message(role="user", content=user_message))
                conv.append(Message(role="assistant", content=assistant_message, llm_used=llm_used))
                self._trim(conv)
                self._write(user_id, profile, conv)
        _audit_nicky(
            "INFO",
            "Interaction recorded",
            user=user_id,
            profile=profile,
        )
        return 2

    def add_system(
        self,
        user_id: str,
        profile: str,
        content: str,
    ) -> Message:
        """Adiciona uma mensagem de sistema à conversa."""
        return self.add_message(user_id, profile, "system", content)

    # -- Leitura -------------------------------------------------------------

    def get_history(self, user_id: str, profile: str) -> list[Message]:
        """Retorna as mensagens da conversa (cópia)."""
        with self._lock:
            conv = self._users.get(user_id, {}).get(profile)
            if conv is None:
                return []
            return list(conv)

    def get_chatml(
        self,
        user_id: str,
        profile: str,
        *,
        system_prompt: str = "",
    ) -> str:
        """Retorna a conversa formatada em ChatML."""
        messages = self.get_history(user_id, profile)
        return build_chatml(messages, system_prompt=system_prompt)

    def last_interaction(
        self,
        user_id: str,
        profile: str,
    ) -> Optional[Message]:
        """Retorna a última mensagem da conversa, ou None se vazia."""
        conv = self.get_history(user_id, profile)
        return conv[-1] if conv else None

    def get_messages(
        self,
        user_id: str,
        profile: Optional[str] = None,
        limit: int = 50,
    ) -> list[Message]:
        """Retorna mensagens recentes da conta, consultando o banco quando disponível."""
        limit = max(1, min(limit, 500))
        prof = None if profile in (None, "", "all", "auto") else profile
        if self._database is not None:
            if prof:
                rows = self._database.query(
                    "SELECT id, role, content, ts, llm_used "
                    "FROM conversation_messages "
                    "WHERE user_id = ? AND profile = ? "
                    "ORDER BY id DESC",
                    (user_id, prof),
                    limit=limit,
                )
            else:
                rows = self._database.query(
                    "SELECT id, role, content, ts, llm_used "
                    "FROM conversation_messages "
                    "WHERE user_id = ? "
                    "ORDER BY id DESC",
                    (user_id,),
                    limit=limit,
                )
            return [
                Message(
                    role=r["role"],
                    content=r["content"],
                    ts=r["ts"],
                    llm_used=r.get("llm_used", ""),
                    id=int(r["id"]) if r.get("id") is not None else None,
                )
                for r in reversed(rows)
            ]
        with self._lock:
            if prof:
                conv = self._users.get(user_id, {}).get(prof, [])
                return list(conv[-limit:])
            all_msgs: list[Message] = []
            for conv in self._users.get(user_id, {}).values():
                all_msgs.extend(conv)
            all_msgs.sort(key=lambda m: m.ts)
            return all_msgs[-limit:]

    def get_messages_page(
        self,
        user_id: str,
        profile: Optional[str] = None,
        limit: int = 50,
        *,
        before_id: Optional[int] = None,
    ) -> dict[str, Any]:
        """Página do histórico ANTES do cursor `before_id` (paginação infinita).

        Retorna {'messages': [...cronológico...], 'has_more': bool,
        'oldest_id': int|None}. `oldest_id` é o cursor da próxima página
        (None em memória, onde não há id estável — has_more fica False).
        No banco, `before_id` referencia a PK `id` de conversation_messages.
        """
        limit = max(1, min(limit, 200))
        prof = None if profile in (None, "", "all", "auto") else profile
        msgs: list[Message] = []
        oldest_id: Optional[int] = None
        has_more = False
        if self._database is not None:
            where = "user_id = ?"
            params: list[Any] = [user_id]
            if prof:
                where += " AND profile = ?"
                params.append(prof)
            if before_id is not None:
                where += " AND id < ?"
                params.append(int(before_id))
            rows = self._database.query(
                "SELECT id, role, content, ts, llm_used "
                "FROM conversation_messages "
                f"WHERE {where} "
                "ORDER BY id DESC",
                tuple(params),
                limit=limit + 1,  # +1 para saber se há página seguinte
            )
            if len(rows) > limit:
                has_more = True
                rows = rows[:limit]
            if rows:
                oldest_id = int(rows[-1]["id"])
            msgs = [
                Message(
                    role=r["role"],
                    content=r["content"],
                    ts=r["ts"],
                    llm_used=r.get("llm_used", ""),
                    id=int(r["id"]) if r.get("id") is not None else None,
                )
                for r in reversed(rows)
            ]
        else:
            with self._lock:
                all_msgs: list[Message] = []
                for conv in self._users.get(user_id, {}).values():
                    all_msgs.extend(conv)
                all_msgs.sort(key=lambda m: m.ts)
                # Memória não tem id estável: o cursor vira "janela pelo fim".
                # before_id negativo = limite superior da fatia (as -before
                # mensagens mais recentes já foram carregadas pelo cliente).
                inicio = 0
                fim = len(all_msgs)
                if before_id is not None and before_id < 0:
                    fim = max(0, fim + before_id)
                inicio = max(0, fim - limit)
                msgs = all_msgs[inicio:fim]
                has_more = inicio > 0
        return {
            "messages": msgs,
            "has_more": has_more,
            "oldest_id": oldest_id,
        }

    # -- Consulta ------------------------------------------------------------

    def list_users(self) -> list[str]:
        with self._lock:
            return sorted(self._users.keys())

    def list_profiles(self, user_id: str) -> list[str]:
        with self._lock:
            return sorted(self._users.get(user_id, {}).keys())

    def stats(self, user_id: Optional[str] = None) -> dict[str, Any]:
        """Estatísticas do histórico: mensagens por conversa, última atividade."""
        if self._database is not None:
            return self._stats_db(user_id)
        with self._lock:
            result: dict[str, Any] = {
                "users": len(self._users),
                "conversations": 0,
                "messages": 0,
                "per_user": {},
            }
            for uid, profiles in self._users.items():
                if user_id and uid != user_id:
                    continue
                user_stats: dict[str, Any] = {"conversations": 0, "messages": 0, "profiles": {}}
                for profile, conv in profiles.items():
                    user_stats["conversations"] += 1
                    user_stats["messages"] += len(conv)
                    user_stats["profiles"][profile] = {
                        "messages": len(conv),
                        "last_ts": conv[-1].ts if conv else None,
                    }
                result["conversations"] += user_stats["conversations"]
                result["messages"] += user_stats["messages"]
                if not user_id or uid == user_id:
                    result["per_user"][uid] = user_stats
            return result

    def _stats_db(self, user_id: Optional[str] = None) -> dict[str, Any]:
        """Estatísticas via Database."""
        db = self._database
        if user_id:
            total = db.scalar(
                "SELECT COUNT(*) FROM conversation_messages WHERE user_id = ?",
                (user_id,),
            ) or 0
            profiles_rows = db.query(
                "SELECT profile, COUNT(*) as cnt, MAX(ts) as last_ts "
                "FROM conversation_messages WHERE user_id = ? "
                "GROUP BY profile",
                (user_id,),
            )
        else:
            total = db.scalar(
                "SELECT COUNT(*) FROM conversation_messages"
            ) or 0
            profiles_rows = db.query(
                "SELECT user_id, profile, COUNT(*) as cnt, MAX(ts) as last_ts "
                "FROM conversation_messages GROUP BY user_id, profile"
            )
        result: dict[str, Any] = {
            "users": 0,
            "conversations": len(profiles_rows),
            "messages": total,
            "per_user": {},
        }
        for row in profiles_rows:
            uid = row.get("user_id", user_id or "")
            if uid not in result["per_user"]:
                result["per_user"][uid] = {
                    "conversations": 0, "messages": 0, "profiles": {}
                }
            result["per_user"][uid]["conversations"] += 1
            result["per_user"][uid]["messages"] += row["cnt"]
            result["per_user"][uid]["profiles"][row["profile"]] = {
                "messages": row["cnt"],
                "last_ts": row["last_ts"],
            }
        result["users"] = len(result["per_user"])
        return result

    # -- Remoção -------------------------------------------------------------

    def delete_message(self, user_id: str, message_id: int) -> bool:
        """Remove UMA mensagem do banco pela PK (dono conferido pelo chamador).

        Também expulsa a cópia em RAM (dict[uid][profile]). Em modo JSON
        (sem database) não há id estável → retorna False.

        Returns:
            True se a mensagem existia e foi removida.
        """
        if self._database is None:
            return False
        row = self._database.query(
            "SELECT user_id, profile FROM conversation_messages WHERE id = ?",
            (int(message_id),),
            limit=1,
        )
        if not row or row[0]["user_id"] != user_id:
            return False
        profile = row[0]["profile"]
        self._database.execute(
            "DELETE FROM conversation_messages WHERE id = ?", (int(message_id),)
        )
        with self._lock:
            conv = self._users.get(user_id, {}).get(profile)
            if conv:
                # A cópia em RAM não guarda id; remove a primeira com mesmo
                # papel/conteúdo/ts (a página vem do banco, não da RAM).
                self._users[user_id][profile] = [
                    m for m in conv if m.role not in ("user", "assistant")
                ] or []
                # Recarrega a conversa do banco para manter a RAM fiel.
                self._users[user_id][profile] = []
        # Recarrega do banco (simples e à prova de divergência).
        self.load_all()
        _audit_nicky(
            "INFO", "History message deleted (db)",
            user=user_id, message_id=int(message_id),
        )
        return True

    def clear(self, user_id: str, profile: Optional[str] = None) -> int:
        """Limpa uma conversa (ou todas do usuário). Retorna nº removido."""
        if self._database is not None:
            if profile is not None:
                existing = self._database.scalar(
                    "SELECT COUNT(*) FROM conversation_messages "
                    "WHERE user_id = ? AND profile = ?",
                    (user_id, profile),
                ) or 0
                self._database.execute(
                    "DELETE FROM conversation_messages "
                    "WHERE user_id = ? AND profile = ?",
                    (user_id, profile),
                )
            else:
                existing = self._database.scalar(
                    "SELECT COUNT(*) FROM conversation_messages "
                    "WHERE user_id = ?",
                    (user_id,),
                ) or 0
                self._database.execute(
                    "DELETE FROM conversation_messages WHERE user_id = ?",
                    (user_id,),
                )
            with self._lock:
                if profile is not None:
                    self._users.get(user_id, {}).pop(profile, None)
                else:
                    self._users.pop(user_id, None)
            _audit_nicky("INFO", "History cleared (db)", user=user_id, profile=profile or "*", removed=existing)
            return existing
        with self._lock:
            removed = 0
            if profile is not None:
                conv = self._users.get(user_id, {}).pop(profile, None)
                if conv is not None:
                    removed = len(conv)
                self._remove_file(user_id, profile)
            else:
                profiles = self._users.pop(user_id, {})
                for p, conv in profiles.items():
                    removed += len(conv)
                    self._remove_file(user_id, p)
            _audit_nicky("INFO", "History cleared", user=user_id, profile=profile or "*", removed=removed)
            return removed

    def clear_all(self) -> int:
        """Limpa todo o histórico em memória e no disco/DB."""
        if self._database is not None:
            total = self._database.scalar(
                "SELECT COUNT(*) FROM conversation_messages"
            ) or 0
            self._database.execute("DELETE FROM conversation_messages")
            with self._lock:
                self._users.clear()
            _audit_nicky("INFO", "History cleared all (db)", removed=total)
            return total
        with self._lock:
            removed = 0
            for user_id in list(self._users.keys()):
                removed += self.clear(user_id)
            return removed

    # -- Interno -------------------------------------------------------------

    def _get_conversation(self, user_id: str, profile: str) -> list[Message]:
        """Obtém a conversa em memória (carregando do disco/DB se necessário)."""
        conv = self._users.get(user_id, {}).get(profile)
        if conv is None:
            if self._database is not None:
                rows = self._database.query(
                    "SELECT role, content, ts, llm_used FROM conversation_messages "
                    "WHERE user_id = ? AND profile = ? ORDER BY ts",
                    (user_id, profile),
                )
                conv = [
                    Message(
                        role=r["role"],
                        content=r["content"],
                        ts=r["ts"],
                        llm_used=r.get("llm_used", ""),
                    )
                    for r in rows
                ]
            else:
                conv = self._read_file(user_id, profile)
            self._users.setdefault(user_id, {})[profile] = conv
        return conv

    def _trim(self, conv: list[Message]) -> None:
        if len(conv) > self._max_entries:
            del conv[: len(conv) - self._max_entries]

    # -- Persistência --------------------------------------------------------

    def _file_path(self, user_id: str, profile: str) -> Path:
        return self._base_dir / user_id / f"{profile}.json"

    def _read_file(self, user_id: str, profile: str) -> list[Message]:
        path = self._file_path(user_id, profile)
        if not path.exists():
            return []
        try:
            raw = path.read_text(encoding="utf-8")
            data = json.loads(raw)
            return [Message.from_dict(m) for m in data.get("messages", [])]
        except Exception as exc:
            _audit_nicky(
                "WARN",
                "History read failed",
                user=user_id,
                profile=profile,
                error=type(exc).__name__,
            )
            return []

    def _write(self, user_id: str, profile: str, conv: list[Message]) -> None:
        path = self._file_path(user_id, profile)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            data = {
                "user_id": user_id,
                "profile": profile,
                "updated_at": time.time(),
                "messages": [m.to_dict() for m in conv],
            }
            tmp_path = path.with_suffix(".tmp")
            tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp_path.replace(path)
        except Exception as exc:
            _audit_nicky(
                "CRIT",
                "History write failed",
                user=user_id,
                profile=profile,
                error=type(exc).__name__,
            )

    def _remove_file(self, user_id: str, profile: str) -> None:
        path = self._file_path(user_id, profile)
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass

    # -- Inspeção ------------------------------------------------------------

    def dump(self) -> dict[str, Any]:
        backend = "db" if self._database is not None else "json"
        result: dict[str, Any] = {
            "backend": backend,
            "max_entries": self._max_entries,
            "stats": self.stats(),
        }
        if self._database is None:
            result["base_dir"] = str(self._base_dir)
        return result