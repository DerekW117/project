"""Cache billing, call attribution and per-market scoring diagnostics."""
from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"


def upgrade():
    for name, kind in (("origin", sa.String), ("cache_hit", sa.Integer), ("cache_miss", sa.Integer)):
        op.add_column("llm_call", sa.Column(name, kind(), nullable=True))
    op.create_table("score_audit",
        sa.Column("news_item_id", sa.Integer, sa.ForeignKey("news_item.id"), primary_key=True),
        sa.Column("perspective", sa.String, primary_key=True),
        sa.Column("reason", sa.String, nullable=False),
        sa.Column("failures", sa.Integer, nullable=False),
        sa.Column("representative", sa.Integer))


def downgrade():
    op.drop_table("score_audit")
    for name in ("origin", "cache_hit", "cache_miss"):
        op.drop_column("llm_call", name)
