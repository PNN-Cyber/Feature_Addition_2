from __future__ import annotations

import logging
from pathlib import Path

from alembic.config import Config
from sqlalchemy import inspect, text

from alembic import command

from .database import get_engine, resolve_database_url

logger = logging.getLogger(__name__)

_REQUIRED_TABLES = {"batches", "users", "teams", "team_memberships", "mentor_batches"}


def _alembic_config() -> Config:
    project_root = Path(__file__).resolve().parents[3]
    cfg = Config(str(project_root / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", resolve_database_url())
    cfg.set_main_option("script_location", str(project_root / "alembic"))
    return cfg


def run_schema_migrations() -> None:
    migration_root = Path(__file__).resolve().parents[3] / "alembic"
    if not migration_root.exists():
        logger.warning("Alembic migration directory not found at %s; skipping schema migrations.", migration_root)
        return

    logger.info("Running Alembic migrations against %s", resolve_database_url())
    command.upgrade(_alembic_config(), "head")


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
