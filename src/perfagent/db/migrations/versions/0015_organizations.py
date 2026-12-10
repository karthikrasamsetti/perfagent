"""Organizations: every customer row belongs to one.

Creates ``organizations`` with the built-in ``local`` organization, adds a non-null
``org_id`` (default ``local``) with an index to every customer table, and makes saved
integration settings unique per organization instead of globally. Existing data is kept
and assigned to ``local``.
"""

from datetime import datetime, timezone

import sqlalchemy as sa
from alembic import op

revision = "0015_organizations"
down_revision = "0014_plan_ai_draft"
branch_labels = None
depends_on = None

TENANT_TABLES = (
    "projects",
    "external_runs",
    "ci_publishers",
    "workspace_drafts",
    "test_workloads",
    "plans",
    "scripts",
    "data_files",
    "script_snapshots",
    "script_verifications",
    "run_checkpoints",
    "run_results",
    "release_policies",
    "audit",
    "sla_profiles",
    "traces",
    "integration_settings",
    "chat_sessions",
    "run_records",
)


def upgrade():
    inspector = sa.inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    if "organizations" not in tables:
        organizations = op.create_table(
            "organizations",
            sa.Column("id", sa.String(length=32), primary_key=True),
            sa.Column("slug", sa.String(length=64), nullable=False, unique=True),
            sa.Column("name", sa.String(length=120), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
        op.bulk_insert(
            organizations,
            [
                {
                    "id": "local",
                    "slug": "local",
                    "name": "Local workspace",
                    "created_at": datetime.now(timezone.utc).replace(tzinfo=None),
                }
            ],
        )
    for table in TENANT_TABLES:
        if table not in tables:
            continue
        if "org_id" not in {column["name"] for column in inspector.get_columns(table)}:
            op.add_column(table, sa.Column("org_id", sa.String(length=32), nullable=False, server_default="local"))
            op.create_index(f"ix_{table}_org_id", table, ["org_id"])
    indexes = {index["name"]: index for index in inspector.get_indexes("integration_settings")}
    if indexes.get("ix_integration_settings_plan_id", {}).get("unique"):
        with op.batch_alter_table("integration_settings") as batch:
            batch.drop_index("ix_integration_settings_plan_id")
            batch.create_index("ix_integration_settings_plan_id", ["plan_id"])
            batch.create_unique_constraint("uq_integration_settings_org_plan", ["org_id", "plan_id"])


def downgrade():
    with op.batch_alter_table("integration_settings") as batch:
        batch.drop_constraint("uq_integration_settings_org_plan", type_="unique")
        batch.drop_index("ix_integration_settings_plan_id")
        batch.create_index("ix_integration_settings_plan_id", ["plan_id"], unique=True)
    for table in TENANT_TABLES:
        with op.batch_alter_table(table) as batch:
            batch.drop_index(f"ix_{table}_org_id")
            batch.drop_column("org_id")
    op.drop_table("organizations")
