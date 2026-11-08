"""Demo (/grounded) API: task identity, history pointers, graph adapter, safe exports, cache hit without a trainer.

Works on a temporary copy of the demo store; the real store is only read.
"""
import csv
import io
import json
import shutil

import pytest

from rladpath.api import grounded_v4_api as api

REAL_STORE = api._store_root()


def _completed_job():
    for job in sorted((REAL_STORE / 'jobs').iterdir()):
        if api._verified_result(job) is not None and (job / 'request.json').is_file():
            request = json.loads((job / 'request.json').read_text(encoding='utf8'))
            if (REAL_STORE / 'datasets' / (request['dataset_id'] + '.json')).is_file():
                return job, request
    pytest.skip('no completed demo job in the store')


@pytest.fixture
def store(tmp_path, monkeypatch):
    job, request = _completed_job()
    root = tmp_path / 'upload_mode'
    (root / 'jobs').mkdir(parents=True)
    (root / 'datasets').mkdir()
    shutil.copytree(job, root / 'jobs' / job.name)
    shutil.copyfile(REAL_STORE / 'datasets' / (request['dataset_id'] + '.json'), root / 'datasets' / (request['dataset_id'] + '.json'))
    if (REAL_STORE / 'cache' / request['cache_key']).is_dir():
        shutil.copytree(REAL_STORE / 'cache' / request['cache_key'], root / 'cache' / request['cache_key'])
    monkeypatch.setattr(api, '_store_root', lambda: root)
    api._dataset_labels.cache_clear()
    monkeypatch.setattr(api, '_spawn_worker', lambda directory: pytest.fail('trainer spawned'))
    return root, job.name, request


def test_status_and_history_carry_task_identity(store):
    root, job_id, request = store
    row = api.status(job_id)
    assert row['mode'] == 'demo' and row['partOfRegistered615'] is False
    assert row['task']['datasetSha256'] == request['dataset_id']
    assert (row['task']['entry'], row['task']['target']) == (request['entry'], request['target'])
    assert row['task']['started'] == request['started'] and row['task']['targetName']
    listed = api.history()['analyses']
    assert [r['analysisId'] for r in listed] == [job_id]
    assert 'result' not in listed[0]  # history is pointers only; opening fetches by id
    assert listed[0]['task'] == row['task']


def test_graph_uses_only_stored_data_and_never_draws_untraced_policies(store):
    root, job_id, _ = store
    g = api.graph(job_id)
    edge_ids = {e['id'] for e in g['edges']}
    node_ids = {n['id'] for n in g['nodes']}
    assert g['mode'] == 'demo' and g['partOfRegistered615'] is False and g['stopIsEdge'] is False
    assert api._STOP_ACTION_ID not in edge_ids and api._STOP_ACTION_ID not in node_ids
    assert set(g['overlays']['witness']) <= edge_ids and set(g['overlays']['dijkstra_path']) <= edge_ids
    for m in ('q', 'dp', 'dijkstra', 'greedy'):
        assert set(g['overlays']['removed_by_occupancy'][m]) <= edge_ids
    assert g['policyTraces']['q'] is None and g['policyTraces']['dp'] is None and g['policyTraces']['greedy'] is None
    assert g['policyTraces']['reason']
    assert all(n['type'] for n in g['nodes'])
    for e in g['edges']:
        assert e['source'] in node_ids and e['target'] in node_ids


def test_exports_carry_identity_and_demo_mode(store):
    root, job_id, request = store
    body = api.export(job_id, 'json')
    assert body['mode'] == 'demo' and body['part_of_registered_615'] is False
    assert body['dataset_sha256'] == request['dataset_id'] and body['entry'] == request['entry']
    assert body['target'] == request['target'] and body['model_version'] and body['horizon'] is not None
    stored = api.status(job_id)['result']
    assert all(body[k] == v for k, v in stored.items())  # result fields unchanged at top level
    md = api.export(job_id, 'md').body.decode('utf-8')
    assert 'not part of the 615' in md and request['dataset_id'] in md and 'mode' in md
    text = api.export(job_id, 'csv').body.decode('utf-8')
    rows = list(csv.DictReader(io.StringIO(text)))
    assert rows and all(r['mode'] == 'demo' and r['part_of_registered_615'] == 'false' for r in rows)
    assert all(r['dataset_sha256'] == request['dataset_id'] for r in rows)
    metrics = [r for r in rows if r['record'] == 'metric']
    assert {r['method'] for r in metrics} == {'q', 'dijkstra', 'greedy', 'dp'}
    for r in metrics:
        float(r['value'])  # numbers stay machine-readable


def test_csv_neutralises_formula_injection(store):
    root, job_id, _ = store
    result_path = root / 'jobs' / job_id / 'result.json'
    result = json.loads(result_path.read_text(encoding='utf8'))
    first = result['witness'][0]
    result['actions'][first]['capability'] = '=HYPERLINK("http://x","y")'
    result['actions'][first]['type'] = '+cmd'
    result_path.write_text(json.dumps(result, sort_keys=True, separators=(',', ':')) + '\n', encoding='utf8')
    (root / 'jobs' / job_id / 'result.sha256.json').write_text(json.dumps({'sha256': api._object_digest(result)}), encoding='utf8')
    rows = list(csv.DictReader(io.StringIO(api.export(job_id, 'csv').body.decode('utf-8'))))
    step = [r for r in rows if r['record'] == 'witness_step' and r['action_id'] == first][0]
    assert step['capability'].startswith("'=") and step['action_type'].startswith("'+")
    assert api._cell(-1.5) == '-1.5'  # negative numbers are not text and stay numeric


def test_bad_export_format_and_unknown_job(store):
    root, job_id, _ = store
    with pytest.raises(api.HTTPException) as e:
        api.export(job_id, 'xlsx')
    assert e.value.status_code == 422
    with pytest.raises(api.HTTPException) as e:
        api.graph('0' * 32)
    assert e.value.status_code == 404


def test_cache_hit_does_not_spawn_trainer(store):
    root, job_id, request = store
    if not (root / 'cache' / request['cache_key']).is_dir():
        pytest.skip('cached result for this job not present')
    expected = api.make_cache_identity(dataset_sha256=request['dataset_id'], entry=request['entry'], target=request['target'],
                                       config_sha256=request['config_sha256'], source_sha256=api._source_digest())
    if expected != request['cache_key']:
        pytest.skip('stored cache key belongs to a different source digest')
    response = api.start_job(api.StartRequest(datasetId=request['dataset_id'], entry=request['entry'], target=request['target']))
    assert response['cache'] == 'hit' and response['status'] == 'completed'
    new_dir = root / 'jobs' / response['analysisId']
    assert not (new_dir / 'worker.json').exists() and not (new_dir / 'stdout.log').exists()
