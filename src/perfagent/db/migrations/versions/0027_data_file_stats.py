"""Column statistics of uploaded test data (F5): how often each column's values repeat.

Kept next to the file so readiness can warn that a "unique" run would reuse values
without parsing a large file again. Empty for files stored before this change.
Safe to run where the column already exists.
"""

import sqlalchemy as sa
from alembic import op

revision = "0027_data_file_stats"
down_revision = "0026_external_runs_finished_at"
branch_labels = None
depends_on = None


def upgrade():
    columns = sa.inspect(op.get_bind()).get_columns("data_files")
    if not any(column["name"] == "stats_json" for column in columns):
        with op.batch_alter_table("data_files") as batch:
            batch.add_column(sa.Column("stats_json", sa.Text(), nullable=False, server_default=""))


def downgrade():
    with op.batch_alter_table("data_files") as batch:
        batch.drop_column("stats_json")
