"""Create a verified SQLite online backup without replacing an existing backup."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile


def inventory(connection: sqlite3.Connection) -> dict:
    tables = [row[0] for row in connection.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    )]
    counts = {table: connection.execute(
        'SELECT COUNT(*) FROM "' + table.replace('"', '""') + '"'
    ).fetchone()[0] for table in tables}
    digest = hashlib.sha256()
    for statement in connection.iterdump():
        digest.update(statement.encode())
        digest.update(b"\n")
    return {"counts": counts, "logical_sha256": digest.hexdigest()}


def backup(source: Path, destination: Path) -> dict:
    source = source.absolute()
    destination = destination.absolute()
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("Backup destination already exists; choose a new filename.")
    if not source.is_file() or source.stat().st_size == 0:
        raise ValueError("Source database is missing or empty.")
    descriptor, temp_name = tempfile.mkstemp(prefix=".eaam-backup-", dir=destination.parent)
    os.close(descriptor)  # mkstemp creates a private 0600 file on the same filesystem.
    temp = Path(temp_name)
    src = dst = None
    try:
        src = sqlite3.connect(source.as_uri() + "?mode=ro", uri=True, timeout=10)
        dst = sqlite3.connect(temp)
        src.execute("BEGIN")
        src.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()
        src.backup(dst, pages=256, sleep=0.05)
        result = inventory(dst)
        if not {"samples", "taxa", "taxonomy_abundance"}.issubset(result["counts"]):
            raise ValueError("Source is not an initialized EAAM database.")
        if inventory(src) != result:
            raise ValueError("Backup content does not match the source read snapshot.")
        if dst.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("Backup integrity check failed.")
        if dst.execute("PRAGMA foreign_key_check").fetchall():
            raise ValueError("Backup foreign-key check failed.")
        result["schema_user_version"] = dst.execute("PRAGMA user_version").fetchone()[0]
        result["schema_revisions"] = (
            [row[0] for row in dst.execute("SELECT version_num FROM alembic_version ORDER BY version_num")]
            if "alembic_version" in result["counts"] else []
        )
        result["sqlite_version"] = sqlite3.sqlite_version
        dst.close()
        dst = None
        src.close()
        src = None
        with temp.open("rb") as handle:
            result["file_sha256"] = hashlib.file_digest(handle, "sha256").hexdigest()
            os.fsync(handle.fileno())
        # link is atomic and fails if another process has created the destination.
        os.link(temp, destination)
        result["bytes"] = destination.stat().st_size
        return result
    finally:
        if dst is not None:
            dst.close()
        if src is not None:
            src.close()
        temp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--destination", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(backup(args.source, args.destination), sort_keys=True))


if __name__ == "__main__":
    main()
