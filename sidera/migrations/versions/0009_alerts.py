"""Keep a single calendar entry through schedule changes."""
from alembic import op
import sqlalchemy as sa

revision="0009"
down_revision="0008"


def upgrade():
    op.add_column("calendar_event",sa.Column("alert_key",sa.String))
    op.add_column("calendar_event",sa.Column("alert_data",sa.JSON))
    op.create_index("calendar_alert","calendar_event",["alert_key"],unique=True)


def downgrade():
    op.drop_index("calendar_alert","calendar_event")
    op.drop_column("calendar_event","alert_data")
    op.drop_column("calendar_event","alert_key")
