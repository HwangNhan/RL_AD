"""choke_ranking_v1: exact policy occupancy, static-path occupancy, ranking with stable ties and padding to exactly k,
counterfactual removal; the ranking module reads no DP. Hand values on grounded_fixture_v2 (DP 86.1)."""
import ast
import inspect

import pytest

from rladpath.env import grounded_exact_eval_v2 as ev
from rladpath.env import grounded_fixture_v2 as fx
from rladpath.env import grounded_transition_v2 as gt2
from rladpath.experiment_v2 import choke_ranking_v1 as cr
from rladpath.experiment_v2 import grounded_static_baselines as gsb


def manifest():
    return gt2.explicit_manifest(fx.actions(), fx.PROBABILITIES, scope={'fixture': 'grounded_fixture_v2'})  # = fx.make_env's


def test_policy_occupancy_of_the_dp_policy_by_hand():
    env = fx.make_env()
    occ = cr.policy_occupancy(env, ev.solve(env)['choose'])
    # a2 at the start (1.0); a3 at A after a2 success (0.9); a1 at E after a2 failure (0.05)
    assert occ == pytest.approx({'a2': 1.0, 'a3': 0.9, 'a1': 0.05})


def test_static_path_occupancy_by_hand():
    env = fx.make_env()
    assert cr.static_path_occupancy(env, ['a2', 'a3']) == pytest.approx({'a2': 1.0, 'a3': 0.9})
    assert cr.static_path_occupancy(env, None) == {}


def test_greedy_policy_occupancy_equals_the_dp_one_on_the_fixture():
    env = fx.make_env()
    assert cr.policy_occupancy(env, gsb.greedy_chooser(env)) == pytest.approx({'a2': 1.0, 'a3': 0.9, 'a1': 0.05})


def test_rank_orders_by_occupancy_then_edge_key_and_pads_to_exactly_k():
    keys = {'a1': 'k3', 'a2': 'k1', 'a3': 'k2', 'a4': 'k0'}
    occ = {'a2': 0.5, 'a3': 0.5, 'a1': 0.9}
    assert cr.rank_edges(occ, keys, 2, keys.get) == (['a1', 'a2'], 0)   # tie a2/a3 -> smaller edge_key (k1)


def test_fewer_candidates_than_k_returns_all_and_counts_only_real_padding():
    keys = {'a1': 'k3', 'a2': 'k1', 'a3': 'k2', 'a4': 'k0'}
    assert cr.rank_edges({'a2': 0.5, 'a3': 0.5, 'a1': 0.9}, keys, 5, keys.get) == (['a1', 'a2', 'a3', 'a4'], 1)


def test_padding_fills_with_zero_occupancy_candidates_in_edge_key_order():
    keys = {'a1': 'k3', 'a2': 'k1', 'a3': 'k2', 'a4': 'k0'}
    chosen, padded = cr.rank_edges({'a1': 1.0}, keys, 3, keys.get)
    assert chosen == ['a1', 'a4', 'a2'] and padded == 2 and len(set(chosen)) == 3


def test_rank_ignores_edges_outside_the_allowlist():
    keys = {'a1': 'k1', 'a2': 'k2'}
    chosen, padded = cr.rank_edges({'zz': 9.0, 'a2': 1.0}, keys, 1, keys.get)
    assert chosen == ['a2'] and padded == 0


def test_counterfactual_removal_by_hand():
    env = fx.make_env()
    after = cr.remove_edges(env, fx.graph(), fx.actions(), ['a3'], manifest())
    assert 'a3' not in after.actions_dict and after.max_steps == env.max_steps and after.manifest_sha256 == env.manifest_sha256
    # without a3: Q(E,a2) = 0.9*(-1+64) + 0.05*(-1+64) - 2.55 = 57.3 < Q(E,a1) = 63.3 -> DP 63.3, delta 22.8
    assert ev.solve(after)['value'] == pytest.approx(63.3, abs=1e-12)
    assert ev.solve(env)['value'] - ev.solve(after)['value'] == pytest.approx(22.8, abs=1e-12)


def test_removing_every_route_makes_the_goal_unreachable():
    env = fx.make_env()
    after = cr.remove_edges(env, fx.graph(), fx.actions(), ['a1', 'a3'], manifest())
    dp = ev.solve(after)
    assert ev.evaluate(after, dp['choose'])['p_goal'] == 0.0


def test_ranking_module_reads_no_dp_or_result():
    tree = ast.parse(inspect.getsource(cr))
    imports = {a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names} | \
              {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert not [m for m in imports if m and any(f in m for f in ('exact_eval', 'diagnosis', 'adaptive_gate', 'solve'))]
    names = {n.attr if isinstance(n, ast.Attribute) else n.id for n in ast.walk(tree) if isinstance(n, (ast.Attribute, ast.Name))}
    assert 'solve' not in names and 'value' not in names
