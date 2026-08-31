"""Fail closed for missing/unlinked production SQLite databases."""

from pathlib import Path
import sqlite3

from sqlalchemy.engine import make_url


REQUIRED_TABLES = {"samples", "taxa", "taxonomy_abundance"}


def validate_sqlite_file(path: Path, *, full_check: bool = True) -> None:
    """Read only: never initialize a file when the deployment mount is wrong."""
    if not path.is_absolute():
        raise ValueError("Production SQLite path must be absolute.")
    if path.is_symlink() or not path.is_file():
        raise ValueError("SQLite database must be an existing regular file, not a symlink.")
    info = path.stat()
    if info.st_nlink == 0 or info.st_size == 0:
        raise ValueError("SQLite database is empty or unlinked; restore persistence before starting.")
    connection = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=5)
    try:
        connection.execute("PRAGMA query_only=ON")
        tables = {row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )}
        if not REQUIRED_TABLES.issubset(tables):
            raise ValueError("SQLite database is missing required EAAM tables.")
        if full_check and connection.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError("SQLite integrity check failed.")
    finally:
        connection.close()


def validate_production_database(database_url: str, app_env: str, *, full_check: bool = True) -> None:
    if app_env != "production":
        return
    url = make_url(database_url)
    if url.get_backend_name() != "sqlite":
        return
    if not url.database or url.database == ":memory:":
        raise ValueError("Production SQLite requires a persistent database file.")
    validate_sqlite_file(Path(url.database), full_check=full_check)
