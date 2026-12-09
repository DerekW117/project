"""Cache judgments independently of event membership."""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"


def upgrade():
    op.create_table("training_score",
        sa.Column("news_item_id", sa.Integer, sa.ForeignKey("news_item.id"), primary_key=True),
        sa.Column("importance", sa.Integer, nullable=False),
        sa.Column("confidence", sa.Float, nullable=False),
        sa.Column("impact", sa.String, nullable=False),
        sa.Column("model", sa.String, nullable=False),
        sa.Column("scored_at", sa.DateTime(timezone=True), nullable=False))


def downgrade():
    op.drop_table("training_score")
