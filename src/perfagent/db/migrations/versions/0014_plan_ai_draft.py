"""Keep the AI's original draft next to a plan for "Changes from the AI draft"."""

import sqlalchemy as sa
from alembic import op

revision = "0014_plan_ai_draft"
down_revision = "0013_external_run_timestamps"
branch_labels = None
depends_on = None


def upgrade():
    columns = sa.inspect(op.get_bind()).get_columns("plans")
    if "ai_draft_json" not in {column["name"] for column in columns}:
        op.add_column("plans", sa.Column("ai_draft_json", sa.Text(), nullable=True))


def downgrade():
    with op.batch_alter_table("plans") as batch:
        batch.drop_column("ai_draft_json")
