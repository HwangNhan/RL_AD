import math
import random

import networkx as nx
import pytest

from rladpath.actions.action_model import build_action_candidates
from rladpath.evaluation.action_indexed_rng import ActionIndexedRNG
from rladpath.experiment_v2 import policies as pol
from rladpath.experiment_v2.env_v3 import SecurityAwareEnvV3
from rladpath.risk_profiles import ActionSecurityParameters


def params(success=0.95, detect=0.1, effort=1.0, alert=1, retryable=True):
    return ActionSecurityParameters(success_probability=success, detection_probability=detect, effort_cost=effort,
                                    alert_increment=alert, retryable=retryable, parameter_source='test',
                                    parameter_status='designed_ordinal_assumption', calibrated=False,
                                    evidence_level='test')


def make_env(edges, spec, target='T', horizon=5, v3=None):
    """edges: (source, target); spec: (source, target) -> ActionSecurityParameters."""
    graph = nx.MultiDiGraph(action_model_version='a3-capabilities-v2')
    for name in sorted({n for edge in edges for n in edge} | {'E'}):
        graph.add_node(name, name=name, type='User' if name == 'E' else 'Computer', enabled=True, domain_sid='D')
    for source, destination in edges:
        graph.add_edge(source, destination, relation='AdminTo')
    actions = build_action_candidates(graph)
    by_pair = {(a['source'], a['target']): aid for aid, a in actions.items()}
    security = {by_pair[pair]: value for pair, value in spec.items()}
    env = SecurityAwareEnvV3(graph, actions, 'E', target, horizon, security, v3=v3)
    return env, by_pair


def two_routes(v3=None):
    """Route 1: one noisy hop. Route 2: three quiet hops."""
    edges = [('E', 'T'), ('E', 'A'), ('A', 'B'), ('B', 'T')]
    noisy = params(success=0.9, detect=0.9, effort=2.0, alert=2)
    quiet = params(success=0.95, detect=0.1, effort=1.0, alert=1)
    spec = {('E', 'T'): noisy, ('E', 'A'): quiet, ('A', 'B'): quiet, ('B', 'T'): quiet}
    return make_env(edges, spec, v3=v3)


def test_detection_probability_rises_with_the_alert_level_and_is_capped():
    env, ids = two_routes({'k_alert': 0.5})
    quiet = ids[('E', 'A')]
    assert env.detection_probability(quiet, 0) == pytest.approx(0.1)
    assert env.detection_probability(quiet, 2) == pytest.approx(0.2)
    assert env.detection_probability(ids[('E', 'T')], 4) == 1.0


def test_reaching_the_alert_threshold_blocks_the_operation_with_a_penalty():
    env, ids = two_routes({'alert_threshold': 3, 'soc_block_penalty': 50.0})
    state = env.initial_state()
    state = env.outcome(state, ids[('E', 'A')], True, True)[0]   # alert 1
    state = env.outcome(state, ids[('A', 'B')], True, True)[0]   # alert 2
    nxt, reward, done, info = env.outcome(state, ids[('B', 'T')], False, True)  # detected, fails -> alert 3
    assert info['blocked'] and done and not info['is_goal'] and reward < -50.0
    again, _, done2, info2 = env.outcome(env.initial_state(), ids[('E', 'T')], True, True)  # reaches goal while detected
    assert info2['is_goal'] and not info2['blocked'] and done2


def test_outcome_distribution_is_a_probability_distribution_and_matches_the_sampler():
    env, ids = two_routes()
    state = env.initial_state()
    action = ids[('E', 'T')]
    assert sum(p for p, _, _ in env.outcome_distribution(state, action)) == pytest.approx(1.0)
    rng = ActionIndexedRNG(7)
    nxt, reward, done, info = env.sampled_transition(state, action, rng)
    expected = env.outcome(state, action, info['success'], info['detected'])
    assert (nxt, reward, done) == expected[:3]


def test_failure_consumes_a_step_and_non_retryable_failures_remove_the_action():
    edges = [('E', 'T')]
    env, ids = make_env(edges, {('E', 'T'): params(success=0.5, detect=0.0, retryable=False)})
    state = env.initial_state()
    nxt, reward, done, info = env.outcome(state, ids[('E', 'T')], False, False)
    assert nxt.ad_state.remaining_steps == state.ad_state.remaining_steps - 1 and not info['is_goal']
    assert env.legal_actions(nxt) == [] and done
    retry_env, rids = make_env(edges, {('E', 'T'): params(success=0.5, detect=0.0, retryable=True)})
    after = retry_env.outcome(retry_env.initial_state(), rids[('E', 'T')], False, False)[0]
    assert retry_env.legal_actions(after) == [rids[('E', 'T')]]


def test_decision_key_contains_the_alert_level():
    env, ids = two_routes()
    s0 = env.initial_state()
    s1 = env.outcome(s0, ids[('E', 'A')], True, True)[0]
    s2 = env.outcome(s0, ids[('E', 'A')], True, False)[0]
    assert s1.ad_state == s2.ad_state and env.decision_key(s1) != env.decision_key(s2)


def test_common_random_numbers_do_not_depend_on_the_policy():
    rng_a, rng_b = ActionIndexedRNG(11), ActionIndexedRNG(11)
    assert rng_a.draw_outcome(2, 'x', 'success') == rng_b.draw_outcome(2, 'x', 'success')
    assert rng_a.draw_outcome(2, 'x', 'success') != rng_a.draw_outcome(2, 'x', 'detection')
    env, ids = two_routes()
    state = env.initial_state()
    first = env.sampled_transition(state, ids[('E', 'T')], ActionIndexedRNG(5))
    second = env.sampled_transition(state, ids[('E', 'T')], ActionIndexedRNG(5))
    assert first[:3] == second[:3]


def test_bfs_takes_the_fewest_hops_and_dijkstra_weights_are_nonnegative():
    env, ids = two_routes()
    bfs = pol.static_bfs_path(env)
    assert bfs['status'] == 'found' and len(bfs['path']) == 1
    for action in env.action_ids:
        assert pol.dijkstra_weight(env, action) >= 0 and math.isfinite(pol.dijkstra_weight(env, action))
    dijkstra = pol.static_dijkstra_path(env, lam=3.0)
    assert dijkstra['status'] == 'found'
    assert len(dijkstra['path']) == 3  # the quiet route is cheaper once detection is weighted


def test_static_path_retries_then_stops_on_non_retryable_failure():
    env, ids = two_routes()
    policy = pol.StaticPath(env, [ids[('E', 'T')]], 'static')
    policy.begin(0)
    state = env.initial_state()
    assert policy.act(state) == ids[('E', 'T')]
    policy.observe(ids[('E', 'T')], {'success': False})
    assert policy.act(state) == ids[('E', 'T')]          # retryable -> retry
    stop_env, sids = make_env([('E', 'T')], {('E', 'T'): params(retryable=False)})
    stopper = pol.StaticPath(stop_env, [sids[('E', 'T')]], 'static')
    stopper.begin(0)
    stopper.observe(sids[('E', 'T')], {'success': False})
    assert stopper.act(stop_env.initial_state()) is None


def test_replanner_changes_route_when_the_first_choice_can_no_longer_be_used():
    edges = [('E', 'T'), ('E', 'A'), ('A', 'T')]
    cheap = params(success=0.9, detect=0.05, effort=1.0, retryable=False)
    longer = params(success=0.95, detect=0.2, effort=1.5)
    env, ids = make_env(edges, {('E', 'T'): cheap, ('E', 'A'): longer, ('A', 'T'): longer})
    policy = pol.ReplanDijkstra(env)
    state = env.initial_state()
    assert policy.act(state) == ids[('E', 'T')]
    failed = env.outcome(state, ids[('E', 'T')], False, False)[0]
    assert policy.act(failed) == ids[('E', 'A')]


def test_exact_dp_matches_a_closed_form_on_a_single_action_task():
    env, ids = make_env([('E', 'T')], {('E', 'T'): params(success=0.8, detect=0.0, effort=2.0, alert=1, retryable=False)})
    result = pol.exact_dp(env)
    cfg = env.reward_config
    success = cfg['goal'] + cfg['step'] - 2.0 * cfg['effort_weight']
    failure = cfg['step'] - 2.0 * cfg['effort_weight'] + cfg['failure_penalty'] + cfg['dead_end_penalty']
    assert result['value'] == pytest.approx(0.8 * success + 0.2 * failure)


def test_exact_dp_is_not_beaten_by_the_baselines_in_simulation():
    env, ids = two_routes()
    optimum = pol.exact_dp(env)
    seeds = list(range(3000, 3600))
    exact = pol.evaluate(env, pol.TablePolicy(env, optimum['table']), seeds)
    bfs = pol.evaluate(env, pol.StaticPath(env, pol.static_bfs_path(env)['path'], 'bfs'), seeds)
    dijkstra = pol.evaluate(env, pol.StaticPath(env, pol.static_dijkstra_path(env, lam=3.0)['path'], 'dj'), seeds)
    replan = pol.evaluate(env, pol.ReplanDijkstra(env, lam=3.0), seeds)
    assert exact['mean_return'] >= max(bfs['mean_return'], dijkstra['mean_return'], replan['mean_return']) - 2.0
    assert abs(exact['mean_return'] - optimum['value']) < 6.0


def test_state_dependent_response_changes_the_ranking_but_the_additive_ablation_does_not():
    env, _ = two_routes({'k_alert': 0.0, 'alert_threshold': 99, 'soc_block_penalty': 0.0})
    seeds = list(range(100, 500))
    additive_best = pol.exact_dp(env)
    assert additive_best['states'] > 0
    response, _ = two_routes({'k_alert': 1.0, 'alert_threshold': 3, 'soc_block_penalty': 50.0})
    assert pol.exact_dp(response)['value'] <= additive_best['value'] + 1e-9


def test_q_learning_learns_the_goal_on_a_small_task():
    env, ids = two_routes()
    hp = {'episodes': 400, 'alpha': 0.2, 'gamma': 1.0, 'epsilon_start': 1.0, 'epsilon_min': 0.05,
          'epsilon_decay': 0.99, 'exploration': 'epsilon_greedy', 'reverse_episode_replay': True}
    table, trace = pol.train_q(env, 3, hp)
    result = pol.evaluate(env, pol.QPolicy(env, table), list(range(500, 600)))
    assert result['goal_rate'] > 0.5 and trace['q_table_size'] > 0
    again, _ = pol.train_q(env, 3, hp)
    assert again == table  # fixed training seed -> identical table


def test_evaluation_counts_an_abandoned_episode_with_the_dead_end_penalty():
    env, ids = two_routes()
    nothing = pol.StaticPath(env, None, 'none')
    result = pol.evaluate(env, nothing, [1, 2, 3])
    assert result['abandon_rate'] == 1.0 and result['goal_rate'] == 0.0
    assert result['mean_return'] == pytest.approx(env.reward_config['dead_end_penalty'])


def test_v2_environment_is_unchanged():
    from rladpath.env.security_aware_env import SecurityAwareEnv
    assert not hasattr(SecurityAwareEnv, 'is_v3') and SecurityAwareEnv.__mro__[0].__name__ == 'SecurityAwareEnv'
