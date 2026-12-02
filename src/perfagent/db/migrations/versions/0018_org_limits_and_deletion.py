"""Per-organization limits and a waiting period before an organization is deleted (O5)."""

import sqlalchemy as sa
from alembic import op

revision = "0018_org_limits_and_deletion"
down_revision = "0017_row_level_security"
branch_labels = None
depends_on = None


def upgrade():
    columns = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("organizations")}
    if "limits_json" not in columns:
        op.add_column("organizations", sa.Column("limits_json", sa.Text(), nullable=False, server_default="{}"))
    if "deletion_after" not in columns:
        op.add_column("organizations", sa.Column("deletion_after", sa.DateTime(), nullable=True))


def downgrade():
    with op.batch_alter_table("organizations") as batch:
        batch.drop_column("deletion_after")
        batch.drop_column("limits_json")
