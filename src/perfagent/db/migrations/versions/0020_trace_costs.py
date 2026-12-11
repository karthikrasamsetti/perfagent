"""AI spend on traces: job, provider, cost and what each call was for (batch 3b)."""

import sqlalchemy as sa
from alembic import op

revision = "0020_trace_costs"
down_revision = "0019_approved_targets"
branch_labels = None
depends_on = None


def _columns():
    return (
        sa.Column("job", sa.String(length=20), nullable=False, server_default=""),
        sa.Column("provider", sa.String(length=30), nullable=False, server_default=""),
        sa.Column("cost_usd", sa.Float(), nullable=True),
        sa.Column("project_id", sa.String(length=64), nullable=True),
        sa.Column("plan_id", sa.String(length=64), nullable=True),
        sa.Column("run_id", sa.String(length=64), nullable=True),
    )


def upgrade():
    existing = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("traces")}
    with op.batch_alter_table("traces") as batch:
        for column in _columns():
            if column.name not in existing:
                batch.add_column(column)


def downgrade():
    with op.batch_alter_table("traces") as batch:
        for column in _columns():
            batch.drop_column(column.name)
