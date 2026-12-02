"""Apply the reviewed November workbook to a staged authoritative database.

Uses stable sample IDs and preserves taxonomy, abundance, and fragment counts.
The workbook stays verbatim in evidence; corrections belong to normalized fields.
"""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
sys.path.insert(0, str(ROOT / 'scripts'))
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from app.models import AuditLog, DatasetRelease, Sample
from app.sample_dates import date_fields
from app.schema_version import require_current_schema
from audit_authoritative_data import read_metadata, sha256

FINGERPRINT = 'ffcbd45a45e52bda9c387118ef2e6dcccb606466dea6fbfd1538eb7104f880b1'
OLD_FINGERPRINT = '108ece38ceb739dca6586d467644d08e47dc06fbf16856847f48a6f657a0dd04'
CONTEXT = 'Dawenkou culture, Jiaojia site. M17: 4580–4423 cal BP. M55: 4770–4581 cal BP.'
PROJECT_URL = 'https://ngdc.cncb.ac.cn/bioproject/browse/PRJCA059725'


def normalized(row, references):
    sid = row['sample_id']
    raw = row['estimated_year']
    dynasty_bp = row['dynasty(BP)']
    reference_date = str(references[0]['Date'])
    flags = ['coordinates_swapped_user_confirmed', 'coordinate_precision_unverified']
    if len(references) > 1:
        flags.append('duplicate_sheet1_reference_sheet2_primary')
    if sid == 'SD_LateNeolithiAge_1':
        if 'M224' not in str(references[0]) or raw != '982-904BP':
            raise ValueError('M224 source changed')
        fields = date_fields('M224: direct date unverified', basis='Site context only')
        dynasty_bp = CONTEXT
        flags.append('individual_date_unverified')
    else:
        if sid in ('HN_WestZhou_2', 'HN_WestZhou_3', 'HN_WestZhou_4'):
            dynasty_bp = re.sub(r'272[234]', '2721', dynasty_bp)
        basis = ('Archaeological chronology' if '†' in reference_date else
                 'Calibrated BP' if 'cal bp' in reference_date.lower() else 'Reported BP')
        fields = date_fields(raw, row['estimated_year_BP(~1950)'], basis)
        if fields['estimated_year_bp'] is None:
            raise ValueError(f'{sid}: missing BP estimate')
    bp = fields['estimated_year_bp']
    calendar = fields['date_basis'] in ('Archaeological chronology', 'Calibrated BP')
    fields.update(estimated_year=1950 - bp if calendar and bp is not None else None,
                  dynasty_bp=dynasty_bp, source='dental calculus', source_url=PROJECT_URL,
                  data_availability=row['data_availability'])
    latitude, longitude = float(row['longitude']), float(row['latitude'])
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise ValueError(f'{sid}: invalid coordinates')
    fields.update(latitude=latitude, longitude=longitude)
    return fields, flags


def update(db, workbook):
    fingerprint = sha256(workbook)
    if fingerprint != FINGERPRINT:
        raise ValueError('This mapping applies to the reviewed November workbook only')
    sheets = read_metadata(workbook)
    refs = defaultdict(list)
    for row in sheets['Sheet1']:
        refs[row['Name']].append(row)
    records = sheets['Sheet2']
    samples = {s.sample_id: s for s in db.scalars(select(Sample))}
    if len(records) != 118 or set(samples) != {r['sample_id'] for r in records} or len(samples) != len(records):
        raise ValueError('Workbook and active sample IDs differ')
    active = db.scalars(select(DatasetRelease).where(DatasetRelease.is_active)).one()
    if active.policies.get('version') == 'metadata-20261130-v1' and active.source_hashes.get('metadata.xlsx') == fingerprint:
        return active.id
    if active.source_hashes.get('metadata.xlsx') != OLD_FINGERPRINT:
        raise ValueError('Unexpected predecessor dataset')
    hashes = {**active.source_hashes, 'metadata.xlsx': fingerprint}
    policies = {**active.policies, 'version': 'metadata-20261130-v1', 'date_conflicts': [],
                'years': '1950 reference; half-up midpoint. Calendar display only for archaeological chronology or calibrated BP.',
                'individual_date_unverified': 'SD_LateNeolithiAge_1 (M224)',
                'site_date_reference': 'https://doi.org/10.1016/j.scib.2024.08.016'}
    release_id = hashlib.sha256(json.dumps([hashes, policies], sort_keys=True).encode()).hexdigest()
    summary = {**active.summary, 'quality': {**active.summary['quality'], 'date_conflicts': 0,
               'individual_dates_unverified': 1, 'bp_midpoints': 108, 'bp_with_uncertainty': 9}}
    release = DatasetRelease(id=release_id, name='EAAM November 2026 metadata + Kraken reports',
                             source_hashes=hashes, policies=policies, summary=summary, is_active=True)
    active.is_active = False
    db.add(release)
    db.flush()
    for row in records:
        sid = row['sample_id']
        sample = samples[sid]
        evidence = sample.evidence
        if evidence is None or evidence.dataset_id != active.id or not refs[sid]:
            raise ValueError(f'{sid}: missing predecessor evidence')
        fields, flags = normalized(row, refs[sid])
        for key, value in fields.items():
            setattr(sample, key, value)
        evidence.dataset_id = release_id
        evidence.sheet1, evidence.sheet2 = refs[sid], row
        evidence.estimated_year_raw = str(row['estimated_year'])
        evidence.date_status = 'individual_date_unverified' if fields['estimated_year_bp'] is None else 'bp_estimate'
        evidence.flags = flags
    db.add(AuditLog(username='offline-maintenance', action='dataset.metadata.update',
                    target_type='dataset_release', target_id=release_id, status='success',
                    detail=json.dumps({'previous': active.id, 'workbook_sha256': fingerprint})))
    return release_id


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', required=True, type=Path)
    parser.add_argument('--workbook', required=True, type=Path)
    args = parser.parse_args()
    if not args.database.is_file():
        parser.error('Expected an existing staged database')
    engine = create_engine(f'sqlite:///{args.database.resolve()}')
    with engine.connect() as connection:
        connection.exec_driver_sql('PRAGMA foreign_keys=ON')
        connection.exec_driver_sql('BEGIN IMMEDIATE')
        require_current_schema(connection)
        with Session(connection) as session:
            identity = update(session, args.workbook)
            session.flush()
            connection.commit()
    print(identity)
