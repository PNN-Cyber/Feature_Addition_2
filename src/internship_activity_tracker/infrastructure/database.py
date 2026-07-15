"""
SQLAlchemy engine, session factory, and declarative base.

PostgreSQL is the only supported database. Set DATABASE_URL in the environment.
"""

from __future__ import annotations

import logging
import os
import time
from contextlib import contextmanager
from functools import lru_cache
from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

logger = logging.getLogger(__name__)


def resolve_database_url() -> str:
    url = os.getenv("DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError(
            "DATABASE_URL is not set. "
            "Set it to a PostgreSQL connection string, e.g. "
            "postgresql+psycopg://postgres:password@localhost:5432/intern_tracker"
        )
    return url


class Base(DeclarativeBase):
    """Declarative base class for all ORM models."""

    pass


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    url = resolve_database_url()
    retries = int(os.getenv("DB_CONNECTION_RETRIES", "5"))
    delay = float(os.getenv("DB_CONNECTION_RETRY_DELAY_SECONDS", "2"))
    last_exc: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            engine = create_engine(url, pool_pre_ping=True)
            # Validate the connection immediately.
            with engine.connect() as conn:
                conn.exec_driver_sql("SELECT 1")
            return engine
        except OperationalError as exc:
            last_exc = exc
            logger.warning("Database connection attempt %d/%d failed: %s", attempt, retries, exc)
            if attempt < retries:
                time.sleep(delay)
    raise RuntimeError(f"Could not connect to database after {retries} attempts") from last_exc


@lru_cache(maxsize=1)
def get_session_factory():
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


@contextmanager
def get_session() -> Generator[Session, None, None]:
    """Yield a database session with automatic commit/rollback/close."""
    session: Session = get_session_factory()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
