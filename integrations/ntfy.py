"""Canal local de avisos na LAN (ntfy) — o que sobrevive à queda da internet.

Por que existe (08/12/2026, item "Comunicação" da lista de pendências): o
Telegram é o **único** canal externo do sistema e ele morre junto com a
internet. Numa queda de link o OD continua de pé, os alertas do
``ProactiveNotifier`` continuam sendo gerados — e ninguém fica sabendo. Este
módulo publica o mesmo texto num servidor **ntfy** da casa (container
``od-ntfy``, LAN), que o celular na mesma rede lê pelo app.

Desenho, igual ao ``core.telegram.montar_telegram``:

  * ``montar_ntfy(env)`` devolve um **sink** assíncrono do notifier, ou
    ``None`` quando não há canal configurado (``OD_NTFY_URL`` vazio) — sem
    configuração nada muda no comportamento atual;
  * ``publicar`` é o primitivo bloqueante e testável: devolve ``True`` só
    quando o servidor aceitou (2xx); qualquer falha de rede/recusa devolve
    ``False`` e **nunca levanta** — aviso é best-effort;
  * o sink roda o HTTP numa thread (``asyncio.to_thread``) para não travar o
    loop do notifier.

Configuração (`.env`, nunca versionado):

  OD_NTFY_URL     base do servidor, ex.: ``http://192.168.0.205:2586``
  OD_NTFY_TOPIC   tópico (padrão ``od``); use algo difícil de adivinhar, porque
                  o tópico é a única credencial na LAN
  OD_NTFY_TOKEN   opcional: vira ``Authorization: Bearer`` (ntfy com auth)

Limite de tamanho: o ntfy corta em 4096 bytes; aqui usamos 3500 para sobrar
espaço para o título e para não fragmentar alerta no meio de um acento.
"""
from __future__ import annotations

import asyncio
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable, Optional

from core.logger import get_logger

log = get_logger("omega.integrations.ntfy")

MENSAGEM_MAX = 3500
TIMEOUT_S = 8.0


def publicar(
    url: str,
    topico: str,
    texto: str,
    *,
    token: str = "",
    titulo: str = "OmegaDrakon",
    timeout: float = TIMEOUT_S,
) -> bool:
    """Publica `texto` no tópico — ``True`` só quando o ntfy aceita.

    Nunca levanta: rede fora, DNS, timeout, 4xx/5xx e URL inválida viram
    ``False`` com um warn. Corpo da mensagem é o texto cru (UTF-8); título e
    prioridade vão por header, que é o formato simples do ntfy.
    """
    base = (url or "").strip().rstrip("/")
    tpc = (topico or "").strip()
    if not base or not tpc:
        return False
    destino = f"{base}/{urllib.parse.quote(tpc, safe='')}"
    headers = {
        "Content-Type": "text/plain; charset=utf-8",
        "Title": titulo,
        "Priority": "default",
        "Tags": "robot",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    requisicao = urllib.request.Request(
        destino,
        data=(texto or "")[:MENSAGEM_MAX].encode("utf-8"),
        method="POST",
        headers=headers,
    )
    try:
        with urllib.request.urlopen(requisicao, timeout=timeout) as resposta:
            return 200 <= resposta.status < 300
    except (ValueError, urllib.error.URLError, OSError) as exc:
        log.warn("Aviso ntfy falhou", error=str(exc)[:200])
        return False


def montar_ntfy(
    env: Callable[[str, str], str],
) -> Optional[Callable[[str], "asyncio.Future"]]:
    """Sink do notifier para o ntfy da LAN — ``None`` sem ``OD_NTFY_URL``.

    O sink é ``async`` para o ``ProactiveNotifier`` aguardá-lo (ele aceita
    sink sync e async); o HTTP em si roda fora do loop.
    """
    url = (env("OD_NTFY_URL", "") or "").strip()
    if not url:
        return None
    topico = (env("OD_NTFY_TOPIC", "od") or "od").strip() or "od"
    token = (env("OD_NTFY_TOKEN", "") or "").strip()

    async def sink(texto: str) -> None:
        await asyncio.to_thread(publicar, url, topico, texto, token=token)

    return sink
