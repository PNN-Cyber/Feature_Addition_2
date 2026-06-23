#!/bin/sh
set -e

# Use /data for persistent SQLite database (docker-compose mounts a volume here)
export SQLITE_DB_PATH="${SQLITE_DB_PATH:-/data/intern_tracker.db}"

# Ensure data directory exists
mkdir -p "$(dirname "$SQLITE_DB_PATH")"

# Prepare the configured database backend before the API starts.
python -m internship_activity_tracker.infrastructure.bootstrap_entrypoint

exec uvicorn app.main:app --host "${HOST:-0.0.0.0}" --port 8000
