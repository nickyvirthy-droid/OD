#!/bin/bash
# Instala/atualiza o backup externo a partir do REPOSITÓRIO (root não é preciso:
# quem fala com o Docker aqui é o usuário do dono).
#
# O que faz:
#   1) constrói a imagem `od-backup-externo` do Dockerfile versionado;
#   2) recria o container com os mesmos mounts de antes (/dev, logs e
#      /home/alex em somente-leitura) e `--restart unless-stopped`;
#   3) mostra o estado.
#
# Recriar no meio de uma cópia é seguro: o rsync é retomável (--partial) e o
# script pula a cópia se o `.concluido` existir.
#
# Uso:
#   backup_externo/instalar.sh            # constrói e (re)cria o container
#   backup_externo/instalar.sh --build    # só constrói a imagem
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
LOGS=/home/alex/backup_externo/logs
NOME=od-backup-externo
IMG=od-backup-externo:latest

mkdir -p "$LOGS"

echo "== construindo $IMG a partir de $REPO"
docker build -f "$REPO/backup_externo/Dockerfile" -t "$IMG" "$REPO"

if [[ "${1:-}" == "--build" ]]; then
    echo "== imagem construída (container não foi tocado)"
    exit 0
fi

if docker inspect "$NOME" >/dev/null 2>&1; then
    echo "== removendo container antigo"
    docker rm -f "$NOME" >/dev/null
fi

echo "== criando container"
docker run -d --name "$NOME" --restart unless-stopped --privileged \
    -v /dev:/dev \
    -v "$LOGS":/logs \
    -v /home/alex:/src:ro \
    "$IMG" >/dev/null

docker ps --filter "name=$NOME" --format '{{.Names}}  {{.Status}}'
echo "== pronto (log: $LOGS/backup_externo.log)"
