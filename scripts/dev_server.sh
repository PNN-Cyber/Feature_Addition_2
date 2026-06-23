#!/usr/bin/env bash
set -euo pipefail

HOST="${HOST:-0.0.0.0}"
PORT="${PORT:-8080}"

exec uv run uvicorn app.main:app \
  --host "$HOST" \
  --port "$PORT" \
  --reload \
  --reload-exclude 'builds/*' \
  --reload-exclude '.git/*' \
  --reload-exclude '.venv/*'
