"""Frozen, reviewed 13-table EAAM SQLite baseline."""

from alembic import op
from app.schema_version import baseline_statements

revision = "20260828_01"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    for statement in baseline_statements():
        op.execute(statement)


def downgrade():
    raise RuntimeError("Baseline downgrade would delete data; restore a verified pre-migration snapshot")
