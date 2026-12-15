#!/usr/bin/env python3
"""OMEGA DRAKON • TOOLS
Módulo: tools/migrar_filmes.py — migração Filmes para MKV+h264 (ordem do dono 07/12)

O que é: pipeline em3 fases que move a biblioteca de filmes da HD Arquivos
(`/home/alex/Arquivos/Temp/Filmes`) para a HD Mídias (`/home/alex/Midia/Filmes`),
padronizando no formato escolhido pelo dono (07/12, discussão de formato):

  1. **mover**   — já está em mkv + codec moderno (h264/hevc): só copia
                   (cross-device) e verifica. Nada de CPU.
  2. **remux**   — codec moderno em caixa errada (mp4): `ffmpeg -c copy`
                   reempacota para mkv SEM reencodar — sem perda, sem CPU de
                   vídeo, só disco.
  3. **reencode**— codec antigo (mpeg4/wmv1/vp8): libx264 → h264 em mkv.
                   É a fase PESADA e ela obedece o ritmo do dono:
                   **um filme, descansa `--descanso` (padrão 1800 s = 30 min
                   desde 08/12/2026; era 2 h).**

Por que reencodar SÓ os antigos (medido em 07/12): 319 de 412 vídeos já são
h264 — direct play na transmissão, não há o que ganhar reencodando (e CPU
gasta à toa). Os 78 em mpeg4/wmv/vp8 é que forçariam transcodificação ao
vivo no servidor de vídeo. Economia de transmissão > custo de agora.

Segurança (arquivo do dono é sagrado):
  * nada é apagado aqui: fonte verificada vira `<nome>.migrado` ao lado;
    a limpeza final é o passo explícito `--apagar-fontes`, só depois de
    TUDO verificado e com o relatório do dono na mão.
  * cada saída é verificada antes de marcar concluído (ffprobe legível,
    duração idêntica à fonte ±1,5 s, streams de vídeo presentes).
  * retomável: estado em `data/migracao_filmes/state.json` — reboot ou
    Ctrl-C no meio não refaz o que já foi feito (o script pula feitos).

Uso:
    python3 tools/migrar_filmes.py --dry-run          # plano, sem mexer
    python3 tools/migrar_filmes.py                    # roda tudo, no ritmo
    python3 tools/migrar_filmes.py --fase reencode    # só uma fase
    python3 tools/migrar_filmes.py --descanso 3600    # 1 h entre filmes
    python3 tools/migrar_filmes.py --descanso 0       # sem descanso
    python3 tools/migrar_filmes.py --apagar-fontes    # limpeza (final)

Estado: data/migracao_filmes/{state.json,log.txt}
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

# --- Configuração ----------------------------------------------------------

SRC = Path("/home/alex/Arquivos/Temp/Filmes")
DST = Path("/home/alex/Midia/Filmes")
# Pasta destino para arquivos soltos na raiz de SRC (evita Midia/Filmes/Filmes)
RAIZ_DESTINO = "Geral"
ESTADO_DIR = Path(__file__).resolve().parents[1] / "data" / "migracao_filmes"
STATE_PATH = ESTADO_DIR / "state.json"
LOG_PATH = ESTADO_DIR / "log.txt"

CODECS_MODERNOS = {"h264", "hevc"}
# Extensões varridas em 07/12 na árvore Temp: 3gp (253), vob (6), rmvb (5),
# mpeg/mpg, m2ts e ogv existem na casa e também precisam entrar no pipeline.
EXT_VIDEO = {".mkv", ".mp4", ".avi", ".wmv", ".webm", ".mov", ".flv", ".ts",
             ".m4v", ".3gp", ".vob", ".rmvb", ".mpeg", ".mpg", ".m2ts", ".ogv"}
# Ordem do dono (07/12): "faz um filme, descansa duas horas"; reduzida em
# 08/12 para meia hora ("diminua o descanso para meia hora").
DESCANSO_PADRAO_S = 1800
TOLERANCIA_DURACAO_S = 1.5

# Proteção do host (07/12/2026): a máquina tem 8 GB e roda o stack inteiro
# (containers, Home Assistant, od-core, LLM local). A 1ª rodada desta migração
# rodou junto com tudo isso e a medição do boot mostrou %iowait de 20-30%
# durante horas, `Under memory pressure` repetido e o systemd travado em I/O
# até o reset duro. A conversão não pode competir de igual para igual:
#   * ffmpeg em prioridade baixa (nice) e classe de I/O idle (ionice) — o
#     sistema sempre passa na frente;
#   * no máximo 2 threads de encode (a máquina tem 4 núcleos);
#   * antes de cada arquivo, mede a pressão de memória (PSI avg10) e ESPERA
#     em vez de empurrar mais página suja para o swap. Se a pressão não cair,
#     o turno para (retomável) em vez de derrubar o servidor.
NICE_FFMPEG = 10
IONICE_CLASSE = 3  # idle
THREADS_ENCODE = "2"
PSI_LIMITE = 25.0     # % avg10 de /proc/pressure/memory (mesmo warn do /health)
PSI_INTERVALO_S = 15
PSI_ESPERA_MAX_S = 600.0


# --- Estado (retomável) ----------------------------------------------------


def carregar_estado() -> dict:
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    return {"prontos": {}, "probed": {}}


def salvar_estado(estado: dict) -> None:
    ESTADO_DIR.mkdir(parents=True, exist_ok=True)
    tmp = STATE_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(estado, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, STATE_PATH)


def log(msg: str) -> None:
    linha = f"[{time.strftime('%d/%m %H:%M:%S')}] {msg}"
    print(linha, flush=True)
    ESTADO_DIR.mkdir(parents=True, exist_ok=True)
    with LOG_PATH.open("a", encoding="utf-8") as fh:
        fh.write(linha + "\n")


# --- Diagnóstico por arquivo ----------------------------------------------


def ffprobe_info(caminho: Path) -> dict | None:
    """`{codec, w, h, dur}` do stream de vídeo, ou None se ilegível."""
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=codec_name,width,height",
             "-of", "csv=p=0", str(caminho)],
            capture_output=True, text=True, timeout=60, check=False,
        ).stdout.strip()
        if not out:
            return None
        # csv=p=0 pode trazer vírgula sobrando (ex.: "h264,750,1334,") —
        # parte pelo split e não pelo partition, que deixava '1334,' no h.
        campos = out.splitlines()[0].split(",")
        campos += [""] * (3 - len(campos))
        codec, w, h = campos[0], campos[1], campos[2]
        dur_out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "csv=p=0", str(caminho)],
            capture_output=True, text=True, timeout=60, check=False,
        ).stdout.strip()
        try:
            dur = float(dur_out.splitlines()[0])
        except (ValueError, IndexError):
            dur = -1.0
        return {"codec": codec, "w": int(w or 0), "h": int(h or 0), "dur": dur}
    except (OSError, subprocess.TimeoutExpired):
        return None


def verificacao_ok(saida: Path, fonte_info: dict) -> str | None:
    """None = saída válida; senão, o motivo."""
    info = ffprobe_info(saida)
    if info is None:
        return "ffprobe não lê a saída"
    if not info["w"] or not info["h"]:
        return "saída sem stream de vídeo"
    if fonte_info["dur"] > 0 and info["dur"] > 0:
        delta = abs(info["dur"] - fonte_info["dur"])
        if delta > TOLERANCIA_DURACAO_S:
            return f"duração divergente ({delta:.1f}s)"
    if saida.stat().st_size < 65536:
        return "saída minúscula"
    return None


# --- Classificação ---------------------------------------------------------


@dataclass
class Tarefa:
    fonte: Path
    rel: str  # caminho relativo a SRC (árvore espelhada no destino)
    op: str  # mover | remux | reencode | lado_a_lado
    info: dict = field(default_factory=dict)


def classificar(src: Path, estado: dict) -> list[Tarefa]:
    tarefas: list[Tarefa] = []
    quebrados: list[str] = []
    for caminho in sorted(src.rglob("*")):
        if not caminho.is_file():
            continue
        if caminho.name.endswith(".migrado"):
            continue  # já processado num turno anterior
        rel = str(caminho.relative_to(src))
        ext = caminho.suffix.lower()
        if ext == ".srt":
            tarefas.append(Tarefa(caminho, rel, "lado_a_lado"))
            continue
        if ext not in EXT_VIDEO:
            continue
        info = estado["probed"].get(rel)
        if info is None:
            info = ffprobe_info(caminho)
            if info is None:
                quebrados.append(rel)
                continue
            estado["probed"][rel] = info
        codec = info["codec"]
        if ext == ".mkv" and codec in CODECS_MODERNOS:
            op = "mover"
        elif codec in CODECS_MODERNOS:
            op = "remux"
        else:
            op = "reencode"
        tarefas.append(Tarefa(caminho, rel, op, info))
    return tarefas, quebrados  # type: ignore[return-value]


def caminho_destino(t: Tarefa) -> Path:
    partes = Path(t.rel).parts
    # Padrão do dono (07/12): tudo que passa por remux/reencode nasce em .mkv
    if t.op in ("remux", "reencode"):
        nome = Path(partes[-1]).with_suffix(".mkv").name
        partes = (*partes[:-1], nome)
    if len(partes) == 1:  # solto na raiz de SRC → pasta Geral
        return DST / RAIZ_DESTINO / Path(*partes)
    return DST / Path(*partes)


# --- Operações -------------------------------------------------------------


def _prefixo_prioridade_baixa() -> list[str]:
    """`nice`/`ionice` quando existem — a conversão nunca disputa o sistema."""
    prefixo: list[str] = []
    if shutil.which("ionice"):
        prefixo += ["ionice", "-c", str(IONICE_CLASSE)]
    if shutil.which("nice"):
        prefixo += ["nice", "-n", str(NICE_FFMPEG)]
    return prefixo


def pressao_memoria(
    caminho: Path = Path("/proc/pressure/memory"),
) -> float:
    """PSI avg10 de memória em %; 0.0 se o kernel não oferece a métrica."""
    try:
        texto = caminho.read_text(encoding="utf-8")
    except OSError:
        return 0.0
    for linha in texto.splitlines():
        if not linha.startswith("some "):
            continue
        for par in linha.split()[1:]:
            if par.startswith("avg10="):
                try:
                    return float(par.split("=", 1)[1])
                except ValueError:
                    return 0.0
    return 0.0


def esperar_memoria(
    limite: float = PSI_LIMITE,
    espera_max_s: float = PSI_ESPERA_MAX_S,
) -> bool:
    """Espera a pressão de memória cair; False se continuar alta.

    Medir ANTES de cada arquivo é o que separa "conversão que cede a vez" de
    "conversão que trava o servidor": o swap é o último recurso e a página
    suja de um filme inteiro enche 8 GB rapidamente.
    """
    inicio = time.time()
    avisou = False
    while True:
        atual = pressao_memoria()
        if atual < limite:
            return True
        if time.time() - inicio >= espera_max_s:
            return False
        if not avisou:
            log(f"memória sob pressão ({atual:.0f}% >= {limite:.0f}%): "
                f"esperando antes de continuar")
            avisou = True
        time.sleep(PSI_INTERVALO_S)


def _ffmpeg(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [*_prefixo_prioridade_baixa(), "ffmpeg", "-hide_banner",
         "-loglevel", "error", "-y", *args],
        capture_output=True, text=True, timeout=7200, check=False,
    )


def executar(t: Tarefa, destino: Path) -> str | None:
    """Executa a tarefa. None = OK (com saída verificada); senão o motivo."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_name(destino.name + ".tmp")

    if t.op == "lado_a_lado":
        shutil.copy2(t.fonte, tmp)
        os.replace(tmp, destino)
        return None

    if t.op == "mover":
        # cross-device: cópia atômica por etapa (tmp → rename), CPU zero
        shutil.copy2(t.fonte, tmp)
        motivo = verificacao_ok(tmp, t.info)
        if motivo:
            tmp.unlink(missing_ok=True)
            return motivo
        os.replace(tmp, destino)
        return None

    if t.op == "remux":
        # só reempacota: vídeo e áudio passam byte a byte (sem perda)
        # `-f matroska` porque o tmp termina em .tmp (ffmpeg não deduz formato)
        r = _ffmpeg(["-i", str(t.fonte), "-map", "0:v:0", "-map", "0:a?",
                     "-c", "copy", "-sn", "-f", "matroska", str(tmp)])
        if r.returncode != 0:
            # sem áudio ou mapa estranho: tenta sem áudio mapeado explícito
            r = _ffmpeg(["-i", str(t.fonte), "-map", "0:v:0", "-c", "copy",
                         "-sn", "-f", "matroska", str(tmp)])
        if r.returncode != 0:
            tmp.unlink(missing_ok=True)
            return f"ffmpeg remux: {(r.stderr or '').strip()[:200]}"
        motivo = verificacao_ok(tmp, t.info)
        if motivo:
            tmp.unlink(missing_ok=True)
            return motivo
        os.replace(tmp, destino)
        return None

    if t.op == "reencode":
        # codec antigo → h264 (libx264), áudio copiado quando dá
        base = ["-i", str(t.fonte), "-map", "0:v:0", "-map", "0:a?",
                "-c:v", "libx264", "-preset", "faster", "-crf", "21",
                "-threads", THREADS_ENCODE,
                "-pix_fmt", "yuv420p", "-c:a", "copy", "-sn",
                "-f", "matroska"]
        r = _ffmpeg([*base, str(tmp)])
        if r.returncode != 0:
            # áudio que o mkv não copia (wmav2 etc.) → reencoda p/ aac
            fb = list(base)
            i = fb.index("-c:a")  # troca o par "-c:a copy" por aac/160k
            fb[i:i + 2] = ["-c:a", "aac", "-b:a", "160k"]
            r = _ffmpeg([*fb, str(tmp)])
        if r.returncode != 0:
            tmp.unlink(missing_ok=True)
            return f"ffmpeg reencode: {(r.stderr or '').strip()[:200]}"
        motivo = verificacao_ok(tmp, t.info)
        if motivo:
            tmp.unlink(missing_ok=True)
            return motivo
        os.replace(tmp, destino)
        return None

    return f"operação desconhecida: {t.op}"


# --- Fluxo principal -------------------------------------------------------


def plano(tarefas: list[Tarefa]) -> dict[str, tuple[int, float]]:
    cont: dict[str, list[float]] = {}
    for t in tarefas:
        n, gb = cont.get(t.op, [0, 0.0])
        cont[t.op] = [n + 1, gb + t.fonte.stat().st_size / 2**30]
    return {k: (v[0], v[1]) for k, v in cont.items()}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dry-run", action="store_true", help="só mostra o plano")
    ap.add_argument("--fase", choices=["todas", "mover", "remux", "reencode"],
                    default="todas")
    ap.add_argument("--descanso", type=int, default=DESCANSO_PADRAO_S,
                    help="segundos de descanso ENTRE filmes (reencode)")
    ap.add_argument("--apagar-fontes", action="store_true",
                    help="limpeza final: remove fontes .migrado já verificadas")
    args = ap.parse_args()

    if not SRC.is_dir():
        log(f"ERRO: fonte não existe: {SRC}")
        return 2

    estado = carregar_estado()

    # --- limpeza final (passo explícito) ---
    if args.apagar_fontes:
        migrados = [p for p in SRC.rglob("*.migrado")]
        bytes_total = sum(p.stat().st_size for p in migrados)
        log(f"limpeza: {len(migrados)} fontes .migrado ({bytes_total/2**30:.1f} G) "
            f"serão removidas (saída já verificada em {DST})")
        for p in migrados:
            p.unlink()
        log("limpeza concluída")
        return 0

    tarefas, quebrados = classificar(SRC, estado)
    pendentes = [t for t in tarefas
                 if str(t.fonte) not in estado["prontos"]
                 and not caminho_destino(t).exists()]

    if quebrados:
        log(f"QUEBRADOS (ilegíveis, fora do pipeline — decisão do dono): "
            f"{len(quebrados)}")
        for q in quebrados:
            log(f"  - {q}")

    plano_atual = plano(tarefas)
    log(f"PLANO em {SRC}: {len(tarefas)} arquivos | "
        + " | ".join(f"{k}: {n} ({gb:.0f} G)" for k, (n, gb) in
                     sorted(plano_atual.items())))
    log(f"pendentes agora: {len(pendentes)} (feitos: {len(estado['prontos'])})")

    if args.dry_run:
        for t in pendentes[:15]:
            log(f"  [ {t.op:>8} ] {t.rel} -> {caminho_destino(t)}")
        if len(pendentes) > 15:
            log(f"  ... e mais {len(pendentes) - 15}")
        return 0

    # espaço de destino (guardrail: nada de começar sem caber)
    livre = shutil.disk_usage(DST).free
    falta = sum(t.fonte.stat().st_size for t in pendentes)
    log(f"espaço: destino com {livre/2**30:.0f} G livres, "
        f"cópia pendente {falta/2**30:.0f} G")
    if livre < falta * 1.05:
        log("ERRO: sem espaço no destino para a cópia pendente")
        return 3

    if args.fase != "todas":
        # lado_a_lado (legendas .srt) acompanha qualquer fase: elas não têm
        # fase própria e senão nunca seriam copiadas na cadeia de 3 fases.
        pendentes = [t for t in pendentes
                     if t.op == args.fase or t.op == "lado_a_lado"]

    feitos = 0
    for t in pendentes:
        if not esperar_memoria():
            log("PARADO: memória sob pressão não aliviou — turno interrompido "
                "(nada perdido; é só rodar de novo que continua daqui)")
            return 4
        destino = caminho_destino(t)
        destino.parent.mkdir(parents=True, exist_ok=True)
        if destino.exists():
            estado["prontos"][str(t.fonte)] = str(destino)
            continue
        inicio = time.time()
        motivo = executar(t, destino)
        dur = time.time() - inicio
        if motivo:
            log(f"FALHA [{t.op}] {t.rel}: {motivo}")
            continue
        # fonte verificada → marcada (não apagada: limpeza é passo à parte)
        if t.op != "lado_a_lado":
            migrado = t.fonte.with_name(t.fonte.name + ".migrado")
            try:
                os.replace(t.fonte, migrado)
            except OSError as exc:
                log(f"aviso: não renomeei a fonte ({exc}): {t.rel}")
        estado["prontos"][str(t.fonte)] = str(destino)
        salvar_estado(estado)
        feitos += 1
        log(f"OK [{t.op}] {t.rel} ({dur:.0f}s) -> {destino.relative_to(DST)}")
        if t.op == "reencode" and args.descanso > 0:
            log(f"descanso de {args.descanso // 60} min (ritmo do dono)...")
            time.sleep(args.descanso)

    log(f"turno concluído: {feitos} processados; total já prontos: "
        f"{len(estado['prontos'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
