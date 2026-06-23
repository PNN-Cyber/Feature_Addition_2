"""
SQLAlchemy engine, session factory, and declarative base.

The application now supports either:
- PostgreSQL via DATABASE_URL
- SQLite via SQLITE_DB_PATH fallback
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from functools import lru_cache
from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


def _resolve_sqlite_url() -> str:
    db_path = os.getenv("SQLITE_DB_PATH", "./intern_tracker.db")
    return f"sqlite:///{db_path}"


def resolve_database_url() -> str:
    return os.getenv("DATABASE_URL", "").strip() or _resolve_sqlite_url()


def is_sqlite_url(url: str) -> bool:
    return url.startswith("sqlite:")


_DB_URL: str = resolve_database_url()


class Base(DeclarativeBase):
    """Declarative base class for all ORM models."""

    pass


def _engine_kwargs_for(url: str) -> dict:
    kwargs: dict = {"pool_pre_ping": True}
    if is_sqlite_url(url):
        kwargs["connect_args"] = {"check_same_thread": False}
    return kwargs


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    return create_engine(_DB_URL, **_engine_kwargs_for(_DB_URL))


@lru_cache(maxsize=1)
def get_session_factory():
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


def init_db() -> None:
    """
    Legacy local/dev initializer.

    In PostgreSQL deployments Alembic is the schema authority, so startup should
    not create tables implicitly. SQLite fallback keeps the old create_all flow
    for local development and tests that rely on it.
    """
    from . import models  # noqa: F401

    if is_sqlite_url(_DB_URL):
        Base.metadata.create_all(get_engine())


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
