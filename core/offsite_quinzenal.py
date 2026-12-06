"""Backup quinzenal para o canal do Telegram — 1 completa + 3 complementares.

Ordem do dono (04/12/2026, refino do "backup completo a cada duas
semanas"): "o que vai para o telegram pode ser um completo e 3
complementares apenas com aquilo que for diferente, assim cobrimos dois
meses se sobrecarregar o sistema".

Desenho — um envio a cada 14 dias, ciclo de 8 semanas:

  * **completa** — tar.gz do snapshot mais novo inteiro. Medido 04/12:
    15,91 GB brutos → 10,77 GB no `gzip -1` → **215 partes de 48 MB**
    (o número é MOSTRADO AO DONO antes do primeiro envio, ordem dele);
  * **complementar** — só o que mudou desde o envio anterior, diff por
    inode/tamanho/mtime entre o snapshot atual e o do envio anterior:
    o `rsync --link-dest` do snapshot diário mantém o INODE do arquivo
    inalterado, então `mesmo inode ⇒ não mudou` (symlink compara pelo
    ALVO — o mtime dele não é confiável neste FS). Medido 04→05/12:
    27.398 entradas varridas em < 1 s, 565 mudados (135 MB) e 416
    deletados — escala de ~2,9 GB / 2 semanas ≈ 60 partes. Os
    deletados saem em `deletados.txt` no tar;
  * **ciclo** — completa (ciclo 1) → complementares 2, 3, 4 → completa
    de novo… = **1 completa + 3 complementares a cada 8 semanas**.

Por que a base é o snapshot do envio ANTERIOR (e não um índice): ele
tem 14 dias e a retenção guarda 8 semanas de snapshots — a base da
corrente sempre existe, e não há estado serializado para corromper.
Se a base não existir mais (ou o estado sumir), o serviço cai para
COMPLETA, que sempre refaz a corrente inteira. Auto-sanável.

Restauração: todos os tars da corrente usam a MESMA raiz fixa
`od_snapshot/` — extrair a completa e depois os complementares por
ordem sobrepõe os caminhos e monta o estado final. `deletados.txt` de
cada complementar tem que ser aplicado LOGO APÓS extraí-lo (aplicar no
fim apagaria arquivo recriado no meio da corrente); o
`info_quinzenal.json` de cada tar diz isso na prática.

Envio: `fatiar`/`_multipart` do `core/offsite.py` (canal privado
`OD_OFFSITE_CHAT`, partes ≤ 48 MB — as capturas já provaram esse
tamanho em produção) + retry de flood (429 com `retry_after`, 5xx e
queda de rede) e PROGRESSO por parte no estado: 215 partes atravessam
restart e retomam de onde pararam. Depois do envio o tar é apagado
(cópia redundante não fica) e o resumo ✅ vai para o Telegram do dono
(regra 15); falha grita no celular (push, cooldown 6 h) e o retry é no
próximo tick.

Estado: `data/offsite_quinzenal_state.json`. Desligue com
`OD_QUINZENAL=0`; sem canal/token o serviço não constrói (mesma
política do off-site). Check não-crítico `quinzenal` no `/health`.
Agendamento: loop próprio do launcher (mesmo desenho do off-site),
janela por `proxima_janela(cadencia_dias=14)` — catch-up de boot tarde
roda no primeiro tick, sem alarme falso.
"""
from __future__ import annotations

import gzip
import json
import math
import os
import tarfile
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Any, Callable, Iterator, Optional

from core.backup import AGUARDAR, RODAR, proxima_janela, timestamp_do_nome
from core.hd_backup import (
    ALVOS_PADRAO,
    HORA_RE,
    PASTA_PADRAO,
    PREFIXO_PADRAO,
    parse_alvos,
)
from core.logger import get_logger
from core.offsite import (
    COOLDOWN_PUSH_S,
    TAMANHO_PADRAO_FATIA,
    TELEGRAM_API,
    _multipart,
    fatiar,
    sha256_de,
)
from core.telegram import montar_telegram

log = get_logger("omega.core.offsite_quinzenal")

COMPLETA = "completa"
COMPLEMENTAR = "complementar"
# Raiz FIXA de todos os tars da corrente: a completa cria `od_snapshot/…`
# e cada complementar sobrepõe os MESMOS caminhos — extrair em ordem monta
# o estado final sem depender de nome de snapshot gravado no estado (o que
# cada tar carrega no próprio `info_quinzenal.json`).
RAIZ_TAR = "od_snapshot"
# gzip -1: medido 04/12 — 15,91 GB brutos → 10,77 GB (215 partes). O
# default do GzipFile é 9, que demoraria ~3× mais sem ganho que valha a
# pena para um envio ao canal.
COMPRESSAO = 1
TMP_IDADE_MAX_S = 6 * 3600.0      # `.tmp_` de build interrompido (regra da casa)
TENTATIVAS_ENVIO = 4              # flood (429) / 5xx / queda de rede


# --- Decisão (pura) --------------------------------------------------------


@dataclass(frozen=True)
class DecisaoQuinzenal:
    """Rodar agora (com qual tipo?) ou aguardar."""

    acao: str
    tipo: str            # "completa" | "complementar" | ""
    motivo: str


def avaliar_quinzenal(
    estado: dict[str, Any],
    *,
    agora_wall: float,
    cadencia_dias: int = 14,
    ciclo_max: int = 4,
    hora: str = "05:00",
) -> DecisaoQuinzenal:
    """É hora do próximo envio quinzenal? Sem I/O.

    Sem envio anterior: janela de HOJE na `hora` (bootstrap = completa).
    Com envio anterior: `cadencia_dias` depois dele (catch-up igual ao
    backup tar — servidor desligado na janela roda no primeiro tick
    depois de ligar). O TIPO sai do ciclo: `ciclo` conta o que já foi
    enviado DESDE a última completa (0 = bootstrap); `ciclo_max` envios
    por ciclo ⇒ uma completa a cada `ciclo_max` quinzenais.
    """
    ultimo = float((estado.get("ultimo") or {}).get("enviado_em") or 0.0)
    agendado = proxima_janela(
        ultimo or None, cadencia_dias=max(1, int(cadencia_dias)),
        hora=hora, agora_wall=agora_wall,
    )
    if agora_wall < agendado:
        return DecisaoQuinzenal(
            AGUARDAR, "", "ja_feito" if ultimo else "antes_da_hora"
        )
    ciclo = int(estado.get("ciclo") or 0)
    tipo = COMPLETA if ciclo <= 0 or ciclo >= int(ciclo_max) else COMPLEMENTAR
    return DecisaoQuinzenal(RODAR, tipo, "agendado")


# --- Varredura do snapshot (memória do que mudou) --------------------------


def varrer_arvore(raiz: Path) -> dict[str, list[Any]]:
    """`caminho relativo → [inode, tamanho, mtime_ns]` de TODA a árvore.

    Só arquivos reais entram com inode (dir não tem conteúdo a
    comparar); symlink leva o PRÓPRIO ALVO como valor: o inode dele
    mente "mudou" a cada rodada (o rsync recria o link), o mtime NÃO é
    confiável (medido em 04/12: links criados em instantes diferentes
    guardaram o MESMO mtime neste FS) e o alvo é o conteúdo exato do
    link — comprimento igual com destino trocado fica visível.
    Varredura manual (scandir): symlink para diretório NUNCA é
    percorrido — os dois lados da comparação têm que enxergar a mesma
    árvore, e o tar guarda o link, não o alvo.
    """
    arquivos: dict[str, list[Any]] = {}

    def varrer(pasta: Path, prefixo: str) -> None:
        try:
            entradas = os.scandir(pasta)
        except OSError:
            return
        with entradas:
            for entrada in entradas:
                rel = f"{prefixo}{entrada.name}"
                try:
                    if entrada.is_symlink():
                        # `DirEntry.readlink()` é Windows-only (medido
                        # em 04/12: ausente no posix.DirEntry do 3.12).
                        arquivos[rel] = ["link", os.readlink(entrada.path)]
                    elif entrada.is_file(follow_symlinks=False):
                        st = entrada.stat(follow_symlinks=False)
                        arquivos[rel] = [
                            st.st_ino, st.st_size, st.st_mtime_ns,
                        ]
                    elif entrada.is_dir(follow_symlinks=False):
                        varrer(Path(entrada.path), rel + "/")
                except OSError:  # sumiu no meio da varredura (log girando)
                    continue

    varrer(raiz, "")
    return arquivos


def diferenca(
    atual: dict[str, list[Any]], base: dict[str, list[Any]]
) -> tuple[list[str], list[str]]:
    """(mudados_ou_novos, deletados) — compara duas varreduras, sem I/O."""
    mudados = sorted(
        rel for rel, meta in atual.items() if base.get(rel) != meta
    )
    deletados = sorted(rel for rel in base if rel not in atual)
    return mudados, deletados


# --- Montagem dos tars -----------------------------------------------------


@contextmanager
def _abrir_tar(destino: Path) -> Iterator[tarfile.TarFile]:
    """tar.gz determinístico (gzip mtime 0, filename '', nível 1).

    Mesmo didatismo do `_empacotar` do backup tar: o FNAME do cabeçalho
    gzip carregaria o nome — que carrega a hora — e quebraria o sha
    estável do artefato.
    """
    with destino.open("wb") as bruto:
        with gzip.GzipFile(fileobj=bruto, mode="wb", mtime=0,
                           filename="", compresslevel=COMPRESSAO) as gz:
            with tarfile.open(fileobj=gz, mode="w",
                              format=tarfile.GNU_FORMAT) as tar:
                yield tar


def _info_quinzenal(
    tipo: str, snapshot: Path, *, versao: str = "", base: str = "",
    mudados: int = 0, deletados: int = 0,
) -> bytes:
    """`info_quinzenal.json` (topo do tar) — o que é e como restaurar."""
    restauracao = (
        "1) extraia a completa (nasce od_snapshot/); 2) extraia os "
        "complementares POR ORDEM e, logo após CADA um, aplique o "
        "deletados.txt dele (1 caminho por linha, relativo a "
        "od_snapshot/) — aplicar todos no fim apagaria arquivo recriado "
        "no meio da corrente"
        if tipo == COMPLEMENTAR else
        "extraia (nasce od_snapshot/); em seguida extraia os "
        "complementares por ordem, aplicando o deletados.txt de cada "
        "um logo após extraí-lo"
    )
    dados: dict[str, Any] = {
        "tipo": tipo,
        "snapshot": snapshot.name,
        "gerado_em": datetime.now().isoformat(timespec="seconds"),
        "od_version": versao,
        "raiz": RAIZ_TAR,
        "restauracao": restauracao,
    }
    if tipo == COMPLEMENTAR:
        dados.update({
            "base": base,
            "arquivos_mudados": mudados,
            "deletados": deletados,
        })
    return json.dumps(dados, ensure_ascii=False, indent=2,
                      sort_keys=True).encode("utf-8")


def _nao_dono(tarinfo: tarfile.TarInfo) -> tarfile.TarInfo:
    """Raiz/anônimo em todo membro — igual ao `_empacotar` do backup tar."""
    tarinfo.uid = 0
    tarinfo.gid = 0
    tarinfo.uname = ""
    tarinfo.gname = ""
    return tarinfo


def montar_completa(snapshot: Path, destino: Path, *,
                    versao: str = "") -> int:
    """tar.gz do snapshot inteiro — 15,91 GB brutos → ~10,77 GB (gzip -1)."""
    with _abrir_tar(destino) as tar:
        tar.add(snapshot, arcname=RAIZ_TAR, filter=_nao_dono)
        _add_bytes(tar, "info_quinzenal.json",
                   _info_quinzenal(COMPLETA, snapshot, versao=versao))
    return destino.stat().st_size


def montar_complementar(
    snapshot: Path, destino: Path, *,
    mudados: list[str], deletados: list[str], base: str,
    versao: str = "",
) -> int:
    """Só o que mudou desde a base + `deletados.txt` + `info_quinzenal.json`.

    Arcnames levam a RAIZ FIXA — extrair por cima da completa mescla as
    árvores. `deletados.txt` e `info` ficam no topo do tar (fora da
    árvore do snapshot). Erro de I/O AQUI propaga: o tar incompleto é
    descartado no `.tmp_` e o próximo tick refaz — nunca se envia pela
    metade algo que não dá para restaurar.
    """
    with _abrir_tar(destino) as tar:
        for rel in mudados:
            caminho = snapshot / rel
            info = tar.gettarinfo(str(caminho), arcname=f"{RAIZ_TAR}/{rel}")
            _nao_dono(info)
            if info.isreg():
                with caminho.open("rb") as origem:
                    tar.addfile(info, origem)
            else:
                # symlink/hardlink: só o cabeçalho (o link já está
                # embutido; abrir seguiria o alvo — e ele pode estar
                # fora da árvore ou quebrado).
                tar.addfile(info)
        linhas = "\n".join(deletados) + ("\n" if deletados else "")
        texto = (
            "# caminhos removidos entre a base e este complementar\n"
            "# (relativos a od_snapshot/; um por linha; aplique LOGO "
            "APÓS extrair este tar)\n" + linhas
        )
        _add_bytes(tar, "deletados.txt", texto.encode("utf-8"))
        _add_bytes(
            tar, "info_quinzenal.json",
            _info_quinzenal(
                COMPLEMENTAR, snapshot, versao=versao, base=base,
                mudados=len(mudados), deletados=len(deletados),
            ),
        )
    return destino.stat().st_size


def _add_bytes(tar: tarfile.TarFile, nome: str, dados: bytes) -> None:
    """Arquivo sintético no tar (mesmo didatismo do backup tar da casa)."""
    info = tarfile.TarInfo(nome)
    info.size = len(dados)
    info.mtime = 0
    info.uid = 0
    info.gid = 0
    info.uname = ""
    info.gname = ""
    info.mode = 0o600
    tar.addfile(info, BytesIO(dados))


# --- Envio (retry de flood + progresso por parte) --------------------------


def _retry_after(exc: urllib.error.HTTPError) -> Optional[float]:
    """`retry_after` do corpo 429 do Telegram (ou None se ilegível)."""
    try:
        corpo = json.loads(exc.read().decode("utf-8"))
        valor = float(corpo.get("parameters", {}).get("retry_after") or 0)
        return valor if valor > 0 else None
    except (OSError, ValueError, AttributeError, TypeError):
        return None


def enviar_parte(
    token: str, chat_id: str, nome: str, dados: bytes, legenda: str,
    *, tentativas: int = TENTATIVAS_ENVIO, timeout: float = 300.0,
    dormir: Callable[[float], None] = time.sleep,
) -> None:
    """Uma parte no canal, com retry: flood (429), 5xx e queda de rede.

    215 partes encadeadas batem no rate limit do Bot API (20 msg/min em
    canal) — o `retry_after` do 429 manda esperar e a gente espera; sem
    isso o upload inteiro morreria no meio. Recusa do Telegram (`ok:
    false`, ex.: arquivo acima do limite) NÃO é retry: é erro e grita.
    """
    boundary = "odquinzenal1boundary"
    for tentativa in range(max(1, tentativas)):
        corpo = _multipart(
            {"chat_id": chat_id, "caption": legenda}, nome, dados, boundary,
        )
        requisicao = urllib.request.Request(
            TELEGRAM_API.format(token=token), data=corpo,
            headers={"Content-Type":
                     f"multipart/form-data; boundary={boundary}"},
        )
        try:
            with urllib.request.urlopen(requisicao, timeout=timeout) as resp:
                carga = json.loads(resp.read().decode("utf-8"))
            if not carga.get("ok"):
                raise OSError(f"Telegram recusou: {carga.get('description')}")
            return
        except urllib.error.HTTPError as exc:
            ultima = tentativa >= tentativas - 1
            if exc.code == 429 and not ultima:
                espera = _retry_after(exc) or 30.0
            elif exc.code >= 500 and not ultima:
                espera = 5.0 * (tentativa + 1)
            else:
                raise
            log.warn("Envio quinzenal esperou (Telegram)", parte=nome,
                     codigo=exc.code, segundos=espera)
            dormir(espera)
        except urllib.error.URLError as exc:
            if tentativa >= tentativas - 1:
                raise
            espera = 5.0 * (tentativa + 1)
            log.warn("Envio quinzenal re-tentou (rede)", parte=nome,
                     error=str(exc)[:120], segundos=espera)
            dormir(espera)


# --- Configuração e serviço ------------------------------------------------


@dataclass
class QuinzenalConfig:
    """O navio quinzenal (vinda do .env via build_service)."""

    token: str
    chat_id: str
    snapshots: Path              # raiz dos snapshot-dir (od_snapshots)
    staging: Path                # onde os tars são montados (e apagados)
    estado_path: Path
    hora: str = "05:00"          # depois do snapshot (03:40) e do verificador
    cadencia_dias: int = 14
    ciclo_max: int = 4           # 1 completa + 3 complementares = 8 semanas
    fatia_max: int = TAMANHO_PADRAO_FATIA
    intervalo_s: float = 30 * 60.0
    versao: str = ""
    nome: str = "quinzenal"
    rotulo: str = "Backup quinzenal"


class QuinzenalService:
    """Monta e envia a backup quinzenal (tick idempotente, retomável)."""

    def __init__(
        self,
        cfg: QuinzenalConfig,
        *,
        push: Any = None,
        aviso: Optional[Callable[[str], bool]] = None,
        clock: Callable[[], float] = time.time,
        dormir: Callable[[float], None] = time.sleep,
    ) -> None:
        self.cfg = cfg
        self._push = push
        self._aviso = aviso
        self._clock = clock
        self._dormir = dormir
        self._ultimo_push_falha = 0.0

    # -- estado -------------------------------------------------------------

    def _carregar_estado(self) -> dict[str, Any]:
        try:
            dados = json.loads(self.cfg.estado_path.read_text("utf-8"))
        except (OSError, ValueError):
            return {}
        return dados if isinstance(dados, dict) else {}

    def _gravar_estado(self, estado: dict[str, Any]) -> None:
        """Grava atômico (tmp → os.replace): crash não corrompe o estado."""
        try:
            self.cfg.estado_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.cfg.estado_path.with_suffix(".json.tmp")
            tmp.write_text(
                json.dumps(estado, ensure_ascii=False, indent=1), "utf-8"
            )
            os.replace(tmp, self.cfg.estado_path)
        except OSError as exc:  # pragma: no cover — permissão
            log.warn("Estado quinzenal não gravado", error=str(exc)[:160])

    # -- decisão e descoberta ----------------------------------------------

    def _snapshot_mais_novo(self) -> Optional[Path]:
        """Snapshot-dir mais recente (nome no padrão; `.tmp_` nunca casa)."""
        raiz = self.cfg.snapshots
        if not raiz.is_dir():
            return None
        try:
            filhos = list(raiz.iterdir())
        except OSError:
            return None
        melhor: Optional[tuple[float, Path]] = None
        for filho in filhos:
            if not filho.is_dir():
                continue
            quando = timestamp_do_nome(filho.name, PREFIXO_PADRAO, "")
            if quando is None:
                continue
            if melhor is None or quando > melhor[0]:
                melhor = (quando, filho)
        return melhor[1] if melhor else None

    def _base_dir(self, estado: dict[str, Any]) -> Optional[Path]:
        """Snapshot do envio anterior (base da corrente) — None se sumiu.

        `nome` vem do NOSSO estado, mas mesmo assim não aceita separador
        nem ponto: um estado malformado nunca aponta a varredura para
        fora da raiz dos snapshots.
        """
        nome = str((estado.get("base") or {}).get("snapshot") or "")
        if not nome or "/" in nome or "\\" in nome or nome.startswith("."):
            return None
        caminho = self.cfg.snapshots / nome
        return caminho if caminho.is_dir() else None

    # -- montagem -----------------------------------------------------------

    def _montar(
        self, snapshot: Path, tipo: str, estado: dict[str, Any]
    ) -> Path:
        """Publica o tar (`.tmp_` → final) e grava o progresso. Levanta em falha.

        Base ausente ⇒ completa (sempre refaz a corrente inteira). O
        `.tmp_` só vira artefato depois de fechado: um build
        interrompido nunca fica no canal de envio, e o próximo tick
        refaz do zero.
        """
        self.cfg.staging.mkdir(parents=True, exist_ok=True)
        self._limpar_tmp()
        selo = datetime.fromtimestamp(self._clock()).strftime("%Y-%m-%d_%H%M")
        nome = f"od-{tipo}-{selo}.tar.gz"
        destino = self.cfg.staging / nome
        tmp = self.cfg.staging / f".tmp_{nome}"

        base_dir = self._base_dir(estado)
        if tipo == COMPLEMENTAR and base_dir is None:
            log.warn("Quinzenal sem base — completa no lugar de "
                     "complementar", snapshot=snapshot.name)
            tipo = COMPLETA

        try:
            if tipo == COMPLETA:
                mudados: list[str] = []
                deletados: list[str] = []
                base_nome = snapshot.name      # a completa cria a corrente
                bytes_tar = montar_completa(
                    snapshot, tmp, versao=self.cfg.versao
                )
                ciclo = 1
            else:
                assert base_dir is not None  # guardado acima
                atual = varrer_arvore(snapshot)
                anterior = varrer_arvore(base_dir)
                mudados, deletados = diferenca(atual, anterior)
                base_nome = base_dir.name
                bytes_tar = montar_complementar(
                    snapshot, tmp, base=base_nome, mudados=mudados,
                    deletados=deletados, versao=self.cfg.versao,
                )
                ciclo = min(
                    int(estado.get("ciclo") or 0) + 1,
                    max(1, int(self.cfg.ciclo_max)),
                )
            os.replace(tmp, destino)
        finally:
            tmp.unlink(missing_ok=True)

        digest = sha256_de(destino)
        estado["progresso"] = {
            "arquivo": nome,
            "sha256": digest,
            "tipo": tipo,
            "snapshot": snapshot.name,
            "base": base_nome,
            "bytes": bytes_tar,
            "ciclo": ciclo,
            "partes_feitas": 0,
            "total": max(1, math.ceil(bytes_tar / self.cfg.fatia_max)),
        }
        self._gravar_estado(estado)
        log.info("Quinzenal montado", tipo=tipo, arquivo=nome,
                 bytes=bytes_tar, mudados=len(mudados),
                 deletados=len(deletados), snapshot=snapshot.name)
        return destino

    def _limpar_tmp(self) -> None:
        """`.tmp_` de build interrompido (> 6 h) — artefato NOSSO."""
        try:
            filhos = list(self.cfg.staging.iterdir())
        except OSError:
            return
        for filho in filhos:
            if not filho.name.startswith(".tmp_"):
                continue
            try:
                if (self._clock() - filho.stat().st_mtime) > TMP_IDADE_MAX_S:
                    filho.unlink(missing_ok=True)
            except OSError:  # pragma: no cover — corrida com a remoção
                continue

    # -- envio --------------------------------------------------------------

    def _enviar(
        self, artefato: Path, legenda: str, estado: dict[str, Any]
    ) -> int:
        """Sobe as partes (retoma de `partes_feitas`); grava a cada uma."""
        progresso = estado.get("progresso") or {}
        nome_prog = str(progresso.get("arquivo") or "")
        feitas = (
            int(progresso.get("partes_feitas") or 0)
            if nome_prog == artefato.name else 0
        )
        total = int(progresso.get("total") or 0) or max(1, math.ceil(
            artefato.stat().st_size / self.cfg.fatia_max
        ))
        enviadas = feitas
        for indice, (nome, dados) in enumerate(fatiar(
            artefato, self.cfg.fatia_max
        ), start=1):
            if indice <= feitas:
                continue  # já está no canal — só o restante sobe
            sufixo = "" if total == 1 else f" ({nome})"
            enviar_parte(
                self.cfg.token, self.cfg.chat_id, nome, dados,
                f"{legenda}{sufixo}", dormir=self._dormir,
            )
            enviadas = indice
            progresso.update({"partes_feitas": indice, "total": total})
            estado["progresso"] = progresso
            self._gravar_estado(estado)  # prova viva: crash retoma daqui
        return enviadas

    @staticmethod
    def _legenda(progresso: dict[str, Any], ciclo_max: int) -> str:
        digest = str(progresso.get("sha256") or "")
        return (
            f"📦 Omega Drakon — backup quinzenal {progresso.get('tipo')} · "
            f"{progresso.get('arquivo')} · sha256 {digest[:16]}… · "
            f"ciclo {progresso.get('ciclo')}/{ciclo_max}"
        )

    # -- ciclo ---------------------------------------------------------------

    def tick(self) -> dict[str, Any]:
        """Envia pendente OU monta o próximo envio — nunca os dois.

        Pendente primeiro: um upload de 215 partes atravessa restart e
        retoma; a decisão quinzenal só monta artefato novo quando não
        há nada esperando no canal.
        """
        estado = self._carregar_estado()
        pendente = self._artefato_pendente(estado)
        if pendente is not None:
            return self._enviar_e_finalizar(pendente, estado)

        decisao = avaliar_quinzenal(
            estado, agora_wall=self._clock(),
            cadencia_dias=self.cfg.cadencia_dias,
            ciclo_max=self.cfg.ciclo_max, hora=self.cfg.hora,
        )
        if decisao.acao != RODAR:
            return {"aguardado": decisao.motivo}
        snapshot = self._snapshot_mais_novo()
        if snapshot is None:
            return {"aguardado": "sem_snapshot"}
        try:
            artefato = self._montar(snapshot, decisao.tipo, estado)
        except Exception as exc:  # build falhou: grita e retry no tick
            log.error("Quinzenal: montagem falhou", error=str(exc)[:200])
            self._avisar_falha(f"montagem do {decisao.tipo}: {exc}")
            return {"erros": [f"montagem: {exc}"]}
        return self._enviar_e_finalizar(artefato, estado)

    def _artefato_pendente(
        self, estado: dict[str, Any]
    ) -> Optional[Path]:
        """Tar montado que ainda não foi todo enviado (retomada)."""
        ultimo = str((estado.get("ultimo") or {}).get("arquivo") or "")
        try:
            candidatos = [
                p for p in self.cfg.staging.glob("od-*.tar.gz")
                if p.name != ultimo
            ]
            if not candidatos:
                return None
            # Só existe um por construção (pendente é checado ANTES de
            # montar); o mais recente é o certo se algum dia houver.
            return max(candidatos, key=lambda p: p.stat().st_mtime)
        except OSError:  # pragma: no cover — staging ilegível
            return None

    def _enviar_e_finalizar(
        self, artefato: Path, estado: dict[str, Any]
    ) -> dict[str, Any]:
        progresso = estado.get("progresso") or {}
        if progresso.get("arquivo") != artefato.name:
            # Estado perdido/artefato órfão: reconstrói do próprio tar.
            tipo = (
                COMPLETA if artefato.name.startswith("od-completa-")
                else COMPLEMENTAR
            )
            bytes_tar = artefato.stat().st_size
            progresso = {
                "arquivo": artefato.name,
                "sha256": sha256_de(artefato),
                "tipo": tipo,
                "snapshot": "",
                "base": "",          # sem base ⇒ o próximo comp vira full
                "bytes": bytes_tar,
                "ciclo": (
                    1 if tipo == COMPLETA else min(
                        int(estado.get("ciclo") or 0) + 1,
                        max(1, int(self.cfg.ciclo_max)),
                    )
                ),
                "partes_feitas": 0,
                "total": max(1, math.ceil(bytes_tar / self.cfg.fatia_max)),
            }
            estado["progresso"] = progresso
            self._gravar_estado(estado)

        try:
            enviadas = self._enviar(
                artefato, self._legenda(progresso, self.cfg.ciclo_max),
                estado,
            )
        except Exception as exc:  # best-effort: retry + push
            log.warn("Quinzenal falhou no envio", arquivo=artefato.name,
                     error=str(exc)[:200])
            self._avisar_falha(f"{artefato.name}: {exc}")
            return {"erros": [f"{artefato.name}: {exc}"]}

        estado.pop("progresso", None)
        estado["ultimo"] = {
            "tipo": progresso.get("tipo"),
            "arquivo": artefato.name,
            "sha256": progresso.get("sha256"),
            "bytes": progresso.get("bytes"),
            "partes": enviadas,
            "enviado_em": self._clock(),
            "snapshot": progresso.get("snapshot"),
            "base": progresso.get("base"),
        }
        estado["ciclo"] = int(progresso.get("ciclo") or 1)
        # A base do PRÓXIMO complementar é a FONTE deste envio (o estado
        # que ele representa), não a base do diff dele — que foi de onde
        # ele partiu. Sem fonte (estado reconstruído), a corrente cai
        # para completa no próximo ciclo.
        estado["base"] = {"snapshot": str(progresso.get("snapshot") or "")}
        self._gravar_estado(estado)
        artefato.unlink(missing_ok=True)
        log.info("Quinzenal enviado", arquivo=artefato.name,
                 partes=enviadas, tipo=progresso.get("tipo"),
                 ciclo=estado["ciclo"])
        self._resumo(progresso, enviadas, int(estado["ciclo"]))
        return {
            "enviados": [
                f"{artefato.name} ({enviadas} parte(s), "
                f"{progresso.get('tipo')})"
            ]
        }

    def _resumo(self, progresso: dict[str, Any], partes: int,
                ciclo: int) -> None:
        """✅ no Telegram do dono depois do envio (regra 15)."""
        if self._aviso is None:
            return
        bytes_tar = int(progresso.get("bytes") or 0) / 1024 ** 3
        texto = (
            f"✅ Backup quinzenal {progresso.get('tipo')} enviado\n"
            f"{progresso.get('arquivo')} · {partes} partes · "
            f"{bytes_tar:.2f} GB · ciclo {ciclo}/{self.cfg.ciclo_max}\n"
            f"estado capturado: {progresso.get('snapshot') or '—'}"
        )
        try:
            if not self._aviso(texto):
                log.warn("Quinzenal: resumo não enviado (só no journal)")
        except Exception as exc:  # pragma: no cover — aviso degrada
            log.warn("Quinzenal: resumo falhou", error=str(exc)[:120])

    def _avisar_falha(self, texto: str) -> None:
        """1 push por 6 h (mesma política do off-site)."""
        agora = self._clock()
        if (self._push is None
                or agora - self._ultimo_push_falha < COOLDOWN_PUSH_S):
            return
        self._ultimo_push_falha = agora
        try:
            self._push.notify("Backup quinzenal pendente", texto,
                              data={"origem": "quinzenal"})
        except Exception as exc:  # pragma: no cover — push degrada
            log.warn("Quinzenal: aviso de push falhou", error=str(exc)[:120])

    # -- health --------------------------------------------------------------

    def check_saude(self) -> dict[str, Any]:
        """Check não-crítico: o último envio quinzenal está no prazo?"""
        estado = self._carregar_estado()
        ultimo = estado.get("ultimo") or {}
        enviado = float(ultimo.get("enviado_em") or 0.0)
        if not enviado:
            return {
                "ok": False, "status": "degraded",
                "detail": ("Backup quinzenal PENDENTE (nunca enviado — "
                           f"1 completa + 3 complementares a cada "
                           f"{self.cfg.cadencia_dias} dias)."),
            }
        janela = (self.cfg.cadencia_dias * 86400.0) + 6 * 3600.0
        idade = self._clock() - enviado
        if idade <= janela:
            dias = idade / 86400.0
            return {
                "ok": True, "status": "up",
                "detail": (f"Quinzenal ok ({ultimo.get('arquivo')}, "
                           f"{ultimo.get('tipo')}, há {dias:.1f} d)."),
            }
        dias = idade / 86400.0
        return {
            "ok": False, "status": "degraded",
            "detail": (f"Quinzenal PENDENTE (último envio há {dias:.1f} d, "
                       f"janela de {self.cfg.cadencia_dias} d + folga)."),
        }

    def registrar_no_health(self, health: Any) -> Optional[str]:
        """Registra o check deste serviço (não-crítico) no HealthMonitor."""
        if health is None:
            return None
        health.register(self.cfg.nome,
                        lambda _monitor: self.check_saude(),
                        critical=False)
        return self.cfg.nome


def _hora_valida(hora: str) -> bool:
    """`HH:MM` dentro das faixas (o HORA_RE só casa o formato)."""
    if not HORA_RE.match(hora):
        return False
    partes = hora.split(":")
    return int(partes[0]) <= 23 and int(partes[1]) <= 59


def build_service(
    env: Callable[[str, str], str], push: Any = None,
) -> Optional[QuinzenalService]:
    """Monta o serviço a partir do .env (launcher.env). None = fora.

    `OD_QUINZENAL=0` desliga; sem canal/token (mesmos do off-site) não
    constrói — configuração ausente não grita, só fica fora. Os
    snapshots vêm do MESMO alvo do snapshot diário (`OD_HD_ALVOS` +
    `OD_HD_PASTA`): uma fonte só de verdade para "onde está o snapshot".
    """
    if env("OD_QUINZENAL", "1") == "0":
        log.info("Backup quinzenal desligado (OD_QUINZENAL=0)")
        return None
    chat = env("OD_OFFSITE_CHAT", "").strip()
    token = env("OD_OFFSITE_TOKEN", "").strip() or env(
        "OD_TELEGRAM_MONITOR_TOKEN", "").strip()
    if not chat or not token:
        log.info("Backup quinzenal fora — falta OD_OFFSITE_CHAT ou token")
        return None
    hora = env("OD_QUINZENAL_HORA", "05:00").strip() or "05:00"
    if not _hora_valida(hora):
        log.warn("Horário do quinzenal inválido — usando default",
                 valor=hora, default="05:00")
        hora = "05:00"
    alvos = parse_alvos(env("OD_HD_ALVOS", ALVOS_PADRAO))
    alvo = alvos[0][1] if alvos else "/home/alex/Arquivos"
    pasta = env("OD_HD_PASTA", PASTA_PADRAO)
    raiz = Path(env("OD_REPO_ROOT", "")
                or Path(__file__).resolve().parents[1])
    cfg = QuinzenalConfig(
        token=token,
        chat_id=chat,
        snapshots=Path(
            env("OD_QUINZENAL_SNAPSHOTS", "") or Path(alvo) / pasta
        ),
        staging=Path(
            env("OD_QUINZENAL_DIR", "") or Path(alvo) / "od_quinzenal"
        ),
        estado_path=Path(
            env("OD_QUINZENAL_ESTADO", "")
            or raiz / "data" / "offsite_quinzenal_state.json"
        ),
        hora=hora,
        cadencia_dias=max(1, int(env("OD_QUINZENAL_CADENCIA_DIAS", "14"))),
        ciclo_max=max(1, int(env("OD_QUINZENAL_CICLO", "4"))),
        fatia_max=int(env("OD_QUINZENAL_FATIA_MB", "48")) * 1024 * 1024,
        intervalo_s=float(env("OD_QUINZENAL_INTERVALO_MIN", "30")) * 60.0,
        versao=env("OD_VERSION", ""),
    )
    return QuinzenalService(cfg=cfg, push=push, aviso=montar_telegram(env))
