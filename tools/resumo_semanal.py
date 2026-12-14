#!/usr/bin/env python3
"""OMEGA DRAKON • TOOLS
Ferramenta: tools/resumo_semanal.py — sync semanal com o dono (item 3 do TODO)

O que é: roda todo domingo às 20h (systemd `od-sync-semanal.timer`) e **só
avisa quando há algo fora do normal** (pedido do dono em 08/12: "só avisar
quando houver algo fora do normal"). Semana sã não gera mensagem — o resumo
completo fica no journal.

Anomalias que disparam aviso: commit não publicado, árvore suja, `od-core`
parado ou `/health` diferente de `up`, disco com menos de 10% (ou 10 G) livre,
migração de filmes sem registro há mais de 6 h com pendentes, e destino da
migração com menos de 20 G. Qualquer uma delas manda o resumo inteiro, com os
alertas no topo.

`--seco` imprime sem enviar; `--sempre` envia o resumo mesmo sem alerta (útil
para ver o retrato completo na mão).

Regras da casa que este script respeita:
  * nada é inventado: cada linha vem de git, systemd, /proc, do `state.json`
    da migração e do próprio `docs/ANALISE_SISTEMA_TODO.md`;
  * silêncio é o estado normal: só há mensagem quando `avaliar_alertas`
    encontra algo fora do padrão medido abaixo;
  * é best-effort: Telegram sem canal ou fora do ar NÃO derruba o timer (sai
    com 0 e loga); o resumo também fica no stdout/journal;
  * sem dependência nova — stdlib + `core.telegram` (o mesmo sender dos
    avisos de backup e da quinzenal).

Uso:
    python3 tools/resumo_semanal.py            # avisa só se houver anomalia
    python3 tools/resumo_semanal.py --sempre   # manda o resumo de qualquer jeito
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

# Limites do "fora do normal" — medidos no estado sadio de 08/12/2026
LIMITE_DISCO_PCT = 10.0     # menos de 10% livre num HD já é aperto
LIMITE_DISCO_G = 10.0       # ...e menos de 10 G é aperto em qualquer tamanho
LIMITE_MIGRACAO_H = 6.0     # sem nenhum registro no log por 6 h = parada
LIMITE_DESTINO_G = 20.0     # re-encode precisa de espaço para o .mkv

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
        for linha in reversed(linhas):
            if "destino com" in linha and "G livres" in linha:
                try:
                    parte = linha.split("destino com")[1].split("G livres")[0]
                    dados["destino_livre_g"] = float(parte.strip())
                except (IndexError, ValueError):
                    pass
                break
        # último registro do log, em qualquer linha com carimbo [DD/MM HH:MM:SS]
        for linha in reversed(linhas):
            carimbo = linha[:20]
            if carimbo.startswith("[") and "]" in carimbo:
                try:
                    dados["ultimo_registro"] = datetime.strptime(
                        carimbo[1:carimbo.index("]")], "%d/%m %H:%M:%S"
                    ).replace(year=datetime.now().year)
                except ValueError:
                    pass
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
    livres: dict[str, float] = {}
    for nome, caminho in DISCOS.items():
        try:
            total, usado, livre = shutil.disk_usage(caminho)
            discos[nome] = f"{livre / 2**30:.0f} G livres ({usado / total * 100:.0f}% usado)"
            livres[nome] = livre / 2**30
            dados.setdefault("discos_pct_livre", {})[nome] = livre / total * 100
        except OSError:
            discos[nome] = "fora do ar"
            livres[nome] = 0.0
    dados["discos"] = discos
    dados["discos_livres_g"] = livres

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


def avaliar_alertas(d: dict, agora: datetime | None = None) -> list[str]:
    """O que está fora do normal — lista vazia = semana sã, sem mensagem.

    Só entra aqui o que pede ação do dono ou do assistente. Pendência aberta
    no TODO NÃO é anomalia (o projeto vive com elas); commit não publicado,
    serviço parado, disco apertado e migração travada são.
    """
    # O relógio de referência é o da PRÓPRIA coleta (`d["quando"]`, o
    # mesmo que montar_texto usa) — avaliar contra o relógio de parede
    # fazia o teste com estado fixo virar bomba de tempo (falhou em
    # 14/12: fixture de 13/12 avaliada contra "agora" dava "migração
    # parada há 14 h"). Em produção `coletar()` grava `quando = now()`,
    # então o comportamento real não muda.
    agora = agora or d.get("quando") or datetime.now()
    alertas: list[str] = []

    head, remoto = d.get("head"), d.get("remoto")
    if head and remoto and head != remoto:
        alertas.append(f"commit {head} não publicado (origin está em {remoto})")
    sujeira = d.get("sujeira") or 0
    if sujeira:
        alertas.append(f"árvore suja: {sujeira} arquivo(s) sem commit")

    if not d.get("core_ativo"):
        alertas.append("od-core parado")
    elif d.get("saude") and not str(d["saude"]).startswith("up"):
        alertas.append(f"/health fora do normal: {d['saude']}")

    pct = d.get("discos_pct_livre") or {}
    livres = d.get("discos_livres_g") or {}
    for nome, livre in livres.items():
        apertado_pct = pct.get(nome, 100.0) < LIMITE_DISCO_PCT
        if apertado_pct or livre < LIMITE_DISCO_G:
            alertas.append(f"disco {nome} apertado: {livre:.0f} G livres")

    mig = d.get("migracao") or {}
    destino = mig.get("destino_livre_g")
    if destino is not None and destino < LIMITE_DESTINO_G:
        alertas.append(f"destino da migração com {destino:.0f} G livres")

    registro = mig.get("ultimo_registro")
    pendentes = str(mig.get("pendentes", "0")).strip()
    if registro and pendentes not in ("", "0"):
        horas = (agora - registro).total_seconds() / 3600
        if horas > LIMITE_MIGRACAO_H:
            alertas.append(
                f"migração parada há {horas:.0f} h ({pendentes} pendentes)"
            )

    return alertas


def montar_texto(d: dict) -> str:
    """Formata o resumo para o Telegram (texto puro, sem markdown)."""
    quando = d.get("quando") or datetime.now()
    alertas = d.get("alertas") or []
    if alertas:
        linhas = [
            f"⚠️ Sync semanal OD — {quando.strftime('%d/%m/%Y')}: "
            f"{len(alertas)} coisa(s) fora do normal",
            "",
        ]
        linhas.extend(f"• {a}" for a in alertas)
        linhas.append("")
    else:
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
    ap.add_argument(
        "--sempre",
        action="store_true",
        help="manda o resumo mesmo sem anomalia (o padrão é só avisar)",
    )
    args = ap.parse_args(argv)

    env = carregar_env()
    dados = coletar(env)
    dados["alertas"] = avaliar_alertas(dados)
    texto = montar_texto(dados)
    print(texto)

    if not dados["alertas"] and not args.sempre:
        # Semana sã: o dono não recebe nada. O retrato completo já saiu no
        # journal (StandardOutput) para quem for investigar.
        print("resumo_semanal: nada fora do normal, sem aviso")
        return 0
    if args.seco:
        return 0

    enviar = montar_telegram(lambda k, default="": env.get(k, default))
    if enviar is None:
        print("resumo_semanal: sem canal Telegram (TELEGRAM_BOT_TOKEN/OD_TELEGRAM_ADMINS)")
        return 0  # best-effort: o resumo já está no journal
    if not dados["alertas"]:
        texto = montar_texto({**dados, "alertas": []})
    ok = enviar(texto)
    print(f"resumo_semanal: telegram={'ok' if ok else 'falhou'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
