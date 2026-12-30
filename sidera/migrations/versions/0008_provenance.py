"""Conservative provenance of historical feedback."""
from alembic import op
import sqlalchemy as sa

revision = "0008"
down_revision = "0007"


def upgrade():
    op.add_column("feedback", sa.Column("provenance",sa.String,nullable=False,server_default="unknown"))
    op.execute("""UPDATE feedback SET provenance=CASE
      WHEN perspective='中国市场' AND created_at>='2026-12-28 16:06' AND created_at<'2026-12-28 16:08'
        THEN 'codex_draft'
      WHEN transcript LIKE '%Codex%' OR transcript LIKE '%代标%' THEN
        'codex_draft'
      WHEN voice_reason=1 AND trim(transcript)<>'' THEN 'derek'
      ELSE 'unknown' END""")


def downgrade():
    op.drop_column("feedback","provenance")
