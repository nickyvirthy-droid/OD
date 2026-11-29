"""
OMEGA DRAKON • FERRAMENTA
Módulo: tools/monitor/sonda_suplentes.py
Descrição: prova periódica dos SUPLENTES (ordem do dono, 28/11) — o
           `llama-server` local e o `kiwix` precisam funcionar quando o resto
           falta, e até aqui ninguém provava isso: confiávamos em `Up 2 days`.

Por que existe (docs/AUDITORIA_USO_STACK.md):
    `llama-server` é o "sem internet" (a IA que responde quando Gemini/Groq
    caem) e o `kiwix` é o acervo offline. Medido em 28/11: o llama teve 0
    chamadas em 48 h e o kiwix não registra acesso — "está de pé" era fé, não
    prova. Este script consulta os dois de verdade e **falha alto** (código de
    saída 1, `log.error` e Telegram) quando um deles não prova que serve.

O que cada sonda prova (não é só porta aberta):
    llama   → `GET /v1/models` responde 200 E há modelo carregado
              (`--gerar` faz também 1 token de verdade; medido: 19 s a frio
              com o qwen2.5-coder-3b em CPU, por isso não é o padrão);
    kiwix   → `GET /catalog/v2/entries` responde 200 E o catálogo tem ZIM
              ("kiwix de pé sem acervo montado" não serviria para nada).

Sem spam: o estado fica em `data/suplentes_state.json` e o Telegram só é
chamado na TRANSIÇÃO (ok→falha e falha→ok), não a cada rodada.

Uso:
    python tools/monitor/sonda_suplentes.py            # humano
    python tools/monitor/sonda_suplentes.py --json     # máquina (cron/timer)
    python tools/monitor/sonda_suplentes.py --gerar    # prova pesada do llama

Interface Viva: Nicky Virthy
Arquiteto: Alex Projeti
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import sys
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

RAIZ = Path(__file__).resolve().parents[2]
ESTADO_PADRAO = Path(os.environ.get(
    "OD_SUPLENTES_STATE", str(RAIZ / "data" / "suplentes_state.json")))

LLAMA_HOST = os.environ.get("OD_LLAMA_HOST", "127.0.0.1")
LLAMA_PORTA = int(os.environ.get("OD_LLAMA_PORT", "8081"))
KIWIX_HOST = os.environ.get("OD_KIWIX_HOST", "127.0.0.1")
KIWIX_PORTA = int(os.environ.get("OD_KIWIX_PORT", "8090"))
TIMEOUT_S = float(os.environ.get("OD_SUPLENTES_TIMEOUT_S", "6"))
TIMEOUT_GERAR_S = float(os.environ.get("OD_SUPLENTES_GERAR_TIMEOUT_S", "60"))
USER_AGENT = "od-core-sonda-suplentes/1.0"


@dataclass
class Resultado:
    """Uma prova: nome, se provou, o que viu e quanto demorou."""

    nome: str
    ok: bool
    detalhe: str
    latencia_ms: int

    def linha(self) -> str:
        marca = "✓" if self.ok else "✗"
        return f"{marca} {self.nome}: {self.detalhe} ({self.latencia_ms} ms)"


# ---------------------------------------------------------------------------
#  Transporte (isolado para os testes injetarem sem rede)
# ---------------------------------------------------------------------------

def _http_get(host: str, porta: int, caminho: str,
              timeout_s: float = TIMEOUT_S) -> tuple[int, str]:
    """GET cru na porta local; erro de rede sobe (quem chama decide)."""
    conn = http.client.HTTPConnection(host, porta, timeout=timeout_s)
    try:
        conn.request("GET", caminho, headers={
            "Accept": "*/*", "User-Agent": USER_AGENT})
        resp = conn.getresponse()
        return resp.status, resp.read(2_000_000).decode("utf-8", "replace")
    finally:
        conn.close()


def _http_post_json(host: str, porta: int, caminho: str, corpo: dict[str, Any],
                    timeout_s: float = TIMEOUT_GERAR_S) -> tuple[int, str]:
    """POST JSON (só a prova pesada usa: 1 token do llama)."""
    conn = http.client.HTTPConnection(host, porta, timeout=timeout_s)
    try:
        dados = json.dumps(corpo).encode("utf-8")
        conn.request("POST", caminho, body=dados, headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        })
        resp = conn.getresponse()
        return resp.status, resp.read(2_000_000).decode("utf-8", "replace")
    finally:
        conn.close()


# ---------------------------------------------------------------------------
#  Sondas
# ---------------------------------------------------------------------------

def _modelos_do_corpo(corpo: str) -> list[str]:
    """Lista de modelos de `/v1/models` (aceita o formato do llama.cpp/Ollama)."""
    dados = json.loads(corpo or "{}")
    if not isinstance(dados, dict):
        return []
    lista = dados.get("models") or dados.get("data") or []
    nomes = []
    for item in lista if isinstance(lista, list) else []:
        if isinstance(item, dict):
            nome = item.get("name") or item.get("id") or item.get("model")
            if nome:
                nomes.append(str(nome))
    return nomes


def sondar_llama(get: Callable[..., tuple[int, str]] = _http_get,
                 post: Callable[..., tuple[int, str]] = _http_post_json,
                 gerar: bool = False) -> Resultado:
    """Prova o `llama-server` local: responde e tem modelo carregado."""
    inicio = time.monotonic()

    def _ms() -> int:
        return int((time.monotonic() - inicio) * 1000)

    try:
        status, corpo = get(LLAMA_HOST, LLAMA_PORTA, "/v1/models")
    except Exception as exc:
        return Resultado("llama", False,
                         f"sem resposta em {LLAMA_HOST}:{LLAMA_PORTA}"
                         f" ({type(exc).__name__})", _ms())
    if status != 200:
        return Resultado("llama", False, f"/v1/models respondeu HTTP {status}", _ms())
    try:
        modelos = _modelos_do_corpo(corpo)
    except ValueError:
        return Resultado("llama", False, "/v1/models devolveu JSON ilegível", _ms())
    if not modelos:
        return Resultado("llama", False, "nenhum modelo carregado", _ms())

    modelo = modelos[0]
    if not gerar:
        return Resultado("llama", True, f"modelo carregado: {Path(modelo).name}",
                         _ms())
    try:
        status, corpo = post(
            LLAMA_HOST, LLAMA_PORTA, "/v1/chat/completions",
            {"model": modelo,
             "messages": [{"role": "user", "content": "ok"}],
             "max_tokens": 1, "stream": False})
    except Exception as exc:
        return Resultado("llama", False,
                         f"modelo carregado, mas a geração não respondeu"
                         f" ({type(exc).__name__})", _ms())
    if status != 200:
        return Resultado("llama", False,
                         f"geração respondeu HTTP {status}", _ms())
    try:
        dados = json.loads(corpo or "{}")
        escolhas = dados.get("choices") or []
    except ValueError:
        escolhas = []
    if not escolhas:
        return Resultado("llama", False, "geração não devolveu escolha", _ms())
    return Resultado("llama", True,
                     f"modelo {Path(modelo).name} gerou 1 token", _ms())


def sondar_kiwix(get: Callable[..., tuple[int, str]] = _http_get) -> Resultado:
    """Prova o `kiwix`: responde E o acervo tem ZIM listado."""
    inicio = time.monotonic()

    def _ms() -> int:
        return int((time.monotonic() - inicio) * 1000)

    try:
        status, corpo = get(KIWIX_HOST, KIWIX_PORTA,
                            "/catalog/v2/entries?count=-1")
    except Exception as exc:
        return Resultado("kiwix", False,
                         f"sem resposta em {KIWIX_HOST}:{KIWIX_PORTA}"
                         f" ({type(exc).__name__})", _ms())
    if status != 200:
        return Resultado("kiwix", False,
                         f"/catalog/v2/entries respondeu HTTP {status}", _ms())
    total = corpo.count("<entry>")
    if total <= 0:
        return Resultado("kiwix", False,
                         "servidor de pé, mas nenhum ZIM no catálogo"
                         " (acervo não montado?)", _ms())
    return Resultado("kiwix", True, f"{total} ZIM no catálogo", _ms())


def provar(gerar: bool = False,
           get: Callable[..., tuple[int, str]] = _http_get,
           post: Callable[..., tuple[int, str]] = _http_post_json) -> dict[str, Any]:
    """Roda as duas provas e devolve o laudo completo."""
    resultados = [
        sondar_llama(get=get, post=post, gerar=gerar),
        sondar_kiwix(get=get),
    ]
    return {
        "ok": all(r.ok for r in resultados),
        "quando": datetime.now(timezone.utc).astimezone().isoformat(
            timespec="seconds"),
        "gerou": bool(gerar),
        "suplentes": [asdict(r) for r in resultados],
    }


# ---------------------------------------------------------------------------
#  Estado e alerta (só na transição)
# ---------------------------------------------------------------------------

def _ler_estado(caminho: Path) -> dict[str, Any]:
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
        return dados if isinstance(dados, dict) else {}
    except (OSError, ValueError):
        return {}


def _gravar_estado(caminho: Path, laudo: dict[str, Any]) -> None:
    """Grava o laudo sem derrubar a sonda (disco cheio não é o assunto)."""
    try:
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_text(json.dumps(laudo, ensure_ascii=False, indent=2),
                           encoding="utf-8")
    except OSError:
        pass


def mudancas(anterior: dict[str, Any], laudo: dict[str, Any]) -> list[str]:
    """Textos de alerta para o que MUDOU de estado (vazio = nada a avisar)."""
    antes = {s.get("nome"): bool(s.get("ok"))
             for s in (anterior.get("suplentes") or []) if isinstance(s, dict)}
    textos: list[str] = []
    for atual in laudo.get("suplentes") or []:
        nome = atual.get("nome")
        ok = bool(atual.get("ok"))
        # Sem estado anterior, suplente fora é notícia: o dono precisa saber.
        era = antes.get(nome, True)
        if ok == era:
            continue
        if ok:
            textos.append(f"✅ suplente {nome} voltou: {atual.get('detalhe')}")
        else:
            textos.append(f"⚠️ suplente {nome} NÃO provou que funciona:"
                          f" {atual.get('detalhe')}")
    return textos


def montar_enviar() -> Optional[Callable[[str], None]]:
    """Telegram do dono; None quando falta token/chat (não inventa canal)."""
    token = (os.getenv("TELEGRAM_BOT_TOKEN") or "").strip()
    chat = (os.getenv("OD_TELEGRAM_ADMINS") or "").split(",")[0].strip()
    if not token or not chat:
        return None

    def enviar(texto: str) -> None:
        import urllib.parse
        import urllib.request

        dados = urllib.parse.urlencode(
            {"chat_id": chat, "text": texto}).encode()
        requisicao = urllib.request.Request(
            f"https://api.telegram.org/bot{token}/sendMessage", data=dados)
        with urllib.request.urlopen(requisicao, timeout=30) as resposta:
            corpo = json.loads(resposta.read().decode("utf-8"))
        if not corpo.get("ok"):
            raise RuntimeError(f"Telegram recusou: {str(corpo)[:200]}")

    return enviar


def _log(mensagem: str) -> None:
    """Linha no journal (o timer manda stdout/stderr para lá)."""
    print(f"[sonda-suplentes] {mensagem}", flush=True)


# ---------------------------------------------------------------------------
#  CLI
# ---------------------------------------------------------------------------

def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Prova periódica dos suplentes (llama-server e kiwix).")
    parser.add_argument("--json", action="store_true",
                        help="imprime só o laudo JSON (para cron/timer)")
    parser.add_argument("--gerar", action="store_true",
                        help="prova pesada do llama: gera 1 token de verdade")
    parser.add_argument("--sem-alerta", action="store_true",
                        help="não manda Telegram (só journal e código de saída)")
    parser.add_argument("--estado", default=str(ESTADO_PADRAO),
                        help="arquivo de estado (padrão: data/suplentes_state.json)")
    args = parser.parse_args(argv)

    estado = Path(args.estado)
    anterior = _ler_estado(estado)
    laudo = provar(gerar=args.gerar)

    if args.json:
        print(json.dumps(laudo, ensure_ascii=False, indent=2))
    else:
        _log("laudo " + laudo["quando"])
        for item in laudo["suplentes"]:
            _log(Resultado(**item).linha())
        _log("resultado: " + ("todos provados" if laudo["ok"]
                              else "FALHA — suplente não provou"))

    avisos = mudancas(anterior, laudo)
    if avisos and not args.sem_alerta:
        enviar = montar_enviar()
        for texto in avisos:
            _log(texto)
            if enviar is None:
                _log("sem TELEGRAM_BOT_TOKEN/OD_TELEGRAM_ADMINS — só no journal")
                continue
            try:
                enviar("🔌 " + texto)
            except Exception as exc:      # canal fora não muda o laudo
                _log(f"Telegram falhou ({type(exc).__name__})")

    _gravar_estado(estado, laudo)
    return 0 if laudo["ok"] else 1


if __name__ == "__main__":        # pragma: no cover
    sys.exit(main())
