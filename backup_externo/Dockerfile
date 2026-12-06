# Container do backup externo (HD "Backups") — construído do REPOSITÓRIO.
#
# Contexto de build = raiz do repo (ver backup_externo/instalar.sh):
#   docker build -f backup_externo/Dockerfile -t od-backup-externo:latest .
#
# python3 entrou em 06/12: a verificação passou a ser a soma de bytes POR
# ARQUIVO (tools/verificar_backup_externo.py), porque `du -sb` difere entre
# ext4 e NTFS e dava falso alarme.
FROM alpine:latest
RUN apk add --no-cache ntfs-3g rsync coreutils python3
COPY backup_externo/backup_externo.sh /backup_externo.sh
COPY backup_externo/pares.txt /pares.txt
COPY backup_externo/excluir.txt /excluir.txt
COPY tools/verificar_backup_externo.py /verificar.py
RUN chmod +x /backup_externo.sh
ENTRYPOINT ["/backup_externo.sh"]
