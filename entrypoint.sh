#!/bin/sh
set -e

# Run Alembic migrations before the API starts.
python -m internship_activity_tracker.infrastructure.bootstrap_entrypoint

exec uvicorn app.main:app --host "${HOST:-0.0.0.0}" --port 8000
