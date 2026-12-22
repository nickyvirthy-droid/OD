#!/usr/bin/env python3
"""Vigia do Raspberry Pi rodando NO SERVIDOR (o inverso do vigia_pi.py).

O Pi vigia o servidor (od-vigia.service no Pi). Este script fecha o outro
lado: roda no servidor, testa se o Pi continua respondendo e avisa quando o
Pi para de trabalhar. Intervalo maior de propósito (5 min) para não
sobrecarregar o Pi nem a rede (pedido do dono, 20/12/2026).

Como testa: conexão TCP na porta 22 em 192.168.0.210 (cabo) e, se falhar,
em 192.168.0.211 (Wi-Fi). Basta um responder para o Pi estar de pé.

Configuração (ambiente; systemd carrega o .env):
  OD_PI_IPS              IPs separados por vírgula (padrão os dois acima)
  OD_VIGIA_PI_INTERVALO_S  segundos entre testes (padrão 300 = 5 min)
  OD_VIGIA_PI_FALHAS       falhas seguidas para alertar (padrão 3 = 15 min)
  OD_VIGIA_PI_REPETIR_MIN  minutos entre avisos de "continua fora" (padrão 60)
  OD_VIGIA_PI_TIMEOUT_S    timeout da conexão (padrão 4)
  TELEGRAM_BOT_TOKEN / OD_TELEGRAM_ADMINS / OD_NTFY_*  (mesmos do sistema)

Uso:
  python3 tools/monitor/vigia_do_pi.py           # laço principal (serviço)
  python3 tools/monitor/vigia_do_pi.py --teste   # checa agora e avisa
"""
from __future__ import annotations

import json
import os
import signal
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

RAIZ = Path(__file__).resolve().parent.parent.parent
IPS_PADRAO = "192.168.0.210,192.168.0.211"
TIMEOUT_TELEGRAM_S = 25.0


def carregar_env(caminho: Path | None = None) -> None:
    """Lê o .env do projeto (KEY=VALOR) sem sobrescrever o que já existe."""
    caminho = caminho or (RAIZ / ".env")
    if not caminho.exists():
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
    except OSError:
        pass


def _env(nome: str, padrao: str = "") -> str:
    return (os.environ.get(nome, padrao) or padrao).strip()


def verificar_tcp(ip: str, porta: int = 22, timeout: float = 4.0) -> bool:
    try:
        with socket.create_connection((ip, porta), timeout=timeout):
            return True
    except OSError:
        return False


def verificar_pi(ips: list[str], porta: int = 22, timeout: float = 4.0) -> bool:
    """True se pelo menos um IP do Pi aceitar conexão na porta (cabo ou Wi-Fi)."""
    for ip in ips:
        if verificar_tcp(ip, porta, timeout):
            return True
    return False


def enviar_telegram(texto: str, token: str, chat: str) -> bool:
    if not token or not chat:
        return False
    try:
        corpo = json.dumps({"chat_id": int(chat), "text": texto[:4000]}).encode("utf-8")
        req = urllib.request.Request(
            f"https://api.telegram.org/bot{token}/sendMessage",
            data=corpo, method="POST", headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=TIMEOUT_TELEGRAM_S) as resp:
            return resp.status == 200
    except (ValueError, urllib.error.URLError, OSError):
        return False


def enviar_ntfy(texto: str, url: str, topico: str, token: str = "") -> bool:
    base = (url or "").strip().rstrip("/")
    if not base or not topico:
        return False
    headers = {
        "Content-Type": "text/plain; charset=utf-8",
        "Title": "OmegaDrakon - vigia do Pi",
        "Priority": "high",
        "Tags": "warning",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(
        f"{base}/{urllib.parse.quote(topico, safe='')}",
        data=texto[:3500].encode("utf-8"), method="POST", headers=headers,
    )
    try:
        with urllib.request.urlopen(req, timeout=8.0) as resp:
            return 200 <= resp.status < 300
    except (ValueError, urllib.error.URLError, OSError):
        return False


def formatar_queda(alvo: str, falhas: int) -> str:
    return (
        f"ALERTA OmegaDrakon: o Pi (od-pi, {alvo}) nao respondeu em {falhas} "
        f"tentativas seguidas. O servidor esta de pe e vai avisar quando ele voltar."
    )


def formatar_volta(alvo: str, duracao_s: float) -> str:
    minutos = max(1, int(round(duracao_s / 60.0)))
    return f"OmegaDrakon: o Pi (od-pi, {alvo}) voltou depois de ~{minutos} min fora."


def _log_flush(mensagem: str) -> None:
    """print com flush — sem isto a mensagem fica presa no buffer do
    processo (bug medido em 21/12: o "Pi voltou apos…" de 06:58 nunca
    chegou ao journal — os prints do loop têm flush, este não)."""
    print(mensagem, flush=True)


class VigiaPi:
    """ok -> falhas -> alerta (repetido a cada repetir_s) -> volta."""

    def __init__(
        self,
        verificar_fn: Callable[[], bool],
        enviar_fn: Callable[[str], None],
        alvo: str = IPS_PADRAO,
        relogio: Callable[[], float] = time.monotonic,
        falhas_limite: int = 3,
        repetir_s: float = 3600.0,
        log: Callable[[str], None] = _log_flush,
    ) -> None:
        self.verificar = verificar_fn
        self.enviar = enviar_fn
        self.alvo = alvo
        self.relogio = relogio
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
                self.enviar(formatar_volta(self.alvo, duracao))
                self.log(f"Pi voltou apos {duracao:.0f}s")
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
            self.enviar(formatar_queda(self.alvo, self.falhas))
            self.log(f"alerta enviado: {self.falhas} falhas seguidas")
            return "alerta"
        return "falha"


def montar_enviar() -> Callable[[str], None]:
    token = _env("TELEGRAM_BOT_TOKEN")
    chat = _env("OD_TELEGRAM_ADMINS").split(",")[0].strip()
    ntfy_url, ntfy_topico, ntfy_token = _env("OD_NTFY_URL"), _env("OD_NTFY_TOPIC", "od"), _env("OD_NTFY_TOKEN")

    def enviar(texto: str) -> None:
        tg = enviar_telegram(texto, token, chat)
        nt = enviar_ntfy(texto, ntfy_url, ntfy_topico, ntfy_token)
        print(f"aviso: telegram={'ok' if tg else 'falhou'} ntfy={'ok' if nt else 'falhou'}", flush=True)

    return enviar


def _ips() -> list[str]:
    return [ip.strip() for ip in _env("OD_PI_IPS", IPS_PADRAO).split(",") if ip.strip()]


def modo_teste() -> int:
    ips = _ips()
    timeout = float(_env("OD_VIGIA_PI_TIMEOUT_S", "4") or 4)
    ok = verificar_pi(ips, timeout=timeout)
    print(f"pi {ips}: {'ok' if ok else 'FALHOU'}", flush=True)
    texto = (
        "Teste do vigia do Pi (no servidor): o Pi respondeu na porta 22."
        if ok else f"Teste do vigia do Pi (no servidor): o Pi NAO respondeu ({ips})."
    )
    montar_enviar()(texto)
    return 0 if ok else 1


def main(argv: list[str]) -> int:
    carregar_env()
    if "--teste" in argv:
        return modo_teste()
    ips = _ips()
    alvo = ",".join(ips)
    intervalo = float(_env("OD_VIGIA_PI_INTERVALO_S", "300") or 300)
    falhas = int(_env("OD_VIGIA_PI_FALHAS", "3") or 3)
    repetir = float(_env("OD_VIGIA_PI_REPETIR_MIN", "60") or 60) * 60.0
    timeout = float(_env("OD_VIGIA_PI_TIMEOUT_S", "4") or 4)
    parar = {"sim": False}

    def _parar(*_args) -> None:
        parar["sim"] = True

    signal.signal(signal.SIGTERM, _parar)
    signal.signal(signal.SIGINT, _parar)
    vigia = VigiaPi(
        verificar_fn=lambda: verificar_pi(ips, timeout=timeout),
        enviar_fn=montar_enviar(),
        alvo=alvo,
        falhas_limite=falhas,
        repetir_s=repetir,
    )
    print(f"vigia do Pi iniciado: alvo={alvo} intervalo={intervalo:.0f}s falhas={falhas}", flush=True)
    while not parar["sim"]:
        estado = vigia.passo()
        if estado != "ok":
            print(f"{datetime.now().isoformat(timespec='seconds')} estado={estado} falhas={vigia.falhas}", flush=True)
        dormir = intervalo
        while dormir > 0 and not parar["sim"]:
            passo = min(1.0, dormir)
            time.sleep(passo)
            dormir -= passo
    print("vigia do Pi encerrado", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
