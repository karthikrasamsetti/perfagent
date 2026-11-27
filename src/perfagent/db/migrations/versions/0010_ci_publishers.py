"""Add project-scoped CI publishers."""

import sqlalchemy as sa
from alembic import op

revision = "0010_ci_publishers"
down_revision = "0009_workspace_drafts"
branch_labels = None
depends_on = None


def upgrade():
    if sa.inspect(op.get_bind()).has_table("ci_publishers"):
        return
    op.create_table(
        "ci_publishers",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("project_id", sa.String(32), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("configuration_json", sa.Text(), nullable=False),
        sa.Column("last_run_id", sa.String(32), nullable=True),
    )
    op.create_index("ix_ci_publishers_project_id", "ci_publishers", ["project_id"])


def downgrade():
    op.drop_index("ix_ci_publishers_project_id", table_name="ci_publishers")
    op.drop_table("ci_publishers")
