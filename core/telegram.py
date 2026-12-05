"""Primitivo de aviso no Telegram do dono — push de TEXTO, best-effort.

Regras 15/29 da casa: falha não é silêncio e o importante também vai
para o Telegram. Este módulo é o `sendMessage` compartilhado (nascido
no verificador do snapshot, 04/12/2026, e usado pela backup quinzenal)
— mesmo padrão do `runtime/pg_dump_diario.montar_enviar`, morando no
core e degradando em `False`/`None` (nunca exceção): aviso é
best-effort, o serviço principal não morre por causa do Telegram.

`montar_telegram(env)` devolve o sender ou `None` quando não há canal
(`TELEGRAM_BOT_TOKEN` + primeiro de `OD_TELEGRAM_ADMINS`).
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Callable, Optional

from core.logger import get_logger

log = get_logger("omega.core.telegram")

MENSAGEM_MAX = 4000  # folga sob o limite de 4096 do Bot API


def montar_telegram(
    env: Callable[[str, str], str],
) -> Optional[Callable[[str], bool]]:
    """Sender do Telegram do dono — `None` quando não há canal.

    Chat = primeiro de `OD_TELEGRAM_ADMINS`. Retorna `True` quando o
    Telegram aceitou; `False` em qualquer falha de rede/recusa (o
    chamador decide se repete — gravar estado só depois de `True` é o
    que torna o aviso idempotente).
    """
    token = (env("TELEGRAM_BOT_TOKEN", "") or "").strip()
    chat = (env("OD_TELEGRAM_ADMINS", "") or "").split(",")[0].strip()
    if not token or not chat:
        return None

    def enviar(texto: str) -> bool:
        try:
            corpo = json.dumps(
                {"chat_id": int(chat), "text": texto[:MENSAGEM_MAX]}
            ).encode("utf-8")
            requisicao = urllib.request.Request(
                f"https://api.telegram.org/bot{token}/sendMessage",
                data=corpo,
                method="POST",
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(requisicao, timeout=25.0) as resposta:
                return resposta.status == 200
        except (ValueError, urllib.error.URLError, OSError) as exc:
            log.warn("Aviso Telegram falhou", error=str(exc)[:200])
            return False

    return enviar
