"""Build a NEW migrated SQLite file; never migrate a live/source file in place."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))
from app.schema_version import (  # noqa: E402
    BASELINE, SCHEMA_HEAD, VERSION_TABLE, baseline_statements, expected_schema,
    require_current_schema, validate_schema,
)
from app.sqlite_backup import backup  # noqa: E402


def quoted(identifier):
    return '"' + identifier.replace('"', '""') + '"'


def row_fingerprints(connection, projection=None):
    """Hash every original column, in primary-key order; do not disclose values."""
    inspector = inspect(connection)
    if projection is None:
        projection = {
            table: [col["name"] for col in inspector.get_columns(table)]
            for table in inspector.get_table_names() if table != VERSION_TABLE
        }
    result = {}
    for table, columns in sorted(projection.items()):
        order = inspector.get_pk_constraint(table)["constrained_columns"] or columns
        sql = (f"SELECT {', '.join(map(quoted, columns))} FROM {quoted(table)} "
               f"ORDER BY {', '.join(map(quoted, order))}")
        digest = hashlib.sha256()
        count = 0
        for row in connection.exec_driver_sql(sql):
            digest.update(json.dumps(tuple(row), ensure_ascii=False, allow_nan=False,
                                     separators=(",", ":")).encode())
            digest.update(b"\n")
            count += 1
        result[table] = {"columns": columns, "rows": count, "sha256": digest.hexdigest()}
    return result


def upgrade_copy(connection):
    """Internal: caller must supply a disposable, isolated SQLite connection."""
    tables = set(inspect(connection).get_table_names())
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.attributes.update(connection=connection, isolated_copy=True)
    if not tables:
        command.upgrade(cfg, "head")
        return "empty_to_baseline"
    if VERSION_TABLE in tables:
        # Unknown/future revisions and drift are never blindly stamped over.
        revisions = connection.exec_driver_sql("SELECT version_num FROM alembic_version").all()
        if revisions == [(BASELINE,)]:
            validate_schema(connection, revision=BASELINE)
            command.upgrade(cfg, "head")
            return "upgraded_sample_dates"
        require_current_schema(connection)
        command.upgrade(cfg, "head")
        return "already_current"
    # Development databases may already have the current, unversioned ORM schema.
    columns = {column["name"] for column in inspect(connection).get_columns("samples")} if "samples" in tables else set()
    revision = SCHEMA_HEAD if "estimated_year_bp" in columns else BASELINE
    legacy = validate_schema(connection, allow_legacy=True, revision=revision)
    if legacy["missing_field_mapping"]:
        connection.exec_driver_sql("ALTER TABLE data_import_jobs ADD COLUMN field_mapping TEXT")
    missing = set(expected_schema()) - tables - {VERSION_TABLE}
    for statement in baseline_statements():
        table = re.match(r"CREATE TABLE (\w+)", statement)
        index = re.match(r"CREATE (?:UNIQUE )?INDEX \w+ ON (\w+)", statement)
        if (table and table[1] in missing) or (index and index[1] in missing):
            connection.exec_driver_sql(statement)
    # Inspect every present table before stamping, including keys and indexes.
    validate_schema(connection, allow_legacy=True, revision=revision)
    command.stamp(cfg, revision)
    command.upgrade(cfg, "head")
    return "verified_legacy_adoption"


def stage(source: Path | None, output: Path):
    output = output.absolute()
    if output.exists() or output.is_symlink():
        raise FileExistsError("Output already exists; choose a NEW file")
    if not output.parent.is_dir():
        raise ValueError("Output parent must already exist")
    if any((p / ".git").exists() for p in (output.parent.resolve(), *output.parent.resolve().parents)):
        raise ValueError("Migration output must be outside Git")
    if source is not None:
        source = source.absolute()
        if source.is_symlink() or not source.is_file() or not source.stat().st_size:
            raise ValueError("Source must be an existing, nonempty, nonsymlink database")
    with tempfile.TemporaryDirectory(prefix=".eaam-migration-", dir=output.parent) as directory:
        staged = Path(directory) / "staged.db"
        source_snapshot = backup(source, staged) if source is not None else None
        if source is None:
            staged.touch(mode=0o600)
        engine = create_engine(f"sqlite:///{staged}")
        try:
            with engine.connect() as connection:
                connection.exec_driver_sql("PRAGMA foreign_keys=ON")
                # Explicit BEGIN makes DDL transactional even on legacy sqlite3 drivers.
                connection.exec_driver_sql("BEGIN IMMEDIATE")
                tables = set(inspect(connection).get_table_names())
                if "data_import_jobs" in tables and connection.exec_driver_sql(
                    "SELECT 1 FROM data_import_jobs WHERE status IN ('pending','running') LIMIT 1"
                ).first():
                    raise ValueError("Active import jobs prevent migration")
                before = row_fingerprints(connection)
                action = upgrade_copy(connection)
                require_current_schema(connection)
                original = row_fingerprints(connection, {t: v["columns"] for t, v in before.items()})
                if original != before:
                    raise ValueError("Migration changed original data; output will not be published")
                after = row_fingerprints(connection)
                if any(v["rows"] for t, v in after.items() if t not in before):
                    raise ValueError("Unexpected data in a newly created table")
                if "data_import_jobs" in before and "field_mapping" not in before["data_import_jobs"]["columns"]:
                    if connection.exec_driver_sql(
                        "SELECT 1 FROM data_import_jobs WHERE field_mapping IS NOT NULL LIMIT 1"
                    ).first():
                        raise ValueError("Legacy mapping backfill must remain NULL")
                if connection.exec_driver_sql("PRAGMA foreign_key_check").all():
                    raise ValueError("Foreign-key check failed")
                if connection.exec_driver_sql("PRAGMA integrity_check").all() != [("ok",)]:
                    raise ValueError("Integrity check failed")
                connection.commit()
        finally:
            engine.dispose()
        result = backup(staged, output)
    return {
        **result, "schema_revision": SCHEMA_HEAD, "action": action,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source_snapshot": source_snapshot, "preserved_tables": before,
        "source_unchanged_by_tool": True,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    origin = parser.add_mutually_exclusive_group(required=True)
    origin.add_argument("--source-db", type=Path)
    origin.add_argument("--empty", action="store_true", help="Create an empty initialized database")
    parser.add_argument("--output-db", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(stage(args.source_db, args.output_db), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
