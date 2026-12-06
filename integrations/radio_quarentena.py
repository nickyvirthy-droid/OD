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

import difflib
import os
import re
import sqlite3
import unicodedata
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any, Optional

from core.logger import get_logger

log = get_logger("omega.integrations.radio_quarentena")

PASTAS = ("revisar", "reprovadas")
ROTULOS = {"revisar": "Revisar", "reprovadas": "Reprovadas"}

# Filtro por motivo (pedido do dono, 29/11: "filtrar por onde começar").
# A chave é derivada do que o pipeline fez com a faixa — não é uma etiqueta
# digitada à mão, então nunca diverge do que está na pasta:
#   duplicada    → `revisar/duplicadas/` (cópia exata de faixa do acervo)
#   parecida     → `revisar/` solta, com o dedupe achando a original no acervo
#   sem_original → `revisar/` solta e NADA parecido no acervo (não há o que
#                  comparar; o veredito é só pelo ouvido)
#   qualidade    → `reprovadas/` (qualidade ou duração)
MOTIVOS = {
    "duplicada": "Cópia exata",
    "parecida": "Parecida no acervo",
    "sem_original": "Sem original no acervo",
    "qualidade": "Qualidade/duração",
}
MOTIVOS_ORDEM = tuple(MOTIVOS)

# Ordenação da lista (sugestão de 29/11: "quando o objetivo for liberar disco,
# ver primeiro as maiores ajuda a decidir o que apagar"). Mesma régua do
# filtro: chave conhecida na página, chave desconhecida recusa em vez de
# ignorar em silêncio (lista pareceria ordenada sem estar).
ORDENS = {"": "Padrão", "tamanho": "Maior primeiro"}
ORDENS_ORDEM = tuple(ORDENS)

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
    return Path(os.environ.get("MP3_BASE_DIR", "/home/alex/Midia/musicas"))


def _chave_motivo(pasta: str, subpasta: str, tem_parecida: bool) -> str:
    """Qual dos `MOTIVOS` descreve esta faixa (ordem: pasta antes de parecida).

    A ordem importa: uma cópia exata também tem parecida no acervo (razão 1.0),
    mas o que o dono precisa saber primeiro é que ela é duplicata. E uma
    reprovada por qualidade não vira "sem original" mesmo que o acervo não
    tenha parecida — o motivo real é a qualidade.
    """
    if pasta == "reprovadas":
        return "qualidade"
    if subpasta == "duplicadas":
        return "duplicada"
    return "parecida" if tem_parecida else "sem_original"


def _motivo(pasta: str, subpasta: str) -> str:
    """Por que a faixa está na quarentena (para o dono saber o que julgar)."""
    if pasta == "reprovadas":
        return "reprovada por qualidade ou duração (<60 s ou bitrate baixo)"
    if subpasta == "duplicadas":
        return "cópia exata de uma faixa que já está no acervo"
    return ("o dedupe achou parecida com uma versão do acervo — pode ser "
            "gravação diferente (ao vivo, outra tiragem)")


# --- Pareamento com o acervo (a "versão que já está lá") -------------------
# Mesma régua do dedupe do pipeline (".od_sandbox/musica-v17/musica.py"):
# normaliza, tira parênteses/qualificadores ("Ao Vivo", "Clipe Oficial") para
# comparar o NÚCLEO do título e aceita igualdade, containment ou razão ≥ 0.85
# — sempre com o mesmo artista (salvo "Desconhecido"/vazio de um dos lados).
_QUALIFICADORES = re.compile(
    r"\b(ao vivo|live|acustico|acoustic|official|oficial|video|clipe|lirica|"
    r"letra|remix|remasterizado|remaster|cover|versao|version|feat|ft|dvd|cd|"
    r"single|ep)\b"
)
RAZAO_PARECIDO = 0.85
LIMITE_PARECIDOS = 3
# Contenção só vale para título RARO no acervo: "Você" está contido em
# "Acredite em Você", "Boa Sorte pra Você"… e o dono veria 3 "originais"
# falsas (medido em 29/11). Já "Gita" e "Al Capone" aparecem em 1 título
# cada e são justamente a pista certa ("I Am (Gita)", medley do Al Capone).
LIMITE_DF_CONTENCAO = 3   # aparece em 3+ títulos do acervo = comum demais
SEM_ARTISTA = {"", "desconhecido", "unknown", "artista desconhecido"}


def _normalizar(texto: str) -> str:
    """Minúsculo, sem acento e sem pontuação — a chave do dedupe."""
    t = unicodedata.normalize("NFKD", texto or "")
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"[^\w\s]", " ", t.lower())
    return re.sub(r"\s+", " ", t).strip()


def _nucleo(titulo: str) -> str:
    """Título sem parênteses/colchetes nem sufixos de versão."""
    t = re.sub(r"\([^)]*\)|\[[^\]]*\]|\{[^}]*\}", " ", _normalizar(titulo))
    return re.sub(r"\s+", " ", _QUALIFICADORES.sub(" ", t)).strip()


def indice_do_acervo(base: Optional[Path] = None) -> list[dict[str, str]]:
    """Faixas do acervo (caminho, artista, título) lidas do `acervo.db`.

    Leitura pura: o banco é aberto em modo somente-leitura. Banco ausente ou
    esquema antigo devolve lista vazia — a pré-escuta continua funcionando,
    só sem o pareamento.
    """
    raiz = Path(base) if base is not None else base_musicas()
    banco = raiz / "acervo.db"
    if not banco.is_file():
        return []
    try:
        conn = sqlite3.connect(f"file:{banco}?mode=ro", uri=True, timeout=5)
    except sqlite3.Error as exc:
        log.warn("acervo.db inacessível para o pareamento", error=str(exc))
        return []
    try:
        cur = conn.execute(
            "SELECT caminho, artista, titulo FROM musicas")
        return [{"caminho": str(c or ""), "artista": str(a or ""),
                 "titulo": str(t or "")} for c, a, t in cur]
    except sqlite3.Error as exc:
        log.warn("acervo.db sem a tabela esperada", error=str(exc))
        return []
    finally:
        conn.close()


def parecidos_no_acervo(artista: str, titulo: str,
                        indice: list[dict[str, str]]) -> list[dict[str, Any]]:
    """Faixas do acervo que o dedupe provavelmente apontou como a original.

    Devolve as até `LIMITE_PARECIDOS` melhores com `razao` (0..1) — igual =
    1.0, containment = 0.95. Lista vazia = nada parecido (pode ser faixa que
    entrou em `reprovadas/` por qualidade, sem original no acervo).
    """
    chave_art = _normalizar(artista)
    nucleo = _nucleo(titulo)
    if not nucleo:
        return []
    nucleos = [(item, _nucleo(item.get("titulo") or "")) for item in indice]

    def _df(texto: str) -> int:
        """Em quantos títulos do acervo esse núcleo aparece (contido)."""
        return sum(1 for _i, n in nucleos if n and texto in n)

    achados: list[dict[str, Any]] = []
    for item, nucleo_item in nucleos:
        art = _normalizar(item.get("artista") or "")
        if not nucleo_item:
            continue
        if (chave_art not in SEM_ARTISTA and art not in SEM_ARTISTA
                and chave_art != art):
            continue
        if nucleo == nucleo_item:
            razao = 1.0
        elif nucleo in nucleo_item:
            if _df(nucleo) >= LIMITE_DF_CONTENCAO:
                continue
            razao = 0.95
        elif nucleo_item in nucleo:
            if _df(nucleo_item) >= LIMITE_DF_CONTENCAO:
                continue
            razao = 0.95
        else:
            razao = difflib.SequenceMatcher(None, nucleo, nucleo_item).ratio()
            if razao < RAZAO_PARECIDO:
                continue
        achados.append({**item, "razao": round(razao, 3)})
    achados.sort(key=lambda i: (-i["razao"], i["titulo"].lower()))
    return achados[:LIMITE_PARECIDOS]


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


def listar_quarentena(base: Optional[Path] = None,
                      motivo: str = "",
                      ordenar: str = "") -> dict[str, Any]:
    """Lista as faixas em `revisar/` e `reprovadas/`, opcionalmente por motivo.

    Devolve `{"ok": True, "total": n, "faixas": [...], "pastas": [...],
    "motivos": [...], "filtro": ..., "total_filtrado": n}`.

    `total` é sempre a quarentena inteira (para a página mostrar "5 de 30");
    `faixas` sai filtrada quando `motivo` é uma chave de `MOTIVOS`. A
    contagem de cada motivo também é sempre a total — o chip precisa do
    número real mesmo estando dentro de outro filtro.

    `ordenar` (29/11) vale sobre a lista já filtrada: `""` mantém a ordem
    por pasta/nome (como o pipeline entrega) e `tamanho` põe as **maiores
    primeiro** (bytes decrescentes) — liberar disco é decidir o que apagar
    começando pelos MB.

    Pasta ausente não é erro (o pipeline pode não ter criado ainda): a
    resposta diz o que existe. Motivo ou ordenação desconhecida são
    `ok=False` (o handler responde 400) — parâmetro ignorado em silêncio
    mostraria lista errada sem ninguém perceber.
    """
    filtro = str(motivo or "").strip()
    if filtro and filtro not in MOTIVOS:
        return {"ok": False, "error": "motivo_invalido",
                "validos": list(MOTIVOS_ORDEM)}
    ordem = str(ordenar or "").strip()
    if ordem not in ORDENS:
        return {"ok": False, "error": "ordenar_invalido",
                "validos": [c for c in ORDENS_ORDEM if c]}
    raiz = Path(base) if base is not None else base_musicas()
    # Pareamento com o acervo (pedido do dono, 29/11: "as duas deveriam
    # estar na lista, a original que ele diz estar no acervo e a bloqueada").
    indice = indice_do_acervo(raiz)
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
                    item["parece"] = parecidos_no_acervo(
                        item["artista"], item["titulo"], indice)
                    item["motivo_chave"] = _chave_motivo(
                        pasta, subpasta, bool(item["parece"]))
                    item["motivo_rotulo"] = MOTIVOS[item["motivo_chave"]]
                    faixas.append(item)
                    existentes += 1
                    if len(faixas) >= LIMITE_FAIXAS:
                        break
        pastas.append({"pasta": pasta, "rotulo": ROTULOS.get(pasta, pasta),
                       "existe": diretorio.is_dir(), "total": existentes})
        if len(faixas) >= LIMITE_FAIXAS:
            break
    if ordem == "tamanho":
        # Maior primeiro; o desempate é o nome para a lista não "pular" entre
        # rodadas (bytes iguais acontecem em faixas do mesmo encode).
        faixas.sort(key=lambda f: (-f.get("bytes", 0), f["nome"].lower()))
    else:
        faixas.sort(key=lambda f: (
            PASTAS.index(f["pasta"]) if f["pasta"] in PASTAS else 99,
            f["subpasta"], f["nome"].lower()))
    contagem = {chave: 0 for chave in MOTIVOS_ORDEM}
    for faixa in faixas:
        contagem[faixa["motivo_chave"]] = (
            contagem.get(faixa["motivo_chave"], 0) + 1)
    exibidas = [f for f in faixas if f["motivo_chave"] == filtro] if filtro else faixas
    return {
        "ok": True,
        "total": len(faixas),
        "limite": LIMITE_FAIXAS,
        "truncado": len(faixas) >= LIMITE_FAIXAS,
        "pastas": pastas,
        "motivos": [{"chave": c, "rotulo": MOTIVOS[c], "total": contagem[c]}
                    for c in MOTIVOS_ORDEM],
        "filtro": filtro,
        "ordenar": ordem,
        "ordens": [{"chave": c, "rotulo": ORDENS[c]} for c in ORDENS_ORDEM],
        "total_filtrado": len(exibidas),
        "faixas": exibidas,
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


# ---------------------------------------------------------------------------
#  Corrigir (renomear/tags) e apagar faixas — ações do DONO
# ---------------------------------------------------------------------------
# A pré-escuta nasceu só-leitura; em 29/11 o dono pediu as correções ("mudar o
# cantor, o nome da música se estiver errado, apagar se realmente não quero").
# Continuam sendo ações dele: cada chamada vale para UMA faixa identificada, e
# apagar exige `confirmar=True` explícito no corpo.

_INVALIDOS_NOME = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def _nome_seguro(texto: str, limite: int = 160) -> str:
    """Trecho de nome de arquivo: sem separador, sem caractere de controle."""
    limpo = _INVALIDOS_NOME.sub(" ", str(texto or ""))
    limpo = re.sub(r"\s+", " ", limpo).strip(" .-_")
    return limpo[:limite].strip()


def _gravar_tags(caminho: Path, artista: str, titulo: str) -> bool:
    """Atualiza TPE1/TIT2 do MP3 (o pipeline prefere as TAGS ao nome).

    Best-effort: sem mutagen ou em arquivo sem suporte, devolve False — o
    rename já valeu e o chamador informa que só o nome mudou.
    """
    try:
        from mutagen.id3 import ID3, TIT2, TPE1
        from mutagen.mp3 import MP3
    except Exception:                 # pragma: no cover — dependência ausente
        return False
    try:
        if not caminho.suffix.lower() == ".mp3":
            return False
        MP3(caminho)                    # valida o cabeçalho antes de escrever
        try:
            tags = ID3(caminho)
        except Exception:               # arquivo sem ID3: cria um
            tags = ID3()
        if artista:
            tags.setall("TPE1", [TPE1(encoding=3, text=[artista])])
        if titulo:
            tags.setall("TIT2", [TIT2(encoding=3, text=[titulo])])
        tags.save(caminho, v2_version=3)
        return True
    except Exception as exc:
        log.warn("tags não atualizadas", arquivo=caminho.name,
                 error=type(exc).__name__)
        return False


def renomear_faixa(identificador: str, artista: str = "", titulo: str = "",
                   base: Optional[Path] = None) -> dict[str, Any]:
    """Corrige artista/título de UMA faixa da quarentena (arquivo + tags).

    O nome segue o padrão do pipeline (`Artista - Título.mp3`), então o que o
    dono corrige aqui é o que o pipeline passa a enxergar. Não move de pasta
    nem para o acervo: só renomeia no lugar. Destino já existente não é
    sobrescrito (`ja_existe`).
    """
    alvo = resolver_faixa(identificador, base)
    if alvo is None:
        return {"ok": False, "motivo": "faixa_nao_encontrada"}
    if not _nome_seguro(artista) and not _nome_seguro(titulo):
        return {"ok": False, "motivo": "nada_a_corrigir"}
    # Campo omitido mantém o valor atual (corrigir só o cantor não apaga o
    # título, e vice-versa).
    atual_artista, atual_titulo = separar_nome(alvo.stem)
    novo_artista = _nome_seguro(artista) or _nome_seguro(atual_artista)
    novo_titulo = _nome_seguro(titulo) or _nome_seguro(atual_titulo)
    stem = f"{novo_artista} - {novo_titulo}" if novo_artista else novo_titulo
    if not stem:
        return {"ok": False, "motivo": "nada_a_corrigir"}
    destino = alvo.with_name(f"{stem}{alvo.suffix.lower()}")
    if destino == alvo:
        tags = _gravar_tags(alvo, novo_artista, novo_titulo)
        return {"ok": True, "id": identificador, "antigo": identificador,
                "novo": identificador, "renomeado": False, "tags": tags}
    if destino.exists():
        return {"ok": False, "motivo": "ja_existe",
                "destino": destino.name}
    try:
        alvo.rename(destino)
    except OSError as exc:
        log.warn("rename da quarentena falhou", arquivo=alvo.name,
                 error=str(exc))
        return {"ok": False, "motivo": "falha_rename"}
    tags = _gravar_tags(destino, novo_artista, novo_titulo)
    raiz = (Path(base) if base is not None else base_musicas()).resolve()
    novo_id = destino.resolve().relative_to(raiz).as_posix()
    log.info("quarentena corrigida", de=alvo.name, para=destino.name,
             tags=tags)
    return {"ok": True, "id": novo_id, "antigo": identificador,
            "novo": novo_id, "renomeado": True, "tags": tags}


def apagar_faixa(identificador: str, base: Optional[Path] = None) -> dict[str, Any]:
    """Apaga UMA faixa da quarentena (ação irreversível do dono).

    Só apaga o que `resolver_faixa` aceita (dentro de `revisar/` ou
    `reprovadas/`); o handler exige `confirmar=true` para chegar aqui.
    """
    alvo = resolver_faixa(identificador, base)
    if alvo is None:
        return {"ok": False, "motivo": "faixa_nao_encontrada"}
    try:
        tamanho = alvo.stat().st_size
        alvo.unlink()
    except OSError as exc:
        log.warn("apagar da quarentena falhou", arquivo=alvo.name,
                 error=str(exc))
        return {"ok": False, "motivo": "falha_apagar"}
    log.info("quarentena apagada pelo dono", arquivo=alvo.name,
             bytes=tamanho)
    return {"ok": True, "id": identificador, "bytes": tamanho}


# ---------------------------------------------------------------------------
#  Ouvir a versão do acervo e APROVAR para o acervo
# ---------------------------------------------------------------------------

GENERO_PADRAO = "Outros"


def generos_do_acervo(base: Optional[Path] = None) -> list[str]:
    """Pastas de gênero que já existem em `acervo/` (para o seletor da tela)."""
    raiz = Path(base) if base is not None else base_musicas()
    pasta = raiz / "acervo"
    if not pasta.is_dir():
        return [GENERO_PADRAO]
    generos = sorted(p.name for p in pasta.iterdir() if p.is_dir())
    return generos or [GENERO_PADRAO]


def caminho_do_acervo(caminho: str, base: Optional[Path] = None) -> Optional[Path]:
    """Caminho de uma faixa DO ACERVO, se ela está no `acervo.db`.

    A lista do pareamento só mostra faixas do banco; conferir de novo aqui
    significa que esta rota nunca serve um arquivo que o banco não conhece.
    """
    texto = str(caminho or "").strip()
    if not texto or len(texto) > 400:
        return None
    raiz = (Path(base) if base is not None else base_musicas()).resolve()
    puro = PurePosixPath(texto)
    if puro.is_absolute() or ".." in puro.parts:
        return None
    if puro.parts[:1] != ("acervo",):
        return None
    if puro.suffix.lower() not in AUDIO_EXTS:
        return None
    banco = raiz / "acervo.db"
    if not banco.is_file():
        return None
    try:
        conn = sqlite3.connect(f"file:{banco}?mode=ro", uri=True, timeout=5)
        try:
            achou = conn.execute(
                "SELECT 1 FROM musicas WHERE caminho = ?", (texto,)
            ).fetchone()
        finally:
            conn.close()
    except sqlite3.Error:
        return None
    if not achou:
        return None
    alvo = (raiz / puro).resolve()
    if not alvo.is_relative_to(raiz / "acervo") or not alvo.is_file():
        return None
    return alvo


def _gravar_tcon(caminho: Path, genero: str) -> bool:
    """Grava o gênero no TCON do MP3 (decisão do dono, 29/11).

    A aprovação só movia a pasta — e o `atualizar_acervo.py` reclassifica pelo
    TCON, então uma faixa sem tag voltaria para `Outros` no ciclo seguinte e a
    escolha do dono seria desfeita. Medido no acervo: **27 das 30** faixas da
    quarentena estão sem TCON. Best-effort: se a tag falhar, a movimentação
    continua valendo e o retorno diz `tcon=false` (nada é escondido).
    """
    try:
        from mutagen.id3 import ID3, TCON
        from mutagen.mp3 import MP3
    except Exception:                 # pragma: no cover — dependência ausente
        return False
    try:
        if caminho.suffix.lower() != ".mp3":
            return False
        MP3(caminho)                  # valida o cabeçalho antes de escrever
        try:
            tags = ID3(caminho)
        except Exception:             # arquivo sem ID3: cria um
            tags = ID3()
        tags.setall("TCON", [TCON(encoding=3, text=[genero])])
        tags.save(caminho, v2_version=3)
        return True
    except Exception as exc:
        log.warn("TCON não gravado", arquivo=caminho.name,
                 error=type(exc).__name__)
        return False


def _mover_para_acervo(identificador: str, genero: str,
                       raiz: Path) -> dict[str, Any]:
    """Move UMA faixa para `acervo/<gênero>/` (sem sync — quem chama decide).

    Separado do sync porque o lote (29/11) move N faixas e roda o pipeline
    UMA vez: `_ressincronizar` reindexa o acervo inteiro e chama o AzuraCast,
    então chamar por faixa seria N vezes o mesmo trabalho.
    """
    alvo = resolver_faixa(identificador, raiz)
    if alvo is None:
        return {"ok": False, "id": identificador, "motivo": "faixa_nao_encontrada"}
    artista, titulo = separar_nome(alvo.stem)
    if not _nome_seguro(artista) or _normalizar(artista) in SEM_ARTISTA:
        return {"ok": False, "id": identificador, "motivo": "artista_obrigatorio",
                "nome": alvo.stem}
    if not _nome_seguro(titulo):
        return {"ok": False, "id": identificador, "motivo": "titulo_obrigatorio",
                "nome": alvo.stem}
    pasta_genero = raiz / "acervo" / (_nome_seguro(genero) or GENERO_PADRAO)
    destino = pasta_genero / f"{_nome_seguro(artista)} - {_nome_seguro(titulo)}.mp3"
    if destino.exists():
        return {"ok": False, "id": identificador, "motivo": "ja_existe",
                "destino": destino.resolve().relative_to(raiz).as_posix()}
    try:
        pasta_genero.mkdir(parents=True, exist_ok=True)
        alvo.rename(destino)
    except OSError as exc:
        log.warn("aprovar faixa falhou", arquivo=alvo.name, error=str(exc))
        return {"ok": False, "id": identificador, "motivo": "falha_mover"}
    # O gênero vai junto na tag: sem isso o ciclo do atualizador reclassifica
    # pelo TCON (ausente → "Outros") e desfaz a escolha do dono.
    tcon = _gravar_tcon(destino, pasta_genero.name)
    return {"ok": True, "id": identificador, "caminho":
            destino.resolve().relative_to(raiz).as_posix(), "artista": artista,
            "titulo": titulo, "genero": pasta_genero.name, "tcon": tcon}


def _sincronizar_acervo(ressincronizar: Optional[Any] = None) -> bool:
    """Roda o sync oficial do pipeline (banco + m3u + AzuraCast).

    Falha do sync não desfaz a movimentação: o arquivo já está no lugar certo
    e o próximo sync o pega. Devolve o que conseguiu, sem levantar.
    """
    if ressincronizar is None:
        from integrations.radio_cantores import _ressincronizar
        ressincronizar = _ressincronizar
    try:
        return bool(ressincronizar())
    except Exception as exc:
        log.warn("sync após aprovação falhou", error=type(exc).__name__)
        return False


def aprovar_faixa(identificador: str, genero: str = "",
                  base: Optional[Path] = None,
                  ressincronizar: Optional[Any] = None) -> dict[str, Any]:
    """Move a faixa aprovada para `acervo/<gênero>/` e roda o sync oficial.

    O que "entrar no acervo" significa aqui é o que o pipeline faz: arquivo em
    `acervo/<gênero>/Artista - Título.mp3`, indexado no `acervo.db`, nas
    playlists `.m3u` e sincronizado com o AzuraCast — por isso o sync é o
    MESMO (`radio_cantores._ressincronizar`), não uma segunda implementação.

    Só aprova faixa com artista definido: sem artista o banco/playlist não
    identificam a música (o caso "Desconhecido" precisa do ✎ antes). Destino
    já existente não é sobrescrito (`ja_existe`).
    """
    raiz = (Path(base) if base is not None else base_musicas()).resolve()
    resultado = _mover_para_acervo(identificador, genero, raiz)
    # O contrato da aprovação individual não mudou com o lote: `id`/`nome`
    # são campos do lote (para dizer QUAL faixa foi recusada) e não saem aqui.
    limpo = {k: v for k, v in resultado.items() if k not in ("id", "nome")}
    if not resultado.get("ok"):
        return limpo
    sincronizado = _sincronizar_acervo(ressincronizar)
    log.info("faixa aprovada para o acervo", artista=resultado["artista"],
             titulo=resultado["titulo"], caminho=resultado["caminho"],
             sync=sincronizado)
    return {**limpo, "sync": sincronizado}


# Teto do lote: a quarentena é de dezenas; um número grande demais aqui seria
# erro de chamada (ou abuso), não triagem.
LIMITE_LOTE = 200


def aprovar_faixas(identificadores: Any, genero: str = "",
                   base: Optional[Path] = None,
                   ressincronizar: Optional[Any] = None) -> dict[str, Any]:
    """Aprova VÁRIAS faixas de uma vez, com um único sync no fim (29/11).

    Cada faixa é decidida sozinha — sem artista, destino existente ou caminho
    inválido **não** derruba as outras: o retorno separa `aprovadas` de
    `recusadas` (com o motivo de cada uma), para a página dizer exatamente o
    que entrou e o que precisa de ✎ antes. O pipeline reindexa/sincroniza uma
    vez só, depois de mover todas.
    """
    raiz = (Path(base) if base is not None else base_musicas()).resolve()
    vistos: list[str] = []
    for identificador in list(identificadores or []):
        texto = str(identificador or "").strip()
        if texto and texto not in vistos:
            vistos.append(texto)
    if not vistos:
        return {"ok": False, "motivo": "nada_selecionado"}
    if len(vistos) > LIMITE_LOTE:
        return {"ok": False, "motivo": "lote_grande_demais",
                "limite": LIMITE_LOTE, "recebidas": len(vistos)}
    aprovadas: list[dict[str, Any]] = []
    recusadas: list[dict[str, Any]] = []
    for identificador in vistos:
        resultado = _mover_para_acervo(identificador, genero, raiz)
        (aprovadas if resultado.get("ok") else recusadas).append(resultado)
    sincronizado = _sincronizar_acervo(ressincronizar) if aprovadas else False
    if aprovadas:
        log.info("faixas aprovadas em lote", aprovadas=len(aprovadas),
                 recusadas=len(recusadas), sync=sincronizado)
    return {"ok": True, "total": len(vistos), "movidas": len(aprovadas),
            "aprovadas": aprovadas, "recusadas": recusadas,
            "sync": sincronizado}


# ---------------------------------------------------------------------------
#  Vinhetas (pedido do dono, 29/11)
# ---------------------------------------------------------------------------
# As três faixas curtas (26 s, 50 s, 55 s) ele quer como VINHETA — não no
# acervo normal. Então: saem para `vinhetas/` no host (fora de `acervo/`, fora
# do `acervo.db`, fora das playlists de gênero) e são publicadas na playlist
# `vinhetas` da estação (id 2, a mesma do `anuncio_musica.mp3`), com cópia
# para `media/vinhetas/` + `media:sync` + atribuição explícita à playlist.
# Nada toca nas playlists de música.

PASTA_VINHETAS = "vinhetas"
PLAYLIST_VINHETAS = int(os.environ.get("OD_AZURA_PLAYLIST_VINHETAS", "2"))
AZURACAST_API = os.environ.get("OD_AZURA_API", "http://127.0.0.1:8091")
AZURACAST_STATION = os.environ.get("OD_AZURA_STATION", "nicky")
CONTAINER_AZURACAST = os.environ.get("OD_AZURA_CONTAINER", "azuracast")


def _chave_azura() -> str:
    return (os.environ.get("AZURACAST_API_KEY") or "").strip()


def _azura(metodo: str, caminho: str, corpo: Optional[dict] = None,
           timeout: float = 30) -> tuple[int, Any]:
    """Chamada à API do AzuraCast (sem chave = não publica)."""
    import json as _json
    import urllib.request

    chave = _chave_azura()
    if not chave:
        return 0, {"erro": "sem_chave"}
    dados = None
    headers = {"X-API-Key": chave, "Accept": "application/json"}
    if corpo is not None:
        dados = _json.dumps(corpo).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(AZURACAST_API + caminho, data=dados,
                                 method=metodo, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            bruto = resp.read()
            return resp.status, _json.loads(bruto) if bruto else {}
    except Exception as exc:
        return 0, {"erro": type(exc).__name__}


def _publicar_na_estacao(arquivo: Path) -> dict[str, Any]:
    """Copia para `media/vinhetas/`, roda o media:sync e põe na playlist.

    Best-effort em etapas: cada uma devolve o que conseguiu; se a estação
    estiver fora, a faixa já está em `vinhetas/` no host e pode ser publicada
    de novo (`--republicar` manual) sem perda.
    """
    import subprocess

    destino = f"/var/azuracast/stations/{AZURACAST_STATION}/media/{PASTA_VINHETAS}"
    try:
        subprocess.run(["docker", "exec", CONTAINER_AZURACAST, "mkdir", "-p", destino],
                       capture_output=True, text=True, timeout=30)
        copiou = subprocess.run(
            ["docker", "cp", str(arquivo), f"{CONTAINER_AZURACAST}:{destino}/{arquivo.name}"],
            capture_output=True, text=True, timeout=120)
        if copiou.returncode != 0:
            return {"publicado": False, "motivo": "falha_copia",
                    "detalhe": (copiou.stderr or "")[:200]}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"publicado": False, "motivo": "docker_indisponivel",
                "detalhe": type(exc).__name__}

    try:
        # O binário é `azuracast_cli` DENTRO do container (não existe um
        # `azuracast` executável: o entrypoint é outro) — medido 29/11.
        sync = subprocess.run(
            ["docker", "exec", "-u", "azuracast", CONTAINER_AZURACAST,
             "azuracast_cli", "azuracast:media:sync", AZURACAST_STATION],
            capture_output=True, text=True, timeout=600)
        if sync.returncode != 0:
            return {"publicado": False, "motivo": "falha_sync",
                    "detalhe": (sync.stderr or sync.stdout or "")[:200]}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"publicado": False, "motivo": "falha_sync",
                "detalhe": type(exc).__name__}

    # Atribuição explícita à playlist de vinhetas (mídia nova entra sem dono).
    # O termo vai URL-encoded: título com espaço/acento/"⧸" quebrava o Request.
    from urllib.parse import quote
    termo = quote(arquivo.stem, safe="")
    status, dados = _azura(
        "GET", f"/api/station/{AZURACAST_STATION}/files"
               f"?searchPhrase={termo}&rowCount=50")
    if status != 200 or not isinstance(dados, dict):
        return {"publicado": True, "playlist": False, "motivo": "faixa_no_ar"}
    for linha in dados.get("rows") or []:
        if str(linha.get("path") or "") == f"{PASTA_VINHETAS}/{arquivo.name}":
            codigo, _ = _azura(
                "PUT", f"/api/station/{AZURACAST_STATION}/file/{linha.get('id')}",
                {"playlists": [PLAYLIST_VINHETAS]})
            return {"publicado": True, "playlist": codigo in (200, 204),
                    "id": linha.get("id")}
    return {"publicado": True, "playlist": False, "motivo": "nao_indexada"}


def enviar_para_vinhetas(identificador: str, base: Optional[Path] = None,
                         publicar: Optional[Any] = None) -> dict[str, Any]:
    """Tira a faixa do acervo/quarentena e a entrega como vinheta da rádio.

    Move para `vinhetas/` (host) e publica na playlist `vinhetas`. A faixa
    deixa de existir para o pipeline de música: não entra no `acervo.db` nem
    nas playlists de gênero.
    """
    alvo = resolver_faixa(identificador, base)
    if alvo is None:
        return {"ok": False, "motivo": "faixa_nao_encontrada"}
    raiz = (Path(base) if base is not None else base_musicas()).resolve()
    pasta = raiz / PASTA_VINHETAS
    destino = pasta / f"{_nome_seguro(alvo.stem)}.mp3"
    if destino.exists():
        return {"ok": False, "motivo": "ja_existe",
                "destino": destino.relative_to(raiz).as_posix()}
    try:
        pasta.mkdir(parents=True, exist_ok=True)
        alvo.rename(destino)
    except OSError as exc:
        log.warn("mover para vinhetas falhou", arquivo=alvo.name, error=str(exc))
        return {"ok": False, "motivo": "falha_mover"}

    resultado = (publicar or _publicar_na_estacao)(destino)
    caminho_rel = destino.relative_to(raiz).as_posix()
    log.info("faixa virou vinheta", caminho=caminho_rel,
             publicado=resultado.get("publicado"),
             playlist=resultado.get("playlist"))
    return {"ok": True, "vinheta": caminho_rel, **resultado}
