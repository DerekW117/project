"""Separate human labels and predictions by editorial perspective."""
import json
import sqlalchemy as sa
from alembic import op
from app.markets import classify

revision = "0006"
down_revision = "0005"


def upgrade():
    op.add_column("feedback", sa.Column("perspective", sa.String(), nullable=False, server_default="美股"))
    op.create_index("uq_feedback_item_perspective", "feedback", ["news_item_id", "perspective"], unique=True)
    op.add_column("news_item", sa.Column("markets", sa.JSON(), nullable=False, server_default='["全球"]'))
    conn = op.get_bind()
    rows = conn.execute(sa.text("SELECT id,title,summary FROM news_item")).all()
    if rows:
        conn.execute(sa.text("UPDATE news_item SET markets=:tags WHERE id=:id"),
                     [{"tags":json.dumps(classify(n.title,n.summary)), "id":n.id} for n in rows])
    op.rename_table("training_score","old_score")
    op.create_table("training_score",
        sa.Column("news_item_id",sa.Integer,sa.ForeignKey("news_item.id"),primary_key=True),
        sa.Column("perspective",sa.String,primary_key=True,server_default="美股"),
        sa.Column("importance",sa.Integer,nullable=False),sa.Column("confidence",sa.Float,nullable=False),
        sa.Column("impact",sa.String,nullable=False),sa.Column("model",sa.String,nullable=False),
        sa.Column("scored_at",sa.DateTime(timezone=True),nullable=False))
    columns = "news_item_id,importance,confidence,impact,model,scored_at"
    op.execute(f"INSERT INTO training_score ({columns}) SELECT {columns} FROM old_score")
    op.drop_table("old_score")


def downgrade():
    conn = op.get_bind()
    for table in ("feedback", "training_score"):
        if conn.execute(sa.text(f"SELECT 1 FROM {table} WHERE perspective != '美股' LIMIT 1")).first():
            raise RuntimeError("已有中国市场数据，回退前请先导出并人工处理")
    with op.batch_alter_table("training_score", recreate="always",
            naming_convention={"pk":"pk_%(table_name)s"}) as batch:
        batch.drop_constraint("pk_training_score",type_="primary")
        batch.drop_column("perspective")
        batch.create_primary_key("pk_training_score",["news_item_id"])
    op.drop_index("uq_feedback_item_perspective",table_name="feedback")
    op.drop_column("feedback","perspective")
    op.drop_column("news_item","markets")
