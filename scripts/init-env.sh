#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ROOT_DIR}/.env"
EXAMPLE_FILE="${ROOT_DIR}/.env.example"

if [[ -f "${ENV_FILE}" ]]; then
  echo "ERROR: ${ENV_FILE} already exists. Refusing to overwrite."
  exit 1
fi

cp "${EXAMPLE_FILE}" "${ENV_FILE}"

WEBUI_SECRET="$(openssl rand -hex 32)"
EDGE_KEY="$(openssl rand -hex 24)"
STT_KEY="$(openssl rand -hex 24)"
ADMIN_INIT_PWD="$(openssl rand -base64 18 | tr -dc 'A-Za-z0-9' | head -c 20)"

# Portable in-place replacement (GNU & BSD sed compatible via temp file)
awk -v webui="${WEBUI_SECRET}" -v edge="${EDGE_KEY}" -v stt="${STT_KEY}" -v admin_pwd="${ADMIN_INIT_PWD}" '
  /^WEBUI_SECRET_KEY=/ { print "WEBUI_SECRET_KEY=" webui; next }
  /^EDGE_TTS_API_KEY=/ { print "EDGE_TTS_API_KEY=" edge; next }
  /^STT_PROXY_API_KEY=/ { print "STT_PROXY_API_KEY=" stt; next }
  /^ADMIN_INITIAL_PASSWORD=/ { print "ADMIN_INITIAL_PASSWORD=" admin_pwd; next }
  { print }
' "${ENV_FILE}" > "${ENV_FILE}.tmp" && mv "${ENV_FILE}.tmp" "${ENV_FILE}"

chmod 600 "${ENV_FILE}"
echo "Created ${ENV_FILE} with generated internal secrets."
echo "Next: edit ${ENV_FILE} and set CLOUDFLARE_API_TOKEN and GEMINI_API_KEY."
