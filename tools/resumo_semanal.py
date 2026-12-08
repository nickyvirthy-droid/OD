#!/usr/bin/env python3
"""OMEGA DRAKON • TOOLS
Ferramenta: tools/resumo_semanal.py — sync semanal com o dono (item 3 do TODO)

O que é: roda todo domingo às 20h (systemd `od-sync-semanal.timer`) e manda no
Telegram do dono um retrato do estado REAL do sistema naquela hora — versão e
commit publicados, saúde do od-core, migração de filmes, discos, commits da
semana e as pendências abertas no TODO.

Por que existe: o item "agendar sync semanal com o dono" estava aberto desde
10/11 sem execução. O sync não é uma reunião de calendário — é o resumo que
chega sozinho, com número, para o dono decidir a prioridade da semana.

Regras da casa que este script respeita:
  * nada é inventado: cada linha vem de git, systemd, /proc, do `state.json`
    da migração e do próprio `docs/ANALISE_SISTEMA_TODO.md`;
  * é best-effort: Telegram sem canal ou fora do ar NÃO derruba o timer (sai
    com 0 e loga); o resumo também fica no stdout/journal;
  * sem dependência nova — stdlib + `core.telegram` (o mesmo sender dos
    avisos de backup e da quinzenal).

Uso:
    python3 tools/resumo_semanal.py            # monta e envia
    python3 tools/resumo_semanal.py --seco     # só imprime (sem Telegram)
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from core.telegram import montar_telegram  # noqa: E402

TODO = RAIZ / "docs" / "ANALISE_SISTEMA_TODO.md"
ESTADO_MIGRACAO = RAIZ / "data" / "migracao_filmes" / "state.json"
LOG_MIGRACAO = RAIZ / "data" / "migracao_filmes" / "log.txt"
SESSAO = RAIZ / "iniciar" / "session.json"

# Pontos de montagem que o dono acompanha (nome → caminho)
DISCOS = {
    "MIDIA": Path("/home/alex/Midia"),
    "Arquivos": Path("/home/alex/Arquivos"),
    "Sistema": Path("/"),
}


def carregar_env(caminho: Path | None = None) -> dict[str, str]:
    """Lê o `.env` (stdlib). Mesmo formato de `runtime.launcher.load_env`."""
    caminho = caminho or RAIZ / ".env"
    dados: dict[str, str] = {}
    if not caminho.exists():
        return dados
    for linha in caminho.read_text(encoding="utf-8", errors="replace").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        chave, _, valor = linha.partition("=")
        dados[chave.strip()] = valor.strip().strip('"').strip("'")
    return dados


def _git(*args: str, timeout: float = 10.0) -> str:
    """Saída do git no repositório; string vazia quando falha (nunca exceção)."""
    try:
        r = subprocess.run(
            ["git", *args], cwd=RAIZ, capture_output=True, text=True,
            timeout=timeout, check=False,
        )
        return r.stdout.strip() if r.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _systemctl(*args: str) -> str:
    try:
        r = subprocess.run(
            ["systemctl", "--user", *args], capture_output=True, text=True,
            timeout=10, check=False,
        )
        return r.stdout.strip() if r.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _limpar_titulo(bruto: str) -> str:
    """Tira markdown e corta no travessão; mantém a frase curta."""
    titulo = bruto.strip().lstrip("*").split("**")[0].strip(" *-—")
    if " — " in titulo:
        titulo = titulo.split(" — ")[0]
    return " ".join(titulo.split())


def _pendentes_do_todo(texto: str) -> list[str]:
    """Títulos dos checkboxes abertos, na ordem do arquivo (sem markdown).

    Alguns itens do TODO têm o título terminando em `:` e o assunto na linha
    seguinte ("Energia:" + "nobreak…") — sem juntar, o resumo mostraria só
    "Energia:", que não diz nada.
    """
    linhas = texto.splitlines()
    itens: list[str] = []
    for i, linha in enumerate(linhas):
        if not linha.strip().startswith("- [ ]"):
            continue
        titulo = _limpar_titulo(linha.strip()[5:])
        if titulo.endswith(":"):
            j = i + 1
            while j < len(linhas) and not linhas[j].strip():
                j += 1
            if j < len(linhas):
                titulo = (titulo + " " + _limpar_titulo(linhas[j])).strip()
        titulo = titulo.rstrip(":").strip()
        if titulo:
            itens.append(titulo[:120])
    return itens


def _migracao() -> dict:
    dados: dict = {}
    try:
        estado = json.loads(ESTADO_MIGRACAO.read_text(encoding="utf-8"))
        dados["prontos"] = len(estado.get("prontos", {}))
    except (OSError, ValueError, AttributeError):
        pass
    try:
        linhas = LOG_MIGRACAO.read_text(encoding="utf-8", errors="replace").splitlines()
        for linha in reversed(linhas):
            if "pendentes agora:" in linha:
                parte = linha.split("pendentes agora:")[1]
                dados["pendentes"] = parte.split("(")[0].strip()
                break
        for linha in reversed(linhas):
            if "descanso de" in linha:
                dados["ultima"] = "em descanso (30 min entre filmes)"
                break
            if linha.startswith("[") and "OK [" in linha:
                dados["ultima"] = linha.split("OK ")[-1][:80]
                break
    except OSError:
        pass
    return dados


def _saude(env: dict[str, str]) -> str:
    """`/health` com a chave da casa; texto curto, nunca exceção."""
    chave = env.get("OD_API_KEY", "")
    try:
        req = urllib.request.Request(
            "http://127.0.0.1:8000/health",
            headers={"X-API-Key": chave} if chave else {},
        )
        with urllib.request.urlopen(req, timeout=6) as r:
            d = json.loads(r.read())
        return f"{'up' if d.get('ok') else 'degraded'} ({len(d.get('checks', []))} checks)"
    except Exception as exc:  # noqa: BLE001 — resumo não pode quebrar por isso
        return f"sem resposta ({type(exc).__name__})"


def _uptime() -> str:
    try:
        seg = float(Path("/proc/uptime").read_text().split()[0])
    except (OSError, ValueError, IndexError):
        return "?"
    dias, resto = divmod(int(seg), 86400)
    horas = resto // 3600
    return f"{dias}d {horas}h" if dias else f"{horas}h"


def coletar(env: dict[str, str] | None = None) -> dict:
    """Junta tudo que o resumo mostra (cada campo é best-effort)."""
    env = env if env is not None else carregar_env()
    dados: dict = {"quando": datetime.now()}

    dados["versao"] = env.get("OD_VERSION", "?")
    head = _git("rev-parse", "--short", "HEAD")
    remoto = _git("rev-parse", "--short", "origin/master")
    dados["head"] = head or "?"
    dados["remoto"] = remoto or "?"
    dados["publicado"] = bool(head) and head == remoto
    sujo = _git("status", "--porcelain")
    dados["sujeira"] = len([l for l in sujo.splitlines() if l.strip()])

    dados["core_ativo"] = _systemctl("is-active", "od-core") == "active"
    dados["uptime"] = _uptime()
    dados["saude"] = _saude(env) if dados["core_ativo"] else "parado"

    dados["migracao"] = _migracao()

    discos = {}
    for nome, caminho in DISCOS.items():
        try:
            total, usado, livre = shutil.disk_usage(caminho)
            discos[nome] = f"{livre / 2**30:.0f} G livres ({usado / total * 100:.0f}% usado)"
        except OSError:
            discos[nome] = "fora do ar"
    dados["discos"] = discos

    commits = _git("log", "--since=7 days ago", "--oneline")
    lista = [l for l in commits.splitlines() if l.strip()]
    dados["commits_semana"] = len(lista)
    dados["ultimos_commits"] = [l[:70] for l in lista[:3]]

    try:
        todo = TODO.read_text(encoding="utf-8")
        dados["pendencias"] = _pendentes_do_todo(todo)
    except OSError:
        dados["pendencias"] = []

    try:
        sessao = json.loads(SESSAO.read_text(encoding="utf-8"))
        dados["proximo"] = str(sessao.get("next", ""))[:200]
    except (OSError, ValueError, AttributeError):
        dados["proximo"] = ""

    return dados


def montar_texto(d: dict) -> str:
    """Formata o resumo para o Telegram (texto puro, sem markdown)."""
    quando = d.get("quando") or datetime.now()
    linhas = [f"📅 Sync semanal OD — {quando.strftime('%d/%m/%Y')}", ""]

    sujeira = d.get("sujeira") or 0
    arvore = "limpa" if not sujeira else f"com {sujeira} arquivo(s) alterado(s)"
    if d.get("publicado"):
        linhas.append(
            f"Versão {d.get('versao')} · HEAD {d.get('head')} publicado, árvore {arvore}"
        )
    else:
        linhas.append(
            f"Versão {d.get('versao')} · HEAD {d.get('head')} NÃO publicado "
            f"(origin {d.get('remoto')}), árvore {arvore}"
        )

    estado = "ativo" if d.get("core_ativo") else "PARADO"
    linhas.append(
        f"od-core: {estado} (uptime {d.get('uptime')}) · /health {d.get('saude')}"
    )

    mig = d.get("migracao") or {}
    if mig:
        linhas.append(
            "Migração Filmes: "
            + f"{mig.get('prontos', '?')} prontos · {mig.get('pendentes', '?')} pendentes"
            + (f" · {mig['ultima']}" if mig.get("ultima") else "")
        )

    discos = d.get("discos") or {}
    if discos:
        linhas.append("HDs: " + " · ".join(f"{k} {v}" for k, v in discos.items()))

    linhas.append(f"Commits na semana: {d.get('commits_semana', 0)}")
    for c in d.get("ultimos_commits", []):
        linhas.append(f"  · {c}")

    pend = d.get("pendencias") or []
    linhas.append("")
    linhas.append(f"Pendências abertas no TODO: {len(pend)}")
    for i, item in enumerate(pend[:8], 1):
        linhas.append(f"{i}. {item}")
    if len(pend) > 8:
        linhas.append(f"... e mais {len(pend) - 8}")

    if d.get("proximo"):
        linhas.append("")
        linhas.append(f"Próximo da fila: {d['proximo']}")

    linhas.append("")
    linhas.append("Responda aqui o que priorizar nesta semana.")
    return "\n".join(linhas)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--seco", action="store_true", help="só imprime, sem Telegram")
    args = ap.parse_args(argv)

    env = carregar_env()
    texto = montar_texto(coletar(env))
    print(texto)
    if args.seco:
        return 0

    enviar = montar_telegram(lambda k, default="": env.get(k, default))
    if enviar is None:
        print("resumo_semanal: sem canal Telegram (TELEGRAM_BOT_TOKEN/OD_TELEGRAM_ADMINS)")
        return 0  # best-effort: o resumo já está no journal
    ok = enviar(texto)
    print(f"resumo_semanal: telegram={'ok' if ok else 'falhou'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
