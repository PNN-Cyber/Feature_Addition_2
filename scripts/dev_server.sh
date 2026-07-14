#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
ENV_FILE="${ROOT_DIR}/.env"

if [ -f "${ENV_FILE}" ]; then
  set -a
  # shellcheck disable=SC1091
  source "${ENV_FILE}"
  set +a
fi

HOST="${HOST:-0.0.0.0}"
PORT="${PORT:-8080}"
VENV_PYTHON="${ROOT_DIR}/.venv/bin/python"
export PYTHONPATH="${ROOT_DIR}/src${PYTHONPATH:+:${PYTHONPATH}}"

# Run Alembic migrations before starting the API (mirrors entrypoint.sh).
"${VENV_PYTHON}" -m internship_activity_tracker.infrastructure.bootstrap_entrypoint

exec "${VENV_PYTHON}" -m uvicorn --app-dir "${ROOT_DIR}" app.main:app \
  --host "$HOST" \
  --port "$PORT" \
  --reload \
  --reload-exclude 'builds/*' \
  --reload-exclude '.git/*' \
  --reload-exclude '.venv/*'
