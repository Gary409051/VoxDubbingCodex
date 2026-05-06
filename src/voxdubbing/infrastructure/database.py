from __future__ import annotations

from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from voxdubbing.infrastructure.models import Base
from voxdubbing.infrastructure.settings import Settings


def build_engine(settings: Settings):
    _ensure_sqlite_parent_directory(settings.database_url)
    connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
    return create_engine(settings.database_url, future=True, connect_args=connect_args)


def build_session_factory(settings: Settings) -> sessionmaker[Session]:
    return sessionmaker(bind=build_engine(settings), expire_on_commit=False, class_=Session)


def init_database(settings: Settings) -> sessionmaker[Session]:
    engine = build_engine(settings)
    Base.metadata.create_all(engine)
    _apply_sqlite_compat_migrations(engine, settings.database_url)
    return sessionmaker(bind=engine, expire_on_commit=False, class_=Session)


def _ensure_sqlite_parent_directory(database_url: str) -> None:
    if not database_url.startswith("sqlite"):
        return

    url = make_url(database_url)
    database = url.database
    if not database or database == ":memory:":
        return

    db_path = Path(database)
    db_path.parent.mkdir(parents=True, exist_ok=True)


def _apply_sqlite_compat_migrations(engine, database_url: str) -> None:
    if not database_url.startswith("sqlite"):
        return
    presentation_columns = {
        "mode": "VARCHAR(16) DEFAULT 'instant'",
        "ui_locale": "VARCHAR(16) DEFAULT 'en'",
        "is_anonymous": "BOOLEAN DEFAULT 1",
        "account_key": "VARCHAR(64)",
        "access_token": "VARCHAR(64)",
        "expires_at": "DATETIME",
        "preview_status": "VARCHAR(16) DEFAULT 'PENDING'",
        "payment_status": "VARCHAR(16) DEFAULT 'PENDING'",
        "unlock_status": "VARCHAR(16) DEFAULT 'LOCKED'",
        "metadata_json": "JSON DEFAULT '{}'",
        "created_at": "DATETIME",
        "updated_at": "DATETIME",
    }
    with engine.begin() as connection:
        existing_tables = {
            row[0]
            for row in connection.exec_driver_sql("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        if "job_presentation_states" not in existing_tables:
            return
        existing_columns = {
            row[1]
            for row in connection.exec_driver_sql("PRAGMA table_info('job_presentation_states')").fetchall()
        }
        for column_name, column_definition in presentation_columns.items():
            if column_name in existing_columns:
                continue
            connection.exec_driver_sql(
                f"ALTER TABLE job_presentation_states ADD COLUMN {column_name} {column_definition}"
            )
