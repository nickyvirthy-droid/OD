"""Cantores indesejados do dono — lista e regra "toca uma vez e apaga".

Ordem do dono (recado de 05/11 no txt.txt, confirmada em 05/11 20:40):

    "Existem cantores que não desejo no meu acervo. Por exemplo Annita, se o
    usuário pedir essa música ela baixa, toca pra ele e depois é deletada.
    Vamos fazer uma lista de Cantores indesejados, vou preenchendo conforme
    lembro."

Desenho (mínimo e honesto):

- A LISTA é um arquivo de texto simples, uma pessoa por linha, editável à
  mão ou pela API — ``data/cantores_indesejados.txt`` (linha com ``#`` é
  comentário). Vazia por padrão: o dono vai preenchendo.
- A REGRA vale para o pedido do ouvinte: se o artista está na lista (ou a
  MÚSICA está na lista de bloqueadas), a música **toca normalmente** (o
  ouvinte pediu) e entra num registro ``data/radio_apagar_depois.json``.
- **Janela de decisão (ordem de 17/11):** o dono é avisado na hora e tem
  ``HORAS_DECISAO`` (24 h) para **permitir** a faixa — ela fica no acervo e
  o par vai para ``data/cantores_excecoes.txt``. Sem decisão, passada a
  janela, o arquivo sai do acervo, o banco e as playlists são refeitos e o
  AzuraCast é sincronizado (mesmo caminho do pipeline;
  ``azuracast:media:sync`` remove o que não existe mais em disco).
- Nada é apagado sem passar por esse registro: quem apaga é
  ``limpar_tocados()``, chamado no webhook da rádio (a cada troca de
  faixa) — nunca no meio de um download.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from core.logger import get_logger

log = get_logger("omega.integrations.radio_cantores")

RAIZ = Path(__file__).resolve().parents[1]
BASE_MUSICAS = Path(os.environ.get("OD_BASE_MUSICAS", "/home/alex/dados/musicas"))
LISTA = Path(os.environ.get("OD_CANTORES_LISTA",
                            str(RAIZ / "data" / "cantores_indesejados.txt")))
LISTA_EXCECOES = Path(os.environ.get("OD_CANTORES_EXCECOES",
                                    str(RAIZ / "data" / "cantores_excecoes.txt")))
LISTA_BLOQUEADAS = Path(os.environ.get("OD_MUSICAS_BLOQUEADAS",
                                      str(RAIZ / "data" / "musicas_bloqueadas.txt")))
REGISTRO = Path(os.environ.get("OD_CANTORES_REGISTRO",
                               str(RAIZ / "data" / "radio_apagar_depois.json")))
#: Estado do resumo diário (último dia enviado) — evita repetir no dia.
RESUMO_ESTADO = Path(os.environ.get(
    "OD_RADIO_RESUMO_ESTADO",
    str(RAIZ / "data" / "radio_decisoes_resumo.json")))
#: Hora local a partir da qual o resumo diário pode sair.
HORA_RESUMO = int(os.environ.get("OD_RADIO_RESUMO_HORA", "9"))
#: Pedido que nunca tocou não fica pendurado para sempre.
HORAS_LIMITE = int(os.environ.get("OD_CANTORES_HORAS_LIMITE", "48"))
#: Janela de decisão do dono (ordem de 17/11): quando entra faixa de cantor
#: bloqueado OU música bloqueada, ele é avisado e tem 24 h para permitir;
#: sem decisão, a faixa é apagada automaticamente.
HORAS_DECISAO = int(os.environ.get("OD_CANTORES_HORAS_DECISAO", "24"))
#: Lembrete de push antes do fim da janela (ordem de 17/11): "faltam
#: HORAS_LEMBRETE horas para a faixa ser apagada".
HORAS_LEMBRETE = int(os.environ.get("OD_CANTORES_HORAS_LEMBRETE", "2"))
MUSICA_PYTHON = Path(os.environ.get("OD_MUSICA_PYTHON",
                                    str(BASE_MUSICAS / "venv/bin/python")))

CABECALHO = """# Cantores que o dono NAO quer no acervo (05/11/2026).
# Um por linha. Linha com # e comentario.
# Regra: se um ouvinte pedir, a musica TOCA UMA VEZ e depois e apagada.
# Exemplo (descomente para valer):
# Annita
"""

CABECALHO_EXCECOES = """# Musicas permitidas de cantores bloqueados (ordem do dono, 17/11/2026).
# Formato: Artista | Titulo (uma por linha. Linha com # e comentario).
# Exemplo:
# Annita | Envolver
"""

CABECALHO_BLOQUEADAS = """# Musicas que o dono NAO quer no acervo (excluidas e bloqueadas individualmente).
# Formato: Artista | Titulo (uma por linha. Linha com # e comentario).
# Exemplo:
# Fulano | Musica Chata
"""


def _sem_acento(texto: str) -> str:
    decomposto = unicodedata.normalize("NFD", str(texto or ""))
    return "".join(c for c in decomposto if unicodedata.category(c) != "Mn")


def normalizar(texto: str) -> str:
    """Compara sem caixa, sem acento e sem pontuação (``Annita`` = ``annitá``)."""
    limpo = re.sub(r"[^a-z0-9 ]+", " ", _sem_acento(texto).lower())
    return re.sub(r"\s+", " ", limpo).strip()


def _arquivo(caminho: Optional[Path] = None) -> Path:
    return Path(caminho or LISTA)


def _ler(caminho: Optional[Path] = None) -> list[str]:
    arquivo = _arquivo(caminho)
    if not arquivo.exists():
        return []
    nomes = []
    for linha in arquivo.read_text(encoding="utf-8").splitlines():
        texto = linha.strip()
        if not texto or texto.startswith("#"):
            continue
        nomes.append(texto)
    return nomes


def listar(*, caminho: Optional[Path] = None) -> list[str]:
    """Nomes cadastrados, na ordem do arquivo (sem duplicados)."""
    vistos: set[str] = set()
    saida = []
    for nome in _ler(caminho):
        chave = normalizar(nome)
        if chave and chave not in vistos:
            vistos.add(chave)
            saida.append(nome)
    return saida


def adicionar(nome: str, *, caminho: Optional[Path] = None) -> bool:
    """Inclui um cantor. Idempotente; False se vazio ou já estava na lista."""
    nome = (nome or "").strip()
    if not nome or len(nome) > 80:
        return False
    if indesejado(nome, caminho=caminho):
        return False
    arquivo = _arquivo(caminho)
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    if not arquivo.exists():
        arquivo.write_text(CABECALHO, encoding="utf-8")
    with arquivo.open("a", encoding="utf-8") as f:
        f.write(nome + "\n")
    log.info("cantor indesejado incluido", nome=nome)
    return True


def remover(nome: str, *, caminho: Optional[Path] = None) -> bool:
    """Tira o cantor da lista; False se não estava lá."""
    alvo = normalizar(nome)
    if not alvo:
        return False
    arquivo = _arquivo(caminho)
    if not arquivo.exists():
        return False
    linhas = arquivo.read_text(encoding="utf-8").splitlines()
    restantes = [l for l in linhas if l.strip().startswith("#")
                 or normalizar(l) != alvo]
    if len(restantes) == len(linhas):
        return False
    arquivo.write_text("\n".join(restantes).rstrip("\n") + "\n", encoding="utf-8")
    log.info("cantor indesejado removido", nome=nome)
    return True


# ---------------------------------------------------------------------------
#  Pares Artista | Titulo (Exceções permitidas e Músicas bloqueadas)
# ---------------------------------------------------------------------------

def _ler_pares(caminho: Path) -> list[tuple[str, str]]:
    if not caminho.exists():
        return []
    pares: list[tuple[str, str]] = []
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        texto = linha.strip()
        if not texto or texto.startswith("#") or "|" not in texto:
            continue
        partes = [p.strip() for p in texto.split("|", 1)]
        if len(partes) == 2 and partes[0] and partes[1]:
            pares.append((partes[0], partes[1]))
    return pares


def _casa_par(artista: str, titulo: str, pares: list[tuple[str, str]]) -> bool:
    art = normalizar(artista)
    tit = normalizar(titulo)
    if not art or not tit:
        return False
    for p_art, p_tit in pares:
        par_art = normalizar(p_art)
        par_tit = normalizar(p_tit)
        if not par_art or not par_tit:
            continue
        art_bate = (par_art == art or par_art in art or art in par_art or
                    f" {par_art} " in f" {art} ")
        tit_bate = (par_tit == tit or par_tit in tit or tit in par_tit)
        if art_bate and tit_bate:
            return True
    return False


def _adicionar_par(arquivo: Path, cabecalho: str, artista: str, titulo: str) -> bool:
    artista = (artista or "").strip()
    titulo = (titulo or "").strip()
    if not artista or not titulo or len(artista) > 80 or len(titulo) > 120:
        return False
    for p_art, p_tit in _ler_pares(arquivo):
        if normalizar(p_art) == normalizar(artista) and normalizar(p_tit) == normalizar(titulo):
            return False
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    if not arquivo.exists():
        arquivo.write_text(cabecalho, encoding="utf-8")
    with arquivo.open("a", encoding="utf-8") as f:
        f.write(f"{artista} | {titulo}\n")
    return True


def _remover_par(arquivo: Path, artista: str, titulo: str) -> bool:
    if not arquivo.exists():
        return False
    alvo_art = normalizar(artista)
    alvo_tit = normalizar(titulo)
    linhas = arquivo.read_text(encoding="utf-8").splitlines()
    restantes = []
    removido = False
    for l in linhas:
        texto = l.strip()
        if texto.startswith("#") or "|" not in texto:
            restantes.append(l)
            continue
        p = [x.strip() for x in texto.split("|", 1)]
        if len(p) == 2 and normalizar(p[0]) == alvo_art and normalizar(p[1]) == alvo_tit:
            removido = True
            continue
        restantes.append(l)
    if not removido:
        return False
    arquivo.write_text("\n".join(restantes).rstrip("\n") + "\n", encoding="utf-8")
    return True


# ---------------------------------------------------------------------------
#  Exceções de cantores bloqueados (músicas permitidas que não são apagadas)
# ---------------------------------------------------------------------------

def eh_excecao(artista: str, titulo: str, *, caminho: Optional[Path] = None) -> bool:
    """True se (artista, titulo) é uma exceção permitida de cantor indesejado."""
    arquivo = Path(caminho or LISTA_EXCECOES)
    return _casa_par(artista, titulo, _ler_pares(arquivo))


def listar_excecoes(*, caminho: Optional[Path] = None) -> list[dict[str, str]]:
    arquivo = Path(caminho or LISTA_EXCECOES)
    return [{"artista": a, "titulo": t} for a, t in _ler_pares(arquivo)]


def adicionar_excecao(artista: str, titulo: str, *, caminho: Optional[Path] = None) -> bool:
    arquivo = Path(caminho or LISTA_EXCECOES)
    ok = _adicionar_par(arquivo, CABECALHO_EXCECOES, artista, titulo)
    if ok:
        log.info("excecao de cantor indesejado incluida", artista=artista, titulo=titulo)
    return ok


def remover_excecao(artista: str, titulo: str, *, caminho: Optional[Path] = None) -> bool:
    arquivo = Path(caminho or LISTA_EXCECOES)
    ok = _remover_par(arquivo, artista, titulo)
    if ok:
        log.info("excecao de cantor indesejado removida", artista=artista, titulo=titulo)
    return ok


def linhas_excecoes(*, caminho: Optional[Path] = None) -> str:
    arquivo = Path(caminho or LISTA_EXCECOES)
    if not arquivo.exists():
        return CABECALHO_EXCECOES
    return arquivo.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
#  Músicas indesejadas (bloqueadas no acervo e na rádio)
# ---------------------------------------------------------------------------

def musica_bloqueada(artista: str, titulo: str = "", *, caminho: Optional[Path] = None) -> bool:
    """True se a música específica está na lista de bloqueadas."""
    arquivo = Path(caminho or LISTA_BLOQUEADAS)
    pares = _ler_pares(arquivo)
    if not titulo:
        alvo = normalizar(artista)
        return any(normalizar(f"{p_art} {p_tit}") in alvo or alvo in normalizar(f"{p_art} {p_tit}")
                   for p_art, p_tit in pares)
    return _casa_par(artista, titulo, pares)


def listar_musicas_bloqueadas(*, caminho: Optional[Path] = None) -> list[dict[str, str]]:
    arquivo = Path(caminho or LISTA_BLOQUEADAS)
    return [{"artista": a, "titulo": t} for a, t in _ler_pares(arquivo)]


def adicionar_musica_bloqueada(artista: str, titulo: str, *, caminho: Optional[Path] = None) -> bool:
    arquivo = Path(caminho or LISTA_BLOQUEADAS)
    ok = _adicionar_par(arquivo, CABECALHO_BLOQUEADAS, artista, titulo)
    if ok:
        log.info("musica bloqueada incluida", artista=artista, titulo=titulo)
    return ok


def remover_musica_bloqueada(artista: str, titulo: str, *, caminho: Optional[Path] = None) -> bool:
    arquivo = Path(caminho or LISTA_BLOQUEADAS)
    ok = _remover_par(arquivo, artista, titulo)
    if ok:
        log.info("musica bloqueada removida", artista=artista, titulo=titulo)
    return ok


def linhas_bloqueadas(*, caminho: Optional[Path] = None) -> str:
    arquivo = Path(caminho or LISTA_BLOQUEADAS)
    if not arquivo.exists():
        return CABECALHO_BLOQUEADAS
    return arquivo.read_text(encoding="utf-8")


def indesejado(
    artista: str,
    titulo: str = "",
    *,
    caminho: Optional[Path] = None,
    caminho_excecoes: Optional[Path] = None,
) -> bool:
    """True quando o artista (ou um dos artistas do campo) está na lista.

    Compara sem caixa/acento. Vale tanto ``Annita`` quanto
    ``Annita e Fulano`` / ``Fulano ft. Annita`` — a lista casa por pessoa.
    EXCEÇÃO: se (artista, titulo) for exceção permitida, devolve False.
    """
    alvo = normalizar(artista)
    if not alvo:
        return False
    if titulo and eh_excecao(artista, titulo, caminho=caminho_excecoes):
        return False
    tokens = set(alvo.split())
    for nome in _ler(caminho):
        chave = normalizar(nome)
        if not chave:
            continue
        if alvo == chave or chave in tokens or f" {chave} " in f" {alvo} ":
            return True
    return False


# ---------------------------------------------------------------------------
#  "Toca uma vez e apaga" — registro dos pedidos marcados
# ---------------------------------------------------------------------------

def _agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _ler_registro(caminho: Optional[Path] = None) -> list[dict[str, Any]]:
    arquivo = Path(caminho or REGISTRO)
    if not arquivo.exists():
        return []
    try:
        dados = json.loads(arquivo.read_text(encoding="utf-8") or "[]")
    except (ValueError, OSError):
        return []
    return [item for item in dados if isinstance(item, dict)]


def _gravar_registro(itens: list[dict[str, Any]],
                     caminho: Optional[Path] = None) -> None:
    arquivo = Path(caminho or REGISTRO)
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    temporario = arquivo.with_suffix(".tmp")
    temporario.write_text(json.dumps(itens, ensure_ascii=False, indent=1),
                          encoding="utf-8")
    temporario.replace(arquivo)


def registrar_para_apagar(
    artista: str, titulo: str, caminho: str = "",
    *, registro: Optional[Path] = None, motivo: str = "cantor",
    usuario: str = "", push: Any = None,
    ao_abrir_janela: Optional[Callable[[dict[str, Any]], Any]] = None,
) -> Optional[dict[str, Any]]:
    """Marca a faixa para a DECISÃO do dono (24 h) — idempotente.

    Ordem de 17/11: faixa de cantor bloqueado ou música bloqueada toca uma
    vez para quem pediu e o dono é avisado. Ele tem ``HORAS_DECISAO`` (24 h)
    para permitir (`decidir(..., permitir=True)`); sem decisão, o webhook da
    rádio apaga a faixa (`limpar_tocados`).

    ``motivo`` é "cantor" ou "musica" (vai para o aviso e para o painel).

    ``ao_abrir_janela`` é chamado SÓ quando uma janela nova começa (faixa
    inédita ou que voltou depois de apagada/negada). Antes os chamadores
    avisavam o dono a cada chamada; como a função é idempotente e devolve o
    registro ANTIGO, a faixa baixada de novo gerava "Decisão de 24 h" de um
    prazo já vencido (achado de 18/11).
    """
    if not normalizar(artista) and not normalizar(titulo):
        return None
    itens = _ler_registro(registro)
    chave = (normalizar(artista), normalizar(titulo))
    for item in itens:
        if (normalizar(str(item.get("artista") or "")),
                normalizar(str(item.get("titulo") or ""))) != chave:
            continue
        status = str(item.get("status") or "")
        if status != "apagada":
            # Aguardando (idempotente) ou já permitida: nada novo a avisar.
            return item
        # A faixa VOLTOU depois de apagada/negada (o acervo pode ser
        # baixado de novo por desenho — 17/11). Reabre a janela uma vez:
        # sem isto o registro vencido ficava mudo para sempre e a faixa
        # nunca mais seria apagada.
        agora = datetime.now(timezone.utc)
        item.update(
            caminho=str(caminho or ""),
            motivo=str(motivo or item.get("motivo") or "cantor"),
            usuario=str(usuario or item.get("usuario") or ""),
            criado_em=agora.isoformat(timespec="seconds"),
            decidir_ate=(agora + timedelta(hours=HORAS_DECISAO))
            .isoformat(timespec="seconds"),
            tocou_em="", status="aguardando",
        )
        for campo in ("lembrete_em", "motivo_fim", "apagada_em",
                      "decidido_em"):
            item.pop(campo, None)
        _gravar_registro(itens, registro)
        log.info("janela de decisao reaberta (faixa voltou ao acervo)",
                 artista=item.get("artista"), titulo=item.get("titulo"),
                 decidir_ate=item["decidir_ate"])
        _avisar_push_de_decisao(item, push)
        if ao_abrir_janela is not None:
            try:
                ao_abrir_janela(item)
            except Exception as exc:      # aviso é caminho, não portão
                log.warn("aviso de decisao falhou",
                         error=type(exc).__name__)
        return item
    agora = datetime.now(timezone.utc)
    item = {"artista": str(artista or ""), "titulo": str(titulo or ""),
            "caminho": str(caminho or ""), "motivo": str(motivo or "cantor"),
            "usuario": str(usuario or ""),
            "criado_em": agora.isoformat(timespec="seconds"),
            "decidir_ate": (agora + timedelta(hours=HORAS_DECISAO))
            .isoformat(timespec="seconds"),
            "tocou_em": "", "status": "aguardando"}
    itens.append(item)
    _gravar_registro(itens, registro)
    log.info("faixa aguardando decisao do dono",
             artista=artista, titulo=titulo, motivo=item["motivo"],
             decidir_ate=item["decidir_ate"])
    # Só na PRIMEIRA marcação: faixa repetida não vira spam de push.
    _avisar_push_de_decisao(item, push)
    if ao_abrir_janela is not None:
        try:
            ao_abrir_janela(item)
        except Exception as exc:          # aviso é caminho, não portão
            log.warn("aviso de decisao falhou", error=type(exc).__name__)
    return item


def _avisar_push_de_decisao(
    item: dict[str, Any], push: Any = None,
) -> bool:
    """Push FCM na hora em que a faixa entra na janela (ordem de 17/11).

    `push` é injetável nos testes; sem serviço configurado (`current_push()`
    devolve None) nada é enviado. Nunca levanta — aviso é caminho, não
    portão do registro.
    """
    try:
        if push is None:
            from core.push import build_push_service, configure_push, current_push
            push = current_push()
            if push is None:
                # Processo sem launcher (o worker do link roda em
                # subprocesso próprio): monta o serviço aqui uma vez e
                # deixa configurado para as próximas faixas.
                raiz = Path(__file__).resolve().parents[1]
                push = build_push_service(raiz / "data")
                configure_push(push)
        if push is None:
            return False
        motivo = ("cantor bloqueado" if item.get("motivo") == "cantor"
                  else "música bloqueada")
        nome = f"{item.get('artista') or ''} — {item.get('titulo') or ''}"
        resumo = push.notify(
            f"Decisão de 24 h — {motivo}",
            f"{nome}: permita no Painel do app ou ela é apagada sozinha.",
            data={"origem": "radio-decisao",
                  "artista": str(item.get("artista") or ""),
                  "titulo": str(item.get("titulo") or "")},
        )
        return bool((resumo or {}).get("ok"))
    except Exception as exc:          # push degrada sozinho
        log.warn("push da decisao falhou", error=type(exc).__name__)
        return False


def _avisar_push_de_lembrete(
    item: dict[str, Any], horas: int, push: Any = None,
) -> bool:
    """Push de "faltam N horas" — mesmo desenho do aviso de entrada."""
    try:
        if push is None:
            from core.push import build_push_service, configure_push, current_push
            push = current_push()
            if push is None:
                raiz = Path(__file__).resolve().parents[1]
                push = build_push_service(raiz / "data")
                configure_push(push)
        if push is None:
            return False
        nome = f"{item.get('artista') or ''} — {item.get('titulo') or ''}"
        resumo = push.notify(
            f"Faltam {horas} h para decidir — rádio",
            f"{nome}: se você não permitir, ela é apagada em menos de {horas} h.",
            data={"origem": "radio-lembrete",
                  "artista": str(item.get("artista") or ""),
                  "titulo": str(item.get("titulo") or "")},
        )
        return bool((resumo or {}).get("ok"))
    except Exception as exc:          # push degrada sozinho
        log.warn("push do lembrete falhou", error=type(exc).__name__)
        return False


def aviso_de_decisao(item: Optional[dict[str, Any]]) -> str:
    """Texto do aviso ao dono (Telegram/painel) para uma faixa pendente."""
    if not item:
        return ""
    artista = str(item.get("artista") or "")
    titulo = str(item.get("titulo") or "")
    nome = f"{artista} — {titulo}".strip(" —") or "faixa"
    motivo = ("cantor bloqueado" if item.get("motivo") == "cantor"
              else "música bloqueada")
    quem = str(item.get("usuario") or "")
    origem = f"@{quem} pediu " if quem else "Entrou "
    return (f"⏳ Decisão necessária ({HORAS_DECISAO} h): {origem}\""
            f"{nome}\" ({motivo}). Permita em /admin → Rádio — acervo e"
            " cantores. Sem resposta, ela é apagada automaticamente.")


def pendentes(*, registro: Optional[Path] = None) -> list[dict[str, Any]]:
    """Itens aguardando decisão, com o prazo e os segundos restantes."""
    agora = datetime.now(timezone.utc)
    saida: list[dict[str, Any]] = []
    for item in _ler_registro(registro):
        if str(item.get("status") or "") != "aguardando":
            continue
        restante = None
        try:
            prazo = datetime.fromisoformat(str(item.get("decidir_ate") or ""))
            restante = max(0, int((prazo - agora).total_seconds()))
        except ValueError:
            prazo = None
        saida.append({**item,
                      "decidir_ate": (prazo.isoformat(timespec="seconds")
                                      if prazo else ""),
                      "segundos_restantes": restante})
    return saida


def decidir(
    artista: str,
    titulo: str,
    *,
    permitir: bool,
    registro: Optional[Path] = None,
    apagar: Optional[Callable[[str], bool]] = None,
    ressincronizar: Optional[Callable[[], bool]] = None,
    caminho_excecoes: Optional[Path] = None,
) -> dict[str, Any]:
    """Decisão do dono sobre uma faixa pendente (ordem de 17/11).

    ``permitir=True`` tira a faixa da fila de exclusão e grava o par em
    ``data/cantores_excecoes.txt`` — ela fica no acervo e pedidos futuros não
    a marcam de novo. ``permitir=False`` apaga na hora (disco + acervo.db +
    sync) sem esperar as 24 h.

    Devolve ``{"ok": bool, "motivo"?: str, "item": dict}``.
    """
    chave = (normalizar(artista), normalizar(titulo))
    itens = _ler_registro(registro)
    alvo: Optional[dict[str, Any]] = None
    for item in itens:
        if (normalizar(str(item.get("artista") or "")),
                normalizar(str(item.get("titulo") or ""))) == chave:
            alvo = item
            break
    if alvo is None:
        return {"ok": False, "motivo": "nao_encontrado"}
    if str(alvo.get("status") or "") != "aguardando":
        return {"ok": False, "motivo": "ja_decidida", "item": alvo}
    if permitir:
        alvo["status"] = "permitida"
        alvo["decidido_em"] = _agora()
        _gravar_registro(itens, registro)
        adicionar_excecao(str(alvo.get("artista") or ""),
                          str(alvo.get("titulo") or ""),
                          caminho=caminho_excecoes)
        log.info("faixa PERMITIDA pelo dono",
                 artista=alvo.get("artista"), titulo=alvo.get("titulo"))
        return {"ok": True, "permitida": True, "item": alvo}
    apagar_fn = apagar or _apagar_arquivo
    try:
        apagar_fn(str(alvo.get("caminho") or ""))
    except Exception as exc:              # arquivo travado/não existe
        log.warn("apagar faixa negada falhou", error=type(exc).__name__)
    alvo["status"] = "apagada"
    alvo["motivo_fim"] = "negada"     # decisão do dono, fora do resumo
    alvo["apagada_em"] = _agora()
    alvo["decidido_em"] = _agora()
    _gravar_registro(itens, registro)
    sincronizado = False
    try:
        sincronizado = bool((ressincronizar or _ressincronizar)())
    except Exception as exc:
        log.warn("sincronizacao apos negar falhou",
                 error=type(exc).__name__)
    log.info("faixa NEGADA pelo dono e apagada",
             artista=alvo.get("artista"), titulo=alvo.get("titulo"))
    return {"ok": True, "permitida": False, "item": alvo,
            "sync": sincronizado}


def historico_azuracast(limite: int = 50) -> list[dict[str, str]]:
    """Últimas faixas tocadas (artista/título) — fonte: API do AzuraCast."""
    from integrations import radio_pro as rp

    status, dados = rp._azuracast(
        f"/api/station/{rp.AZURA_STATION}/history?limit={int(limite)}")
    if status != 200 or not isinstance(dados, list):
        return []
    saida = []
    for item in dados:
        song = (item or {}).get("song") or {}
        saida.append({"artista": str(song.get("artist") or ""),
                      "titulo": str(song.get("title") or "")})
    return saida


def _ressincronizar() -> bool:
    """Refaz banco/.m3u/sync no venv do acervo (o mesmo do pipeline)."""
    if not MUSICA_PYTHON.exists():
        log.warn("venv do acervo ausente; sync nao rodou",
                 python=str(MUSICA_PYTHON))
        return False
    codigo = (
        "import musica;"
        "musica.indexar_acervo();"
        "musica.exportar_playlists_m3u();"
        "musica.publicar_azuracast()"
    )
    try:
        proc = subprocess.run([str(MUSICA_PYTHON), "-c", codigo],
                              cwd=str(BASE_MUSICAS), capture_output=True,
                              text=True, timeout=300)
    except (OSError, subprocess.TimeoutExpired) as exc:
        log.warn("sync do acervo falhou", error=type(exc).__name__)
        return False
    if proc.returncode != 0:
        log.warn("sync do acervo saiu com erro", codigo=proc.returncode)
        return False
    return True


def _apagar_arquivo(relativo: str) -> bool:
    if not relativo:
        return False
    alvo = (BASE_MUSICAS / relativo).resolve()
    try:
        alvo.relative_to(BASE_MUSICAS.resolve())
    except ValueError:            # nunca apaga fora do acervo
        log.warn("caminho fora do acervo ignorado", caminho=relativo)
        return False
    if not alvo.is_file():
        return False
    alvo.unlink()
    return True


def limpar_tocados(
    *,
    registro: Optional[Path] = None,
    apagar: Optional[Callable[[str], bool]] = None,
    ressincronizar: Optional[Callable[[], bool]] = None,
    agora: Optional[datetime] = None,
    push: Any = None,
) -> dict[str, Any]:
    """Apaga as faixas cuja JANELA DE DECISÃO venceu (ordem de 17/11).

    Tocar não apaga mais nada: faixa de cantor/música bloqueada toca uma vez,
    o dono é avisado e tem ``HORAS_DECISAO`` (24 h) para permitir. Sem
    decisão, ela sai aqui — este é o relógio do prazo. Registro antigo, sem
    ``decidir_ate``, usa o prazo legado ``HORAS_LIMITE``.

    Também manda o LEMBRETE de push quando faltam ``HORAS_LEMBRETE`` (2 h)
    para o prazo — uma vez por faixa (campo ``lembrete_em``).

    Devolve ``{"apagadas": n, "restantes": n, "sync": bool,
    "lembretes": n}``. Nunca levanta: o webhook da rádio não pode cair por
    causa da limpeza.
    """
    itens = _ler_registro(registro)
    if not itens:
        return {"apagadas": 0, "restantes": 0, "sync": False,
                "lembretes": 0}
    apagar = apagar or _apagar_arquivo
    agora = agora or datetime.now(timezone.utc)
    legado = agora - timedelta(hours=HORAS_LIMITE)
    apagadas = 0
    lembretes = 0
    restantes: list[dict[str, Any]] = []
    mudou = False
    for item in itens:
        if str(item.get("status") or "") != "aguardando":
            continue
        venceu = False
        restante: Optional[float] = None
        try:
            prazo = str(item.get("decidir_ate") or "")
            if prazo:
                fim = datetime.fromisoformat(prazo)
                venceu = fim < agora
                restante = (fim - agora).total_seconds()
            else:
                venceu = datetime.fromisoformat(
                    str(item.get("criado_em"))) < legado
        except ValueError:
            venceu = False
        if not venceu:
            # Lembrete de véspera: só dentro da última janela, uma vez.
            if (restante is not None and 0 < restante <= HORAS_LEMBRETE * 3600
                    and not item.get("lembrete_em")
                    and _avisar_push_de_lembrete(item, HORAS_LEMBRETE, push)):
                item["lembrete_em"] = _agora()
                lembretes += 1
                mudou = True
                log.info("lembrete da decisao enviado",
                         artista=item.get("artista"),
                         titulo=item.get("titulo"))
            restantes.append(item)
            continue
        try:
            apagar(str(item.get("caminho") or ""))
        except Exception as exc:          # arquivo travado/não existe
            log.warn("apagar faixa indesejada falhou",
                     error=type(exc).__name__)
        item["status"] = "apagada"
        item["motivo_fim"] = "prazo"      # resumo diário conta só estes
        item["apagada_em"] = agora.isoformat(timespec="seconds")
        item["tocou_em"] = item.get("tocou_em") or _agora()
        apagadas += 1
        mudou = True
        log.info("faixa indesejada apagada",
                 artista=item.get("artista"), titulo=item.get("titulo"))
    if mudou:
        _gravar_registro(itens, registro)
    sincronizado = False
    if apagadas:
        ressincronizar = ressincronizar or _ressincronizar
        try:
            sincronizado = bool(ressincronizar())
        except Exception as exc:
            log.warn("sincronizacao apos limpeza falhou",
                     error=type(exc).__name__)
    return {"apagadas": apagadas, "restantes": len(restantes),
            "sync": sincronizado, "lembretes": lembretes}


def excluir_musica_do_acervo(
    identificador: str,
    *,
    bloquear: bool = False,
    banco: Optional[Path] = None,
    caminho_bloqueadas: Optional[Path] = None,
    apagar: Optional[Callable[[str], bool]] = None,
    ressincronizar: Optional[Callable[[], bool]] = None,
) -> dict[str, Any]:
    """Exclui uma música do acervo (disco + acervo.db).

    NÃO bloqueia por padrão (ordem de 17/11: "músicas apagadas podem voltar a
    ser baixadas, posso apagar simplesmente por achar uma versão melhor");
    só grava em ``musicas_bloqueadas`` com ``bloquear=True`` explícito.
    """
    banco = Path(banco or (BASE_MUSICAS / "acervo.db"))
    if not banco.exists():
        return {"ok": False, "motivo": "banco_acervo_inexistente"}
    conn = sqlite3.connect(str(banco))
    try:
        cur = conn.cursor()
        linha = cur.execute(
            "SELECT caminho, artista, titulo FROM musicas WHERE caminho = ? OR caminho LIKE ?",
            (identificador, f"%{identificador}%"),
        ).fetchone()
        if not linha and " - " in identificador:
            art, tit = identificador.split(" - ", 1)
            linha = cur.execute(
                "SELECT caminho, artista, titulo FROM musicas WHERE artista LIKE ? AND titulo LIKE ?",
                (f"%{art.strip()}%", f"%{tit.strip()}%"),
            ).fetchone()
        if not linha:
            return {"ok": False, "motivo": "musica_nao_encontrada"}
        caminho_rel, artista, titulo = str(linha[0]), str(linha[1] or ""), str(linha[2] or "")
        cur.execute("DELETE FROM musicas WHERE caminho = ?", (caminho_rel,))
        conn.commit()
    finally:
        conn.close()

    apagar_fn = apagar or _apagar_arquivo
    try:
        apagar_fn(caminho_rel)
    except Exception as exc:
        log.warn("apagar arquivo da musica falhou", caminho=caminho_rel, error=type(exc).__name__)

    bloqueada_ok = False
    if bloquear and artista and titulo:
        bloqueada_ok = adicionar_musica_bloqueada(artista, titulo, caminho=caminho_bloqueadas)

    sync_fn = ressincronizar or _ressincronizar
    sync_ok = False
    try:
        sync_ok = bool(sync_fn())
    except Exception as exc:
        log.warn("sync apos exclusao falhou", error=type(exc).__name__)

    log.info("musica excluida do acervo", artista=artista, titulo=titulo, caminho=caminho_rel, bloqueada=bloquear)
    return {
        "ok": True,
        "caminho": caminho_rel,
        "artista": artista,
        "titulo": titulo,
        "bloqueada": bloquear,
        "sync": sync_ok,
    }


# ---------------------------------------------------------------------------
#  Curiosidade da faixa (ordem do dono, 29/11): reescrever ou apagar, e o
#  gerador (o MESMO do pipeline: `enriquecer_pendentes_em_lotes`) cria outra.
#  O texto mora em dois lugares e os dois são atualizados juntos: a tag TIT3 do
#  MP3 (que o pipeline/AzuraCast leem) e a coluna `curiosidade` do acervo.db
#  (que o `/radio-pro` e a locução leem). mutagen não existe no venv do
#  od-core — por isso a tag é escrita no venv do acervo, como o sync já faz.
# ---------------------------------------------------------------------------

CURIOSIDADE_MAX = 400

_ESCREVER_TIT3 = r"""
import os
from mutagen.id3 import ID3, TIT3

caminho = os.environ["OD_TIT3_PATH"]
texto = os.environ.get("OD_TIT3_TEXTO", "")
try:
    tags = ID3(caminho)
except Exception:
    tags = ID3()
if texto:
    tags.setall("TIT3", [TIT3(encoding=3, text=[texto])])
else:
    tags.delall("TIT3")
tags.save(caminho)
"""

_GERAR_CURIOSIDADE = r"""
import json, os
from pathlib import Path
from mutagen.id3 import ID3
import musica

chave = os.environ.get("GEMINI_API_KEY", "").strip() or (musica.API_KEY or "")
if chave:
    musica.API_KEY = chave
arq = Path(os.environ["OD_GERAR_PATH"])
tags = ID3(arq)
linha = (f"{arq} | {str(tags.get('TPE1', ['N/A'])[0])} | "
         f"{str(tags.get('TIT2', ['N/A'])[0])} | "
         f"{str(tags.get('TDRC', ['0000'])[0])}")
if chave:
    musica.enriquecer_pendentes_em_lotes([linha])
    modo = "gemini"
else:
    musica.enriquecer_fallback(arq)
    modo = "fallback"
texto = str(ID3(arq).get("TIT3", [""])[0]).strip()
print("RESULTADO:" + json.dumps({"modo": modo, "curiosidade": texto},
                               ensure_ascii=False))
"""


def _alvo_no_acervo(relativo: str) -> Optional[Path]:
    """Caminho absoluto da faixa, só se existir DENTRO do acervo."""
    relativo = (relativo or "").strip()
    if not relativo:
        return None
    alvo = (BASE_MUSICAS / relativo).resolve()
    try:
        alvo.relative_to(BASE_MUSICAS.resolve())
    except ValueError:
        return None
    return alvo if alvo.is_file() else None


def _faixa_do_acervo(
    identificador: str, banco: Path
) -> Optional[tuple[str, str, str, str]]:
    """(caminho, artista, título, curiosidade) do acervo.db, como no excluir."""
    conn = sqlite3.connect(str(banco))
    try:
        cur = conn.cursor()
        sql = ("SELECT caminho, artista, titulo, curiosidade FROM musicas"
               " WHERE caminho = ? OR caminho LIKE ?")
        linha = cur.execute(sql, (identificador, f"%{identificador}%")).fetchone()
        if not linha and " - " in identificador:
            art, tit = identificador.split(" - ", 1)
            linha = cur.execute(
                "SELECT caminho, artista, titulo, curiosidade FROM musicas"
                " WHERE artista LIKE ? AND titulo LIKE ?",
                (f"%{art.strip()}%", f"%{tit.strip()}%"),
            ).fetchone()
    finally:
        conn.close()
    if not linha:
        return None
    return (str(linha[0]), str(linha[1] or ""), str(linha[2] or ""),
            str(linha[3] or ""))


def _escrever_tit3(alvo: Path, texto: str, *, timeout: int = 60) -> bool:
    """Grava (ou remove, com texto vazio) o TIT3 no venv do acervo."""
    if not MUSICA_PYTHON.exists():
        log.warn("venv do acervo ausente; TIT3 nao gravado",
                 python=str(MUSICA_PYTHON))
        return False
    ambiente = dict(os.environ)
    ambiente["OD_TIT3_PATH"] = str(alvo)
    ambiente["OD_TIT3_TEXTO"] = texto
    try:
        proc = subprocess.run([str(MUSICA_PYTHON), "-c", _ESCREVER_TIT3],
                              cwd=str(BASE_MUSICAS), capture_output=True,
                              text=True, timeout=timeout, env=ambiente)
    except (OSError, subprocess.TimeoutExpired) as exc:
        log.warn("gravar TIT3 falhou", error=type(exc).__name__)
        return False
    if proc.returncode != 0:
        log.warn("gravar TIT3 saiu com erro", codigo=proc.returncode,
                 stderr=(proc.stderr or "")[-200:])
        return False
    return True


def _gerar_curiosidade(alvo: Path, *, timeout: int = 180
                       ) -> Optional[dict[str, str]]:
    """Pede uma curiosidade nova ao gerador do pipeline (Gemini ou fallback)."""
    if not MUSICA_PYTHON.exists():
        return None
    ambiente = dict(os.environ)
    ambiente["OD_GERAR_PATH"] = str(alvo)
    try:
        proc = subprocess.run([str(MUSICA_PYTHON), "-c", _GERAR_CURIOSIDADE],
                              cwd=str(BASE_MUSICAS), capture_output=True,
                              text=True, timeout=timeout, env=ambiente)
    except (OSError, subprocess.TimeoutExpired) as exc:
        log.warn("gerar curiosidade falhou", error=type(exc).__name__)
        return None
    for linha in (proc.stdout or "").splitlines():
        if not linha.startswith("RESULTADO:"):
            continue
        try:
            dados = json.loads(linha[len("RESULTADO:"):])
        except ValueError:
            return None
        if isinstance(dados, dict):
            return {"curiosidade": str(dados.get("curiosidade") or "").strip(),
                    "modo": str(dados.get("modo") or "")}
    log.warn("gerar curiosidade sem RESULTADO", codigo=proc.returncode,
             stderr=(proc.stderr or "")[-200:])
    return None


def _gravar_curiosidade(banco: Path, caminho_rel: str, texto: str) -> bool:
    conn = sqlite3.connect(str(banco))
    try:
        cur = conn.cursor()
        cur.execute(
            "UPDATE musicas SET curiosidade = ?, atualizado_em = ?"
            " WHERE caminho = ?",
            (texto, datetime.now().strftime("%Y-%m-%dT%H:%M:%S"), caminho_rel))
        if cur.rowcount <= 0:
            return False
        conn.commit()
        return True
    finally:
        conn.close()


def definir_curiosidade(identificador: str, texto: str, *,
                        banco: Optional[Path] = None) -> dict[str, Any]:
    """Reescreve a curiosidade de UMA faixa (TIT3 + acervo.db).

    Ordem do dono (29/11): "poder apagar ou reescrever a curiosidade".
    Texto vazio é recusado aqui de propósito — apagar é `apagar_curiosidade`,
    que ainda pergunta ao gerador uma nova (senão a faixa ficaria sem nada,
    que é exatamente a dívida que o pipeline tenta cobrir).
    """
    banco = Path(banco or (BASE_MUSICAS / "acervo.db"))
    if not banco.exists():
        return {"ok": False, "motivo": "banco_acervo_inexistente"}
    texto = " ".join(str(texto or "").split())
    if not texto:
        return {"ok": False, "motivo": "curiosidade_vazia"}
    if len(texto) > CURIOSIDADE_MAX:
        return {"ok": False, "motivo": "curiosidade_longa",
                "limite": CURIOSIDADE_MAX}
    linha = _faixa_do_acervo(identificador, banco)
    if linha is None:
        return {"ok": False, "motivo": "musica_nao_encontrada"}
    caminho_rel, artista, titulo, _atual = linha
    alvo = _alvo_no_acervo(caminho_rel)
    if alvo is None:
        return {"ok": False, "motivo": "arquivo_ausente"}
    if not _escrever_tit3(alvo, texto):
        return {"ok": False, "motivo": "falha_tag"}
    if not _gravar_curiosidade(banco, caminho_rel, texto):
        return {"ok": False, "motivo": "falha_banco"}
    log.info("curiosidade reescrita pelo dono", artista=artista,
             titulo=titulo, caminho=caminho_rel)
    return {"ok": True, "caminho": caminho_rel, "artista": artista,
            "titulo": titulo, "curiosidade": texto}


def apagar_curiosidade(identificador: str, *, gerar: bool = True,
                       banco: Optional[Path] = None) -> dict[str, Any]:
    """Apaga a curiosidade de UMA faixa e (padrão) pede outra ao gerador.

    A ordem do dono é explícita: "se apagar, o sistema gera outra". A remoção
    vale mesmo que a geração falhe (tag e banco ficam vazios, honestos); nesse
    caso o retorno diz `geracao_falhou=True` em vez de esconder.
    """
    banco = Path(banco or (BASE_MUSICAS / "acervo.db"))
    if not banco.exists():
        return {"ok": False, "motivo": "banco_acervo_inexistente"}
    linha = _faixa_do_acervo(identificador, banco)
    if linha is None:
        return {"ok": False, "motivo": "musica_nao_encontrada"}
    caminho_rel, artista, titulo, _atual = linha
    alvo = _alvo_no_acervo(caminho_rel)
    if alvo is None:
        return {"ok": False, "motivo": "arquivo_ausente"}
    if not _escrever_tit3(alvo, ""):
        return {"ok": False, "motivo": "falha_tag"}
    _gravar_curiosidade(banco, caminho_rel, "")

    novo, modo, falhou = "", "", False
    if gerar:
        gerado = _gerar_curiosidade(alvo)
        if gerado is None:
            falhou = True
        else:
            novo = gerado["curiosidade"]
            modo = gerado["modo"]
            _gravar_curiosidade(banco, caminho_rel, novo)
    # O fallback do pipeline escreve "curiosidade pendente": é dívida, não
    # conteúdo (a própria leitura do /radio-pro descarta). Então isso NÃO conta
    # como "gerou outra" — dizer o contrário seria esconder a falha do Gemini.
    placeholder = "pendente" in novo.lower()
    gerou = bool(novo) and not placeholder
    log.info("curiosidade apagada pelo dono", artista=artista, titulo=titulo,
             caminho=caminho_rel, gerou=gerou, modo=modo or "-")
    return {"ok": True, "caminho": caminho_rel, "artista": artista,
            "titulo": titulo, "curiosidade": novo, "gerou": gerou,
            "placeholder": placeholder, "modo": modo,
            "geracao_falhou": falhou}


def resumo_diario(
    *,
    registro: Optional[Path] = None,
    agora: Optional[datetime] = None,
    horas: int = 24,
) -> dict[str, Any]:
    """Faixas que a JANELA apagou sozinha nas últimas ``horas`` (padrão 24).

    Só entram ``status="apagada"`` com ``motivo_fim="prazo"`` — faixa que o
    dono negou (``motivo_fim="negada"``) é decisão dele, não esquecimento, e
    fica fora do resumo. Devolve ``{"total", "faixas", "texto"}``; o texto já
    vem pronto para Telegram/painel (string vazia quando nada foi apagado).
    """
    agora = agora or datetime.now(timezone.utc)
    limite = agora - timedelta(hours=horas)
    faixas: list[dict[str, str]] = []
    for item in _ler_registro(registro):
        if str(item.get("status") or "") != "apagada":
            continue
        if str(item.get("motivo_fim") or "") != "prazo":
            continue
        try:
            quando = datetime.fromisoformat(str(item.get("apagada_em") or ""))
        except ValueError:
            continue
        if quando < limite:
            continue
        faixas.append({
            "artista": str(item.get("artista") or ""),
            "titulo": str(item.get("titulo") or ""),
            "motivo": str(item.get("motivo") or "cantor"),
            "apagada_em": quando.isoformat(timespec="seconds"),
        })
    if not faixas:
        return {"total": 0, "faixas": [], "texto": ""}
    linhas = [
        f"• {f['artista']} — {f['titulo']}" if f["artista"] else f"• {f['titulo']}"
        for f in faixas
    ]
    plural = "faixa apagada" if len(faixas) == 1 else "faixas apagadas"
    texto = (
        f"🗑️ Resumo da janela de 24 h: {len(faixas)} {plural} "
        "sem decisão sua.\n" + "\n".join(linhas)
    )
    return {"total": len(faixas), "faixas": faixas, "texto": texto}


def _ler_estado_resumo(caminho: Optional[Path] = None) -> dict[str, Any]:
    arquivo = Path(caminho or RESUMO_ESTADO)
    try:
        dados = json.loads(arquivo.read_text(encoding="utf-8") or "{}")
    except (OSError, ValueError):
        return {}
    return dados if isinstance(dados, dict) else {}


def _gravar_estado_resumo(dados: dict[str, Any],
                          caminho: Optional[Path] = None) -> None:
    arquivo = Path(caminho or RESUMO_ESTADO)
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    temporario = arquivo.with_suffix(".tmp")
    temporario.write_text(json.dumps(dados, ensure_ascii=False, indent=1),
                          encoding="utf-8")
    temporario.replace(arquivo)


def enviar_resumo_se_devido(
    *,
    registro: Optional[Path] = None,
    estado: Optional[Path] = None,
    agora: Optional[datetime] = None,
    hora: Optional[int] = None,
    enviar: Optional[Callable[[str], Any]] = None,
) -> bool:
    """Manda o resumo diário UMA vez por dia, depois da ``HORA_RESUMO``.

    Sem faixa apagada pela janela, o dia é marcado em silêncio (não manda
    "nada aconteceu"). Se o envio falhar, NÃO marca: a próxima passada do
    timer tenta de novo. Nunca levanta.
    """
    try:
        agora = agora or datetime.now(timezone.utc)
        hora = HORA_RESUMO if hora is None else hora
        local = agora.astimezone()
        if local.hour < hora:
            return False
        hoje = local.date().isoformat()
        chave = str(Path(registro or REGISTRO))
        dados = _ler_estado_resumo(estado)
        if dados.get("ultimo_dia") == hoje and dados.get("registro") == chave:
            return False
        resumo = resumo_diario(registro=registro, agora=agora)
        if resumo["total"]:
            if enviar is not None:
                enviar(resumo["texto"])
            else:
                from integrations.radio_link import notificar_dono
                if not notificar_dono(resumo["texto"]):
                    return False
        _gravar_estado_resumo({"ultimo_dia": hoje, "registro": chave,
                               "total": resumo["total"],
                               "enviado_em": _agora()}, estado)
        log.info("resumo diario da janela", dia=hoje,
                 apagadas=resumo["total"])
        return bool(resumo["total"])
    except Exception as exc:          # resumo é aviso, não portão
        log.warn("resumo diario da janela falhou", error=type(exc).__name__)
        return False


def linhas_do_arquivo(*, caminho: Optional[Path] = None) -> str:
    """Conteúdo cru da lista (para a API mostrar o arquivo como ele é)."""
    arquivo = _arquivo(caminho)
    if not arquivo.exists():
        return CABECALHO
    return arquivo.read_text(encoding="utf-8")


__all__ = [
    "LISTA", "LISTA_EXCECOES", "LISTA_BLOQUEADAS", "REGISTRO", "HORAS_LIMITE",
    "HORAS_DECISAO", "HORAS_LEMBRETE", "HORA_RESUMO", "RESUMO_ESTADO",
    "resumo_diario", "enviar_resumo_se_devido",
    "decidir", "aviso_de_decisao",
    "normalizar", "listar", "adicionar", "remover", "indesejado",
    "eh_excecao", "listar_excecoes", "adicionar_excecao", "remover_excecao", "linhas_excecoes",
    "musica_bloqueada", "listar_musicas_bloqueadas", "adicionar_musica_bloqueada",
    "remover_musica_bloqueada", "linhas_bloqueadas",
    "excluir_musica_do_acervo", "registrar_para_apagar", "pendentes",
    "historico_azuracast", "limpar_tocados", "linhas_do_arquivo",
]

