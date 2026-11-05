"""GD1: a route found by the bounded search is only reported after it replays in AttackPathEnv, and it is never
called minimal or exact. Gate, choke points and unreachability stay unknown unless exact work finished."""
import json

import jsonschema
import pytest

from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.evaluation.adsynth_discovery import bounded_action_paths
from rladpath.experiment_v2 import auto_task_selection as sel
from rladpath.experiment_v2.fixtures_v22 import alert_switch
from test_auto_analysis_terminal import SCHEMA, run
from test_auto_selector_stratified import crowded_graph


def witness_env():
    fx = alert_switch()
    env = AttackPathEnv(fx['graph'], fx['actions'], fx['entry'], fx['target'], fx['horizon'], 'OBJECT_CONTROL',
                        action_model_version=sel.ACTION_MODEL_VERSION)
    found = bounded_action_paths(env, max_states=600, max_seconds=5, min_paths_required=1, max_paths_to_collect=3)
    assert found['paths'], 'fixture must have a bounded witness'
    return fx['graph'], env, list(found['paths'][0])


def replay(graph, env, ids):
    from rladpath.experiment_v2.verified_route import replay_route
    return replay_route(graph, env, ids)


# ------------------------------------------------------------------------------------------ replay itself


def test_a_valid_bounded_route_replays_and_is_marked_not_minimal():
    graph, env, ids = witness_env()
    out = replay(graph, env, ids)
    assert out['verified'] is True and out['failure'] is None
    assert out['hops'] == len(ids) and [s['action_id'] for s in out['steps']] == ids
    assert all(s['source_name'] and s['target_name'] and s['type'] for s in out['steps'])
    assert out['minimality_proven'] is False and out['replay']['goal_reached'] is True


@pytest.mark.parametrize('mutate, reason', [
    (lambda ids: ids[1:], 'not_available'),               # first step skipped: later action is not legal yet
    (lambda ids: ids[:-1], 'goal_not_reached'),           # stops one step short
    (lambda ids: ids + [ids[0]], 'goal_before_end'),      # keeps going after the goal
    (lambda ids: ['no-such-action'] + ids, 'unknown_action'),
    (lambda ids: [], 'empty_route'),
])
def test_a_route_that_does_not_replay_is_never_verified(mutate, reason):
    graph, env, ids = witness_env()
    out = replay(graph, env, mutate(ids))
    assert out['verified'] is False and out['failure']['reason'] == reason
    assert out['steps'] == [] or out['verified'] is False


# ------------------------------------------------------------------------------------------ selector receipt


def starved(monkeypatch):
    """Exact enumeration cannot finish (the shared state cap is 0), the cheap prescreen still finds paths."""
    starve_workflow(monkeypatch)
    return dict(sel.DEFAULT_BUDGETS)


def test_exact_search_out_of_budget_still_yields_a_replayed_witness_but_no_task(monkeypatch):
    graph, actions = crowded_graph()
    task, receipt = sel.select_task(graph, actions, budgets=starved(monkeypatch))
    assert task is None and receipt['outcome'] == 'inconclusive'
    witness = receipt['verified_witness']
    assert witness and witness['replay']['goal_reached'] is True
    assert witness['minimality_proven'] is False
    assert witness['evidence_level'] == 'verified_path_partial'
    assert witness['enumeration_status'].startswith('inconclusive')   # what exact search said about this very pair
    # the stored route really replays, checked independently of the selector
    env = AttackPathEnv(graph, actions, witness['entry'], witness['target'], witness['horizon'],
                        witness['goal_mode'], action_model_version=sel.ACTION_MODEL_VERSION)
    assert replay(graph, env, [s['action_id'] for s in witness['steps']])['verified'] is True


def test_a_bounded_route_that_fails_replay_is_not_exported_as_verified(monkeypatch):
    graph, actions = crowded_graph()
    real = sel.bounded_action_paths

    def corrupt(env, **kw):
        out = real(env, **kw)
        return {**out, 'paths': [['no-such-action'] for _ in out['paths']]}
    monkeypatch.setattr(sel, 'bounded_action_paths', corrupt)
    _, receipt = sel.select_task(graph, actions, budgets=starved(monkeypatch))
    assert receipt['verified_witness'] is None
    assert receipt['witness_replay']['verified'] is False and receipt['witness_replay']['failures']


def test_no_bounded_path_means_no_witness_and_no_claim(monkeypatch):
    graph, actions = crowded_graph()
    real = sel.bounded_action_paths
    monkeypatch.setattr(sel, 'bounded_action_paths', lambda env, **kw: {**real(env, **kw), 'paths': []})
    _, receipt = sel.select_task(graph, actions, budgets=starved(monkeypatch))
    assert receipt['verified_witness'] is None and receipt['outcome'] == 'inconclusive'


def test_receipt_keeps_task_shortlist_and_universe_coverage_apart(monkeypatch):
    graph, actions = crowded_graph()
    _, receipt = sel.select_task(graph, actions, budgets=starved(monkeypatch))
    cov = receipt['coverage']
    assert set(cov) == {'shortlist', 'universe'}
    assert cov['shortlist']['shortlisted'] == receipt['shortlisted_pairs']
    assert cov['shortlist']['considered'] == receipt['candidate_pairs_considered']
    assert cov['shortlist']['inconclusive'] == receipt['inconclusive_pairs']
    assert cov['shortlist']['unvisited'] == receipt['unvisited_pairs']
    assert cov['universe']['pairs_generated'] == receipt['pairs_generated']
    assert cov['universe']['evaluated_exact'] == receipt['candidate_pairs_considered']
    assert cov['universe']['scope'] == 'shortlist_only'


def test_selection_does_not_read_any_learned_quantity(monkeypatch):
    graph, actions = crowded_graph()
    _, receipt = sel.select_task(graph, actions, budgets=starved(monkeypatch))
    assert receipt['uses_q_table_or_outcomes'] is False
    assert 'q_over_dp' not in json.dumps(receipt['verified_witness'])


# ------------------------------------------------------------------------------------------ workflow result


def starve_workflow(monkeypatch):
    from rladpath.evaluation import choke_point_ground_truth as gt
    monkeypatch.setattr(gt, 'DEFAULT_LIMITS', {**gt.DEFAULT_LIMITS, 'max_states': 0})


def test_inconclusive_exact_search_commits_a_verified_partial_result(tmp_path, monkeypatch):
    starve_workflow(monkeypatch)
    result, out = run(tmp_path, connected=True)
    jsonschema.validate(result, SCHEMA)
    assert result['analysis_level'] == 'inconclusive' and result['evidence_level'] == 'verified_path_partial'
    route = result['verified_route']
    assert route['steps'] and route['minimality_proven'] is False and route['replay']['goal_reached'] is True
    assert result['dataset']['entry'] is None, 'a witness is not a selected task'
    assert result['routes'] == [], 'routes[] stays the per-method list of exact results'
    assert result['adaptive_gate']['pass'] is None
    assert result['evidence_summary']['hard_choke_point_count'] is None
    assert result['ground_truth_status'] == 'inconclusive' and result['choke_points'] == []
    assert 'unreachable' not in result['analysis_level']
    assert json.loads((out / 'result.json').read_text(encoding='utf-8'))['verified_route']['steps']


def test_without_any_replayed_route_the_result_is_a_scalable_summary(tmp_path, monkeypatch):
    starve_workflow(monkeypatch)
    real = sel.bounded_action_paths
    monkeypatch.setattr(sel, 'bounded_action_paths', lambda env, **kw: {**real(env, **kw), 'paths': []})
    result, _ = run(tmp_path, connected=True)
    jsonschema.validate(result, SCHEMA)
    assert result['evidence_level'] == 'scalable_summary' and result.get('verified_route') is None
    assert result['graph_summary']['nodes'] > 0 and result['analysis_level'] == 'inconclusive'


def test_a_complete_unreachable_search_is_exact_and_has_no_route(tmp_path):
    result, _ = run(tmp_path, connected=False)
    jsonschema.validate(result, SCHEMA)
    assert result['evidence_level'] == 'exact' and result.get('verified_route') is None


def test_result_coverage_has_three_separate_tiers(tmp_path, monkeypatch):
    starve_workflow(monkeypatch)
    result, _ = run(tmp_path, connected=True)
    cov = result['coverage']
    assert set(cov) == {'selected_task', 'shortlist', 'universe'}
    assert cov['selected_task']['selected'] is False
    assert cov['selected_task']['evidence_level'] == 'verified_path_partial'
    assert cov['selected_task']['gate'] is None and cov['selected_task']['choke_points'] == 'unknown'
    assert cov['shortlist']['considered'] == result['task_selection']['candidate_pairs_considered']


def test_a_selected_exact_task_reports_exact_coverage():
    from rladpath.experiment_v2 import auto_analysis
    result = {'analysis_level': 'path_and_choke_point', 'ground_truth_status': 'complete', 'choke_points': [],
              'adaptive_gate': {'pass': False}, 'dataset': {'entry': 'E', 'target': 'T'}, 'task_status': 'selected'}
    receipt = {'coverage': {'shortlist': {'considered': 2}, 'universe': {'pairs_generated': 9}}}
    cov = auto_analysis.result_coverage(result, receipt)
    assert cov['selected_task'] == {'selected': True, 'evidence_level': 'exact', 'gate': False,
                                    'choke_points': 'verified', 'route': 'exact'}
    assert cov['universe']['pairs_generated'] == 9


def test_history_row_reports_the_evidence_level_and_a_legacy_result_has_none(tmp_path, monkeypatch):
    from test_no_task_truthful_contract import history_row
    new = {'analysis_level': 'inconclusive', 'evidence_level': 'verified_path_partial', 'choke_points': [],
           'methods': {}, 'task_status': 'not_selected', 'dataset': {'dataset_id': 'UP_x'},
           'diagnostic_candidate': {'entry': 'E'}}
    assert history_row(tmp_path, monkeypatch, new)['evidenceLevel'] == 'verified_path_partial'
    legacy = {'analysis_level': 'path_and_choke_point', 'choke_points': [], 'methods': {},
              'dataset': {'dataset_id': 'UP_x', 'entry': 'E', 'entry_name': 'e', 'target': 'T', 'target_name': 't'},
              'task_selection': {'selected': {'entry': 'E'}}}
    row = history_row(tmp_path / 'legacy', monkeypatch, legacy)
    assert row['evidenceLevel'] is None and row['entry'] == 'E'
