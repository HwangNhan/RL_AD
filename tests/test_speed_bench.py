"""Plan speed_bench: rladpath.experiment_v2.speed_bench and the registered summary rules.

* deploy tables choose exactly what the original choosers choose (Q: greedy, smallest id; DP: stored best), the same exact
  value; a key outside the table gets the unchanged smallest-legal fallback and is recorded;
* clear_env_caches empties the application caches, and a cold (cleared, fresh replanner) choice equals the cached one;
* the episode simulator follows the exact evaluator: deterministic outcomes give the evaluator's return, and the empirical
  goal rate agrees with the exact goal probability; policy and transition time are separated;
* nothing is mutated (Q-table, DP table); stability, break-even and percentile rules as registered.
"""
import pickle
import random

from rladpath.env import legal_cache, membership_index
from rladpath.env import reward_reference_exact as rx
from rladpath.env import reward_reference_fast_eval as fe
from rladpath.env import reward_reference_fast_train as ft
from rladpath.experiment_v2 import pilot_v22 as pilot
from rladpath.experiment_v2 import speed_bench as sb
from rladpath.training import q_trainer_optimistic as qo
from test_q_trainer_optimistic import BASE, goal_envs, trained_envs

HP = {**BASE, 'epsilon_min': 0.05, 'epsilon_decay': 0.99}


def _envs():
    return list(trained_envs()) + list(goal_envs())


def _reachable(env, choose):
    from rladpath.experiment_v2.reach_walk import reach
    return reach(env, choose)[1]


def _summ():
    import benchmark_q_speed_summarize as s
    return s


def test_q_deploy_table_chooses_like_q_chooser_and_gives_the_same_value():
    checked = 0
    for seed, env in enumerate(_envs(), start=1):
        q, _, _ = qo.train(ft.FastTrainEnv(env), seed, HP, 30)
        before = pickle.dumps(q, protocol=4)
        table = sb.q_deploy_table(q)
        orig, dep = pilot.q_chooser(env, q), sb.deploy_chooser(env, table)
        for state, key, action in _reachable(env, orig):
            assert dep(state) == action
            checked += 1
        assert rx.evaluate(env, dep) == rx.evaluate(env, orig)
        assert pickle.dumps(q, protocol=4) == before
    assert checked > 20


def test_q_deploy_ties_go_to_the_smallest_id_and_empty_rows_are_left_out():
    table = sb.q_deploy_table({'a': {'z': 5.0, 'b': 5.0, 'c': 1.0}, 'e': {}})
    assert table == {'a': 'b'}


def test_dp_deploy_table_equals_the_dp_chooser():
    for env in _envs():
        dp = rx.solve(env)
        before = pickle.dumps(dp, protocol=4)
        table = sb.dp_deploy_table(dp)
        orig, dep = pilot.dp_chooser(env, dp), sb.deploy_chooser(env, table)
        for state, _, action in _reachable(env, orig):
            assert dep(state) == action
        assert rx.evaluate(env, dep) == rx.evaluate(env, orig)
        assert pickle.dumps(dp, protocol=4) == before


class Strict:
    def __init__(self, legal, key='s'):
        self.legal, self.key = legal, key

    def legal_actions(self, state):
        return list(self.legal)

    def decision_key(self, state):
        return self.key


def test_missing_key_falls_back_to_the_smallest_legal_id_and_is_recorded():
    counter = {'fallback_states': set()}
    assert sb.deploy_chooser(Strict(['c', 'a', 'b']), {}, counter)(None) == 'a' and counter['fallback_states'] == {'s'}
    assert sb.deploy_chooser(Strict([]), {}, None)(None) is None
    assert sb.deploy_chooser(Strict(['c']), {'s': None})(None) is None  # a DP 'abandon' entry is kept as None


def test_clear_env_caches_empties_application_caches_and_cold_choice_equals_cached_choice():
    with membership_index.fast_membership(), legal_cache.fast_legal_actions():
        for env in _envs():
            weight = lambda _a: 1.0  # noqa: E731
            cached = fe.replanner(env, weight)
            for state, _, action in _reachable(env, cached):
                sb.clear_env_caches(env)
                assert sb.env_cache_sizes(env) == {'legal': 0, 'available': 0, 'effective_privileges': 0}
                assert fe.replanner(env, weight)(state) == action == cached(state)


def test_simulator_matches_the_exact_evaluator():
    class Always:
        def __init__(self, u):
            self.u = u

        def random(self):
            return self.u

    for seed, env in enumerate(_envs(), start=1):
        dp = rx.solve(env)
        choose = pilot.dp_chooser(env, dp)
        # u = 0: every action with p > 0 succeeds -> the success-only path; compare with an evaluator on that path
        rec = sb.simulate(env, choose, Always(0.0))
        assert rec['decisions'] >= 1 and rec['policy_ns'] >= 0 and rec['transition_ns'] >= 0
        state, total = env.initial_state(), 0.0
        while True:
            a = choose(state)
            if a is None or a not in env.legal_actions(state):
                total += env.abandon(state)[0]
                break
            p = env.get_action_params(a).success_probability
            state, r, done, _ = rx.outcome(env, state, a, 0.0 < p)
            total += r
            if done:
                break
        assert abs(rec['return'] - total) <= 1e-9
        # empirical goal rate within 5 standard errors of the exact goal probability
        _, g, _ = rx.evaluate(env, choose)
        n = 4000
        hits = sum(sb.simulate(env, choose, random.Random(f'{seed}:{i}'))['goal'] for i in range(n))
        se = max((g * (1 - g) / n) ** 0.5, 1e-3)
        assert abs(hits / n - g) <= 5 * se


def test_simulator_abandons_on_none():
    for env in _envs():
        rec = sb.simulate(env, lambda _s: None, random.Random(1))
        assert rec['decisions'] == 1 and rec['actions'] == [] and rec['return'] == env.abandon(env.initial_state())[0]


def test_percentile_is_nearest_rank():
    assert sb.percentile([5, 1, 3, 2, 4], 50) == 3
    assert sb.percentile(list(range(1, 101)), 95) == 95
    assert sb.percentile([7], 95) == 7


def test_stability_rule_needs_every_session_and_enough_groups():
    s = _summ()
    ratio = {1: {g: 3.0 for g in range(1, 9)}, 2: {g: 3.0 for g in range(1, 9)}, 3: {g: 3.0 for g in range(1, 9)}}
    diff = {k: {g: 10.0 for g in range(1, 9)} for k in ratio}
    noise = {k: {g: 1.0 for g in range(1, 9)} for k in ratio}
    assert s.classify(ratio, diff, noise, 2.0, 6)['verdict'] == 'Q faster (stable)'
    ratio[2].update({1: 1.9, 2: 1.9, 3: 1.9})  # one session below the factor in 3 groups -> 5 < 6 groups
    assert s.classify(ratio, diff, noise, 2.0, 6)['verdict'] == 'not separable'
    ratio = {k: {g: 3.0 for g in range(1, 9)} for k in (1, 2, 3)}
    noise = {k: {g: 20.0 for g in range(1, 9)} for k in ratio}  # difference below the noise floor
    assert s.classify(ratio, diff, noise, 2.0, 6)['verdict'] == 'not separable'
    ratio = {k: {g: 0.25 for g in range(1, 9)} for k in (1, 2, 3)}
    diff = {k: {g: -10.0 for g in range(1, 9)} for k in ratio}
    noise = {k: {g: 1.0 for g in range(1, 9)} for k in ratio}
    assert s.classify(ratio, diff, noise, 2.0, 6)['verdict'] == 'Q slower (stable)'
    del ratio[3][1], ratio[3][2], ratio[3][3]  # missing groups count against stability
    assert s.classify(ratio, diff, noise, 2.0, 6)['verdict'] == 'not separable'


def test_break_even_and_extrapolation():
    s = _summ()
    cost, ext = s.total_cost(100.0, 1.0, {1: 0.5, 10: 1.0, 100: 2.0, 1000: 10.0}, 0.01, [1, 10, 100, 1000, 10000], 1000)
    assert cost[1] == 101.5 and cost[1000] == 111.0 and abs(cost[10000] - (111.0 + 9000 * 0.01)) < 1e-9
    assert ext == {1: False, 10: False, 100: False, 1000: False, 10000: True}
    assert s.break_even({1: 5.0, 10: 3.0}, {1: 4.0, 10: 3.0}, [1, 10]) == {1: False, 10: True}
    assert s.break_even({1: None}, {1: 4.0}, [1]) == {1: None}


def test_saved_paths_are_repo_relative_for_relative_and_absolute_out_dirs():
    import tempfile
    import benchmark_q_speed as bq
    rel = 'outputs/x/prep/a.pkl'
    assert bq.repo_path(rel) == rel
    assert bq.repo_path(str(bq.ROOT / rel)) == rel
    with tempfile.TemporaryDirectory() as tmp:  # outside the repository: absolute path kept, file loadable by its hash
        art = bq.save(tmp, 'a.pkl', {'k': 1})
        assert bq.load_verified(art['path'], art['sha256']) == {'k': 1}
