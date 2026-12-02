"""Sites an organization has proven it controls (phase O4), with row-level security on PostgreSQL."""

import sqlalchemy as sa
from alembic import op

revision = "0019_approved_targets"
down_revision = "0018_org_limits_and_deletion"
branch_labels = None
depends_on = None

RULE = ("org_id = current_setting('perfagent.org_id', true) "
        "OR current_setting('perfagent.org_bypass', true) = 'on'")


def upgrade():
    if "approved_targets" not in sa.inspect(op.get_bind()).get_table_names():
        op.create_table(
            "approved_targets",
            sa.Column("id", sa.String(length=32), primary_key=True),
            sa.Column("org_id", sa.String(length=32), nullable=False, server_default="local"),
            sa.Column("origin", sa.String(length=300), nullable=False),
            sa.Column("token", sa.String(length=64), nullable=False),
            sa.Column("created_by", sa.String(length=32), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("verified_at", sa.DateTime(), nullable=True),
        )
        op.create_index("ix_approved_targets_org_id", "approved_targets", ["org_id"])
        op.create_index("ix_approved_targets_origin", "approved_targets", ["origin"])
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE approved_targets ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE approved_targets FORCE ROW LEVEL SECURITY")
        op.execute("DROP POLICY IF EXISTS perfagent_org_isolation ON approved_targets")
        op.execute(f"CREATE POLICY perfagent_org_isolation ON approved_targets USING ({RULE}) WITH CHECK ({RULE})")


def downgrade():
    op.drop_table("approved_targets")
