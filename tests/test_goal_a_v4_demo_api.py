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


def test_cache_hit_does_not_spawn_trainer(tmp_path, monkeypatch):
    # Deterministic: a current-contract cache entry under the computed identity is served without a worker. No real
    # store job is used, so this never skips on a source-digest mismatch.
    import hashlib
    from rladpath.paths import CODE_ROOT
    from test_goal_a_v4_gpo import S, make_base
    monkeypatch.setattr(api, '_store_root', lambda: tmp_path)
    monkeypatch.setattr(api, '_read_dataset', lambda dataset: {'loaded': {}})
    monkeypatch.setattr(api, 'facts_from_sharphound', lambda loaded: make_base().gpo_facts)
    monkeypatch.setattr(api, '_source_digest', lambda: 'b' * 64)
    monkeypatch.setattr(api, '_WORKERS', {})
    monkeypatch.setattr(api, '_spawn_worker', lambda directory: pytest.fail('cache hit must not spawn a trainer'))
    config_sha = hashlib.sha256((CODE_ROOT / 'configs/grounded_v2_c5_freeze.yaml').read_bytes()).hexdigest()
    key = api.make_cache_identity(dataset_sha256='a' * 64, entry=S['entry'], target=S['target'], config_sha256=config_sha, source_sha256='b' * 64)
    cached = {'cache_key': key, 'status': 'complete', 'horizon': 8, 'demo_contract_version': api.DEMO_CONTRACT_VERSION,
              'method_set_contract': api.METHOD_SET_CONTRACT, 'q_policy_contract': api.Q_POLICY_CONTRACT, 'witness': [],
              'verification_contract': api.VERIFICATION_CONTRACT,
              'choke_verification': {'verificationContract': api.VERIFICATION_CONTRACT, 'horizon': 8}}
    api._write_json(tmp_path / 'cache' / key / 'result.json', cached)
    api._write_json(tmp_path / 'cache' / key / 'result.sha256.json', {'sha256': api._object_digest(cached)})
    response = api.start_job(api.StartRequest(datasetId='a' * 64, entry=S['entry'], target=S['target']))
    assert response['cache'] == 'hit' and response['status'] == 'completed'
    new_dir = tmp_path / 'jobs' / response['analysisId']
    assert not (new_dir / 'worker.json').exists() and not (new_dir / 'stdout.log').exists()


def _det_graph_store(tmp_path, monkeypatch, facts, entry, target):
    """A deterministic demo store: one completed job over a monkeypatched synthetic snapshot, no training."""
    from rladpath.env.goal_a_v4.mdp import build_research_task
    from rladpath.env.goal_a_v4.task_profiles import FULL_PROFILE
    monkeypatch.setattr(api, '_store_root', lambda: tmp_path)
    monkeypatch.setattr(api, '_read_dataset', lambda dataset: {'loaded': {'synthetic': True}})
    monkeypatch.setattr(api, '_facts', lambda loaded: (facts, []))
    api._dataset_labels.cache_clear()
    # the registry an H=8 demo job really trains on (the task graph re-derives and checks it)
    task = build_research_task(facts, entry, target, dataset_sha256='a' * 64, profile=FULL_PROFILE, manifest_seed=7)
    assert task['status'] == 'valid'
    m = {'return': 1.0, 'p_goal': 0.5, 'p_detected': 0.1, 'expected_real_actions': float(task['d_star'])}
    result = {'status': 'complete', 'horizon': 8, 'd_star': task['d_star'], 'model_version': 'a3-capabilities-v4-goal-a-gpo',
              'demo_contract_version': api.DEMO_CONTRACT_VERSION, 'full_witness_replay': True,
              'witness': list(task['witness']), 'dijkstra_path': list(task['witness']),
              'actions': {a: dict(v) for a, v in task['actions'].items()},
              'metrics': {k: dict(m) for k in ('q', 'dijkstra', 'greedy', 'dp')},
              'remediation': {k: {'removed': list(task['witness'])[:1]} for k in ('q', 'dijkstra', 'greedy', 'dp')},
              'manifest_seed': 7, 'manifest_sha256': task['manifest']['sha256']}
    job = 'a' * 32
    folder = tmp_path / 'jobs' / job
    api._write_json(folder / 'request.json', {'dataset_id': 'a' * 64, 'entry': entry, 'target': target, 'horizon': 8,
                                              'demo_contract_version': api.DEMO_CONTRACT_VERSION, 'started': '2026-11-09T00:00:00+00:00'})
    api._write_json(folder / 'result.json', result)
    api._write_json(folder / 'result.sha256.json', {'sha256': api._object_digest(result)})
    api._write_json(folder / 'progress.json', {'stage': 'complete', 'cache': 'hit'})
    return job


def test_graph_emits_supporting_memberof_from_the_pinned_snapshot(tmp_path, monkeypatch):
    from goal_a_v4_membership_fixtures import DA, ENTRY, G, SVC, T, demo1_like
    facts = demo1_like()
    job = _det_graph_store(tmp_path, monkeypatch, facts, ENTRY, T)
    g = api.graph(job)
    assert g['graphSchemaVersion'] == 'grounded-v4-task-graph-v1' and g['membershipSchemaVersion'] == 'grounded-v4-graph-membership-v1'
    assert g['provenanceStatus'] == 'complete' and g['membershipComplete'] is True
    # action edges carry no MemberOf; MemberOf lives only in contextEdges
    assert all(e['type'] != 'MEMBER_OF' for e in g['edges'])
    context = {(e['source'], e['target']): e for e in g['contextEdges']}
    assert set(context) == {(SVC, G), (DA, T)}
    for e in g['contextEdges']:
        assert e['isAction'] is False and e['type'] == 'MEMBER_OF' and e['edgeClass'] == 'supporting_relation'
    node_ids = {n['id'] for n in g['nodes']}
    assert {SVC, G, DA, T} <= node_ids                                  # intermediate group + goal group are drawn
    witness = g['overlayContext']['witness']
    assert witness['supportingRelationIds'] == [context[(SVC, G)]['id']]
    assert witness['goalMembershipEdgeIds'] == [context[(DA, T)]['id']]
    assert witness['complete'] is True
    # MemberOf is not a choke candidate
    membership_ids = {e['id'] for e in g['contextEdges']}
    for m in ('q', 'dijkstra', 'greedy', 'dp'):
        assert membership_ids.isdisjoint(set(g['overlays']['removed_by_occupancy'][m]))
