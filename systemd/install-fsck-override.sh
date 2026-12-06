#!/bin/bash
# Instala/atualiza o override do systemd-fsck@.service (root).
#
# Motivo e conteúdo: ver systemd/systemd-fsck@.service (a unit de fábrica sem
# `BindsTo=%i.device` — sem isso o fsck é parado pelo systemd quando o udev
# tira o link by-uuid no meio do `recovering journal`, sistema#43695).
#
# Uso:
#   sudo systemd/install-fsck-override.sh          # instala e confere
#   sudo systemd/install-fsck-override.sh --check  # só confere
set -euo pipefail

ORIGEM="$(cd "$(dirname "$0")" && pwd)/systemd-fsck@.service"
DESTINO="/etc/systemd/system/systemd-fsck@.service"
DROPIN_ANTIGO="/etc/systemd/system/systemd-fsck@.service.d/10-sem-bindsto.conf"
UUID_MIDIA="f2c818bc-bc38-494c-8eb5-c8c291bf8fc1"
UNIT="systemd-fsck@dev-disk-by\\x2duuid-${UUID_MIDIA}.service"

confere() {
    local binds restantes
    binds=$(systemctl show "$UNIT" -p BindsTo --value)
    if [[ -n "$binds" ]]; then
        echo "FALHA: BindsTo ainda presente: $binds" >&2
        return 1
    fi
    # O resto da unit tem de continuar como o upstream: se um dia divergir,
    # é sinal de que o systemd mudou e este override precisa ser revisto.
    restantes=$(systemctl show "$UNIT" -p Conflicts -p TimeoutStartUSec --value | tr '\n' ' ')
    echo "OK: $UNIT sem BindsTo | $restantes"
}

if [[ "${1:-}" == "--check" ]]; then
    confere
    exit $?
fi

if [[ $EUID -ne 0 ]]; then
    echo "precisa de root (sudo $0)" >&2
    exit 1
fi

# O drop-in antigo (tentativa de 06/12) não removia a dependência herdada.
if [[ -f "$DROPIN_ANTIGO" ]]; then
    rm -f "$DROPIN_ANTIGO"
    rmdir --ignore-fail-on-non-empty "$(dirname "$DROPIN_ANTIGO")" 2>/dev/null || true
fi

install -D -m 0644 "$ORIGEM" "$DESTINO"
systemctl daemon-reload
confere
