"""GD8: the receipt of an exhaustive run -- additive to the legacy shape, capped, and never claiming more than the survey concluded -- and
the compatibility of historical (shortlist / registered-scenario) artifacts with the new readers."""
import json

import pytest

from rladpath.api import service as api
from rladpath.experiment_v2 import analysis_profiles as profiles
from rladpath.experiment_v2 import auto_exhaustive as ex
from rladpath.experiment_v2 import candidate_universe as cu
from rladpath.experiment_v2 import exhaustive_receipt as rc
from test_auto_exhaustive import DEEP, STANDARD, survey

BUDGETS = {'max_states_per_pair': 20000}


def receipt_of(runner_result, runner, profile=STANDARD):
    return rc.build_receipt(runner_result, runner.universe, profile, BUDGETS)


def run(count, answers=None, profile=STANDARD, **kw):
    runner, _ = survey(count, answers, profile=profile, **kw)
    return runner.run(), runner


def test_a_complete_survey_with_a_best_pair_is_selected_and_final():
    result, runner = run(5, {'0001': 'adaptive'})
    receipt = receipt_of(result, runner)
    assert receipt['outcome'] == 'selected' and receipt['selection_final'] is True and receipt['selected_is_best_so_far'] is False
    assert receipt['selected']['adaptive_gate_pass'] is True and receipt['selection_classification'] == 'adaptive_verified'
    assert receipt['selector_version'] == 'auto-exhaustive-v1' and receipt['selection_strategy'] == 'auto_exhaustive'
    assert receipt['uses_q_table_or_outcomes'] is False and receipt['coverage']['exhaustive']['universe_pairs'] == 5


def test_a_stopped_survey_is_never_a_selection():
    seen = {'n': 0}
    runner, _ = survey(6, {'0000': 'adaptive'}, cancel_check=lambda: seen['n'] >= 2)
    original = runner.survey_fn
    runner.survey_fn = lambda *a, **k: (seen.__setitem__('n', seen['n'] + 1), original(*a, **k))[1]
    result = runner.run()
    receipt = receipt_of(result, runner)
    assert receipt['outcome'] == 'stopped' and receipt['selection_final'] is False and receipt['selected_is_best_so_far'] is True
    assert receipt['selection_scope'] == 'partial' and receipt['stopped_early'] == 'cancelled'
    assert 'Khảo sát còn 4 ứng viên chưa xử lý.' == receipt['summary_text']


def test_unconcluded_pairs_make_the_outcome_inconclusive_and_never_unreachable():
    result, runner = run(4, {'0000': 'timeout', '0001': 'max_states'})
    receipt = receipt_of(result, runner)
    assert receipt['outcome'] == 'inconclusive' and receipt['selected'] is None and receipt['inconclusive_pairs'] == 2
    assert receipt['timeout_pairs'] == 1 and receipt['state_limit_pairs'] == 1
    assert receipt['summary_text'] == 'Đã thử hết thang hiện tại; 2 ứng viên vẫn chưa kết luận.'
    assert receipt['coverage']['exhaustive']['fully_surveyed'] is True and receipt['selection_scope'] == 'partial'


def test_only_a_fully_concluded_survey_without_a_path_is_unreachable():
    result, runner = run(4)
    receipt = receipt_of(result, runner)
    assert receipt['outcome'] == 'unreachable' and receipt['selection_scope'] == 'complete'
    assert receipt['summary_text'] == 'Đã rà toàn bộ vũ trụ ứng viên.' and receipt['complete_pairs'] == 4


def test_an_empty_universe_has_no_eligible_target():
    runner = ex.ExhaustiveSurvey(None, {}, STANDARD, universe={**survey(0)[0].universe, 'pairs': []}, budgets=BUDGETS,
                                 survey_fn=lambda *a, **k: pytest.fail('nothing to survey'), prescreen_fn=lambda c: {})
    receipt = receipt_of(runner.run(), runner)
    assert receipt['outcome'] == 'no_eligible_target'


def test_the_receipt_caps_its_tables_and_keeps_every_claim_null_for_a_ladder_exhausted_pair():
    result, runner = run(1, {'0000': 'timeout'}, profile=DEEP)
    receipt = receipt_of(result, runner, DEEP)
    pair = receipt['considered_pairs'][0]
    assert pair['state'] == 'ladder_exhausted' and pair['reachable'] is None and pair['adaptive_gate_pass'] is None
    assert pair['hard_choke_point_count'] is None and pair['exact_conclusion'] is None


def test_a_large_survey_keeps_the_receipt_bounded_but_the_coverage_exact():
    runner, _ = survey(rc.RECEIPT_PAIR_CAP + 50, batch_size=40, commit_every=40, detail_limit=rc.RECEIPT_PAIR_CAP)
    result = runner.run()
    receipt = receipt_of(result, runner)
    assert len(receipt['considered_pairs']) <= rc.RECEIPT_PAIR_CAP and len(receipt['prescreened_candidates']) <= rc.RECEIPT_PAIR_CAP
    assert result['queue_truncated'] is True and receipt['coverage']['exhaustive']['exact_checked'] == rc.RECEIPT_PAIR_CAP + 50
    assert receipt['exhaustive']['universe_fingerprint'] == runner.universe['fingerprint']
    assert sum(receipt['exhaustive']['queue_states'].values()) == rc.RECEIPT_PAIR_CAP        # the table summary covers what it lists


def test_the_summary_sentence_follows_the_counters():
    base = {'inconclusive': 0, 'ladder_exhausted': 0, 'pending': 0}
    assert rc.summary_text(base, 'selected') == 'Đã rà toàn bộ vũ trụ ứng viên.'
    assert rc.summary_text({**base, 'pending': 3}, 'stopped') == 'Khảo sát còn 3 ứng viên chưa xử lý.'
    assert rc.summary_text({**base, 'ladder_exhausted': 2}, 'inconclusive') == 'Đã thử hết thang hiện tại; 2 ứng viên vẫn chưa kết luận.'


# ------------------------------------------------------------------------------------- historical artifacts and old requests


def historical_run(tmp_path, monkeypatch, **manifest):
    monkeypatch.setattr(api, 'AUTO_RUNS_DIR', tmp_path)
    directory = tmp_path / ('d' * 32)
    directory.mkdir()
    body = {'run_id': 'd' * 32, 'mode': 'auto', 'dataset_id': 'DS', 'started_at': '2026-01-01T00:00:00+00:00', **manifest}
    (directory / 'manifest.json').write_text(json.dumps(body), encoding='utf-8')
    return directory


def test_a_historical_registered_scenario_run_is_still_readable(tmp_path, monkeypatch):
    directory = historical_run(tmp_path, monkeypatch, task_selection_mode='registered_scenario', scenario_id='lab-1',
                               task={'entry': 'E', 'target': 'T', 'goal_mode': 'OBJECT_CONTROL', 'horizon': 8})
    (directory / 'result.json').write_text(json.dumps({
        'analysis_level': 'path_and_choke_point', 'dataset': {'entry': 'E', 'target': 'T'}, 'task_status': 'selected',
        'task_selection': {'mode': 'registered_scenario', 'selector_version': 'auto-task-selection-v3', 'scenario': {'id': 'lab-1'}}}), encoding='utf-8')
    (directory / 'task_selection.json').write_text(json.dumps({'selection_scope': 'partial', 'unvisited_pairs': 2, 'inconclusive_pairs': 1}), encoding='utf-8')
    row = api._auto_row(directory, include_result=True)
    assert row['status'] == 'completed' and row['taskSelectionMode'] == 'registered_scenario' and row['entry'] == 'E'
    assert row['selectionStrategy'] is None and row['surveyCoverage'] is None and row['noAbsoluteDeadline'] is False
    assert row['selectionUnvisitedPairs'] == 2 and row['selectionInconclusivePairs'] == 1


def test_a_historical_shortlist_run_keeps_its_deadline_clock_and_is_not_treated_as_open_ended(tmp_path, monkeypatch):
    directory = historical_run(tmp_path, monkeypatch, analysis_depth='deep', workflow_deadline_seconds=14400.0, commit_margin_seconds=120.0)
    assert api._no_absolute_deadline(directory) is False
    deadline, margin = api._absolute_deadline(directory)
    assert margin == 120.0 and deadline > 0


def test_the_backend_still_accepts_an_old_registered_scenario_request_body():
    from rladpath.api.service import AutoDatasetAnalysisRequest
    request = AutoDatasetAnalysisRequest(datasetId='DS', taskSelectionMode='registered_scenario', scenarioId='lab-1')
    assert request.taskSelectionMode == 'registered_scenario' and request.scenarioId == 'lab-1'
    assert AutoDatasetAnalysisRequest(datasetId='DS').taskSelectionMode == 'auto'
