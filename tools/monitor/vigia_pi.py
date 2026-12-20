#!/usr/bin/env python3
"""Vigia do servidor rodando no Raspberry Pi (segundo nó).

Fica no Pi (outro aparelho) e testa o servidor a cada minuto. Se o servidor
não responder por N tentativas seguidas, avisa pelo Telegram (canal externo,
funciona mesmo com o servidor fora) e pelo ntfy da LAN (best-effort — cai
junto com o servidor). Quando o servidor volta, avisa também.

Só usa biblioteca padrão do Python (o Pi é Raspberry Pi OS Lite).

Configuração em variáveis de ambiente (systemd `EnvironmentFile`):

  OD_VIGIA_URL           URL pública testada (padrão http://192.168.0.205:8000/)
  OD_VIGIA_INTERVALO_S   segundos entre testes (padrão 60)
  OD_VIGIA_FALHAS        falhas seguidas para alertar (padrão 3)
  OD_VIGIA_REPETIR_MIN   minutos entre avisos de "continua fora" (padrão 30)
  OD_VIGIA_TIMEOUT_S     timeout do HTTP em segundos (padrão 5)
  TELEGRAM_BOT_TOKEN     token do bot do dono
  OD_TELEGRAM_ADMINS     ids separados por vírgula (usa o primeiro)
  OD_NTFY_URL            base do ntfy da LAN (opcional)
  OD_NTFY_TOPIC          tópico do ntfy (opcional)
  OD_NTFY_TOKEN          token do ntfy (opcional)

Uso:
  python3 vigia_pi.py              # laço principal (serviço systemd)
  python3 vigia_pi.py --teste      # confere o health e manda aviso de teste
"""
from __future__ import annotations

import json
import os
import signal
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable, Optional

ENV_PADRAO = "/etc/od-vigia/vigia.env"
TIMEOUT_TELEGRAM_S = 25.0


def carregar_env(caminho: str = ENV_PADRAO) -> None:
    """Lê o arquivo KEY=VALOR (sem sobrescrever variável já definida)."""
    if not caminho or not os.path.exists(caminho):
        return
    try:
        with open(caminho, encoding="utf-8") as arq:
            for linha in arq:
                linha = linha.strip()
                if not linha or linha.startswith("#") or "=" not in linha:
                    continue
                chave, valor = linha.split("=", 1)
                chave = chave.strip()
                valor = valor.strip().strip('"').strip("'")
                if chave and chave not in os.environ:
                    os.environ[chave] = valor
    except PermissionError:
        # under systemd the EnvironmentFile is read as root and vars are
        # already in the environment; nothing to do here.
        return
    except OSError as exc:
        print(f"aviso: não li {caminho}: {exc}", flush=True)


def _env(nome: str, padrao: str = "") -> str:
    return (os.environ.get(nome, padrao) or padrao).strip()


def verificar(url: str, timeout: float = 5.0) -> bool:
    """True quando o servidor responde HTTP 2xx/3xx em `url`."""
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return 200 <= resp.status < 400
    except (ValueError, urllib.error.URLError, OSError):
        return False


def enviar_telegram(texto: str, token: str, chat: str) -> bool:
    if not token or not chat:
        return False
    try:
        corpo = json.dumps({"chat_id": int(chat), "text": texto[:4000]}).encode("utf-8")
        req = urllib.request.Request(
            f"https://api.telegram.org/bot{token}/sendMessage",
            data=corpo,
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=TIMEOUT_TELEGRAM_S) as resp:
            return resp.status == 200
    except (ValueError, urllib.error.URLError, OSError):
        return False


def enviar_ntfy(texto: str, url: str, topico: str, token: str = "") -> bool:
    base = url.strip().rstrip("/")
    if not base or not topico:
        return False
    destino = f"{base}/{urllib.parse.quote(topico, safe='')}"
    headers = {
        "Content-Type": "text/plain; charset=utf-8",
        "Title": "OmegaDrakon - vigia",
        "Priority": "high",
        "Tags": "warning",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(
        destino, data=texto[:3500].encode("utf-8"), method="POST", headers=headers
    )
    try:
        with urllib.request.urlopen(req, timeout=8.0) as resp:
            return 200 <= resp.status < 300
    except (ValueError, urllib.error.URLError, OSError):
        return False


def formatar_queda(url: str, falhas: int) -> str:
    return (
        f"ALERTA OmegaDrakon: o servidor nao respondeu em {falhas} tentativas "
        f"seguidas ({url}). O Pi esta ligado e vai avisar quando voltar."
    )


def formatar_volta(url: str, duracao_s: float) -> str:
    minutos = max(1, int(round(duracao_s / 60.0)))
    return (
        f"OmegaDrakon: o servidor voltou ({url}) depois de ~{minutos} min fora."
    )


class Vigia:
    """Máquina de estados: ok -> falhas -> alerta (repetido) -> volta."""

    def __init__(
        self,
        verificar_fn: Callable[[], bool],
        enviar_fn: Callable[[str], None],
        relogio: Callable[[], float] = time.monotonic,
        falhas_limite: int = 3,
        repetir_s: float = 1800.0,
        url: str = "http://192.168.0.205:8000/",
        log: Callable[[str], None] = print,
    ) -> None:
        self.verificar = verificar_fn
        self.enviar = enviar_fn
        self.relogio = relogio
        self.url = url
        self.falhas_limite = max(1, falhas_limite)
        self.repetir_s = max(0.0, repetir_s)
        self.log = log
        self.falhas = 0
        self.desde: Optional[float] = None
        self.ultimo_aviso: Optional[float] = None

    def passo(self) -> str:
        ok = self.verificar()
        agora = self.relogio()
        if ok:
            if self.desde is not None and self.ultimo_aviso is not None:
                duracao = agora - self.desde
                self.enviar(formatar_volta(self.url, duracao))
                self.log(f"servidor voltou apos {duracao:.0f}s")
            self.falhas = 0
            self.desde = None
            self.ultimo_aviso = None
            return "ok"
        self.falhas += 1
        if self.desde is None:
            self.desde = agora
        if self.falhas >= self.falhas_limite and (
            self.ultimo_aviso is None or (agora - self.ultimo_aviso) >= self.repetir_s
        ):
            self.ultimo_aviso = agora
            texto = formatar_queda(self.url, self.falhas)
            self.enviar(texto)
            self.log(f"alerta enviado: {self.falhas} falhas seguidas")
            return "alerta"
        return "falha"


URL = ""


def montar_enviar() -> Callable[[str], None]:
    token = _env("TELEGRAM_BOT_TOKEN")
    chat = _env("OD_TELEGRAM_ADMINS").split(",")[0].strip()
    ntfy_url = _env("OD_NTFY_URL")
    ntfy_topico = _env("OD_NTFY_TOPIC", "od")
    ntfy_token = _env("OD_NTFY_TOKEN")

    def enviar(texto: str) -> None:
        tg = enviar_telegram(texto, token, chat)
        nt = enviar_ntfy(texto, ntfy_url, ntfy_topico, ntfy_token)
        print(f"aviso: telegram={'ok' if tg else 'falhou'} ntfy={'ok' if nt else 'falhou'}", flush=True)

    return enviar


def modo_teste() -> int:
    url = _env("OD_VIGIA_URL", "http://192.168.0.205:8000/")
    timeout = float(_env("OD_VIGIA_TIMEOUT_S", "5") or 5)
    ok = verificar(url, timeout)
    print(f"health {url}: {'ok' if ok else 'FALHOU'}", flush=True)
    texto = (
        "Teste do vigia no Pi (od-pi): o vigia foi instalado e esta monitorando o servidor."
        if ok
        else f"Teste do vigia no Pi (od-pi): o teste do servidor ({url}) FALHOU agora."
    )
    montar_enviar()(texto)
    return 0 if ok else 1


def main(argv: list[str]) -> int:
    carregar_env(_env("OD_VIGIA_ENV", ENV_PADRAO))
    if "--teste" in argv:
        return modo_teste()
    global URL
    URL = _env("OD_VIGIA_URL", "http://192.168.0.205:8000/")
    intervalo = float(_env("OD_VIGIA_INTERVALO_S", "60") or 60)
    falhas = int(_env("OD_VIGIA_FALHAS", "3") or 3)
    repetir = float(_env("OD_VIGIA_REPETIR_MIN", "30") or 30) * 60.0
    timeout = float(_env("OD_VIGIA_TIMEOUT_S", "5") or 5)
    parar = {"sim": False}

    def _parar(*_args) -> None:
        parar["sim"] = True

    signal.signal(signal.SIGTERM, _parar)
    signal.signal(signal.SIGINT, _parar)
    vigia = Vigia(
        verificar_fn=lambda: verificar(URL, timeout),
        enviar_fn=montar_enviar(),
        falhas_limite=falhas,
        repetir_s=repetir,
        url=URL,
    )
    print(f"vigia iniciado: url={URL} intervalo={intervalo:.0f}s falhas={falhas}", flush=True)
    while not parar["sim"]:
        estado = vigia.passo()
        if estado != "ok":
            print(f"estado={estado} falhas={vigia.falhas}", flush=True)
        dormir = intervalo
        while dormir > 0 and not parar["sim"]:
            passo = min(1.0, dormir)
            time.sleep(passo)
            dormir -= passo
    print("vigia encerrado", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
