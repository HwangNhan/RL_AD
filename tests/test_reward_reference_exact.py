"""reward_reference_exact: the faster exact DP / evaluator must give the locked solver's values on every fixture.

Compared against `adaptive_gate.solve_with_action_values` (locked) and `scripts/reward_reference_pilot.exact` on synthetic graphs
small enough for both, horizons 1-5, and against hand-computed values on hand-made graphs. Values are compared UNROUNDED:
DP tables must be identical (==, the same float expression is evaluated in the same order); policy values within 1e-9.
"""
import sys
from pathlib import Path
from time import perf_counter

import pytest

from rladpath.actions import scaled_catalog as sc
from rladpath.env import legal_cache as lc
from rladpath.env import membership_index as mi
from rladpath.env import reward_reference as rr
from rladpath.env import reward_reference_exact as rx
from rladpath.experiment_v2 import adaptive_gate as ag
from rladpath.experiment_v2 import pilot_v22 as pilot
from rladpath.experiment_v2.fixtures_v22 import build_graph
from test_legal_cache import CFG, P_MAX, TABLE, states, tasks

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from reward_reference_pilot import exact as pilot_exact  # noqa: E402

TOL = 1e-9
DOMAIN = 'S-1-5-21-9-9-9'
U, T, X, Y = f'{DOMAIN}-1001', f'{DOMAIN}-1002', f'{DOMAIN}-1003', f'{DOMAIN}-1004'


def envs(horizons=(1, 2, 3, 4, 5), seeds=range(6)):
    for seed in seeds:
        for graph, actions, task in tasks(seed):
            for horizon in horizons:
                env = rr.make_reference_env('base', CFG, TABLE, P_MAX, graph, actions, {**task, 'horizon': horizon})
                if env.actions_dict:
                    yield env


def hand_env(edges, horizon, nodes=None, target=T):
    nodes = nodes or {DOMAIN: 'Domain', U: 'User', T: 'User', X: 'User', Y: 'User'}
    graph, _ = build_graph(nodes, edges)
    graph.graph['action_model_version'] = 'a3-capabilities-v2'
    for _, data in graph.nodes(data=True):
        data['domain_sid'] = DOMAIN
        data['enabled'] = True
    for name in ('EXTERNAL_ATTACKER_SID', 'AUTHENTICATED_ATTACKER_SID'):
        graph.add_node(name, name=name, type='Virtual')
    task = {'entry': U, 'target': target, 'horizon': horizon, 'goal_mode': 'OBJECT_CONTROL'}
    return rr.make_reference_env('base', CFG, TABLE, P_MAX, graph, sc.build(graph), task)


def p_of(env, capability):
    return next(env.get_action_params(a).success_probability for a, row in env.actions_dict.items() if row['capability'] == capability)


# ---- building blocks ----------------------------------------------------------------------------------------------------
def test_successor_and_outcome_equal_the_environment():
    checked = 0
    for env in envs((2, 3, 4), range(8)):
        for state in states(env, limit=400):
            if env.is_goal(state) or state.ad_state.remaining_steps <= 0:
                continue
            elapsed = env.max_steps - state.ad_state.remaining_steps
            for action_id in env.legal_actions(state):
                assert rx.successor_ad(env.base_env, state.ad_state, action_id) == \
                    env.base_env.transition(state.ad_state, action_id, elapsed)[0]
                for _, success, detected in env.outcome_distribution(state, action_id):
                    nxt, reward, done, info = env.outcome(state, action_id, success, detected)
                    assert rx.outcome(env, state, action_id, success) == (nxt, reward, done, info['is_goal'])
                    checked += 1
    assert checked > 300


# ---- DP: identical to the locked solver ----------------------------------------------------------------------------------
def test_dp_table_is_identical_to_the_locked_solver_and_covers_the_cases():
    seen = dict(envs=0, states=0, last_step=0, ties=0, dead_end_outcomes=0, no_action_states=0, early_goal=0,
                last_step_goal=0, retry_states=0)
    for env in envs():
        old = ag.solve_with_action_values(env)
        new = rx.solve(env)
        assert new == old
        light = rx.solve(env, keep_values=False)
        assert {k: (r['best'], r['value']) for k, r in light.items()} == {k: (r['best'], r['value']) for k, r in old.items()}
        seen['envs'] += 1
        seen['states'] += len(old)
        for key, row in old.items():
            remaining = key[0][0]
            seen['last_step'] += remaining == 1
            seen['no_action_states'] += row['best'] is None
            if row['values']:
                best = row['value']
                seen['ties'] += sum(1 for v in row['values'].values() if v == best) > 1
        for state in states(env, limit=400):
            if env.is_goal(state) or state.ad_state.remaining_steps <= 0:
                continue
            retryable_failed = [a for a in state.failed_actions if env.get_action_params(a).retryable]
            seen['retry_states'] += any(a in env.legal_actions(state) for a in retryable_failed)
            for action_id in env.legal_actions(state):
                for _, success, _ in env.outcome_distribution(state, action_id):
                    _, _, done, info = env.outcome(state, action_id, success, False)
                    seen['dead_end_outcomes'] += info['dead_end']
                    if info['is_goal']:
                        seen['last_step_goal' if state.ad_state.remaining_steps == 1 else 'early_goal'] += 1
    assert all(count > 0 for count in seen.values()), seen


def test_dp_identical_inside_the_pilot_speedups():
    for env in envs((3, 4), range(3)):
        old = ag.solve_with_action_values(env)
        with lc.fast_legal_actions(), mi.fast_membership():
            assert rx.solve(env) == old


# ---- evaluator: same values as the pilot evaluator ------------------------------------------------------------------------
def test_evaluator_equals_pilot_evaluator_for_fixed_policies():
    compared = 0
    for env in envs((1, 2, 3, 4)):
        dp = rx.solve(env)
        smallest = lambda s, env=env: (sorted(env.legal_actions(s)) or [None])[0]  # noqa: E731
        largest = lambda s, env=env: (sorted(env.legal_actions(s)) or [None])[-1]  # noqa: E731
        for choose in (pilot.dp_chooser(env, dp), smallest, largest):
            new, old = rx.evaluate(env, choose), pilot_exact(env, choose)
            assert all(abs(a - b) <= TOL for a, b in zip(new, old)), (new, old)
            compared += 1
        value, goal, n = rx.evaluate(env, pilot.dp_chooser(env, dp))
        assert abs(value - dp[env.decision_key(env.initial_state())]['value']) <= TOL
        assert abs(value - (100.0 * goal - n)) <= TOL  # base profile identity: +100 per goal, -1 per action
    assert compared > 0


# ---- hand-computed fixtures -----------------------------------------------------------------------------------------------
def test_hand_retryable_success_failure_retry():
    edges = [(U, T, 'ACLCapability', 'GenericAll')]
    p = p_of(hand_env(edges, 1), 'GenericAll')
    expected = 0.0
    for horizon in (1, 2, 3, 4):  # V_h = p*99 + (1-p)*(-1 + V_{h-1}), V_0 = 0 (retry after a failure)
        expected = p * 99.0 + (1 - p) * (-1.0 + expected)
        env = hand_env(edges, horizon)
        assert abs(rx.solve(env)[env.decision_key(env.initial_state())]['value'] - expected) <= TOL
        value, goal, n = rx.evaluate(env, pilot.dp_chooser(env, rx.solve(env)))
        assert abs(goal - (1 - (1 - p) ** horizon)) <= TOL
        assert abs(value - expected) <= TOL


def test_hand_non_retryable_failure_is_a_dead_end():
    edges = [(U, T, 'ACLCapability', 'WriteDacl')]
    for horizon in (1, 2, 3):
        env = hand_env(edges, horizon)
        p = p_of(env, 'WriteDacl')
        assert abs(rx.solve(env)[env.decision_key(env.initial_state())]['value'] - (p * 99.0 + (1 - p) * -1.0)) <= TOL
        _, _, done, info = env.outcome(env.initial_state(), next(iter(env.actions_dict)), False, False)
        assert done and (info['terminal_reason'] == ('horizon' if horizon == 1 else 'dead_end'))


def test_hand_goal_at_the_last_step_of_a_two_step_path():
    edges = [(U, X, 'ACLCapability', 'GenericAll'), (X, T, 'ACLCapability', 'GenericAll')]
    env = hand_env(edges, 2)
    p = p_of(env, 'GenericAll')
    # first action: success -> one step left, Q1 = p*99 + (1-p)*(-1); failure -> retry with one step left but T unreachable
    q1 = p * 99.0 + (1 - p) * -1.0
    expected = p * (-1.0 + q1) + (1 - p) * (-1.0 + -1.0)
    assert abs(rx.solve(env)[env.decision_key(env.initial_state())]['value'] - expected) <= TOL
    assert rx.solve(env) == ag.solve_with_action_values(env)


def test_hand_co_optimal_actions_use_the_smallest_id():
    # two symmetric two-step routes U->X->T and U->Y->T: the first actions have the same value
    edges = [(U, X, 'ACLCapability', 'GenericAll'), (U, Y, 'ACLCapability', 'GenericAll'),
             (X, T, 'ACLCapability', 'GenericAll'), (Y, T, 'ACLCapability', 'GenericAll')]
    env = hand_env(edges, 2)
    row = rx.solve(env)[env.decision_key(env.initial_state())]
    assert len(row['values']) == 2 and len(set(row['values'].values())) == 1
    assert row['best'] == min(row['values'])
    assert row == ag.solve_with_action_values(env)[env.decision_key(env.initial_state())]


def test_hand_no_action_and_goal_at_start():
    env = hand_env([(X, T, 'ACLCapability', 'GenericAll')], 3)  # the entry has no outgoing capability
    table = rx.solve(env)
    assert table == ag.solve_with_action_values(env)
    assert table[env.decision_key(env.initial_state())] == {'best': None, 'value': 0.0, 'values': {}}
    assert rx.evaluate(env, lambda s: None) == (0.0, 0.0, 0.0)
    env = hand_env([(U, T, 'ACLCapability', 'GenericAll')], 3, target=U)  # already terminal: no decision
    row = rx.solve(env)[env.decision_key(env.initial_state())]
    assert row['best'] is None and row['value'] == 0.0 and row['terminal_at_start']


# ---- limits ---------------------------------------------------------------------------------------------------------------
def test_deadline_raises_timeout_not_a_value():
    env = next(e for e in envs((4,)) if e.legal_actions(e.initial_state()))
    with pytest.raises(rx.Timeout):
        rx.solve(env, deadline=perf_counter() - 1.0)
    with pytest.raises(rx.Timeout):
        rx.evaluate(env, lambda s: None, deadline=perf_counter() - 1.0)


def test_other_environments_are_refused():
    from rladpath.experiment_v2 import v22
    graph, actions, task = next(tasks(0))
    with pytest.raises(TypeError):
        rx.solve(v22.make_env22(CFG, TABLE, P_MAX, graph, actions, task))
