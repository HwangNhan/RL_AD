"""GD5: taskSelectionMode on the API, candidate listing, validation endpoint, and the worker's explicit-task path."""
import json
import re
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from rladpath.api import service as api
from rladpath.experiment_v2 import auto_analysis, retry_checkpoint as ck
from test_task_scope import DA, DOMAIN, ENTRY, HOP, WIN, lab_graph, write_scenario
from test_upload_workflow import live_client


class RunningProcess:
    pid = None

    def poll(self):
        return None


@pytest.fixture
def client(tmp_path, monkeypatch):
    registry = tmp_path / 'registry'
    registry.mkdir()
    config_path = registry / 'DS.yaml'
    config_path.write_text('dataset_id: DS\nstage: AD_SNAPSHOT\nsnapshot_role: standalone\nvisibility: private\n'
                           'action_model_version: a3-capabilities-v2\n', encoding='utf-8')
    scenarios = tmp_path / 'scenarios'
    scenarios.mkdir()
    graph, actions = lab_graph()
    monkeypatch.setattr(api, 'CONFIG_DATASETS_DIR', registry)
    monkeypatch.setattr(api, 'SCENARIOS_DIR', scenarios)
    monkeypatch.setattr(api, 'AUTO_RUNS_DIR', tmp_path / 'analysis_runs')
    monkeypatch.setattr(api, 'UNIFIED_JOBS_DIR', tmp_path / 'manual_runs')
    for name in ('AUTO_PROCS', 'UNIFIED_PROCS', 'V2_PROCS', 'V22_PROCS'):
        monkeypatch.setattr(api, name, {})
    monkeypatch.setattr(api, 'model', lambda dataset_id: (
        {'dataset_id': dataset_id, 'stage': 'AD_SNAPSHOT', 'snapshot_role': 'standalone', 'visibility': 'private',
         'action_model_version': 'a3-capabilities-v2'}, config_path, {}, graph, actions))
    calls = []

    def fake_popen(command, **kwargs):
        directory = Path(command[-1])
        calls.append((directory, json.loads((directory / 'request.json').read_text(encoding='utf-8'))))
        return RunningProcess()
    monkeypatch.setattr(api.subprocess, 'Popen', fake_popen)
    api.clear_dataset_cache()
    with live_client() as http:
        yield http, calls, tmp_path, scenarios


def post(http, body):
    return http.post('/api/analysis/auto', json=body)


USER = {'taskSelectionMode': 'user_selected_validated', 'entry': ENTRY, 'target': DA, 'goalMode': 'OBJECT_CONTROL',
        'horizon': 8}


# ------------------------------------------------------------------------------------- request contract


def test_without_a_mode_the_request_is_auto_and_the_manifest_and_payload_are_unchanged(client):
    http, calls, tmp_path, _ = client
    row = post(http, {'datasetId': 'DS'}).json()
    manifest = json.loads((tmp_path / 'analysis_runs' / row['runId'] / 'manifest.json').read_text(encoding='utf-8'))
    assert not [k for k in manifest if 'task' in k or 'scenario' in k or 'target_scope' in k]
    # the old contract keys are all still there; GD8 only adds the strategy record (no task/scenario key appears)
    old = {'run_id', 'contract_version', 'workflow_version', 'mode', 'source_filename', 'source_zip_sha256',
           'dataset_id', 'dataset_reused', 'parent_run_id', 'stage', 'workflow', 'started_at'}
    assert set(manifest) - old == {'selection_strategy', 'selector_version', 'candidate_universe_version', 'no_absolute_deadline',
                                   'commit_margin_seconds', 'startup_grace_seconds', 'search_engine_version', 'checkpoint_schema',
                                   'continuous_search', 'slice_limits', 'full_candidate_analysis', 'analysis_stages'} and old <= set(manifest)
    assert manifest['selection_strategy'] == 'auto_exhaustive' and manifest['no_absolute_deadline'] is True
    assert set(calls[0][1]) == {'datasetId', 'configPath', 'root', 'sourceFilename', 'sourceZipSha256', 'datasetReused',
                                'parentRunId', 'workflow', 'selectionStrategy'}
    assert row['taskSelectionMode'] == 'auto'


@pytest.mark.parametrize('body,ok', [
    ({}, True), ({'taskSelectionMode': 'auto'}, True),
    ({'taskSelectionMode': 'auto', 'entry': 'x'}, False), ({'taskSelectionMode': 'auto', 'scenarioId': 's'}, False),
    ({'taskSelectionMode': 'auto', 'horizon': 8}, False), ({'entry': 'x'}, False),
    ({'taskSelectionMode': 'registered_scenario', 'scenarioId': 's'}, True),
    ({'taskSelectionMode': 'registered_scenario'}, False),
    ({'taskSelectionMode': 'registered_scenario', 'scenarioId': 's', 'entry': 'x'}, False),
    ({'taskSelectionMode': 'registered_scenario', 'scenarioId': 's', 'target': 'x'}, False),
    ({'taskSelectionMode': 'registered_scenario', 'scenarioId': 's', 'goalMode': 'OBJECT_CONTROL'}, False),
    ({'taskSelectionMode': 'registered_scenario', 'scenarioId': 's', 'horizon': 8}, False),
    (USER, True),
    ({**USER, 'scenarioId': 's'}, False),
    ({k: v for k, v in USER.items() if k != 'entry'}, False), ({k: v for k, v in USER.items() if k != 'target'}, False),
    ({k: v for k, v in USER.items() if k != 'goalMode'}, False), ({k: v for k, v in USER.items() if k != 'horizon'}, False),
    ({'taskSelectionMode': 'manual'}, False), ({'taskSelectionMode': ''}, False), ({'taskSelectionMode': None}, False),
    ({'taskSelectionMode': 'AUTO'}, False),
    ({'taskSelectionMode': 'auto', 'analysisDepth': 'deep'}, True),
    ({**USER, 'analysisDepth': 'deep'}, True),
    ({**USER, 'seed': 1}, False),
])
def test_every_mode_and_field_combination_is_either_accepted_or_a_422(body, ok):
    try:
        api.AutoDatasetAnalysisRequest(datasetId='DS', **body)
        accepted = True
    except ValidationError:
        accepted = False
    assert accepted is ok


def test_a_bad_combination_is_a_422_before_any_run_exists(client):
    http, calls, tmp_path, _ = client
    assert post(http, {'datasetId': 'DS', 'taskSelectionMode': 'auto', 'entry': ENTRY}).status_code == 422
    assert post(http, {'datasetId': 'DS', 'taskSelectionMode': 'registered_scenario'}).status_code == 422
    assert calls == [] and not (tmp_path / 'analysis_runs').exists()


# ------------------------------------------------------------------------------------- explicit runs


def test_a_valid_user_task_creates_a_run_with_its_provenance_persisted(client):
    http, calls, tmp_path, _ = client
    response = post(http, {'datasetId': 'DS', **USER})
    assert response.status_code == 202, response.text
    row = response.json()
    assert row['taskSelectionMode'] == 'user_selected_validated' and row['entry'] == ENTRY and row['target'] == DA
    run_dir = tmp_path / 'analysis_runs' / row['runId']
    manifest = json.loads((run_dir / 'manifest.json').read_text(encoding='utf-8'))
    assert manifest['task_selection_mode'] == 'user_selected_validated'
    assert manifest['task'] == {'entry': ENTRY, 'target': DA, 'goal_mode': 'OBJECT_CONTROL', 'horizon': 8}
    assert manifest['target_scope'] == 'user_selected_validated' and manifest['entry_assurance'] == 'no_known_privileged_signal'
    assert manifest['target_provenance']['underlying_scope'] == 'tier0_sid'
    assert manifest['validation']['claims']['path_proven'] is None and manifest['validation']['claims']['inputs_valid'] is True
    assert manifest['prescreen']['status'] == 'prescreen_path_found'
    request = calls[0][1]
    assert request['taskSelectionMode'] == 'user_selected_validated'
    assert request['task'] == {'entry': ENTRY, 'target': DA, 'goalMode': 'OBJECT_CONTROL', 'horizon': 8}
    assert request['taskValidation']['valid'] is True


def test_the_lab_pair_without_highvalue_can_be_created_when_the_ids_exist(client):
    http, calls, _, _ = client
    assert post(http, {'datasetId': 'DS', **USER, 'entry': ENTRY, 'target': WIN}).status_code == 202


@pytest.mark.parametrize('kw,code', [
    ({'entry': 'RL1.ENTRY'}, 'entry_not_found'), ({'target': 'NOPE'}, 'target_not_found'),
    ({'target': ENTRY}, 'entry_equals_target'), ({'horizon': 99}, 'horizon_out_of_range'),
    ({'goalMode': 'TICKET_OBTAINED'}, 'pipeline_goal_mode_unsupported'), ({'goalMode': 'NOPE'}, 'goal_mode_unsupported'),
])
def test_an_invalid_explicit_task_is_a_422_with_the_reason_and_creates_no_run(client, kw, code):
    http, calls, tmp_path, _ = client
    response = post(http, {'datasetId': 'DS', **USER, **kw})
    assert response.status_code == 422
    assert code in response.json()['detail']['rejections']
    assert calls == [] and not (tmp_path / 'analysis_runs').exists()


def test_a_registered_scenario_of_this_dataset_creates_a_run_with_its_version(client):
    http, calls, tmp_path, scenarios = client
    write_scenario(scenarios, 'mine', 'DS')
    response = post(http, {'datasetId': 'DS', 'taskSelectionMode': 'registered_scenario', 'scenarioId': 'mine'})
    assert response.status_code == 202, response.text
    manifest = json.loads((tmp_path / 'analysis_runs' / response.json()['runId'] / 'manifest.json').read_text(encoding='utf-8'))
    assert manifest['scenario']['id'] == 'mine' and len(manifest['scenario']['version']) == 16
    assert manifest['target_scope'] == 'registered_scenario'
    assert calls[0][1]['scenarioId'] == 'mine'


def test_a_scenario_of_another_dataset_or_a_missing_one_is_a_422(client):
    http, calls, _, scenarios = client
    write_scenario(scenarios, 'theirs', 'OTHER')
    for name in ('theirs', 'nothing'):
        response = post(http, {'datasetId': 'DS', 'taskSelectionMode': 'registered_scenario', 'scenarioId': name})
        assert response.status_code == 422 and 'scenario_not_found' in response.json()['detail']['rejections']
    assert calls == []


def test_deep_and_standard_are_independent_of_the_task_mode(client):
    http, calls, tmp_path, _ = client
    row = post(http, {'datasetId': 'DS', **USER, 'analysisDepth': 'deep'}).json()
    assert row['analysisDepth'] == 'deep' and row['taskSelectionMode'] == 'user_selected_validated'
    assert calls[0][1]['analysisDepth'] == 'deep'


def test_the_old_manual_endpoints_are_still_registered():
    routes = {(method, route.path) for route in api.app.routes for method in getattr(route, 'methods', ())}
    assert ('POST', '/api/analysis') in routes and ('POST', '/api/analysis/auto') in routes
    assert ('POST', '/api/analysis/upload') in routes

# ------------------------------------------------------------------------------------- candidate + validation endpoints


def test_targets_are_listed_with_scope_and_provenance_and_a_summary(client):
    http, _, _, _ = client
    body = http.get('/api/datasets/DS/task-candidates?kind=targets').json()
    assert {i['id']: i['target_scope'] for i in body['items']} == {DA: 'tier0_sid', DOMAIN: 'domain_object'}
    assert body['summary']['source_highvalue_count'] == 0
    assert all(i['provenance']['object_identifier'] == i['id'] for i in body['items'])
    selectable = http.get('/api/datasets/DS/task-candidates?kind=targets&selectable=true').json()
    assert WIN in {i['id'] for i in selectable['items']}


def test_entries_are_listed_with_assurance_and_rejection_reasons(client):
    http, _, _, _ = client
    body = http.get('/api/datasets/DS/task-candidates?kind=entries').json()
    by_id = {i['id']: i for i in body['items']}
    assert by_id[ENTRY]['assurance'] == 'no_known_privileged_signal' and by_id[ENTRY]['eligible']
    assert by_id[WIN]['rejections'] == ['no_outgoing_action']


def test_candidate_listing_is_paged_searchable_and_deterministic(client):
    http, _, _, _ = client
    a = http.get('/api/datasets/DS/task-candidates?kind=entries&limit=1').json()
    b = http.get('/api/datasets/DS/task-candidates?kind=entries&limit=1').json()
    assert a == b and len(a['items']) == 1 and a['total'] >= 3
    assert http.get('/api/datasets/DS/task-candidates?kind=entries&limit=1&offset=1').json()['items'] != a['items']
    found = http.get('/api/datasets/DS/task-candidates?kind=entries&q=rl1').json()
    assert [i['id'] for i in found['items']] == [ENTRY]
    assert http.get('/api/datasets/DS/task-candidates?kind=entries&limit=100000').json()['limit'] == 200


def test_scenarios_are_listed_separately_and_only_registered_ones(client):
    http, _, _, scenarios = client
    assert http.get('/api/datasets/DS/task-candidates?kind=scenarios').json()['items'] == []
    write_scenario(scenarios, 'mine', 'DS')
    write_scenario(scenarios, 'theirs', 'OTHER')
    items = http.get('/api/datasets/DS/task-candidates?kind=scenarios').json()['items']
    assert [i['id'] for i in items] == ['mine']


def test_an_unknown_kind_or_dataset_is_refused(client):
    http, _, _, _ = client
    assert http.get('/api/datasets/DS/task-candidates?kind=bogus').status_code == 422
    assert http.get('/api/datasets/MISSING/task-candidates?kind=targets').status_code == 404


def test_listing_candidates_runs_no_exact_analysis_and_creates_no_run(client, monkeypatch, ):
    http, calls, tmp_path, _ = client
    from rladpath.evaluation import choke_point_ground_truth as gt
    monkeypatch.setattr(gt, 'enumerate_minimal_paths', lambda *a, **k: pytest.fail('listing must not enumerate'))
    for kind in ('entries', 'targets', 'scenarios'):
        assert http.get(f'/api/datasets/DS/task-candidates?kind={kind}').status_code == 200
    assert calls == [] and not (tmp_path / 'analysis_runs').exists()


def test_the_validation_endpoint_returns_the_record_without_creating_a_run(client):
    http, calls, tmp_path, _ = client
    ok = http.post('/api/datasets/DS/task-validation', json=USER).json()
    assert ok['valid'] is True and ok['prescreen']['status'] == 'prescreen_path_found'
    assert ok['claims'] == {'inputs_valid': True, 'path_proven': None, 'choke_point_verified': None,
                            'adaptive_opportunity': None, 'path_status': 'prescreen_signal',
                            'choke_point_status': 'not_evaluated', 'adaptive_status': 'not_evaluated'}
    bad = http.post('/api/datasets/DS/task-validation', json={**USER, 'target': 'NOPE'})
    assert bad.status_code == 200 and bad.json()['valid'] is False
    assert http.post('/api/datasets/DS/task-validation', json={'taskSelectionMode': 'auto'}).status_code == 422
    assert calls == [] and not (tmp_path / 'analysis_runs').exists()


# ------------------------------------------------------------------------------------- worker side


def test_the_run_identity_includes_the_task_mode_scenario_and_endpoints():
    graph, actions = lab_graph()
    plan = auto_analysis.workflow_plan({'analysisDepth': 'deep'})
    base = {'datasetId': 'UP_1', 'sourceZipSha256': 'ab' * 32, 'configPath': __file__}
    auto = auto_analysis.run_identity(base, graph, actions, plan)
    assert set(auto) == set(ck.IDENTITY_FIELDS)
    assert auto['task_selection_mode'] is None and auto['task'] is None and auto['scenario'] is None   # old checkpoints still match
    explicit = {**base, 'taskSelectionMode': 'user_selected_validated',
                'task': {'entry': ENTRY, 'target': DA, 'goalMode': 'OBJECT_CONTROL', 'horizon': 8}}
    ident = auto_analysis.run_identity(explicit, graph, actions, plan)
    assert ident['task_selection_mode'] == 'user_selected_validated'
    assert ident['task'] == {'entry': ENTRY, 'target': DA, 'goal_mode': 'OBJECT_CONTROL', 'horizon': 8}
    for change in ({'entry': HOP}, {'target': WIN}, {'goalMode': 'PRIVILEGE_REACHED'}, {'horizon': 9}):
        other = auto_analysis.run_identity({**explicit, 'task': {**explicit['task'], **change}}, graph, actions, plan)
        assert other != ident
    scenario = auto_analysis.run_identity({**explicit, 'taskSelectionMode': 'registered_scenario'}, graph, actions, plan,
                                          scenario={'id': 's', 'version': 'v' * 16})
    assert scenario['scenario'] == {'id': 's', 'version': 'v' * 16} and scenario != ident


def test_a_checkpoint_made_for_other_endpoints_is_a_mismatch_not_a_resume(tmp_path):
    graph, actions = lab_graph()
    plan = auto_analysis.workflow_plan({'analysisDepth': 'deep'})
    base = {'datasetId': 'UP_1', 'configPath': __file__, 'taskSelectionMode': 'user_selected_validated'}
    one = auto_analysis.run_identity({**base, 'task': {'entry': ENTRY, 'target': DA, 'goalMode': 'OBJECT_CONTROL', 'horizon': 8}},
                                     graph, actions, plan)
    two = auto_analysis.run_identity({**base, 'task': {'entry': ENTRY, 'target': WIN, 'goalMode': 'OBJECT_CONTROL', 'horizon': 8}},
                                     graph, actions, plan)
    assert [m['field'] for m in ck.mismatches(one, two)] == ['task']
    auto = auto_analysis.run_identity({'datasetId': 'UP_1', 'configPath': __file__}, graph, actions, plan)
    assert [m['field'] for m in ck.mismatches(auto, one)] == ['task_selection_mode', 'task']


def test_an_explicit_task_never_runs_the_selector_and_keeps_its_endpoints(tmp_path, monkeypatch):
    from rladpath.experiment_v2 import auto_task_selection as selection, task_scope
    graph, actions = lab_graph()
    monkeypatch.setattr(selection, 'select_task', lambda *a, **k: pytest.fail('the selector must not run'))
    request = {'datasetId': 'D', 'taskSelectionMode': 'user_selected_validated',
               'task': {'entry': ENTRY, 'target': WIN, 'goalMode': 'OBJECT_CONTROL', 'horizon': 8}}
    task, receipt, validation = auto_analysis.explicit_task(request, graph, actions, scenarios_dir=tmp_path)
    assert (task['entry'], task['target'], task['goal_mode'], task['horizon']) == (ENTRY, WIN, 'OBJECT_CONTROL', 8)
    assert receipt['selector_bypassed'] is True and receipt['selector_bypass_reason'] == 'explicit_task:user_selected_validated'
    assert receipt['selector_version'] == task_scope.EXPLICIT_SELECTOR_VERSION and receipt['outcome'] == 'selected'
    assert receipt['target_scope'] == 'user_selected_validated' and receipt['entry_assurance'] == 'no_known_privileged_signal'
    assert receipt['validation']['claims']['path_proven'] is None
    json.dumps(receipt)


def test_a_task_that_no_longer_validates_in_the_worker_fails_closed_with_its_reasons(tmp_path):
    graph, actions = lab_graph()
    request = {'datasetId': 'D', 'taskSelectionMode': 'user_selected_validated',
               'task': {'entry': ENTRY, 'target': 'GONE', 'goalMode': 'OBJECT_CONTROL', 'horizon': 8}}
    with pytest.raises(auto_analysis.AnalysisError) as raised:
        auto_analysis.explicit_task(request, graph, actions, scenarios_dir=tmp_path)
    assert raised.value.code == 'task_invalid' and 'target_not_found' in raised.value.message


def test_the_receipt_of_an_explicit_task_is_a_valid_task_selection_section():
    import jsonschema
    schema = json.loads(Path(api.ROOT / 'schemas/v22_unified_result.schema.json').read_text(encoding='utf-8'))
    graph, actions = lab_graph()
    from rladpath.experiment_v2 import task_scope
    validation = task_scope.validate_task(graph, actions, 'D', {'entry': ENTRY, 'target': DA, 'goal_mode': 'OBJECT_CONTROL',
                                                                'horizon': 8}, mode='user_selected_validated')
    receipt = task_scope.explicit_task_receipt(validation, graph, mode='user_selected_validated', dataset_id='D')
    jsonschema.validate(receipt, {**schema['properties']['task_selection'], '$defs': schema.get('$defs', {})})


def test_an_old_run_without_any_task_fields_still_reads_as_auto(tmp_path, monkeypatch):
    monkeypatch.setattr(api, 'AUTO_RUNS_DIR', tmp_path)
    run = tmp_path / ('a' * 32)
    run.mkdir()
    api._write_manifest(run, {'run_id': run.name, 'dataset_id': 'UP_1', 'started_at': '2026-01-01T00:00:00+00:00'})
    (run / 'result.json').write_text(json.dumps({'analysis_level': 'path_and_choke_point', 'task_status': 'selected',
                                                 'dataset': {'entry': 'E', 'target': 'T'}}), encoding='utf-8')
    row = api._auto_row(run)
    assert row['taskSelectionMode'] == 'auto' and row['status'] == 'completed' and row['entry'] == 'E'

def test_the_scope_filter_and_the_new_scope_are_served_by_the_api(client):
    http, _, _, _ = client
    assert http.get('/api/datasets/DS/task-candidates?kind=targets&scope=high_privilege_sid').json()['items'] == []
    assert [i['id'] for i in http.get('/api/datasets/DS/task-candidates?kind=targets&scope=tier0_sid').json()['items']] == [DA]
    assert http.get('/api/datasets/DS/task-candidates?kind=targets&scope=nonsense').status_code == 422
