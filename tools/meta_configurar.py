#!/usr/bin/env python3
"""Fecha o nº 5 da fila: valida e grava as 3 credenciais da Meta (WhatsApp).

Módulo: tools/meta_configurar.py
Descrição: o lado do servidor da conexão com a Meta está pronto desde
           21/11 (`integrations/meta.py` + rotas `GET/POST /webhook/meta`);
           faltam **três valores que só a Meta emite** e que dependem da
           conta do dono:
               OD_META_TOKEN       (Bearer do Graph — temporary token ou
                                   system user token)
               OD_META_PHONE_ID    (id do número, não o telefone)
               OD_META_APP_SECRET  (assinatura X-Hub-Signature-256)

           Esta ferramenta existe para que o passo do dono seja **um só**
           (escrever os três valores no `txt.txt` ou passar por argumento) e
           para que nada seja gravado sem prova:

             1. **diagnóstico** — o que falta hoje + o que o servidor já
                responde (verificação 200/403, POST 503 sem handler);
             2. **validação** — formato do app secret (32 hex) e chamada real
                ao Graph (`GET /{phone_id}?fields=display_phone_number,
                verified_name`): erro 190 = token inválido/expirado,
                100 = phone_id errado;
             3. **`--aplicar`** — grava as chaves no `.env` (preserva o resto
                do arquivo, modo 600), reinicia o `od-core`, espera o
                `/health` **200 com `X-API-Key`** (o `auth_all` de produção
                barra o `/health` sem chave — defeito medido em 01/01/2027),
                confere no journal a linha `Webhook da Meta (WhatsApp)
                plugado` + o POST deixando de responder 503.

           **Nunca imprime nem loga o valor das chaves** (só máscara com
           comprimento). Nada de rede sem pedido: a validação Graph só roda
           quando há valores para validar.

Uso:
    python3 tools/meta_configurar.py                     # diagnóstico
    python3 tools/meta_configurar.py --de-txt            # lê o txt.txt
    python3 tools/meta_configurar.py --token T --phone-id P --app-secret S
    python3 tools/meta_configurar.py --de-txt --aplicar  # valida e implanta

Depois de implantar, o painel da Meta precisa do webhook apontando para
`https://nicky-server.tail1b1f51.ts.net/webhook/meta` (ver
`docs/META_CONEXAO.md` §8).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Optional

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

ENV = RAIZ / ".env"
TXT = RAIZ / "txt.txt"

#: As três chaves que faltam (a quarta, o verify token, já existe desde 21/11).
CHAVES = ("OD_META_TOKEN", "OD_META_PHONE_ID", "OD_META_APP_SECRET")
CHAVE_VERIFY = "OD_META_VERIFY_TOKEN"
GRAPH_PADRAO = "v21.0"
APP_SECRET_RE = re.compile(r"^[0-9a-f]{32}$", re.IGNORECASE)

#: Alias que o dono pode usar no txt.txt em vez do nome completo da variável.
ALIAS = {
    "token": "OD_META_TOKEN",
    "od_meta_token": "OD_META_TOKEN",
    "phone_id": "OD_META_PHONE_ID",
    "phoneid": "OD_META_PHONE_ID",
    "phone-number-id": "OD_META_PHONE_ID",
    "od_meta_phone_id": "OD_META_PHONE_ID",
    "app_secret": "OD_META_APP_SECRET",
    "appsecret": "OD_META_APP_SECRET",
    "od_meta_app_secret": "OD_META_APP_SECRET",
}

#: Requisição injetável (testes sem rede).
Requisicao = Callable[..., tuple[int, str]]


# ----------------------------------------------------------------- env file
def ler_env(caminho: Optional[Path] = None) -> dict[str, str]:
    """Lê o `.env` em `KEY=valor` (comentários e linhas vazias ignorados)."""
    caminho = caminho or ENV
    valores: dict[str, str] = {}
    if not caminho.exists():
        return valores
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        chave, _, valor = linha.partition("=")
        valores[chave.strip()] = valor.strip().strip('"').strip("'")
    return valores


def gravar_env(atualizacoes: dict[str, str],
               caminho: Optional[Path] = None) -> list[str]:
    """Atualiza/chave por chave no `.env`, preservando o resto do arquivo.

    Linhas já existentes são reescritas no lugar (mesma ordem, mesmos
    comentários); as novas entram no fim. Permissão 600 garantida no final.
    Retorna as chaves tocadas.
    """
    caminho = caminho or ENV
    texto = caminho.read_text(encoding="utf-8") if caminho.exists() else ""
    linhas = texto.splitlines()
    feitas: list[str] = []
    resto = dict(atualizacoes)
    for i, linha in enumerate(linhas):
        bruto = linha.strip()
        if not bruto or bruto.startswith("#") or "=" not in bruto:
            continue
        chave = bruto.partition("=")[0].strip()
        if chave in resto:
            linhas[i] = f"{chave}={resto.pop(chave)}"
            feitas.append(chave)
    if resto:
        if linhas and linhas[-1].strip():
            linhas.append("")
        for chave, valor in resto.items():
            linhas.append(f"{chave}={valor}")
            feitas.append(chave)
    tmp = caminho.with_suffix(caminho.suffix + ".tmp")
    tmp.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    os.chmod(tmp, 0o600)
    os.replace(tmp, caminho)
    return feitas


# --------------------------------------------------------------- segredos
def mascarar(valor: str) -> str:
    """Máscara segura para log/chat: nunca o valor inteiro."""
    if not valor:
        return "(vazio)"
    if len(valor) <= 8:
        return f"{'*' * len(valor)} ({len(valor)} chars)"
    return f"{valor[:4]}…{valor[-4:]} ({len(valor)} chars)"


def segredos_do_texto(texto: str) -> dict[str, str]:
    """Acha as três chaves em texto livre (o `txt.txt` do dono).

    Aceita `OD_META_TOKEN=...`, `token: ...`, `app_secret=...` — o que ele
    escrever. Só o que casar com uma das três chaves é devolvido.
    """
    achados: dict[str, str] = {}
    padrao = re.compile(
        r"(?<![\w-])(" + "|".join(map(re.escape, sorted(ALIAS, key=len, reverse=True)))
        + r")\s*[=:]\s*(\S+)\s*$",
        re.IGNORECASE,
    )
    for linha in texto.splitlines():
        m = padrao.search(linha)
        if not m:
            continue
        chave = ALIAS[m.group(1).lower()]
        valor = m.group(2).strip().strip('"').strip("'")
        if valor and not valor.startswith("("):
            achados[chave] = valor
    return achados


def validar_formato(valores: dict[str, str]) -> list[str]:
    """Erros de formato (sem rede): o app secret da Meta tem 32 hex."""
    erros: list[str] = []
    segredo = valores.get("OD_META_APP_SECRET", "")
    if segredo and not APP_SECRET_RE.match(segredo):
        erros.append(
            "OD_META_APP_SECRET com formato errado: a Meta emite 32 caracteres "
            f"hexadecimais (recebido: {len(segredo)} chars)"
        )
    for chave in CHAVES:
        if valores.get(chave) and any(c.isspace() for c in valores[chave]):
            erros.append(f"{chave} contém espaço — valor provavelmente truncado")
    return erros


# ------------------------------------------------------------ Graph API
def _requisicao_padrao(url: str, headers: dict[str, str], corpo: bytes = b"",
                        metodo: str = "GET", tempo: float = 20.0) -> tuple[int, str]:
    req = urllib.request.Request(url, data=corpo or None, headers=headers,
                                 method=metodo)
    try:
        with urllib.request.urlopen(req, timeout=tempo) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:  # rede fora do ar, DNS, timeout
        return 0, str(e)


def validar_no_graph(token: str, phone_id: str, graph: str = GRAPH_PADRAO,
                     requisicao: Requisicao = _requisicao_padrao) -> dict[str, Any]:
    """Confere token + phone_id no Graph API (chamada real, só leitura).

    Erro 190 → token inválido/expirado; 100 → phone_id errado.
    """
    url = (f"https://graph.facebook.com/{graph}/{phone_id}"
           f"?fields=display_phone_number,verified_name")
    status, corpo = requisicao(url, {"Authorization": f"Bearer {token}"})
    if status == 200:
        try:
            dados = json.loads(corpo)
        except json.JSONDecodeError:
            dados = {}
        return {"ok": True, "status": status,
                "numero": dados.get("display_phone_number", ""),
                "nome": dados.get("verified_name", "")}
    codigo, motivo = 0, corpo[:300]
    try:
        err = json.loads(corpo).get("error", {})
        codigo = int(err.get("code", 0) or 0)
        motivo = err.get("message", motivo)
    except (json.JSONDecodeError, AttributeError, ValueError):
        pass
    legenda = {190: "token inválido ou expirado",
               100: "phone_id errado (ou sem permissão)",
               10: "app em modo test/sem permissão no número"}.get(codigo, "")
    return {"ok": False, "status": status, "codigo": codigo,
            "motivo": motivo, "legenda": legenda}


# ------------------------------------------------------------ diagnóstico
def _post_webhook(host: str, porta: int, requisicao: Requisicao) -> tuple[int, str]:
    url = f"http://{host}:{porta}/webhook/meta"
    return requisicao(url, {"Content-Type": "application/json"},
                      b'{"entry":[]}', metodo="POST")


def diagnosticar(env: dict[str, str], host: str = "127.0.0.1", porta: int = 8000,
                 requisicao: Optional[Requisicao] = None) -> dict[str, Any]:
    """O que falta e o que o servidor já responde agora (sem mexer em nada).

    `requisicao=None` resolve `_requisicao_padrao` em tempo de chamada —
    assim os testes trocam a requisição por uma falsa e NÃO dependem do
    servidor ao vivo (que muda de resposta conforme o nº 5 é implantado:
    503 → 403).
    """
    requisicao = requisicao or _requisicao_padrao
    faltando = [c for c in CHAVES if not env.get(c)]
    verify = env.get(CHAVE_VERIFY, "")
    status_ver, corpo_ver = (0, "")
    if verify:
        url = (f"http://{host}:{porta}/webhook/meta?hub.mode=subscribe"
               f"&hub.verify_token={verify}&hub.challenge=od-diag")
        status_ver, corpo_ver = requisicao(url, {})
    status_post, corpo_post = _post_webhook(host, porta, requisicao)
    if status_post == 503:
        estado_post = "503 meta_indisponivel — handler não plugado (falta credencial)"
    elif status_post == 403:
        estado_post = ("403 meta_assinatura_invalida — handler plugado; falta só "
                       "a assinatura bater (app secret)")
    else:
        estado_post = f"{status_post} {corpo_post[:120]}"
    return {
        "chaves": {c: ("PRESENTE" if env.get(c) else "AUSENTE") for c in CHAVES
                   } | {CHAVE_VERIFY: ("PRESENTE" if verify else "AUSENTE")},
        "faltando": faltando,
        "verificacao": {"status": status_ver,
                        "challenge": corpo_ver.strip() if status_ver == 200 else "",
                        "ok": status_ver == 200 and corpo_ver.strip() == "od-diag"},
        "post": {"status": status_post, "estado": estado_post},
        "pronto": not faltando,
    }


# --------------------------------------------------------------- implantação
def aplicar(valores: dict[str, str], env: dict[str, str], *,
            reiniciar: bool = True, host: str = "127.0.0.1", porta: int = 8000,
            requisicao: Optional[Requisicao] = None,
            caminho_env: Optional[Path] = None,
            rodar: Callable[..., subprocess.CompletedProcess] = subprocess.run,
            dormir: Callable[[float], None] = time.sleep) -> dict[str, Any]:
    """Grava no `.env`, reinicia o `od-core` e prova que o webhook plugou."""
    requisicao = requisicao or _requisicao_padrao
    tocas = gravar_env(valores, caminho_env)
    novo_env = dict(env)
    novo_env.update(valores)
    if not reiniciar:
        return {"ok": True, "gravadas": tocas, "reinicio": False}
    r = rodar(["systemctl", "--user", "restart", "od-core"], capture_output=True,
              text=True, timeout=120)
    if r.returncode != 0:
        return {"ok": False, "gravadas": tocas,
                "erro": f"restart falhou: {(r.stderr or r.stdout).strip()[:300]}"}
    # /health NÃO é isento do auth_all (OD_API_AUTH_ALL liga por padrão em
    # produção): sem X-API-Key ele responde 401 e a prova de saúde falharia
    # mesmo com o servidor perfeito (defeito medido em 01/01/2027 na
    # primeira implantação do nº 5). O OD_API_KEY do .env é a credencial
    # correta — o próprio dono.
    chave_api = (env or {}).get("OD_API_KEY", "")
    headers_saude = {"X-API-Key": chave_api} if chave_api else {}
    saudavel = False
    for _ in range(30):
        dormir(1)
        status, _ = requisicao(f"http://{host}:{porta}/health", headers_saude)
        if status == 200:
            saudavel = True
            break
    journal = rodar(["journalctl", "--user", "-u", "od-core", "--since",
                     "-2min", "--no-pager"], capture_output=True, text=True,
                    timeout=60)
    plugado = "Webhook da Meta (WhatsApp) plugado" in (journal.stdout or "")
    status_post, _ = _post_webhook(host, porta, requisicao)
    falhas: list[str] = []
    if not saudavel:
        falhas.append("health não respondeu 200 em 30 s (sem X-API-Key?)")
    if not plugado:
        falhas.append("log 'Webhook da Meta (WhatsApp) plugado' ausente")
    if status_post != 403:
        falhas.append(f"POST /webhook/meta = {status_post} (esperado 403)")
    return {"ok": not falhas, "gravadas": tocas, "reinicio": True,
            "health_200": saudavel, "log_plugado": plugado,
            "post_status": status_post,
            **({"motivo": "; ".join(falhas)} if falhas else {})}


# --------------------------------------------------------------------- CLI
def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Meta/WhatsApp: validar e gravar as "
                                             "3 credenciais que faltam")
    ap.add_argument("--token", help="OD_META_TOKEN")
    ap.add_argument("--phone-id", help="OD_META_PHONE_ID")
    ap.add_argument("--app-secret", help="OD_META_APP_SECRET")
    ap.add_argument("--de-txt", action="store_true",
                    help="lê os 3 valores do txt.txt (canal do dono)")
    ap.add_argument("--aplicar", action="store_true",
                    help="grava no .env, reinicia o od-core e prova")
    ap.add_argument("--sem-rede", action="store_true",
                    help="pula a validação no Graph API")
    ap.add_argument("--json", action="store_true", help="saída em JSON")
    args = ap.parse_args(argv)

    env = ler_env()
    valores: dict[str, str] = {}
    if args.de_txt:
        if not TXT.exists():
            print("txt.txt não encontrado", file=sys.stderr)
            return 2
        valores.update(segredos_do_texto(TXT.read_text(encoding="utf-8")))
    if args.token:
        valores["OD_META_TOKEN"] = args.token
    if args.phone_id:
        valores["OD_META_PHONE_ID"] = args.phone_id
    if args.app_secret:
        valores["OD_META_APP_SECRET"] = args.app_secret

    relatorio: dict[str, Any] = {"diagnostico": diagnosticar(env)}
    erros = validar_formato(valores)
    if valores and not args.sem_rede and not erros:
        relatorio["graph"] = validar_no_graph(
            valores.get("OD_META_TOKEN", env.get("OD_META_TOKEN", "")),
            valores.get("OD_META_PHONE_ID", env.get("OD_META_PHONE_ID", "")),
            env.get("OD_META_GRAPH_VERSION", GRAPH_PADRAO))
        if not relatorio["graph"]["ok"]:
            erros.append(
                f"Graph API recusou: {relatorio['graph'].get('legenda') or 'erro'} "
                f"(código {relatorio['graph'].get('codigo')}, HTTP "
                f"{relatorio['graph'].get('status')}) — "
                f"{str(relatorio['graph'].get('motivo'))[:200]}")
    elif valores and args.sem_rede:
        relatorio["graph"] = {"ok": None, "motivo": "validação pulada (--sem-rede)"}

    if valores:
        relatorio["recebidas"] = {c: mascarar(valores[c]) for c in valores}
        relatorio["faltando_depois"] = [c for c in CHAVES
                                        if not (valores.get(c) or env.get(c))]
    relatorio["erros"] = erros

    if args.aplicar and valores and not erros and not relatorio.get("faltando_depois"):
        relatorio["implantacao"] = aplicar(valores, env)
    elif args.aplicar:
        relatorio["implantacao"] = {
            "ok": False,
            "motivo": "nada implantado: faltam chaves ou há erro de validação",
        }

    if args.json:
        print(json.dumps(relatorio, ensure_ascii=False, indent=2))
    else:
        _imprimir(relatorio)
    if erros or relatorio.get("implantacao", {}).get("ok") is False:
        return 1
    return 0


def _imprimir(rel: dict[str, Any]) -> None:
    d = rel["diagnostico"]
    print("== Estado atual (nada alterado) ==")
    for chave, estado in d["chaves"].items():
        print(f"  {chave:<24} {estado}")
    print(f"  verificação do webhook: "
          f"{'200 challenge OK' if d['verificacao']['ok'] else d['verificacao']['status']}")
    print(f"  POST /webhook/meta:     {d['post']['estado']}")
    if "recebidas" in rel:
        print("\n== Valores recebidos (mascarados) ==")
        for chave, mask in rel["recebidas"].items():
            print(f"  {chave:<24} {mask}")
        print(f"  faltando depois: {', '.join(rel['faltando_depois']) or 'nenhuma'}")
    if "graph" in rel:
        g = rel["graph"]
        if g.get("ok") is True:
            print(f"\n== Graph API: OK — número {g.get('numero') or '?'} "
                  f"({g.get('nome') or 'sem nome'}) ==")
        elif g.get("ok") is None:
            print(f"\n== Graph API: {g.get('motivo')} ==")
        else:
            print(f"\n== Graph API: RECUSOU — {g.get('legenda') or 'erro'} "
                  f"(código {g.get('codigo')}) ==")
    for erro in rel.get("erros", []):
        print(f"\nERRO: {erro}")
    imp = rel.get("implantacao")
    if imp:
        if imp.get("ok"):
            print(f"\n== Implantado: {', '.join(imp['gravadas'])} · "
                  f"health 200 · log 'Webhook da Meta (WhatsApp) plugado' · "
                  f"POST {imp['post_status']} (assinatura) ==")
        else:
            detalhe = (imp.get("motivo") or imp.get("erro")
                       or "prova incompleta")
            print(f"\n== NÃO implantado: {detalhe} ==")
    if not rel.get("recebidas") and not rel.get("erros"):
        print("\nNada a validar: passe os 3 valores (--de-txt ou --token/--phone-id/"
              "--app-secret). Depois --aplicar grava, reinicia e prova.")


if __name__ == "__main__":
    raise SystemExit(main())
