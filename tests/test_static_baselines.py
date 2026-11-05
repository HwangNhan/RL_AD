"""Plan static_opponents: rladpath.experiment_v2.static_baselines.

* the exact static-path evaluator equals the repo's slower StaticPath evaluator (adaptive_gate.static_path_value) on planned and
  arbitrary paths, and satisfies return = 100 * P(goal) - expected actions;
* the planner returns a goal path of the minimum number of steps (hop) / the maximum success probability (weighted), found by an
  independent brute-force enumeration; deterministic without an rng, reproducible and still optimal with a seeded one;
* no static path or greedy policy exceeds the exact optimum (DP_full / DP_filtered); greedy picks the highest success
  probability among the filter's offer, ties by smallest id, and never leaves the offer;
* planning and evaluation change no environment state that affects results (cache cleared -> same values).
"""
import itertools
import random

import pytest

from rladpath.env import reward_reference_exact as rx
from rladpath.env import reward_reference_fast_eval as fe
from rladpath.experiment_v2 import adaptive_gate as ag
from rladpath.experiment_v2 import static_baselines as sbl
from test_q_trainer_optimistic import goal_envs, trained_envs

TOL = 1e-9


def _envs():
    return list(goal_envs()) + list(trained_envs())


def _all_goal_paths(env):
    """Every action sequence (one transition per step, successful) from the start to a goal within the horizon."""
    base, out = env.base_env, []

    def walk(ad, path):
        if base.is_goal(ad):
            if path:
                out.append(tuple(path))
            return
        if ad.remaining_steps <= 0:
            return
        for a in sorted(base.get_available_actions(ad)):
            walk(rx.successor_ad(base, ad, a), path + [a])

    walk(env.initial_state().ad_state, [])
    return out


def test_evaluator_equals_the_repo_static_path_value_and_the_identity_holds():
    checked = 0
    for env in _envs():
        paths = [sbl.plan_static_path(env, sbl.hop_weight), sbl.plan_static_path(env, sbl.probability_weight(env)), None, []]
        paths += [list(p) for p in _all_goal_paths(env)[:4]]
        for path in paths:
            v, g, n = sbl.static_path_evaluate(env, path)
            assert abs(v - ag.static_path_value(env, path)) <= TOL
            assert abs((100.0 * g - n) - v) <= 1e-9
            assert 0.0 <= g <= 1.0 + 1e-12
            checked += 1
    assert checked >= 20


def test_hop_path_has_the_minimum_number_of_steps():
    found = 0
    for env in _envs():
        every = _all_goal_paths(env)
        path = sbl.plan_static_path(env, sbl.hop_weight)
        if not every:
            assert path is None
            continue
        assert len(path) == min(len(p) for p in every)
        assert tuple(path) in every
        found += 1
    assert found >= 3


def test_weighted_path_has_the_maximum_success_probability():
    for env in _envs():
        every = _all_goal_paths(env)
        if not every:
            continue

        def prob(path):
            return itertools.accumulate((env.get_action_params(a).success_probability for a in path),
                                        lambda x, y: x * y)

        best = max(list(prob(p))[-1] for p in every)
        path = sbl.plan_static_path(env, sbl.probability_weight(env))
        assert abs(list(prob(path))[-1] - best) <= 1e-9


def test_planning_is_deterministic_and_seeded_ties_are_reproducible_and_optimal():
    for env in _envs():
        every = _all_goal_paths(env)
        if not every:
            continue
        first = sbl.plan_static_path(env, sbl.hop_weight)
        assert sbl.plan_static_path(env, sbl.hop_weight) == first
        a = sbl.plan_static_path(env, sbl.hop_weight, random.Random('424242:t'))
        b = sbl.plan_static_path(env, sbl.hop_weight, random.Random('424242:t'))
        assert a == b and len(a) == len(first) and tuple(a) in every


def test_nothing_exceeds_the_exact_optimum_and_greedy_follows_its_rule():
    for env in _envs():
        dp_full = rx.solve(env)
        key0 = env.decision_key(env.initial_state())
        best_full = dp_full[key0]['value']
        filt = fe.FastGoalFilter(env)
        best_filtered = fe.solve_offered(env, filt.legal_actions, keep_values=False)[key0]['value']
        for path in (sbl.plan_static_path(env, sbl.hop_weight), sbl.plan_static_path(env, sbl.probability_weight(env)), None):
            assert sbl.static_path_evaluate(env, path, on_break='smallest_id')[0] <= best_full + TOL
            stop = sbl.static_path_evaluate(env, path)  # 'stop' may exceed DP (it can abandon): only the identity is checked
            assert abs((100.0 * stop[1] - stop[2]) - stop[0]) <= 1e-9
        choose = sbl.greedy_chooser(env, filt)
        v, g, n = rx.evaluate(env, choose)
        assert v <= best_filtered + TOL and v <= best_full + TOL
        assert abs((100.0 * g - n) - v) <= 1e-9
        from rladpath.experiment_v2.reach_walk import reach
        for state, key, action in reach(env, choose)[1]:
            offered = filt.legal_actions(state)
            if not offered:
                assert action is None
                continue
            probabilities = {a: env.get_action_params(a).success_probability for a in offered}
            assert action in offered
            assert probabilities[action] == max(probabilities.values())
            assert action == min(a for a in offered if probabilities[a] == max(probabilities.values()))


def test_values_do_not_depend_on_environment_caches():
    from rladpath.env import legal_cache, membership_index
    from rladpath.experiment_v2 import speed_bench as sb
    with membership_index.fast_membership(), legal_cache.fast_legal_actions():
        for env in _envs():
            path = sbl.plan_static_path(env, sbl.hop_weight)
            before = sbl.static_path_evaluate(env, path)
            sb.clear_env_caches(env)
            assert sbl.static_path_evaluate(env, path) == before
            assert sbl.plan_static_path(env, sbl.hop_weight) == path


@pytest.mark.parametrize('bad', [None, []])
def test_a_missing_path_abandons_at_the_start(bad):
    for env in _envs():
        assert sbl.static_path_evaluate(env, bad) == (env.abandon(env.initial_state())[0], 0.0, 0.0)



def test_summary_rules_win_tie_loss_and_never_call_not_below_a_win():
    import benchmark_static_opponents_summarize as s
    assert s.classify(1e-8, TOL) == 'win' and s.classify(1e-9, TOL) == 'tie' and s.classify(-1e-9, TOL) == 'tie'
    assert s.classify(-1e-8, TOL) == 'loss'
    assert s.verdict({'win': 5, 'tie': 0, 'loss': 3}, 5) == 'Q beats X'
    assert s.verdict({'win': 2, 'tie': 3, 'loss': 3}, 5) == 'Q not below X'  # ties are never wins
    assert s.verdict({'win': 4, 'tie': 0, 'loss': 4}, 5) == 'Q does not beat X'
    assert s.verdict({'win': 0, 'tie': 0, 'loss': 8}, 5) == 'Q does not beat X'
