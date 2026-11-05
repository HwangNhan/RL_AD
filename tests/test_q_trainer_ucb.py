"""rladpath.training.q_trainer_ucb (trainer ucb-v1): UCB action selection in training only.

Hand-computed score and bonus, counters raised by real transitions only (never by replay), no bonus in the Q-table / TD target /
evaluation, Q starts at 0, same seed -> same table, beta validation, beta 0 semantics, deterministic split-v1 tie-break,
reward / transition identical to the C5 control, no DP / Dijkstra import, telemetry identities.
"""
import ast
import math
import random
from pathlib import Path

import pytest

from rladpath.env import reward_reference_exact as rx
from rladpath.env import reward_reference_fast_train as ft
from rladpath.experiment_v2 import pilot_v22 as pilot
from rladpath.training import q_trainer_counted as qc
from rladpath.training import q_trainer_ucb as qu
from test_q_trainer_counted import CHAIN, HP, Scripted, trained_envs
from test_reward_reference_exact import hand_env, U, T, X

UCB = dict(alpha=0.5, gamma=1.0, alpha_schedule='visit', reverse_episode_replay=True, reverse_replay_passes=1)
# state 0 offers 'a' (reward 10, terminal) and 'b' (reward 0, terminal): a two-armed deterministic bandit
BANDIT = Scripted({(0, 'a'): (1, 10.0, True, True), (0, 'b'): (2, 0.0, True, False)}, {0: ['a', 'b']}, goals={1})


def test_score_matches_the_formula_by_hand():
    # Q = 50, beta = 0.25, N(s) = 3, N(s,a) = 1  ->  0.5 + 0.25 * sqrt(ln 4 / 2)
    assert qu.ucb_score(50.0, 0.25, 3, 1) == pytest.approx(0.5 + 0.25 * math.sqrt(math.log(4) / 2), abs=1e-15)
    assert qu.ucb_bonus(0.10, 0, 0) == 0.0  # first visit: ln(1) = 0
    assert qu.ucb_score(-1.0, 0.10, 9, 0) == pytest.approx(-0.01 + 0.10 * math.sqrt(math.log(10)))
    assert qu.VALUE_SCALE == 100.0


def test_bonus_decreases_as_the_pair_is_tried_more():
    bonuses = [qu.ucb_bonus(0.25, 50, n) for n in range(10)]
    assert all(a > b for a, b in zip(bonuses, bonuses[1:]))


def test_the_less_tried_action_has_the_larger_bonus_and_wins_on_equal_q():
    trials = {'a': 3, 'b': 0, 'c': 1}
    assert qu.ucb_bonus(0.1, 4, trials['b']) > qu.ucb_bonus(0.1, 4, trials['c']) > qu.ucb_bonus(0.1, 4, trials['a'])
    chosen = qu.select_ucb({'a': 0.0, 'b': 0.0, 'c': 0.0}, ['a', 'b', 'c'], 0.1, 4, trials.get, random.Random(0))
    assert chosen == 'b'


def test_replay_never_raises_the_ucb_counters():
    _, t = qu.train_ucb(CHAIN, 1, episodes=2, beta=0.25, **UCB)
    assert t['state_visits'] == {0: 2, 1: 2, 2: 2}
    assert t['action_trials'] == {(0, 'a'): 2, (1, 'b'): 2, (2, 'c'): 2}
    assert t['lr_counts'] == {(0, 'a'): 4, (1, 'b'): 4, (2, 'c'): 4}  # the learning rate still counts replay, as C5
    assert t['replay_q_updates'] == 6 and t['environment_steps'] == 6


def visit_value(reward, updates):
    """Q after `updates` C5-schedule updates (rate 0.5/sqrt(n)) towards a constant terminal reward, from Q = 0."""
    q = 0.0
    for n in range(1, updates + 1):
        q += 0.5 / math.sqrt(n) * (reward - q)
    return q


@pytest.mark.parametrize('beta', [0.0, 0.1, 0.25, 5.0])
def test_q_table_and_td_target_carry_no_bonus(beta):
    q, t = qu.train_ucb(BANDIT, 3, episodes=40, beta=beta, **UCB)
    for action, reward in (('a', 10.0), ('b', 0.0)):
        updates = t['lr_counts'][(0, action)]
        assert updates == 2 * t['action_trials'][(0, action)]
        assert q[0][action] == pytest.approx(visit_value(reward, updates), abs=1e-12)  # pure reward, no bonus anywhere
    assert set(q) == {0} and all(isinstance(v, float) for row in q.values() for v in row.values())  # terminal states get no row


def test_chain_q_values_equal_the_c5_control():
    """One legal action per state: selection cannot differ, so Q must equal the C5 control (same reward, target, schedule)."""
    q_ucb, t_ucb = qu.train_ucb(CHAIN, 1, episodes=5, beta=0.25, **UCB)
    q_c5, t_c5 = qc.train_counted(CHAIN, 1, episodes=5, reverse_episode_replay=True, **HP)
    assert q_ucb == q_c5 and t_ucb['episode_returns'] == t_c5['episode_returns']


@pytest.mark.parametrize('edges,horizon', [([(U, T, 'ACLCapability', 'GenericAll')], 3), ([(U, X, 'ACLCapability', 'GenericAll'),
                                                                                      (X, T, 'ACLCapability', 'GenericAll')], 4)])
def test_real_single_action_env_reward_and_transition_equal_c5(edges, horizon):
    env = hand_env(edges, horizon, target=T)
    hp = {'alpha': 0.5, 'alpha_schedule': 'visit', 'gamma': 1.0, 'epsilon_start': 1.0, 'epsilon_min': 0.4, 'epsilon_decay': 0.95,
          'reverse_episode_replay': True, 'reverse_replay_passes': 1, 'exploration': 'count_based'}
    q_c5, t_c5 = qc.train(ft.FastTrainEnv(env), 4, hp, 80)
    assert all(len(row) == 1 for row in q_c5.values())  # the premise: a single legal action everywhere
    q_ucb, t_ucb = qu.train_ucb(ft.FastTrainEnv(env), 4, episodes=80, beta=0.1, **UCB)
    assert q_ucb == q_c5
    assert t_ucb['episode_returns'] == t_c5['episode_returns'] and t_ucb['episode_successes'] == t_c5['episode_successes']


def test_evaluation_is_greedy_on_q_without_bonus_or_counts():
    q, t = qu.train_ucb(BANDIT, 3, episodes=30, beta=5.0, **UCB)  # a large beta keeps trying 'b' in training
    assert t['action_trials'][(0, 'b')] > 1 and t['bonus_driven_decisions'] > 0
    env = BANDIT
    env_q = {0: dict(q[0])}
    chooser = pilot.q_chooser(_KeyEnv(env), env_q)
    assert chooser(0) == 'a'  # argmax Q, whatever the training counts
    env_q[0]['b'] = env_q[0]['a']  # tie -> smallest id, the existing protocol
    assert chooser(0) == 'a'


class _KeyEnv:
    def __init__(self, env):
        self.env = env

    def legal_actions(self, state):
        return self.env.legal_actions(state)

    def decision_key(self, state):
        return state


def test_trained_ucb_policy_is_evaluated_exactly_like_c5_on_a_real_env():
    env = hand_env([(U, X, 'ACLCapability', 'GenericAll'), (X, T, 'ACLCapability', 'GenericAll'), (U, T, 'ACLCapability', 'WriteDacl')],
                   4, target=T)
    q, _ = qu.train_ucb(ft.FastTrainEnv(env), 2, episodes=200, beta=0.25, **UCB)
    v, g, n = rx.evaluate(env, pilot.q_chooser(env, q))
    assert abs(100.0 * g - n - v) < 1e-9


def test_same_seed_same_table_and_q_starts_at_zero():
    for seed, env in enumerate(trained_envs(), start=1):
        a, ta = qu.train_ucb(ft.FastTrainEnv(env), seed, episodes=60, beta=0.1, **UCB)
        b, tb = qu.train_ucb(ft.FastTrainEnv(env), seed, episodes=60, beta=0.1, **UCB)
        assert a == b and ta['action_trials'] == tb['action_trials']
    q, t = qu.train_ucb(BANDIT, 1, episodes=1, beta=0.25, **UCB)
    untried = [a for a in ('a', 'b') if t['action_trials'][(0, a)] == 0]
    assert len(untried) == 1 and q[0][untried[0]] == 0.0


@pytest.mark.parametrize('beta', [-0.1, math.nan, math.inf, '0.1', True, None])
def test_invalid_beta_is_refused(beta):
    with pytest.raises(ValueError):
        qu.train_ucb(CHAIN, 1, episodes=1, beta=beta, **UCB)


def test_beta_zero_is_greedy_on_q_with_the_random_tie_break():
    q, t = qu.train_ucb(BANDIT, 1, episodes=50, beta=0.0, **UCB)
    assert t['bonus_driven_decisions'] == 0
    first = random.Random('1:selection:split-v1').choice(['a', 'b'])  # all-zero Q at the first decision: a tie
    if first == 'a':
        assert t['action_trials'][(0, 'a')] == 50  # a positive Q(a) stays the unique greedy action
    else:  # 'b' gives 0 -> Q stays tied at 0 and the tie-break keeps drawing until 'a' is drawn, then 'a' forever
        assert t['action_trials'][(0, 'a')] + t['action_trials'][(0, 'b')] == 50 and t['action_trials'][(0, 'a')] >= 1


def test_tie_break_uses_the_split_v1_selection_stream_deterministically():
    legal = ['x', 'y', 'z', 'w']
    zero = {a: 0.0 for a in legal}
    picks = [qu.select_ucb(zero, legal, 0.1, 0, lambda a: 0, random.Random('7:selection:split-v1')) for _ in range(3)]
    assert len(set(picks)) == 1 and picks[0] == random.Random('7:selection:split-v1').choice(legal)
    single = random.Random(1)
    state_before = single.getstate()
    assert qu.select_ucb({'x': 1.0, 'y': 0.0}, ['x', 'y'], 0.0, 0, lambda a: 0, single) == 'x'
    assert single.getstate() == state_before  # no draw without a tie


def test_trainer_imports_no_dp_dijkstra_or_baseline():
    tree = ast.parse(Path(qu.__file__).read_text(encoding='utf-8'))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.add(node.module)
    assert imported == {'__future__', 'collections', 'math', 'random', 'statistics', 'time', 'rladpath.training.state_keys'}
    for node in ast.walk(tree):  # docstrings explain what is NOT read; the code itself must not name any of it
        body = getattr(node, 'body', None)
        if isinstance(body, list) and body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
            body.pop(0)
    code = ast.unparse(tree).lower()
    for word in ('dijkstra', 'static_baselines', 'dp_filtered', 'dp_full', 'dp_chooser', 'goal_distance', 'shortest', 'optimal'):
        assert word not in code


@pytest.mark.parametrize('beta', [0.0, 0.1, 0.25])
def test_telemetry_identities_on_real_envs(beta):
    for seed, env in enumerate(trained_envs(), start=1):
        _, t = qu.train_ucb(ft.FastTrainEnv(env), seed, episodes=50, beta=beta, **UCB)
        assert t['environment_steps'] == t['action_trials_total'] == t['state_visits_total'] == t['ucb_decisions']
        assert t['total_q_updates'] == t['online_q_updates'] + t['replay_q_updates']
        assert t['online_q_updates'] == t['environment_steps'] == t['replay_q_updates']
        assert sum(t['episode_end_reasons'].values()) == t['episodes_completed'] == 50


def test_high_branching_telemetry_counts_untried_actions():
    legal = [f'a{i}' for i in range(5)]
    edges = {(0, a): (1, -1.0, True, False) for a in legal}
    env = Scripted(edges, {0: legal})
    _, t = qu.train_ucb(env, 1, episodes=3, beta=0.25, branching_threshold=5, **UCB)
    assert t['high_branching_states'] == 1 and t['high_branching_decisions'] == 3
    assert t['high_branching_actions_total'] == 5 and t['high_branching_untried_actions'] == 2
    assert (t['high_branching_pair_trials_min'], t['high_branching_pair_trials_max']) == (0, 1)
    _, t = qu.train_ucb(env, 1, episodes=3, beta=0.25, branching_threshold=6, **UCB)
    assert t['high_branching_states'] == 0 and t['high_branching_pair_trials_min'] is None
