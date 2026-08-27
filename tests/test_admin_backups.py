import hashlib
import json
from pathlib import Path
import sqlite3
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.api.routers.admin import get_current_admin
from app.models import AdminUser, BackupJob, AuditLog, Sample
from app.services import admin_service as service


@pytest.fixture
def backup_env(tmp_path, monkeypatch):
    path = tmp_path / "production.db"
    engine = create_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def pragmas(connection, _):
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA wal_autocheckpoint=0")
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as db:
        user = AdminUser(username="tester", password_hash="not-a-login-password")
        db.add_all([user, Sample(sample_id="S1")])
        db.commit()
        monkeypatch.setattr(service, "get_settings", lambda: SimpleNamespace(
            DATABASE_URL=f"sqlite:///{path}", ADMIN_UPLOAD_DIR=str(tmp_path / "uploads"), APP_VERSION="test"))
        yield path, db, user
    engine.dispose()


def test_api_service_backup_includes_wal_with_verifiable_private_manifest(backup_env, monkeypatch):
    path, db, user = backup_env

    def forbidden_copy(*args, **kwargs):
        raise AssertionError("Must not copy the active SQLite file")

    monkeypatch.setattr(service.shutil, "copy2", forbidden_copy)
    with sqlite3.connect(path) as writer:
        writer.execute("PRAGMA wal_autocheckpoint=0")
        writer.execute("INSERT INTO samples(sample_id) VALUES ('WAL_SAMPLE')")
        writer.commit()
        assert Path(str(path) + "-wal").stat().st_size > 0
        backup = service.create_database_backup(db, user, "test")
        destination = Path(backup.path)
        manifest = json.loads(destination.with_suffix(".db.manifest.json").read_text())
        assert manifest["counts"]["samples"] == 2
        assert manifest["method"] == "sqlite-online-backup"
        assert manifest["schema_user_version"] == 0
        assert hashlib.sha256(destination.read_bytes()).hexdigest() == manifest["file_sha256"]
        assert destination.stat().st_mode & 0o777 == 0o600
        assert destination.with_suffix(".db.manifest.json").stat().st_mode & 0o777 == 0o600
        with sqlite3.connect(destination) as restored:
            assert restored.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
            assert restored.execute("SELECT COUNT(*) FROM samples").fetchone()[0] == 2
        assert db.query(AuditLog).filter_by(action="backup.create").one().status == "success"


def test_repeated_backup_never_overwrites_previous_file(backup_env):
    _, db, user = backup_env
    first = service.create_database_backup(db, user, "same-label")
    original = Path(first.path).read_bytes()
    second = service.create_database_backup(db, user, "same-label")
    assert first.path != second.path
    assert Path(first.path).read_bytes() == original


def test_failed_verification_does_not_publish_success_job(backup_env, monkeypatch):
    _, db, user = backup_env

    def fail(*args):
        raise ValueError("injected integrity failure")

    monkeypatch.setattr(service, "verified_sqlite_backup", fail)
    with pytest.raises(ValueError, match="integrity"):
        service.create_database_backup(db, user)
    assert db.query(BackupJob).count() == 0
    assert db.query(AuditLog).count() == 0
    assert db.query(Sample).count() == 1


def test_online_restore_api_rejected_without_db_or_file_writes(backup_env):
    path, db, user = backup_env
    before = path.read_bytes()
    app.dependency_overrides[get_current_admin] = lambda: user

    def session():
        yield db

    app.dependency_overrides[get_db] = session
    try:
        response = TestClient(app).post("/api/admin/backups/123/restore")
        assert response.status_code == 409
        assert "maintenance window" in response.json()["detail"]
        assert path.read_bytes() == before
        assert db.query(BackupJob).count() == 0
        assert db.query(AuditLog).count() == 0
        assert db.query(Sample).count() == 1
    finally:
        app.dependency_overrides.pop(get_current_admin, None)
        app.dependency_overrides.pop(get_db, None)
