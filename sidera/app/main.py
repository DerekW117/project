from contextlib import asynccontextmanager

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from fastapi import FastAPI, HTTPException
from sqlalchemy.exc import SQLAlchemyError

from app.db.connection import ROOT, database_path, engine_for
from app.providers.api import router


@asynccontextmanager
async def lifespan(app):
    config = Config(str(ROOT / "alembic.ini"))
    command.upgrade(config, "head")
    app.state.head = ScriptDirectory.from_config(config).get_current_head()
    app.state.engine = engine_for(database_path())
    try:
        yield
    finally:
        app.state.engine.dispose()


app = FastAPI(title="Sidera", lifespan=lifespan)
app.include_router(router)


@app.get("/api/health")
def health():
    try:
        with app.state.engine.connect() as connection:
            revision = MigrationContext.configure(connection).get_current_revision()
    except SQLAlchemyError as exc:
        raise HTTPException(503, "Database unavailable") from exc
    if revision != app.state.head:
        raise HTTPException(503, "Schema migration required")
    return {"status": "ok", "database": "ok", "revision": revision}
