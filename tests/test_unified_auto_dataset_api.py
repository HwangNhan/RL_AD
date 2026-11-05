"""Contract tests for selected-dataset auto analysis and unified history hiding.

All run directories live under ``tmp_path``.  The auto worker boundary is mocked,
so these tests never import a ZIP, build a graph, or train a policy.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import networkx as nx
import pytest

from rladpath.api import service as api
from test_upload_workflow import live_client


class RunningProcess:
    def poll(self):
        return None


@pytest.fixture
def client(tmp_path, monkeypatch):
    registry = tmp_path / 'registry'
    registry.mkdir()
    config_path = registry / 'DS.yaml'
    config_path.write_text(
        'dataset_id: DS\nstage: AD_SNAPSHOT\nsnapshot_role: standalone\n'
        'visibility: private\naction_model_version: a3-capabilities-v2\n',
        encoding='utf-8',
    )
    graph = nx.MultiDiGraph()
    graph.add_node('U', name='entry', type='User')
    graph.add_node('G', name='target', type='Group')

    monkeypatch.setattr(api, 'CONFIG_DATASETS_DIR', registry)
    monkeypatch.setattr(api, 'AUTO_RUNS_DIR', tmp_path / 'analysis_runs')
    monkeypatch.setattr(api, 'UNIFIED_JOBS_DIR', tmp_path / 'manual_runs')
    monkeypatch.setattr(api, 'AUTO_PROCS', {})
    monkeypatch.setattr(api, 'UNIFIED_PROCS', {})
    monkeypatch.setattr(api, 'V2_PROCS', {})
    monkeypatch.setattr(api, 'V22_PROCS', {})
    monkeypatch.setattr(api, 'model', lambda dataset_id: (
        {'dataset_id': dataset_id, 'stage': 'AD_SNAPSHOT', 'snapshot_role': 'standalone',
         'visibility': 'private', 'action_model_version': 'a3-capabilities-v2'},
        config_path, {}, graph, {},
    ))

    calls = []

    # Replace only the OS call: the real admission path (busy check, reservation, spawn, registration and its
    # locking) still runs, so this cannot pass while that path is broken.
    def fake_popen(command, **kwargs):
        directory = Path(command[-1])
        payload = json.loads((directory / 'request.json').read_text(encoding='utf-8'))
        calls.append((directory.name, directory, payload))
        (directory / 'progress.json').write_text(json.dumps({
            'stage': 'building_graph', 'label': 'Dựng graph', 'fraction': .2,
        }), encoding='utf-8')
        return RunningProcess()

    monkeypatch.setattr(api.subprocess, 'Popen', fake_popen)
    api.clear_dataset_cache()
    with live_client() as http:
        yield http, calls, config_path, tmp_path


def post_auto(http, body):
    return http.post('/api/analysis/auto', json=body)


def test_selected_dataset_contract_rejects_unknown_or_extra_fields(client):
    http, _, _, _ = client
    assert post_auto(http, {'datasetId': 'MISSING'}).status_code == 404
    for field in ('entry', 'target', 'seed', 'episodes', 'reward'):
        response = post_auto(http, {'datasetId': 'DS', field: 'forbidden'})
        assert response.status_code == 422, (field, response.text)


def test_selected_dataset_auto_creates_one_run_without_intake(client, monkeypatch):
    http, calls, config_path, tmp_path = client
    monkeypatch.setattr(api, 'admit', lambda *args, **kwargs: pytest.fail('selected dataset must not call admit'))

    response = post_auto(http, {'datasetId': 'DS'})
    assert response.status_code == 202, response.text
    row = response.json()
    assert re.fullmatch(r'[0-9a-f]{32}', row['runId'])
    assert row['contractVersion'] == api.UNIFIED_CONTRACT
    assert row['mode'] == 'auto' and row['datasetId'] == 'DS'
    assert row['datasetReused'] is True and row['status'] == 'running'

    run_dir = tmp_path / 'analysis_runs' / row['runId']
    assert [path for path in (tmp_path / 'analysis_runs').iterdir()] == [run_dir]
    manifest = json.loads((run_dir / 'manifest.json').read_text(encoding='utf-8'))
    # A registered dataset starts on the registered-dataset stage list, not mid-way through the upload one.
    assert manifest == {
        'run_id': row['runId'], 'contract_version': api.UNIFIED_CONTRACT,
        'workflow_version': 'auto-analysis-workflow-v1', 'mode': 'auto',
        'source_filename': None, 'source_zip_sha256': None, 'dataset_id': 'DS',
        'dataset_reused': True, 'parent_run_id': None, 'stage': 'verifying_frozen_config',
        'workflow': 'registered_dataset', 'started_at': manifest['started_at'],
        # GD8: the default Auto strategy is recorded (additive keys only) and has no absolute workflow deadline
        'selection_strategy': 'auto_exhaustive', 'selector_version': 'auto-exhaustive-v1',
        'candidate_universe_version': 'candidate-universe-v1', 'no_absolute_deadline': True,
        'commit_margin_seconds': 60.0, 'startup_grace_seconds': api.AUTO_TIMEOUT_SECONDS,
        # GD9: continuous search; the ladder sizes ONE slice, it is not a retry ceiling
        'search_engine_version': 'resumable-layered-v1', 'checkpoint_schema': 'rladpath-search-checkpoint-v1', 'continuous_search': True,
        'slice_limits': [{'round': 1, 'max_states': 20000, 'max_seconds': 8.0}],
        # GD9.1: every candidate is analysed to the end, subtask by subtask
        'full_candidate_analysis': True, 'analysis_stages': ['reachability', 'routes', 'adaptive_gate', 'choke_points'],
    }
    assert manifest['started_at']
    assert not list(run_dir.glob('*.zip')) and not (run_dir / 'snapshot').exists()

    assert len(calls) == 1
    _, called_dir, payload = calls[0]
    assert called_dir == run_dir
    assert payload == {
        'datasetId': 'DS', 'configPath': str(config_path), 'root': str(api.ROOT),
        'sourceFilename': None, 'sourceZipSha256': None,
        'datasetReused': True, 'parentRunId': None, 'workflow': 'registered_dataset', 'selectionStrategy': 'auto_exhaustive',
    }
    history = http.get('/api/analysis/history').json()['runs']
    assert any(item['runId'] == row['runId'] and item['status'] == 'running' for item in history)


def test_selected_dataset_auto_refuses_when_an_rl_worker_is_busy(client):
    http, calls, _, _ = client
    api.UNIFIED_PROCS['busy'] = (RunningProcess(), 0.0)
    try:
        response = post_auto(http, {'datasetId': 'DS'})
        assert response.status_code == 429
        assert calls == []
    finally:
        api.UNIFIED_PROCS.clear()


def make_auto_run(run_root: Path, run_id: str, status: str):
    directory = run_root / run_id
    directory.mkdir(parents=True)
    (directory / 'manifest.json').write_text(json.dumps({
        'run_id': run_id, 'contract_version': api.UNIFIED_CONTRACT, 'mode': 'auto',
        'dataset_id': 'DS', 'dataset_reused': True, 'stage': 'completed',
        'started_at': '2026-10-25T00:00:00+00:00',
    }), encoding='utf-8')
    if status == 'completed':
        (directory / 'result.json').write_text(json.dumps({
            'contract_version': api.UNIFIED_CONTRACT, 'run_id': run_id, 'sentinel': 'unchanged',
        }), encoding='utf-8')
    elif status in ('failed', 'interrupted'):
        (directory / 'error.json').write_text(json.dumps({
            'code': status, 'message': status,
        }), encoding='utf-8')
    return directory


@pytest.mark.parametrize('status', ['completed', 'failed', 'interrupted'])
def test_delete_permanently_removes_terminal_auto_runs(client, status):
    http, _, _, tmp_path = client
    run_id = ({'completed': 'a', 'failed': 'b', 'interrupted': 'c'}[status]) * 32
    directory = make_auto_run(tmp_path / 'analysis_runs', run_id, status)
    sibling = make_auto_run(tmp_path / 'analysis_runs', '9' * 32, 'completed')

    response = http.request('DELETE', f'/api/analysis/{run_id}/history')
    assert response.status_code == 200, response.text
    assert response.json() == {'status': 'deleted', 'runId': run_id}
    assert not directory.exists()
    assert run_id not in {row['runId'] for row in http.get('/api/analysis/history').json()['runs']}
    assert http.get(f'/api/analysis/{run_id}/result').status_code == 404
    assert sibling.is_dir() and (sibling / 'result.json').is_file()

    assert http.request('DELETE', f'/api/analysis/{run_id}/history').status_code == 404


def test_delete_also_removes_a_run_hidden_by_the_old_tombstone(client):
    http, _, _, tmp_path = client
    run_id = '8' * 32
    directory = make_auto_run(tmp_path / 'analysis_runs', run_id, 'completed')
    (directory / 'history_tombstone.json').write_text(json.dumps({'run_id': run_id}), encoding='utf-8')
    assert http.request('DELETE', f'/api/analysis/{run_id}/history').json() == {'status': 'deleted', 'runId': run_id}
    assert not directory.exists()


def test_soft_delete_supports_manual_unified_but_not_controlled_jobs(client):
    http, _, _, tmp_path = client
    manual_id, controlled_id = 'd' * 32, 'e' * 32
    manual = tmp_path / 'manual_runs' / manual_id
    controlled = tmp_path / 'manual_runs' / controlled_id
    manual.mkdir(parents=True); controlled.mkdir(parents=True)
    (manual / 'request.json').write_text(json.dumps({'datasetId': 'DS', 'entry': 'U', 'target': 'G'}), encoding='utf-8')
    (manual / 'result.json').write_text(json.dumps({'run_id': manual_id}), encoding='utf-8')
    (controlled / 'request.json').write_text(json.dumps({'datasetId': 'DS', 'taskId': 'controlled'}), encoding='utf-8')
    (controlled / 'result.json').write_text(json.dumps({'run_id': controlled_id}), encoding='utf-8')

    assert http.request('DELETE', f'/api/analysis/{manual_id}/history').status_code == 200
    assert not manual.exists()
    assert http.request('DELETE', f'/api/analysis/{controlled_id}/history').status_code == 404
    assert (controlled / 'result.json').is_file()


def test_soft_delete_rejects_running_missing_and_invalid_run_ids(client):
    http, _, _, tmp_path = client
    run_id = 'f' * 32
    make_auto_run(tmp_path / 'analysis_runs', run_id, 'running')
    api.AUTO_PROCS[run_id] = (RunningProcess(), 0.0)
    try:
        assert http.request('DELETE', f'/api/analysis/{run_id}/history').status_code == 409
    finally:
        api.AUTO_PROCS.clear()
    assert http.request('DELETE', '/api/analysis/' + '0' * 32 + '/history').status_code == 404
    for value in ('bad', '..', '%2e%2e', 'a' * 31, 'a' * 33):
        assert http.request('DELETE', f'/api/analysis/{value}/history').status_code in (404, 405)


@pytest.mark.parametrize('name', [
    'A3_REAL_V2_ACL_ABUSE', 'A3_REAL_V2_ACL_BASELINE', 'A3_REAL_V2_ACL_RESTORED',
    'A3_REAL_V2_KERBEROAST_BASELINE', 'A3_REAL_V2_KERBEROAST_ENABLED',
    'A3_REAL_V2_KERBEROAST_RESTORED',
])
def test_a3_delete_capability_matches_delete_policy(name, monkeypatch, tmp_path):
    role = 'kerberoast' if 'ENABLED' in name else 'acl_abuse' if 'ABUSE' in name else 'restored' if 'RESTORED' in name else 'baseline'
    config = {'dataset_id': name, 'stage': 'A3', 'snapshot_role': role, 'visibility': 'private',
              'action_model_version': 'a3-capabilities-v2', 'dataset_dir': str(tmp_path / 'json')}
    (tmp_path / 'json').mkdir()
    graph = nx.MultiDiGraph()
    monkeypatch.setattr(api, 'model', lambda _dataset_id: (config, tmp_path / f'{name}.yaml', {}, graph, {}))
    monkeypatch.setattr(api, 'upload_record', lambda _config: None)
    monkeypatch.setattr(api, 'collector_metadata', lambda _files: {'version': None, 'sources': []})
    monkeypatch.setattr(api, 'dataset_quality', lambda _manifest: {})
    api.clear_dataset_cache()
    summary = api.get_dataset_summary(name)
    capability = api.dataset_delete_capability(config)
    assert capability == {'canDelete': False, 'deleteBlockReason': 'Dataset hệ thống được bảo vệ'}
    assert {key: summary[key] for key in capability} == capability
    monkeypatch.setattr(api, 'get_dataset_config', lambda _dataset_id: (config, tmp_path / f'{name}.yaml'))
    with pytest.raises(api.HTTPException) as blocked:
        api.delete_dataset(name)
    assert blocked.value.status_code == 403


def test_upload_delete_capability_and_summary_field(monkeypatch, tmp_path):
    config = {'dataset_id': 'UP_X', 'stage': 'AD_SNAPSHOT', 'snapshot_role': 'standalone',
              'visibility': 'private', 'action_model_version': 'a3-capabilities-v2',
              'dataset_dir': str(tmp_path / 'json')}
    (tmp_path / 'json').mkdir()
    graph = nx.MultiDiGraph()
    monkeypatch.setattr(api, 'model', lambda _dataset_id: (config, tmp_path / 'UP_X.yaml', {}, graph, {}))
    monkeypatch.setattr(api, 'upload_record', lambda _config: None)
    monkeypatch.setattr(api, 'collector_metadata', lambda _files: {'version': None, 'sources': []})
    monkeypatch.setattr(api, 'dataset_quality', lambda _manifest: {})
    api.clear_dataset_cache()
    summary = api.get_dataset_summary('UP_X')
    assert summary['canDelete'] is True and summary['deleteBlockReason'] is None
    assert api.dataset_delete_capability(config)['canDelete'] is True


def test_service_source_contains_no_known_mojibake_tokens():
    source = Path(api.__file__).read_text(encoding='utf-8')
    for token in ('Bá»', 'khÃ', 'Ä‘', 'Æ'):
        assert token not in source, f'mojibake token remains: {token}'


def test_a_deep_run_records_its_depth_deadline_and_watchdog_and_passes_depth_to_the_worker(client):
    http, calls, _, tmp_path = client
    response = post_auto(http, {'datasetId': 'DS', 'analysisDepth': 'deep'})
    assert response.status_code == 202, response.text
    row = response.json()
    assert row['analysisDepth'] == 'deep' and row['timeoutSeconds'] == 14520.0
    manifest = json.loads((tmp_path / 'analysis_runs' / row['runId'] / 'manifest.json').read_text(encoding='utf-8'))
    assert manifest['analysis_depth'] == 'deep' and manifest['workflow_deadline_seconds'] == 14400.0
    assert manifest['commit_margin_seconds'] == 120.0 and manifest['watchdog_seconds'] == 14520.0
    assert calls[0][2]['analysisDepth'] == 'deep'


def test_an_unknown_analysis_depth_is_a_422_and_creates_no_run(client):
    http, calls, _, tmp_path = client
    assert post_auto(http, {'datasetId': 'DS', 'analysisDepth': 'turbo'}).status_code == 422
    assert calls == [] and not (tmp_path / 'analysis_runs').exists()


def test_cancel_endpoint_marks_a_running_run_and_refuses_a_finished_one(client):
    http, calls, _, tmp_path = client
    row = post_auto(http, {'datasetId': 'DS', 'analysisDepth': 'deep'}).json()
    run_dir = tmp_path / 'analysis_runs' / row['runId']
    cancelled = http.post(f"/api/analysis/{row['runId']}/cancel")
    assert cancelled.status_code == 202 and cancelled.json()['cancelRequested'] is True
    assert (run_dir / 'cancel.requested').is_file()
    assert http.post('/api/analysis/' + 'f' * 32 + '/cancel').status_code == 404
    (run_dir / 'result.json').write_text('{}', encoding='utf-8')
    api.AUTO_PROCS.clear()
    assert http.post(f"/api/analysis/{row['runId']}/cancel").status_code == 409