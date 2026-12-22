"""Read-only client share links (F7), with row-level security on PostgreSQL.

Only the token's sha256 is stored. Safe to run where the table already exists.
"""

import sqlalchemy as sa
from alembic import op

revision = "0028_share_links"
down_revision = "0027_data_file_stats"
branch_labels = None
depends_on = None

RULE = "org_id = current_setting('perfagent.org_id', true) OR current_setting('perfagent.org_bypass', true) = 'on'"


def upgrade():
    if "share_links" not in sa.inspect(op.get_bind()).get_table_names():
        op.create_table(
            "share_links",
            sa.Column("id", sa.String(length=32), primary_key=True),
            sa.Column("org_id", sa.String(length=32), nullable=False, server_default="local"),
            sa.Column("project_id", sa.String(length=32), nullable=False),
            sa.Column("kind", sa.String(length=20), nullable=False),
            sa.Column("run_id", sa.String(length=64), nullable=False, server_default=""),
            sa.Column("environment", sa.String(length=100), nullable=False, server_default=""),
            sa.Column("client_name", sa.String(length=80), nullable=False, server_default=""),
            sa.Column("token_hash", sa.String(length=64), nullable=False, unique=True),
            sa.Column("html", sa.Text(), nullable=False, server_default=""),
            sa.Column("render_version", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("created_by", sa.String(length=255), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("expires_at", sa.DateTime(), nullable=False),
            sa.Column("revoked_at", sa.DateTime(), nullable=True),
            sa.Column("view_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("last_opened_at", sa.DateTime(), nullable=True),
            sa.Column("last_audited_at", sa.DateTime(), nullable=True),
        )
        op.create_index("ix_share_links_org_id", "share_links", ["org_id"])
        op.create_index("ix_share_links_org_project", "share_links", ["org_id", "project_id"])
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE share_links ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE share_links FORCE ROW LEVEL SECURITY")
        op.execute("DROP POLICY IF EXISTS perfagent_org_isolation ON share_links")
        op.execute(f"CREATE POLICY perfagent_org_isolation ON share_links USING ({RULE}) WITH CHECK ({RULE})")


def downgrade():
    op.drop_table("share_links")
