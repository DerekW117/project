"""Create a consistent SQLite snapshot, then expire dated snapshots."""
import os
import sqlite3
import tempfile
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path

from app.db.connection import database_path


def backup(source: Path, directory: Path, today: date) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / f"sidera-{today.isoformat()}.sqlite3"
    with tempfile.NamedTemporaryFile(dir=directory, delete=False) as temp:
        staging = Path(temp.name)
    try:
        with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            with closing(sqlite3.connect(staging)) as snapshot:
                db.backup(snapshot)
                if snapshot.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                    raise RuntimeError("Snapshot failed integrity check")
                snapshot.execute("SELECT version_num FROM alembic_version").fetchone()
        staging.replace(target)
    finally:
        staging.unlink(missing_ok=True)
    for path in directory.glob("sidera-????-??-??.sqlite3"):
        try:
            day = date.fromisoformat(path.stem.removeprefix("sidera-"))
        except ValueError:
            continue
        if day <= today - timedelta(days=14):
            path.unlink(missing_ok=True)
    return target


if __name__ == "__main__":
    backup(database_path(), Path(os.environ["SIDERA_BACKUP_DIR"]), date.today())
