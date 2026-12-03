"""Keep BP measurements, uncertainty and source identifiers alongside calendar years."""
from alembic import op
from app.schema_version import date_statements

revision = "20261202_01"
down_revision = "20260828_01"


def upgrade():
    for statement in date_statements():
        op.execute(statement)


def downgrade():
    raise RuntimeError("Please restore a verified pre-migration snapshot to preserve dating evidence")
