"""Record when an external run was first seen running, when its state last changed,
and which commit the provider actually tested."""

import sqlalchemy as sa
from alembic import op

revision = "0013_external_run_timestamps"
down_revision = "0012_external_run_telemetry"
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table("external_runs"):
        return
    columns = {column["name"] for column in inspector.get_columns("external_runs")}
    for name in ("started_at", "updated_at"):
        if name not in columns:
            op.add_column("external_runs", sa.Column(name, sa.DateTime()))
    if "run_commit" not in columns:
        op.add_column("external_runs", sa.Column("run_commit", sa.String(40)))


def downgrade():
    with op.batch_alter_table("external_runs") as batch:
        batch.drop_column("run_commit")
        batch.drop_column("updated_at")
        batch.drop_column("started_at")
