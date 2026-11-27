"""Persist separate Describe and Review drafts."""

import sqlalchemy as sa
from alembic import op

revision = "0009_workspace_drafts"
down_revision = "0008_run_checkpoints"
branch_labels = None
depends_on = None


def upgrade():
    if sa.inspect(op.get_bind()).has_table("workspace_drafts"):
        return
    op.create_table(
        "workspace_drafts",
        sa.Column("project_id", sa.String(32), sa.ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("draft_key", sa.String(40), primary_key=True),
        sa.Column("payload_json", sa.Text(), nullable=False),
    )


def downgrade():
    op.drop_table("workspace_drafts")
