"""RL_ADPATH_V2_2_UNIFIED pipeline: exact evidence plus claim-scoped method comparison."""
import json
from pathlib import Path

import jsonschema
import pytest

from rladpath.actions.action_model import build_action_candidates
from rladpath.experiment_v2 import unified_v22 as u
from rladpath.experiment_v2.fixtures_v22 import alert_switch
from rladpath.experiment_v2.online import AnalysisError
from test_experiment_v2 import make_env, params

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / 'schemas/v22_unified_result.schema.json').read_text(encoding='utf-8'))


def small_chain():
    """E -> A -> T, two AdminTo actions, one route: no policy switch, so the gate cannot pass."""
    env, _ = make_env([('E', 'A'), ('A', 'T')], {('E', 'A'): params(), ('A', 'T'): params()})
    return env.G, env.actions_dict


def disconnected():
    """E, A and T all exist; only E->A is connected, so T is unreachable (not merely absent)."""
    graph, actions = small_chain()
    graph.remove_edge('A', 'T')
    for action_id, action in list(actions.items()):
        if action['source'] == 'A' and action['target'] == 'T':
            del actions[action_id]
    return graph, actions


def request(entry='E', target='T', **overrides):
    return {'entry': entry, 'target': target, 'goalMode': 'OBJECT_CONTROL', 'horizon': 5, 'datasetId': 'fixture', **overrides}


def validate(result):
    jsonschema.validate(result, SCHEMA)
    return result


def test_single_route_task_is_path_and_choke_point_with_no_winner_and_a_verified_choke_point():
    graph, actions = small_chain()
    result = u.analyze(request(), graph, actions, {'dataset_id': 'fixture'})
    validate(result)
    assert result['contract_version'] == 'RL_ADPATH_V2_2_UNIFIED'
    assert result['analysis_level'] == 'path_and_choke_point'
    # The gate did not pass, so nothing may be trained and no method comparison may exist: the route and the
    # choke-point evidence are still produced, because neither needs training.
    assert result['comparison_status'] == 'not_eligible'
    assert result['adaptive_gate']['pass'] is False and result['adaptive_gate']['uses_q_table_or_outcomes'] is False
    assert result['methods'] == {}
    assert 'win_tie_loss' not in result
    assert result['training_summary'] == {'trained': False, 'not_trained_reason': 'adaptive_gate_not_passed'}
    assert result['routes'] and {route['method'] for route in result['routes']} == {'bfs'}
    assert result['risk_matrix'] and result['remediation_analysis']['top_candidates']
    assert result['ground_truth_status'] == 'complete'
    choke = result['choke_points']
    assert len(choke) == 1
    assert choke[0]['label'] == 'hard_terminal_transition'
    assert choke[0]['identity']['source_name'] == 'A' and choke[0]['identity']['target_name'] == 'T'
    assert choke[0]['coverage'] == 1.0
    assert choke[0]['counterfactual']['status'] == 'complete_unreachable'
    assert choke[0]['replay_evidence']['all_paths_replayed'] is True
    assert choke[0]['replay_evidence']['source_graph_unchanged'] is True


def test_target_is_reported_unreachable_only_after_search_completes():
    graph, actions = disconnected()
    result = u.analyze(request(), graph, actions, {'dataset_id': 'fixture'})
    validate(result)
    assert result['analysis_level'] == 'unreachable'
    assert result['ground_truth_status'] == 'complete'
    assert result['comparison_status'] == 'not_run'
    assert result['routes'] == [] and result['choke_points'] == []
    assert 'không có đường' in result['adaptive_gate']['reasons'][0]


def test_an_exhausted_search_budget_is_inconclusive_never_unreachable(monkeypatch):
    from rladpath.evaluation import choke_point_ground_truth as gt
    graph, actions = small_chain()
    monkeypatch.setattr(gt, 'DEFAULT_LIMITS', {**gt.DEFAULT_LIMITS, 'max_states': 1})
    result = u.analyze(request(), graph, actions, {'dataset_id': 'fixture'})
    validate(result)
    assert result['analysis_level'] == 'inconclusive'
    assert result['ground_truth_status'] == 'inconclusive'
    assert result['comparison_status'] == 'inconclusive'
    assert result['analysis_level'] != 'unreachable'
    assert result['choke_points'] == []  # never guessed "no choke point" from an incomplete search


def test_two_routes_with_a_policy_switch_is_adaptive_comparison_with_all_three_methods_and_a_win_table():
    fixture = alert_switch()
    result = u.analyze(request(entry=fixture['entry'], target=fixture['target'], horizon=fixture['horizon']),
                       fixture['graph'], fixture['actions'], {'dataset_id': 'fixture'})
    validate(result)
    assert result['analysis_level'] == 'adaptive_comparison'
    assert result['comparison_status'] == 'eligible'
    assert result['adaptive_gate']['pass'] is True
    assert result['adaptive_gate']['uses_q_table_or_outcomes'] is False
    assert set(result['methods']) >= {'q_learning', 'bfs', 'dijkstra'}
    assert result['methods']['exact_dp']['role'] == 'oracle'
    assert result['methods']['q_learning']['role'] == 'learner'
    assert result['methods']['bfs']['objective'] == 'minimize_hop_count'
    assert result['methods']['dijkstra']['objective'] == 'minimize_static_additive_cost'
    assert result['methods']['exact_dp']['objective'] == 'upper_bound_not_a_baseline'
    for method in ('bfs', 'dijkstra', 'q_learning', 'exact_dp'):
        assert result['methods'][method]['replay_valid'] is True
        assert result['methods'][method]['evaluator'] == 'exact_expectation_same_environment'
    assert all(row['win'] == row['seeds'] for row in result['win_tie_loss'].values())
    assert result['methods']['q_learning']['qOverDp'] >= 0.95


def test_a3_acl_task_verifies_a_real_internal_choke_point_and_does_not_claim_a_winner_with_one_route():
    """Real A3 ACL-abuse SharpHound data, no synthetic surgery. The single minimal route in this snapshot realizes the
    ACL abuse as an already-applied group membership (MemberOf), so the verified internal choke point is that
    membership dependency, not the ADD_MEMBER action id (which exists in the catalog but is not on the minimal
    route found here) -- the pipeline reports what it actually finds, not a fixed expected capability name."""
    cfg_path = ROOT / 'configs/datasets/A3_REAL_V2_ACL_ABUSE.yaml'
    if not cfg_path.is_file():
        pytest.skip('A3_REAL_V2_ACL_ABUSE dataset config is absent (artifact reset); see RESET_NOTE.md')
    config, graph, actions = u.load_graph(cfg_path, ROOT)
    entry, domain = 'S-1-5-21-1466586123-1960960237-480500863-1139', 'S-1-5-21-1466586123-1960960237-480500863'
    assert any(a['type'] == 'ADD_MEMBER' and a['source'] == entry for a in actions.values())  # backing artifact present
    result = u.analyze({'entry': entry, 'target': domain, 'goalMode': 'REPLICATION_REACHED', 'horizon': 10,
                        'datasetId': 'A3_REAL_V2_ACL_ABUSE'}, graph, actions, config)
    validate(result)
    assert result['analysis_level'] == 'path_and_choke_point'
    assert result['comparison_status'] == 'not_eligible'
    assert 'win_tie_loss' not in result
    hard = [c for c in result['choke_points'] if c['label'] in ('hard_internal_choke_point', 'hard_terminal_transition')]
    assert hard and all(c['ground_truth_status'] == 'complete' for c in hard)
    assert any(c['label'] == 'hard_internal_choke_point' and c['identity']['source_name'] != 'ENTRY' for c in hard)


def test_a_hard_choke_point_is_never_declared_when_the_counterfactual_did_not_complete(monkeypatch):
    from rladpath.evaluation import choke_point_ground_truth as gt
    graph, actions = small_chain()
    real_enumerate = gt.enumerate_minimal_paths
    calls = {'n': 0}

    def flaky(env, limits=None, use_slice=True):
        calls['n'] += 1
        # calls 1-2 are the overall reachability search and label_task's own base enumeration; both must succeed
        # so there is a candidate to label. Only the counterfactual re-enumeration (call 3+) is made to fail.
        if calls['n'] > 2:
            return {'status': 'inconclusive_timeout', 'paths': [], 'counters': {}, 'raw_path_count': 0,
                    'replay_failures': 0, 'slice_action_count': 0}
        return real_enumerate(env, limits, use_slice)
    monkeypatch.setattr(gt, 'enumerate_minimal_paths', flaky)
    result = u.analyze(request(), graph, actions, {'dataset_id': 'fixture'})
    assert result['choke_points'][0]['label'] == 'inconclusive'
    assert result['choke_points'][0]['ground_truth_status'] == 'inconclusive'


def test_graph_and_action_catalog_are_unchanged_after_counterfactual_removal():
    graph, actions = small_chain()
    graph_edges_before, actions_before = graph.number_of_edges(), dict(actions)
    u.analyze(request(), graph, actions, {'dataset_id': 'fixture'})
    assert graph.number_of_edges() == graph_edges_before
    assert actions == actions_before


def test_bad_goal_mode_and_same_entry_target_are_rejected_before_any_search():
    graph, actions = small_chain()
    with pytest.raises(AnalysisError) as error:
        u.analyze(request(goalMode='NOT_A_MODE'), graph, actions, {'dataset_id': 'fixture'})
    assert error.value.code == 'bad_goal_mode'
    with pytest.raises(AnalysisError) as error:
        u.analyze(request(entry='E', target='E'), graph, actions, {'dataset_id': 'fixture'})
    assert error.value.code == 'bad_endpoints'


def test_frozen_configuration_is_verified_and_a_tampered_freeze_is_refused(monkeypatch):
    integrity, qf, seeds = u.verify_frozen()
    assert integrity['risk_frozen'] is True and integrity['q_frozen'] is True
    assert seeds and qf['candidate'] == 'C'

    def tampered():
        raise ValueError('V2.2 risk freeze violated: risk_table')
    monkeypatch.setattr(u.freeze_v22, 'verify_freeze', tampered)
    with pytest.raises(AnalysisError) as error:
        u.verify_frozen()
    assert error.value.code == 'frozen_config_violated' and error.value.http == 409
