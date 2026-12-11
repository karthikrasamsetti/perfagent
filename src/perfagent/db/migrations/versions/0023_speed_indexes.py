"""Speed (batch 8): indexes for the per-run, per-plan and per-project AI reports."""

import sqlalchemy as sa
from alembic import op

revision = "0023_speed_indexes"
down_revision = "0022_trace_guard"
branch_labels = None
depends_on = None

INDEXES = (
    ("ix_traces_project_id", "traces", ["project_id"]),
    ("ix_traces_plan_id", "traces", ["plan_id"]),
    ("ix_traces_run_id", "traces", ["run_id"]),
)


def upgrade():
    existing = {index["name"] for index in sa.inspect(op.get_bind()).get_indexes("traces")}
    for name, table, columns in INDEXES:
        if name not in existing:
            op.create_index(name, table, columns)


def downgrade():
    for name, table, _ in reversed(INDEXES):
        op.drop_index(name, table_name=table)
