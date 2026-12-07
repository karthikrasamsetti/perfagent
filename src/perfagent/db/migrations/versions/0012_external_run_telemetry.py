"""Repair external_runs tables created by an early draft of 0011.

That draft had an ``import_status`` column and no ``latest_telemetry``. Databases
already stamped 0011 never re-ran the corrected migration, so align them here.
Fresh databases created by the final 0011 are left unchanged.
"""

import sqlalchemy as sa
from alembic import op

revision = "0012_external_run_telemetry"
down_revision = "0011_external_runs"
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table("external_runs"):
        return
    columns = {column["name"] for column in inspector.get_columns("external_runs")}
    if "latest_telemetry" not in columns:
        op.add_column("external_runs", sa.Column("latest_telemetry", sa.JSON()))
    if "import_status" in columns:
        with op.batch_alter_table("external_runs") as batch:
            batch.drop_column("import_status")
    indexes = {index["name"] for index in inspector.get_indexes("external_runs")}
    for column in ("project_id", "next_check"):
        if "ix_external_runs_" + column not in indexes:
            op.create_index("ix_external_runs_" + column, "external_runs", [column])


def downgrade():
    pass
