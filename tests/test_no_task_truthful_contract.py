"""When the auto-selector cannot choose a task, the contract must say so instead of promoting a diagnostic candidate."""
import json
from pathlib import Path

import jsonschema
import pytest

from rladpath.api import service as api
from test_auto_analysis_terminal import SCHEMA, run

UNKNOWN_FIELDS = ('entry', 'entry_name', 'target', 'target_name')


@pytest.fixture
def inconclusive(tmp_path, monkeypatch):
    from rladpath.evaluation import choke_point_ground_truth as gt
    monkeypatch.setattr(gt, 'DEFAULT_LIMITS', {**gt.DEFAULT_LIMITS, 'max_states': 0})
    result, out = run(tmp_path, connected=True)
    return result, out


def test_no_selected_task_is_null_and_the_candidate_is_diagnostic_only(inconclusive):
    result, _ = inconclusive
    jsonschema.validate(result, SCHEMA)
    assert result['analysis_level'] == 'inconclusive'
    assert all(result['dataset'][k] is None for k in UNKNOWN_FIELDS), 'a timed-out candidate is not the task'
    assert result['dataset']['dataset_id']
    diag = result['diagnostic_candidate']
    assert diag['entry'] and diag['target'] and diag['search_status'].startswith('inconclusive')


def test_an_unevaluated_gate_is_not_recorded_as_failed(inconclusive):
    gate = inconclusive[0]['adaptive_gate']
    assert gate['pass'] is None and gate['status'] in ('inconclusive', 'not_evaluated')


def test_unknown_choke_counts_are_null_not_zero(inconclusive):
    evidence = inconclusive[0]['evidence_summary']
    assert evidence['choke_point_count'] is None and evidence['hard_choke_point_count'] is None


def test_unreachable_also_selects_no_task_and_does_not_fail_the_gate(tmp_path):
    result, _ = run(tmp_path, connected=False)
    jsonschema.validate(result, SCHEMA)
    assert result['analysis_level'] == 'unreachable'
    assert all(result['dataset'][k] is None for k in UNKNOWN_FIELDS)
    assert result['adaptive_gate']['pass'] is None


def history_row(tmp_path, monkeypatch, result):
    monkeypatch.setattr(api, 'AUTO_PROCS', {})
    d = tmp_path / 'runs' / 'r1'
    d.mkdir(parents=True)
    (d / 'manifest.json').write_text(json.dumps({'dataset_id': 'UP_x', 'started_at': None}), encoding='utf-8')
    (d / 'result.json').write_text(json.dumps(result), encoding='utf-8')
    return api._auto_row(d)


def test_history_shows_no_task_and_no_choke_count_for_a_new_inconclusive_run(inconclusive, tmp_path, monkeypatch):
    row = history_row(tmp_path, monkeypatch, inconclusive[0])
    assert row['entry'] is None and row['target'] is None and row['entryName'] is None
    assert row['chokePointCount'] is None
    assert row['diagnosticCandidate']['entry']


LEGACY_DATASET = {'dataset_id': 'UP_x', 'entry': 'E', 'entry_name': 'e', 'target': 'T', 'target_name': 't',
                  'goal_mode': 'g', 'horizon': 3}


def test_a_legacy_result_whose_receipt_says_nothing_was_selected_is_re_read_without_a_task(tmp_path, monkeypatch):
    legacy = {'analysis_level': 'inconclusive', 'choke_points': [], 'methods': {}, 'dataset': LEGACY_DATASET,
              'task_selection': {'outcome': 'inconclusive', 'selected': None}, 'adaptive_gate': {'pass': False}}
    row = history_row(tmp_path, monkeypatch, legacy)
    assert row['taskStatus'] == 'not_selected' and row['entry'] is None and row['chokePointCount'] is None
    assert row['diagnosticCandidate']['entry'] == 'E'
    assert json.loads((tmp_path / 'runs' / 'r1' / 'result.json').read_text(encoding='utf-8')) == legacy


def test_a_task_that_was_selected_and_then_ended_inconclusive_keeps_its_task(tmp_path, monkeypatch):
    result = {'analysis_level': 'inconclusive', 'choke_points': [], 'methods': {}, 'dataset': LEGACY_DATASET,
              'task_selection': {'outcome': 'selected', 'selected': {'entry': 'E'}}}
    row = history_row(tmp_path, monkeypatch, result)
    assert row['taskStatus'] == 'selected' and row['entry'] == 'E' and row['targetName'] == 't'
    assert row['diagnosticCandidate'] is None
    assert row['chokePointCount'] is None, 'nothing verified yet is not a zero'


def test_a_specified_pair_that_is_unreachable_keeps_its_pair_and_conclusion(tmp_path, monkeypatch):
    result = {'analysis_level': 'unreachable', 'choke_points': [], 'methods': {}, 'dataset': LEGACY_DATASET,
              'workflow': {'mode': 'manual'}}
    row = history_row(tmp_path, monkeypatch, result)
    assert row['taskStatus'] == 'selected' and row['entry'] == 'E' and row['analysisLevel'] == 'unreachable'


def test_a_legacy_result_without_a_receipt_is_neither_erased_nor_called_selected(tmp_path, monkeypatch):
    result = {'analysis_level': 'inconclusive', 'choke_points': [], 'methods': {}, 'dataset': LEGACY_DATASET}
    row = history_row(tmp_path, monkeypatch, result)
    assert row['taskStatus'] == 'legacy_unknown'
    assert row['entry'] == 'E', 'the stored pair is kept, only flagged as unconfirmed'
    assert row['chokePointCount'] is None


def test_a_completed_task_and_an_old_complete_result_still_show_their_task_and_count(tmp_path, monkeypatch):
    done = {'analysis_level': 'adaptive_comparison', 'choke_points': [{}, {}], 'methods': {},
            'dataset': {'dataset_id': 'UP_x', 'entry': 'E', 'entry_name': 'e', 'target': 'T', 'target_name': 't',
                        'goal_mode': 'g', 'horizon': 3}}
    row = history_row(tmp_path, monkeypatch, {**done, 'task_selection': {'selected': {'entry': 'E'}}})
    assert row['taskStatus'] == 'selected' and row['entry'] == 'E' and row['targetName'] == 't' and row['chokePointCount'] == 2
