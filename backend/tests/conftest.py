"""Test fixtures.

Tests run against SQLite so the suite needs no database server. The same ORM
models and services run here as under PostgreSQL in Docker. PostgreSQL-specific
behavior (row locking, partial indexes) is tested against real PostgreSQL in
Milestone 3 / CI, not here.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.base import Base, get_db
from app.main import create_app, seed_demo_bars_up_to_cursor


@pytest.fixture()
def db_session(tmp_path, monkeypatch):
    """A fresh SQLite database per test, with all tables created."""
    db_file = tmp_path / "test.db"
    url = f"sqlite:///{db_file}"
    engine = create_engine(url, connect_args={"check_same_thread": False}, future=True)
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)

    # Point the app's session factory at this test database.
    monkeypatch.setattr("app.db.base.SessionLocal", TestingSession, raising=True)
    monkeypatch.setattr("app.main.SessionLocal", TestingSession, raising=True)

    session = TestingSession()
    try:
        yield session, TestingSession
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def client(db_session):
    """A TestClient wired to the per-test SQLite database, demo bars seeded."""
    session, TestingSession = db_session

    app = create_app()

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    # Seed demo bars visible at the cursor (mirrors the app's startup hook).
    seed_demo_bars_up_to_cursor()
    with TestClient(app) as c:
        yield c
