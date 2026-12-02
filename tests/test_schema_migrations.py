import hashlib
import os
import sqlite3
import subprocess
import sys
from types import SimpleNamespace

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine

from app.base import Base
import app.models  # noqa: F401
from app.schema_version import baseline_statements, SCHEMA_HEAD, require_current_schema, validate_schema
from app.sqlite_backup import backup
from scripts import stage_schema_migration as migration
from scripts.check_schema import check


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def legacy(path, kind=13, missing_mapping=False):
    engine = create_engine(f"sqlite:///{path}")
    omitted = {"dataset_releases", "sample_evidence"} if kind == 11 else set()
    tables = [t for t in Base.metadata.sorted_tables
              if (kind != 3 and t.name not in omitted)
              or (kind == 3 and t.name in {"samples", "taxa", "taxonomy_abundance"})]
    included = {t.name for t in tables}
    # Legacy fixtures reproduce the frozen pre-dating schema.
    with engine.begin() as connection:
        import re
        for statement in baseline_statements():
            match = re.match(r"CREATE TABLE (\w+)|CREATE (?:UNIQUE )?INDEX \w+ ON (\w+)", statement)
            if match and (match[1] or match[2]) in included:
                connection.exec_driver_sql(statement)
    with engine.begin() as connection:
        connection.exec_driver_sql("INSERT INTO samples (id,sample_id) VALUES (1,'KEEP')")
        if kind != 3:
            connection.exec_driver_sql(
                "INSERT INTO admin_users VALUES (1,'keeper','never-log-real-secrets','admin','2026-08-28')"
            )
            connection.exec_driver_sql(
                "INSERT INTO admin_uploads VALUES (1,'old','old','/old',NULL,1,'samples',1,'2026-08-28')"
            )
            connection.exec_driver_sql(
                "INSERT INTO data_import_jobs (id,upload_id,data_type,status,created_by,created_at) "
                "VALUES (1,1,'samples','failed',1,'2026-08-28')"
            )
        if missing_mapping:
            connection.exec_driver_sql("ALTER TABLE data_import_jobs DROP COLUMN field_mapping")
    engine.dispose()


def test_current_revision_matches_current_orm():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with engine.connect() as connection:
        result = validate_schema(connection, allow_legacy=True)
        assert len(result["tables"]) == 13
    engine.dispose()


def test_new_database_and_verified_restore(tmp_path):
    output = tmp_path / "new.db"
    result = migration.stage(None, output)
    assert result["action"] == "empty_to_baseline"
    assert result["schema_revisions"] == [SCHEMA_HEAD]
    assert result["counts"]["samples"] == 0
    assert output.stat().st_mode & 0o777 == 0o600
    assert check(output)["status"] == "ready"
    restored = tmp_path / "restored.db"
    assert backup(output, restored)["logical_sha256"] == result["logical_sha256"]
    assert check(restored)["schema_revision"] == SCHEMA_HEAD


@pytest.mark.parametrize("kind,missing", [(3, False), (11, False), (11, True), (13, False)])
def test_known_legacy_adoption_preserves_source_and_all_original_values(tmp_path, kind, missing):
    source, output = tmp_path / "source.db", tmp_path / "new.db"
    legacy(source, kind, missing)
    original = digest(source)
    result = migration.stage(source, output)
    assert digest(source) == original
    assert result["action"] == "verified_legacy_adoption"
    assert result["counts"]["samples"] == 1
    assert len(result["preserved_tables"]) == kind
    assert check(output)["status"] == "ready"
    repeated = migration.stage(output, tmp_path / "repeated.db")
    assert repeated["action"] == "already_current"
    assert repeated["logical_sha256"] == result["logical_sha256"]
    with sqlite3.connect(output) as connection:
        assert connection.execute("SELECT sample_id FROM samples").fetchall() == [("KEEP",)]
        if kind != 3:
            assert connection.execute("SELECT status,field_mapping FROM data_import_jobs").fetchall() == [("failed", None)]


@pytest.mark.parametrize("sql", [
    "ALTER TABLE samples ADD COLUMN unexpected TEXT",
    "DROP INDEX ix_samples_sample_id",
    "CREATE INDEX unexpected_index ON samples(sample_id DESC)",
    "CREATE INDEX expression_index ON samples(lower(sample_id))",
    "CREATE TRIGGER unexpected AFTER INSERT ON samples BEGIN SELECT 1; END",
    "CREATE VIEW unexpected AS SELECT * FROM samples",
    "CREATE TABLE unrelated (id INTEGER)",
    "DROP TABLE sample_evidence",
])
def test_schema_drift_refused_without_publishing_or_changing_source(tmp_path, sql):
    source, output = tmp_path / "source.db", tmp_path / "new.db"
    legacy(source)
    with sqlite3.connect(source) as connection:
        connection.execute(sql)
    original = digest(source)
    with pytest.raises(ValueError):
        migration.stage(source, output)
    assert not output.exists()
    assert digest(source) == original


@pytest.mark.parametrize("revisions", [[], ["future_version"], [SCHEMA_HEAD, "other"]])
def test_unknown_empty_or_multiple_revisions_are_never_stamped_over(tmp_path, revisions):
    source = tmp_path / "source.db"
    migration.stage(None, source)
    with sqlite3.connect(source) as connection:
        connection.execute("DELETE FROM alembic_version")
        connection.executemany("INSERT INTO alembic_version VALUES (?)", [(x,) for x in revisions])
    before = digest(source)
    with pytest.raises(ValueError):
        migration.stage(source, tmp_path / "new.db")
    assert digest(source) == before


def test_active_import_blocks_migration(tmp_path):
    source = tmp_path / "source.db"
    legacy(source)
    with sqlite3.connect(source) as connection:
        connection.execute("UPDATE data_import_jobs SET status='running'")
    with pytest.raises(ValueError, match="Active import"):
        migration.stage(source, tmp_path / "new.db")
    assert not (tmp_path / "new.db").exists()


def test_failure_after_ddl_never_modifies_source_or_publishes_output(tmp_path, monkeypatch):
    source = tmp_path / "source.db"
    legacy(source, 3)
    before = digest(source)
    actual = migration.upgrade_copy

    def fail(connection):
        actual(connection)
        raise ValueError("injected after migration")

    monkeypatch.setattr(migration, "upgrade_copy", fail)
    with pytest.raises(ValueError, match="injected"):
        migration.stage(source, tmp_path / "new.db")
    assert digest(source) == before
    assert not (tmp_path / "new.db").exists()


def test_data_mutation_during_migration_is_detected(tmp_path, monkeypatch):
    source = tmp_path / "source.db"
    legacy(source, 3)
    actual = migration.upgrade_copy

    def bad(connection):
        result = actual(connection)
        connection.exec_driver_sql("UPDATE samples SET sample_id='CHANGED'")
        return result

    monkeypatch.setattr(migration, "upgrade_copy", bad)
    with pytest.raises(ValueError, match="changed original data"):
        migration.stage(source, tmp_path / "new.db")
    assert not (tmp_path / "new.db").exists()


def test_wal_snapshot_includes_committed_rows(tmp_path):
    source = tmp_path / "source.db"
    legacy(source, 3)
    with sqlite3.connect(source) as writer:
        writer.execute("PRAGMA journal_mode=WAL")
        writer.execute("PRAGMA wal_autocheckpoint=0")
        writer.execute("INSERT INTO samples(id,sample_id) VALUES (2,'IN_WAL')")
        writer.commit()
        result = migration.stage(source, tmp_path / "new.db")
        assert result["counts"]["samples"] == 2
        assert writer.execute("SELECT COUNT(*) FROM samples").fetchone()[0] == 2


def test_refuse_overwrite_symlink_missing_and_git_outputs(tmp_path):
    source = tmp_path / "source.db"
    legacy(source)
    with pytest.raises(FileExistsError):
        migration.stage(source, source)
    alias = tmp_path / "alias.db"
    alias.symlink_to(source)
    with pytest.raises(ValueError, match="nonsymlink"):
        migration.stage(alias, tmp_path / "new.db")
    with pytest.raises(ValueError):
        migration.stage(tmp_path / "missing.db", tmp_path / "new.db")
    project = tmp_path / "project"
    project.mkdir()
    (project / ".git").touch()
    with pytest.raises(ValueError, match="outside Git"):
        migration.stage(None, project / "new.db")


def test_direct_alembic_commands_cannot_connect_to_a_database():
    cfg = Config(str(migration.BACKEND / "alembic.ini"))
    with pytest.raises(RuntimeError, match="direct database migration is disabled"):
        command.upgrade(cfg, "head")


def test_production_startup_does_not_create_tables_or_stamp(tmp_path, monkeypatch):
    from app import database
    source = tmp_path / "legacy.db"
    legacy(source)
    original = digest(source)
    engine = create_engine(f"sqlite:///{source}")
    monkeypatch.setattr(database, "engine", engine)
    monkeypatch.setattr(database, "get_settings", lambda: SimpleNamespace(APP_ENV="production"))
    with pytest.raises(Exception, match="alembic_version"):
        database.create_all_tables()
    assert digest(source) == original
    engine.dispose()
    output = tmp_path / "new.db"
    migration.stage(source, output)
    engine = create_engine(f"sqlite:///{output}")
    monkeypatch.setattr(database, "engine", engine)
    original = digest(output)
    database.create_all_tables()
    assert digest(output) == original
    engine.dispose()


def test_models_import_has_no_database_or_settings_side_effect(tmp_path):
    target = tmp_path / "should-not-exist.db"
    env = {**os.environ, "PYTHONPATH": str(migration.BACKEND), "APP_ENV": "production",
           "DATABASE_URL": f"sqlite:///{target}", "ADMIN_PASSWORD": "change-me"}
    result = subprocess.run([sys.executable, "-c", "import app.models; print('models only')"],
                            env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert not target.exists()


def test_readiness_rejects_unversioned_database_without_writing(tmp_path, monkeypatch):
    from app import main
    from app.database import get_db
    from sqlalchemy.orm import Session
    source = tmp_path / 'legacy.db'
    legacy(source)
    before = digest(source)
    engine = create_engine(f'sqlite:///{source}', connect_args={'check_same_thread': False})
    monkeypatch.setattr(main, 'settings', SimpleNamespace(APP_ENV='production', DATABASE_URL=f'sqlite:///{source}'))

    def db():
        with Session(engine) as session:
            yield session

    main.app.dependency_overrides[get_db] = db
    try:
        response = TestClient(main.app).get('/health/ready')
        assert response.status_code == 503
        assert response.json() == {'detail': 'Database is not ready'}
        assert digest(source) == before
    finally:
        main.app.dependency_overrides.pop(get_db, None)
        engine.dispose()


def test_baseline_downgrade_refuses_data_deletion(tmp_path):
    source = tmp_path / "new.db"
    migration.stage(None, source)
    engine = create_engine(f"sqlite:///{source}")
    with engine.connect() as connection:
        cfg = Config(str(migration.BACKEND / "alembic.ini"))
        cfg.attributes.update(connection=connection, isolated_copy=True)
        with pytest.raises(RuntimeError, match="restore a verified"):
            command.downgrade(cfg, "base")
        connection.rollback()
        require_current_schema(connection)
    engine.dispose()
