#!/usr/bin/env bash
# =============================================================================
# OMEGA DRAKON — Setup do servidor (itens 1.7–1.10 da v1.0.0)
# Uso: sudo bash runtime/setup/setup-server.sh
# Executar no nicky-server como root ou com sudo.
#
# Disco de dados (item 1.10), opcional:
#   OD_DADOS_DISCO=/dev/sdX   disco a montar (default: o maior sem mountpoint,
#                             fora do disco do sistema)
#   OD_DADOS_FORMATAR=1       autoriza mkfs.ext4 (destrutivo; default: não)
# =============================================================================
set -euo pipefail

echo "🐉 OmegaDrakon — Setup do servidor"
echo "==================================="
echo

# ---------------------------------------------------------------------------
# 1.7 — SWAP 4 GB
# ---------------------------------------------------------------------------
echo "📦 [1.7] Criando SWAP 4 GB..."

if swapon --show | grep -q '/swapfile'; then
    echo "   ✅ SWAP já existe e está ativo"
else
    fallocate -l 4G /swapfile
    chmod 600 /swapfile
    mkswap /swapfile
    swapon /swapfile
    # Adiciona ao fstab se não estiver lá
    if ! grep -q '/swapfile' /etc/fstab; then
        echo '/swapfile none swap sw 0 0' >> /etc/fstab
    fi
    echo "   ✅ SWAP 4 GB criado e ativado"
fi

# Ajusta swappiness para servidores (10 = troca mínima)
if ! grep -q 'vm.swappiness' /etc/sysctl.conf; then
    echo 'vm.swappiness=10' >> /etc/sysctl.conf
    sysctl vm.swappiness=10
    echo "   ✅ swappiness=10 configurado"
else
    echo "   ✅ swappiness já configurado"
fi

echo

# ---------------------------------------------------------------------------
# 1.8 — UFW Firewall
# ---------------------------------------------------------------------------
echo "🔥 [1.8] Configurando UFW Firewall..."

if ufw status | grep -q 'Status: active'; then
    echo "   ✅ UFW já está ativo"
else
    ufw default deny incoming
    ufw default allow outgoing
    ufw allow 22/tcp comment 'SSH'
    ufw allow 8000/tcp comment 'OD API REST'
    ufw allow 8123/tcp comment 'Home Assistant'
    ufw --force enable
    echo "   ✅ UFW ativado (22, 8000, 8123)"
fi

echo

# ---------------------------------------------------------------------------
# 1.9 — Variáveis de ambiente ausentes no .env
# ---------------------------------------------------------------------------
echo "⚙️  [1.9] Configurando variáveis de ambiente..."

OD_ENV="/home/alex/OmegaDrakon/.env"
ENV_ADDITIONS=(
    "OD_PRESENCE_ENABLED=1"
    "OD_PRESENCE_POLL_S=30"
    "OD_HA_CREDENTIALS=config/iot_credentials.json"
    "OD_RECOVERY_INTERVAL_S=300"
    "OD_SELF_REPAIR_ENABLED=1"
    "OD_NOTIFIER_ENABLED=1"
)

for entry in "${ENV_ADDITIONS[@]}"; do
    key="${entry%%=*}"
    if grep -q "^${key}=" "$OD_ENV" 2>/dev/null; then
        echo "   ✅ $key já existe no .env"
    else
        echo "$entry" >> "$OD_ENV"
        echo "   ✅ $key adicionado ao .env"
    fi
done

chown alex:alex "$OD_ENV"
chmod 600 "$OD_ENV"

echo

# ---------------------------------------------------------------------------
# 1.10 — Montar disco de dados (SEMPRE por UUID, nunca por /dev/sdX)
#
# Nome de device muda com a ordem de plug: em 06/12 a MIDIA voltou como sdb
# (era sdc) só por trocar de porta USB. Por isso o fstab é escrito com
# UUID= e a escolha do disco é explícita:
#   OD_DADOS_DISCO=/dev/sdX   disco a montar (default: o único candidato)
#   OD_DADOS_FORMATAR=1       autoriza mkfs.ext4 (destrutivo; default: não)
# ---------------------------------------------------------------------------
MONTAGEM=/home/alex/dados
echo "💾 [1.10] Montando disco de dados em $MONTAGEM..."

UUID_DADOS="$(findmnt -no UUID --target "$MONTAGEM" 2>/dev/null || true)"

if [ -n "$UUID_DADOS" ]; then
    echo "   ✅ já montado (UUID=$UUID_DADOS)"
    linhas_fstab="$(grep -c "^UUID=$UUID_DADOS[[:space:]]" /etc/fstab || true)"
    if [ "$linhas_fstab" -eq 0 ]; then
        echo "UUID=$UUID_DADOS $MONTAGEM ext4 defaults,noatime,nofail 0 2" >> /etc/fstab
        echo "   ✅ linha por UUID acrescentada ao fstab"
    else
        echo "   ✅ fstab já tem a entrada por UUID"
    fi
elif grep -qE "[[:space:]]${MONTAGEM}[[:space:]]" /etc/fstab; then
    echo "   ⏳ fstab já aponta $MONTAGEM; montando..."
    mkdir -p "$MONTAGEM"
    mount "$MONTAGEM"
    UUID_DADOS="$(findmnt -no UUID --target "$MONTAGEM" 2>/dev/null || true)"
    echo "   ✅ montado (UUID=$UUID_DADOS)"
else
    # Escolhe o disco pela maior partição sem mountpoint, fora do disco do sistema.
    if [ -z "${OD_DADOS_DISCO:-}" ]; then
        RAIZ="$(findmnt -no SOURCE /)"
        # A raiz aqui é LVM: o disco do sistema é a cadeia inteira (dm, sda3, sda).
        # Sem isso, a partição LVM (sem mountpoint) entraria como candidata.
        CADEIA_SISTEMA="$(lsblk -spno NAME "$RAIZ" | xargs -r -n1 basename | tr '\n' ' ')"
        CANDIDATOS="$(lsblk -lpno NAME,TYPE,MOUNTPOINT \
            | awk '$2=="part" && $3=="" {print $1}' \
            | while read -r dev; do
                nome="$(basename "$dev")"
                pai="$(basename "$(lsblk -no PKNAME "$dev")")"
                case " $CADEIA_SISTEMA " in
                    *" $nome "*|*" $pai "*) continue ;;
                esac
                # tamanho por sysfs (legível sem root); blockdev como reserva
                tam="$(cat "/sys/class/block/$nome/size" 2>/dev/null || blockdev --getsize64 "$dev" 2>/dev/null || echo 0)"
                printf '%s %s\n' "$tam" "$dev"
            done | sort -n | tail -1 | awk '{print $2}')"
        if [ -z "$CANDIDATOS" ]; then
            echo "   ❌ nenhum disco de dados desplugado/encontrado."
            echo "      Ligue o disco e rode de novo, ou informe OD_DADOS_DISCO=/dev/sdX."
            exit 1
        fi
        OD_DADOS_DISCO="$CANDIDATOS"
    fi
    echo "   → disco escolhido: $OD_DADOS_DISCO"

    mkdir -p "$MONTAGEM"
    if ! blkid "$OD_DADOS_DISCO" | grep -q 'TYPE='; then
        if [ "${OD_DADOS_FORMATAR:-0}" != "1" ]; then
            echo "   ❌ $OD_DADOS_DISCO não tem filesystem."
            echo "      Se for o disco certo e puder ser apagado, rode com"
            echo "      OD_DADOS_FORMATAR=1. Nada foi tocado."
            exit 1
        fi
        mkfs.ext4 "$OD_DADOS_DISCO"
        echo "   ✅ Filesystem ext4 criado em $OD_DADOS_DISCO"
    fi

    UUID_DADOS="$(blkid -s UUID -o value "$OD_DADOS_DISCO")"
    if [ -z "$UUID_DADOS" ]; then
        echo "   ❌ não consegui ler o UUID de $OD_DADOS_DISCO"
        exit 1
    fi
    fstype="$(blkid -s TYPE -o value "$OD_DADOS_DISCO")"
    echo "UUID=$UUID_DADOS $MONTAGEM $fstype defaults,noatime,nofail 0 2" >> /etc/fstab
    systemctl daemon-reload
    mount "$MONTAGEM"
    chown alex:alex "$MONTAGEM"
    echo "   ✅ montado (UUID=$UUID_DADOS) e no fstab por UUID"
fi

echo

# ---------------------------------------------------------------------------
# Resumo
# ---------------------------------------------------------------------------
echo "==================================="
echo "🐉 Setup concluído!"
echo
echo "Status:"
free -h | head -2
echo
echo "SWAP:"
swapon --show
echo
echo "UFW:"
ufw status | head -10
echo
echo "Disco:"
df -h "$MONTAGEM" 2>/dev/null || echo "   ($MONTAGEM não montado)"
echo
echo "💡 Lembre-se de:"
echo "   1. Reiniciar o OD: systemctl --user restart od-core.service"
echo "   2. Verificar health: curl -H 'X-API-Key: \$OD_API_KEY' http://localhost:8000/health"
