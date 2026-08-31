"""Read-only schema gate. Does not create tables, stamp versions or run migrations."""

import argparse
from pathlib import Path
import sys

from sqlalchemy import create_engine

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.schema_version import SCHEMA_HEAD, require_current_schema  # noqa: E402
from app.persistence import validate_sqlite_file  # noqa: E402


def check(database):
    database = database.absolute()
    validate_sqlite_file(database)
    engine = create_engine(f"sqlite:///{database.as_uri()}?mode=ro&uri=true")
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("PRAGMA query_only=ON")
            require_current_schema(connection)
            return {"schema_revision": SCHEMA_HEAD, "status": "ready"}
    finally:
        engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    args = parser.parse_args()
    print(check(args.database))
