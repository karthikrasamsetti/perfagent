"""When a pipeline run finished, set once, so notifications keep a stable time.

``updated_at`` moves on every import retry; a notification timed by it came back as
unread after "Mark all read". Safe to run where the column or index already exists.
"""

import sqlalchemy as sa
from alembic import op

revision = "0026_external_runs_finished_at"
down_revision = "0025_notifications_seen"
branch_labels = None
depends_on = None

INDEX = "ix_external_runs_org_finished"


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not any(column["name"] == "finished_at" for column in inspector.get_columns("external_runs")):
        with op.batch_alter_table("external_runs") as batch:
            batch.add_column(sa.Column("finished_at", sa.DateTime(), nullable=True))
    runs = sa.table(
        "external_runs",
        sa.column("finished_at", sa.DateTime),
        sa.column("updated_at", sa.DateTime),
        sa.column("created_at", sa.DateTime),
        sa.column("conclusion", sa.String),
    )
    bind.execute(
        sa.update(runs)
        .where(runs.c.finished_at.is_(None), runs.c.conclusion.is_not(None), runs.c.conclusion != "")
        .values(finished_at=sa.func.coalesce(runs.c.updated_at, runs.c.created_at))
    )
    if not any(index["name"] == INDEX for index in sa.inspect(bind).get_indexes("external_runs")):
        op.create_index(INDEX, "external_runs", ["org_id", "finished_at"])


def downgrade():
    with op.batch_alter_table("external_runs") as batch:
        batch.drop_index(INDEX)
        batch.drop_column("finished_at")
