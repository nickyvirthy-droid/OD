"""Botão "Atualizar acervo" do painel `/admin` (ordem do dono, 30/11).

O `tools/atualizar_acervo.py` só existia por linha de comando; aqui ele ganha
um disparo a partir do painel, com o estado do último ciclo visível na tela.

**Por que um processo separado:** o ciclo de verdade leva minutos (Gemini
enriquece as faixas pendentes, reclassifica pelo TCON, ressincroniza a estação
e aquece as letras). Rodar isso dentro do `od-core` prenderia a thread que
atende o painel. Então o handler só faz o `Popen` e devolve na hora; o filho
(`python -m integrations.acervo_atualizador --executar`) roda o trabalho e é
quem grava o resultado final.

**Estado:** `data/acervo_atualizador.json` (ignorado pelo git, como o
`dev_sessao.json`), para o painel continuar mostrando o último ciclo mesmo
depois de um restart do `od-core`. O log cru fica em
`data/acervo_atualizador.log`.

Contrato:
    iniciar(limite=30, letras=True) -> {"ok": True, "ativo": True, "pid": N, ...}
                                       ou {"ok": False, "error": "ja_em_execucao"}
    estado()                        -> {"ativo": bool, "pid": N, "resultado": {...}|None, ...}
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Optional

REPO_ROOT = Path(__file__).resolve().parents[1]
ESTADO_FILE = REPO_ROOT / "data" / "acervo_atualizador.json"
LOG_FILE = REPO_ROOT / "data" / "acervo_atualizador.log"

#: Limite de faixas por ciclo (o mesmo padrão do CLI).
LIMITE_PADRAO = 30


def _agora() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _ler() -> dict[str, Any]:
    try:
        dados = json.loads(ESTADO_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return dados if isinstance(dados, dict) else {}


def _gravar(estado: dict[str, Any]) -> None:
    try:
        ESTADO_FILE.parent.mkdir(parents=True, exist_ok=True)
        ESTADO_FILE.write_text(
            json.dumps(estado, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass


def _pid_vivo(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        # Existe, mas é de outro usuário — não é o nosso caso; conta como vivo
        # para nunca disparar um segundo ciclo em cima do primeiro.
        return True
    return True


def estado() -> dict[str, Any]:
    """Estado do atualizador, fechando o que morreu sem gravar o fim."""
    dados = _ler()
    if not dados:
        return {"ativo": False, "pid": 0, "iniciado_em": "",
                "terminado_em": "", "limite": LIMITE_PADRAO, "letras": True,
                "resultado": None, "erro": "", "log": str(LOG_FILE)}
    if dados.get("ativo") and not _pid_vivo(int(dados.get("pid") or 0)) \
            and dados.get("resultado") is None:
        # Processo sumiu (kill/crash/OOM) sem gravar o resultado: fecha como
        # falha em vez de deixar a tela dizendo "rodando" para sempre.
        dados.update(ativo=False, terminado_em=_agora(),
                     erro="processo_encerrou_sem_resultado")
        _gravar(dados)
    for campo, padrao in (("ativo", False), ("pid", 0), ("iniciado_em", ""),
                          ("terminado_em", ""), ("limite", LIMITE_PADRAO),
                          ("letras", True), ("resultado", None), ("erro", "")):
        dados.setdefault(campo, padrao)
    dados.setdefault("log", str(LOG_FILE))
    return dados


def iniciar(*, limite: int = LIMITE_PADRAO, letras: bool = True) -> dict[str, Any]:
    """Sobe o ciclo em segundo plano; recusa se já houver um rodando."""
    atual = estado()
    if atual.get("ativo"):
        return {**atual, "ok": False, "error": "ja_em_execucao"}

    try:
        limite = int(limite)
    except (TypeError, ValueError):
        limite = LIMITE_PADRAO
    limite = max(1, min(limite, 500))
    comando = [
        sys.executable, "-m", "integrations.acervo_atualizador",
        "--executar", "--limite", str(limite),
    ]
    if not letras:
        comando.append("--sem-letras")
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(LOG_FILE, "ab") as saida:
            processo = subprocess.Popen(  # noqa: S603 — comando fixo da casa
                comando,
                cwd=str(REPO_ROOT),
                stdin=subprocess.DEVNULL,
                stdout=saida,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
    except OSError as erro:
        return {"ok": False, "error": "falha_ao_iniciar",
                "detalhe": type(erro).__name__}

    estado_novo: dict[str, Any] = {
        "ativo": True,
        "pid": processo.pid,
        "iniciado_em": _agora(),
        "terminado_em": "",
        "limite": limite,
        "letras": bool(letras),
        "resultado": None,
        "erro": "",
        "log": str(LOG_FILE),
    }
    _gravar(estado_novo)
    return {"ok": True, **estado_novo}


def executar(*, limite: int = LIMITE_PADRAO, letras: bool = True) -> dict[str, Any]:
    """Roda o ciclo de verdade (é o que o processo filho faz) e grava o fim."""
    try:
        from dotenv import load_dotenv

        load_dotenv(REPO_ROOT / ".env")
    except Exception:  # pragma: no cover — sem .env ainda dá para classificar
        pass

    from tools import atualizar_acervo as aa

    inicio = _agora()
    erro = ""
    try:
        resultado: Optional[dict[str, Any]] = aa.rodar(limite=limite,
                                                       letras=letras)
    except Exception as exc:  # noqa: BLE001 — o filho não pode morrer calado
        resultado = None
        erro = f"{type(exc).__name__}: {exc}"[:300]

    dados = _ler()
    dados.update(
        ativo=False,
        iniciado_em=dados.get("iniciado_em") or inicio,
        terminado_em=_agora(),
        limite=limite,
        letras=bool(letras),
        resultado=resultado,
        erro=erro,
        log=str(LOG_FILE),
    )
    _gravar(dados)
    if resultado is not None:
        print("acervo atualizado:", json.dumps(resultado, ensure_ascii=False))
    return dados


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Atualizador do acervo (painel)")
    parser.add_argument("--executar", action="store_true",
                        help="roda um ciclo agora (usado pelo disparo do painel)")
    parser.add_argument("--limite", type=int, default=LIMITE_PADRAO)
    parser.add_argument("--sem-letras", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    if args.executar:
        executar(limite=args.limite, letras=not args.sem_letras)
        return 0

    dados = estado()
    if args.json:
        print(json.dumps(dados, ensure_ascii=False, indent=2))
    else:
        print("acervo atualizado:", json.dumps(dados, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
