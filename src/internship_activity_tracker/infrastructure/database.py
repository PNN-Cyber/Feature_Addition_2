"""
SQLAlchemy engine, session factory, and declarative base.

PostgreSQL is the only supported database. Set DATABASE_URL in the environment.
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from typing import Generator

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


load_dotenv(Path(__file__).resolve().parents[3] / ".env")


def resolve_database_url() -> str:
    # FORCE SQLITE FOR DEVELOPMENT - Remove this for production
    default = "sqlite:///./intern_tracker.db"
    print(f"🔧 Using database: {default}")
    return default
    
    # Original code (commented out for now)
    # url = os.getenv("DATABASE_URL", "").strip()
    # if not url:
    #     default = "postgresql+psycopg://postgres:postgres@localhost:5432/intern_tracker"
    #     os.environ["DATABASE_URL"] = default
    #     return default
    # return url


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
