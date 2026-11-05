"""reward_profile_rigaki_goel_v1 transition: per-edge pf/pd ~ U(0, 0.2) sampled once (manifest), ps = 1 - pf - pd; three
exclusive outcomes; failure non-terminal and masked (no retry for any edge); detection and goal terminal."""
import ast
import inspect
import random

import pytest

from rladpath.env import grounded_fixture_v2 as fx
from rladpath.env import grounded_transition_v2 as gt2


def many_actions(n=300):
    acts = {}
    for i in range(n):
        acts[f'x{i:04d}'] = {'id': f'x{i:04d}', 'type': 'CONTROL_OBJECT', 'capability': 'GenericAll',
                             'source': f'S{i % 17}', 'target': f'T{i % 23}'}
    return acts


class FixedRng:
    def __init__(self, u):
        self.u = u

    def random(self):
        return self.u


# ---- manifest -------------------------------------------------------------------------------------------------------------
def test_manifest_is_bit_for_bit_reproducible_with_the_same_seed():
    a = gt2.build_manifest(many_actions(), 20261104)
    b = gt2.build_manifest(many_actions(), 20261104)
    assert a['bytes'] == b['bytes'] and a['sha256'] == b['sha256']


def test_a_different_seed_gives_a_different_manifest():
    a = gt2.build_manifest(many_actions(), 20261104)
    b = gt2.build_manifest(many_actions(), 20261105)
    assert a['sha256'] != b['sha256']
    assert any(a['manifest']['edges'][k]['pf'] != b['manifest']['edges'][k]['pf'] for k in a['manifest']['edges'])


def test_one_record_per_edge_and_probabilities_in_range_and_summing_to_1():
    m = gt2.build_manifest(many_actions(), 7)
    edges = m['manifest']['edges']
    assert set(edges) == set(many_actions()) and m['manifest']['edge_count'] == len(edges)
    for e in edges.values():
        assert 0.0 <= e['pf'] <= 0.2 and 0.0 <= e['pd'] <= 0.2 and 0.6 <= e['ps'] <= 1.0
        assert abs(e['ps'] + e['pf'] + e['pd'] - 1.0) <= 1e-12


def test_draws_look_uniform_on_0_02():
    edges = gt2.build_manifest(many_actions(2000), 11)['manifest']['edges'].values()
    pf = [e['pf'] for e in edges]
    assert 0.09 < sum(pf) / len(pf) < 0.11 and min(pf) < 0.01 and max(pf) > 0.19


def test_an_edge_value_depends_only_on_seed_and_identity_not_on_the_other_edges():
    small = {k: v for k, v in list(many_actions().items())[:10]}
    a = gt2.build_manifest(small, 3)['manifest']['edges']
    b = gt2.build_manifest(many_actions(), 3)['manifest']['edges']
    assert all(a[k] == b[k] for k in a)


def test_parallel_edges_have_distinct_identities():
    acts = {'p1': {'id': 'p1', 'type': 'CONTROL_OBJECT', 'capability': 'GenericAll', 'source': 'S', 'target': 'T'},
            'p2': {'id': 'p2', 'type': 'CONTROL_OBJECT', 'capability': 'WriteDacl', 'source': 'S', 'target': 'T'},
            'p3': {'id': 'p3', 'type': 'ADMIN_ACCESS', 'capability': 'AdminTo', 'source': 'S', 'target': 'T'}}
    keys = {gt2.edge_key(k, v) for k, v in acts.items()}
    assert len(keys) == 3


def test_the_module_never_calls_python_hash():
    tree = ast.parse(inspect.getsource(gt2))
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == 'hash']
    assert not calls


def test_manifest_round_trip_and_sha_check():
    m = gt2.build_manifest(many_actions(), 5)
    back = gt2.load_manifest(m['bytes'], m['sha256'])
    assert back['sha256'] == m['sha256'] and back['bytes'] == m['bytes']
    with pytest.raises(ValueError):
        gt2.load_manifest(m['bytes'], '0' * 64)


def test_out_of_range_probabilities_are_refused():
    with pytest.raises(ValueError):
        gt2.explicit_manifest(fx.actions(), {'a1': (0.3, 0.0), 'a2': (0.0, 0.0), 'a3': (0.0, 0.0)})


def test_env_refuses_a_manifest_with_a_different_edge_identity():
    m = gt2.explicit_manifest(fx.actions(), fx.PROBABILITIES)
    m['manifest']['edges']['a1'] = {**m['manifest']['edges']['a1'], 'edge_key': '0' * 64}
    with pytest.raises(ValueError):
        gt2.GroundedEnv(fx.graph(), fx.actions(), 'E', 'T', 2, m)


def test_probabilities_are_not_resampled_between_episodes():
    env = fx.make_env()
    before = {a: env.get_action_params(a) for a in env.actions_dict}
    rng = random.Random(1)
    for _ in range(500):
        state = env.initial_state()
        while True:
            legal = env.legal_actions(state)
            if not legal:
                break
            state, _, done, _ = env.sampled_transition(state, rng.choice(legal), rng)
            if done:
                break
    assert {a: env.get_action_params(a) for a in env.actions_dict} == before


# ---- transition -----------------------------------------------------------------------------------------------------------
def test_three_exclusive_outcomes_summing_to_1():
    env = fx.make_env()
    for a in env.actions_dict:
        dist = env.outcome_distribution(env.initial_state(), a)
        assert [k for _, k in dist] == ['success', 'failure', 'detected']
        assert abs(sum(p for p, _ in dist) - 1.0) <= 1e-12


def test_one_draw_maps_to_exactly_one_outcome():
    env = fx.make_env()
    s0 = env.initial_state()  # a1: ps 0.7, pf 0.2, pd 0.1
    assert env.sampled_transition(s0, 'a1', FixedRng(0.69))[3]['outcome'] == 'success'
    assert env.sampled_transition(s0, 'a1', FixedRng(0.71))[3]['outcome'] == 'failure'
    assert env.sampled_transition(s0, 'a1', FixedRng(0.95))[3]['outcome'] == 'detected'


def test_sampled_frequencies_match_the_manifest():
    env = fx.make_env()
    rng, counts = random.Random(9), {'success': 0, 'failure': 0, 'detected': 0}
    for _ in range(20000):
        counts[env.sampled_transition(env.initial_state(), 'a1', rng)[3]['outcome']] += 1
    assert abs(counts['success'] / 20000 - 0.7) < 0.015 and abs(counts['failure'] / 20000 - 0.2) < 0.015
    assert abs(counts['detected'] / 20000 - 0.1) < 0.015


def test_failure_is_non_terminal_masks_the_edge_and_uses_one_step():
    env = fx.make_env(horizon=3)
    s0 = env.initial_state()
    s1, reward, done, info = env.outcome(s0, 'a1', 'failure')
    assert not done and reward == -1 and info['terminal_reason'] is None
    assert s1.ad_state.remaining_steps == 2 and s1.ad_state.controlled_principals == s0.ad_state.controlled_principals
    assert 'a1' in s1.failed_actions and 'a1' not in env.legal_actions(s1)


def test_a_failed_edge_is_never_retried_in_the_episode_even_after_other_successes():
    env = fx.make_env(horizon=3)
    s1 = env.outcome(env.initial_state(), 'a1', 'failure')[0]
    s2 = env.outcome(s1, 'a2', 'success')[0]           # A controlled now; a1 still masked
    assert 'a1' not in env.legal_actions(s2) and env.legal_actions(s2) == ['a3']
    with pytest.raises(ValueError):
        env.sampled_transition(s2, 'a1', FixedRng(0.0))


def test_a_new_episode_starts_with_no_failed_edge():
    env = fx.make_env()
    assert env.initial_state().failed_actions == frozenset() and env.legal_actions(env.initial_state()) == ['a1', 'a2']


def test_detection_is_terminal_at_once():
    env = fx.make_env(horizon=3)
    nxt, reward, done, info = env.outcome(env.initial_state(), 'a2', 'detected')
    assert done and reward == -51 and info['terminal_reason'] == 'detected' and env.legal_actions(nxt) == []


def test_goal_is_terminal():
    env = fx.make_env(horizon=3)
    nxt, reward, done, info = env.outcome(env.initial_state(), 'a1', 'success')
    assert done and reward == 99 and info['terminal_reason'] == 'goal' and env.is_goal(nxt)


def test_remaining_steps_decrease_by_one_for_every_outcome():
    env = fx.make_env(horizon=3)
    s0 = env.initial_state()
    for kind in ('success', 'failure', 'detected'):
        assert env.next_state(s0, 'a2', kind).ad_state.remaining_steps == 2


def test_success_semantics_equal_the_old_successor_function():
    from rladpath.env.reward_reference_exact import successor_ad
    env = fx.make_env(horizon=3)
    s0 = env.initial_state()
    assert env.next_state(s0, 'a2', 'success').ad_state == successor_ad(env.base_env, s0.ad_state, 'a2')


def test_decision_key_holds_remaining_steps_and_the_failed_edges():
    env = fx.make_env(horizon=3)
    s0 = env.initial_state()
    failed = env.outcome(s0, 'a1', 'failure')[0]
    assert env.decision_key(failed) != env.decision_key(s0)
    assert env.decision_key(failed)[0][0] == 2 and env.decision_key(failed)[1] == ('a1',)
