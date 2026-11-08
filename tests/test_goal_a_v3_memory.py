"""Structural audit cache eviction must not change model results."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from rl_goal_a_v3_memory import structural_closure_bounded_cache  # noqa: E402
import rl_goal_a_v3_topology as topology  # noqa: E402
from rladpath.env.goal_a_v3.model import SpaceExplosion  # noqa: E402
from rladpath.env.goal_a_v3.reachability import structural_closure  # noqa: E402
from test_goal_a_v3_stop_slicing import environments  # noqa: E402


def test_closure_and_action_registry_match_with_bounded_cache():
    expected, _ = environments()
    actual, _ = environments()
    original_cache = actual.base_env._avail
    original_closure_cache = actual.base_env._closure
    expected_result = structural_closure(expected.base_env)
    actual_result = structural_closure_bounded_cache(actual.base_env)
    assert actual_result == expected_result
    assert actual.base_env.actions_dict == expected.base_env.actions_dict
    assert actual.base_env._avail is original_cache
    assert actual.base_env._closure is original_closure_cache


def test_original_cache_restored_on_limit():
    env, _ = environments()
    cache = env.base_env._avail
    closure_cache = env.base_env._closure
    with pytest.raises(SpaceExplosion):
        structural_closure_bounded_cache(env.base_env, max_effects=0)
    assert env.base_env._avail is cache
    assert env.base_env._closure is closure_cache


def test_bounded_path_proves_reachability_without_structural_closure(monkeypatch):
    class Base:
        def __init__(self, *args, sliced, **kwargs):
            self.sliced = sliced
    calls = []
    monkeypatch.setattr(topology, 'V3Base', Base)
    monkeypatch.setattr(topology, 'bounded_shortest_distance', lambda base, cap: (2, 5))
    monkeypatch.setattr(topology, 'structural_closure_bounded_cache', lambda base: pytest.fail('unnecessary closure'))
    result = topology.compute_topology(None, 'entry', 'target', 8, phase=lambda name, **kw: calls.append(name))
    assert result['d_star'] == 2 and result['structurally_reachable']
    assert calls == ['bounded_dstar_full', 'bounded_dstar_sliced']


def test_closure_only_when_bounded_search_has_no_path(monkeypatch):
    class Base:
        def __init__(self, *args, sliced, **kwargs):
            self.sliced = sliced
    class Result:
        reachable = True
        effects_added = 3
    calls = []
    monkeypatch.setattr(topology, 'V3Base', Base)
    monkeypatch.setattr(topology, 'bounded_shortest_distance', lambda base, cap: (None, 5))
    monkeypatch.setattr(topology, 'structural_closure_bounded_cache', lambda base: (calls.append(base.sliced) or Result()))
    result = topology.compute_topology(None, 'entry', 'target', 8)
    assert result['d_star'] is None and result['structurally_reachable']
    assert calls == [False, True]


def test_topology_computed_once_per_entry(tmp_path):
    calls = []
    fingerprint = {'dataset': 'same'}
    def calculate():
        calls.append(1)
        return {'d_star': 2}
    first, first_hit = topology.cached_topology(tmp_path, '1026', fingerprint, calculate)
    second, second_hit = topology.cached_topology(tmp_path, '1026', fingerprint, calculate)
    assert first == second == {'d_star': 2}
    assert not first_hit and second_hit and calls == [1]
    with pytest.raises(RuntimeError, match='fingerprint mismatch'):
        topology.cached_topology(tmp_path, '1026', {'dataset': 'different'}, calculate)
