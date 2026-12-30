from contextlib import asynccontextmanager
from fastapi.staticfiles import StaticFiles
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.responses import JSONResponse
from app.providers.llm.api import router as model_router
from app.providers.llm.gateway import Gateway


from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from fastapi import FastAPI, HTTPException
from sqlalchemy.exc import SQLAlchemyError

from app.db.connection import ROOT, database_path, engine_for
from app.training.api import router as training_router
from app.training.jobs import schedule
from app.providers.api import router


@asynccontextmanager
async def lifespan(app):
    config = Config(str(ROOT / "alembic.ini"))
    command.upgrade(config, "head")
    app.state.head = ScriptDirectory.from_config(config).get_current_head()
    app.state.engine = engine_for(database_path())
    app.state.gateway = Gateway(app.state.engine)
    scheduler = schedule(app.state.engine, app.state.gateway)
    try:
        yield
    finally:
        scheduler.shutdown(wait=False)
        await app.state.gateway.local.close()
        app.state.engine.dispose()


app = FastAPI(title="Sidera", lifespan=lifespan)
app.include_router(router)
from app.event_search import router as calendar_router
app.include_router(calendar_router)
from app.alerts import router as alerts_router
app.include_router(alerts_router)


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


# The SPA is built by Vite before deployment.

app.include_router(training_router)
app.include_router(model_router)
app.mount("/train", StaticFiles(directory=ROOT / "frontend/dist", html=True, check_dir=False), name="training")
app.mount("/settings", StaticFiles(directory=ROOT / "frontend/dist", html=True, check_dir=False), name="settings")


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    if request.url.path == "/api/settings/keys":
        return JSONResponse({"detail":"请填写模型和完整密钥"}, status_code=422)
    return await request_validation_exception_handler(request, exc)
