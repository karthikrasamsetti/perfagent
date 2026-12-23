"""Project environments and the encrypted secret store (F8), with row-level security on PostgreSQL.

Also removes plain OAuth client secrets from saved workspace drafts: every ``auth`` object's
non-empty ``client_secret`` that is not already a ``${...}`` reference becomes the marker
``${kept:client_secret}``. Saving the plan swaps the marker back from the saved plan, so the
value lives only in the plan row (and its snapshots, which are not changed). The draft scrub
is not undone by a downgrade.

Safe to run where the tables already exist.
"""

import json

import sqlalchemy as sa
from alembic import op

revision = "0029_environments_secrets"
down_revision = "0028_share_links"
branch_labels = None
depends_on = None

RULE = "org_id = current_setting('perfagent.org_id', true) OR current_setting('perfagent.org_bypass', true) = 'on'"
KEPT_CLIENT_SECRET = "${kept:client_secret}"
TABLES = ("project_environments", "project_secrets")


def _scrub(value) -> bool:
    """Replace plain auth.client_secret values in place; True when anything changed."""
    changed = False
    if isinstance(value, dict):
        auth = value.get("auth")
        if isinstance(auth, dict):
            secret = auth.get("client_secret")
            if isinstance(secret, str) and secret and not secret.startswith("${"):
                auth["client_secret"] = KEPT_CLIENT_SECRET
                changed = True
        for item in value.values():
            changed = _scrub(item) or changed
    elif isinstance(value, list):
        for item in value:
            changed = _scrub(item) or changed
    return changed


def _scrub_drafts(bind) -> None:
    if "workspace_drafts" not in sa.inspect(bind).get_table_names():
        return
    drafts = sa.table(
        "workspace_drafts",
        sa.column("org_id", sa.String),
        sa.column("project_id", sa.String),
        sa.column("draft_key", sa.String),
        sa.column("payload_json", sa.Text),
    )
    rows = bind.execute(
        sa.select(drafts.c.org_id, drafts.c.project_id, drafts.c.draft_key, drafts.c.payload_json).where(
            drafts.c.payload_json.like("%client_secret%")
        )
    ).all()
    for org_id, project_id, draft_key, payload_json in rows:
        try:
            payload = json.loads(payload_json)
        except (TypeError, ValueError):
            continue
        if _scrub(payload):
            bind.execute(
                drafts.update()
                .where(drafts.c.org_id == org_id, drafts.c.project_id == project_id, drafts.c.draft_key == draft_key)
                .values(payload_json=json.dumps(payload, separators=(",", ":")))
            )


def upgrade():
    bind = op.get_bind()
    existing = sa.inspect(bind).get_table_names()
    if "project_environments" not in existing:
        op.create_table(
            "project_environments",
            sa.Column("id", sa.String(length=32), primary_key=True),
            sa.Column("org_id", sa.String(length=32), nullable=False, server_default="local"),
            sa.Column("project_id", sa.String(length=32), nullable=False),
            sa.Column("name", sa.String(length=40), nullable=False),
            sa.Column("name_lower", sa.String(length=40), nullable=False),
            sa.Column("target_base_url", sa.String(length=500), nullable=False),
            sa.Column("extra_origins_json", sa.Text(), nullable=False, server_default="[]"),
            sa.Column("data_file_id", sa.String(length=32), nullable=False, server_default=""),
            sa.Column("max_users", sa.Integer(), nullable=True),
            sa.Column("max_rps", sa.Integer(), nullable=True),
            sa.Column("production", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("created_by", sa.String(length=255), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("org_id", "project_id", "name_lower", name="uq_project_environments_org_project_name"),
        )
        op.create_index("ix_project_environments_org_id", "project_environments", ["org_id"])
        op.create_index("ix_project_environments_project_id", "project_environments", ["project_id"])
    if "project_secrets" not in existing:
        op.create_table(
            "project_secrets",
            sa.Column("id", sa.String(length=32), primary_key=True),
            sa.Column("org_id", sa.String(length=32), nullable=False, server_default="local"),
            sa.Column("project_id", sa.String(length=32), nullable=False),
            sa.Column("environment_id", sa.String(length=32), nullable=False, server_default=""),
            sa.Column("name", sa.String(length=40), nullable=False),
            sa.Column("purpose", sa.String(length=10), nullable=False, server_default="request"),
            sa.Column("ciphertext", sa.Text(), nullable=False),
            sa.Column("key_id", sa.String(length=8), nullable=False),
            sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("created_by", sa.String(length=255), nullable=False, server_default=""),
            sa.Column("updated_by", sa.String(length=255), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint(
                "org_id", "project_id", "environment_id", "purpose", "name", name="uq_project_secrets_scope_name"
            ),
        )
        op.create_index("ix_project_secrets_org_id", "project_secrets", ["org_id"])
        op.create_index("ix_project_secrets_project_id", "project_secrets", ["project_id"])
    if bind.dialect.name == "postgresql":
        for table in TABLES:
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
            op.execute(f"DROP POLICY IF EXISTS perfagent_org_isolation ON {table}")
            op.execute(f"CREATE POLICY perfagent_org_isolation ON {table} USING ({RULE}) WITH CHECK ({RULE})")
    _scrub_drafts(bind)


def downgrade():
    op.drop_table("project_secrets")
    op.drop_table("project_environments")
