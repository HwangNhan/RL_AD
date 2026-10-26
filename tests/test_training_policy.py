"""The training policy table: who may run Q-learning in the unified flow, and who may not.

| case                                   | behaviour                                       |
|----------------------------------------|-------------------------------------------------|
| synthetic/ADSynth + adaptive gate pass | train + full method comparison                   |
| synthetic/ADSynth + gate fail          | path + choke point only, no official W/T/L       |
| A3 real lab                            | path/choke only, never trains in the unified flow |
| unreachable / inconclusive             | never trains                                      |

Enforcement lives in the backend, not the frontend: a caller cannot ask for training.
"""
import pytest

from rladpath.experiment_v2 import unified_v22 as u
from rladpath.experiment_v2.fixtures_v22 import alert_switch, build_graph

DOMAIN = 'S-1-5-21-31-41-51'
DA, LOW, MID = f'{DOMAIN}-512', f'{DOMAIN}-1104', f'{DOMAIN}-1105'
SYNTHETIC = {'dataset_id': 'UP_synthetic', 'stage': 'AD_SNAPSHOT'}
A3 = {'dataset_id': 'A3_REAL_V2_ACL_ABUSE', 'stage': 'A3', 'empirical': True,
      'training_role': 'empirical_validation', 'evidence_class': 'real_lab'}


def single_route():
    nodes = {LOW: 'User', MID: 'User', DA: 'Group'}
    edges = [(LOW, MID, 'ACLCapability', 'GenericAll'), (MID, DA, 'ACLCapability', 'GenericAll')]
    return build_graph(nodes, edges)


def request(entry=LOW, target=DA, **overrides):
    return {'entry': entry, 'target': target, 'goalMode': 'OBJECT_CONTROL', 'horizon': 6,
            'datasetId': 'UP_synthetic', **overrides}


# ------------------------------------------------------------------------------------------------ policy helper


def test_the_policy_refuses_training_for_an_a3_real_lab_dataset():
    policy = u.training_policy(A3, {'a': {'type': 'CONTROL_OBJECT'}})
    assert policy['may_train'] is False
    assert policy['not_trained_reason'] == 'empirical_validation_dataset'


def test_the_policy_refuses_training_when_the_action_catalog_is_empty():
    policy = u.training_policy(SYNTHETIC, {})
    assert policy['may_train'] is False
    assert policy['not_trained_reason'] == 'empty_action_catalog'


def test_the_policy_allows_training_for_a_synthetic_dataset():
    policy = u.training_policy(SYNTHETIC, {'a': {'type': 'CONTROL_OBJECT'}})
    assert policy['may_train'] is True
    assert policy['not_trained_reason'] is None


# ------------------------------------------------------------------------------------------------ analyze()


def test_a_single_route_task_is_not_eligible_and_carries_no_methods_or_win_table():
    graph, actions = single_route()
    result = u.analyze(request(), graph, actions, SYNTHETIC)
    assert result['analysis_level'] == 'path_and_choke_point'
    assert result['comparison_status'] == 'not_eligible'
    assert result['methods'] == {}
    assert 'win_tie_loss' not in result
    assert result['adaptive_gate']['pass'] is False
    assert result['routes'], 'the attack route must still be reported'
    assert result['training_summary']['trained'] is False
    assert result['training_summary']['not_trained_reason'] == 'adaptive_gate_not_passed'
    # evidence that needs no training is still produced
    assert 'risk_matrix' in result and 'remediation_analysis' in result


def test_an_a3_real_lab_dataset_is_analysed_but_never_trained():
    graph, actions = single_route()
    result = u.analyze(request(datasetId='A3_REAL_V2_ACL_ABUSE'), graph, actions, A3)
    assert result['analysis_level'] == 'path_and_choke_point'
    assert result['comparison_status'] == 'not_eligible'
    assert result['methods'] == {}
    assert 'win_tie_loss' not in result
    assert result['training_summary'] == {'trained': False, 'not_trained_reason': 'empirical_validation_dataset'}
    assert result['choke_points'], 'A3 must still get its path/choke-point analysis'


def test_an_a3_dataset_never_trains_even_when_the_adaptive_gate_would_pass(monkeypatch):
    """The dataset policy is checked independently of the gate, so a gate change cannot start training on A3."""
    fixture = alert_switch()
    called = {'n': 0}

    def forbidden(*args, **kwargs):
        called['n'] += 1
        raise AssertionError('run_methods must never be reached for an A3 dataset')
    monkeypatch.setattr(u, 'run_methods', forbidden)
    result = u.analyze({'entry': fixture['entry'], 'target': fixture['target'], 'goalMode': 'OBJECT_CONTROL',
                        'horizon': fixture['horizon'], 'datasetId': 'A3_REAL_V2_ACL_ABUSE'},
                       fixture['graph'], fixture['actions'], A3)
    assert called['n'] == 0
    assert result['analysis_level'] == 'path_and_choke_point'
    assert result['comparison_status'] == 'not_eligible'
    assert result['training_summary']['not_trained_reason'] == 'empirical_validation_dataset'
    assert result['adaptive_gate']['pass'] is True, 'the gate verdict is still reported honestly'


def test_a_synthetic_adaptive_task_still_trains_and_compares():
    fixture = alert_switch()
    result = u.analyze({'entry': fixture['entry'], 'target': fixture['target'], 'goalMode': 'OBJECT_CONTROL',
                        'horizon': fixture['horizon'], 'datasetId': 'UP_synthetic'},
                       fixture['graph'], fixture['actions'], SYNTHETIC)
    assert result['analysis_level'] == 'adaptive_comparison'
    assert result['comparison_status'] == 'eligible'
    assert set(result['methods']) >= {'q_learning', 'bfs', 'dijkstra'}
    assert result['win_tie_loss']
    assert result['training_summary']['trained'] is True


@pytest.mark.parametrize('level', ['unreachable', 'inconclusive'])
def test_a_terminal_search_outcome_never_trains(level, monkeypatch):
    from rladpath.evaluation import choke_point_ground_truth as gt
    graph, actions = single_route()
    if level == 'inconclusive':
        monkeypatch.setattr(gt, 'DEFAULT_LIMITS', {**gt.DEFAULT_LIMITS, 'max_states': 0})
    else:
        graph.remove_edge(MID, DA)
        for action_id, action in list(actions.items()):
            if action['source'] == MID and action['target'] == DA:
                del actions[action_id]

    def forbidden(*args, **kwargs):
        raise AssertionError('run_methods must never be reached for a terminal search outcome')
    monkeypatch.setattr(u, 'run_methods', forbidden)
    result = u.analyze(request(), graph, actions, SYNTHETIC)
    assert result['analysis_level'] == level
    assert result['methods'] == {}
    assert 'win_tie_loss' not in result
