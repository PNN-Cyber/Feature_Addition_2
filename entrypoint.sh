#!/bin/sh
set -e

# Use /data for persistent SQLite database (docker-compose mounts a volume here)
export SQLITE_DB_PATH="${SQLITE_DB_PATH:-/data/intern_tracker.db}"

# Ensure data directory exists
mkdir -p "$(dirname "$SQLITE_DB_PATH")"

exec uvicorn app.main:app --host "${HOST:-0.0.0.0}" --port "${PORT:-8000}"
