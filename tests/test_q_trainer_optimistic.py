"""Plan r6: rladpath.training.q_trainer_optimistic (optimistic initial Q-value) against the locked q_trainer.

* source: substituting `q_init` -> `0.0` and dropping the added lines gives the locked trainer's source exactly;
* q_init = 0 reproduces the locked trainer bit for bit (Q-table, tried pairs, trace info, checkpoint Q-tables);
* q_init = 99: an independent offline re-computation from the logged transitions (row creation at q_init, the unchanged
  update rule with alpha / sqrt(visits), terminal target = reward, reverse replay with `.get(a, q_init)`) equals the
  trainer's Q-table exactly; never-tried entries are exactly 99; tried entries left 99; rewards carry no bonus;
* decision keys still separate remaining steps; the greedy evaluation never exceeds DP_filtered / DP_full.
"""
import math
import random
from collections import Counter
from pathlib import Path

import pytest

from rladpath.env import reward_reference_exact as rx
from rladpath.env import reward_reference_fast_eval as fe
from rladpath.env import reward_reference_fast_train as ft
from rladpath.experiment_v2 import pilot_v22 as pilot
from rladpath.experiment_v2 import v23
from rladpath.training import q_trainer_optimistic as qo
from rladpath.training.state_keys import decision_key
from test_reward_reference_exact import envs, hand_env, U, T, X

ROOT = Path(__file__).resolve().parents[1]
BASE = {'alpha': 0.5, 'alpha_schedule': 'visit', 'gamma': 1.0, 'epsilon_start': 1.0, 'reverse_episode_replay': True,
        'reverse_replay_passes': 1, 'exploration': 'count_based'}
SCHEDULES = [(0.05, 0.99), (0.4, 0.95)]
TOL = 1e-9


def trained_envs():
    for env in envs((2, 3, 4), range(4)):
        if env.legal_actions(env.initial_state()):
            yield env


def goal_envs():
    """Hand fixtures that reach the goal: retryable GenericAll, non-retryable WriteDacl / WriteOwner, a two-step path."""
    for edges, horizon in (([(U, T, 'ACLCapability', 'GenericAll')], 3), ([(U, T, 'ACLCapability', 'WriteDacl')], 2),
                           ([(U, T, 'ACLCapability', 'WriteOwner')], 2),
                           ([(U, X, 'ACLCapability', 'GenericAll'), (X, T, 'ACLCapability', 'GenericAll')], 3)):
        yield hand_env(edges, horizon, target=T)


def test_source_is_the_locked_trainer_with_q_init_for_the_initial_values():
    old = (ROOT / 'src/rladpath/training/q_trainer.py').read_text(encoding='utf-8').replace('\r\n', '\n')
    new = (ROOT / 'src/rladpath/training/q_trainer_optimistic.py').read_text(encoding='utf-8').replace('\r\n', '\n')
    body = new.split('\n\n\ndef train(')[0]
    doc_end = body.index('"""', 3) + 3
    body = '"""Tabular Q-learning trainer for Security-Aware MDP V2 with reproducible RNG and convergence logging."""' + body[doc_end:]
    added = {'    q_init: float = 0.0,', '    if not math.isfinite(q_init):', "        raise ValueError('q_init must be finite')",
             "            'q_init': q_init,"}
    body = '\n'.join(line for line in body.split('\n') if line not in added)
    assert body.count('q_init') == 22  # 21 replaced lines; the double-merge line holds two
    assert body.replace('q_init', '0.0').rstrip('\n') == old.rstrip('\n')


@pytest.mark.parametrize('eps_min,decay', SCHEDULES)
def test_q_init_zero_is_bit_identical_to_the_locked_trainer(eps_min, decay):
    hp = {**BASE, 'epsilon_min': eps_min, 'epsilon_decay': decay}
    checked = 0
    for seed, env in enumerate(trained_envs(), start=1):
        snaps = {'old': [], 'new': []}
        a = v23.train(ft.FastTrainEnv(env), seed, hp, 150, checkpoints=(50, 150), on_checkpoint=lambda e, q, i: snaps['old'].append((e, q)))
        b = qo.train(ft.FastTrainEnv(env), seed, {**hp, 'q_init': 0.0}, 150, checkpoints=(50, 150),
                     on_checkpoint=lambda e, q, i: snaps['new'].append((e, q)))
        drop = lambda d: {k: v for k, v in d.items() if k != 'training_seconds'}  # noqa: E731
        assert a[0] == b[0] and a[1] == b[1] and drop(a[2]) == drop(b[2]) and snaps['old'] == snaps['new']
        checked += 1
    assert checked > 5


class Logger:
    """Transparent proxy: logs every sampled transition per episode (no randomness, no change)."""

    def __init__(self, env):
        self._env = env
        self.episodes = []

    def __getattr__(self, name):
        return getattr(self._env, name)

    def initial_state(self):
        self.episodes.append([])
        return self._env.initial_state()

    def sampled_transition(self, state, action_id, rng):
        result = self._env.sampled_transition(state, action_id, rng)
        self.episodes[-1].append((state, action_id, result[0], result[1], result[2]))
        return result


def offline_q(env, episodes, hp, q0):
    """Independent re-computation of the trainer's standard update from the logged transitions."""
    legal_of = ft.FastTrainEnv(env).legal_actions
    key = lambda s: decision_key(s, env, 'decision-v3')  # noqa: E731
    q, visits = {}, Counter()
    for transitions in episodes:
        done_list = []
        for state, a, nxt, r, done in transitions:
            sk, legal = key(state), legal_of(state)
            row = q.setdefault(sk, {})
            for x in legal:
                row.setdefault(x, q0)
            s2, legal2 = key(nxt), legal_of(nxt)
            visits[(sk, a)] += 1
            rate = hp['alpha'] / math.sqrt(visits[(sk, a)])
            if done or not legal2:
                target = r  # terminal value 0
            else:
                row2 = q.setdefault(s2, {})
                for x in legal2:
                    row2.setdefault(x, q0)
                target = r + hp['gamma'] * max(row2[x] for x in legal2)
            q[sk][a] = q[sk][a] + rate * (target - q[sk][a])
            done_list.append((sk, a, r, s2, legal2, done))
        for sk, a, r, s2, legal2, done in reversed(done_list):
            visits[(sk, a)] += 1
            rate = hp['alpha'] / math.sqrt(visits[(sk, a)])
            if done or not legal2:
                target = r
            else:
                if s2 not in q:
                    q[s2] = {x: q0 for x in legal2}
                target = r + hp['gamma'] * max(q[s2].get(x, q0) for x in legal2)
            q[sk][a] = q[sk][a] + rate * (target - q[sk][a])
    return q


@pytest.mark.parametrize('eps_min,decay', SCHEDULES)
def test_optimistic_values_follow_the_unchanged_update_rule(eps_min, decay):
    hp = {**BASE, 'epsilon_min': eps_min, 'epsilon_decay': decay, 'q_init': 99.0}
    cover = Counter()
    for seed, env in enumerate(list(trained_envs()) + list(goal_envs()), start=1):
        log = Logger(ft.FastTrainEnv(env))
        q, tried, info = qo.train(log, seed, hp, 120)
        assert offline_q(env, log.episodes, hp, 99.0) == q
        for (k, a), n in tried.items():
            assert n > 0
        for k, row in q.items():
            for a, v in row.items():
                if tried.get((k, a), 0) == 0:
                    assert v == 99.0  # never updated -> still the initial value
                    cover['untried_99'] += 1
                else:
                    cover['tried'] += 1
                assert v <= 99.0 + TOL  # 99 is an upper bound of any return of the base profile
        for transitions in log.episodes:
            for state, a, nxt, r, done in transitions:
                assert r in (-1.0, 99.0)  # base profile: -1 per action, +100 at the goal; no bonus added
                cover['goal' if r > 0 else 'step'] += 1
                cover['terminal' if done else 'nonterminal'] += 1
    assert cover['untried_99'] > 0 and cover['tried'] > 0 and cover['goal'] > 0 and cover['terminal'] > 0


def test_decision_key_separates_remaining_steps():
    env = next(trained_envs())
    s = env.initial_state()
    a = env.legal_actions(s)[0]
    nxt, _, _, _ = rx.outcome(env, s, a, False)  # failure: same AD facts, one step less
    assert nxt.ad_state.remaining_steps == s.ad_state.remaining_steps - 1
    assert decision_key(nxt, env, 'decision-v3') != decision_key(s, env, 'decision-v3')
    assert decision_key(s, env, 'decision-v3')[0][0] == s.ad_state.remaining_steps


@pytest.mark.parametrize('q0', [0.0, 99.0])
def test_greedy_evaluation_never_exceeds_dp(q0):
    hp = {**BASE, 'epsilon_min': 0.05, 'epsilon_decay': 0.99, 'q_init': q0}
    for seed, env in enumerate(list(trained_envs()) + list(goal_envs()), start=1):
        q, _, _ = qo.train(ft.FastTrainEnv(env), seed, hp, 200)
        v, g, n = rx.evaluate(env, pilot.q_chooser(env, q))
        dp_filtered = fe.solve_offered(env, fe.FastGoalFilter(env).legal_actions)[env.decision_key(env.initial_state())]['value']
        dp_full = fe.solve_offered(env, env.legal_actions)[env.decision_key(env.initial_state())]['value']
        assert dp_filtered <= dp_full + TOL
        assert v <= dp_filtered + TOL


def test_q_init_must_be_finite():
    env = next(trained_envs())
    with pytest.raises(ValueError):
        qo.train(ft.FastTrainEnv(env), 1, {**BASE, 'epsilon_min': 0.05, 'epsilon_decay': 0.99, 'q_init': float('inf')}, 5)


def test_r6_recorder_replays_the_optimistic_trainers_epsilon_draws(monkeypatch):
    """The r6 runner's ExplorationRecorder (copied from r5) stays exact with the optimistic trainer and changes nothing."""
    import importlib.util
    import sys
    spec = importlib.util.spec_from_file_location('r6', ROOT / 'scripts' / 'reward_reference_optimistic_r6.py')
    r6 = importlib.util.module_from_spec(spec)
    sys.modules['r6'] = r6
    spec.loader.exec_module(r6)
    from test_reward_reference_tuning_r5 import Logged, Shim
    from rladpath.training import q_trainer_optimistic
    hp = {**BASE, 'epsilon_min': 0.4, 'epsilon_decay': 0.95, 'q_init': 99.0}
    checked = 0
    for seed, env in enumerate(list(trained_envs()) + list(goal_envs()), start=1):
        q0, t0, i0 = qo.train(ft.FastTrainEnv(env), seed, hp, 100)
        Logged.log = []
        monkeypatch.setattr(q_trainer_optimistic, 'random', Shim)
        rec = r6.ExplorationRecorder(ft.FastTrainEnv(env), r6.epsilon_schedule(hp, 100), seed)
        seen = []
        original = rec.sampled_transition

        def spy(state, action_id, rng):
            probe = random.Random()
            probe.setstate(rec._explore.getstate())
            seen.append(probe.random())
            return original(state, action_id, rng)
        rec.sampled_transition = spy
        q1, t1, i1 = qo.train(rec, seed, hp, 100)
        monkeypatch.undo()
        drop = lambda d: {k: v for k, v in d.items() if k != 'training_seconds'}  # noqa: E731
        assert q1 == q0 and t1 == t0 and drop(i1) == drop(i0)
        assert seen == Logged.log and sum(v[0] for v in rec.visits.values()) == sum(t1.values())
        checked += 1
    assert checked > 5
