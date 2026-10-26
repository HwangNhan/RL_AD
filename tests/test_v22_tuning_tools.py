import inspect

import pytest

from rladpath.experiment_v2 import pilot_v22 as pilot
from rladpath.experiment_v2 import tuning_v22 as tu

AMENDMENT = {'gate': {'min_seeds_passing': 4, 'min_q_over_dp': 0.95, 'min_weighted_switch_accuracy': 0.90,
                      'max_wrong_switch_occupancy': 0.05, 'max_invalid_actions': 0, 'max_fallback_occupancy_mass': 0.02,
                      'max_fallback_value_impact_ratio': 0.005}}


def seed(**over):
    base = {'nominal_replay': {'valid': True, 'goal': True}, 'goal_probability_q': 0.9, 'q_over_dp': 0.97, 'q_minus_static': 5.0,
            'q_minus_bfs': 5.0, 'q_minus_replan': 2.0, 'dp_regret': 2.0, 'switch_accuracy_weighted': 0.97,
            'switch_accuracy_unweighted': 0.6, 'max_wrong_switch_occupancy': 0.01, 'invalid_actions': 0,
            'fallback_occupancy_mass': 0.005, 'fallback_state_count': 40, 'fallback_impact_over_abs_dp': 0.001}
    return {**base, **over}


# ---- locked files
def test_locked_file_detects_edits_and_is_never_rewritten(tmp_path):
    path = tmp_path / 'a.yaml'
    digest = tu.lock_file(path, {'x': 1, 'gate': {'a': 2}})
    assert tu.load_locked(path)['sha256'] == digest
    with pytest.raises(FileExistsError):
        tu.lock_file(path, {'x': 2})
    path.write_text(path.read_text(encoding='utf-8').replace('x: 1', 'x: 9'), encoding='utf-8')
    with pytest.raises(ValueError, match='hash'):
        tu.load_locked(path)


# ---- fallback audit: deterministic, no oracle
def test_fallback_is_deterministic_and_reads_no_oracle():
    source = inspect.getsource(pilot.q_chooser)
    assert 'random' not in source and 'dp' not in source.lower() and 'ground' not in source.lower()
    assert 'sorted(legal)[0]' in source                      # first legal action by id
    assert 'dp_chooser' not in inspect.signature(pilot.q_chooser).parameters


def test_fallback_choice_is_identical_on_repeated_calls():
    from rladpath.experiment_v2 import fixtures_v22 as fx, v22
    cfg = v22.read_config()
    table, p_max = v22.load_table22(v22.ROOT / cfg['data']['action_table'])
    f = fx.alert_switch()
    env = v22.make_env22(cfg, table, p_max, f['graph'], f['actions'], {'entry': 'C0', 'target': 'T', 'horizon': 8})
    counter = {'fallback_states': set()}
    choose = pilot.q_chooser(env, {}, counter)
    state = env.initial_state()
    assert {choose(state) for _ in range(20)} == {sorted(env.legal_actions(state))[0]}


# ---- gate
def test_amended_gate_passes_a_good_cluster_and_keeps_unweighted_accuracy_informational():
    result = tu.cluster_gate([seed() for _ in range(5)], AMENDMENT)
    assert result['pass'] and result['means']['switch_accuracy_unweighted'] == pytest.approx(0.6)


def test_q_over_dp_rule_needs_four_of_five_seeds_even_when_the_mean_is_high():
    seeds = [seed(q_over_dp=0.99)] * 3 + [seed(q_over_dp=0.94)] * 2           # mean 0.97, only 3/5 seeds >= 0.95
    result = tu.cluster_gate(seeds, AMENDMENT)
    assert result['checks']['mean_q_over_dp'] and not result['checks']['seeds_q_over_dp'] and not result['pass']


@pytest.mark.parametrize('field, value, check', [
    ('max_wrong_switch_occupancy', 0.05, 'no_wrong_switch_with_occupancy'),
    ('invalid_actions', 1, 'invalid_actions'),
    ('fallback_occupancy_mass', 0.021, 'fallback_occupancy_mass'),
    ('fallback_impact_over_abs_dp', 0.006, 'fallback_value_impact'),
    ('switch_accuracy_weighted', 0.85, 'occupancy_weighted_switch_accuracy')])
def test_each_amendment_condition_can_fail_on_its_own(field, value, check):
    seeds = [seed(**{field: value}) for _ in range(5)]
    result = tu.cluster_gate(seeds, AMENDMENT)
    assert not result['checks'][check] and not result['pass']


def test_fallback_count_alone_no_longer_fails():
    assert tu.cluster_gate([seed(fallback_state_count=500) for _ in range(5)], AMENDMENT)['pass']


# ---- selection
def cluster(q_over_dp, accuracy=0.95, mass=0.01, win=5.0):
    return {'gate': {'means': {'q_over_dp': q_over_dp, 'switch_accuracy_weighted': accuracy, 'fallback_occupancy_mass': mass,
                               'q_minus_static': win}}}


def test_selection_order_and_it_ignores_the_dijkstra_gap():
    candidates = {
        'A': {'episodes': 3000, 'clusters': [cluster(0.96), cluster(0.97)]},
        'B': {'episodes': 6000, 'clusters': [cluster(0.98), cluster(0.97)]},                        # best minimum Q/DP
        'C': {'episodes': 10000, 'clusters': [cluster(0.98, win=99.0), cluster(0.97, win=99.0)]},   # same score, bigger gap, more episodes
        'D': {'episodes': 6000, 'clusters': [cluster(0.98, accuracy=0.99), cluster(0.97, accuracy=0.99)]}}
    winner, scores = tu.select(candidates)
    assert winner == 'D'                                       # tie on rule 1 broken by rule 2
    del candidates['D']
    assert tu.select(candidates)[0] == 'B'                     # tie on rules 1-3 broken by fewer episodes, not by the gap
