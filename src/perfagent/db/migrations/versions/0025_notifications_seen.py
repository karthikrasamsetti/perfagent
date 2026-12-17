"""Remember when each organization member last read notifications."""

import sqlalchemy as sa
from alembic import op

revision = "0025_notifications_seen"
down_revision = "0024_run_summaries"
branch_labels = None
depends_on = None


def upgrade():
    columns = sa.inspect(op.get_bind()).get_columns("memberships")
    if not any(column["name"] == "notifications_seen_at" for column in columns):
        op.add_column("memberships", sa.Column("notifications_seen_at", sa.DateTime(), nullable=True))


def downgrade():
    with op.batch_alter_table("memberships") as batch:
        batch.drop_column("notifications_seen_at")
