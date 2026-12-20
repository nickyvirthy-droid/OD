#!/usr/bin/env python3
"""Backup do que é muito importante do servidor para o Raspberry Pi (od-pi).

Pedido do dono (20/12/2026): guardar no Pi as coisas mais importantes do
servidor, como as senhas do `.env`. O Pi é um aparelho separado (segundo nó):
se o disco do servidor morrer ou o servidor for perdido, o essencial fica lá.

O que é copiado (cada um em sua pasta, 600/700, no Pi):

  ~/backups/od/env/        .env do servidor (todas as senhas/chaves)
  ~/backups/od/chaves/     ~/.ssh/id_ed25519 e .pub (acesso por chave)
  ~/backups/od/pg_dumps/   o pg_dump diário mais recente (data/pg_dumps)

Como: SSH por chave (servidor -> od@192.168.0.210, com fallback no Wi-Fi
192.168.0.211), conteúdo pelo STDIN (nunca aparece em linha de comando) e
conferência de sha256 no Pi. Rotação: 14 `.env`, 3 dumps, 2 cópias de chave.
Estado em data/backup_para_pi_state.json. Sem git e sem segredo em log.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DESTINO = "/home/od/backups/od"
IPS = ("192.168.0.210", "192.168.0.211")
ESTADO = RAIZ / "data" / "backup_para_pi_state.json"
MANTER_ENV = 14
MANTER_DUMP = 3
MANTER_CHAVE = 2
SSH_OPCOES = [
    "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8",
    "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
]


def _ssh(ip: str, comando: str, entrada: bytes | None = None, timeout: int = 120):
    return subprocess.run(
        ["ssh", *SSH_OPCOES, f"od@{ip}", comando],
        input=entrada, capture_output=True, timeout=timeout,
    )


def escolher_ip(ips=IPS) -> str | None:
    for ip in ips:
        r = _ssh(ip, "true", timeout=15)
        if r.returncode == 0:
            return ip
    return None


def sha256_bytes(dados: bytes) -> str:
    return hashlib.sha256(dados).hexdigest()


def enviar(ip: str, pasta: str, nome: str, dados: bytes, manter: int) -> tuple[bool, str]:
    """Envia `dados` para ~/backups/od/<pasta>/<nome>; confere sha256; rotaciona."""
    alvo = f"{DESTINO}/{pasta}"
    remoto = f"{alvo}/{nome}"
    digital = sha256_bytes(dados)
    comando = (
        f"umask 077; mkdir -p {alvo} && chmod 700 {DESTINO} {alvo} && "
        f"cat > {remoto}.tmp && mv {remoto}.tmp {remoto} && "
        f"sha256sum {remoto} | cut -d' ' -f1"
    )
    r = _ssh(ip, comando, entrada=dados)
    if r.returncode != 0:
        return False, f"envio falhou: {r.stderr.decode('utf-8', 'replace')[:200]}"
    recebido = r.stdout.decode("utf-8", "replace").strip().splitlines()[-1] if r.stdout.strip() else ""
    if recebido != digital:
        return False, f"sha256 diferente (local {digital[:12]} remoto {recebido[:12]})"
    _ssh(ip, f"cd {alvo} && ls -1t {nome}.* 2>/dev/null | tail -n +{manter + 1} | xargs -r rm -f")
    return True, digital


def coletar_ultimo_dump() -> Path | None:
    dumps = sorted((RAIZ / "data" / "pg_dumps").glob("od-*.sql.gz"))
    return dumps[-1] if dumps else None


def rodar(agora: datetime | None = None) -> dict:
    agora = agora or datetime.now()
    carimbo = agora.strftime("%Y%m%d-%H%M%S")
    resumo: dict = {"quando": agora.isoformat(timespec="seconds"), "ip": None, "itens": {}, "ok": True}
    ip = escolher_ip()
    resumo["ip"] = ip
    if not ip:
        resumo["ok"] = False
        resumo["erro"] = "pi inacessivel por ssh em .210 e .211"
        _gravar_estado(resumo)
        return resumo

    itens: list[tuple[str, str, Path]] = []
    env = RAIZ / ".env"
    if env.exists():
        itens.append(("env", f"env-{carimbo}", env))
    for nome in ("id_ed25519", "id_ed25519.pub"):
        chave = Path.home() / ".ssh" / nome
        if chave.exists():
            sufixo = ".pub" if nome.endswith(".pub") else ""
            itens.append(("chaves", f"{nome}-{carimbo.replace('-', '')}{sufixo}", chave))
    dump = coletar_ultimo_dump()
    if dump:
        itens.append(("pg_dumps", dump.name, dump))

    limites = {"env": MANTER_ENV, "chaves": MANTER_CHAVE, "pg_dumps": MANTER_DUMP}
    anterior = _ler_estado_anterior().get("itens", {})
    # Por pasta: hashes já enviados com o mês em que foram enviados.
    enviados: dict[str, list[tuple[str, str]]] = {}
    for chave_ant, valor in anterior.items():
        if not isinstance(valor, dict) or not valor.get("ok"):
            continue
        pasta_ant = str(chave_ant).split("/", 1)[0]
        sha_ant = str(valor.get("sha256") or valor.get("detalhe") or "")
        mes_ant = str(valor.get("mes") or "")
        if sha_ant:
            enviados.setdefault(pasta_ant, []).append((sha_ant, mes_ant))
    mes_atual = agora.strftime("%Y-%m")
    for pasta, nome, caminho in itens:
        dados = caminho.read_bytes()
        digital = sha256_bytes(dados)
        chave = f"{pasta}/{nome}"
        # Regra do dono (20/12): igual ao já enviado no mesmo mês não repete
        # (nem cria arquivo datado novo); em mês novo vai uma cópia (mensal).
        if (digital, mes_atual) in enviados.get(pasta, []):
            resumo["itens"][chave] = {
                "ok": True, "bytes": len(dados), "detalhe": digital,
                "sha256": digital, "mes": mes_atual, "pulado": True,
            }
            continue
        ok, detalhe = enviar(ip, pasta, nome, dados, limites[pasta])
        resumo["itens"][chave] = {
            "ok": ok, "bytes": len(dados), "detalhe": detalhe,
            "sha256": digital, "mes": mes_atual,
        }
        if ok:
            enviados.setdefault(pasta, []).append((digital, mes_atual))
        else:
            resumo["ok"] = False
    _gravar_estado(resumo)
    return resumo


def _ler_estado_anterior() -> dict:
    try:
        return json.loads(ESTADO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _gravar_estado(resumo: dict) -> None:
    try:
        ESTADO.parent.mkdir(parents=True, exist_ok=True)
        ESTADO.write_text(json.dumps(resumo, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    except OSError as exc:
        print(f"aviso: estado nao gravado: {exc}", flush=True)


def main() -> int:
    resumo = rodar()
    print(json.dumps(resumo, indent=2, ensure_ascii=False))
    return 0 if resumo["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
