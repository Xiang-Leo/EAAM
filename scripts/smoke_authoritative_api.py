"""Read-only API contract checks against an isolated authoritative SQLite DB."""

import argparse
import csv
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.main import app
from app.database import get_db


def smoke(database):
    engine = create_engine(f'sqlite:///{database.resolve().as_uri()}?mode=ro&uri=true', connect_args={'check_same_thread': False})

    def readonly_db():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = readonly_db
    client = TestClient(app)  # No lifespan: no bootstrap users or schema writes.
    try:
        def get(path, **params):
            response = client.get(path, params=params)
            assert response.status_code == 200, (path, response.status_code)
            return response

        summary = get('/api/summary').json()
        assert [summary[k] for k in ('sample_count', 'taxon_count', 'abundance_count')] == [118, 17782, 419912]
        assert sum(row['count'] for row in summary['sample_locations']) == 118
        assert all(-90 <= row['latitude'] <= 90 and -180 <= row['longitude'] <= 180 for row in summary['sample_locations'])
        release_id = summary['dataset']['id']
        facets = get('/api/samples/facets').json()
        assert len(facets['province']) == 10 and len(facets['dynasty']) == 12
        assert set(facets['sex']) == {'male', 'female', 'unknown'}
        samples = get('/api/samples', limit=500).json()['items']
        assert len(samples) == 118
        if summary['dataset']['policies'].get('version') == 'metadata-20261130-v1':
            assert sum(s['estimated_year_bp'] is not None for s in samples) == 117
            assert sum(s['error_bp'] is not None for s in samples) == 9
            assert sum(s['older_bp'] is not None and s['younger_bp'] is not None for s in samples) == 108
            assert get('/api/samples/SD_LateNeolithiAge_1').json()['estimated_year_bp'] is None
            assert get('/api/samples/GS_WestZhou_1').json()['estimated_year_bp'] == 2886
            assert len(list(csv.DictReader(io.StringIO(get('/api/samples/export').text)))) == 118
        else:
            conflicts = [s['sample_id'] for s in samples if s['estimated_year'] is None]
            assert set(conflicts) == {'HN_WestZhou_2', 'HN_WestZhou_3'}
        duplicate = get('/api/samples/SD_Han_13').json()
        assert duplicate['sex'] == 'female' and len(duplicate['evidence']['sheet1']) == 2
        assert get('/api/samples', sex='female').json()['total'] == 40
        assert get('/api/samples/JS_Ming_3/taxa', rank='species').json()
        named = get('/api/taxa/search', q='USAMRU Malaysia').json()
        assert any(row['taxid'] == '1249667' and row['name'].endswith('#20') for row in named)
        top = get('/api/taxa/top', rank='species', top_n=5).json()
        assert top[0]['name'] == 'Olsenella sp. oral taxon 807'
        assert abs(top[0]['mean_abundance'] - .006871152297323161) < 1e-8
        assert top[0]['sample_count'] == top[0]['detected_sample_count'] == 118
        dist = get(f"/api/taxa/{top[0]['taxid']}/distribution", rank='species', group_by='province').json()['data']
        weighted = sum(r['mean_abundance'] * r['sample_count'] for r in dist) / 118
        assert abs(weighted - top[0]['mean_abundance']) < 1e-8
        export = get('/api/taxa/export', rank='species', region='华东地区', format='matrix')
        assert export.headers['x-eaam-dataset-release'] == release_id
        rows = list(csv.DictReader(io.StringIO(export.content.decode('utf-8-sig'))))
        assert len(rows) == 35 and all(row['region'] == '华东地区' for row in rows)
        print({'api_smoke': 'passed', 'release_id': release_id, 'samples': len(samples), 'export_samples': len(rows)})
    finally:
        client.close()
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, required=True)
    smoke(parser.parse_args().database)
