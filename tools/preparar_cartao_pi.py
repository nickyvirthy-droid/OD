#!/usr/bin/env python3
"""OMEGA DRAKON • TOOLS
Ferramenta: tools/preparar_cartao_pi.py — grava o cartão microSD do segundo nó
(Raspberry Pi 3 Model B) com o Raspberry Pi OS Lite 64-bit e deixa o cartão
pronto para o primeiro boot sem monitor/teclado (SSH ligado + usuário padrão OD).

Preparado em 19/12/2026 (pedido do dono: *"assim que chegar em casa plugo o
cartão no servidor usando um leitor usb, já pode deixar tudo preparado para a
formatação e instalação do sistema"*).

Uso:
  python3 tools/preparar_cartao_pi.py --listar
      Lista os discos USB candidatos (nada é alterado).
  python3 tools/preparar_cartao_pi.py --verificar
      Só confere a imagem baixada (sha256 oficial).
  python3 tools/preparar_cartao_pi.py --gravar /dev/sdX
      Grava a imagem no cartão (APAGA o cartão), cria o SSH e o usuário.

Segurança:
  - o alvo precisa ser um disco USB (TRAN=usb), nunca o disco do sistema;
  - o alvo precisa ter pelo menos o tamanho do arquivo de imagem (3,12 GB);
  - partições montadas do alvo são desmontadas antes de gravar;
  - exige digitar o caminho do dispositivo para confirmar.

Usuário/senha do Pi (regra 28 — credencial padrão da OD): usuário `od`, senha
= OD_SENHA_PADRAO, lida do `.env` (nunca impressa nem gravada em log). Se o
`.env` faltar, o script pede usuário e senha na hora.

O cartão fica pronto para primeiro boot: SSH ligado (arquivo `ssh` na partição
de boot) e usuário criado (`userconf.txt` com hash SHA-512). Wi-Fi é
configurado depois do primeiro boot por SSH (ou use cabo de rede).

Ver docs/SEGUNDO_NO.md.
"""
from __future__ import annotations

import argparse
import getpass
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DIR_IMAGENS = RAIZ / "data" / "pi"
IMAGEM = DIR_IMAGENS / "2026-12-18-raspios-trixie-arm64-lite.img.xz"
SHA256_ESPERADO = "f825dceb1d0e3429b920a51cd21fb41a20d806e1f4c13290830c320729cc9ccf"
ESTADO = DIR_IMAGENS / "ultima_gravacao.json"


def _rodar(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, text=True, capture_output=True, **kw)


def _senha_sudo() -> str | None:
    """Lê SUDO_PASSWORD do .env sem imprimir."""
    env = RAIZ / ".env"
    if not env.exists():
        return None
    for linha in env.read_text(errors="replace").splitlines():
        if linha.startswith("SUDO_PASSWORD="):
            return linha.split("=", 1)[1].strip()
    return None


def _como_root() -> None:
    """Reexecuta o script com sudo (senha do .env por pipe, regra 33)."""
    if os.geteuid() == 0:
        return
    senha = _senha_sudo()
    if not senha:
        sys.exit("Preciso de root para gravar o cartão e não achei SUDO_PASSWORD no .env.")
    # Valida a senha do sudo por pipe e depois roda o filho com `sudo -n`,
    # herdando o stdin de verdade — assim a confirmação digitada (TTY ou
    # pipe) não é engolida pelo `sudo -S` (defeito achado em 19/12).
    aut = subprocess.run(["sudo", "-S", "-p", "", "-v"],
                         input=senha + "\n", text=True)
    if aut.returncode != 0:
        sys.exit("sudo recusou a senha de SUDO_PASSWORD.")
    proc = subprocess.run(
        ["sudo", "-n", sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]]
    )
    sys.exit(proc.returncode)


def _ler_env(nome: str) -> str | None:
    env = RAIZ / ".env"
    if not env.exists():
        return None
    for linha in env.read_text(errors="replace").splitlines():
        if linha.startswith(nome + "="):
            return linha.split("=", 1)[1].strip()
    return None


def verificar_imagem() -> None:
    if not IMAGEM.exists():
        sys.exit(f"Imagem não encontrada: {IMAGEM}")
    h = hashlib.sha256()
    with IMAGEM.open("rb") as f:
        for bloco in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(bloco)
    obtido = h.hexdigest()
    if obtido != SHA256_ESPERADO:
        sys.exit(f"SHA256 NÃO confere!\n  esperado: {SHA256_ESPERADO}\n  obtido:   {obtido}")
    print(f"OK: imagem confere ({IMAGEM.name}, {IMAGEM.stat().st_size} bytes, sha256 {obtido[:12]}…)")


def _lsblk_json() -> list[dict]:
    p = _rodar(["lsblk", "-J", "-b", "-o",
                "NAME,KNAME,PATH,SIZE,TYPE,TRAN,RM,MODEL,MOUNTPOINTS"])
    if p.returncode != 0:
        sys.exit(f"lsblk falhou: {p.stderr.strip()}")
    return json.loads(p.stdout).get("blockdevices", [])


def _disco_do_sistema() -> str:
    """Nome do(s) disco(s) que hospedam '/' ou '/boot' (ex.: sda)."""
    p = _rodar(["lsblk", "-nr", "-o", "NAME,MOUNTPOINTS"])
    achados = []
    for linha in (p.stdout or "").splitlines():
        cols = linha.split()
        if len(cols) >= 2 and (cols[1] == "/" or cols[1].startswith("/boot")):
            achados.append(cols[0])
    if not achados:
        return ""
    # o nome do disco raiz aparece antes no lsblk (ex.: sda, sda1, sda2, ...)
    base = re.match(r"^(sd[a-z]+|nvme\d+n\d+|mmcblk\d+|vd[a-z]+)", achados[0])
    return base.group(1) if base else ""


def _tem_montagem_de_sistema(alvo: str) -> bool:
    """True se o disco (ou algum filho, inclusive LVM) monta '/' ou '/boot'."""
    p = _rodar(["lsblk", "-nr", "-o", "MOUNTPOINTS", alvo])
    for linha in (p.stdout or "").splitlines():
        mp = linha.strip()
        if mp == "/" or mp.startswith("/boot") or mp == "[SWAP]":
            return True
    return False


def _pais() -> list[dict]:
    """Discos de topo (sem 'children') com tipo disk."""
    discos = [d for d in _lsblk_json() if d.get("type") == "disk" and d.get("name")]
    return discos


def _eh_disco_usb(d: dict) -> bool:
    return (d.get("tran") or "").lower() == "usb"


def listar() -> None:
    print("Discos detectados (o alvo precisa ser USB):")
    for d in _pais():
        nome = d.get("name") or d.get("kname")
        usb = "USB" if _eh_disco_usb(d) else "-"
        rm = "removível" if d.get("rm") else "fixo"
        marca = "  <-- DISCO DO SISTEMA (NUNCA usar)" if _tem_montagem_de_sistema("/dev/" + nome) else ""
        tam = int(d.get("size") or 0) / (1024 ** 3)
        print(f"  /dev/{nome:<8} {tam:6.1f} GB  {usb:<4} {rm:<9} {(d.get('model') or '').strip()}{marca}")
        for c in d.get("children") or []:
            mp = ",".join(m for m in (c.get("mountpoints") or []) if m) or "não montada"
            print(f"      └─ /dev/{c.get('name')}  {int(c.get('size') or 0) / (1024 ** 3):5.1f} GB  ({mp})")
    print(f"\nImagem alvo: {IMAGEM.name} ({IMAGEM.stat().st_size} bytes)" if IMAGEM.exists()
          else f"\nImagem alvo AUSENTE: {IMAGEM}")
    print("Para gravar: python3 tools/preparar_cartao_pi.py --gravar /dev/sdX")


def _nome_usuario_padrao() -> str:
    """Usuário padrão do nó (a senha é OD_SENHA_PADRAO, regra 28)."""
    return "od"


def _arquivo_usuario(destino: Path) -> None:
    """Cria userconf.txt (usuário:hash SHA-512) e ssh na partiçao de boot."""
    usuario = _nome_usuario_padrao()
    senha = _ler_env("OD_SENHA_PADRAO")
    if not senha:
        usuario = input(f"Usuário do Pi [{usuario}]: ").strip() or usuario
        senha = getpass.getpass("Senha do Pi: ")
        if not senha:
            sys.exit("Senha vazia: abortado.")
    p = subprocess.run(["openssl", "passwd", "-6", "-stdin"], input=senha + "\n",
                       text=True, capture_output=True)
    if p.returncode != 0 or not p.stdout.startswith("$6$"):
        sys.exit("openssl passwd falhou — não deu para gerar o hash da senha.")
    (destino / "userconf.txt").write_text(f"{usuario}:{p.stdout.strip()}\n")
    (destino / "ssh").write_text("")
    print(f"SSH ligado e usuário '{usuario}' criado (senha = padrão OD, não impressa).")


def gravar(alvo: str) -> None:
    _como_root()
    verificar_imagem()

    alvo = os.path.realpath(alvo) if os.path.exists(alvo) else alvo
    if not alvo.startswith("/dev/") or not os.path.exists(alvo):
        sys.exit(f"Dispositivo inválido: {alvo}")
    if shutil.which("lsblk") is None:
        sys.exit("lsblk não encontrado.")

    nome_alvo = os.path.basename(alvo)
    discos = _pais()
    info = next((d for d in discos if d.get("name") == nome_alvo), None)
    if info is None:
        sys.exit(f"{alvo} não é um disco de topo (é partição ou não existe).")
    if _tem_montagem_de_sistema(alvo):
        sys.exit(f"RECUSADO: {alvo} monta o sistema ('/' ou '/boot').")
    if not _eh_disco_usb(info):
        sys.exit(f"RECUSADO: {alvo} não está em barramento USB (TRAN={info.get('tran')!r}).")
    tam_alvo = int(info.get("size") or 0)
    tam_img = IMAGEM.stat().st_size
    if tam_alvo < tam_img:
        sys.exit(f"RECUSADO: cartão ({tam_alvo / 1024**3:.1f} GB) é menor que a imagem ({tam_img / 1024**3:.1f} GB).")
    if not tam_alvo:
        sys.exit("RECUSADO: tamanho do disco desconhecido.")

    print(f"ALVO: {alvo}  {(info.get('model') or '').strip()}  {tam_alvo / 1024**3:.1f} GB")
    print("ATENÇÃO: TODO o conteúdo do cartão será APAGADO.")
    resp = input(f"Digite exatamente {alvo} para confirmar: ").strip()
    if resp != alvo:
        sys.exit("Cancelado (não digitou o caminho do dispositivo).")

    # desmonta partições montadas do alvo
    for c in info.get("children") or []:
        for mp in c.get("mountpoints") or []:
            if mp:
                _rodar(["umount", mp])
    _rodar(["wipefs", "-f", "-a", alvo])
    _rodar(["sync"])

    iniciou = time.time()
    descompactador = shutil.which("xzcat") or "xzcat"
    if shutil.which("xzcat") is None:
        sys.exit("xzcat (pacote xz-utils) não encontrado.")
    cmd = f"xzcat '{IMAGEM}' | dd of='{alvo}' bs=4M conv=fsync iflag=fullblock status=progress"
    print(f"Gravando: {cmd}")
    proc = subprocess.run(["bash", "-c", cmd])
    if proc.returncode != 0:
        sys.exit(f"dd falhou (rc={proc.returncode}). NÃO desligue o leitor; tente de novo.")
    subprocess.run(["sync"])
    _rodar(["partprobe", alvo])
    time.sleep(2)

    # configura SSH + usuário na partição de boot (primeira partição)
    part = f"{alvo}1"
    if not os.path.exists(part):
        sys.exit(f"Partição de boot {part} não apareceu após gravar.")
    mnt = tempfile.mkdtemp(prefix="pi_boot_")
    try:
        p = _rodar(["mount", "-t", "auto", "-o", "rw", part, mnt])
        if p.returncode != 0:
            sys.exit(f"mount falhou em {part}: {p.stderr.strip()}")
        _arquivo_usuario(Path(mnt))
        subprocess.run(["sync"])
    finally:
        _rodar(["umount", mnt])
        try:
            os.rmdir(mnt)
        except OSError:
            pass

    dur = time.time() - iniciou
    ESTADO.write_text(json.dumps({
        "quando": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "alvo": alvo,
        "modelo": (info.get("model") or "").strip(),
        "tamanho_gb": round(tam_alvo / 1024**3, 1),
        "imagem": IMAGEM.name,
        "sha256": SHA256_ESPERADO,
        "duracao_s": round(dur, 1),
        "usuario": _nome_usuario_padrao(),
    }, indent=2) + "\n")
    print(f"PRONTO: cartão gravado em {dur:.0f} s. Tire o cartão com segurança e ponha no Pi 3.")


def main() -> None:
    ap = argparse.ArgumentParser(description="Prepara o cartão microSD do segundo nó (Raspberry Pi 3B).")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--listar", action="store_true", help="lista discos USB candidatos (não altera nada)")
    g.add_argument("--verificar", action="store_true", help="confere a imagem baixada (sha256)")
    g.add_argument("--gravar", metavar="/dev/sdX", help="grava a imagem no cartão (APAGA o cartão)")
    args = ap.parse_args()
    if args.listar:
        listar()
    elif args.verificar:
        verificar_imagem()
    else:
        gravar(args.gravar)


if __name__ == "__main__":
    main()
