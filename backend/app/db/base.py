"""SQLAlchemy engine, session factory, and declarative base.

The engine is built from Settings.database_url. In Docker this is PostgreSQL;
in tests it is SQLite (see tests/conftest.py), which lets the suite run with no
database server. The ORM models stay portable across both in Milestone 1.
"""

from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    """Declarative base all ORM models inherit from."""


def _make_engine(url: str):
    # SQLite needs a special flag when used across threads (tests / TestClient).
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    return create_engine(url, connect_args=connect_args, future=True)


engine = _make_engine(get_settings().database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


def get_db() -> Iterator[Session]:
    """FastAPI dependency yielding a database session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
