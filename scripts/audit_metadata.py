"""Read-only metadata/source audit. Detailed reports contain research data: keep outside Git."""

import argparse
from collections import Counter
import csv
import hashlib
import io
import json
import math
import os
from pathlib import Path
import sqlite3


def valid_coordinate(value, limit):
    try:
        return value is not None and math.isfinite(float(value)) and abs(float(value)) <= limit
    except (TypeError, ValueError):
        return False


def audit(database: Path, uploads_root: Path) -> dict:
    database = database.absolute()
    root = uploads_root.resolve()
    connection = sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA query_only=ON")
        connection.execute("BEGIN")
        samples = {row["sample_id"]: dict(row) for row in connection.execute("SELECT * FROM samples")}
        issues = []
        for sid, row in samples.items():
            for field, limit in (("latitude", 90), ("longitude", 180)):
                if not valid_coordinate(row[field], limit):
                    issues.append({"sample_id": sid, "rule": "COORD_INVALID", "field": field, "value": row[field]})
            if row["estimated_year"] is None:
                issues.append({"sample_id": sid, "rule": "YEAR_MISSING", "field": "estimated_year", "value": None})

        uploads = []
        for row in connection.execute("SELECT id,path,data_type FROM admin_uploads WHERE data_type='samples'"):
            # Only resolve known container upload paths, never follow arbitrary DB paths.
            stored = Path(row["path"])
            try:
                relative = stored.relative_to("/app/uploads") if stored.is_absolute() else stored
                path = (root / relative).resolve()
                path.relative_to(root)
            except ValueError:
                uploads.append({"id": row["id"], "status": "path_outside_upload_root"})
                continue
            if not path.is_file():
                uploads.append({"id": row["id"], "status": "file_missing"})
                continue
            raw = path.read_bytes()
            encoding = None
            for candidate in ("utf-8-sig", "gb18030"):
                try:
                    content = raw.decode(candidate)
                    encoding = candidate
                    break
                except UnicodeDecodeError:
                    pass
            if encoding is None:
                uploads.append({"id": row["id"], "status": "unknown_encoding"})
                continue
            reader = csv.DictReader(io.StringIO(content), delimiter="\t" if path.suffix.lower() == ".tsv" else ",")
            rows = list(reader)
            source_ids = [r.get("sample_id", "").strip() for r in rows]
            differences = []
            for row_number, source in enumerate(rows, 2):
                sid = source.get("sample_id", "").strip()
                current = samples.get(sid)
                if current is None:
                    continue
                for field in ("province", "region", "dynasty", "period", "sex", "subsistence_pattern", "site_name",
                              "latitude", "longitude", "estimated_year"):
                    value = source.get(field, "").strip()
                    db_value = current.get(field)
                    equal = value == ("" if db_value is None else str(db_value))
                    if field in ("latitude", "longitude") and value and db_value is not None:
                        try:
                            equal = float(value) == float(db_value)
                        except ValueError:
                            pass
                    if not equal:
                        differences.append({"source_row": row_number, "sample_id": sid, "field": field,
                                            "source_value": value, "database_value": db_value})
            uploads.append({
                "id": row["id"], "status": "read", "filename": path.name, "encoding": encoding,
                "sha256": hashlib.sha256(raw).hexdigest(), "row_count": len(rows), "columns": reader.fieldnames,
                "duplicate_columns": [k for k, v in Counter(reader.fieldnames or []).items() if v > 1],
                "duplicate_sample_ids": [k for k, v in Counter(source_ids).items() if v > 1],
                "missing_sample_ids": source_ids.count(""),
                "source_only_ids": sorted(set(source_ids) - samples.keys()),
                "database_only_ids": sorted(samples.keys() - set(source_ids)),
                "source_year_nonempty": sum(bool(r.get("estimated_year", "").strip()) for r in rows),
                "difference_counts": dict(Counter(d["field"] for d in differences)),
                "differences": differences,
            })
        return {"sample_count": len(samples), "issue_counts": dict(Counter(
            issue["rule"] + ":" + issue["field"] for issue in issues)), "issues": issues, "uploads": uploads,
            "jobs": [dict(row) for row in connection.execute(
                "SELECT id,upload_id,status,field_mapping FROM data_import_jobs ORDER BY id")],
            "policy": "Read-only observations, not approved corrections. Never infer dates or swap coordinates automatically."}
    finally:
        connection.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--uploads-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, help="Private detailed JSON outside Git; refuses overwrite.")
    args = parser.parse_args()
    result = audit(args.database, args.uploads_root)
    if args.output:
        output = args.output.absolute()
        if any((p / ".git").exists() for p in (output.parent, *output.parents)):
            raise ValueError("Detailed research audit must be stored outside Git.")
        with os.fdopen(os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as handle:
            json.dump(result, handle, ensure_ascii=False, indent=2)
    # stdout is safe for operational summaries; no specimen IDs, coordinates, dates or raw rows.
    summary = {k: v for k, v in result.items() if k != "issues"}
    summary["uploads"] = [{k: v for k, v in upload.items() if k not in (
        "differences", "source_only_ids", "database_only_ids", "duplicate_sample_ids")}
        | {"source_only_count": len(upload.get("source_only_ids", [])),
           "database_only_count": len(upload.get("database_only_ids", [])),
           "duplicate_sample_id_count": len(upload.get("duplicate_sample_ids", []))}
        for upload in result["uploads"]]
    print(json.dumps(summary, ensure_ascii=False, indent=2))
