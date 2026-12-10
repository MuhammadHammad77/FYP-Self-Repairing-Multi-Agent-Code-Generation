"""Shared base – Platform database (SQLite) – owner: Muhammad Hammad – SRDS Section 5.3

One SQLAlchemy engine and session factory for the platform database.
"""
from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings


class Base(DeclarativeBase):
    """Base class of all platform tables."""


def make_engine(url: str) -> Engine:
    engine = create_engine(url, connect_args={"check_same_thread": False} if url.startswith("sqlite") else {})
    if url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _sqlite_pragmas(dbapi_conn, _record):  # foreign keys are off by default in SQLite
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.execute("PRAGMA journal_mode=WAL")
            cur.close()
    return engine


engine = make_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def init_db(bind: Engine | None = None) -> None:
    """Create all tables (if missing) and the default settings row."""
    from app import models  # noqa: F401  (registers the tables)
    from app.models import Settings as SettingsRow

    bind = bind or engine
    Base.metadata.create_all(bind)
    with Session(bind) as s:
        if s.get(SettingsRow, 1) is None:
            s.add(
                SettingsRow(
                    settings_id=1,
                    threshold=settings.threshold,
                    n_samples=settings.n_samples,
                    max_repair_cycles=settings.max_repair_cycles,
                    sandbox_timeout_s=settings.sandbox_timeout_s,
                    token_budget=settings.token_budget,
                )
            )
            s.commit()


def get_db() -> Iterator[Session]:
    """FastAPI dependency: one session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
