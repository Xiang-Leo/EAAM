"""Read-only per-record verification of an authoritative release against sources."""

import argparse
import json
from pathlib import Path
import sqlite3

from stage_authoritative_import import verify_data


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, required=True)
    parser.add_argument('--source-dir', type=Path, required=True)
    args = parser.parse_args()
    with sqlite3.connect(args.database.resolve().as_uri() + '?mode=ro', uri=True) as connection:
        connection.execute('PRAGMA query_only=ON')
        connection.execute('BEGIN')
        print(json.dumps(verify_data(connection, args.source_dir), indent=2))
