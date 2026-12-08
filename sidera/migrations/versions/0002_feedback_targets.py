"""Allow feedback on unpublished candidates as well as clustered events."""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"


def upgrade():
    with op.batch_alter_table("feedback") as batch:
        batch.alter_column("event_id", existing_type=sa.Integer(), nullable=True)
        batch.add_column(sa.Column("news_item_id", sa.Integer(), nullable=True))
        batch.create_foreign_key("feedback_news_item", "news_item", ["news_item_id"], ["id"])
        batch.create_check_constraint("feedback_target", "event_id IS NOT NULL OR news_item_id IS NOT NULL")


def downgrade():
    if op.get_bind().execute(sa.text("SELECT 1 FROM feedback WHERE news_item_id IS NOT NULL LIMIT 1")).first():
        raise RuntimeError("Downgrade would discard raw-news feedback links")
    with op.batch_alter_table("feedback") as batch:
        batch.drop_constraint("feedback_target", type_="check")
        batch.drop_constraint("feedback_news_item", type_="foreignkey")
        batch.drop_column("news_item_id")
        batch.alter_column("event_id", existing_type=sa.Integer(), nullable=False)
