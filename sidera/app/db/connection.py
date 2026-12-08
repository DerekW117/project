import os
from pathlib import Path

from sqlalchemy import URL, event
from sqlmodel import create_engine

ROOT = Path(__file__).resolve().parents[2]


def database_path() -> Path:
    return Path(os.environ.get("SIDERA_DB", ROOT / "data/sidera.sqlite3")).resolve()


def engine_for(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(URL.create("sqlite", database=str(path)))

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")

    return engine
