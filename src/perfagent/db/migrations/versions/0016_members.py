"""Users, organization memberships with roles, and invitations (phase O2)."""

import sqlalchemy as sa
from alembic import op

revision = "0016_members"
down_revision = "0015_organizations"
branch_labels = None
depends_on = None


def upgrade():
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "users" not in tables:
        op.create_table(
            "users",
            sa.Column("id", sa.String(length=32), primary_key=True),
            sa.Column("subject", sa.String(length=255), nullable=False, unique=True),
            sa.Column("email", sa.String(length=255), nullable=False),
            sa.Column("name", sa.String(length=120), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
    if "memberships" not in tables:
        op.create_table(
            "memberships",
            sa.Column("id", sa.String(length=32), primary_key=True),
            sa.Column(
                "org_id", sa.String(length=32), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
            ),
            sa.Column("user_id", sa.String(length=32), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("role", sa.String(length=20), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("org_id", "user_id", name="uq_memberships_org_user"),
        )
        op.create_index("ix_memberships_org_id", "memberships", ["org_id"])
        op.create_index("ix_memberships_user_id", "memberships", ["user_id"])
    if "invitations" not in tables:
        op.create_table(
            "invitations",
            sa.Column("id", sa.String(length=32), primary_key=True),
            sa.Column(
                "org_id", sa.String(length=32), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
            ),
            sa.Column("email", sa.String(length=255), nullable=False),
            sa.Column("role", sa.String(length=20), nullable=False),
            sa.Column("token_hash", sa.String(length=64), nullable=False, unique=True),
            sa.Column("created_by", sa.String(length=32), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("expires_at", sa.DateTime(), nullable=False),
            sa.Column("accepted_at", sa.DateTime(), nullable=True),
        )
        op.create_index("ix_invitations_org_id", "invitations", ["org_id"])


def downgrade():
    op.drop_table("invitations")
    op.drop_table("memberships")
    op.drop_table("users")
