"""
OMEGA DRAKON • INTEGRAÇÃO
Módulo: integrations/radio_quarentena.py
Descrição: pré-escuta das faixas que o pipeline NÃO decide sozinho (ordem do
           dono, 28/11) — lista o que está em `revisar/` e `reprovadas/` e
           resolve o caminho do áudio para o `/radio-pro` tocar.

Contexto (docs/ANALISE_SISTEMA_TODO.md, item de 17/11):
    O pipeline manda para a quarentena o que ele não resolve: as 25 gravações
    "Ao Vivo" que o dedupe endurecido achou parecidas com a versão de estúdio,
    4 cópias exatas, 6 arquivos reprovados por qualidade/duração e 3 ambíguas.
    Até aqui a curadoria era às cegas — o dono decidia sem ouvir.

Limite de propósito: este módulo **só lê**. Mover para o acervo, aprovar ou
apagar continua sendo decisão do dono (regra 7: nada do dono muda sem ordem
explícita). O que ele entrega é o que faltava para decidir ouvindo.

Segurança:
  - o identificador é SEMPRE relativo (`revisar/duplicadas/faixa.mp3`);
  - nada de caminho absoluto, `..` ou extensão fora de `AUDIO_EXTS`;
  - o caminho resolvido precisa continuar dentro da pasta permitida —
    `resolve()` + `is_relative_to()` antes de abrir (mesma trava do
    `/site/{file}` em integrations/api/server.py).

Interface Viva: Nicky Virthy
Arquiteto: Alex Projeti
"""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any, Optional

from core.logger import get_logger

log = get_logger("omega.integrations.radio_quarentena")

PASTAS = ("revisar", "reprovadas")
ROTULOS = {"revisar": "Revisar", "reprovadas": "Reprovadas"}

# O pipeline produz MP3; os outros formatos entram na lista para o dia em que
# ele passar a aceitar outra coisa — o player do navegador toca todos.
AUDIO_EXTS = (".mp3", ".m4a", ".flac", ".ogg")

# Teto de itens por resposta: a quarentena é de dezenas de arquivos; se um dia
# virar milhares, a página não pode receber um JSON gigante.
LIMITE_FAIXAS = 500


def base_musicas() -> Path:
    """Pasta raiz do acervo (a mesma do pipeline e do rádio).

    Lida a cada chamada para os testes poderem apontar para `tmp_path` sem
    recarregar o módulo. `MP3_BASE_DIR` é a variável que o pipeline usa.
    """
    return Path(os.environ.get("MP3_BASE_DIR", "/home/alex/dados/musicas"))


def _motivo(pasta: str, subpasta: str) -> str:
    """Por que a faixa está na quarentena (para o dono saber o que julgar)."""
    if pasta == "reprovadas":
        return "reprovada por qualidade ou duração (<60 s ou bitrate baixo)"
    if subpasta == "duplicadas":
        return "cópia exata de uma faixa que já está no acervo"
    return ("o dedupe achou parecida com uma versão do acervo — pode ser "
            "gravação diferente (ao vivo, outra tiragem)")


def separar_nome(nome: str) -> tuple[str, str]:
    """`Artista - Título` → (artista, título); sem hífen, tudo é título."""
    texto = nome.strip()
    if " - " in texto:
        artista, titulo = texto.split(" - ", 1)
        return artista.strip(), titulo.strip()
    return "", texto


def _faixa(caminho: Path, pasta: str, base: Path, subpasta: str = "") -> dict[str, Any]:
    try:
        stat = caminho.stat()
    except OSError:                       # sumiu no meio da varredura
        return {}
    artista, titulo = separar_nome(caminho.stem)
    relativo = caminho.relative_to(base).as_posix()
    return {
        "id": relativo,
        "pasta": pasta,
        "pasta_rotulo": ROTULOS.get(pasta, pasta),
        "subpasta": subpasta,
        "nome": caminho.stem,
        "arquivo": caminho.name,
        "artista": artista,
        "titulo": titulo,
        "bytes": stat.st_size,
        "mb": round(stat.st_size / (1024 * 1024), 1),
        "modificado": datetime.fromtimestamp(stat.st_mtime).strftime(
            "%Y-%m-%d %H:%M"),
        "motivo": _motivo(pasta, subpasta),
    }


def listar_quarentena(base: Optional[Path] = None) -> dict[str, Any]:
    """Lista as faixas em `revisar/` e `reprovadas/`.

    Devolve `{"ok": True, "total": n, "faixas": [...], "pastas": [...]}`.
    Pasta ausente não é erro (o pipeline pode não ter criado ainda): a
    resposta diz o que existe. Erro de permissão vira `ok=False` com o
    motivo, sem derrubar a página.
    """
    raiz = Path(base) if base is not None else base_musicas()
    faixas: list[dict[str, Any]] = []
    pastas: list[dict[str, Any]] = []
    for pasta in PASTAS:
        diretorio = raiz / pasta
        existentes = 0
        if diretorio.is_dir():
            for caminho in sorted(diretorio.rglob("*")):
                if not caminho.is_file():
                    continue
                if caminho.suffix.lower() not in AUDIO_EXTS:
                    continue
                relativo = caminho.relative_to(diretorio)
                subpasta = relativo.parts[0] if len(relativo.parts) > 1 else ""
                item = _faixa(caminho, pasta, raiz, subpasta)
                if item:
                    faixas.append(item)
                    existentes += 1
                    if len(faixas) >= LIMITE_FAIXAS:
                        break
        pastas.append({"pasta": pasta, "rotulo": ROTULOS.get(pasta, pasta),
                       "existe": diretorio.is_dir(), "total": existentes})
        if len(faixas) >= LIMITE_FAIXAS:
            break
    faixas.sort(key=lambda f: (
        PASTAS.index(f["pasta"]) if f["pasta"] in PASTAS else 99,
        f["subpasta"], f["nome"].lower()))
    return {
        "ok": True,
        "total": len(faixas),
        "limite": LIMITE_FAIXAS,
        "truncado": len(faixas) >= LIMITE_FAIXAS,
        "pastas": pastas,
        "faixas": faixas,
    }


def resolver_faixa(identificador: str, base: Optional[Path] = None) -> Optional[Path]:
    """Identificador da lista → caminho absoluto, ou None se não for seguro.

    Aceita APENAS `revisar/...` ou `reprovadas/...` com extensão de áudio, e
    o caminho resolvido (symlink incluído) precisa continuar dentro da pasta
    permitida. Qualquer outra coisa devolve None — quem chama responde 404.
    """
    texto = str(identificador or "").strip()
    if not texto or len(texto) > 400:
        return None
    puro = PurePosixPath(texto)
    if puro.is_absolute() or ".." in puro.parts or not puro.parts:
        return None
    if puro.parts[0] not in PASTAS:
        return None
    if puro.suffix.lower() not in AUDIO_EXTS:
        return None
    raiz = (Path(base) if base is not None else base_musicas()).resolve()
    permitida = (raiz / puro.parts[0]).resolve()
    try:
        alvo = (raiz / puro).resolve()
    except OSError:
        return None
    if not alvo.is_relative_to(permitida) or not alvo.is_file():
        return None
    return alvo
