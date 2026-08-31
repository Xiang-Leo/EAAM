import csv

import pytest

from scripts.audit_authoritative_data import read_report, compare_combined, compare_matrix, report_paths


def test_appledouble_sidecars_are_not_samples(tmp_path):
    (tmp_path / 'S1.report').write_text('real file')
    (tmp_path / '._S1.report').write_bytes(b'\x00\xdc\x01')
    assert [path.name for path in report_paths(tmp_path)] == ['S1.report']


def report(tmp_path, content=None):
    path = tmp_path / 'S1.report'
    path.write_text(content or '90.00\t90\t90\tU\t0\tunclassified\n10.00\t10\t0\tR\t1\troot\n10.00\t10\t10\tS\t2\t  Example #20\n')
    return path


def combined(tmp_path, taxon_count=10):
    path = tmp_path / 'combined.tsv'
    path.write_text('#Number of Samples: 1\n#S1\tS1.report\n'
                    '#perc\ttot_all\ttot_lvl\tS1_all\tS1_lvl\tlvl_type\ttaxid\tname\n'
                    '90\t90\t90\t90\t90\tU\t0\tunclassified\n'
                    '10\t10\t0\t10\t0\tR\t1\troot\n'
                    f'10\t{taxon_count}\t{taxon_count}\t{taxon_count}\t{taxon_count}\tS\t2\t  Example #20\n')
    return path


def test_report_total_is_root_plus_unclassified_and_hash_is_literal(tmp_path):
    records = read_report(report(tmp_path))
    assert records[('S', '2')] == (10, 10, 'Example #20')
    assert sum(value[1] for value in records.values()) == 100
    assert records[('R', '1')][0] == 10


@pytest.mark.parametrize('old,new', [
    ('10.00\t10\t10', '10.00\t10\t11'),
    ('10.00\t10\t10', '11.00\t10\t10'),
    ('10.00\t10\t10', 'NaN\t10\t10'),
    ('10.00\t10\t10', '10.00\t10\t9'),
])
def test_report_invalid_counts_and_percentages_block_audit(tmp_path, old, new):
    path = report(tmp_path)
    path.write_text(path.read_text().replace(old, new))
    with pytest.raises(ValueError):
        read_report(path)


def test_report_duplicate_taxon_is_not_silently_overwritten(tmp_path):
    path = report(tmp_path)
    path.write_text(path.read_text() + '10.00\t10\t10\tS\t2\tExample #20\n')
    with pytest.raises(ValueError, match='duplicate'):
        read_report(path)


def test_combined_comments_sample_aliases_and_full_name(tmp_path):
    result = compare_combined(combined(tmp_path), {'S1': read_report(report(tmp_path))})
    assert result == {'taxa': 3, 'count_comparisons': 6, 'mismatches': []}


def test_combined_detects_changed_measurement(tmp_path):
    result = compare_combined(combined(tmp_path, taxon_count=9), {'S1': read_report(report(tmp_path))})
    assert len(result['mismatches']) == 1


def test_combined_rejects_unknown_sample(tmp_path):
    path = combined(tmp_path)
    path.write_text(path.read_text().replace('S1.report', 'Other.report'))
    with pytest.raises(ValueError, match='sample IDs'):
        compare_combined(path, {'S1': read_report(report(tmp_path))})


def test_matrix_matches_by_rank_taxid_and_preserves_name_discrepancy(tmp_path):
    records = read_report(report(tmp_path))
    path = tmp_path / 'matrix.csv'
    with path.open('w', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['lvl_type', 'taxid', 'name', 'S1'])
        for (rank, taxid), (clade, _, name) in records.items():
            writer.writerow([rank, taxid, name.split('#')[0], clade])
    result = compare_matrix(path, {'S1': records}, {key: value[2] for key, value in records.items()})
    assert result['count_mismatches'] == []
    assert result['name_differences'] == [{'taxon': ('S', '2'), 'matrix': 'Example', 'report': 'Example #20'}]
