"""reward_reference_fast_eval: the faster baselines / filtered DP must equal the pilot's old code on every fixture.

Old code: scripts/r3_filter_baseline.uniform_value, env/goal_filter.GoalFilteredEnv, scripts/reward_reference_pilot.replanner and
.exact, and the locked solver run on GoalFilteredEnv(env) for DP_filtered. Values compared UNROUNDED; DP tables with ==.
"""
import math
import sys
from pathlib import Path
from time import perf_counter

import pytest

from rladpath.env import reward_reference_exact as rx
from rladpath.env import reward_reference_fast_eval as fe
from rladpath.env.goal_filter import GoalFilteredEnv
from rladpath.experiment_v2 import adaptive_gate as ag
from test_legal_cache import states
from test_reward_reference_exact import envs

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from r3_filter_baseline import uniform_value as old_uniform  # noqa: E402
from reward_reference_pilot import exact as old_exact, replanner as old_replanner  # noqa: E402

TOL = 1e-9


def weights(env):
    return {'maxprob': lambda a: -math.log(max(1e-12, env.get_action_params(a).success_probability))}


def decision_states(env, limit=400):
    return [s for s in states(env, limit) if not env.is_goal(s) and s.ad_state.remaining_steps > 0]


def test_fast_filter_offers_the_same_lists():
    compared = 0
    for env in envs():
        old, new = GoalFilteredEnv(env), fe.FastGoalFilter(env)
        for state in states(env, limit=400):
            assert new.legal_actions(state) == old.legal_actions(state)
            compared += 1
        for state in decision_states(env):
            assert new.can_reach(state.ad_state) == old.can_reach(state.ad_state)
    assert compared > 500


def test_uniform_value_equals_the_old_evaluator_with_and_without_filter():
    compared = 0
    for env in envs():
        for old_offered, new_offered in ((env.legal_actions, env.legal_actions),
                                         (GoalFilteredEnv(env).legal_actions, fe.FastGoalFilter(env).legal_actions)):
            (ov, og), on = old_uniform(env, old_offered)
            seen = {}
            (nv, ng), nn, actions = fe.uniform_value(env, new_offered, record=seen)
            assert (nv, ng, nn) == (ov, og, on)  # same float order: bit-identical
            assert abs(actions - (100.0 * ng - nv)) <= 1e-9  # direct count = base-profile identity
            for state in decision_states(env, 100):
                key = env.decision_key(state)
                if key in seen:
                    assert list(seen[key]) == old_offered(state)
            compared += 1
    assert compared > 0


def test_replanners_choose_the_same_action_in_every_state_and_have_the_same_value():
    compared = 0
    for env in envs():
        for name, weight in weights(env).items():
            old_counter, new_counter = {'fallback_states': set()}, {'fallback_states': set()}
            old, new = old_replanner(env, weight, old_counter), fe.replanner(env, weight, new_counter)
            for state in decision_states(env, 300):
                assert new(state) == old(state)
                compared += 1
            old_value, new_value = old_exact(env, old_replanner(env, weight)), rx.evaluate(env, fe.replanner(env, weight))
            assert all(abs(a - b) <= TOL for a, b in zip(old_value, new_value))
            assert new_counter == old_counter
    assert compared > 500


def test_dp_full_and_dp_filtered_equal_the_locked_solver():
    for env in envs():
        assert fe.solve_offered(env, env.legal_actions) == rx.solve(env)
        filtered_old = ag.solve_with_action_values(GoalFilteredEnv(env))
        filtered_new = fe.solve_offered(env, fe.FastGoalFilter(env).legal_actions)
        assert filtered_new == filtered_old
        light = fe.solve_offered(env, fe.FastGoalFilter(env).legal_actions, keep_values=False)
        assert {k: (r['best'], r['value']) for k, r in light.items()} == {k: (r['best'], r['value']) for k, r in filtered_old.items()}


def test_dp_filtered_is_never_above_dp_full_and_its_policy_value_matches():
    for env in envs():
        key = env.decision_key(env.initial_state())
        full = rx.solve(env)[key]['value']
        filtered = fe.solve_offered(env, fe.FastGoalFilter(env).legal_actions)
        assert filtered[key]['value'] <= full + TOL
        value = rx.evaluate(env, lambda s, t=filtered: t[env.decision_key(s)]['best'])[0]
        assert abs(value - filtered[key]['value']) <= TOL


def test_deadline_is_inconclusive():
    env = next(e for e in envs((4,)) if e.legal_actions(e.initial_state()))
    with pytest.raises(fe.Timeout):
        fe.uniform_value(env, env.legal_actions, deadline=perf_counter() - 1)
    with pytest.raises(fe.Timeout):
        fe.solve_offered(env, env.legal_actions, deadline=perf_counter() - 1)
