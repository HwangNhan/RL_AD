"""Plan r7: rladpath.experiment_v2.visited_policy (visited-action extraction) and the r7 runner / selector rules.

* never-updated actions leave the candidate set; updated actions are chosen by Q (also an updated action at exactly Q0 = 99);
* no updated legal action -> the unchanged q_chooser fallback (smallest legal id), recorded once per decision key;
* tie-break (smallest id), state key and horizon unchanged; counts of another state never count;
* with every Q entry updated it IS the original extractor; the runner's original extractor is the locked pilot_v22.q_chooser;
* it reads no DP / baseline (only legal_actions, decision_key, the Q-table, the counts); evaluation never exceeds DP_filtered;
* the exact reach walk agrees with the locked exact evaluator.
"""
from pathlib import Path

from rladpath.env import reward_reference_exact as rx
from rladpath.env import reward_reference_fast_eval as fe
from rladpath.env import reward_reference_fast_train as ft
from rladpath.experiment_v2 import pilot_v22 as pilot
from rladpath.experiment_v2.visited_policy import visited_chooser
from rladpath.training import q_trainer_optimistic as qo
from test_q_trainer_optimistic import BASE, goal_envs, trained_envs

ROOT = Path(__file__).resolve().parents[1]
TOL = 1e-9
HP = {**BASE, 'epsilon_min': 0.05, 'epsilon_decay': 0.99, 'q_init': 99.0}


class Strict:
    """Exposes only what an extractor may read; any other attribute (DP, filter, probabilities, goal distance) raises."""

    def __init__(self, legal, key='s'):
        self.legal, self.key = legal, key

    def legal_actions(self, state):
        return list(self.legal)

    def decision_key(self, state):
        return self.key


def test_never_updated_actions_are_excluded():
    env, q = Strict([3, 1, 2]), {'s': {1: 99.0, 2: 50.0, 3: 99.0}}
    assert pilot.q_chooser(env, q)(None) == 1                    # original: untried action at Q0 = 99
    assert visited_chooser(env, q, {('s', 2): 1})(None) == 2      # visited: only the updated one


def test_updated_actions_are_chosen_by_q_even_at_exactly_q0():
    env, q = Strict([1, 2, 3]), {'s': {1: 99.0, 2: 50.0, 3: 98.0}}
    assert visited_chooser(env, q, {('s', 1): 2, ('s', 2): 5, ('s', 3): 1})(None) == 1  # updated, Q still exactly 99
    assert visited_chooser(env, q, {('s', 2): 5, ('s', 3): 1})(None) == 3


def test_fallback_without_updated_action_is_the_unchanged_one_and_recorded_once():
    env, q = Strict([7, 4, 9]), {'s': {4: 99.0, 7: 99.0, 9: 99.0}}
    counter = {'fallback_states': set()}
    choose = visited_chooser(env, q, {('other', 4): 3}, counter)  # counts of another state never count
    assert choose(None) == choose(None) == 4 and counter['fallback_states'] == {'s'}
    counter = {'fallback_states': set()}
    assert visited_chooser(Strict([7, 4, 9]), {}, {}, counter)(None) == 4 and counter['fallback_states'] == {'s'}
    assert visited_chooser(Strict([]), q, {})(None) is None


def test_on_trained_fixtures_original_picks_never_updated_and_visited_picks_updated():
    from rladpath.experiment_v2 import reach_walk as r7
    found = 0
    for seed, env in enumerate(list(trained_envs()) + list(goal_envs()), start=1):
        q, tried, _ = qo.train(ft.FastTrainEnv(env), seed, HP, 5)
        original, visited = pilot.q_chooser(env, q), visited_chooser(env, q, tried)
        for state, key, a in r7.reach(env, original)[1]:
            if a is None or not any(tried.get((key, x), 0) > 0 for x in env.legal_actions(state)):
                continue
            b = visited(state)
            assert tried.get((key, b), 0) > 0
            if a != b:
                assert tried.get((key, a), 0) == 0 and q[key][a] == 99.0
                found += 1
    assert found > 0


def test_tie_break_is_the_smallest_id():
    env, q = Strict([9, 5, 7, 2]), {'s': {9: 80.0, 5: 80.0, 7: 80.0, 2: 99.0}}
    assert visited_chooser(env, q, {('s', 9): 1, ('s', 7): 1, ('s', 5): 1})(None) == 5
    assert visited_chooser(env, q, {('s', 9): 1, ('s', 7): 1})(None) == 7


def test_state_key_and_horizon_unchanged():
    env = next(trained_envs())
    s = env.initial_state()
    a = env.legal_actions(s)[0]
    nxt, _, _, _ = rx.outcome(env, s, a, False)  # same AD facts, one step less
    k, k2 = env.decision_key(s), env.decision_key(nxt)
    assert k != k2 and k[0][0] == s.ad_state.remaining_steps and env.max_steps == s.ad_state.remaining_steps
    legal = env.legal_actions(nxt)
    q = {k2: {x: 99.0 for x in legal}}
    counter = {'fallback_states': set()}
    assert visited_chooser(env, q, {(k, x): 1 for x in legal}, counter)(nxt) == sorted(legal)[0] and counter['fallback_states'] == {k2}


def test_with_every_entry_updated_it_is_the_original_extractor():
    checked = 0
    for seed, env in enumerate(list(trained_envs()) + list(goal_envs()), start=1):
        q, _, _ = qo.train(ft.FastTrainEnv(env), seed, HP, 200)
        everything = {(k, a): 1 for k, row in q.items() for a in row}
        assert rx.evaluate(env, visited_chooser(env, q, everything)) == rx.evaluate(env, pilot.q_chooser(env, q))
        checked += 1
    assert checked > 5


def test_extractor_reads_no_dp_or_baseline():
    src = (ROOT / 'src' / 'rladpath' / 'experiment_v2' / 'visited_policy.py').read_text(encoding='utf-8')
    code = src.split('"""', 2)[2]
    assert 'import' not in code
    for word in ('dp', 'maxprob', 'baseline', 'probab', 'distance', 'filter', 'outcome', 'goal'):
        assert word not in code.lower()
    q = {'s': {1: 10.0, 2: 20.0}}
    assert visited_chooser(Strict([1, 2]), q, {('s', 1): 1, ('s', 2): 1})(None) == 2  # works with nothing but the two methods


def test_evaluation_never_exceeds_dp_and_fallback_is_exact():
    from rladpath.experiment_v2 import reach_walk as r7
    for seed, env in enumerate(list(trained_envs()) + list(goal_envs()), start=1):
        q, tried, _ = qo.train(ft.FastTrainEnv(env), seed, HP, 200)
        counter = {'fallback_states': set()}
        v, g, n = rx.evaluate(env, visited_chooser(env, q, tried, counter))
        start = env.decision_key(env.initial_state())
        dp_filtered = fe.solve_offered(env, fe.FastGoalFilter(env).legal_actions)[start]['value']
        dp_full = fe.solve_offered(env, env.legal_actions)[start]['value']
        assert v <= dp_filtered + TOL and dp_filtered <= dp_full + TOL
        walk_counter = {'fallback_states': set()}
        prob, decisions = r7.reach(env, visited_chooser(env, q, tried, walk_counter))
        assert walk_counter['fallback_states'] == counter['fallback_states']
        # the reach walk agrees with the locked exact evaluator: expected actions = sum of reach over acting decisions
        assert abs(sum(prob[k] for _, k, a in decisions if a is not None) - n) <= 1e-9
        assert len({k for _, k, _ in decisions}) == len(decisions)  # each decision state once
        # probability of reaching at least one fallback state: <= 1 and <= the expected number of fallback decisions
        hit, _ = r7.reach(env, visited_chooser(env, q, tried), frozenset(counter['fallback_states']))
        p_hit = sum(hit[k] for k in counter['fallback_states'] if k in hit)
        expected = sum(prob[k] for k in counter['fallback_states'])
        assert -TOL <= p_hit <= min(1.0, expected) + TOL
    counter = {'fallback_states': set()}
    env = next(goal_envs())
    rx.evaluate(env, visited_chooser(env, {}, {}, counter))
    assert len(counter['fallback_states']) >= 1  # nothing updated -> every decision falls back
    start = env.decision_key(env.initial_state())
    hit, decisions = r7.reach(env, visited_chooser(env, {}, {}), frozenset(counter['fallback_states']))
    assert start in counter['fallback_states'] and hit[start] == 1.0 and len(decisions) == 1  # absorbed at the start
