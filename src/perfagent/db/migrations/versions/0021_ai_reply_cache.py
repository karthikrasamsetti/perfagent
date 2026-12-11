"""AI reply cache, and what cached replies saved on traces (batch 4a)."""

import sqlalchemy as sa
from alembic import op

revision = "0021_ai_reply_cache"
down_revision = "0020_trace_costs"
branch_labels = None
depends_on = None

RULE = "org_id = current_setting('perfagent.org_id', true) OR current_setting('perfagent.org_bypass', true) = 'on'"


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "saved_usd" not in {column["name"] for column in inspector.get_columns("traces")}:
        with op.batch_alter_table("traces") as batch:
            batch.add_column(sa.Column("saved_usd", sa.Float(), nullable=True))
    if "ai_cache" not in inspector.get_table_names():
        op.create_table(
            "ai_cache",
            sa.Column("key", sa.String(length=64), primary_key=True),
            sa.Column("org_id", sa.String(length=32), nullable=False, server_default="local"),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("expires_at", sa.DateTime(), nullable=False),
            sa.Column("step", sa.String(length=40), nullable=False),
            sa.Column("provider", sa.String(length=30), nullable=False),
            sa.Column("model", sa.String(length=80), nullable=False),
            sa.Column("reply_json", sa.Text(), nullable=False),
            sa.Column("cost_usd", sa.Float(), nullable=True),
            sa.Column("hits", sa.Integer(), nullable=False),
        )
        op.create_index("ix_ai_cache_org_id", "ai_cache", ["org_id"])
        op.create_index("ix_ai_cache_expires_at", "ai_cache", ["expires_at"])
    if bind.dialect.name == "postgresql":
        op.execute("ALTER TABLE ai_cache ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE ai_cache FORCE ROW LEVEL SECURITY")
        op.execute("DROP POLICY IF EXISTS perfagent_org_isolation ON ai_cache")
        op.execute(f"CREATE POLICY perfagent_org_isolation ON ai_cache USING ({RULE}) WITH CHECK ({RULE})")


def downgrade():
    op.drop_table("ai_cache")
    with op.batch_alter_table("traces") as batch:
        batch.drop_column("saved_usd")
