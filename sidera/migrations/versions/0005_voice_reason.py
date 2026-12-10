"""Record voice provenance for training balance."""
from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"


def upgrade():
    op.add_column("feedback", sa.Column("voice_reason", sa.Boolean(), nullable=True))
    op.execute("UPDATE feedback SET voice_reason = 1 WHERE length(trim(audio_path)) > 0 AND length(trim(transcript)) > 0")


def downgrade():
    op.drop_column("feedback", "voice_reason")
