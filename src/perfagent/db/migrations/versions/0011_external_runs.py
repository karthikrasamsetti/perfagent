"""Persist external run status, approved workload, polling lease and latest sample."""

import sqlalchemy as sa
from alembic import op

revision = "0011_external_runs"
down_revision = "0010_ci_publishers"
branch_labels = None
depends_on = None


def upgrade():
    if sa.inspect(op.get_bind()).has_table("external_runs"):
        return
    op.create_table(
        "external_runs",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("project_id", sa.String(32), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("plan_id", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("configuration", sa.JSON(), nullable=False),
        sa.Column("release", sa.String(100), nullable=False),
        sa.Column("latest_telemetry", sa.JSON()),
        sa.Column("provider_run", sa.String(32)),
        sa.Column("phase", sa.String(32), nullable=False),
        sa.Column("conclusion", sa.String(32)),
        sa.Column("report_id", sa.String(32)),
        sa.Column("detail", sa.Text(), nullable=False),
        sa.Column("failures", sa.Integer(), nullable=False),
        sa.Column("next_check", sa.Float()),
    )
    for column in ("project_id", "next_check"):
        op.create_index("ix_external_runs_" + column, "external_runs", [column])


def downgrade():
    op.drop_table("external_runs")
