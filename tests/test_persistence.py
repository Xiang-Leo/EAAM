from pathlib import Path
import sqlite3

import pytest

from app.persistence import validate_production_database, validate_sqlite_file
from scripts.check_persistence import check_state_dir
from scripts.backup_sqlite import backup


def seed_db(path):
    with sqlite3.connect(path) as connection:
        for name in ("samples", "taxa", "taxonomy_abundance"):
            connection.execute(f'CREATE TABLE "{name}" (id INTEGER PRIMARY KEY)')
        connection.execute("INSERT INTO samples VALUES (1)")


def test_missing_db_is_not_created(tmp_path):
    db = tmp_path / "missing.db"
    with pytest.raises(ValueError):
        validate_production_database(f"sqlite:///{db}", "production")
    assert not db.exists()


@pytest.mark.parametrize("kind", ["empty", "directory", "corrupt", "no_tables"])
def test_invalid_db_rejected(tmp_path, kind):
    db = tmp_path / "bad.db"
    if kind == "directory":
        db.mkdir()
    elif kind == "corrupt":
        db.write_bytes(b"not a database")
    elif kind == "no_tables":
        with sqlite3.connect(db) as c:
            c.execute("CREATE TABLE unrelated (id INTEGER)")
    else:
        db.touch()
    with pytest.raises((ValueError, sqlite3.DatabaseError)):
        validate_sqlite_file(db)


def test_initialized_db_and_development_memory(tmp_path):
    db = tmp_path / "ok.db"
    seed_db(db)
    validate_production_database(f"sqlite:///{db}", "production")
    validate_production_database("sqlite:///:memory:", "test")
    for url in ("sqlite:///:memory:", "sqlite:///relative.db"):
        with pytest.raises(ValueError):
            validate_production_database(url, "production")


def test_unlinked_file_rejected(tmp_path, monkeypatch):
    db = tmp_path / "ok.db"
    seed_db(db)
    original = Path.stat

    def unlinked(self, *args, **kwargs):
        result = original(self, *args, **kwargs)
        if self == db:
            values = list(result)
            values[3] = 0  # st_nlink, reproduces a retained Docker bind mount inode.
            return type(result)(values)
        return result

    monkeypatch.setattr(Path, "stat", unlinked)
    with pytest.raises(ValueError, match="unlinked"):
        validate_sqlite_file(db)


def test_external_state_preflight(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    (project / ".git").touch()
    state = tmp_path / "state"
    (state / "database").mkdir(parents=True)
    (state / "uploads").mkdir()
    seed_db(state / "database" / "ancient_calculus.db")
    assert check_state_dir(state, project)["samples"] == 1
    with pytest.raises(ValueError, match="outside"):
        check_state_dir(project / "runtime", project)
    with pytest.raises(ValueError, match="absolute"):
        check_state_dir(Path("relative"), project)
    (state / "database" / "ancient_calculus.db").unlink()
    with pytest.raises(ValueError, match="Missing"):
        check_state_dir(state, project)


def test_symlinks_and_other_checkout_rejected(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    state = tmp_path / "other"
    state.mkdir()
    (state / ".git").touch()
    with pytest.raises(ValueError, match="another Git"):
        check_state_dir(state, project)
    db = tmp_path / "source.db"
    seed_db(db)
    alias = tmp_path / "alias.db"
    alias.symlink_to(db)
    with pytest.raises(ValueError, match="symlink"):
        validate_sqlite_file(alias)


def test_online_backup_includes_wal_and_refuses_overwrite(tmp_path):
    source = tmp_path / "source.db"
    destination = tmp_path / "backup.db"
    seed_db(source)
    with sqlite3.connect(source) as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA wal_autocheckpoint=0")
        c.execute("INSERT INTO samples VALUES (2)")
        c.commit()
        assert Path(str(source) + "-wal").stat().st_size > 0
        result = backup(source, destination)
        assert result["counts"]["samples"] == 2
        before = destination.read_bytes()
        with pytest.raises(FileExistsError):
            backup(source, destination)
        assert destination.read_bytes() == before
        assert c.execute("SELECT COUNT(*) FROM samples").fetchone()[0] == 2
    with sqlite3.connect(destination) as restored:
        assert restored.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert restored.execute("SELECT COUNT(*) FROM samples").fetchone()[0] == 2


def test_bad_backup_leaves_no_published_file(tmp_path):
    source = tmp_path / "bad.db"
    source.write_bytes(b"corrupt")
    destination = tmp_path / "backup.db"
    with pytest.raises(sqlite3.DatabaseError):
        backup(source, destination)
    assert not destination.exists()
    assert not list(tmp_path.glob(".eaam-backup-*"))
