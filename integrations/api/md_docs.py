"""Documentos Markdown do projeto como páginas HTML (área do dono).

Rotas do servidor (em `integrations/api/server.py`):
  - GET /legado/docs            → índice dos .md do projeto
  - GET /legado/md/{file}       → um .md renderizado como página

As duas passam pelo gate de DONO (`_dono_gate`): só a conta
`OD_OWNER_USERNAME` abre. Este módulo é puro e sem dependência externa:
  - `listar_markdowns` lista os .md das pastas allowlist;
  - `resolver_markdown` resolve o caminho sem escapar da raiz do projeto;
  - `render_markdown` converte um subconjunto de Markdown (o usado nos
    docs do projeto: títulos, listas, tabelas, cercas de código, citações,
    negrito/itálico/código/links) em HTML já escapado;
  - `pagina_indice` e `pagina_documento` montam o HTML com od.css e o
    menu do painel (`/site/admin.js`), sem cor fixa (variáveis do tema).
Interface Viva: Nicky Virthy
Arquiteto: Alex Projeti
"""

from __future__ import annotations

import html
import re
import threading
from pathlib import Path
from typing import Any
from urllib.parse import quote

#: Pastas cujos .md entram no visualizador (qualquer .md na raiz do
#: projeto também entra). Fora daqui nunca é lido, mesmo com gate de dono.
MD_DIRS: tuple[str, ...] = (
    "docs", "iniciar", "conhecimento", "knowledge", "agents", "app",
    "evals", "runtime", "site_admin", "site", "tools",
)

# ---------------------------------------------------------------------------
# Escape e Markdown inline
# ---------------------------------------------------------------------------

def _esc(texto: str) -> str:
    return html.escape(texto, quote=False)


def _attr(texto: str) -> str:
    return html.escape(texto, quote=True)


_INLINE_CODE_RE = re.compile(r"(`+)(.+?)\1", re.S)
_LINK_RE = re.compile(r"(!?)\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
_AUTOLINK_RE = re.compile(r"<(https?://[^>\s]+)>")
_BOLD_RE1 = re.compile(r"\*\*(.+?)\*\*", re.S)
_BOLD_RE2 = re.compile(r"(?<![\w_])__(.+?)__(?![\w_])", re.S)
_STRIKE_RE = re.compile(r"~~(.+?)~~", re.S)
_ITALIC_RE1 = re.compile(r"(?<!\*)\*([^*\n]+)\*(?!\*)")
_ITALIC_RE2 = re.compile(r"(?<![\w_])_([^_\n]+)_(?![\w_])")
_TOKEN_RE = re.compile(r"\x00M(\d+)\x00")


def _url_segura(url: str) -> bool:
    """Só http(s), mailto, âncora ou caminho relativo — nada de javascript:."""
    u = url.strip()
    if not u:
        return False
    if u.startswith(("#", "/", "http://", "https://", "mailto:")):
        return True
    return ":" not in u.split("/")[0]


def _inline(texto: str) -> str:
    """Markdown inline → HTML escapado (código, links, negrito etc.)."""
    tokens: list[str] = []

    def guardar(frag: str) -> str:
        tokens.append(frag)
        return f"\x00M{len(tokens) - 1}\x00"

    # 1) Código inline primeiro (o conteúdo dele não vira negrito/link).
    partes: list[str] = []
    pos = 0
    for m in _INLINE_CODE_RE.finditer(texto):
        partes.append(texto[pos:m.start()])
        partes.append(guardar("<code>" + _esc(m.group(2).strip()) + "</code>"))
        pos = m.end()
    partes.append(texto[pos:])
    s = "".join(partes)

    # 2) Links, imagens e autolinks (URL validada antes de virar href).
    def _link(m: re.Match[str]) -> str:
        bang, rotulo, url = m.group(1), m.group(2), m.group(3)
        if not _url_segura(url):
            return rotulo
        if bang:
            return guardar(
                f'<img src="{_attr(url)}" alt="{_attr(rotulo)}" loading="lazy">'
            )
        return guardar(f'<a href="{_attr(url)}">{_inline(rotulo)}</a>')

    s = _LINK_RE.sub(_link, s)
    s = _AUTOLINK_RE.sub(
        lambda m: guardar(
            f'<a href="{_attr(m.group(1))}">{_esc(m.group(1))}</a>'
        ),
        s,
    )

    # 3) Escapa o resto e aplica a ênfase.
    s = _esc(s)
    s = _BOLD_RE1.sub(r"<strong>\1</strong>", s)
    s = _BOLD_RE2.sub(r"<strong>\1</strong>", s)
    s = _STRIKE_RE.sub(r"<del>\1</del>", s)
    s = _ITALIC_RE1.sub(r"<em>\1</em>", s)
    s = _ITALIC_RE2.sub(r"<em>\1</em>", s)
    s = s.replace("\n", " ")

    # 4) Devolve os trechos guardados (algumas rodadas: link com código).
    for _ in range(6):
        novo = _TOKEN_RE.sub(lambda m: tokens[int(m.group(1))], s)
        if novo == s:
            break
        s = novo
    return s


# ---------------------------------------------------------------------------
# Blocos do Markdown
# ---------------------------------------------------------------------------

_FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})\s*([\w+-]*)\s*$")
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_HR_RE = re.compile(r"^\s{0,3}([-*_])(?:\s*\1){2,}\s*$")
_LIST_RE = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$")
_QUOTE_RE = re.compile(r"^\s{0,3}>\s?(.*)$")
_SLUG_RE = re.compile(r"[^a-z0-9]+")


def _slug(texto: str) -> str:
    plano = re.sub(r"[*_`~\[\]()!#]", "", texto).lower()
    return _SLUG_RE.sub("-", plano).strip("-") or "secao"


def _separador_tabela(linha: str) -> bool:
    if "|" not in linha:
        return False
    celulas = [c.strip() for c in linha.strip().strip("|").split("|")]
    return bool(celulas) and all(
        re.fullmatch(r":?-{2,}:?", c) for c in celulas
    )


def _celulas_tabela(linha: str) -> list[str]:
    linha = linha.strip()
    if linha.startswith("|"):
        linha = linha[1:]
    if linha.endswith("|"):
        linha = linha[:-1]
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", linha)]


def _render_lista(linhas: list[str], i: int) -> tuple[str, int]:
    """Renderiza uma lista (com sublistas por indentação) de linhas[i]."""
    m0 = _LIST_RE.match(linhas[i])
    assert m0 is not None
    indent = len(m0.group(1))
    ordenada = m0.group(2)[0].isdigit()
    tag = "ol" if ordenada else "ul"
    itens: list[dict[str, Any]] = []
    n = len(linhas)
    while i < n:
        linha = linhas[i]
        if not linha.strip():
            j = i
            while j < n and not linhas[j].strip():
                j += 1
            if j < n:
                nm = _LIST_RE.match(linhas[j])
                if nm and len(nm.group(1)) == indent:
                    i = j
                    continue
            break
        m = _LIST_RE.match(linha)
        if m:
            ind = len(m.group(1))
            if ind < indent:
                break
            if ind == indent:
                itens.append({"texto": [m.group(3)], "filhos": []})
                i += 1
                continue
            # sublista (indentação maior) pertence ao item anterior
            if not itens:
                break
            sub, i = _render_lista(linhas, i)
            itens[-1]["filhos"].append(sub)
            continue
        # continuação do item (linha indentada ou preguiçosa)
        if itens and not _HEADING_RE.match(linha) and not _HR_RE.match(linha) \
                and not _FENCE_RE.match(linha) and not _QUOTE_RE.match(linha):
            itens[-1]["texto"].append(linha.strip())
            i += 1
            continue
        break
    saida = [f"<{tag}>"]
    for it in itens:
        texto = " ".join(t for t in it["texto"] if t)
        if ordenada:
            texto = re.sub(r"^(\d+)[.)]\s+", "", texto)
        # tarefa GFM: "- [ ]" / "- [x]"
        texto = re.sub(r"^\[ \]\s+", "☐ ", texto)
        texto = re.sub(r"^\[[xX]\]\s+", "☑ ", texto)
        saida.append(
            "<li>" + _inline(texto) + "".join(it["filhos"]) + "</li>"
        )
    saida.append(f"</{tag}>")
    return "".join(saida), i


def render_markdown(texto: str) -> str:
    """Markdown do projeto → HTML (todo texto do arquivo passa por escape)."""
    linhas = texto.replace("\r\n", "\n").replace("\r", "\n").replace("\t", "    ").split("\n")
    n = len(linhas)
    # remove cercas de código que estejam dentro de bloco de código? Não:
    # o laço abaixo consome a cerca inteira de uma vez.
    saida: list[str] = []
    slugs: set[str] = set()
    i = 0
    while i < n:
        linha = linhas[i]
        if not linha.strip():
            i += 1
            continue
        m = _FENCE_RE.match(linha)
        if m:
            cerca = m.group(1)
            lang = m.group(2)
            i += 1
            corpo: list[str] = []
            while i < n:
                fecha = _FENCE_RE.match(linhas[i])
                if fecha and fecha.group(1)[0] == cerca[0] \
                        and len(fecha.group(1)) >= len(cerca) \
                        and not fecha.group(2):
                    i += 1
                    break
                corpo.append(linhas[i])
                i += 1
            classe = f' class="lang-{lang}"' if lang else ""
            saida.append(
                f"<pre><code{classe}>" + _esc("\n".join(corpo)) + "</code></pre>"
            )
            continue
        m = _HEADING_RE.match(linha)
        if m:
            nivel = len(m.group(1))
            conteudo = m.group(2).strip()
            base = _slug(conteudo)
            ident = base
            k = 2
            while ident in slugs:
                ident = f"{base}-{k}"
                k += 1
            slugs.add(ident)
            saida.append(f'<h{nivel} id="{_attr(ident)}">{_inline(conteudo)}</h{nivel}>')
            i += 1
            continue
        if _HR_RE.match(linha):
            saida.append("<hr>")
            i += 1
            continue
        if _QUOTE_RE.match(linha):
            bloco: list[str] = []
            while i < n and _QUOTE_RE.match(linhas[i]):
                bloco.append(_QUOTE_RE.match(linhas[i]).group(1))  # type: ignore[union-attr]
                i += 1
            saida.append("<blockquote>" + render_markdown("\n".join(bloco)) + "</blockquote>")
            continue
        # Tabela GFM: cabeçalho + linha separadora
        if "|" in linha and i + 1 < n:
            if _separador_tabela(linhas[i + 1]):
                cabecalho = _celulas_tabela(linha)
                i += 2
                linhas_tab: list[list[str]] = []
                while i < n and linhas[i].strip() and "|" in linhas[i]:
                    linhas_tab.append(_celulas_tabela(linhas[i]))
                    i += 1
                saida.append("<table><thead><tr>")
                for c in cabecalho:
                    saida.append(f"<th>{_inline(c)}</th>")
                saida.append("</tr></thead><tbody>")
                for row in linhas_tab:
                    saida.append("<tr>")
                    for c in range(len(cabecalho)):
                        valor = row[c] if c < len(row) else ""
                        saida.append(f"<td>{_inline(valor)}</td>")
                    saida.append("</tr>")
                saida.append("</tbody></table>")
                continue
        m = _LIST_RE.match(linha)
        if m:
            html_lista, i = _render_lista(linhas, i)
            saida.append(html_lista)
            continue
        # Parágrafo: junta linhas até encontrar bloco novo ou linha em branco.
        par: list[str] = []
        while i < n:
            atual = linhas[i]
            if not atual.strip():
                break
            if par and (
                _FENCE_RE.match(atual)
                or _HEADING_RE.match(atual)
                or _HR_RE.match(atual)
                or _QUOTE_RE.match(atual)
                or _LIST_RE.match(atual)
                or (
                    "|" in atual and i + 1 < n
                    and _separador_tabela(linhas[i + 1])
                )
            ):
                break
            duro = atual.endswith("  ") or atual.rstrip().endswith("\\")
            limpo = atual.strip()
            if limpo.endswith("\\"):
                limpo = limpo[:-1].rstrip()
            par.append((limpo + "\x01") if duro and i + 1 < n else limpo)
            i += 1
        corpo_par = " ".join(p for p in par if p)
        saida.append(
            "<p>" + _inline(corpo_par).replace("\x01", "<br>") + "</p>"
        )
    return "\n".join(saida)


# ---------------------------------------------------------------------------
# Arquivos: lista e resolução segura
# ---------------------------------------------------------------------------

def _titulo_do_md(caminho: Path) -> str:
    try:
        with caminho.open("r", encoding="utf-8", errors="replace") as fh:
            for _ in range(12):
                linha = fh.readline()
                if not linha:
                    break
                m = _HEADING_RE.match(linha.strip())
                if m:
                    titulo = re.sub(r"[*_`~]", "", m.group(2)).strip()
                    if titulo:
                        return titulo[:120]
    except OSError:
        pass
    return caminho.stem


def listar_markdowns(root: Path) -> list[dict[str, Any]]:
    """Lista os .md permitidos, ordenados por grupo e caminho."""
    base = root.resolve()
    itens: list[dict[str, Any]] = []
    vistos: set[str] = set()
    for ordem, grupo in enumerate(MD_DIRS):
        pasta = base / grupo
        if not pasta.is_dir():
            continue
        for p in sorted(pasta.rglob("*.md")):
            try:
                alvo = p.resolve()
                rel = alvo.relative_to(base).as_posix()
            except ValueError:
                continue
            if not alvo.is_file() or rel in vistos:
                continue
            if any(parte.startswith(".") for parte in alvo.relative_to(base).parts):
                continue
            vistos.add(rel)
            stat = alvo.stat()
            itens.append({
                "rel": rel,
                "grupo": grupo,
                "ordem": ordem,
                "titulo": _titulo_do_md(alvo),
                "nome": alvo.name,
                "bytes": stat.st_size,
            })
    for p in sorted(base.glob("*.md")):
        alvo = p.resolve()
        if not alvo.is_file() or alvo.parent != base:
            continue
        rel = p.name
        if rel in vistos:
            continue
        vistos.add(rel)
        stat = alvo.stat()
        itens.append({
            "rel": rel,
            "grupo": "raiz",
            "ordem": len(MD_DIRS),
            "titulo": _titulo_do_md(alvo),
            "nome": alvo.name,
            "bytes": stat.st_size,
        })
    itens.sort(key=lambda it: (it["ordem"], it["rel"]))
    return itens


def resolver_markdown(root: Path, rel: str) -> Path:
    """Resolve `rel` para um .md dentro das pastas allowlist.

    Lança ValueError (caminho inválido/fora da allowlist) ou
    FileNotFoundError (arquivo inexistente). Nunca sai da raiz do projeto.
    """
    rel = (rel or "").strip().replace("\\", "/").rstrip("/").lstrip("/")
    if not rel or "\x00" in rel:
        raise ValueError("caminho vazio")
    partes = [p for p in rel.split("/") if p not in ("", ".")]
    if not partes or any(p == ".." or p.startswith(".") for p in partes):
        raise ValueError("caminho invalido")
    base = root.resolve()
    alvo = (base / Path(*partes)).resolve()
    if not alvo.is_relative_to(base):
        raise ValueError("fora do projeto")
    rel_real = alvo.relative_to(base).as_posix()
    if alvo.suffix.lower() != ".md" or not alvo.is_file():
        raise FileNotFoundError(rel)
    if "/" in rel_real and rel_real.split("/")[0] not in MD_DIRS:
        raise ValueError("grupo nao permitido")
    return alvo


# ---------------------------------------------------------------------------
# Páginas HTML (od.css + menu do painel, sem cor fixa)
# ---------------------------------------------------------------------------

_CSS_PAGINA = """
  body { font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
         -webkit-font-smoothing: antialiased; line-height: 1.65; }
  main.wrap { max-width: 1020px; padding: 130px 24px 70px; }
  .md-topo { display: flex; flex-wrap: wrap; align-items: center; gap: 14px;
             margin-bottom: 14px; font-size: .9rem; }
  .md-topo a { color: var(--azul); text-decoration: none; font-weight: 600; }
  .md-topo a:hover { text-decoration: underline; }
  .md-caminho { color: var(--muted); font-size: .8rem; margin-left: auto;
                overflow-wrap: anywhere; }
  .md-doc { background: var(--bg2); border: 1px solid var(--border);
            border-radius: 12px; padding: 26px; overflow-wrap: anywhere; }
  .md-doc h1 { font-size: clamp(1.3rem, 3vw, 1.7rem); letter-spacing: .04em;
               color: var(--texto); margin: 0 0 14px; }
  .md-doc h2 { font-size: 1.1rem; letter-spacing: .06em; text-transform: none;
               color: var(--azul); margin: 26px 0 10px; padding-bottom: 6px;
               border-bottom: 1px solid var(--border); }
  .md-doc h3 { font-size: 1rem; color: var(--texto); margin: 20px 0 8px; }
  .md-doc h4, .md-doc h5, .md-doc h6 { font-size: .92rem; color: var(--muted);
               margin: 16px 0 6px; }
  .md-doc p, .md-doc ul, .md-doc ol, .md-doc blockquote, .md-doc pre,
  .md-doc table { margin: 10px 0; }
  .md-doc ul, .md-doc ol { margin-left: 1.3rem; }
  .md-doc li { margin: 4px 0; }
  .md-doc a { color: var(--azul); text-decoration: none; }
  .md-doc a:hover { text-decoration: underline; }
  .md-doc code { background: var(--bg3); color: var(--azul); padding: 2px 6px;
                 border-radius: 4px; font-size: .85em; }
  .md-doc pre { background: var(--bg3); border: 1px solid var(--border);
                border-radius: 8px; padding: 14px; overflow-x: auto;
                font-size: .8rem; line-height: 1.5; }
  .md-doc pre code { background: none; padding: 0; color: var(--texto); }
  .md-doc blockquote { border-left: 3px solid var(--azul); padding: 6px 14px;
                       background: var(--bg3); color: var(--muted);
                       border-radius: 0 8px 8px 0; }
  .md-doc hr { border: 0; border-top: 1px solid var(--border); margin: 18px 0; }
  .md-doc img { max-width: 100%; }
  .md-doc table { display: block; max-width: 100%; overflow-x: auto;
                  border-collapse: collapse; font-size: .85rem; }
  .md-doc th, .md-doc td { text-align: left; padding: 8px 10px;
                           border: 1px solid var(--border); vertical-align: top; }
  .md-doc th { background: var(--bg3); color: var(--muted); font-weight: 600; }
  .md-nota { color: var(--muted); font-size: .85rem; margin: 6px 0 18px; }
  .md-grupo { margin: 18px 0; background: var(--bg2);
              border: 1px solid var(--border); border-radius: 12px; padding: 18px; }
  .md-grupo h2 { font-size: 1rem; color: var(--azul); margin: 0 0 10px;
                 letter-spacing: .05em; text-transform: none; }
  .md-grupo h2 span { color: var(--muted); font-size: .75rem; font-weight: 400;
                      margin-left: 8px; }
  .md-lista { list-style: none; margin: 0; padding: 0; }
  .md-lista li { display: flex; flex-wrap: wrap; align-items: baseline;
                 gap: 8px; padding: 7px 0; border-bottom: 1px solid var(--border); }
  .md-lista li:last-child { border-bottom: 0; }
  .md-lista a { color: var(--texto); font-weight: 600; text-decoration: none; }
  .md-lista a:hover { color: var(--azul); }
  .md-lista .md-rel { color: var(--muted); font-size: .78rem; }
  .md-lista .md-tam { color: var(--muted); font-size: .72rem; margin-left: auto; }
"""

_NAV = (
    '<nav><div class="wrap">'
    '<a class="brand" href="/site">'
    '<img src="/site/simbolo_minimo.png" alt="OD"> OMEGA DRAKON</a>'
    "</div></nav>"
)


def _pagina(titulo: str, corpo: str) -> str:
    return (
        "<!doctype html>\n"
        '<html lang="pt-BR">\n<head>\n'
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        '<meta name="robots" content="noindex">\n'
        f"<title>{_esc(titulo)} — Omega Drakon</title>\n"
        '<link rel="icon" href="/site/favicon.png">\n'
        '<link rel="stylesheet" href="/site/od.css">\n'
        f"<style>{_CSS_PAGINA}</style>\n"
        "</head>\n<body>\n"
        + _NAV
        + '\n<main class="wrap">\n'
        + corpo
        + "\n</main>\n"
        '<script src="/site/admin.js"></script>\n'
        "</body>\n</html>\n"
    )


def _kb(tamanho: int) -> str:
    if tamanho >= 1024 * 1024:
        return f"{tamanho / (1024 * 1024):.1f} MB"
    if tamanho >= 1024:
        return f"{tamanho / 1024:.0f} KB"
    return f"{tamanho} B"


def pagina_indice(itens: list[dict[str, Any]]) -> str:
    grupos: dict[str, list[dict[str, Any]]] = {}
    for it in itens:
        grupos.setdefault(it["grupo"], []).append(it)
    partes = [
        "<h1>Documentos MD do projeto</h1>",
        '<p class="md-nota">Só a conta do dono abre estas páginas. '
        'Clique em um documento para ler aqui mesmo, formatado. '
        '<a href="/legado">Voltar ao Legado</a></p>',
    ]
    for grupo, lista in grupos.items():
        partes.append('<section class="md-grupo">')
        partes.append(
            f"<h2>{_esc(grupo)}<span>{len(lista)} arquivo(s)</span></h2>"
        )
        partes.append('<ul class="md-lista">')
        for it in lista:
            href = "/legado/md/" + quote(it["rel"], safe="/")
            partes.append(
                "<li>"
                f'<a href="{_attr(href)}">{_esc(it["titulo"])}</a>'
                f'<span class="md-rel">{_esc(it["rel"])}</span>'
                f'<span class="md-tam">{_kb(int(it["bytes"]))}</span>'
                "</li>"
            )
        partes.append("</ul></section>")
    return _pagina("Documentos MD", "\n".join(partes))


def pagina_documento(rel: str, corpo_html: str) -> str:
    topo = (
        '<div class="md-topo">'
        '<a href="/legado/docs">← Todos os documentos MD</a>'
        '<a href="/legado">Legado</a>'
        f'<span class="md-caminho">{_esc(rel)}</span>'
        "</div>"
    )
    return _pagina(
        rel,
        topo + '\n<article class="md-doc">\n' + corpo_html + "\n</article>",
    )


# Cache pequeno por (caminho, mtime_ns, tamanho) — abrir o CHANGELOG de
# novo não re-renderiza 1 MB de cada vez.
_CACHE: dict[tuple[str, int, int], str] = {}
_CACHE_LOCK = threading.Lock()
_CACHE_MAX = 6


def documento_html(alvo: Path, rel: str) -> str:
    stat = alvo.stat()
    chave = (str(alvo), stat.st_mtime_ns, stat.st_size)
    with _CACHE_LOCK:
        pronto = _CACHE.get(chave)
    if pronto is None:
        texto = alvo.read_text(encoding="utf-8", errors="replace")
        pronto = render_markdown(texto)
        with _CACHE_LOCK:
            if len(_CACHE) >= _CACHE_MAX:
                _CACHE.pop(next(iter(_CACHE)))
            _CACHE[chave] = pronto
    return pagina_documento(rel, pronto)
