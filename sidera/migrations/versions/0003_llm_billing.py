"""Track in-flight reservations and uncertain charges across process restarts."""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"


def upgrade():
    op.add_column("llm_call", sa.Column("billing_state", sa.String(), nullable=False, server_default="estimated"))
    op.create_index("ix_llm_call_called_at", "llm_call", ["called_at"])


def downgrade():
    op.drop_index("ix_llm_call_called_at", table_name="llm_call")
    op.drop_column("llm_call", "billing_state")
