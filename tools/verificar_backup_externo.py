#!/usr/bin/env python3
"""Verificação do backup externo: soma de bytes POR ARQUIVO, não `du -sb`.

Por que existe (06/12): o `backup_externo.sh` comparava `du -sb` da origem e do
destino e apenas imprimia — com `du -sb` o mesmo conteúdo dá números diferentes
entre ext4 e NTFS (o `du` soma o tamanho dos diretórios, que muda de filesystem),
o que em 04/12 gerou um falso alarme de divergência; pior, o `.concluido` era
gravado de qualquer jeito, então uma cópia incompleta passava por boa.

Aqui a conta é a que se compara de verdade entre filesystems: **arquivos comuns**
e **soma do `st_size`** deles, dos dois lados. Symlinks e diretórios ficam fora
da conta (o `rsync -rltD` recria links como links, e o tamanho do link não é
conteúdo).

Fontes vivas (`opencode`) crescem enquanto o rsync roda: para elas vale
`destino <= origem`, com a diferença reportada — nunca `==` cego.

Uso (dentro do container do backup):
    python3 verificar_backup_externo.py --origem-base /src \
        --destino-base /mnt/hd/Servidor/backup_servidor_2026-12-04 \
        --pares /pares.txt

Saída: tabela no stdout. Código 0 = tudo conferido; 1 = divergência; 2 = erro de
leitura/argumento (par ausente do manifesto, base inexistente).
"""

from __future__ import annotations

import argparse
import os
import stat
import sys
from pathlib import Path

def _pares_padrao() -> Path:
    """Manifesto padrão — no repo e também dentro do container.

    No container o script vira `/verificar.py` (raiz sem `parents[1]`): por isso
    a busca é por candidatos que EXISTEM, e não um caminho fixo calculado no
    import — foi assim que a primeira versão quebrou com `IndexError` em 06/12.
    """
    aqui = Path(__file__).resolve()
    candidatos = [aqui.parent / "pares.txt"]
    if len(aqui.parents) > 1:
        candidatos.insert(0, aqui.parents[1] / "backup_externo" / "pares.txt")
    for candidato in candidatos:
        if candidato.exists():
            return candidato
    return candidatos[-1]
# Fontes que crescem durante a cópia: o próprio sistema (o od-core escreve em
# data/, o site recebe APK). Não há mais fonte viva de músicas pois o acervo
# deixa de ser copiado para o backup externo — se precisar, baixa-se do repo.
FONTES_VIVAS = ("OmegaDrakon",)


def ler_pares(caminho: Path) -> list[tuple[str, str]]:
    """Manifesto `nome=subcaminho`, uma linha por pasta (o `#` comenta)."""
    pares: list[tuple[str, str]] = []
    for linha in Path(caminho).read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#"):
            continue
        if "=" not in linha:
            raise ValueError(f"linha sem '=' em {caminho}: {linha!r}")
        nome, sub = linha.split("=", 1)
        nome, sub = nome.strip(), sub.strip()
        if not nome or not sub:
            raise ValueError(f"linha vazia em {caminho}: {linha!r}")
        pares.append((nome, sub))
    return pares


def ler_excluidos(caminho: str | os.PathLike[str] | None) -> list[str]:
    """Padrões de exclusão (um por linha, `#` comenta) — mesma régua do rsync."""
    if not caminho or not Path(caminho).exists():
        return []
    padroes: list[str] = []
    for linha in Path(caminho).read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if linha and not linha.startswith("#"):
            padroes.append(linha)
    return padroes


def _excluido(nome: str, padroes: list[str]) -> bool:
    """Casa por COMPONENTE do caminho, como os filtros do rsync."""
    import fnmatch

    return any(fnmatch.fnmatch(nome, padrao) for padrao in padroes)


def medir(raiz: str | os.PathLike[str], excluidos: list[str] | None = None) -> tuple[int, int]:
    """(arquivos comuns, soma dos bytes) — nada de diretório nem symlink.

    Caminho ausente devolve `(0, 0)`: quem chama decide se isso é divergência
    (destino que não existe) ou erro (origem que não existe).

    Caminho que existe mas não pode ser lido **levanta** `OSError` — e isso não
    é preciosismo: em 06/12 um mount FUSE morreu com `Transport endpoint is not
    connected` e a primeira versão desta função devolveu 0 arquivos, o que
    apareceria no log como "backup vazio" em vez de "a HD não está legível".
    """
    if not os.path.exists(raiz):
        return 0, 0
    padroes = excluidos or []
    erros: list[OSError] = []
    arquivos = 0
    total = 0
    for dirpath, dirs, files in os.walk(
        raiz, followlinks=False, onerror=erros.append
    ):
        # Poda os diretórios excluídos antes de descer (rsync não entra neles).
        dirs[:] = [d for d in dirs if not _excluido(d, padroes)]
        for nome in files:
            if _excluido(nome, padroes):
                continue
            caminho = os.path.join(dirpath, nome)
            try:
                st = os.lstat(caminho)
            except OSError as exc:
                erros.append(exc)
                continue
            if not stat.S_ISREG(st.st_mode):
                continue
            arquivos += 1
            total += st.st_size
    if erros:
        raise OSError(f"não foi possível ler {raiz}: {erros[0]}")
    return arquivos, total


def comparar(
    nome: str,
    origem: str,
    destino: str,
    vivo: bool = False,
    excluidos: list[str] | None = None,
) -> dict[str, object]:
    arq_o, bytes_o = medir(origem, excluidos)
    arq_d, bytes_d = medir(destino, excluidos)
    # A cópia é fria e roda SEM `--delete`: se um arquivo saiu da origem, ele
    # continua no destino de propósito (medido em 06/12 em OmegaDrakon-backups,
    # que foi reduzido depois da cópia: 12 arquivos lá, 4 cá). Sobra no destino
    # não é falha; FALTA é — significa que o rsync não terminou.
    if arq_d < arq_o or bytes_d < bytes_o:
        # Fonte viva pode estar à frente do retrato: aí faltar é esperado.
        ok = vivo
        situacao = "viva" if vivo else "divergencia"
    elif arq_d > arq_o or bytes_d > bytes_o:
        ok = True
        situacao = "sobra"
    else:
        ok = True
        situacao = "ok"
    return {
        "pasta": nome,
        "origem": origem,
        "destino": destino,
        "arq_origem": arq_o,
        "arq_destino": arq_d,
        "bytes_origem": bytes_o,
        "bytes_destino": bytes_d,
        "viva": vivo,
        "ok": ok,
        "situacao": situacao,
    }


def texto_tabela(resultados: list[dict[str, object]]) -> str:
    largura = max([len("pasta")] + [len(str(r["pasta"])) for r in resultados])
    linhas = [
        f"{'pasta'.ljust(largura)}  {'arq_orig':>9} {'arq_dest':>9} "
        f"{'bytes_orig':>14} {'bytes_dest':>14}  situacao",
    ]
    for r in resultados:
        linhas.append(
            f"{str(r['pasta']).ljust(largura)}  {r['arq_origem']:>9} "
            f"{r['arq_destino']:>9} {r['bytes_origem']:>14} "
            f"{r['bytes_destino']:>14}  {r['situacao']}"
        )
    return "\n".join(linhas)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--origem-base", required=True, help="raiz da origem (ex.: /src)")
    ap.add_argument("--destino-base", required=True, help="raiz do backup na HD")
    ap.add_argument("--pares", default=str(_pares_padrao()),
                    help="manifesto nome=subcaminho")
    ap.add_argument("--excluir", default=str(_pares_padrao().with_name("excluir.txt")),
                    help="padrões que não entram na conta (padrão: excluir.txt ao lado)")
    ap.add_argument("--json", action="store_true", help="saída em JSON")
    args = ap.parse_args(argv)

    try:
        pares = ler_pares(Path(args.pares))
    except (OSError, ValueError) as exc:
        print(f"ERRO no manifesto: {exc}", file=sys.stderr)
        return 2
    if not pares:
        print("ERRO: manifesto sem nenhum par", file=sys.stderr)
        return 2
    if not os.path.isdir(args.origem_base):
        print(f"ERRO: origem inexistente: {args.origem_base}", file=sys.stderr)
        return 2
    excluidos = ler_excluidos(args.excluir)

    try:
        resultados = [
            comparar(
                nome,
                os.path.join(args.origem_base, sub),
                os.path.join(args.destino_base, nome),
                vivo=nome in FONTES_VIVAS,
                excluidos=excluidos,
            )
            for nome, sub in pares
        ]
    except OSError as exc:
        print(f"ERRO de leitura: {exc}", file=sys.stderr)
        return 2
    # Origem que sumiu do servidor é erro de leitura, não "backup divergente".
    for (nome, sub), r in zip(pares, resultados):
        if not os.path.isdir(os.path.join(args.origem_base, sub)):
            print(f"ERRO: origem ausente para {nome}: {r['origem']}", file=sys.stderr)
            return 2

    if args.json:
        import json

        print(json.dumps(resultados, ensure_ascii=False, indent=2))
    else:
        print(texto_tabela(resultados))

    divergentes = [r["pasta"] for r in resultados if not r["ok"]]
    if divergentes:
        print(
            "DIVERGENCIA: " + ", ".join(str(d) for d in divergentes),
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
