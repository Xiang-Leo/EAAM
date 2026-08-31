"""Only accept the isolated connection provided by the staging tool."""

from alembic import context

connection = context.config.attributes.get("connection")
if connection is None or not context.config.attributes.get("isolated_copy"):
    raise RuntimeError("Use scripts/stage_schema_migration.py; direct database migration is disabled")
if connection.dialect.name != "sqlite":
    raise RuntimeError("Only SQLite migrations have been validated")

context.configure(connection=connection, transactional_ddl=True)
with context.begin_transaction():
    context.run_migrations()
