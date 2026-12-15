#!/usr/bin/env python3
"""OMEGA DRAKON • TOOLS
Módulo: tools/migrar_temp.py — migração do resto de Temp (HD Arquivos) para a HD Mídias

O que é: o mesmo pipeline de `tools/migrar_filmes.py` (ordem do dono 07/12,
estendida em 15/12/2026 para "essas pastas também, mande todas para Midia")
aplicado ao que sobrou em `/home/alex/Arquivos/Temp`: Series, Documentarios,
Shows, Clipes, Nicoly e Alex. A árvore é espelhada em `/home/alex/Midia`
(`Temp/Series/...` → `Midia/Series/...`).

Fases (mesma regra dos filmes):
  1. **mover**   — já está em mkv + codec moderno (h264/hevc): só copia, CPU zero.
  2. **remux**   — codec moderno em caixa errada (mp4/avi/arquivo sem extensão):
                   `ffmpeg -c copy` para .mkv, sem perda.
  3. **reencode**— codec antigo (mpeg4/wmv1/h263/vp8): libx264 → h264 em mkv,
                   com descanso de 30 min entre arquivos (ritmo do dono).

Extras desta árvore: legendas e pôsteres (.srt, .jpg, .png...) vão "lado a
lado" (copia e mantém o nome); arquivos sem extensão que o ffprobe reconhece
como vídeo entram no pipeline; a pasta `Filmes` é ignorada (já migrada e
limpa em 15/12/2026).

Segurança: nada é apagado aqui — fonte verificada vira `<nome>.migrado` ao
lado; limpeza só no passo explícito `--apagar-fontes`. Saída verificada por
ffprobe (duração ±1,5 s, stream de vídeo) antes de marcar pronto. Guardas de
host (nice+ionice, 2 threads, espera por pressão de memória) herdadas de
`migrar_filmes.py`.

Uso:
    python3 tools/migrar_temp.py --dry-run          # plano, sem mexer
    python3 tools/migrar_temp.py --fase mover
    python3 tools/migrar_temp.py --fase remux
    python3 tools/migrar_temp.py --fase reencode
    python3 tools/migrar_temp.py --apagar-fontes    # limpeza (final, ordem do dono)

Estado: data/migracao_temp/{state.json,log.txt}
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import migrar_filmes as mf  # noqa: E402

# --- Configuração ----------------------------------------------------------

SRC = Path("/home/alex/Arquivos/Temp")
DST = Path("/home/alex/Midia")
# Pasta destino para arquivos soltos na raiz de SRC (evita Midia/Midia)
RAIZ_DESTINO = "Geral"
ESTADO_DIR = ROOT / "data" / "migracao_temp"
STATE_PATH = ESTADO_DIR / "state.json"
LOG_PATH = ESTADO_DIR / "log.txt"

CODECS_MODERNOS = mf.CODECS_MODERNOS
EXT_VIDEO = mf.EXT_VIDEO
# Arquivos que acompanham o vídeo (copiados ao lado, sem virar .migrado)
EXT_LADO_A_LADO = {".srt", ".sub", ".ass", ".ssa", ".vtt", ".idx", ".sup",
                   ".jpg", ".jpeg", ".png", ".webp"}
# Pastas dentro de SRC que não entram mais (já migrada/limpa em 15/12/2026)
PASTAS_IGNORADAS = {"Filmes"}
DESCANSO_PADRAO_S = mf.DESCANSO_PADRAO_S
TOLERANCIA_DURACAO_S = mf.TOLERANCIA_DURACAO_S
Tarefa = mf.Tarefa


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


# A espera por memória herdada também registra no nosso log.
mf.log = log


# --- Classificação ---------------------------------------------------------

def classificar(src: Path, estado: dict) -> tuple[list[Tarefa], list[str], list[str]]:
    """`(tarefas, quebrados, fora)` — `fora` = arquivos que o pipeline ignora."""
    tarefas: list[Tarefa] = []
    quebrados: list[str] = []
    fora: list[str] = []
    for caminho in sorted(src.rglob("*")):
        if not caminho.is_file():
            continue
        rel = str(caminho.relative_to(src))
        partes = Path(rel).parts
        if len(partes) > 1 and partes[0] in PASTAS_IGNORADAS:
            continue
        if caminho.name.startswith(".") or caminho.name.endswith(".migrado"):
            continue  # lixo de sistema / já processado num turno anterior
        ext = caminho.suffix.lower()
        if ext in EXT_LADO_A_LADO:
            tarefas.append(Tarefa(caminho, rel, "lado_a_lado"))
            continue
        if ext not in EXT_VIDEO and ext != "":
            fora.append(rel)
            continue
        info = estado["probed"].get(rel)
        if info is None:
            info = mf.ffprobe_info(caminho)
            if info is None:
                if ext in EXT_VIDEO:
                    quebrados.append(rel)
                else:
                    fora.append(rel)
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
    return tarefas, quebrados, fora


def caminho_destino(t: Tarefa) -> Path:
    partes = Path(t.rel).parts
    if t.op in ("remux", "reencode"):
        nome = Path(partes[-1]).with_suffix(".mkv").name
        partes = (*partes[:-1], nome)
    if len(partes) == 1:  # solto na raiz de SRC → pasta Geral
        return DST / RAIZ_DESTINO / Path(*partes)
    return DST / Path(*partes)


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
                    help="segundos de descanso ENTRE arquivos (reencode)")
    ap.add_argument("--apagar-fontes", action="store_true",
                    help="limpeza final: remove fontes .migrado já verificadas")
    args = ap.parse_args()

    if not SRC.is_dir():
        log(f"ERRO: fonte não existe: {SRC}")
        return 2

    estado = carregar_estado()

    if args.apagar_fontes:
        migrados = []
        for p in SRC.rglob("*.migrado"):
            partes = p.relative_to(SRC).parts
            if len(partes) > 1 and partes[0] in PASTAS_IGNORADAS:
                continue
            migrados.append(p)
        bytes_total = sum(p.stat().st_size for p in migrados)
        log(f"limpeza: {len(migrados)} fontes .migrado ({bytes_total/2**30:.1f} G) "
            f"serão removidas (saída já verificada em {DST})")
        for p in migrados:
            p.unlink()
        log("limpeza concluída")
        return 0

    tarefas, quebrados, fora = classificar(SRC, estado)
    pendentes = [t for t in tarefas
                 if str(t.fonte) not in estado["prontos"]
                 and not caminho_destino(t).exists()]

    if quebrados:
        log(f"QUEBRADOS (ilegíveis, fora do pipeline — decisão do dono): "
            f"{len(quebrados)}")
        for q in quebrados:
            log(f"  - {q}")
    if fora:
        log(f"fora do pipeline (não são vídeo/legenda/pôster): {len(fora)}")
        for q in fora[:20]:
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

    livre = mf.shutil.disk_usage(DST).free
    falta = sum(t.fonte.stat().st_size for t in pendentes)
    log(f"espaço: destino com {livre/2**30:.0f} G livres, "
        f"cópia pendente {falta/2**30:.0f} G")
    if livre < falta * 1.05:
        log("ERRO: sem espaço no destino para a cópia pendente")
        return 3

    if args.fase != "todas":
        pendentes = [t for t in pendentes
                     if t.op == args.fase or t.op == "lado_a_lado"]

    feitos = 0
    for t in pendentes:
        if not mf.esperar_memoria():
            log("PARADO: memória sob pressão não aliviou — turno interrompido "
                "(nada perdido; é só rodar de novo que continua daqui)")
            return 4
        destino = caminho_destino(t)
        destino.parent.mkdir(parents=True, exist_ok=True)
        if destino.exists():
            estado["prontos"][str(t.fonte)] = str(destino)
            continue
        inicio = time.time()
        motivo = mf.executar(t, destino)
        dur = time.time() - inicio
        if motivo:
            log(f"FALHA [{t.op}] {t.rel}: {motivo}")
            continue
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
