import sqlite3
from contextlib import closing
from datetime import date, timedelta

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import inspect
from sqlmodel import SQLModel

from app.backup import backup
from app.db import models
from app.db.connection import ROOT, engine_for
from app.main import app


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / "state" / "test.sqlite3"
    monkeypatch.setenv("SIDERA_DB", str(path))
    return path


def test_startup_health_and_schema(db):
    for _ in range(2):
        with TestClient(app) as client:
            assert client.get("/api/health").json() == {"status": "ok", "database": "ok", "revision": "0003"}
            assert set(inspect(app.state.engine).get_table_names()) == set(SQLModel.metadata.tables) | {"alembic_version"}
            assert len(SQLModel.metadata.tables) == 13
            with app.state.engine.connect() as connection:
                assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1


def test_health_detects_schema_loss(db):
    with TestClient(app) as client:
        with app.state.engine.begin() as connection:
            connection.exec_driver_sql("DELETE FROM alembic_version")
        assert client.get("/api/health").status_code == 503


def test_migration_round_trip(db):
    config = Config(str(ROOT / "alembic.ini"))
    command.upgrade(config, "head")
    command.downgrade(config, "base")
    engine = engine_for(db)
    assert inspect(engine).get_table_names() == ["alembic_version"]
    engine.dispose()
    command.upgrade(config, "head")


def test_backup_restores_committed_data_and_expires_only_old_snapshots(db, tmp_path):
    directory = tmp_path / "backups"
    today = date(2026, 12, 7)
    with TestClient(app), closing(sqlite3.connect(db)) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("INSERT INTO setting (name, value) VALUES ('test', 'saved')")
        conn.commit()
        expired = backup(db, directory, today - timedelta(days=14))
        retained = backup(db, directory, today - timedelta(days=13))
        unrelated = directory / "personal.sqlite3"
        unrelated.touch()
        target = backup(db, directory, today)
        assert retained.exists() and unrelated.exists() and not expired.exists()
        with closing(sqlite3.connect(target)) as snapshot:
            assert snapshot.execute("SELECT value FROM setting").fetchone() == ("saved",)
        assert backup(db, directory, today) == target
        with pytest.raises(sqlite3.Error):
            backup(tmp_path / "missing", directory, today)
        assert target.exists() and not (tmp_path / "missing").exists()
