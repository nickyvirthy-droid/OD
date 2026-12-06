#!/bin/sh
# OD — copia o que pode ser guardado para a HD externa "Backups".
#
# Versionado no repositório (06/12, ordem do dono: "nada deve ficar fora do
# controle de OD"). A cópia na casa do dono é derivada deste arquivo; o que
# roda é a imagem `od-backup-externo`, construída por
# backup_externo/instalar.sh a partir do repo.
#
# Idempotente e retomável: pode ser reiniciada a qualquer momento (rsync
# --partial). Se a verificação falhar, o `.concluido` NÃO é gravado — o
# próximo boot refaz a cópia em vez de confiar num backup incompleto.
#
# Uso:
#   backup_externo.sh              copia (pula se já houver .concluido) e verifica
#   backup_externo.sh --verificar  só verifica o que está na HD (não copia,
#                                 não escreve .concluido) — para conferir depois
set -u

UUID=E80425C804259B18
MP=/mnt/hd
# 06/12: política nova do dono (sistema OD e o que ele usa; sem ferramenta de
# IA reinstalável nem lixo). Rótulo novo = backup novo; a pasta de 04/12 fica
# intacta como histórico até ele decidir o que fazer com ela.
ROTULO=backup_servidor_2026-12-06
DEST_ROOT="$MP/Servidor/$ROTULO"
LOG=/logs/backup_externo.log
PARES=/pares.txt
EXCLUIR=/excluir.txt
VERIFICADOR=/verificar.py

MODO=copiar
[ "${1:-}" = "--verificar" ] && MODO=verificar

log() { echo "$(date '+%F %T') $*" >> "$LOG"; }

mkdir -p "$MP"
log "=== inicio ($MODO, host $(hostname)) ==="

# 1) espera a HD aparecer e conseguir montar (o volume pode estar travado por
#    processos antigos; depois do reboot monta de primeira)
tent=0
while :; do
  tent=$((tent + 1))
  if [ -e "/dev/disk/by-uuid/$UUID" ] &&
     mount -t ntfs-3g -o rw,noatime "/dev/disk/by-uuid/$UUID" "$MP" 2>>"$LOG"; then
    log "montado $MP"
    break
  fi
  [ $((tent % 20)) -eq 0 ] && log "aguardando HD/mount (tentativa $tent)"
  sleep 15
done

if [ "$MODO" = copiar ] && [ -f "$DEST_ROOT/.concluido" ]; then
  log "copia ja concluida antes; nada a copiar"
  umount "$MP" 2>/dev/null
  exec sleep infinity
fi

mkdir -p "$DEST_ROOT"

# 2) cópia — a lista vem do manifesto (mesmo arquivo que a verificação usa)
FALHAS=""

copia() { # nome caminho_origem
  nome="$1"; orig="$2"
  log "--- $nome ($orig)"
  rsync -rltD --no-perms --no-owner --no-group --modify-window=2 \
        --exclude-from="$EXCLUIR" --partial --info=progress2,stats1 \
        "$orig/" "$DEST_ROOT/$nome/" >> "$LOG" 2>&1
  rc=$?
  log "--- $nome rc=$rc"
  # 0 = tudo copiado; 24 = arquivo desapareceu durante a cópia (fonte viva,
  # esperado). Qualquer outro código é erro e derruba o veredito adiante,
  # porque contagem igual não prova cópia íntegra.
  if [ "$rc" -ne 0 ] && [ "$rc" -ne 24 ]; then
    FALHAS="$FALHAS $nome(rc=$rc)"
  fi
}

if [ "$MODO" = copiar ]; then
  while IFS='=' read -r nome sub; do
    case "$nome" in ''|\#*) continue;; esac
    copia "$nome" "/src/$sub"
  done < "$PARES"
fi

# 3) verificação real: soma de bytes POR ARQUIVO (du -sb mentia entre ext4/NTFS)
log "=== verificacao (soma de bytes por arquivo) ==="
if python3 "$VERIFICADOR" --origem-base /src --destino-base "$DEST_ROOT" \
        --pares "$PARES" --excluir "$EXCLUIR" >> "$LOG" 2>&1; then
  veredito=OK
else
  veredito=DIVERGENCIA
fi
if [ -n "$FALHAS" ]; then
  log "rsync com erro em:$FALHAS"
  veredito=DIVERGENCIA
fi
log "veredito: $veredito"

if [ "$MODO" = copiar ]; then
  if [ "$veredito" = OK ]; then
    rm -f "$DEST_ROOT/DIVERGENCIA.txt"
    cat > "$DEST_ROOT/LEIA-ME.txt" <<TXT
Backup frio do servidor Omega Drakon
Gerado por: backup_externo (repo OmegaDrakon/backup_externo) em $(date '+%d/%m/%Y %H:%M')
Host: $(hostname)

Conteudo (o SISTEMA Omega Drakon e o que ele usa, copiado de /home/alex):
  - OmegaDrakon              o repositorio/sistema (codigo, docs, site, data,
                             backups do projeto, historico do git) SEM .venv
  - omegadrakon-tools_zim    biblioteca Kiwix (12 ZIM do acervo)
  - dados_od-zim             2 ZIM extras servidos pelo kiwix
  - dados_musicas            acervo da radio
  - 3D                       STLs/modelos do dono

NAO vai para o backup (ordem do dono): ferramenta de IA que se reinstala
(OpenCode, modelos GGUF, Ollama/OpenClaude) e lixo gerado pelo sistema
(caches, __pycache__, .venv, capturas). Ver exclusoes em excluir.txt.

Copia feita com rsync -rltD (NTFS nao guarda permissoes/donos Unix).
Verificacao: soma de bytes POR ARQUIVO e contagem de arquivos dos dois lados
(tools/verificar_backup_externo.py) - o du -sb nao serve porque soma tamanho de
diretorio, que difere entre ext4 e NTFS. Veredito OK.
Tabela completa no log do container: docker logs od-backup-externo
TXT
    echo "concluido $(date '+%F %T')" > "$DEST_ROOT/.concluido"
    log "=== CONCLUIDO ==="
  else
    # Nada de .concluido: o proximo boot tem de refazer a copia, e o dono
    # precisa ver a divergencia na HD sem abrir o log do container.
    rm -f "$DEST_ROOT/.concluido"
    {
      echo "DIVERGENCIA em $(date '+%F %T') — .concluido NAO gravado"
      echo "Tabela da verificacao (ultimas linhas do log):"
      tail -n 12 "$LOG"
    } > "$DEST_ROOT/DIVERGENCIA.txt"
    log "=== DIVERGENCIA: .concluido nao gravado ==="
  fi
fi

sync
umount "$MP" 2>/dev/null
if [ "$MODO" = verificar ]; then
  [ "$veredito" = OK ] && exit 0
  exit 1
fi
exec sleep infinity
