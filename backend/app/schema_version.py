"""Read-only schema gates and the immutable SQLite baseline contract."""

from functools import lru_cache
from pathlib import Path
import sqlite3

from sqlalchemy import create_engine, inspect

BASELINE = "20260828_01"
SCHEMA_HEAD = "20261202_01"
VERSION_TABLE = "alembic_version"


def baseline_statements():
    """Read the frozen baseline, never today's ORM model definitions."""
    statement = ""
    for line in Path(__file__).with_name("schema_v1.sql").read_text().splitlines():
        if line.lstrip().startswith("--"):
            continue
        statement += line + "\n"
        if sqlite3.complete_statement(statement):
            yield statement.strip()
            statement = ""
    if statement.strip():
        raise ValueError("Incomplete baseline SQL")


def date_statements():
    return Path(__file__).with_name("schema_v2.sql").read_text().splitlines()


def schema_signature(connection):
    """Compare types, nullability, defaults, keys, indexes and checks, not rows."""
    if connection.dialect.name != "sqlite":
        raise ValueError("Only SQLite schema validation is supported")
    inspector = inspect(connection)
    if connection.exec_driver_sql(
        "SELECT name FROM sqlite_master WHERE type IN ('trigger', 'view')"
    ).first():
        raise ValueError("Unrecognized triggers or views; manual migration review required")
    signatures = {}
    for table in inspector.get_table_names():
        columns = {}
        for col in inspector.get_columns(table):
            columns[col["name"]] = (
                str(col["type"]).upper(), col["nullable"], col["default"],
                col.get("computed"),
            )
        indexes = sorted(
            (idx["name"], tuple(idx["column_names"]), bool(idx["unique"]),
             str(idx.get("dialect_options", {}).get("sqlite_where", "")))
            for idx in inspector.get_indexes(table)
        )
        foreign_keys = sorted(
            (tuple(fk["constrained_columns"]), fk["referred_table"],
             tuple(fk["referred_columns"]), tuple(sorted(fk.get("options", {}).items())))
            for fk in inspector.get_foreign_keys(table)
        )
        # STRICT/WITHOUT ROWID are not represented by ordinary reflection.
        table_flags = connection.exec_driver_sql(
            "SELECT wr, strict FROM pragma_table_list WHERE schema='main' AND name=?", (table,)
        ).one()
        raw_indexes = []
        for idx in connection.exec_driver_sql(
            "SELECT name, \"unique\", origin, partial FROM pragma_index_list(?)", (table,)
        ):
            parts = connection.exec_driver_sql(
                "SELECT name, desc, coll, key FROM pragma_index_xinfo(?) ORDER BY seqno", (idx[0],)
            ).all()
            raw_indexes.append((tuple(idx), tuple(tuple(part) for part in parts)))
        signatures[table] = {
            "columns": columns,
            "pk": tuple(inspector.get_pk_constraint(table)["constrained_columns"]),
            "unique": sorted(tuple(c["column_names"]) for c in inspector.get_unique_constraints(table)),
            "indexes": indexes, "foreign_keys": foreign_keys,
            "checks": sorted(c["sqltext"] for c in inspector.get_check_constraints(table)),
            "flags": tuple(table_flags),
            "raw_indexes": sorted(raw_indexes),
        }
    return signatures


@lru_cache(maxsize=2)
def expected_schema(revision=SCHEMA_HEAD):
    reference = create_engine("sqlite://")
    try:
        with reference.begin() as connection:
            for statement in baseline_statements():
                connection.exec_driver_sql(statement)
            connection.exec_driver_sql(
                "CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL PRIMARY KEY)"
            )
            if revision == SCHEMA_HEAD:
                for statement in date_statements():
                    connection.exec_driver_sql(statement)
            return schema_signature(connection)
    finally:
        reference.dispose()


def validate_schema(connection, *, allow_legacy=False, revision=SCHEMA_HEAD):
    actual = schema_signature(connection)
    expected = expected_schema(revision)
    business = set(expected) - {VERSION_TABLE}
    tables = set(actual)
    missing_mapping = False
    if allow_legacy and VERSION_TABLE not in tables:
        allowed = (
            {"samples", "taxa", "taxonomy_abundance"},
            business - {"dataset_releases", "sample_evidence"},
            business,
        )
        if tables not in allowed:
            raise ValueError("Unrecognized legacy table set; refusing automatic adoption")
    elif tables != set(expected):
        raise ValueError("Schema table set differs from the reviewed revision")
    for table, observed in actual.items():
        wanted = expected[table]
        if allow_legacy and VERSION_TABLE not in tables and table == "data_import_jobs":
            if "field_mapping" not in observed["columns"]:
                wanted = {**wanted, "columns": dict(wanted["columns"])}
                del wanted["columns"]["field_mapping"]
                missing_mapping = True
        if observed != wanted:
            raise ValueError(f"Schema drift in {table}; manual review required")
    return {"tables": tables, "missing_field_mapping": missing_mapping}


def require_current_revision(connection):
    rows = connection.exec_driver_sql("SELECT version_num FROM alembic_version").all()
    if rows != [(SCHEMA_HEAD,)]:
        raise ValueError("Database schema revision is not current; stage a verified migration first")


def require_current_schema(connection):
    require_current_revision(connection)
    validate_schema(connection)
