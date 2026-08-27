"""Read-only audit of metadata.xlsx, kraken_raw and tsv_long; never opens a DB.

Run with the optional dependencies in scripts/requirements-data.txt.
Detailed JSON contains source research data and must remain outside Git.
"""

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import statistics


def sha256(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def report_paths(directory):
    # macOS tar can add AppleDouble resource-fork sidecars on Linux. These are
    # filesystem metadata, NOT additional samples or UTF-8 Kraken reports.
    return sorted(path for path in directory.glob('*.report') if not path.name.startswith('._'))


def read_metadata(path):
    from openpyxl import load_workbook

    book = load_workbook(path, read_only=True, data_only=False)
    sheets = {}
    try:
        for name in ('Sheet1', 'Sheet2'):
            iterator = book[name].iter_rows(values_only=True)
            header = next(iterator)
            if len(header) != len(set(header)):
                raise ValueError(f'{name}: duplicate headers')
            rows = []
            for number, values in enumerate(iterator, 2):
                if not any(value is not None for value in values):
                    continue
                if any(isinstance(value, str) and value.startswith('=') for value in values):
                    raise ValueError(f'{name}:{number}: formula requires explicit review')
                rows.append({'excel_row': number, **dict(zip(header, values))})
            sheets[name] = rows
        return sheets
    finally:
        book.close()


def read_report(path):
    records = {}
    percentages = {}
    with path.open(encoding='utf-8') as stream:
        for number, row in enumerate(csv.reader(stream, delimiter='\t'), 1):
            if len(row) != 6:
                raise ValueError(f'{path.name}:{number}: expected six columns')
            percent, clade, direct, rank, taxid, name = row
            key = (rank.strip(), taxid.strip())
            values = (int(clade), int(direct), name.strip())
            if key in records or not key[1] or not values[2]:
                raise ValueError(f'{path.name}:{number}: duplicate or empty taxon')
            if not 0 <= values[1] <= values[0]:
                raise ValueError(f'{path.name}:{number}: invalid counts')
            records[key] = values
            percentages[key] = float(percent)
    total = records[('U', '0')][0] + records[('R', '1')][0]
    if total <= 0 or sum(row[1] for row in records.values()) != total:
        raise ValueError(f'{path.name}: direct counts do not sum to total fragments')
    for key, (clade, direct, name) in records.items():
        percent = percentages[key]
        if clade > total or not math.isfinite(percent) or abs(percent - clade / total * 100) > 0.00501:
            raise ValueError(f'{path.name}: percentage/count mismatch at {key}')
    return records


def compare_combined(path, raw):
    mapping = {}
    seen = set()
    comparisons = 0
    mismatches = []
    with path.open(encoding='utf-8') as stream:
        for line in stream:
            if line.startswith('#S'):
                prefix, sample = line.rstrip('\r\n').split('\t')
                if prefix[1:] in mapping:
                    raise ValueError('Duplicate combined sample alias')
                mapping[prefix[1:]] = sample.removesuffix('.report')
            elif line.startswith('#perc\t'):
                header = line.rstrip('\r\n').lstrip('#').split('\t')
                break
        else:
            raise ValueError('Missing combined header')
        if len(mapping) != len(raw) or set(mapping.values()) != set(raw):
            raise ValueError('Combined sample IDs differ from reports')
        expected_header = ['perc', 'tot_all', 'tot_lvl']
        for prefix in mapping:
            expected_header.extend([prefix + '_all', prefix + '_lvl'])
        if header != expected_header + ['lvl_type', 'taxid', 'name']:
            raise ValueError('Unexpected combined columns')
        for row in csv.DictReader(stream, fieldnames=header, delimiter='\t'):
            key = (row['lvl_type'], row['taxid'])
            if key in seen:
                raise ValueError(f'Duplicate combined taxon {key}')
            seen.add(key)
            all_sum = direct_sum = 0
            for prefix, sample in mapping.items():
                pair = (int(row[prefix + '_all']), int(row[prefix + '_lvl']))
                expected = raw[sample].get(key)
                comparisons += 2
                if pair != ((0, 0) if expected is None else expected[:2]):
                    mismatches.append({'sample_id': sample, 'taxon': key, 'counts': pair})
                if expected and row['name'].strip() != expected[2]:
                    mismatches.append({'sample_id': sample, 'taxon': key, 'field': 'name'})
                all_sum += pair[0]
                direct_sum += pair[1]
            if (all_sum, direct_sum) != (int(row['tot_all']), int(row['tot_lvl'])):
                raise ValueError(f'Combined totals disagree at {key}')
    if seen != set().union(*(set(rows) for rows in raw.values())):
        raise ValueError('Combined taxon set differs from reports')
    return {'taxa': len(seen), 'count_comparisons': comparisons, 'mismatches': mismatches}


def compare_matrix(path, raw, taxa):
    seen = set()
    mismatches, name_differences = [], []
    with path.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames[:3] != ['lvl_type', 'taxid', 'name'] or set(reader.fieldnames[3:]) != set(raw):
            raise ValueError('Matrix sample IDs differ from reports')
        if len(reader.fieldnames) != len(set(reader.fieldnames)):
            raise ValueError('Duplicate matrix columns')
        for row in reader:
            key = (row['lvl_type'], row['taxid'])
            if key in seen or key not in taxa:
                raise ValueError(f'Duplicate/unknown matrix taxon {key}')
            seen.add(key)
            if row['name'].strip() != taxa[key]:
                name_differences.append({'taxon': key, 'matrix': row['name'].strip(), 'report': taxa[key]})
            for sample in raw:
                expected = raw[sample].get(key, (0, 0, ''))[0]
                if int(row[sample]) != expected:
                    mismatches.append({'sample_id': sample, 'taxon': key, 'matrix': row[sample], 'report': expected})
    if seen != set(taxa):
        raise ValueError('Matrix taxon set differs from reports')
    return {'taxa': len(seen), 'count_comparisons': len(seen) * len(raw),
            'count_mismatches': mismatches, 'name_differences': name_differences}


def audit(root):
    root = Path(root).resolve()
    paths = [root / 'metadata.xlsx', root / 'kraken_raw/combined.tsv', root / 'tsv_long/combined.tsv',
             root / 'tsv_long/all_levels_abundance_matrix.csv', *report_paths(root / 'kraken_raw')]
    hashes = {str(path.relative_to(root)): sha256(path) for path in paths}
    sheets = read_metadata(root / 'metadata.xlsx')
    meta = sheets['Sheet2']
    ids = [str(row['sample_id']).strip() for row in meta]
    if not ids or len(ids) != len(set(ids)):
        raise ValueError('Empty or duplicate Sheet2 sample IDs')
    reference = defaultdict(list)
    for row in sheets['Sheet1']:
        reference[row['Name']].append(row)
    raw = {path.stem: read_report(path) for path in paths if path.suffix == '.report'}
    if set(raw) != set(ids):
        raise ValueError(f'Sample mismatch: metadata-only={set(ids)-set(raw)}, reports-only={set(raw)-set(ids)}')
    taxa = {}
    species_sum, prevalence = Counter(), Counter()
    qc = []
    for sample, records in raw.items():
        total = records[('U', '0')][0] + records[('R', '1')][0]
        classified = records[('R', '1')][0]
        qc.append({'sample_id': sample, 'total_fragments': total, 'classified_fragments': classified,
                   'classified_fraction': classified / total})
        for key, (clade, direct, name) in records.items():
            if key in taxa and taxa[key] != name:
                raise ValueError(f'Conflicting raw names for {key}')
            taxa[key] = name
            if key[0] == 'S':
                species_sum[key] += clade / total
                prevalence[key] += clade > 0
    combined = compare_combined(root / 'tsv_long/combined.tsv', raw)
    matrix = compare_matrix(root / 'tsv_long/all_levels_abundance_matrix.csv', raw, taxa)
    if combined['mismatches'] or matrix['count_mismatches']:
        raise ValueError('Derived count discrepancies; inspect inputs before importing')
    if hashes['kraken_raw/combined.tsv'] != hashes['tsv_long/combined.tsv']:
        raise ValueError('Two combined.tsv files differ')
    if hashes != {str(path.relative_to(root)): sha256(path) for path in paths}:
        raise ValueError('Source changed during audit')
    distribution_fields = ('province', 'region', 'dynasty', 'period', 'sex', 'subsistence_pattern')
    return {
        'status': 'counts_verified_metadata_review_required',
        'sample_count': len(ids), 'taxon_count': len(taxa),
        'abundance_records': sum(len(rows) for rows in raw.values()),
        'rank_counts': dict(sorted(Counter(key[0] for key in taxa).items())),
        'sheet1_rows': len(sheets['Sheet1']), 'sheet1_unique_ids': len(reference),
        'sheet1_only_ids': sorted(set(reference) - set(ids)),
        'sheet1_duplicates': {key: rows for key, rows in reference.items() if len(rows) > 1},
        'distributions': {field: dict(Counter(str(row[field]).strip() for row in meta)) for field in distribution_fields},
        'site_count': len({row['site_name'] for row in meta}),
        'coordinate_pairs': len({(row['latitude'], row['longitude']) for row in meta}),
        'invalid_latitude_count': sum(not -90 <= float(row['latitude']) <= 90 for row in meta),
        'latitude_range': [min(row['latitude'] for row in meta), max(row['latitude'] for row in meta)],
        'longitude_range': [min(row['longitude'] for row in meta), max(row['longitude'] for row in meta)],
        'date_review': [{'sample_id': row['sample_id'], 'estimated_year': row['estimated_year'],
                         'reference_dates': [r['Date'] for r in reference[row['sample_id']]]} for row in meta],
        'total_fragments': sum(row['total_fragments'] for row in qc),
        'classified_fragments': sum(row['classified_fragments'] for row in qc),
        'median_classified_fraction': statistics.median(row['classified_fraction'] for row in qc),
        'classified_fraction_range': [min(row['classified_fraction'] for row in qc), max(row['classified_fraction'] for row in qc)],
        'fragments_range': [min(row['total_fragments'] for row in qc), max(row['total_fragments'] for row in qc)],
        'sample_qc': qc,
        'top_species': [{'taxid': key[1], 'name': taxa[key], 'mean_fraction_all_fragments': value / len(ids),
                         'detected_samples': prevalence[key]} for key, value in species_sum.most_common(10)],
        'combined_check': combined, 'matrix_check': matrix, 'source_sha256': hashes,
        'note': 'No database writes. Counts are fragments (reads or read pairs), not cross-rank sums. Dates/coordinates not corrected.',
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-dir', required=True, type=Path)
    parser.add_argument('--output', type=Path, help='New private JSON outside the source directory and Git checkout')
    args = parser.parse_args()
    if args.output:
        target = args.output.resolve()
        for protected in (args.source_dir.resolve(), Path(__file__).resolve().parents[1]):
            if target.is_relative_to(protected):
                parser.error('Output must be outside source data and Git checkout')
        if target.exists():
            parser.error('Refusing to overwrite an existing report')
    result = audit(args.source_dir)
    if args.output:
        descriptor = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
            json.dump(result, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
    print(json.dumps({key: result[key] for key in ('status', 'sample_count', 'taxon_count', 'abundance_records',
                     'total_fragments', 'classified_fragments', 'invalid_latitude_count')}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
