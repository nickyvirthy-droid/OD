"""Atualizador do acervo de música.

Ordem do dono (29/11): "*depois você roda um atualizador que reclassifica e
coloca a letra e tudo o mais que faltar*". Faixas aprovadas na quarentena
entram em `Outros/` — este atualizador faz o resto:

1. **enriquece** o que falta (curiosidade/TIT3, pronúncia, ano e gênero via
   Gemini — a mesma função do pipeline, `enriquecer_pendentes_em_lotes`);
2. **reclassifica** pelo TCON (`classificar_por_genero`), tirando de `Outros/`
   o que agora tem gênero;
3. **reindexa** banco/`.m3u` e publica na estação (`_ressincronizar`);
4. **aquece as letras** do cache da área do ouvinte (`letra_da_musica`).

Nada aqui apaga ou move música para fora do acervo: reclassificar só troca de
pasta dentro de `acervo/`.

Uso:
    .venv/bin/python tools/atualizar_acervo.py            # tudo
    .venv/bin/python tools/atualizar_acervo.py --json
    .venv/bin/python tools/atualizar_acervo.py --sem-letras --limite 20
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

# Rodado como script (`python tools/atualizar_acervo.py`), a raiz do projeto
# precisa entrar no sys.path antes de importar `integrations`.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

BASE_MUSICAS = Path("/home/alex/Midia/musicas")
VENV_ACERVO = BASE_MUSICAS / "venv" / "bin" / "python"

# Filho roda no venv do acervo (mutagen + cliente do Gemini do pipeline) e
# devolve uma única linha `RESULTADO:{json}` — o log do pipeline continua indo
# para o log dele.
_ENRIQUECER = r"""
import json, os
from pathlib import Path
import musica

limite = int(os.environ.get("OD_LIMITE", "30"))
chave = os.environ.get("GEMINI_API_KEY", "").strip() or (musica.API_KEY or "")
if chave:
    musica.API_KEY = chave

pendentes = []
for arq in musica.ACERVO_DIR.rglob("*.mp3"):
    try:
        audio = musica.ID3(arq)
        curiosidade = str(audio.get("TIT3", [""])[0]).strip()
        # O fallback do pipeline grava "curiosidade pendente" — isso é dívida,
        # não conteúdo: conta como faltando para o Gemini reescrever.
        tem_curiosidade = bool(curiosidade) and "pendente" not in curiosidade.lower()
        tcon = str(audio.get("TCON", [""])[0]).strip()
        tem_genero = bool(tcon) and not (
            musica.validar_genero(tcon) == "Outros"
            and musica.chave_normalizar(tcon) != "outros")
        if tem_curiosidade and tem_genero:
            continue
        pendentes.append(
            f"{arq} | {str(audio.get('TPE1', ['N/A'])[0])} | "
            f"{str(audio.get('TIT2', ['N/A'])[0])} | "
            f"{str(audio.get('TDRC', ['0000'])[0])}")
    except Exception:
        pass

alvo = pendentes[:limite]
enriquecidas = 0
if alvo:
    if chave:
        musica.enriquecer_pendentes_em_lotes(alvo)
        enriquecidas = len(alvo)
    else:
        for linha in alvo:
            musica.enriquecer_fallback(Path(linha.split(" | ")[0]))
            enriquecidas += 1
print("RESULTADO:" + json.dumps({
    "pendentes_antes": len(pendentes),
    "enriquecidas": enriquecidas,
    "gemini": bool(chave),
    "restantes": max(0, len(pendentes) - enriquecidas),
}, ensure_ascii=False))
"""

_CLASSIFICAR = r"""
import json
import musica

antes = {}
for arq in musica.ACERVO_DIR.rglob("*.mp3"):
    antes[arq.name] = arq.parent.name
musica.classificar_por_genero()
depois = {}
for arq in musica.ACERVO_DIR.rglob("*.mp3"):
    depois[arq.name] = arq.parent.name
movidas = sum(1 for nome, pasta in depois.items() if antes.get(nome) != pasta)
print("RESULTADO:" + json.dumps({"movidas": movidas,
                                 "total": len(depois)}, ensure_ascii=False))
"""


def _rodar_filho(codigo: str, limite: int, timeout: int) -> dict:
    """Executa o trecho no venv do acervo e lê o `RESULTADO:` do stdout."""
    if not VENV_ACERVO.exists():
        return {"erro": "venv do acervo ausente"}
    ambiente = dict(os.environ)
    ambiente["OD_LIMITE"] = str(limite)
    try:
        proc = subprocess.run(
            [str(VENV_ACERVO), "-c", codigo],
            cwd=str(BASE_MUSICAS), capture_output=True, text=True,
            timeout=timeout, env=ambiente)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"erro": type(exc).__name__}
    for linha in (proc.stdout or "").splitlines():
        if linha.startswith("RESULTADO:"):
            try:
                return json.loads(linha[len("RESULTADO:"):])
            except json.JSONDecodeError:
                break
    return {"erro": f"saida={proc.returncode}",
            "stderr": (proc.stderr or "")[-300:]}


def _listar_acervo() -> list[dict]:
    import sqlite3

    caminho = BASE_MUSICAS / "acervo.db"
    if not Path(caminho).exists():
        return []
    try:
        conexao = sqlite3.connect(f"file:{caminho}?mode=ro", uri=True)
        try:
            linhas = conexao.execute(
                "select artista, titulo from musicas").fetchall()
        finally:
            conexao.close()
    except sqlite3.Error:
        return []
    return [{"artista": a or "", "titulo": t or ""} for a, t in linhas]


def aquecer_letras(limite: int = 40) -> dict:
    """Baixa e guarda no cache a letra das faixas que ainda não têm."""
    from integrations import radio_pro as rp
    from memory import rag  # noqa: F401  (só garante imports do projeto)

    cache = rp._le_cache(rp.CACHE_LETRAS)
    tentadas = achadas = 0
    for faixa in _listar_acervo():
        if tentadas >= limite:
            break
        chave = f"{rp._sem_acento(faixa['artista'])}|{rp._sem_acento(faixa['titulo'])}"
        if isinstance(cache.get(chave), dict) and cache[chave].get("letra"):
            continue
        tentadas += 1
        try:
            saida = rp.letra_da_musica(faixa["artista"], faixa["titulo"])
        except Exception:
            continue
        if saida.get("ok"):
            achadas += 1
    return {"tentadas": tentadas, "achadas": achadas,
            "faltando": max(0, tentadas - achadas)}


def rodar(*, limite: int = 30, letras: bool = True, letras_limite: int = 40,
          enriquecer: bool = True, classificar: bool = True,
          ressincronizar: bool = True) -> dict:
    saida: dict = {"ok": True}
    if enriquecer:
        saida["enriquecer"] = _rodar_filho(_ENRIQUECER, limite, timeout=900)
    if classificar:
        saida["classificar"] = _rodar_filho(_CLASSIFICAR, limite, timeout=600)
    if ressincronizar:
        from integrations import radio_cantores as rc

        saida["sync"] = bool(rc._ressincronizar())
    if letras:
        saida["letras"] = aquecer_letras(letras_limite)
    return saida


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limite", type=int, default=30,
                        help="faixas a enriquecer por execução")
    parser.add_argument("--letras-limite", type=int, default=40)
    parser.add_argument("--sem-letras", action="store_true")
    parser.add_argument("--sem-enriquecer", action="store_true")
    parser.add_argument("--sem-classificar", action="store_true")
    parser.add_argument("--sem-sync", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    from dotenv import load_dotenv

    load_dotenv(".env")
    resultado = rodar(
        limite=args.limite, letras=not args.sem_letras,
        letras_limite=args.letras_limite,
        enriquecer=not args.sem_enriquecer,
        classificar=not args.sem_classificar,
        ressincronizar=not args.sem_sync)
    if args.json:
        print(json.dumps(resultado, ensure_ascii=False, indent=2))
    else:
        print("acervo atualizado:", json.dumps(resultado, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
