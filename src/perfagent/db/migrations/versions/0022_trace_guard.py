"""What the guardrails did on each AI call, for the run's guardrail report (batch 5)."""

import sqlalchemy as sa
from alembic import op

revision = "0022_trace_guard"
down_revision = "0021_ai_reply_cache"
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    if "guard_json" not in {column["name"] for column in inspector.get_columns("traces")}:
        with op.batch_alter_table("traces") as batch:
            batch.add_column(sa.Column("guard_json", sa.Text(), nullable=False, server_default=""))


def downgrade():
    with op.batch_alter_table("traces") as batch:
        batch.drop_column("guard_json")
