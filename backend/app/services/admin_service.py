"""
backend/app/services/admin_service.py
-------------------------------------
Authentication, upload, and import helpers for the admin workflow.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import math
import os
import re
import secrets
import shutil
import threading
import time
import uuid
from collections import deque
from datetime import datetime, timedelta
from pathlib import Path
from typing import Iterable

import pandas as pd
from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.sample_dates import import_date_fields
from app.config import get_settings
from app.sqlite_backup import backup as verified_sqlite_backup
from app.models import (
    AdminSession,
    AdminUpload,
    AdminUser,
    AuditLog,
    BackupJob,
    DataImportJob,
    FunctionalAbundance,
    FunctionalFeature,
    Sample,
    Taxon,
    TaxonomyAbundance,
)

PBKDF2_ITERATIONS = 200_000
ALLOWED_EXTENSIONS = {".csv", ".tsv"}
TEXT_ENCODINGS = ("utf-8-sig", "gb18030", "gbk", "latin1")
_LOGIN_FAILURES: dict[tuple[str, str], deque[float]] = {}
_LOGIN_FAILURES_LOCK = threading.Lock()


def log_audit(
    db: Session,
    user: AdminUser | None,
    action: str,
    target_type: str | None = None,
    target_id: str | int | None = None,
    status_value: str = "success",
    detail: str | dict | None = None,
    username_value: str | None = None,
    commit: bool = True,
) -> None:
    if isinstance(detail, dict):
        detail_text = json.dumps(detail, ensure_ascii=False)
    else:
        detail_text = detail
    db.add(
        AuditLog(
            user_id=user.id if user else None,
            username=user.username if user else username_value,
            action=action,
            target_type=target_type,
            target_id=str(target_id) if target_id is not None else None,
            status=status_value,
            detail=detail_text,
        )
    )
    if commit:
        db.commit()


def _hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        PBKDF2_ITERATIONS,
    ).hex()
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${digest}"


def _verify_password(password: str, stored_hash: str) -> bool:
    try:
        algorithm, iterations, salt, digest = stored_hash.split("$", 3)
    except ValueError:
        return False
    if algorithm != "pbkdf2_sha256":
        return False
    candidate = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        int(iterations),
    ).hex()
    return hmac.compare_digest(candidate, digest)


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _login_rate_key(username: str, client_ip: str | None) -> tuple[str, str]:
    return (username.strip().casefold(), client_ip or "unknown")


def _active_login_failures(key: tuple[str, str], now: float) -> deque[float]:
    settings = get_settings()
    cutoff = now - settings.ADMIN_LOGIN_WINDOW_SECONDS
    failures = _LOGIN_FAILURES.setdefault(key, deque())
    while failures and failures[0] <= cutoff:
        failures.popleft()
    return failures


def _check_login_rate_limit(username: str, client_ip: str | None) -> None:
    settings = get_settings()
    now = time.monotonic()
    key = _login_rate_key(username, client_ip)
    with _LOGIN_FAILURES_LOCK:
        failures = _active_login_failures(key, now)
        if len(failures) < settings.ADMIN_LOGIN_MAX_ATTEMPTS:
            return
        retry_after = max(
            1,
            int(settings.ADMIN_LOGIN_WINDOW_SECONDS - (now - failures[0])) + 1,
        )
    raise HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail="Too many failed login attempts. Try again later.",
        headers={"Retry-After": str(retry_after)},
    )


def _record_login_failure(username: str, client_ip: str | None) -> None:
    now = time.monotonic()
    key = _login_rate_key(username, client_ip)
    with _LOGIN_FAILURES_LOCK:
        _active_login_failures(key, now).append(now)


def _clear_login_failures(username: str, client_ip: str | None) -> None:
    key = _login_rate_key(username, client_ip)
    with _LOGIN_FAILURES_LOCK:
        _LOGIN_FAILURES.pop(key, None)


def ensure_default_admin(db: Session) -> None:
    settings = get_settings()
    existing = db.query(AdminUser).filter(AdminUser.username == settings.ADMIN_USERNAME).first()
    if existing:
        return
    db.add(
        AdminUser(
            username=settings.ADMIN_USERNAME,
            password_hash=_hash_password(settings.ADMIN_PASSWORD),
            role="admin",
        )
    )
    db.commit()


def login(
    db: Session,
    username: str,
    password: str,
    client_ip: str | None = None,
) -> tuple[str, AdminUser, datetime]:
    username = username.strip()
    _check_login_rate_limit(username, client_ip)
    ensure_default_admin(db)
    user = db.query(AdminUser).filter(AdminUser.username == username).first()
    if user is None or not _verify_password(password, user.password_hash):
        _record_login_failure(username, client_ip)
        log_audit(
            db,
            None,
            "admin.login",
            "admin_user",
            status_value="failed",
            detail={"reason": "invalid_credentials", "client_ip": client_ip},
            username_value=username or None,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
        )

    _clear_login_failures(username, client_ip)
    token = secrets.token_urlsafe(32)
    expires_at = datetime.utcnow() + timedelta(hours=get_settings().ADMIN_TOKEN_TTL_HOURS)
    db.add(AdminSession(token_hash=_hash_token(token), user_id=user.id, expires_at=expires_at))
    db.commit()
    log_audit(
        db,
        user,
        "admin.login",
        "admin_user",
        user.id,
        detail={"client_ip": client_ip},
    )
    return token, user, expires_at


def create_admin_user(db: Session, current_user: AdminUser, username: str, password: str, role: str) -> AdminUser:
    username = username.strip()
    if not username:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Username is required.")
    if len(password) < 8:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Password must be at least 8 characters.")
    existing = db.query(AdminUser).filter(AdminUser.username == username).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Admin username already exists.")
    user = AdminUser(username=username, password_hash=_hash_password(password), role=role or "admin")
    db.add(user)
    db.commit()
    db.refresh(user)
    log_audit(db, current_user, "admin.create_user", "admin_user", user.id, detail={"username": username, "role": role})
    return user


def list_admin_users(db: Session) -> list[AdminUser]:
    return db.query(AdminUser).order_by(AdminUser.created_at.desc()).all()


def get_user_by_token(db: Session, token: str) -> AdminUser:
    session = (
        db.query(AdminSession)
        .filter(AdminSession.token_hash == _hash_token(token))
        .filter(AdminSession.expires_at > datetime.utcnow())
        .first()
    )
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Admin session is missing or expired.",
        )
    user = db.query(AdminUser).filter(AdminUser.id == session.user_id).first()
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Admin user not found.")
    return user


def infer_data_type(filename: str, data_type: str = "auto") -> str:
    if data_type and data_type != "auto":
        return data_type
    lower = filename.lower()
    if "metadata" in lower or "sample" in lower:
        return "samples"
    if "genefamil" in lower or "_ko_" in lower or "ko" in lower:
        return "gene_family"
    if "pathabundance" in lower or "pathway" in lower:
        return "pathway"
    return "unknown"


def _safe_filename(filename: str) -> str:
    stem = Path(filename).stem
    suffix = Path(filename).suffix.lower()
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", stem).strip("._") or "upload"
    return f"{cleaned}_{uuid.uuid4().hex[:12]}{suffix}"


def save_upload(db: Session, file: UploadFile, data_type: str, user: AdminUser) -> AdminUpload:
    original = file.filename or "upload"
    suffix = Path(original).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Only CSV and TSV files are supported.",
        )

    upload_dir = Path(get_settings().ADMIN_UPLOAD_DIR).resolve()
    upload_dir.mkdir(parents=True, exist_ok=True)

    stored = _safe_filename(original)
    path = upload_dir / stored
    with path.open("wb") as out:
        shutil.copyfileobj(file.file, out)

    record = AdminUpload(
        original_filename=original,
        stored_filename=stored,
        path=str(path),
        content_type=file.content_type,
        size_bytes=path.stat().st_size,
        data_type=infer_data_type(original, data_type),
        uploaded_by=user.id,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    log_audit(db, user, "upload.create", "upload", record.id, detail={"filename": original, "data_type": record.data_type})
    return record


def list_uploads(db: Session) -> list[AdminUpload]:
    return db.query(AdminUpload).order_by(AdminUpload.created_at.desc()).all()


def delete_upload(db: Session, upload_id: int, user: AdminUser) -> int:
    upload = db.query(AdminUpload).filter(AdminUpload.id == upload_id).first()
    if upload is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Upload not found.")

    original_filename = upload.original_filename
    deleted_abundance = (
        db.query(FunctionalAbundance)
        .filter(FunctionalAbundance.source_upload_id == upload.id)
        .delete(synchronize_session=False)
    )
    db.query(DataImportJob).filter(DataImportJob.upload_id == upload.id).delete(synchronize_session=False)
    path = Path(upload.path)
    if path.exists():
        path.unlink()
    db.delete(upload)
    db.commit()
    log_audit(
        db,
        user,
        "upload.delete",
        "upload",
        upload_id,
        detail={"filename": original_filename, "deleted_abundance": deleted_abundance},
    )
    return deleted_abundance


def list_jobs(db: Session) -> list[DataImportJob]:
    return db.query(DataImportJob).order_by(DataImportJob.created_at.desc()).all()


def list_backups(db: Session) -> list[BackupJob]:
    return db.query(BackupJob).order_by(BackupJob.created_at.desc()).all()


def list_audit_logs(db: Session, limit: int = 100) -> list[AuditLog]:
    return db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit).all()


def _write_report(path: Path, lines: Iterable[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _read_table(path: Path, sep: str) -> pd.DataFrame:
    last_error: UnicodeDecodeError | None = None
    for encoding in TEXT_ENCODINGS:
        try:
            return pd.read_csv(path, sep=sep, dtype=str, keep_default_na=False, encoding=encoding)
        except UnicodeDecodeError as exc:
            last_error = exc
    detail = f"Cannot decode file {path.name}; tried encodings: {', '.join(TEXT_ENCODINGS)}"
    if last_error:
        detail = f"{detail}. Last error: {last_error}"
    raise ValueError(detail)


def _read_header(path: Path, sep: str) -> list[str]:
    last_error: UnicodeDecodeError | None = None
    for encoding in TEXT_ENCODINGS:
        try:
            with path.open("r", encoding=encoding, newline="") as handle:
                first_line = handle.readline().rstrip("\n\r")
            return first_line.split(sep)
        except UnicodeDecodeError as exc:
            last_error = exc
    detail = f"Cannot decode file header {path.name}; tried encodings: {', '.join(TEXT_ENCODINGS)}"
    if last_error:
        detail = f"{detail}. Last error: {last_error}"
    raise ValueError(detail)


def _mapping_value(mapping: dict | None, key: str, default: str) -> str:
    if not mapping:
        return default
    value = mapping.get(key)
    return str(value).strip() if value else default


def _resolve_column(columns: Iterable[str], mapping: dict | None, key: str, aliases: Iterable[str]) -> str | None:
    mapped = _mapping_value(mapping, key, "")
    column_list = list(columns)
    if mapped and mapped in column_list:
        return mapped

    exact_aliases = [alias for alias in aliases if alias in column_list]
    if exact_aliases:
        return exact_aliases[0]

    normalized = {str(column).strip().lower().replace(" ", "_"): column for column in column_list}
    for alias in aliases:
        match = normalized.get(str(alias).strip().lower().replace(" ", "_"))
        if match:
            return match
    return None


def _rename_with_aliases(df: pd.DataFrame, mapping: dict | None, alias_map: dict[str, list[str]]) -> pd.DataFrame:
    rename: dict[str, str] = {}
    for target, aliases in alias_map.items():
        source = _resolve_column(df.columns, mapping, target, aliases)
        if source:
            rename[source] = target
    return df.rename(columns=rename)


def preview_upload(db: Session, upload: AdminUpload, max_rows: int = 5) -> dict:
    data_type = infer_data_type(upload.original_filename, upload.data_type)
    path = Path(upload.path)
    sep = "\t" if path.suffix.lower() == ".tsv" else ","
    header = _read_header(path, sep)
    df = _read_table(path, sep).head(max_rows)
    rows = df.to_dict(orient="records")
    sample_ids = set(_sample_map(db))

    if data_type == "samples":
        required = ["sample_id", "province", "region", "dynasty", "latitude", "longitude"]
        sample_columns: list[str] = []
    elif data_type == "gene_family":
        required = ["feature_id"]
        sample_columns = header[1:]
    elif data_type == "pathway":
        required = ["feature_id", "feature_name", "stratification"]
        sample_columns = header[3:]
    else:
        required = []
        sample_columns = []

    validation = []
    if data_type == "samples":
        missing_required = [
            col
            for col in required
            if _resolve_column(header, None, col, SAMPLE_COLUMN_ALIASES[col]) is None
        ]
    else:
        missing_required = [col for col in required if col not in header]
    if missing_required:
        validation.append(f"Missing expected columns: {', '.join(missing_required)}")
    if sample_columns:
        validation.extend(_validate_sample_columns(sample_columns, sample_ids))

    return {
        "upload_id": upload.id,
        "filename": upload.original_filename,
        "data_type": data_type,
        "columns": header,
        "required_fields": required,
        "sample_columns": sample_columns,
        "preview_rows": rows,
        "validation": validation,
    }


def _sample_map(db: Session) -> dict[str, int]:
    return {sample.sample_id: sample.id for sample in db.query(Sample).all()}


def _validate_sample_columns(columns: list[str], sample_ids: set[str]) -> list[str]:
    errors: list[str] = []
    seen: dict[str, int] = {}
    for index, name in enumerate(columns, start=1):
        if not name.strip():
            errors.append(f"Empty sample column at position {index}.")
            continue
        seen[name] = seen.get(name, 0) + 1
    for name, count in seen.items():
        if count > 1:
            errors.append(f"Duplicate sample column: {name} appears {count} times.")
    missing = sorted({name for name in columns if name.strip()} - sample_ids)
    if missing:
        errors.append(f"Sample IDs not found in samples table: {', '.join(missing[:50])}")
        if len(missing) > 50:
            errors.append(f"... and {len(missing) - 50} more missing sample IDs.")
    return errors


def _to_float(value: str, row_number: int, column: str, errors: list[str]) -> float:
    if value == "":
        return 0.0
    try:
        return float(value)
    except ValueError:
        errors.append(f"Invalid abundance at row {row_number}, column {column}: {value!r}")
        return 0.0


def _parse_estimated_year(value: str) -> int | None:
    """Parse common archaeological date formats into an approximate CE/BCE year."""
    raw = value.strip()
    if not raw:
        return None

    normalized = (
        raw.replace("–", "-")
        .replace("—", "-")
        .replace("−", "-")
        .replace("±", "+/-")
        .replace(" ", "")
    )

    try:
        return int(float(normalized))
    except ValueError:
        pass

    bp_range = re.fullmatch(r"(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)BP", normalized, flags=re.IGNORECASE)
    if bp_range:
        midpoint_bp = (float(bp_range.group(1)) + float(bp_range.group(2))) / 2
        return int(round(1950 - midpoint_bp))

    bp_pm = re.fullmatch(r"(\d+(?:\.\d+)?)(?:\+/-)(\d+(?:\.\d+)?)BP", normalized, flags=re.IGNORECASE)
    if bp_pm:
        return int(round(1950 - float(bp_pm.group(1))))

    bp_single = re.fullmatch(r"(\d+(?:\.\d+)?)BP", normalized, flags=re.IGNORECASE)
    if bp_single:
        return int(round(1950 - float(bp_single.group(1))))

    bc_range = re.fullmatch(r"(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)(BC|BCE)", normalized, flags=re.IGNORECASE)
    if bc_range:
        midpoint_bc = (float(bc_range.group(1)) + float(bc_range.group(2))) / 2
        return -int(round(midpoint_bc))

    bc_single = re.fullmatch(r"(\d+(?:\.\d+)?)(BC|BCE)", normalized, flags=re.IGNORECASE)
    if bc_single:
        return -int(round(float(bc_single.group(1))))

    ce_range = re.fullmatch(r"(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)(AD|CE)?", normalized, flags=re.IGNORECASE)
    if ce_range:
        midpoint_ce = (float(ce_range.group(1)) + float(ce_range.group(2))) / 2
        return int(round(midpoint_ce))

    ce_single = re.fullmatch(r"(\d+(?:\.\d+)?)(AD|CE)", normalized, flags=re.IGNORECASE)
    if ce_single:
        return int(round(float(ce_single.group(1))))

    return None


SAMPLE_COLUMN_ALIASES = {
    "sample_id": ["sample_id", "sample", "sampleid", "sample_ID", "SampleID", "Sample_ID", "id", "ID", "样品编号", "样品ID"],
    "province": ["province", "Province", "state", "State", "省份", "省"],
    "region": ["region", "Region", "area", "Area", "地区", "区域"],
    "dynasty": ["dynasty", "Dynasty", "period_group", "PeriodGroup", "朝代", "时代"],
    "period": ["period", "Period", "时期"],
    "estimated_year": ["estimated_year", "EstimatedYear", "estimated age", "date", "Date", "year", "Year", "年代", "测年"],
    "sex": ["sex", "Sex", "gender", "Gender", "性别"],
    "subsistence_pattern": ["subsistence_pattern", "SubsistencePattern", "subsistence", "diet", "生业方式", "生计方式"],
    "site_name": ["site_name", "SiteName", "site", "Site", "遗址", "遗址名称"],
    "latitude": ["latitude", "Latitude", "lat", "Lat", "LAT", "y", "Y", "纬度"],
    "longitude": ["longitude", "Longitude", "longitude", "lon", "Lon", "lng", "Lng", "long", "Long", "LONG", "x", "X", "经度"],
    "source": ["source", "Source", "reference", "Reference", "citation", "Citation", "来源"],
    "dynasty_bp": ["dynasty_bp", "dynasty(BP)"],
    "estimated_year_bp": ["estimated_year_bp", "estimated_year_BP(~1950)"],
    "source_url": ["source_url", "SourceURL", "url", "URL", "link", "Link", "链接"],
}


def _parse_number(value: str) -> float | None:
    raw = value.strip()
    if not raw:
        return None
    normalized = raw.replace("，", ".").replace(",", ".").replace("°", "")
    try:
        return float(normalized)
    except ValueError:
        match = re.search(r"-?\d+(?:\.\d+)?", normalized)
        return float(match.group(0)) if match else None


def _upsert_samples(db: Session, path: Path, mapping: dict | None = None) -> tuple[int, list[str]]:
    # Transaction ownership belongs to _execute_import_job, including validation failures.
    sep = "\t" if path.suffix.lower() == ".tsv" else ","
    df = _read_table(path, sep)
    df = _rename_with_aliases(df, mapping, SAMPLE_COLUMN_ALIASES)
    required = {"sample_id", "province", "region", "dynasty"}
    errors: list[str] = []
    missing = required - set(df.columns)
    if missing:
        return 0, [f"samples metadata is missing required columns: {', '.join(sorted(missing))}"]

    inserted_or_updated = 0
    for _, row in df.iterrows():
        sid = str(row.get("sample_id", "")).strip()
        if not sid:
            errors.append("Encountered a row with empty sample_id.")
            continue

        sample = db.query(Sample).filter(Sample.sample_id == sid).first()
        if sample is None:
            sample = Sample(sample_id=sid)
            db.add(sample)

        def text(col: str) -> str | None:
            value = str(row.get(col, "")).strip()
            return value or None

        def integer(col: str) -> int | None:
            value = str(row.get(col, "")).strip()
            if not value:
                return None
            parsed = _parse_estimated_year(value)
            if parsed is not None:
                return parsed
            errors.append(f"Invalid integer for sample {sid}, column {col}: {value!r}")
            return None

        def number(col: str) -> float | None:
            value = str(row.get(col, "")).strip()
            if not value:
                return None
            parsed = _parse_number(value)
            limit = 90 if col == "latitude" else 180
            if parsed is not None and math.isfinite(parsed) and -limit <= parsed <= limit:
                return parsed
            errors.append(f"Invalid coordinate for sample {sid}, column {col}: {value!r}; expected [-{limit}, {limit}].")
            return None

        sample.province = text("province")
        sample.region = text("region")
        sample.dynasty = text("dynasty")
        sample.period = text("period")
        if {"estimated_year", "date_raw", "estimated_year_bp"} & set(row.index):
            try:
                dates = import_date_fields(row)
            except ValueError as exc:
                errors.append(f"{sid}: {exc}")
                continue
            for key, value in dates.items():
                setattr(sample, key, value)
            if "estimated_year_bp" in row or "date_raw" in row:
                # A separately supplied CE year is meaningful only in the normalized export.
                sample.estimated_year = integer("estimated_year") if "date_raw" in row else None
                if dates["date_basis"] in ("Calendar chronology", "Calibrated BP", "Archaeological chronology") and dates["estimated_year_bp"] is not None:
                    sample.estimated_year = 1950 - dates["estimated_year_bp"]
            else:
                sample.estimated_year = integer("estimated_year")
        sample.sex = text("sex")
        sample.subsistence_pattern = text("subsistence_pattern")
        sample.site_name = text("site_name")
        sample.latitude = number("latitude")
        sample.longitude = number("longitude")
        for key in ("source", "source_url", "data_availability", "dynasty_bp"):
            if key in row:
                setattr(sample, key, text(key))
        inserted_or_updated += 1

    if errors:
        return 0, errors
    return inserted_or_updated, []


def _get_or_create_feature(
    db: Session,
    feature_type: str,
    feature_id: str,
    feature_name: str | None,
    stratification: str,
    raw_name: str,
) -> FunctionalFeature:
    existing = (
        db.query(FunctionalFeature)
        .filter(
            FunctionalFeature.feature_type == feature_type,
            FunctionalFeature.feature_id == feature_id,
            FunctionalFeature.stratification == stratification,
        )
        .first()
    )
    if existing:
        if feature_name and not existing.feature_name:
            existing.feature_name = feature_name
        return existing
    feature = FunctionalFeature(
        feature_type=feature_type,
        feature_id=feature_id,
        feature_name=feature_name,
        stratification=stratification,
        raw_name=raw_name,
    )
    db.add(feature)
    db.flush()
    return feature


def _import_gene_family(db: Session, upload: AdminUpload, mapping: dict | None = None) -> tuple[int, list[str]]:
    path = Path(upload.path)
    raw_header = _read_header(path, "\t")
    default_feature_col = "feature_id" if "feature_id" in raw_header else ("Gene" if "Gene" in raw_header else "feature_id")
    feature_col = _mapping_value(mapping, "feature_id", default_feature_col)
    raw_errors = _validate_sample_columns([col for col in raw_header if col != feature_col], set(_sample_map(db)))
    if raw_errors:
        return 0, raw_errors

    df = _read_table(path, "\t")
    errors: list[str] = []
    if feature_col not in df.columns:
        return 0, [f"KO table must contain feature_id column '{feature_col}'."]
    if feature_col != "feature_id":
        df = df.rename(columns={feature_col: "feature_id"})

    sample_columns = [c for c in df.columns if c != "feature_id"]
    sample_ids = _sample_map(db)
    errors.extend(_validate_sample_columns(sample_columns, set(sample_ids)))
    if errors:
        return 0, errors

    db.query(FunctionalAbundance).filter(FunctionalAbundance.source_upload_id == upload.id).delete()
    inserted = 0
    batch: list[dict] = []

    for row_index, row in df.iterrows():
        raw_feature_id = str(row["feature_id"]).strip()
        if not raw_feature_id:
            errors.append(f"Empty feature_id at row {row_index + 2}.")
            continue
        feature = _get_or_create_feature(
            db,
            feature_type="gene_family",
            feature_id=raw_feature_id,
            feature_name=None,
            stratification="unstratified",
            raw_name=raw_feature_id,
        )
        for sample_col in sample_columns:
            abundance = _to_float(str(row[sample_col]).strip(), row_index + 2, sample_col, errors)
            batch.append(
                {
                    "sample_id": sample_ids[sample_col],
                    "feature_id": feature.id,
                    "abundance": abundance,
                    "source_upload_id": upload.id,
                }
            )
            if len(batch) >= 5000:
                db.bulk_insert_mappings(FunctionalAbundance, batch)
                inserted += len(batch)
                batch.clear()

    if errors:
        return 0, errors
    if batch:
        db.bulk_insert_mappings(FunctionalAbundance, batch)
        inserted += len(batch)
    return inserted, []


def _import_pathway(db: Session, upload: AdminUpload, mapping: dict | None = None) -> tuple[int, list[str]]:
    path = Path(upload.path)
    raw_header = _read_header(path, "\t")
    raw_name_col = "NAME" if "NAME" in raw_header else None
    feature_id_col = _mapping_value(mapping, "feature_id", "feature_id")
    feature_name_col = _mapping_value(mapping, "feature_name", "feature_name")
    stratification_col = _mapping_value(mapping, "stratification", "stratification")
    metadata_cols = {feature_id_col, feature_name_col, stratification_col}
    if raw_name_col and not {"feature_id", "feature_name", "stratification"}.issubset(set(raw_header)):
        metadata_cols = {raw_name_col}
    raw_errors = _validate_sample_columns([col for col in raw_header if col not in metadata_cols], set(_sample_map(db)))
    if raw_errors:
        return 0, raw_errors

    df = _read_table(path, "\t")
    required = {"feature_id", "feature_name", "stratification"}
    errors: list[str] = []
    rename = {
        feature_id_col: "feature_id",
        feature_name_col: "feature_name",
        stratification_col: "stratification",
    }
    df = df.rename(columns={src: dst for src, dst in rename.items() if src in df.columns})
    if raw_name_col and raw_name_col in df.columns and not {"feature_id", "feature_name", "stratification"}.issubset(set(df.columns)):
        df = df[df[raw_name_col].str.lower() != "label"]
        df = df[df[raw_name_col].str.lower() != "lable"]

        def parse_raw_name(value: str) -> pd.Series:
            raw = str(value).strip()
            pathway_part, _, stratification = raw.partition("|")
            feature_id, sep, feature_name = pathway_part.partition(":")
            return pd.Series(
                {
                    "feature_id": feature_id.strip(),
                    "feature_name": feature_name.strip() if sep else feature_id.strip(),
                    "stratification": stratification.strip() or "unstratified",
                }
            )

        parsed = df[raw_name_col].apply(parse_raw_name)
        df = pd.concat([parsed, df.drop(columns=[raw_name_col])], axis=1)
    missing = required - set(df.columns)
    if missing:
        return 0, [f"Pathway table is missing required columns: {', '.join(sorted(missing))}"]

    sample_columns = [c for c in df.columns if c not in required]
    sample_ids = _sample_map(db)
    errors.extend(_validate_sample_columns(sample_columns, set(sample_ids)))
    if errors:
        return 0, errors

    db.query(FunctionalAbundance).filter(FunctionalAbundance.source_upload_id == upload.id).delete()
    inserted = 0
    batch: list[dict] = []

    for row_index, row in df.iterrows():
        feature_id = str(row["feature_id"]).strip()
        feature_name = str(row["feature_name"]).strip()
        stratification = str(row["stratification"]).strip() or "unstratified"
        if not feature_id:
            errors.append(f"Empty feature_id at row {row_index + 2}.")
            continue
        raw_name = f"{feature_id}: {feature_name}|{stratification}"
        feature = _get_or_create_feature(
            db,
            feature_type="pathway",
            feature_id=feature_id,
            feature_name=feature_name or None,
            stratification=stratification,
            raw_name=raw_name,
        )
        for sample_col in sample_columns:
            abundance = _to_float(str(row[sample_col]).strip(), row_index + 2, sample_col, errors)
            batch.append(
                {
                    "sample_id": sample_ids[sample_col],
                    "feature_id": feature.id,
                    "abundance": abundance,
                    "source_upload_id": upload.id,
                }
            )
            if len(batch) >= 5000:
                db.bulk_insert_mappings(FunctionalAbundance, batch)
                inserted += len(batch)
                batch.clear()

    if errors:
        return 0, errors
    if batch:
        db.bulk_insert_mappings(FunctionalAbundance, batch)
        inserted += len(batch)
    return inserted, []


def create_import_job(db: Session, upload: AdminUpload, user: AdminUser, field_mapping: dict | None = None) -> DataImportJob:
    data_type = infer_data_type(upload.original_filename, upload.data_type)
    job = DataImportJob(
        upload_id=upload.id,
        data_type=data_type,
        status="running",
        created_by=user.id,
        field_mapping=json.dumps(field_mapping or {}, ensure_ascii=False),
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def _execute_import_job(
    db: Session,
    job: DataImportJob,
    upload: AdminUpload,
    user: AdminUser,
    field_mapping: dict | None = None,
) -> DataImportJob:
    data_type = infer_data_type(upload.original_filename, upload.data_type)
    upload_path = Path(upload.path)
    report_dir = upload_path.parent / "reports"
    log_path = report_dir / f"import_{job.id}.log"
    error_path = report_dir / f"import_{job.id}_errors.txt"

    log_lines = [
        f"Import job: {job.id}",
        f"File: {upload.original_filename}",
        f"Data type: {data_type}",
        f"Started at: {job.created_at.isoformat()}Z",
    ]

    try:
        if data_type == "samples":
            count, errors = _upsert_samples(db, upload_path, field_mapping)
            success_message = f"Imported or updated {count} samples."
        elif data_type == "gene_family":
            count, errors = _import_gene_family(db, upload, field_mapping)
            success_message = f"Imported {count} gene-family abundance records."
        elif data_type == "pathway":
            count, errors = _import_pathway(db, upload, field_mapping)
            success_message = f"Imported {count} pathway abundance records."
        else:
            errors = [f"Cannot infer data type for file: {upload.original_filename}"]
            success_message = ""

        if errors:
            # Roll back every business write before recording a failed task.
            db.rollback()
            _write_report(error_path, errors)
            job.status = "failed"
            job.message = f"Import failed with {len(errors)} validation error(s)."
            job.error_report_path = str(error_path)
            log_lines.extend(["Status: failed", job.message, f"Error report: {error_path}"])
        else:
            job.status = "success"
            job.message = success_message
            job.error_report_path = None
            log_lines.extend(["Status: success", success_message])

        job.completed_at = datetime.utcnow()
        job.log_path = str(log_path)
        _write_report(log_path, log_lines)
        db.add(job)
        # Data, successful task state and audit are committed together, exactly once.
        log_audit(db, user, "import.run", "import_job", job.id, status_value=job.status,
                  detail={"upload_id": upload.id, "message": job.message}, commit=False)
        db.commit()
    except Exception as exc:
        db.rollback()
        job.status = "failed"
        job.message = f"Unexpected import error: {exc}"
        job.completed_at = datetime.utcnow()
        job.error_report_path = None
        job.log_path = None
        # A full/unwritable report disk must not prevent a durable failed task record.
        try:
            _write_report(error_path, [job.message])
            job.error_report_path = str(error_path)
            _write_report(log_path, log_lines[:4] + ["Status: failed", job.message])
            job.log_path = str(log_path)
        except OSError:
            job.message += " Report files could not be written."
        db.add(job)
        log_audit(db, user, "import.run", "import_job", job.id, status_value="failed",
                  detail={"upload_id": upload.id, "message": job.message}, commit=False)
        db.commit()
    db.refresh(job)
    return job


def run_import(db: Session, upload: AdminUpload, user: AdminUser, field_mapping: dict | None = None) -> DataImportJob:
    job = create_import_job(db, upload, user, field_mapping)
    return _execute_import_job(db, job, upload, user, field_mapping)


def run_import_background(job_id: int, upload_id: int, user_id: int, field_mapping: dict | None = None) -> None:
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        job = db.query(DataImportJob).filter(DataImportJob.id == job_id).first()
        upload = db.query(AdminUpload).filter(AdminUpload.id == upload_id).first()
        user = db.query(AdminUser).filter(AdminUser.id == user_id).first()
        if job is None or upload is None or user is None:
            return
        _execute_import_job(db, job, upload, user, field_mapping)
    finally:
        db.close()


def _sqlite_database_path() -> Path:
    url = get_settings().DATABASE_URL
    if not url.startswith("sqlite"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Database backup and restore currently support SQLite deployments only.",
        )
    if url.startswith("sqlite:////"):
        raw_path = "/" + url.removeprefix("sqlite:////")
    elif url.startswith("sqlite:///"):
        raw_path = url.removeprefix("sqlite:///")
    else:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unsupported SQLite database URL: {url}",
        )
    return Path(raw_path).resolve()


def _backup_dir() -> Path:
    path = Path(get_settings().ADMIN_UPLOAD_DIR).resolve() / "backups"
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    return path


def create_database_backup(db: Session, user: AdminUser, label: str | None = None) -> BackupJob:
    source = _sqlite_database_path()
    if not source.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Database file not found: {source}")

    stamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    safe_label = re.sub(r"[^A-Za-z0-9_.-]+", "_", (label or "manual")).strip("._") or "manual"
    filename = f"eaam_{safe_label[:80]}_{stamp}_{uuid.uuid4().hex[:12]}.db"
    destination = _backup_dir() / filename
    verification = verified_sqlite_backup(source, destination)
    manifest = {**verification, "filename": filename, "created_at": datetime.utcnow().isoformat() + "Z",
                "app_version": get_settings().APP_VERSION, "method": "sqlite-online-backup"}
    manifest_path = destination.with_suffix(".db.manifest.json")
    with os.fdopen(os.open(manifest_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as handle:
        json.dump(manifest, handle, sort_keys=True)
        handle.flush()
        os.fsync(handle.fileno())

    backup = BackupJob(
        status="success",
        action="backup",
        filename=filename,
        path=str(destination),
        size_bytes=destination.stat().st_size,
        message=f"Verified online backup. SHA-256: {verification['file_sha256']}. Manifest: {manifest_path.name}",
        created_by=user.id,
    )
    db.add(backup)
    db.flush()
    log_audit(db, user, "backup.create", "backup", backup.id,
              detail={"filename": filename, "sha256": verification["file_sha256"]}, commit=False)
    db.commit()
    db.refresh(backup)
    return backup


def restore_database_backup(db: Session, backup_id: int, user: AdminUser) -> BackupJob:
    # Disposing an engine does not stop other requests/workers or close checked-out
    # connections. Never overwrite the active SQLite file from an HTTP request.
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="Online restore is disabled. Restore a verified backup in a maintenance window with all writers stopped.",
    )


def delete_imported_data(db: Session, job_id: int) -> tuple[DataImportJob, int]:
    job = db.query(DataImportJob).filter(DataImportJob.id == job_id).first()
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Import job not found.")
    if job.data_type == "samples":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Sample metadata imports cannot be deleted automatically because samples may be shared by other data.",
        )
    if job.data_type not in {"gene_family", "pathway"}:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Deleting imported data is not supported for data type: {job.data_type}",
        )

    deleted = (
        db.query(FunctionalAbundance)
        .filter(FunctionalAbundance.source_upload_id == job.upload_id)
        .delete(synchronize_session=False)
    )
    orphan_ids = [
        feature_id
        for (feature_id,) in (
            db.query(FunctionalFeature.id)
            .outerjoin(FunctionalAbundance, FunctionalAbundance.feature_id == FunctionalFeature.id)
            .filter(FunctionalAbundance.id.is_(None))
            .all()
        )
    ]
    if orphan_ids:
        db.query(FunctionalFeature).filter(FunctionalFeature.id.in_(orphan_ids)).delete(
            synchronize_session=False
        )

    job.status = "deleted"
    job.message = f"Deleted {deleted} functional abundance records from this import."
    job.completed_at = datetime.utcnow()
    db.add(job)
    db.commit()
    db.refresh(job)
    # caller records current user in the route because this helper historically did not need it
    return job, deleted


def update_sample_metadata(db: Session, user: AdminUser, sample_pk: int, values: dict) -> Sample:
    sample = db.query(Sample).filter(Sample.id == sample_pk).first()
    if sample is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sample not found.")

    allowed = {
        "sample_id",
        "province",
        "region",
        "dynasty",
        "period",
        "estimated_year",
        "sex",
        "subsistence_pattern",
        "site_name",
        "latitude",
        "longitude",
        "source",
    }
    before = {field: getattr(sample, field) for field in allowed}
    for field, value in values.items():
        if field not in allowed:
            continue
        setattr(sample, field, value if value != "" else None)
    db.commit()
    db.refresh(sample)
    after = {field: getattr(sample, field) for field in allowed}
    changed = {field: {"before": before[field], "after": after[field]} for field in allowed if before[field] != after[field]}
    log_audit(db, user, "sample.update", "sample", sample.id, detail=changed)
    return sample


def get_admin_stats(db: Session) -> dict:
    database_path = _sqlite_database_path()
    database_size = database_path.stat().st_size if database_path.exists() else 0

    import_status_rows = (
        db.query(DataImportJob.status)
        .all()
    )
    status_counts: dict[str, int] = {}
    for (job_status,) in import_status_rows:
        status_counts[job_status] = status_counts.get(job_status, 0) + 1

    functional_by_type: dict[str, int] = {}
    for feature_type, count in (
        db.query(FunctionalFeature.feature_type, FunctionalFeature.id)
        .all()
    ):
        functional_by_type[feature_type] = functional_by_type.get(feature_type, 0) + 1

    return {
        "sample_count": db.query(Sample).count(),
        "taxon_count": db.query(Taxon).count(),
        "taxonomy_abundance_count": db.query(TaxonomyAbundance).count(),
        "functional_feature_count": db.query(FunctionalFeature).count(),
        "functional_abundance_count": db.query(FunctionalAbundance).count(),
        "upload_count": db.query(AdminUpload).count(),
        "import_job_count": db.query(DataImportJob).count(),
        "backup_count": db.query(BackupJob).filter(BackupJob.action == "backup").count(),
        "database_size_bytes": database_size,
        "database_path": str(database_path),
        "import_status_counts": status_counts,
        "functional_feature_counts": functional_by_type,
    }
