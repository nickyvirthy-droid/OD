#!/bin/bash
# Instala/atualiza o earlyoom do servidor OD (root).
#
# Motivo: ver systemd/earlyoom.default (travamento de 07/12/2026 por exaustão
# de memória).
#
# Uso:
#   sudo systemd/install-earlyoom.sh           # instala e confere
#   sudo systemd/install-earlyoom.sh --check   # só confere
set -euo pipefail

ORIGEM="$(cd "$(dirname "$0")" && pwd)"
DEFAULT_SRC="$ORIGEM/earlyoom.default"
DEFAULT_DST="/etc/default/earlyoom"

confere() {
    local pid estado args
    estado=$(systemctl is-active earlyoom 2>/dev/null || true)
    if [[ "$estado" != "active" ]]; then
        echo "FALHA: earlyoom não está ativo (estado: $estado)" >&2
        return 1
    fi
    pid=$(systemctl show earlyoom -p MainPID --value)
    args=$(tr '\0' ' ' < "/proc/$pid/cmdline")
    # O que importa é o que o processo recebeu, não o que está no arquivo.
    for esperado in "-m 8,4" "-s 20,10" "--prefer" "--avoid"; do
        if [[ "$args" != *"$esperado"* ]]; then
            echo "FALHA: earlyoom ativo sem '$esperado' | $args" >&2
            return 1
        fi
    done
    echo "OK: earlyoom ativo | $args"
}

if [[ "${1:-}" == "--check" ]]; then
    confere
    exit $?
fi

if [[ $EUID -ne 0 ]]; then
    echo "precisa de root (sudo $0)" >&2
    exit 1
fi

if ! command -v earlyoom >/dev/null 2>&1; then
    apt-get install -y earlyoom
fi

install -m 0644 "$DEFAULT_SRC" "$DEFAULT_DST"
systemctl enable earlyoom >/dev/null 2>&1 || true
systemctl restart earlyoom
sleep 1
confere
