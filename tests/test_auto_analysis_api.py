"""One-action auto analysis workflow: POST /api/analysis/upload -> import -> auto task -> unified result.

The ZIP fixture is built in-memory with real SIDs so the locked entry/target semantics apply; nothing under
datasets/ is touched. Only the smoke-style tests drive a full worker run.
"""
import subprocess
import json
import time
import zipfile
from pathlib import Path

import pytest

from rladpath.api import service as api
from snapshot_test_support import payloads
from test_upload_workflow import live_client

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = 'S-1-5-21-77-88-99'
DOMAIN_ADMINS = f'{DOMAIN}-512'
LOW_USER = f'{DOMAIN}-1104'
MID_USER = f'{DOMAIN}-1105'


def auto_zip(path, *, salt='a'):
    """A SharpHound-shaped snapshot where a low-privilege user reaches Domain Admins through one ACL chain."""
    files = payloads()
    users = [
        {'ObjectIdentifier': LOW_USER, 'Properties': {'name': f'LOW.USER{salt}@LAB.LOCAL', 'enabled': True,
                                                      'highvalue': False, 'domainsid': DOMAIN}, 'Aces': []},
        {'ObjectIdentifier': MID_USER, 'Properties': {'name': f'MID.USER{salt}@LAB.LOCAL', 'enabled': True,
                                                      'highvalue': False, 'domainsid': DOMAIN},
         'Aces': [{'PrincipalSID': LOW_USER, 'PrincipalType': 'User', 'RightName': 'GenericAll', 'IsInherited': False}]},
    ]
    groups = [
        {'ObjectIdentifier': DOMAIN_ADMINS, 'Properties': {'name': 'DOMAIN ADMINS@LAB.LOCAL', 'highvalue': True,
                                                           'domainsid': DOMAIN}, 'Members': [],
         'Aces': [{'PrincipalSID': MID_USER, 'PrincipalType': 'User', 'RightName': 'GenericAll', 'IsInherited': False}]},
    ]
    for kind, data in (('users', users), ('groups', groups)):
        files[f'synthetic_{kind}.json'] = json.dumps(
            {'data': data, 'meta': {'type': kind, 'count': len(data), 'version': 6}}).encode()
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_STORED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return Path(path)


def stop_workers():
    """Stop and wait for every worker this module started, before its process tables are dropped. A Popen dropped unwaited raises
    ResourceWarning whenever it is collected, which then fails whichever test happens to be running."""
    for table in (api.V2_PROCS, api.V22_PROCS, api.UNIFIED_PROCS, api.AUTO_PROCS):
        for entry in list(table.values()):
            process = entry[0]
            if process.poll() is None:
                process.terminate()
            try:
                process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=30)
        table.clear()


@pytest.fixture(scope='module')
def client(tmp_path_factory):
    tmp = tmp_path_factory.mktemp('auto')
    patch = pytest.MonkeyPatch()
    for name, value in (('UPLOADS_DIR', tmp / 'uploads'), ('CONFIG_DATASETS_DIR', tmp / 'registry'),
                        ('TASKS_DIR', tmp / 'tasks'), ('JOBS_DIR', tmp / 'jobs'), ('V2_JOBS_DIR', tmp / 'v2jobs'),
                        ('V22_JOBS_DIR', tmp / 'v22jobs'), ('UNIFIED_JOBS_DIR', tmp / 'unifiedjobs'),
                        ('AUTO_RUNS_DIR', tmp / 'analysis_runs'), ('GRAPH_CACHE_DIR', tmp / 'graph-cache'),
                        ('V2_PROCS', {}), ('V22_PROCS', {}), ('UNIFIED_PROCS', {}), ('AUTO_PROCS', {})):
        patch.setattr(api, name, value)
    api.clear_dataset_cache()
    try:
        with live_client() as http:
            yield http
    finally:
        stop_workers()
        patch.undo()


@pytest.fixture(scope='module')
def zip_path(tmp_path_factory):
    return auto_zip(tmp_path_factory.mktemp('z') / 'auto.zip')


def post_zip(client, path):
    return client.post('/api/analysis/upload', content=path.read_bytes(),
                       headers={'Content-Type': 'application/zip', 'X-Upload-Filename': path.name})


def wait_auto(client, run_id, limit=180):
    deadline = time.monotonic() + limit
    last = None
    while time.monotonic() < deadline:
        last = client.get(f'/api/analysis/{run_id}').json()
        if last['status'] in ('completed', 'failed', 'interrupted'):
            return last
        time.sleep(.4)
    pytest.fail(f'auto analysis did not finish; last status {last}')


# ------------------------------------------------------------------------------------------------ one action


def test_one_zip_post_starts_the_whole_workflow_and_needs_no_task_parameters(client, zip_path):
    started = post_zip(client, zip_path)
    assert started.status_code == 202, started.text
    body = started.json()
    assert body['runId'] and body['contractVersion'] == 'RL_ADPATH_V2_2_UNIFIED'
    assert body['status'] in ('running', 'completed')
    assert body['sourceFilename'] == 'auto.zip'
    record = wait_auto(client, body['runId'])
    assert record['status'] == 'completed', record
    result = client.get(f"/api/analysis/{body['runId']}/result").json()
    assert result['contract_version'] == 'RL_ADPATH_V2_2_UNIFIED'
    assert result['analysis_level'] in ('adaptive_comparison', 'path_and_choke_point', 'unreachable', 'inconclusive')
    # the backend, not the caller, chose the task
    assert result['dataset']['entry'] and result['dataset']['target']
    assert result['dataset']['entry'] != result['dataset']['target']
    assert result['task_selection']['uses_q_table_or_outcomes'] is False


def test_the_upload_endpoint_refuses_caller_supplied_task_parameters(client, zip_path):
    refused = client.post('/api/analysis/upload?entry=X&target=Y', content=zip_path.read_bytes(),
                          headers={'Content-Type': 'application/zip', 'X-Upload-Filename': 'auto.zip'})
    assert refused.status_code == 422, refused.text


def test_a_non_zip_content_type_is_refused(client):
    refused = client.post('/api/analysis/upload', content=b'not a zip',
                          headers={'Content-Type': 'text/plain', 'X-Upload-Filename': 'x.zip'})
    assert refused.status_code == 415


# ------------------------------------------------------------------------------------------------ history


def test_the_run_appears_in_history_from_the_moment_the_workflow_starts(client, zip_path):
    started = post_zip(client, zip_path)
    run_id = started.json()['runId']
    history = client.get('/api/analysis/history').json()
    row = next((r for r in history['runs'] if r['runId'] == run_id), None)
    assert row is not None, 'a workflow run must be in history before it finishes'
    assert row['sourceFilename'] == 'auto.zip'
    assert row['phase'], 'history must carry the current stage'
    wait_auto(client, run_id)


def test_a_duplicate_zip_reuses_the_dataset_but_still_creates_a_new_run(client, zip_path):
    first = post_zip(client, zip_path)
    first_id = first.json()['runId']
    wait_auto(client, first_id)
    second = post_zip(client, zip_path)
    assert second.status_code == 202, second.text
    second_id = second.json()['runId']
    assert second_id != first_id
    record = wait_auto(client, second_id)
    assert record['datasetReused'] is True
    first_record = client.get(f'/api/analysis/{first_id}').json()
    assert record['datasetId'] == first_record['datasetId'], 'the duplicate must not register a second dataset'


def test_a_retry_creates_a_new_run_and_records_its_parent_without_overwriting(client, zip_path):
    first = post_zip(client, zip_path)
    first_id = first.json()['runId']
    wait_auto(client, first_id)
    retry = client.post(f'/api/analysis/{first_id}/retry')
    assert retry.status_code == 202, retry.text
    retry_id = retry.json()['runId']
    assert retry_id != first_id
    record = wait_auto(client, retry_id)
    assert record['parentRunId'] == first_id
    assert client.get(f'/api/analysis/{first_id}').json()['status'] == 'completed', 'parent run must be untouched'


def test_opening_a_finished_run_reads_artifacts_and_never_recomputes(client, zip_path):
    started = post_zip(client, zip_path)
    run_id = started.json()['runId']
    wait_auto(client, run_id)
    first = client.get(f'/api/analysis/{run_id}/result').json()
    directory = api.AUTO_RUNS_DIR / run_id
    before = (directory / 'result.json').stat().st_mtime_ns
    second = client.get(f'/api/analysis/{run_id}/result').json()
    assert first == second
    assert (directory / 'result.json').stat().st_mtime_ns == before, 'reopening a run rewrote its result'


def test_a_failed_run_stays_in_history_with_its_error(client, tmp_path_factory):
    broken = tmp_path_factory.mktemp('broken') / 'broken.zip'
    broken.write_bytes(b'PK\x03\x04 not really a zip')
    response = post_zip(client, broken)
    if response.status_code == 202:
        run_id = response.json()['runId']
        record = wait_auto(client, run_id)
        assert record['status'] == 'failed'
        assert record['error']['code'] and record['error']['message']
        rows = client.get('/api/analysis/history').json()['runs']
        assert any(r['runId'] == run_id and r['status'] == 'failed' for r in rows)
    else:
        # refused before a run directory could exist: that is fail-closed, and must be an explicit 4xx
        assert 400 <= response.status_code < 500, response.text


# ------------------------------------------------------------------------------------------------ artifacts


def test_the_run_directory_holds_the_declared_artifacts(client, zip_path):
    started = post_zip(client, zip_path)
    run_id = started.json()['runId']
    wait_auto(client, run_id)
    directory = api.AUTO_RUNS_DIR / run_id
    for name in ('manifest.json', 'source_receipt.json', 'task_selection.json', 'result.json', 'evidence.json'):
        assert (directory / name).is_file(), f'missing {name}'
    manifest = json.loads((directory / 'manifest.json').read_text(encoding='utf-8'))
    assert manifest['run_id'] == run_id
    assert manifest['contract_version'] == 'RL_ADPATH_V2_2_UNIFIED'
    receipt = json.loads((directory / 'source_receipt.json').read_text(encoding='utf-8'))
    assert len(receipt['source_zip_sha256']) == 64
    # the run references canonical data instead of copying it
    assert not list(directory.glob('*.zip'))
    assert not (directory / 'snapshot').exists()


def test_the_result_keeps_the_unified_contract_and_adds_only_optional_sections(client, zip_path):
    started = post_zip(client, zip_path)
    run_id = started.json()['runId']
    wait_auto(client, run_id)
    result = client.get(f'/api/analysis/{run_id}/result').json()
    for required in ('contract_version', 'run_id', 'analysis_level', 'ground_truth_status', 'comparison_status',
                     'dataset', 'integrity', 'graph_summary', 'routes', 'adaptive_gate', 'methods', 'choke_points',
                     'limitations', 'artifact_manifest'):
        assert required in result, f'unified contract lost {required}'
    assert result['limitations'], 'limitations must stay in the artifact'
    assert result['integrity']['risk_frozen'] is True and result['integrity']['q_frozen'] is True
    assert 'workflow' in result and 'task_selection' in result
    assert result['graph_provenance']['bridge_roundtrip_verified'] is True
    assert result['graph_provenance']['neo4j_execution'] in (
        'bundle_ready_not_connected', 'snapshot_merged_and_read_verified')
    assert result['risk_matrix'], 'the auto result must expose the frozen technique risk assumptions'
    assert result['remediation_analysis']['metric'] == 'successful_minimal_paths_within_selected_task'
    # This fixture is a single ACL chain: the adaptive gate cannot pass, so by policy nothing is trained and no
    # method comparison exists. The evidence that needs no training is still here (asserted above).
    assert result['analysis_level'] == 'path_and_choke_point'
    assert result['comparison_status'] == 'not_eligible'
    assert result['methods'] == {}
    assert 'win_tie_loss' not in result
    assert result['training_summary']['trained'] is False
    assert result['training_summary']['not_trained_reason'] == 'adaptive_gate_not_passed'


def test_route_steps_expose_optional_node_ids_for_the_graph_view(client, zip_path):
    started = post_zip(client, zip_path)
    run_id = started.json()['runId']
    wait_auto(client, run_id)
    result = client.get(f'/api/analysis/{run_id}/result').json()
    for route in result['routes']:
        for step in route['steps']:
            assert step['source_name'] and step['target_name']
            assert step.get('source_id') and step.get('target_id'), 'graph mapping needs stable ids'


# ------------------------------------------------------------------------------------------------ compatibility


def test_the_manual_unified_endpoint_still_works(client, zip_path):
    started = post_zip(client, zip_path)
    run_id = started.json()['runId']
    record = wait_auto(client, run_id)
    dataset_id = record['datasetId']
    manual = client.post('/api/analysis', json={'datasetId': dataset_id, 'entry': LOW_USER,
                                                'target': DOMAIN_ADMINS, 'goalMode': 'OBJECT_CONTROL', 'horizon': 6})
    assert manual.status_code == 202, manual.text
    manual_id = manual.json()['runId']
    manual_record = wait_auto(client, manual_id)
    assert manual_record['status'] == 'completed', manual_record
    result = client.get(f'/api/analysis/{manual_id}/result').json()
    assert result['dataset']['entry'] == LOW_USER
    # a manual run has no auto-selection section, and that must not break anything
    assert result.get('task_selection') is None or result['task_selection'].get('mode') == 'manual'


def test_the_legacy_endpoints_remain_registered_and_deprecated():
    paths = {'/api/v2/analyze', '/api/v2/analyze/{job_id}', '/api/v2-2/analyze', '/api/v2-2/analyze/{job_id}'}
    found = {route.path: route for route in api.app.routes if getattr(route, 'path', None) in paths}
    assert set(found) == paths, f'legacy endpoints disappeared: {paths - set(found)}'
    for path, route in found.items():
        assert route.deprecated is True, f'{path} must stay marked deprecated'


def test_a_tampered_frozen_configuration_fails_closed(client, zip_path, monkeypatch):
    from rladpath.experiment_v2 import auto_analysis
    from rladpath.experiment_v2.online import AnalysisError

    def tampered():
        raise AnalysisError('frozen_config_violated', 'V2.2 risk freeze violated: risk_table', 409)
    monkeypatch.setattr(auto_analysis.unified_v22, 'verify_frozen', tampered)
    with pytest.raises(AnalysisError) as error:
        auto_analysis.run_workflow({'datasetId': 'x', 'configPath': 'x', 'root': str(ROOT)},
                                   api.AUTO_RUNS_DIR / 'never')
    assert error.value.code == 'frozen_config_violated'
