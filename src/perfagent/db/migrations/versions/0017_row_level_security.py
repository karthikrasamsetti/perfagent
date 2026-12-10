"""PostgreSQL row-level security on every customer table (phase O3).

The database itself refuses rows of another organization, even to code that bypasses the
ORM filter. Each transaction states its organization with
``set_config('perfagent.org_id', …, true)`` (see db/models.py); platform tasks that must
see every organization set ``perfagent.org_bypass`` to ``on``. FORCE applies the policy
to the table owner too, so the application role is bound by it. Run the application as an
ordinary role: PostgreSQL superusers and roles with BYPASSRLS skip every policy.
SQLite has no row-level security; there the ORM filter is the protection.
"""

from alembic import op

revision = "0017_row_level_security"
down_revision = "0016_members"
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
POLICY = "perfagent_org_isolation"
RULE = "org_id = current_setting('perfagent.org_id', true) OR current_setting('perfagent.org_bypass', true) = 'on'"


def upgrade():
    if op.get_bind().dialect.name != "postgresql":
        return
    for table in TENANT_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"DROP POLICY IF EXISTS {POLICY} ON {table}")
        op.execute(f"CREATE POLICY {POLICY} ON {table} USING ({RULE}) WITH CHECK ({RULE})")


def downgrade():
    if op.get_bind().dialect.name != "postgresql":
        return
    for table in TENANT_TABLES:
        op.execute(f"DROP POLICY IF EXISTS {POLICY} ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
