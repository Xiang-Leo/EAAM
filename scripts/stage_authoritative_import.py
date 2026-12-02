"""Build a NEW verified SQLite release from a backup; never replace a live DB.

Approved rules apply only to the reviewed metadata.xlsx fingerprint. All research
tables are replaced in a single transaction in a private staging copy. Admin,
upload, job and backup history are preserved; one audit event is appended.
"""

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
sys.path.insert(0, str(ROOT / 'scripts'))

from sqlalchemy import create_engine, delete, event, insert, select, update
from sqlalchemy.orm import Session

from app.models import (AuditLog, DatasetRelease, FunctionalAbundance, FunctionalFeature,
                        Sample, SampleEvidence, Taxon, TaxonomyAbundance)
from app.sqlite_backup import backup
from audit_authoritative_data import audit, read_metadata, read_report, sha256
from stage_schema_migration import upgrade_copy
from app.schema_version import require_current_schema

APPROVED_METADATA = '108ece38ceb739dca6586d467644d08e47dc06fbf16856847f48a6f657a0dd04'
DATE_CONFLICTS = {'HN_WestZhou_2', 'HN_WestZhou_3'}
RANKS = {'U': 'unclassified', 'R': 'root', 'D': 'domain', 'K': 'kingdom',
         'P': 'phylum', 'C': 'class', 'O': 'order', 'F': 'family', 'G': 'genus',
         'G1': 'genus_sublevel', 'S': 'species'}
POLICIES = {
    'version': 'authoritative-v1', 'metadata': 'Sheet2 primary; Sheet1 evidence by sample ID',
    'coordinates': 'swap both columns for ALL samples; user confirmed',
    'years': '1950 - BP (display conversion, NOT radiocarbon calibration)',
    'date_conflicts': sorted(DATE_CONFLICTS), 'duplicate_reference': 'SD_Han_13: Sheet2 female; retain both Sheet1 rows',
    'abundance_denominator': 'root clade + unclassified fragments',
    'rank_policy': 'preserve original rank codes; only standard ranks and G1 mapped',
    'counts_source': 'kraken_raw/*.report; combined.tsv and matrix used only for reconciliation',
    'matrix_name': 'preserve complete raw report name, including #20',
    'zero_policy': 'absent taxa in a measured sample are zero; unmeasured samples excluded from cohort statistics',
}
PROTECTED = ('admin_users', 'admin_sessions', 'admin_uploads', 'data_import_jobs', 'backup_jobs', 'audit_logs')


def normalized_sample(row, references):
    sid = str(row['sample_id']).strip()
    if not sid or any(char in sid for char in '/\\'):
        raise ValueError('Invalid sample ID')
    latitude, longitude = float(row['longitude']), float(row['latitude'])
    if not math.isfinite(latitude) or not math.isfinite(longitude) or not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise ValueError(f'{sid}: invalid swapped coordinates')
    year_raw = str(row['estimated_year']).strip()
    match = re.fullmatch(r'(\d+)\s*BP', year_raw, re.IGNORECASE)
    if not match:
        raise ValueError(f'{sid}: unreviewed date format')
    flags = ['coordinates_swapped_user_confirmed', 'coordinate_precision_unverified']
    date_status = 'bp_display_conversion_not_calibrated'
    year = 1950 - int(match[1])
    if sid in DATE_CONFLICTS:
        if year_raw != '1100BP':
            raise ValueError(f'{sid}: reviewed date conflict changed')
        year = None
        date_status = 'conflict_excluded'
        flags.append('date_conflict_excluded')
    if len(references) > 1:
        if sid != 'SD_Han_13' or len(references) != 2 or row['sex'] != 'female':
            raise ValueError(f'{sid}: unreviewed duplicate metadata')
        flags.append('duplicate_sheet1_reference_sheet2_primary')
    values = {key: str(row[key]).strip() if row.get(key) is not None else None for key in (
        'province', 'region', 'dynasty', 'period', 'sex', 'subsistence_pattern', 'site_name', 'source')}
    values.update(sample_id=sid, latitude=latitude, longitude=longitude, estimated_year=year)
    evidence = {'estimated_year_raw': year_raw, 'date_status': date_status, 'flags': flags,
                'sheet2': row, 'sheet1': references}
    return values, evidence


def protected_snapshot(connection):
    tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    return {table: connection.execute(f'SELECT * FROM "{table}" ORDER BY id').fetchall()
            for table in PROTECTED if table in tables}


def verify_data(connection, root):
    """Independently compare every stored sample/count/fraction to source files."""
    root = Path(root)
    source = read_metadata(root / 'metadata.xlsx')
    refs = defaultdict(list)
    for row in source['Sheet1']:
        refs[row['Name']].append(row)
    samples = {row[1]: row[0] for row in connection.execute('SELECT id,sample_id FROM samples')}
    if set(samples) != {row['sample_id'] for row in source['Sheet2']}:
        raise ValueError('Stored sample IDs differ from Sheet2')
    expected_taxa, expected_rows = set(), 0
    from update_sample_metadata import FINGERPRINT, normalized
    november = sha256(root / 'metadata.xlsx') == FINGERPRINT
    for row in source['Sheet2']:
        if november:
            references = refs[row['sample_id']]
            values, flags = normalized(row, references)
            values.update({key: str(row[key]).strip() for key in (
                'sample_id', 'province', 'region', 'dynasty', 'period', 'sex', 'subsistence_pattern', 'site_name')})
            evidence = {'estimated_year_raw': row['estimated_year'], 'flags': flags, 'sheet1': references,
                        'sheet2': row, 'date_status': 'individual_date_unverified' if values['estimated_year_bp'] is None else 'bp_estimate'}
        else:
            values, evidence = normalized_sample(row, refs[row['sample_id']])
        columns = list(values)
        stored = connection.execute('SELECT ' + ','.join(columns) + ' FROM samples WHERE id=?', (samples[row['sample_id']],)).fetchone()
        if tuple(values.values()) != stored:
            raise ValueError(f'Stored metadata differs: {row["sample_id"]}')
        raw = read_report(root / 'kraken_raw' / (row['sample_id'] + '.report'))
        total = raw[('U', '0')][0] + raw[('R', '1')][0]
        stored_evidence = connection.execute(
            'SELECT total_fragments,classified_fragments,estimated_year_raw,date_status,flags,sheet2,sheet1 FROM sample_evidence WHERE sample_id=?',
            (samples[row['sample_id']],)).fetchone()
        expected_evidence = (total, raw[('R', '1')][0], evidence['estimated_year_raw'], evidence['date_status'])
        if stored_evidence is None or stored_evidence[:4] != expected_evidence or any(
            json.loads(stored_evidence[index + 4]) != evidence[key] for index, key in enumerate(('flags', 'sheet2', 'sheet1'))
        ):
            raise ValueError(f'Stored evidence differs: {row["sample_id"]}')
        records = connection.execute('''SELECT t.lvl_type,t.taxid,t.name,t.rank,a.reads_all,a.reads_lvl,
            a.relative_abundance_all,a.relative_abundance_lvl FROM taxonomy_abundance a
            JOIN taxa t ON t.id=a.taxon_id WHERE a.sample_id=?''', (samples[row['sample_id']],)).fetchall()
        if len(records) != len(raw) or len({(r[0], r[1]) for r in records}) != len(raw):
            raise ValueError('Stored taxonomy keys missing or duplicated')
        for lvl, taxid, name, rank, clade, direct, rel_all, rel_lvl in records:
            if raw.get((lvl, taxid)) != (clade, direct, name) or rank != RANKS.get(lvl, lvl):
                raise ValueError(f'Stored taxonomy differs: {row["sample_id"]}/{taxid}')
            if not (math.isclose(rel_all, clade / total, abs_tol=1e-12) and math.isclose(rel_lvl, direct / total, abs_tol=1e-12)):
                raise ValueError('Stored relative abundance differs')
        expected_taxa.update((key[0], key[1], value[2], RANKS.get(key[0], key[0])) for key, value in raw.items())
        expected_rows += len(raw)
    if set(connection.execute('SELECT lvl_type,taxid,name,rank FROM taxa')) != expected_taxa:
        raise ValueError('Unexpected taxa outside source dataset')
    if connection.execute('SELECT COUNT(*) FROM taxonomy_abundance').fetchone()[0] != expected_rows:
        raise ValueError('Unexpected abundance records')
    if connection.execute('SELECT COUNT(*) FROM sample_evidence').fetchone()[0] != len(samples):
        raise ValueError('Unexpected evidence records')
    for table in ('functional_features', 'functional_abundance'):
        if connection.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0] != 0:
            raise ValueError('Other-source functional data remains')
    releases = connection.execute('SELECT id,source_hashes FROM dataset_releases WHERE is_active=1').fetchall()
    if len(releases) != 1:
        raise ValueError('Expected exactly one active source release')
    if set(r[0] for r in connection.execute('SELECT DISTINCT dataset_id FROM sample_evidence')) != {releases[0][0]}:
        raise ValueError('Evidence points outside active release')
    for relative, expected in json.loads(releases[0][1]).items():
        if sha256(root / relative) != expected:
            raise ValueError(f'Source fingerprint differs: {relative}')
    if connection.execute('PRAGMA integrity_check').fetchall() != [('ok',)] or connection.execute('PRAGMA foreign_key_check').fetchall():
        raise ValueError('Database integrity/foreign key check failed')
    return {'samples_verified': len(samples), 'taxa_verified': len(expected_taxa), 'abundance_verified': expected_rows,
            'release_id': releases[0][0]}


def replace_research(db, root, report):
    """Caller owns transaction; this function NEVER commits."""
    sheets = read_metadata(root / 'metadata.xlsx')
    references = defaultdict(list)
    for row in sheets['Sheet1']:
        references[row['Name']].append(row)
    prepared = [normalized_sample(row, references[row['sample_id']]) for row in sheets['Sheet2']]
    identity = json.dumps({'sources': report['source_sha256'], 'policies': POLICIES}, sort_keys=True).encode()
    release_id = hashlib.sha256(identity).hexdigest()
    for model in (SampleEvidence, TaxonomyAbundance, FunctionalAbundance, FunctionalFeature, Taxon, Sample):
        db.execute(delete(model))
    db.execute(update(DatasetRelease).values(is_active=False))
    summary_keys = ('sample_count', 'taxon_count', 'abundance_records', 'rank_counts', 'site_count',
                    'coordinate_pairs', 'distributions', 'total_fragments', 'classified_fragments',
                    'median_classified_fraction', 'classified_fraction_range', 'fragments_range', 'top_species')
    summary = {key: report[key] for key in summary_keys}
    summary['quality'] = {'coordinates_swapped': len(prepared),
                          'date_conflicts': sum(e['date_status'] == 'conflict_excluded' for _, e in prepared),
                          'duplicate_references': sum(len(e['sheet1']) > 1 for _, e in prepared),
                          'matrix_names_preserved': len(report.get('matrix_check', {}).get('name_differences', [])),
                          'coordinate_precision': 'unverified', 'functional_data_available': False}
    release = db.get(DatasetRelease, release_id)
    if release is None:
        release = DatasetRelease(id=release_id, name='EAAM authoritative metadata + Kraken reports',
                                 source_hashes=report['source_sha256'], policies=POLICIES, summary=summary)
        db.add(release)
    release.is_active = True
    db.flush()
    sample_pks, evidence_rows = {}, []
    for values, evidence in prepared:
        sample = Sample(**values)
        db.add(sample)
        db.flush()
        sample_pks[sample.sample_id] = sample.id
        evidence_rows.append((sample, evidence))
    taxa, abundance_count = {}, 0
    for sample, evidence in evidence_rows:
        records = read_report(root / 'kraken_raw' / f'{sample.sample_id}.report')
        new_taxa = [{'taxid': key[1], 'name': record[2], 'lvl_type': key[0], 'rank': RANKS.get(key[0], key[0])}
                    for key, record in records.items() if key not in taxa]
        if new_taxa:
            db.execute(insert(Taxon), new_taxa)
            taxa = {(row.lvl_type, row.taxid): row.id for row in db.execute(select(Taxon.id, Taxon.lvl_type, Taxon.taxid))}
        total = records[('U', '0')][0] + records[('R', '1')][0]
        classified = records[('R', '1')][0]
        db.add(SampleEvidence(sample_id=sample.id, dataset_id=release_id, total_fragments=total,
                              classified_fragments=classified, **evidence))
        rows = [{'sample_id': sample.id, 'taxon_id': taxa[key], 'reads_all': clade, 'reads_lvl': direct,
                 'relative_abundance_all': clade / total, 'relative_abundance_lvl': direct / total}
                for key, (clade, direct, name) in records.items()]
        for start in range(0, len(rows), 2000):
            db.execute(insert(TaxonomyAbundance), rows[start:start + 2000])
        abundance_count += len(rows)
    if (len(sample_pks), len(taxa), abundance_count) != (report['sample_count'], report['taxon_count'], report['abundance_records']):
        raise ValueError('Staging counts do not match audited source')
    for relative, expected in report['source_sha256'].items():
        if sha256(root / relative) != expected:
            raise ValueError(f'Source changed during import: {relative}')
    db.add(AuditLog(username='offline-maintenance', action='dataset.replace', target_type='dataset_release',
                    target_id=release_id, status='success', detail=json.dumps(summary, ensure_ascii=False)))
    db.flush()
    return release_id


def stage(source_dir, base_db, output_db):
    root, base_db, output_db = Path(source_dir).resolve(), Path(base_db).resolve(), Path(output_db).absolute()
    if output_db.exists() or output_db.is_symlink():
        raise FileExistsError('Staging output already exists')
    if output_db.resolve().is_relative_to(root) or output_db.resolve().is_relative_to(ROOT):
        raise ValueError('Staging output must be outside source data and Git checkout')
    if sha256(root / 'metadata.xlsx') != APPROVED_METADATA:
        raise ValueError('Metadata differs from user-reviewed fingerprint; review rules first')
    report = audit(root)
    with tempfile.TemporaryDirectory(prefix='.eaam-import-', dir=output_db.parent) as scratch:
        staged = Path(scratch) / 'staged.db'
        base_manifest = backup(base_db, staged)
        with sqlite3.connect(staged) as connection:
            before = protected_snapshot(connection)
            if 'data_import_jobs' in before and connection.execute(
                "SELECT COUNT(*) FROM data_import_jobs WHERE status IN ('pending','running')"
            ).fetchone()[0]:
                raise ValueError('Pending/running import jobs: resolve before releasing')
        engine = create_engine(f'sqlite:///{staged}')

        @event.listens_for(engine, 'connect')
        def foreign_keys(connection, _):
            connection.execute('PRAGMA foreign_keys=ON')

        try:
            with engine.connect() as connection:
                connection.exec_driver_sql('BEGIN IMMEDIATE')
                upgrade_copy(connection)
                require_current_schema(connection)
                connection.commit()
            with Session(engine) as db, db.begin():
                release_id = replace_research(db, root, report)
        finally:
            engine.dispose()
        with sqlite3.connect(staged) as connection:
            verify_data(connection, root)
            after = protected_snapshot(connection)
            for table, rows in before.items():
                actual = after[table][:-1] if table == 'audit_logs' else after[table]
                if rows != actual:
                    raise ValueError(f'Protected history changed: {table}')
            if connection.execute('PRAGMA foreign_key_check').fetchall():
                raise ValueError('Foreign key check failed')
            connection.execute('PRAGMA wal_checkpoint(TRUNCATE)')
        result = backup(staged, output_db)
    result.update(release_id=release_id, base_logical_sha256=base_manifest['logical_sha256'],
                  base_file_sha256=sha256(base_db), policies=POLICIES)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-dir', type=Path, required=True)
    parser.add_argument('--base-db', type=Path, required=True)
    parser.add_argument('--output-db', type=Path, required=True)
    parser.add_argument('--confirm-approved-rules', action='store_true', required=True)
    args = parser.parse_args()
    print(json.dumps(stage(args.source_dir, args.base_db, args.output_db), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
