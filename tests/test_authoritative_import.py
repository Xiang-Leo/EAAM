from copy import deepcopy
import io
from pathlib import Path
import sqlite3

import pandas as pd
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.database import Base
from app.models import AdminUser, AuditLog, Sample, SampleEvidence, Taxon, TaxonomyAbundance, DatasetRelease
from app.services.taxa_service import get_top_taxa, get_taxon_distribution, export_abundance_table
from scripts import stage_authoritative_import as importer
from scripts.check_schema import check as check_schema


def metadata(sid='S1'):
    return {'sample_id': sid, 'latitude': 118.2, 'longitude': 33.9, 'estimated_year': '582BP',
            'sex': 'female', 'province': ' Jiangsu Province', 'dynasty': 'Ming', 'region': '华东地区',
            'period': '近古', 'subsistence_pattern': 'Agriculture', 'site_name': 'Site', 'source': 'source', '原始编号': 19}


def test_approved_coordinate_swap_preserves_source_and_bp_text():
    row = metadata()
    original = deepcopy(row)
    sample, evidence = importer.normalized_sample(row, [])
    assert (sample['latitude'], sample['longitude']) == (33.9, 118.2)
    assert sample['estimated_year'] == 1368
    assert sample['province'] == 'Jiangsu Province'
    assert evidence['sheet2'] == original == row
    assert evidence['estimated_year_raw'] == '582BP'


@pytest.mark.parametrize('sid', ['HN_WestZhou_2', 'HN_WestZhou_3'])
def test_conflicting_dates_excluded_without_rewriting_original(sid):
    row = metadata(sid)
    row['estimated_year'] = '1100BP'
    sample, evidence = importer.normalized_sample(row, [])
    assert sample['estimated_year'] is None
    assert evidence['date_status'] == 'conflict_excluded'
    assert evidence['estimated_year_raw'] == '1100BP'


def test_duplicate_sheet1_keeps_both_records_and_sheet2_sex():
    refs = [{'Sex': 'male', 'Orignal  label': 'A'}, {'Sex': 'female', 'Orignal  label': 'B'}]
    sample, evidence = importer.normalized_sample(metadata('SD_Han_13'), refs)
    assert sample['sex'] == 'female'
    assert evidence['sheet1'] == refs
    assert 'duplicate_sheet1_reference_sheet2_primary' in evidence['flags']
    with pytest.raises(ValueError, match='unreviewed duplicate'):
        importer.normalized_sample(metadata('S1'), refs)


@pytest.fixture
def staging(tmp_path, monkeypatch):
    root = tmp_path / 'raw'
    (root / 'kraken_raw').mkdir(parents=True)
    (root / 'metadata.xlsx').write_bytes(b'test fixture fingerprint; read_metadata is mocked')
    report_path = root / 'kraken_raw/S1.report'
    report_path.write_text('90.00\t90\t90\tU\t0\tunclassified\n10.00\t10\t0\tR\t1\troot\n10.00\t10\t10\tS\t2\tExample #20\n')
    report = {'source_sha256': {'metadata.xlsx': importer.sha256(root / 'metadata.xlsx'), 'kraken_raw/S1.report': importer.sha256(report_path)},
              'sample_count': 1, 'taxon_count': 3, 'abundance_records': 3, 'rank_counts': {'U': 1, 'R': 1, 'S': 1},
              'site_count': 1, 'coordinate_pairs': 1, 'distributions': {}, 'total_fragments': 100,
              'classified_fragments': 10, 'median_classified_fraction': .1, 'classified_fraction_range': [.1, .1],
              'fragments_range': [100, 100], 'top_species': []}
    monkeypatch.setattr(importer, 'APPROVED_METADATA', report['source_sha256']['metadata.xlsx'])
    monkeypatch.setattr(importer, 'audit', lambda root: report)
    monkeypatch.setattr(importer, 'read_metadata', lambda path: {'Sheet1': [], 'Sheet2': [metadata()]})
    base = tmp_path / 'before.db'
    engine = create_engine(f'sqlite:///{base}')
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all([AdminUser(username='keeper', password_hash='not-a-password'),
                    AuditLog(action='old.event', status='success'), Sample(sample_id='MOCK_OLD')])
        db.commit()
    engine.dispose()
    return root, base, tmp_path / 'new.db'


def test_staged_replace_preserves_base_and_admin_then_is_repeatable(staging):
    root, base, output = staging
    initial = importer.sha256(base)
    result = importer.stage(root, base, output)
    assert importer.sha256(base) == initial
    assert result['counts']['samples'] == 1
    assert result['counts']['taxonomy_abundance'] == 3
    assert result['counts']['admin_users'] == 1
    assert result['counts']['audit_logs'] == 2
    assert check_schema(output)['status'] == 'ready'
    engine = create_engine(f'sqlite:///{output}')
    with Session(engine) as db:
        assert db.scalar(select(Sample.sample_id)) == 'S1'
        evidence = db.query(SampleEvidence).one()
        assert evidence.total_fragments == 100
        assert evidence.classified_fragments == 10
        top = get_top_taxa(db, 'species')[0]
        assert top.mean_abundance == .1  # NOT 1.0 (classified-only denominator).
    engine.dispose()
    repeated = importer.stage(root, output, output.parent / 'repeated.db')
    assert repeated['release_id'] == result['release_id']
    assert repeated['counts']['dataset_releases'] == 1
    assert repeated['counts']['taxonomy_abundance'] == 3


def test_failure_after_deletion_never_publishes_or_mutates_base(staging, monkeypatch):
    root, base, output = staging
    initial = importer.sha256(base)

    def fail(path):
        raise ValueError('injected after staging deletion')

    monkeypatch.setattr(importer, 'read_report', fail)
    with pytest.raises(ValueError, match='injected'):
        importer.stage(root, base, output)
    assert not output.exists()
    assert importer.sha256(base) == initial


def test_existing_output_and_changed_metadata_are_rejected(staging):
    root, base, output = staging
    with pytest.raises(FileExistsError):
        importer.stage(root, base, base)
    (root / 'metadata.xlsx').write_bytes(b'changed')
    with pytest.raises(ValueError, match='fingerprint'):
        importer.stage(root, base, output)
    assert not output.exists()


def test_top_distribution_and_export_agree_with_measured_zero_samples(tmp_path):
    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        measured = [Sample(sample_id='present', dynasty='D'), Sample(sample_id='absent', dynasty='D')]
        db.add_all([*measured, Sample(sample_id='unmeasured', dynasty='D')])
        species = Taxon(taxid='2', name='Species', lvl_type='S', rank='species')
        root = Taxon(taxid='1', name='Root', lvl_type='R', rank='root')
        db.add_all([species, root])
        db.flush()
        for sample in measured:
            db.add(TaxonomyAbundance(sample_id=sample.id, taxon_id=root.id, reads_all=100, reads_lvl=0,
                    relative_abundance_all=1, relative_abundance_lvl=0))
        db.add(TaxonomyAbundance(sample_id=measured[0].id, taxon_id=species.id, reads_all=80, reads_lvl=0,
                relative_abundance_all=.8, relative_abundance_lvl=0))
        db.commit()
        top = get_top_taxa(db, 'species')[0]
        dist = get_taxon_distribution(db, '2', 'dynasty', rank='species').data[0]
        assert top.mean_abundance == top.median_abundance == dist.mean_abundance == dist.median_abundance == .4
        assert top.sample_count == dist.sample_count == 2
        assert top.detected_sample_count == 1
        assert get_top_taxa(db, 'species', abundance_type='relative_abundance_lvl')[0].detected_sample_count == 0
        matrix = pd.read_csv(io.StringIO(export_abundance_table(db)))
        assert set(matrix.sample_id) == {'present', 'absent'}  # Null province/region do not drop rows.
        assert sorted(matrix['Species|2'].tolist()) == [0, .8]
    engine.dispose()
