from pathlib import Path

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import AdminUser, AdminUpload, AuditLog, DataImportJob, Sample, FunctionalAbundance
from app.services import admin_service as service


@pytest.fixture
def import_env(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")

    @event.listens_for(engine, "connect")
    def pragmas(connection, _):
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as db:
        user = AdminUser(username="tester", password_hash="not-a-login-password")
        db.add_all([user, Sample(sample_id="S1", province="original", estimated_year=100)])
        db.commit()

        def upload(kind, content):
            path = tmp_path / ("samples.csv" if kind == "samples" else f"{kind}.tsv")
            path.write_text(content, encoding="utf-8")
            record = AdminUpload(original_filename=path.name, stored_filename=path.name,
                                 path=str(path), data_type=kind, uploaded_by=user.id)
            db.add(record)
            db.commit()
            return record

        yield db, user, upload, factory
    engine.dispose()


def business_snapshot(db):
    return {name: db.execute(select(Base.metadata.tables[name]).order_by(
        Base.metadata.tables[name].c.id)).all()
        for name in ("samples", "taxa", "taxonomy_abundance", "functional_features", "functional_abundance")}


def assert_failed(db, job, before):
    assert job.status == "failed"
    assert business_snapshot(db) == before
    assert db.query(AuditLog).filter_by(target_id=str(job.id), action="import.run").one().status == "failed"


def test_samples_failure_rolls_back_updates_and_inserts_then_retry(import_env):
    db, user, upload, _ = import_env
    header = "sample_id,province,region,dynasty,estimated_year\n"
    record = upload("samples", header + "S1,changed,R,D,200\nS2,new,R,D,300\nS3,new,R,D,invalid\n")
    before = business_snapshot(db)
    job = service.run_import(db, record, user)
    assert_failed(db, job, before)
    assert Path(job.error_report_path).is_file()
    Path(record.path).write_text(header + "S1,changed,R,D,200\nS2,new,R,D,300\n", encoding="utf-8")
    assert service.run_import(db, record, user).status == "success"
    after = business_snapshot(db)
    assert service.run_import(db, record, user).status == "success"
    assert business_snapshot(db) == after
    assert db.query(Sample).count() == 2


@pytest.mark.parametrize("kind,header,prefix", [
    ("gene_family", "feature_id\tS1\n", "K"),
    ("pathway", "feature_id\tfeature_name\tstratification\tS1\n", "P"),
])
def test_functional_failure_preserves_prior_import_and_features(import_env, kind, header, prefix):
    db, user, upload, _ = import_env

    def row(feature, value):
        metadata = f"{prefix}{feature}\t" if kind == "gene_family" else f"{prefix}{feature}\tname\tunstratified\t"
        return metadata + str(value) + "\n"

    record = upload(kind, header + row(1, 2))
    assert service.run_import(db, record, user).status == "success"
    before = business_snapshot(db)
    Path(record.path).write_text(header + row(2, 3) + row(3, "invalid"), encoding="utf-8")
    assert_failed(db, service.run_import(db, record, user), before)
    Path(record.path).write_text(header + row(2, 3) + row(3, 4), encoding="utf-8")
    for _ in range(2):
        assert service.run_import(db, record, user).status == "success"
        assert db.query(FunctionalAbundance).count() == 2
        assert sorted(r.abundance for r in db.query(FunctionalAbundance)) == [3, 4]


def test_unexpected_error_after_flush_rolls_back(import_env, monkeypatch):
    db, user, upload, _ = import_env
    record = upload("samples", "sample_id,province,region,dynasty\nS2,P,R,D\n")
    before = business_snapshot(db)

    def fail(db, *args):
        db.add(Sample(sample_id="S2"))
        db.flush()
        raise ValueError("injected failure after flush")

    monkeypatch.setattr(service, "_upsert_samples", fail)
    assert_failed(db, service.run_import(db, record, user), before)


@pytest.mark.parametrize("stage", ["report", "audit", "commit"])
def test_finalization_failure_never_commits_business_data(import_env, monkeypatch, stage):
    db, user, upload, _ = import_env
    record = upload("samples", "sample_id,province,region,dynasty\nS2,P,R,D\n")
    job = service.create_import_job(db, record, user)
    before = business_snapshot(db)
    owner, name = (db, "commit") if stage == "commit" else (
        service, "_write_report" if stage == "report" else "log_audit")
    original = getattr(owner, name)
    attempted = False

    def fail_once(*args, **kwargs):
        nonlocal attempted
        if not attempted:
            attempted = True
            raise OSError(f"injected {stage} failure")
        return original(*args, **kwargs)

    monkeypatch.setattr(owner, name, fail_once)
    assert_failed(db, service._execute_import_job(db, job, record, user), before)


def test_unwritable_reports_still_record_failure_without_data(import_env, monkeypatch):
    db, user, upload, _ = import_env
    record = upload("samples", "sample_id,province,region,dynasty\nS2,P,R,D\n")
    before = business_snapshot(db)

    def unavailable(*args):
        raise OSError("reports unavailable")

    monkeypatch.setattr(service, "_write_report", unavailable)
    job = service.run_import(db, record, user)
    assert_failed(db, job, before)
    assert job.log_path is None and job.error_report_path is None


def test_background_import_uses_same_atomic_boundary(import_env, monkeypatch):
    db, user, upload, factory = import_env
    record = upload("samples", "sample_id,province,region,dynasty,estimated_year\nS2,P,R,D,bad\n")
    before = business_snapshot(db)
    job = service.create_import_job(db, record, user)
    monkeypatch.setattr("app.database.SessionLocal", factory)
    service.run_import_background(job.id, record.id, user.id)
    db.expire_all()
    assert_failed(db, db.get(DataImportJob, job.id), before)


@pytest.mark.parametrize("latitude,longitude", [(110, 30), (30, 181), ("nan", 30), (30, "inf")])
def test_invalid_coordinates_cannot_be_imported(import_env, latitude, longitude):
    db, user, upload, _ = import_env
    record = upload("samples", f"sample_id,province,region,dynasty,latitude,longitude\nS2,P,R,D,{latitude},{longitude}\n")
    before = business_snapshot(db)
    assert_failed(db, service.run_import(db, record, user), before)


def test_admin_edit_schema_rejects_invalid_coordinates():
    from app.api.routers.admin import SampleUpdate
    from pydantic import ValidationError

    for values in ({"latitude": 91}, {"longitude": -181}, {"latitude": float("nan")}, {"longitude": float("inf")}):
        with pytest.raises(ValidationError):
            SampleUpdate(**values)
    assert SampleUpdate(latitude=None, longitude=180).latitude is None
