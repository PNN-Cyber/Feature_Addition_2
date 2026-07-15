"""
SQLAlchemy engine, session factory, and declarative base.

PostgreSQL is the only supported database. Set DATABASE_URL in the environment.
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from functools import lru_cache
from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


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
    return create_engine(resolve_database_url(), pool_pre_ping=True)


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


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a database session.

    Wraps :func:`get_session` so that routers can declare
    ``session: Session = Depends(get_db)`` without importing from the
    ``app`` layer (which is outside pyrefly's import root).
    """
    with get_session() as session:
        yield session
