from alembic import context
from app.db.connection import database_path, engine_for
from app.db.models import SQLModel

engine = engine_for(database_path())
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=SQLModel.metadata)
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
