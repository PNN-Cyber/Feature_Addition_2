from __future__ import annotations

import logging
import os
import time
from pathlib import Path

from alembic.config import Config
from alembic.util.exc import CommandError
from sqlalchemy import inspect, text
from sqlalchemy.exc import OperationalError

from alembic import command

from .database import get_engine, resolve_database_url

logger = logging.getLogger(__name__)

_REQUIRED_TABLES = {"batches", "users", "teams", "team_memberships", "mentor_batches"}


def _alembic_config() -> Config:
    cfg = Config(str(Path(__file__).resolve().parents[3] / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", resolve_database_url())
    return cfg


def run_schema_migrations() -> None:
    logger.info("Running Alembic migrations against %s", resolve_database_url())
    retries = int(os.getenv("DB_MIGRATION_RETRIES", "3"))
    delay = float(os.getenv("DB_MIGRATION_RETRY_DELAY_SECONDS", "3"))
    last_exc: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            command.upgrade(_alembic_config(), "head")
            return
        except (OperationalError, CommandError) as exc:
            last_exc = exc
            logger.warning("Migration attempt %d/%d failed: %s", attempt, retries, exc)
            if attempt < retries:
                time.sleep(delay)
    raise RuntimeError(f"Could not run migrations after {retries} attempts") from last_exc


def _verify_schema() -> None:
    """Abort startup if migrations ran but required tables are still missing.

    This catches the case where alembic_version was stamped by a previous
    failed or legacy deployment without the tables ever being created.
    """
    engine = get_engine()
    with engine.connect() as conn:
        existing = set(inspect(engine).get_table_names())
        missing = _REQUIRED_TABLES - existing

        if missing:
            # Stale alembic_version — wipe it so next restart re-runs migrations.
            conn.execute(text("DELETE FROM alembic_version"))
            conn.commit()
            raise RuntimeError(
                f"Schema verification failed: tables {missing} are missing after "
                "migration. Stale alembic_version has been cleared — restart the "
                "server to re-run migrations from scratch."
            )

    logger.info("Schema verification passed: all required tables present.")


def initialize_runtime_database() -> None:
    """Run Alembic migrations and verify the schema is complete."""
    run_schema_migrations()
    _verify_schema()
