"""Read-only host preflight; run before every production Compose deployment."""

import argparse
from pathlib import Path
import sqlite3


def check_state_dir(state_dir: Path, project_dir: Path) -> dict[str, int]:
    if not state_dir.is_absolute():
        raise ValueError("EAAM_STATE_DIR must be absolute.")
    state = state_dir.resolve()
    project = project_dir.resolve()
    if state == project or project in state.parents:
        raise ValueError("EAAM_STATE_DIR must be outside the Git checkout.")
    if any((parent / ".git").exists() for parent in (state, *state.parents)):
        raise ValueError("EAAM_STATE_DIR must not be within another Git checkout.")
    for child in (state / "database", state / "uploads"):
        if not child.is_dir() or child.is_symlink():
            raise ValueError(f"Missing or symlinked state directory: {child.name}")
    db = state / "database" / "ancient_calculus.db"
    if not db.is_file() or db.is_symlink() or db.stat().st_size == 0 or db.stat().st_nlink == 0:
        raise ValueError("Missing, empty, symlinked or unlinked database; restore it first.")
    connection = sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=5)
    try:
        connection.execute("PRAGMA query_only=ON")
        if connection.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError("Database integrity check failed.")
        return {table: connection.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
                for table in ("samples", "taxa", "taxonomy_abundance")}
    finally:
        connection.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", required=True, type=Path)
    parser.add_argument("--project-dir", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    print(check_state_dir(args.state_dir, args.project_dir))
