"""When no analysable task exists, the workflow must still finish with a valid unified result.

inconclusive / unreachable are legitimate scientific outcomes, not failures: the UI must not say
"Phân tích không thành công" for them.
"""
import json
import sys
import zipfile
from pathlib import Path

import jsonschema
import pytest

from rladpath.api.intake import admit
from rladpath.experiment_v2 import auto_analysis
from rladpath.experiment_v2.online import AnalysisError
from snapshot_test_support import payloads

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / 'schemas/v22_unified_result.schema.json').read_text(encoding='utf-8'))
DOMAIN = 'S-1-5-21-5-6-7'
DA, LOW, MID = f'{DOMAIN}-512', f'{DOMAIN}-1104', f'{DOMAIN}-1105'


def make_zip(path, *, connected):
    files = payloads()
    aces = [{'PrincipalSID': MID, 'PrincipalType': 'User', 'RightName': 'GenericAll', 'IsInherited': False}] if connected else []
    users = [{'ObjectIdentifier': LOW, 'Properties': {'name': 'LOW@LAB', 'enabled': True, 'domainsid': DOMAIN}, 'Aces': []},
             {'ObjectIdentifier': MID, 'Properties': {'name': 'MID@LAB', 'enabled': True, 'domainsid': DOMAIN},
              # LOW can always act on MID, so an entry exists; only `connected` decides whether MID reaches Domain Admins
              'Aces': [{'PrincipalSID': LOW, 'PrincipalType': 'User', 'RightName': 'GenericAll', 'IsInherited': False}]}]
    groups = [{'ObjectIdentifier': DA, 'Properties': {'name': 'DOMAIN ADMINS@LAB', 'highvalue': True, 'domainsid': DOMAIN},
               'Members': [], 'Aces': aces}]
    for kind, data in (('users', users), ('groups', groups)):
        files[f'synthetic_{kind}.json'] = json.dumps({'data': data, 'meta': {'type': kind, 'count': len(data), 'version': 6}}).encode()
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_STORED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return Path(path)


def run(tmp_path, *, connected, strategy='legacy_shortlist'):
    # These cases were written for the shortlist selector (a graph whose shortlisted targets have no path is "unreachable").
    # The exhaustive default also surveys unscoped targets such as MID, which LOW always reaches; see the GD8 case below.
    zip_path = make_zip(tmp_path / 'a.zip', connected=connected)
    uploads, registry = tmp_path / 'uploads', tmp_path / 'registry'
    uploads.mkdir(); registry.mkdir()
    dataset_id = admit(zip_path, root=ROOT, uploads=uploads, registry=registry, started=0.0)
    out = tmp_path / 'run'
    request = {'datasetId': dataset_id, 'configPath': str(next(registry.glob('*.yaml'))), 'root': str(ROOT),
               'sourceFilename': 'a.zip', 'sourceZipSha256': 'f' * 64, 'datasetReused': False, 'parentRunId': None,
               'selectionStrategy': strategy}
    return auto_analysis.run_workflow(request, out), out


def exhaustive_request(tmp_path, **extra):
    zip_path = make_zip(tmp_path / 'a.zip', connected=False)
    uploads, registry = tmp_path / 'uploads', tmp_path / 'registry'
    uploads.mkdir(); registry.mkdir()
    dataset_id = admit(zip_path, root=ROOT, uploads=uploads, registry=registry, started=0.0)
    return {'datasetId': dataset_id, 'configPath': str(next(registry.glob('*.yaml'))), 'root': str(ROOT), 'sourceFilename': 'a.zip',
            'sourceZipSha256': 'f' * 64, 'datasetReused': False, 'parentRunId': None, **extra}


def test_a_session_limit_pauses_at_a_checkpoint_and_an_explicit_resume_completes_without_repeating_attempts(tmp_path):
    out = tmp_path / 'run'
    request = exhaustive_request(tmp_path, sessionLimitSeconds=0)
    with pytest.raises(AnalysisError) as raised:
        auto_analysis.run_workflow(request, out)
    assert raised.value.code == 'paused' and not (out / 'result.json').exists()
    for name in ('checkpoint.json', 'heartbeat.json', 'exhaustive_progress.json', 'prescreen_cache.json'):
        assert (out / name).is_file(), name
    progress = json.loads((out / 'exhaustive_progress.json').read_text(encoding='utf-8'))
    assert progress['coverage']['not_evaluated'] == progress['coverage']['universe_pairs'] > 1       # nothing was attempted yet
    result = auto_analysis.run_workflow({**request, 'sessionLimitSeconds': None, 'resume': True}, out)
    jsonschema.validate(result, SCHEMA)
    exhaustive = result['task_selection']['exhaustive']
    assert exhaustive['resumed'] is True and result['task_selection']['selection_final'] is True
    assert result['task_selection']['coverage']['exhaustive']['not_evaluated'] == 0
    assert result['task_selection']['selected_is_best_so_far'] is False


def test_the_default_run_searches_continuously_and_keeps_one_resumable_search_per_candidate(tmp_path):
    out = tmp_path / 'run'
    result = auto_analysis.run_workflow(exhaustive_request(tmp_path), out)
    jsonschema.validate(result, SCHEMA)
    assert result['task_selection']['search']['continuous'] is True and result['task_selection']['search']['engine_version'] == 'resumable-layered-v1'
    heads = list((out / 'search').glob('*/reachability/head.json'))                    # one candidate analysis per pair, one checkpoint per subtask
    cov = result['task_selection']['coverage']['exhaustive']
    assert heads and len(heads) + cov['shared_proofs'] == cov['exact_checked']          # a pair settled by a shared traversal has its record, not its own search
    assert cov['analysis_complete'] == cov['universe_pairs'] and cov['subtasks']['reachability'] == cov['universe_pairs']
    assert list((out / 'search').glob('*/routes/head.json')) and list((out / 'search').glob('*/choke_points/head.json'))
    state = json.loads((out / 'checkpoint.json').read_text(encoding='utf-8'))['body']
    assert state['identity']['search_engine'] == 'resumable-layered-v1' and state['no_absolute_deadline'] is True


def test_a_universe_larger_than_one_window_is_surveyed_window_by_window_through_the_workflow(tmp_path, monkeypatch):
    monkeypatch.setattr(auto_analysis, 'SINGLE_WINDOW_PAIRS', 1)
    out = tmp_path / 'run'
    result = auto_analysis.run_workflow({**exhaustive_request(tmp_path), 'windowSize': 1}, out)
    jsonschema.validate(result, SCHEMA)
    cov = result['task_selection']['coverage']['exhaustive']
    assert cov['universe_pairs'] >= 2 and cov['exact_checked'] == cov['universe_pairs'] and cov['windows_done'] == cov['windows_total'] == cov['universe_pairs']
    assert list((out / 'windows').glob('*/w*/window_done.json'))


def test_a_resource_error_is_reported_as_a_resumable_stop_and_never_as_a_scientific_result(tmp_path, monkeypatch):
    from rladpath.experiment_v2 import resumable_search as rs
    monkeypatch.setattr(rs.shutil, 'disk_usage', lambda path: type('U', (), {'free': 1})())
    out = tmp_path / 'run'
    with pytest.raises(AnalysisError) as raised:
        auto_analysis.run_workflow(exhaustive_request(tmp_path), out)
    assert raised.value.code == 'insufficient_disk' and not (out / 'result.json').exists()
    state = json.loads((out / 'checkpoint.json').read_text(encoding='utf-8'))['body']
    assert state['extra']['status'] == 'resource_error' and state['extra']['resource_error']['resumable'] is True
    assert state['extra']['coverage']['complete_unreachable'] == 0


def test_a_cancel_stops_the_survey_at_a_checkpoint_and_is_not_a_result(tmp_path):
    out = tmp_path / 'run'
    out.mkdir()
    (out / auto_analysis.CANCEL_MARKER).write_text('1', encoding='utf-8')
    with pytest.raises(AnalysisError) as raised:
        auto_analysis.run_workflow(exhaustive_request(tmp_path), out)
    assert raised.value.code == 'cancelled' and not (out / 'result.json').exists()


def test_a_legacy_checkpoint_in_the_run_directory_is_never_resumed_as_exhaustive(tmp_path):
    out = tmp_path / 'run'
    request = exhaustive_request(tmp_path, analysisDepth='deep')
    auto_analysis.run_workflow({**request, 'selectionStrategy': 'legacy_shortlist'}, out)         # leaves a legacy deep checkpoint
    with pytest.raises(AnalysisError) as raised:
        auto_analysis.run_workflow({**request, 'resume': True}, out)
    assert raised.value.code == 'fingerprint_mismatch' and {'selection_strategy', 'candidate_universe'} <= set(raised.value.fields)


def test_an_unknown_selection_strategy_is_refused_before_any_work(tmp_path):
    with pytest.raises(AnalysisError) as raised:
        auto_analysis.run_workflow(exhaustive_request(tmp_path, selectionStrategy='whatever'), tmp_path / 'run')
    assert raised.value.code == 'invalid_selection_strategy'


def test_the_exhaustive_default_also_surveys_unscoped_targets_so_a_reachable_user_is_found(tmp_path):
    result, out = run(tmp_path, connected=False, strategy='auto_exhaustive')
    jsonschema.validate(result, SCHEMA)
    assert result['task_selection']['selection_strategy'] == 'auto_exhaustive'
    assert result['task_selection']['coverage']['exhaustive']['universe_pairs'] > 1
    assert result['task_selection']['selection_final'] is True and (out / 'checkpoint.json').is_file()
    assert result['workflow']['selection_strategy'] == 'auto_exhaustive'


def test_a_completed_search_with_no_path_is_an_unreachable_result_not_a_failure(tmp_path):
    result, out = run(tmp_path, connected=False)
    jsonschema.validate(result, SCHEMA)
    assert result['analysis_level'] == 'unreachable'
    assert result['ground_truth_status'] == 'complete'
    assert result['routes'] == [] and result['methods'] == {}
    assert result['task_selection']['outcome'] == 'unreachable'
    assert (out / 'result.json').is_file() and not (out / 'error.json').exists()


def test_an_exhausted_budget_is_an_inconclusive_result_never_unreachable_or_a_failure(tmp_path, monkeypatch):
    from rladpath.evaluation import choke_point_ground_truth as gt
    monkeypatch.setattr(gt, 'DEFAULT_LIMITS', {**gt.DEFAULT_LIMITS, 'max_states': 0})  # 0 trips on the first expansion even for a one-hop route
    result, out = run(tmp_path, connected=True)
    jsonschema.validate(result, SCHEMA)
    assert result['analysis_level'] == 'inconclusive'
    assert result['ground_truth_status'] == 'inconclusive'
    assert result['analysis_level'] != 'unreachable'
    assert result['choke_points'] == [], 'an incomplete search must not claim "no choke point"'
    assert (out / 'result.json').is_file() and not (out / 'error.json').exists()
    assert result['task_selection']['outcome'] == 'inconclusive'


def test_a_graph_with_no_eligible_target_is_still_an_explicit_refusal(tmp_path, monkeypatch):
    from rladpath.experiment_v2 import auto_task_selection as sel
    monkeypatch.setattr(sel, 'select_task', lambda *a, **k: (None, {
        'outcome': 'no_eligible_target', 'considered_pairs': [], 'uses_q_table_or_outcomes': False,
        'selector_version': sel.SELECTOR_VERSION}))
    with pytest.raises(AnalysisError) as error:
        run(tmp_path, connected=True)
    assert error.value.code == 'no_analysable_task'
