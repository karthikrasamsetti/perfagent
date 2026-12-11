"""Speed (batch 8): summary columns on saved runs, so lists filter without reading every
report, and indexes for the newest-runs-first lists.

Safe to run on a database that already has some of these (each part is checked first).
"""

import sqlalchemy as sa
from alembic import op

revision = "0024_run_summaries"
down_revision = "0023_speed_indexes"
branch_labels = None
depends_on = None

INDEXES = (
    ("ix_run_results_org_created", "run_results", ["org_id", "created_at"]),
    ("ix_run_results_org_plan_created", "run_results", ["org_id", "plan_id", "created_at"]),
)


def _columns():
    return (
        sa.Column("run_status", sa.String(length=20), nullable=False, server_default="finished"),
        sa.Column("run_mode", sa.String(length=20), nullable=False, server_default="full"),
        sa.Column("is_sample", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("release_label", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("environment", sa.String(length=120), nullable=False, server_default=""),
    )


COLUMNS = _columns()


def _backfill(bind) -> None:
    from perfagent.db.models import run_summary

    runs = sa.table(
        "run_results",
        sa.column("id", sa.String),
        sa.column("report_json", sa.Text),
        *(sa.column(column.name, column.type) for column in COLUMNS),
    )
    last = ""
    while True:
        rows = bind.execute(
            sa.select(runs.c.id, runs.c.report_json).where(runs.c.id > last).order_by(runs.c.id).limit(200)
        ).all()
        if not rows:
            return
        for run_id, report_json in rows:
            bind.execute(sa.update(runs).where(runs.c.id == run_id).values(**run_summary(report_json)))
        last = rows[-1][0]


def upgrade():
    bind = op.get_bind()
    existing = {column["name"] for column in sa.inspect(bind).get_columns("run_results")}
    added = [column for column in _columns() if column.name not in existing]
    if added:
        with op.batch_alter_table("run_results") as batch:
            for column in added:
                batch.add_column(column)
        _backfill(bind)
    indexes = {index["name"] for index in sa.inspect(bind).get_indexes("run_results")}
    for name, table, columns in INDEXES:
        if name not in indexes:
            op.create_index(name, table, columns)


def downgrade():
    for name, table, _ in reversed(INDEXES):
        op.drop_index(name, table_name=table)
    with op.batch_alter_table("run_results") as batch:
        for column in reversed(COLUMNS):
            batch.drop_column(column.name)
