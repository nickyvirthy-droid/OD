#!/bin/sh
# Sobe o OD core depois do boot, se ainda não estiver rodando.
#
# Versionado no repo (06/12) — antes vivia solto em /home/alex/backup_externo/.
# O cron do usuário aponta para ESTE caminho:
#   @reboot /home/alex/OmegaDrakon/backup_externo/od_autostart.sh
# (o `systemctl --user` do od-core só volta com linger; este é o plano B).
LOG=/home/alex/backup_externo/logs/od_autostart.log
mkdir -p "$(dirname "$LOG")"
echo "$(date '+%F %T') boot: verificando OD core" >> "$LOG"
sleep 25
if pgrep -f "runtime.launcher all" > /dev/null 2>&1; then
  echo "$(date '+%F %T') ja estava rodando" >> "$LOG"
  exit 0
fi
cd /home/alex/OmegaDrakon || exit 1
nohup /home/alex/OmegaDrakon/.venv/bin/python -m runtime.launcher all >> "$LOG" 2>&1 &
echo "$(date '+%F %T') iniciado pid $!" >> "$LOG"
