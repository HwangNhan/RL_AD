"""An unfinished counterfactual (or gate) makes the whole result inconclusive.

The choke-point definition is unchanged; only what may be reported changes:
  * overall ground_truth_status is never "complete" when any removal search did not finish;
  * an unfinished removal publishes no success_path_reduction / paths_after_removal as if exact;
  * no choke-point verdict from partial evidence, no gate verdict, no training, no comparison.
"""
import json
from pathlib import Path

import jsonschema

from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.experiment_v2 import unified_v22 as u, v22
from rladpath.experiment_v2.fixtures_v22 import alert_switch
from test_v22_unified import request, small_chain

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / 'schemas/v22_unified_result.schema.json').read_text(encoding='utf-8'))
CONFIG = {'dataset_id': 'fixture'}


def time_out_after_first_enumeration(monkeypatch, real_calls=2):
    """analyze's own enumeration and label_task's base enumeration finish (the first two calls); every later one
    -- the counterfactual removals inside label_task's loop -- runs out of time."""
    original = gt.enumerate_minimal_paths
    calls = {'n': 0}

    def enumerate_then_timeout(env, limits=None, use_slice=True, deadline=None):
        calls['n'] += 1
        if calls['n'] <= real_calls:
            return original(env, limits, use_slice=use_slice, deadline=deadline)
        return {'status': 'inconclusive_timeout', 'paths': [], 'dependencies': {}, 'counters': {},
                'slice_action_count': 0}
    monkeypatch.setattr(gt, 'enumerate_minimal_paths', enumerate_then_timeout)
    return calls


def test_a_counterfactual_timeout_makes_the_whole_ground_truth_inconclusive(monkeypatch):
    graph, actions = small_chain()
    time_out_after_first_enumeration(monkeypatch)
    timings = {}
    result = u.analyze(request(), graph, actions, CONFIG, timings=timings)
    jsonschema.validate(result, SCHEMA)
    assert result['ground_truth_status'] == 'inconclusive', 'never complete with an unfinished removal'
    assert result['analysis_level'] == 'inconclusive' and result['analysis_level'] != 'unreachable'
    assert result['training_summary'] == {'trained': False, 'not_trained_reason': 'ground_truth_inconclusive'}
    assert result['methods'] == {} and 'win_tie_loss' not in result
    assert timings['calls']['audit_task22'] == 0, 'no gate verdict on top of partial ground truth'
    unfinished = [c for c in result['choke_points'] if c['ground_truth_status'] == 'inconclusive']
    assert unfinished, 'the unfinished removal must be visible, not dropped'
    for entry in unfinished:
        assert entry['label'] not in ('hard_internal_choke_point', 'hard_terminal_transition')
        assert entry['removal_reachability'] == 'inconclusive'
        assert 'success_path_reduction' not in entry['counterfactual'], 'a non-exact reduction was published'
        assert entry['counterfactual']['paths_after_removal'] is None
        assert entry['counterfactual']['status'] == 'inconclusive_timeout'


def test_the_locked_label_task_alone_would_call_it_complete(monkeypatch):
    """Documents why the unified layer must re-check: label_task reports "complete" and reduction 1.0 here."""
    from rladpath.env.attack_path_env import AttackPathEnv
    graph, actions = small_chain()
    time_out_after_first_enumeration(monkeypatch, real_calls=1)
    env = AttackPathEnv(graph, actions, 'E', 'T', 5, 'OBJECT_CONTROL', action_model_version='a3-capabilities-v2')
    label = gt.label_task(env, use_slice=True)
    assert label['ground_truth_status'] == 'complete'
    assert all(row['counterfactual']['success_path_reduction'] == 1.0 for row in label['candidates'])


def test_without_a_timeout_the_same_task_is_still_complete():
    graph, actions = small_chain()
    result = u.analyze(request(), graph, actions, CONFIG)
    assert result['ground_truth_status'] == 'complete'
    for entry in result['choke_points']:
        if entry['counterfactual'] is not None:
            assert 'success_path_reduction' in entry['counterfactual']


def test_an_adaptive_task_with_an_unfinished_counterfactual_is_never_trained(monkeypatch):
    fixture = alert_switch()
    time_out_after_first_enumeration(monkeypatch)
    result = u.analyze(request(entry=fixture['entry'], target=fixture['target'], horizon=fixture['horizon']),
                       fixture['graph'], fixture['actions'], CONFIG)
    jsonschema.validate(result, SCHEMA)
    assert result['analysis_level'] == 'inconclusive'
    assert result['training_summary']['trained'] is False
    assert result['methods'] == {} and 'win_tie_loss' not in result


def test_an_unfinished_gate_is_inconclusive_not_merely_not_eligible(monkeypatch):
    graph, actions = small_chain()
    original = v22.audit_task22

    def cut_off(*args, **kwargs):
        row = original(*args, **kwargs)
        return {**row, 'rejection_reason': 'dp_too_large: deadline reached while solving the exact DP',
                'eligible_primary': False, 'eligible_secondary': False}
    monkeypatch.setattr(v22, 'audit_task22', cut_off)
    result = u.analyze(request(), graph, actions, CONFIG)
    jsonschema.validate(result, SCHEMA)
    assert result['analysis_level'] == 'inconclusive' and result['ground_truth_status'] == 'inconclusive'
    assert result['training_summary'] == {'trained': False, 'not_trained_reason': 'adaptive_gate_inconclusive'}
    # the choke points themselves were complete and stay reported with their own status
    assert all(c['ground_truth_status'] == 'complete' for c in result['choke_points'])
