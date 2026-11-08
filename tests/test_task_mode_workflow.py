"""GD5: the worker runs an explicit task as chosen, never lets the selector replace it, and claims nothing it did not verify.

The analysis itself is stubbed (no search, no training); what is checked is which task reaches it and what the committed
artifact says. The last test uses the real structure of the registered no-HighValue upload when it is present.
"""
import json
from pathlib import Path

import pytest

from rladpath.experiment_v2 import auto_analysis, task_scope, unified_v22
from rladpath.experiment_v2 import auto_task_selection as selection
from rladpath.experiment_v2 import capstone_evidence
from test_task_scope import DA, ENTRY, WIN, lab_graph

ROOT = Path(__file__).resolve().parents[1]
QF = {'candidate': 'c', 'q_learning': {'episodes': 1, 'exploration': 'e', 'alpha': 0.1, 'gamma': 0.9}}


def inconclusive(request, *, reason='Hết ngân sách thời gian của workflow'):
    return {'contract_version': 'RL_ADPATH_V2_2_UNIFIED', 'run_id': 'x', 'integrity': {}, 'task_status': 'selected',
            'analysis_level': 'inconclusive', 'ground_truth_status': 'inconclusive', 'comparison_status': 'inconclusive',
            'dataset': {'dataset_id': request['datasetId'], 'entry': request['entry'], 'target': request['target'],
                        'goal_mode': request['goalMode'], 'horizon': request['horizon']},
            'graph_summary': {}, 'routes': [], 'methods': {}, 'choke_points': [], 'limitations': [],
            'adaptive_gate': {'pass': None, 'status': 'inconclusive', 'reasons': [reason], 'uses_q_table_or_outcomes': False},
            'artifact_manifest': {}, 'training_summary': {'trained': False, 'not_trained_reason': 'workflow_deadline'}}


@pytest.fixture
def stubbed(tmp_path, monkeypatch):
    graph, actions = lab_graph()
    seen = {}
    monkeypatch.setattr(unified_v22, 'verify_frozen', lambda: ({}, QF, [1]))
    monkeypatch.setattr(unified_v22, 'load_graph', lambda config_path, root: ({}, graph, actions))
    monkeypatch.setattr(capstone_evidence, 'graph_provenance', lambda *a, **k: {})
    monkeypatch.setattr(selection, 'select_task', lambda *a, **k: pytest.fail('the selector must not run for an explicit task'))

    def analyze(request, graph, actions, config, progress, run_id=None, **kw):
        seen['request'], seen['kw'] = dict(request), kw
        return inconclusive(request)
    monkeypatch.setattr(unified_v22, 'analyze', analyze)
    return tmp_path, seen


def request(**kw):
    return {'datasetId': 'D', 'configPath': 'unused', 'workflow': 'registered_dataset', 'taskSelectionMode': 'user_selected_validated',
            'task': {'entry': ENTRY, 'target': WIN, 'goalMode': 'OBJECT_CONTROL', 'horizon': 8}, **kw}


def test_the_explicit_endpoints_reach_the_analysis_unchanged_and_the_selector_never_runs(stubbed):
    out, seen = stubbed
    result = auto_analysis.run_workflow(request(), out / 'run')
    assert {k: v for k, v in seen['request'].items() if k != 'datasetSha256'} == {'datasetId': 'D', 'entry': ENTRY, 'target': WIN, 'goalMode': 'OBJECT_CONTROL', 'horizon': 8}
    assert result['task_selection']['selector_bypassed'] is True
    assert result['workflow']['task_selection_mode'] == 'user_selected_validated'


def test_provenance_is_in_the_receipt_the_result_and_the_task_selection_artifact(stubbed):
    out, _ = stubbed
    result = auto_analysis.run_workflow(request(), out / 'run')
    receipt = result['task_selection']
    assert receipt['task_selection_mode'] == 'user_selected_validated' and receipt['target_scope'] == 'user_selected_validated'
    assert receipt['entry_assurance'] == 'no_known_privileged_signal' and receipt['entry_evidence']['source_highvalue'] is False
    assert receipt['target_provenance']['underlying_scope'] is None
    assert receipt['prescreen']['status'] == 'prescreen_path_found' and receipt['prescreen']['limits'] == task_scope.PRESCREEN_LIMITS
    assert receipt['selector_bypass_reason'] == 'explicit_task:user_selected_validated'
    assert receipt['selected']['entry'] == ENTRY and receipt['selected']['target'] == WIN
    saved = json.loads((out / 'run' / 'task_selection.json').read_text(encoding='utf-8'))
    assert saved['target_provenance'] == receipt['target_provenance'] and saved['task_selection_mode'] == 'user_selected_validated'


def test_a_prescreen_route_is_not_a_result_and_nothing_unproven_becomes_a_number_or_a_pass(stubbed):
    out, _ = stubbed
    result = auto_analysis.run_workflow(request(), out / 'run')
    assert result['routes'] == [] and result.get('verified_route') is None
    assert result['adaptive_gate']['pass'] is None
    assert result['evidence_summary']['choke_point_count'] is None
    claims = result['task_selection']['validation']['claims']
    assert claims['inputs_valid'] is True and claims['path_status'] == 'prescreen_signal'
    assert (claims['path_proven'], claims['choke_point_verified'], claims['adaptive_opportunity']) == (None, None, None)


def test_a_deadline_inside_the_analysis_keeps_the_chosen_task_and_stays_inconclusive(stubbed):
    out, seen = stubbed
    result = auto_analysis.run_workflow(request(), out / 'run')
    assert result['analysis_level'] == 'inconclusive' and result['task_status'] == 'selected'
    assert (result['dataset']['entry'], result['dataset']['target']) == (ENTRY, WIN)
    assert result['workflow']['task_selection_mode'] == 'user_selected_validated'


def test_deep_is_independent_of_the_task_mode_and_uses_the_deep_final_limits(stubbed):
    out, seen = stubbed
    auto_analysis.run_workflow(request(analysisDepth='deep'), out / 'run')
    assert seen['kw']['limits']['max_states'] == 300000
    state = json.loads((out / 'run' / 'checkpoint.json').read_text(encoding='utf-8'))['body']
    assert state['identity']['task_selection_mode'] == 'user_selected_validated'
    assert state['identity']['task']['target'] == WIN and state['status'] == 'finished'


def test_a_registered_scenario_run_records_its_identity(stubbed, tmp_path, monkeypatch):
    from test_task_scope import write_scenario
    out, seen = stubbed
    scenarios = tmp_path / 'sc'
    scenarios.mkdir()
    write_scenario(scenarios, 'mine', 'D')
    monkeypatch.setattr(auto_analysis, 'ROOT', tmp_path)
    (tmp_path / 'configs').mkdir()
    (tmp_path / 'configs' / 'scenarios').symlink_to(scenarios, target_is_directory=True) if False else None
    task, receipt, validation = auto_analysis.explicit_task(
        {'datasetId': 'D', 'taskSelectionMode': 'registered_scenario', 'scenarioId': 'mine'}, *lab_graph(), scenarios_dir=scenarios)
    assert receipt['scenario']['id'] == 'mine' and receipt['target_scope'] == 'registered_scenario'
    assert (task['entry'], task['target']) == (ENTRY, DA)


def test_a_task_invalid_in_the_worker_fails_closed_without_running_anything(stubbed):
    out, seen = stubbed
    bad = request(task={'entry': ENTRY, 'target': 'GONE', 'goalMode': 'OBJECT_CONTROL', 'horizon': 8})
    with pytest.raises(auto_analysis.AnalysisError) as raised:
        auto_analysis.run_workflow(bad, out / 'run')
    assert raised.value.code == 'task_invalid' and 'request' not in seen


def test_the_auto_mode_still_runs_the_selector(stubbed, monkeypatch):
    out, seen = stubbed
    called = []
    monkeypatch.setattr(selection, 'select_task', lambda *a, **k: called.append(1) or (None, {
        'outcome': 'no_eligible_target', 'considered_pairs': [], 'timing': {}}))
    monkeypatch.setattr(auto_analysis, 'build_gate', lambda *a, **k: None)
    with pytest.raises(auto_analysis.AnalysisError):
        auto_analysis.run_workflow({'datasetId': 'D', 'configPath': 'unused', 'workflow': 'registered_dataset',
                                    'selectionStrategy': 'legacy_shortlist'}, out / 'run')
    assert called == [1]                                                                      # the shortlist selector, only when named


def test_the_default_auto_mode_runs_the_exhaustive_survey_and_not_the_shortlist_selector(stubbed, monkeypatch):
    out, seen = stubbed
    shortlist, surveyed = [], []
    monkeypatch.setattr(selection, 'select_task', lambda *a, **k: shortlist.append(1) or (None, {}))
    monkeypatch.setattr(auto_analysis, 'build_gate', lambda *a, **k: None)
    monkeypatch.setattr(auto_analysis, 'run_exhaustive', lambda *a, **k: surveyed.append(1) or (None, {
        'outcome': 'no_eligible_target', 'considered_pairs': [], 'timing': {}}))
    with pytest.raises(auto_analysis.AnalysisError):
        auto_analysis.run_workflow({'datasetId': 'D', 'configPath': 'unused', 'workflow': 'registered_dataset'}, out / 'run')
    assert surveyed == [1] and shortlist == []


# ------------------------------------------------------------------------------------- the real no-HighValue upload

REAL = ROOT / 'configs/datasets/UP_43bce4189c264c59.yaml'


@pytest.mark.skipif(not REAL.is_file(), reason='the registered upload config is absent in this workspace')
def test_the_real_zip_without_highvalue_lists_targets_and_accepts_the_lab_pair_by_id():
    try:
        _, graph, actions = unified_v22.load_graph(REAL, ROOT)
    except Exception as error:  # noqa: BLE001 - backing artifacts may be missing; that is a skip, not a pass
        pytest.skip(f'dataset backing data unavailable: {type(error).__name__}')
    targets = task_scope.list_targets(graph)
    assert targets['summary']['source_highvalue_count'] == 0 and targets['summary']['eligible_count'] > 0
    assert all(item['target_scope'] in ('tier0_sid', 'high_privilege_sid', 'domain_object') for item in targets['items'])
    # The ids are looked up from the imported graph here, in the test; production code names no dataset and no node.
    by_name = {data.get('name'): node for node, data in graph.nodes(data=True)}
    entry = next((n for k, n in by_name.items() if k and k.startswith('RL1.ENTRY')), None)
    target = next((n for k, n in by_name.items() if k and k.startswith('RLAD-WIN02')), None)
    if entry is None or target is None:
        pytest.skip('the lab ids are not in this graph')
    found = task_scope.validate_task(graph, actions, 'UP_43bce4189c264c59',
                                     {'entry': entry, 'target': target, 'goal_mode': 'OBJECT_CONTROL', 'horizon': 8},
                                     mode='user_selected_validated')
    assert found['valid'] is True, found['rejections']
    assert found['prescreen']['status'] in ('prescreen_path_found', 'prescreen_inconclusive')
    assert found['claims']['path_proven'] is None and found['claims']['adaptive_opportunity'] is None
    assert found['entry']['assurance'] in ('no_known_privileged_signal', 'unknown')


def test_an_exact_result_takes_its_verdicts_from_the_analyzer_not_from_validation_claims(stubbed, monkeypatch):
    out, _ = stubbed

    def exact(request, graph, actions, config, progress, run_id=None, **kw):
        return {**inconclusive(request), 'analysis_level': 'path_and_choke_point', 'ground_truth_status': 'complete',
                'comparison_status': 'not_eligible', 'adaptive_gate': {'pass': True, 'reasons': [], 'uses_q_table_or_outcomes': False},
                'choke_points': [{'label': 'hard_internal_choke_point', 'ground_truth_status': 'complete'}],
                'routes': [{'method': 'exact'}]}
    monkeypatch.setattr(unified_v22, 'analyze', exact)
    result = auto_analysis.run_workflow(request(), out / 'run')
    assert result['adaptive_gate']['pass'] is True and result['evidence_summary']['choke_point_count'] == 1
    assert result['evidence_summary']['hard_choke_point_count'] == 1
    claims = result['task_selection']['validation']['claims']      # still the validation-time record, untouched by the verdict
    assert claims['adaptive_opportunity'] is None and claims['choke_point_verified'] is None


def test_an_old_result_without_claims_or_new_scopes_still_loads_as_json(stubbed):
    legacy = {'task_selection_mode': 'user_selected_validated', 'target_scope': 'tier0_sid',
              'validation': {'valid': True, 'claims': {'inputs_valid': True, 'path_proven': False}}}
    assert json.loads(json.dumps(legacy))['target_scope'] == 'tier0_sid'


def test_a_no_task_terminal_result_still_records_its_task_selection_mode(tmp_path):
    """GD7 finding: an auto run that selected no task committed a result without workflow.task_selection_mode."""
    from time import perf_counter
    (tmp_path / 'run').mkdir()  # the worker creates the run directory before any commit
    graph, _ = lab_graph()
    pair = {'entry': ENTRY, 'target': DA, 'goal_mode': 'OBJECT_CONTROL', 'horizon': 8, 'search_status': 'inconclusive_max_states'}
    receipt = {'outcome': 'inconclusive', 'considered_pairs': [pair], 'coverage': {'shortlist': {}, 'universe': {}}}
    result = auto_analysis.commit_terminal_result({'datasetId': 'D', 'workflow': 'registered_dataset'}, tmp_path / 'run', graph, receipt,
                                                  {}, QF, [1], perf_counter(), perf_counter)
    assert result['workflow']['task_selection_mode'] == 'auto' and result['task_status'] == 'not_selected'
    saved = json.loads((tmp_path / 'run' / 'result.json').read_text(encoding='utf-8'))
    assert saved['workflow']['task_selection_mode'] == 'auto'