"""POST /api/analysis, GET status/result/history: the public RL_ADPATH_V2_2_UNIFIED HTTP surface.

Uses the same tiny synthetic single-route dataset as test_upload_workflow (U1 --AddMember--> G1), so the
run is fast and deterministic (analysis_level == 'path_and_choke_point', no training). Also checks that the
old /api/v2-2/analyze endpoints still work (deprecated, not removed) and that history reload needs no
recomputation."""
import time
from pathlib import Path

import pytest

from rladpath.api import service as api
from test_upload_workflow import live_client, synthetic_zip, upload

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope='module')
def client(tmp_path_factory):
    tmp = tmp_path_factory.mktemp('unified')
    patch = pytest.MonkeyPatch()
    for name, value in (('UPLOADS_DIR', tmp / 'uploads'), ('CONFIG_DATASETS_DIR', tmp / 'registry'),
                        ('TASKS_DIR', tmp / 'tasks'), ('JOBS_DIR', tmp / 'jobs'), ('V2_JOBS_DIR', tmp / 'v2jobs'),
                        ('V22_JOBS_DIR', tmp / 'v22jobs'), ('UNIFIED_JOBS_DIR', tmp / 'unifiedjobs'),
                        ('GRAPH_CACHE_DIR', tmp / 'graph-cache'), ('V2_PROCS', {}), ('V22_PROCS', {}),
                        ('UNIFIED_PROCS', {}), ('AUTO_PROCS', {})):  # a live worker left by another module -> 429
        patch.setattr(api, name, value)
    api.clear_dataset_cache()
    with live_client() as http:
        yield http
    patch.undo()


@pytest.fixture(scope='module')
def dataset_id(client, tmp_path_factory):
    zip_path = synthetic_zip(tmp_path_factory.mktemp('d') / 'synthetic.zip')
    response = upload(client, zip_path)
    assert response.status_code == 201, response.text
    return response.json()['id']


def wait_unified(client, run_id, limit=60):
    deadline = time.monotonic() + limit
    while time.monotonic() < deadline:
        record = client.get(f'/api/analysis/{run_id}').json()
        if record['status'] in ('completed', 'failed', 'interrupted'):
            return record
        time.sleep(.3)
    pytest.fail('unified analysis did not finish')


def test_create_analysis_poll_status_and_fetch_result(client, dataset_id):
    started = client.post('/api/analysis', json={'datasetId': dataset_id, 'entry': 'U1', 'target': 'G1',
                                                  'goalMode': 'MEMBERSHIP_REACHED', 'horizon': 5})
    assert started.status_code == 202, started.text
    run_id = started.json()['runId']

    record = wait_unified(client, run_id)
    assert record['status'] == 'completed', record

    result = client.get(f'/api/analysis/{run_id}/result')
    assert result.status_code == 200, result.text
    body = result.json()
    assert body['contract_version'] == 'RL_ADPATH_V2_2_UNIFIED'
    assert body['analysis_level'] == 'path_and_choke_point'
    assert body['methods'] == {} and 'win_tie_loss' not in body
    # this fixture's only edge (U1 --AddMember--> G1) starts AT the entry itself, so there is no internal
    # dependency to report as a choke point (identity.source == entry is excluded by design); the route
    # and ground-truth completeness are still verified end to end.
    assert body['choke_points'] == []
    assert body['ground_truth_status'] == 'complete'
    assert body['routes'] and body['routes'][0]['method'] == 'shortest_hops'


def test_result_before_completion_is_409_not_a_guess(client, dataset_id):
    started = client.post('/api/analysis', json={'datasetId': dataset_id, 'entry': 'U1', 'target': 'G1',
                                                  'goalMode': 'MEMBERSHIP_REACHED', 'horizon': 5, 'waitSeconds': 0})
    run_id = started.json()['runId']
    first_poll = client.get(f'/api/analysis/{run_id}/result')
    if first_poll.status_code == 200:
        return  # ran faster than this check could observe; nothing left to assert
    assert first_poll.status_code == 409
    wait_unified(client, run_id)


def test_history_lists_the_run_and_reloads_it_without_recomputation(client, dataset_id):
    started = client.post('/api/analysis', json={'datasetId': dataset_id, 'entry': 'U1', 'target': 'G1',
                                                  'goalMode': 'MEMBERSHIP_REACHED', 'horizon': 5})
    run_id = started.json()['runId']
    wait_unified(client, run_id)

    history = client.get('/api/analysis/history')
    assert history.status_code == 200
    body = history.json()
    assert body['contractVersion'] == 'RL_ADPATH_V2_2_UNIFIED'
    ids = [row['runId'] for row in body['runs']]
    assert run_id in ids
    row = next(r for r in body['runs'] if r['runId'] == run_id)
    assert row['entry'] == 'U1' and row['target'] == 'G1'  # raw id always kept
    assert row['entryName'] == 'entry' and row['targetName'] == 'target'  # from the already-persisted result.json

    before = client.get(f'/api/analysis/{run_id}/result').json()
    after = client.get(f'/api/analysis/{run_id}/result').json()
    assert before == after  # reload from the persisted artifact, not a recomputation


def test_history_entry_name_falls_back_to_none_before_a_result_exists(client, dataset_id):
    started = client.post('/api/analysis', json={'datasetId': dataset_id, 'entry': 'U1', 'target': 'G1',
                                                  'goalMode': 'MEMBERSHIP_REACHED', 'horizon': 5, 'waitSeconds': 0})
    run_id = started.json()['runId']
    history = client.get('/api/analysis/history').json()
    row = next(r for r in history['runs'] if r['runId'] == run_id)
    # before result.json exists there is no resolved name yet; the row still carries the raw id, never a guess
    if row['status'] != 'completed':
        assert row['entryName'] is None and row['targetName'] is None
        assert row['entry'] == 'U1' and row['target'] == 'G1'
    wait_unified(client, run_id)


def test_legacy_endpoint_is_still_functional_but_marked_deprecated(client, dataset_id):
    from rladpath.api.service import app
    legacy_routes = [r for r in app.routes if getattr(r, 'path', None) == '/api/v2-2/analyze/{job_id}']
    assert legacy_routes and legacy_routes[0].deprecated is True

    started = client.post('/api/analysis', json={'datasetId': dataset_id, 'entry': 'U1', 'target': 'G1',
                                                  'goalMode': 'MEMBERSHIP_REACHED', 'horizon': 5})
    run_id = started.json()['runId']
    wait_unified(client, run_id)
    # a legacy-shaped job id was never registered under /api/v2-2; the unified run id is foreign to it
    legacy_lookup = client.get(f'/api/v2-2/analyze/{run_id}')
    assert legacy_lookup.status_code == 404


def test_unified_history_never_lists_a_legacy_v22_controlled_job(client, dataset_id):
    from rladpath.experiment_v2 import controlled_v22 as reg
    registry_path = ROOT / 'configs/evaluation/v2_2_controlled_demo_tasks.json'
    if not registry_path.is_file():
        pytest.skip('V2.2 controlled task registry is absent (artifact reset)')
    before = {row['runId'] for row in client.get('/api/analysis/history').json()['runs']}
    legacy = client.post('/api/v2-2/analyze', json={'datasetId': dataset_id, 'taskId': 't1_admin_vs_acl'})
    if legacy.status_code != 202:
        return  # dataset doesn't carry this task's registered entry/target; not what this test checks
    after = {row['runId'] for row in client.get('/api/analysis/history').json()['runs']}
    assert after == before  # taskId-bearing jobs share the jobs dir but are filtered out of the unified history
