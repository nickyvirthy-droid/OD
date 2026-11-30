"""
OMEGA DRAKON • CORE
Módulo: core/boot_idempotente.py
Descrição: o OD volta sozinho depois de um apagão? Este módulo responde, e
           responde ANTES do apagão.

           O vigia de energia (`core/energia.py`) desliga a máquina com
           segurança e o notifier avisa quando ela volta
           (`core/queda_energia.py`). Faltava o meio do caminho: se o serviço
           de usuário não volta no boot, ninguém avisa NADA — porque quem
           avisa é justamente ele. Duas coisas fazem essa volta acontecer e
           as duas são invisíveis até o dia em que faltam:

             - **linger** do usuário (`loginctl enable-linger`): sem ele, as
               unidades `--user` (od-core, od-llm) só sobem quando alguém
               abre sessão — e depois de um apagão não há ninguém logado;
             - **unidades habilitadas**: `systemctl --user enable od-core`.

           Este módulo só LÊ o sistema (`loginctl`, `systemctl --user`) e
           devolve um veredito; nada aqui habilita, desabilita ou reinicia
           nada. Qualquer falha de leitura vira "não sei" (`None`), nunca
           exceção: check de saúde não pode derrubar o núcleo.

           Registro do item: TODO §9 "Religar quando a energia volta"
           (29/11/2026). A parte da BIOS (AC Recovery = Power On) é do dono e
           está documentada em `docs/CONTINUIDADE.md`.

Interface Viva: Nicky Virthy
Arquiteto: Alex Projeti
"""

from __future__ import annotations

import os
import subprocess
from typing import Any, Callable, Optional, Sequence

__signature__ = "OD // CORE"

# Unidades `--user` sem as quais o OD não existe depois do boot.
UNIDADES_ESSENCIAIS: tuple[str, ...] = ("od-core.service", "od-llm.service")

_TIMEOUT_S = 5.0

Executor = Callable[[list[str]], Optional[str]]


def _executar(args: list[str], timeout: float = _TIMEOUT_S) -> Optional[str]:
    """Roda um comando de LEITURA e devolve stdout (None se falhar)."""
    try:
        proc = subprocess.run(
            args, capture_output=True, text=True, timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return proc.stdout if proc.returncode == 0 else None


def usuario_atual() -> str:
    return os.getenv("OD_BOOT_USUARIO") or os.getenv("USER") or ""


def ler_linger(saida: Optional[str]) -> Optional[bool]:
    """`Linger=yes` → True; `Linger=no` → False; saída estranha → None."""
    if not saida:
        return None
    for linha in str(saida).splitlines():
        chave, _, valor = linha.partition("=")
        if chave.strip().lower() == "linger":
            valor = valor.strip().lower()
            if valor in ("yes", "true", "1"):
                return True
            if valor in ("no", "false", "0"):
                return False
    return None


def ler_habilitada(saida: Optional[str]) -> Optional[bool]:
    """`systemctl is-enabled`: habilitada quando o estado linka no boot.

    `enabled`/`enabled-runtime`/`static` contam como "sobe no boot"; `disabled`,
    `masked` e `not-found` não. Saída desconhecida → None.
    """
    if not saida:
        return None
    estado = str(saida).strip().splitlines()[0].strip().lower() if saida.strip() else ""
    if estado in ("enabled", "enabled-runtime", "static", "alias", "indirect"):
        return True
    if estado in ("disabled", "masked", "masked-runtime", "not-found", "linked"):
        return False
    return None


def verificar(
    *,
    executar: Executor = _executar,
    usuario: Optional[str] = None,
    unidades: Sequence[str] = UNIDADES_ESSENCIAIS,
) -> dict[str, Any]:
    """Veredito do boot idempotente.

    Returns:
        ``{"ok": bool, "itens": [{"nome", "ok", "detalhe"}], "detalhe": str}``
        — `ok=False` significa que, num apagão, alguma peça do OD **não**
        volta sozinha.
    """
    itens: list[dict[str, Any]] = []
    problemas: list[str] = []

    nome_usuario = usuario if usuario is not None else usuario_atual()
    if nome_usuario:
        linger = ler_linger(executar(["loginctl", "show-user", nome_usuario, "-p", "Linger"]))
    else:
        linger = None
    itens.append(
        {
            "nome": "linger",
            "ok": linger is not False,
            "detalhe": (
                "yes" if linger is True
                else "no (unidades --user só sobem com login!)" if linger is False
                else "não foi possível ler"
            ),
        }
    )
    if linger is False:
        problemas.append("linger desligado")

    for unidade in unidades:
        estado_bruto = executar(["systemctl", "--user", "is-enabled", unidade])
        habilitada = ler_habilitada(estado_bruto)
        texto = (estado_bruto or "").strip().splitlines()[0] if estado_bruto and estado_bruto.strip() else "?"
        itens.append(
            {
                "nome": unidade,
                "ok": habilitada is not False,
                "detalhe": texto if habilitada is not None else "não foi possível ler",
            }
        )
        if habilitada is False:
            problemas.append(f"{unidade} fora do boot")

    ok = not problemas
    detalhe = (
        "tudo volta no boot (" + " · ".join(f"{i['nome']}={i['detalhe']}" for i in itens) + ")"
        if ok
        else "NÃO volta sozinho: " + ", ".join(problemas)
    )
    return {"ok": ok, "itens": itens, "detalhe": detalhe}
