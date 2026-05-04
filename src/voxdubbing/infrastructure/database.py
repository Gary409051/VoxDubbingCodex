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
