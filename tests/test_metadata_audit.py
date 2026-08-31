import hashlib
import sqlite3

import pytest

from scripts.audit_metadata import audit, valid_coordinate


@pytest.mark.parametrize("value,limit,valid", [(90, 90, True), (91, 90, False), (180, 180, True),
    (None, 90, False), (float("nan"), 90, False), (float("inf"), 180, False), ("bad", 90, False)])
def test_coordinate_limits(value, limit, valid):
    assert valid_coordinate(value, limit) is valid


def test_audit_is_read_only_and_preserves_raw_dates(tmp_path):
    database = tmp_path / "db.sqlite"
    uploads = tmp_path / "uploads"
    uploads.mkdir()
    source = uploads / "source.csv"
    source.write_bytes("sample_id,latitude,longitude,estimated_year,notes\nS1,110,30,待确认,原始记录\n".encode("gb18030"))
    with sqlite3.connect(database) as c:
        c.executescript("""
        CREATE TABLE samples (id INTEGER PRIMARY KEY, sample_id TEXT,latitude REAL,longitude REAL,estimated_year INTEGER);
        INSERT INTO samples VALUES(1,'S1',110,30,NULL);
        CREATE TABLE admin_uploads (id INTEGER,path TEXT,data_type TEXT);
        INSERT INTO admin_uploads VALUES(1,'/app/uploads/source.csv','samples');
        INSERT INTO admin_uploads VALUES(2,'/app/uploads/missing.csv','samples');
        INSERT INTO admin_uploads VALUES(3,'/private/secret.csv','samples');
        CREATE TABLE data_import_jobs(id INTEGER,upload_id INTEGER,status TEXT,field_mapping TEXT);
        """)
    before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in (database, source)}
    result = audit(database, uploads)
    assert result["issue_counts"] == {"COORD_INVALID:latitude": 1, "YEAR_MISSING:estimated_year": 1}
    assert result["uploads"][0]["encoding"] == "gb18030"
    assert result["uploads"][0]["differences"] == [{"source_row": 2, "sample_id": "S1", "field": "estimated_year",
                                                     "source_value": "待确认", "database_value": None}]
    assert result["uploads"][1]["status"] == "file_missing"
    assert result["uploads"][2]["status"] == "path_outside_upload_root"
    assert before == {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in before}
