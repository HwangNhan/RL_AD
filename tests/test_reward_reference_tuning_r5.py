"""Plan r5 runner pieces: the ExplorationRecorder changes nothing and replays the trainer's epsilon draws exactly.

* training through ExplorationRecorder(FastTrainEnv(env)) == training through FastTrainEnv(env) (Q-table, tried pairs, trace
  info except time, filter stats), for several epsilon schedules including the r5 grid shapes;
* the recorder's per-step epsilon decisions equal the trainer's real `rng.random() < epsilon` draws: the trainer's
  exploration generator is observed by wrapping `random.Random` in q_trainer's module namespace for the test only;
* visit counts equal the tried counts; epsilon_schedule equals the trainer's per-episode epsilon.
"""
import importlib.util
import random
import sys
from pathlib import Path

import pytest

from rladpath.env import reward_reference_fast_train as ft
from rladpath.experiment_v2 import v23
from rladpath.training import q_trainer
from test_reward_reference_exact import envs

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('r5', ROOT / 'scripts' / 'reward_reference_tuning_r5.py')
r5 = importlib.util.module_from_spec(spec)
sys.modules['r5'] = r5
spec.loader.exec_module(r5)

BASE = {'alpha': 0.5, 'alpha_schedule': 'visit', 'gamma': 1.0, 'epsilon_start': 1.0, 'reverse_episode_replay': True,
        'reverse_replay_passes': 1, 'exploration': 'count_based'}
SCHEDULES = [(0.05, 0.999), (0.2, 0.99), (0.4, 0.95), (0.05, 0.9)]


class Logged(random.Random):
    """random.Random that logs the values it returns when seeded with the exploration seed string."""
    log = []

    def __init__(self, x=None):
        super().__init__(x)
        self._watch = isinstance(x, str) and x.endswith(':exploration:split-v1')

    def getrandbits(self, k):  # keeps CPython's _randbelow on getrandbits, so choice() draws exactly as random.Random does
        return super().getrandbits(k)

    def random(self):
        u = super().random()
        if self._watch:
            Logged.log.append(u)
        return u


class Shim:
    Random = Logged


def trained_envs():
    for env in envs((2, 3, 4), range(4)):
        if env.legal_actions(env.initial_state()):
            yield env


@pytest.mark.parametrize('eps_min,decay', SCHEDULES)
def test_recorder_changes_nothing_and_replays_epsilon_draws(monkeypatch, eps_min, decay):
    hp = {**BASE, 'epsilon_min': eps_min, 'epsilon_decay': decay}
    checked = 0
    for seed, env in enumerate(trained_envs(), start=1):
        episodes = 120
        plain = ft.FastTrainEnv(env)
        q0, t0, i0 = v23.train(plain, seed, hp, episodes)
        Logged.log = []
        monkeypatch.setattr(q_trainer, 'random', Shim)
        fast = ft.FastTrainEnv(env)
        schedule = r5.epsilon_schedule(hp, episodes)
        rec = r5.ExplorationRecorder(fast, schedule, seed)
        decisions = []
        original = rec.sampled_transition

        def spy(state, action_id, rng):
            before = rec._explore.getstate()
            probe = random.Random()
            probe.setstate(before)
            decisions.append(probe.random())
            return original(state, action_id, rng)
        rec.sampled_transition = spy
        q1, t1, i1 = v23.train(rec, seed, hp, episodes)
        monkeypatch.undo()
        drop = lambda d: {k: v for k, v in d.items() if k != 'training_seconds'}  # noqa: E731
        assert q1 == q0 and t1 == t0 and drop(i1) == drop(i0) and fast.stats == plain.stats
        assert decisions == Logged.log  # same exploration values, same order, one per decision step
        assert sum(v[0] for v in rec.visits.values()) == sum(t1.values()) == len(decisions)
        assert len(rec.goals) == episodes
        assert {k for k in rec.first_try} == set(t1)
        assert set(rec.first_explore) <= set(rec.first_try)
        checked += 1
    assert checked > 5


def test_epsilon_schedule_matches_trainer_update():
    hp = {**BASE, 'epsilon_min': 0.2, 'epsilon_decay': 0.2 ** (1 / 3000)}
    s = r5.epsilon_schedule(hp, 10000)
    eps = 1.0
    for t in range(10000):
        assert s[t] == eps
        eps = max(0.2, eps * hp['epsilon_decay'])
    assert s[0] == 1.0 and s[-1] == 0.2


# ---- registered selection rules (scripts/reward_reference_r5_select.decide) on synthetic summaries ---------------------------
spec_sel = importlib.util.spec_from_file_location('r5sel', ROOT / 'scripts' / 'reward_reference_r5_select.py')
r5sel = importlib.util.module_from_spec(spec_sel)
spec_sel.loader.exec_module(r5sel)
SEL = {'baseline_config': 'C0', 'improvement_min': 1.0, 'group_worsening_max': 1.0, 'tau': 0.5, 'far_from_dp': 5.0}


def summ(gaps, sd=1.0, seconds=100.0, episodes=10000, eps=0.2, eligible=True):
    return {'group_gap': {str(i): g for i, g in enumerate(gaps, 1)}, 'score': sum(gaps) / len(gaps), 'worst_group_gap': max(gaps),
            'seed_sd': sd, 'training_seconds_total': seconds, 'episodes': episodes, 'epsilon_min': eps, 'eligible': eligible}


def test_acceptance_needs_one_point_and_no_group_worse_than_one_point():
    s = {'C0': summ([10.0] * 8), 'C1': summ([9.0] * 8), 'C2': summ([9.1] * 8),
         'C3': summ([5.0] * 7 + [11.5]), 'C4': summ([1.0] * 8, eligible=False)}
    steps, chosen, best, stop = r5sel.decide(s, {'C0'}, SEL)
    assert [c for c in s if s[c]['accepted']] == ['C1']  # C2 improves 0.9 only; C3 worsens group 8 by 1.5; C4 not eligible
    assert not s['C0']['accepted'] and chosen == 'C1' and best == 'C3'


def test_group_worsening_blocks_acceptance():
    s = {'C0': summ([10.0] * 8), 'C1': summ([5.0] * 7 + [11.01]), 'C2': summ([5.0] * 7 + [11.0])}
    r5sel.decide(s, {'C0'}, SEL)
    assert not s['C1']['accepted'] and s['C2']['accepted']


def test_tie_breaks_in_registered_order_with_tau():
    c0 = summ([10.0] * 8)
    # score: C1 6.0, C2 6.4 (within tau), C3 6.6 (outside) -> pool C1, C2; worst: C1 9.0, C2 7.0 -> C2 alone
    s = {'C0': c0, 'C1': summ([6.0] * 7 + [6.0], sd=0.1), 'C2': summ([6.4] * 8, sd=2.0), 'C3': summ([6.6] * 8)}
    s['C1']['worst_group_gap'] = 9.0
    steps, chosen, _, _ = r5sel.decide(s, {'C0'}, SEL)
    assert steps[0]['kept'] == ['C1', 'C2'] and steps[1]['kept'] == ['C2'] and chosen == 'C2'
    # all near-equal on score, worst and sd -> training seconds, then episodes, then epsilon_min
    s = {'C0': c0, 'C1': summ([6.0] * 8, sd=1.0, seconds=500.0, episodes=50000, eps=0.05),
         'C2': summ([6.2] * 8, sd=1.2, seconds=300.0, episodes=10000, eps=0.4),
         'C3': summ([6.1] * 8, sd=1.1, seconds=300.0, episodes=10000, eps=0.2)}
    steps, chosen, _, _ = r5sel.decide(s, {'C0'}, SEL)
    assert chosen == 'C3' and steps[-1]['order'] == ['C3', 'C2', 'C1']


def test_none_accepted_and_stop_rule():
    s = {'C0': summ([10.0] * 8), 'C1': summ([9.5] * 8)}
    _, chosen, best, stop = r5sel.decide(s, {'C0'}, SEL)
    assert chosen is None and best == 'C1' and stop is not None
    s = {'C0': summ([10.0] * 8), 'C1': summ([4.0] * 8)}
    _, chosen, best, stop = r5sel.decide(s, {'C0'}, SEL)
    assert chosen == 'C1' and stop is None
    s = {'C0': summ([10.0] * 8), 'C1': summ([5.5] * 8)}
    _, chosen, _, stop = r5sel.decide(s, {'C0'}, SEL)
    assert chosen == 'C1' and stop is not None  # accepted, but still far from DP_filtered (> 5.0)
