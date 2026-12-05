#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKUP_DIR="${ROOT_DIR}/backups"
TIMESTAMP="$(date +%F_%H%M%S)"
ARCHIVE="${BACKUP_DIR}/study-backup-${TIMESTAMP}.tar.gz"

mkdir -p "${BACKUP_DIR}"
cd "${ROOT_DIR}"

restart_webui() {
  echo "Restarting open-webui..."
  docker compose start open-webui >/dev/null
}
trap restart_webui EXIT

echo "Stopping open-webui briefly to flush SQLite WAL (webui.db)..."
docker compose stop open-webui

echo "Creating backup archive: ${ARCHIVE}"
tar -czf "${ARCHIVE}" \
  data/open-webui \
  data/caddy/data \
  Caddyfile \
  compose.yml \
  .env

chmod 600 "${ARCHIVE}"
echo "Backup complete: ${ARCHIVE} ($(du -h "${ARCHIVE}" | cut -f1))"
