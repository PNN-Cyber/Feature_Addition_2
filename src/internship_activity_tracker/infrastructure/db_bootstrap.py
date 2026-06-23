from __future__ import annotations

import logging
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import MetaData, create_engine, insert, text
from sqlalchemy.engine import Engine

from .database import Base, is_sqlite_url, resolve_database_url
from .models import Batch, MentorBatch, Team, TeamMembership, User  # noqa: F401

logger = logging.getLogger(__name__)

BOOTSTRAP_KEY = "sqlite_bootstrap_completed"
BOOTSTRAP_TABLE = "migration_bootstrap_state"
TABLE_ORDER = ["batches", "teams", "users", "team_memberships", "mentor_batches"]


def _bool_env(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _sqlite_path() -> Path:
    return Path(os.getenv("SQLITE_DB_PATH", "./intern_tracker.db"))


def _alembic_config() -> Config:
    cfg = Config(str(Path(__file__).resolve().parents[3] / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", resolve_database_url())
    return cfg


def run_schema_migrations() -> None:
    logger.info("Running Alembic migrations against %s", resolve_database_url())
    command.upgrade(_alembic_config(), "head")


def _ensure_bootstrap_table(engine: Engine) -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                f"""
                CREATE TABLE IF NOT EXISTS {BOOTSTRAP_TABLE} (
                    key VARCHAR PRIMARY KEY,
                    value VARCHAR NOT NULL,
                    created_at VARCHAR NOT NULL
                )
                """
            )
        )


def _bootstrap_completed(engine: Engine) -> bool:
    _ensure_bootstrap_table(engine)
    with engine.begin() as conn:
        row = conn.execute(
            text(f"SELECT value FROM {BOOTSTRAP_TABLE} WHERE key = :key"),
            {"key": BOOTSTRAP_KEY},
        ).scalar_one_or_none()
    return row == "true"


def _mark_bootstrap_completed(engine: Engine) -> None:
    _ensure_bootstrap_table(engine)
    now = datetime.now(timezone.utc).isoformat()
    with engine.begin() as conn:
        conn.execute(text(f"DELETE FROM {BOOTSTRAP_TABLE} WHERE key = :key"), {"key": BOOTSTRAP_KEY})
        conn.execute(
            text(f"INSERT INTO {BOOTSTRAP_TABLE}(key, value, created_at) VALUES (:key, :value, :created_at)"),
            {"key": BOOTSTRAP_KEY, "value": "true", "created_at": now},
        )


def _target_empty(engine: Engine) -> bool:
    with engine.begin() as conn:
        for table_name in TABLE_ORDER:
            count = conn.execute(text(f"SELECT COUNT(*) FROM {table_name}")).scalar_one()
            if count:
                return False
    return True


def _reset_postgres_sequences(engine: Engine) -> None:
    if engine.dialect.name != "postgresql":
        return
    with engine.begin() as conn:
        for table_name in TABLE_ORDER:
            conn.execute(
                text(
                    f"""
                    SELECT setval(
                        pg_get_serial_sequence('{table_name}', 'id'),
                        COALESCE((SELECT MAX(id) FROM {table_name}), 1),
                        (SELECT COUNT(*) > 0 FROM {table_name})
                    )
                    """
                )
            )


def _load_sqlite_rows(sqlite_path: Path, table_name: str) -> list[dict]:
    with sqlite3.connect(sqlite_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(f"SELECT * FROM {table_name}").fetchall()
    return [dict(row) for row in rows]


def bootstrap_postgres_from_sqlite() -> None:
    database_url = resolve_database_url()
    if is_sqlite_url(database_url):
        logger.info("DATABASE_URL not set; skipping Postgres bootstrap flow")
        return
    if not _bool_env("BOOTSTRAP_FROM_SQLITE", False):
        logger.info("BOOTSTRAP_FROM_SQLITE is disabled; skipping SQLite import")
        return

    sqlite_path = _sqlite_path()
    if not sqlite_path.exists():
        raise FileNotFoundError(f"SQLite bootstrap source not found: {sqlite_path}")

    engine = create_engine(database_url, pool_pre_ping=True)
    if _bootstrap_completed(engine):
        logger.info("SQLite bootstrap already completed; skipping re-import")
        return
    if not _target_empty(engine):
        logger.info("Target database already contains data; marking bootstrap complete without importing")
        _mark_bootstrap_completed(engine)
        return

    metadata = MetaData()
    metadata.reflect(bind=engine, only=TABLE_ORDER)
    logger.info("Bootstrapping PostgreSQL from SQLite source %s", sqlite_path)
    with engine.begin() as conn:
        for table_name in TABLE_ORDER:
            rows = _load_sqlite_rows(sqlite_path, table_name)
            if rows:
                conn.execute(insert(metadata.tables[table_name]), rows)
                logger.info("Imported %s rows into %s", len(rows), table_name)
    _reset_postgres_sequences(engine)
    _mark_bootstrap_completed(engine)
    logger.info("SQLite bootstrap into PostgreSQL completed successfully")


def initialize_runtime_database() -> None:
    """
    Initialize the configured database backend before the web process starts.

    - PostgreSQL: Alembic migrations, optional one-time SQLite import
    - SQLite fallback: legacy create_all flow
    """
    database_url = resolve_database_url()
    if is_sqlite_url(database_url):
        from .database import init_db

        init_db()
        return

    run_schema_migrations()
    bootstrap_postgres_from_sqlite()
