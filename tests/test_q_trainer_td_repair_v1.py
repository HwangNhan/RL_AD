"""td_repair_v1 trainer: defaults equal the counted-v1 trainer (C5 path) bit for bit; alpha floor; replay passes; forced minimum
trials (behaviour only, inside the filter's offer, ties by the exploration stream); no DP / probability / baseline read."""
import ast
import inspect
import math
import pickle
import random

import pytest

from rladpath.env import grounded_fixture_v2 as fx
from rladpath.training import grounded_q_trainer_v2 as gq
from rladpath.training import q_trainer_counted as qc
from rladpath.training import q_trainer_td_repair_v1 as tr

HP = {'alpha': 0.5, 'alpha_schedule': 'visit', 'gamma': 1.0, 'epsilon_start': 1.0, 'epsilon_min': 0.4,
      'epsilon_decay': 0.999, 'reverse_episode_replay': True, 'reverse_replay_passes': 1, 'exploration': 'count_based'}


def sha(q):
    return pickle.dumps(q, protocol=4)


def view(horizon=3):
    return gq.TrainView(fx.make_env(horizon=horizon), True)


@pytest.mark.parametrize('n,expected_floor,expected_plain', [(1, 0.5, 0.5), (10, 0.5 / math.sqrt(10), 0.5 / math.sqrt(10)),
                                                             (100, 0.05, 0.05), (1000, 0.05, 0.5 / math.sqrt(1000)),
                                                             (10000, 0.05, 0.005)])
def test_alpha_floor_values(n, expected_floor, expected_plain):
    assert tr.rate_of(0.5, 'visit', n, 0.05) == pytest.approx(expected_floor)
    assert tr.rate_of(0.5, 'visit', n, None) == pytest.approx(expected_plain)


@pytest.mark.parametrize('seed', [1, 2, 3])
def test_defaults_equal_the_counted_c5_trainer(seed):
    old = qc.train(view(), seed, HP, 400, counter_mode='c5_shared')
    new = tr.train(view(), seed, HP, 400)
    assert sha(old[0]) == sha(new[0])
    assert old[1]['episode_returns'] == new[1]['episode_returns']
    assert old[1]['online_q_updates'] == new[1]['online_q_updates'] and old[1]['replay_q_updates'] == new[1]['replay_q_updates']


def test_replay_passes_4_equals_the_counted_trainer_with_4_passes():
    old = qc.train(view(), 1, {**HP, 'reverse_replay_passes': 4}, 300, counter_mode='c5_shared')[0]
    assert sha(old) == sha(tr.train(view(), 1, HP, 300, reverse_replay_passes=4)[0])


def test_floor_only_changes_learning_not_the_first_updates():
    q_plain, tel_plain = tr.train(view(), 1, HP, 300)
    q_floor, tel_floor = tr.train(view(), 1, HP, 300, alpha_floor=0.05)
    assert tel_plain['environment_steps'] > 0 and tel_floor['episodes_completed'] == 300
    assert sha(q_plain) != sha(q_floor)  # the floor binds once n > 100 on the fixture's start state


def test_hooks_do_not_change_training():
    plain = tr.train(view(), 1, HP, 300, alpha_floor=0.05, forced_min_trials=2)[0]
    seen = {}
    hooked, tel = tr.train(view(), 1, HP, 300, alpha_floor=0.05, forced_min_trials=2, checkpoints=(10, 300),
                           on_checkpoint=lambda e, q, info: seen.setdefault(e, (q, info)), record_targets=True)
    assert sha(plain) == sha(hooked) and set(seen) == {10, 300} and sha(seen[300][0]) == sha(hooked)
    assert sum(len(v) for v in tel['targets'].values()) == tel['total_q_updates']


def test_same_seed_same_q_sha():
    assert sha(tr.train(view(), 5, HP, 300, alpha_floor=0.05, reverse_replay_passes=4, forced_min_trials=2)[0]) == \
        sha(tr.train(view(), 5, HP, 300, alpha_floor=0.05, reverse_replay_passes=4, forced_min_trials=2)[0])


class Spy(gq.TrainView):
    def __init__(self, env):
        super().__init__(env, True)
        self.trials, self.log = {}, []

    def sampled_transition(self, state, action_id, rng):
        key = self._env.decision_key(state)
        offered = self.legal_actions(state)
        counts = {a: self.trials.get((key, a), 0) for a in offered}
        self.log.append((action_id, offered, counts))
        self.trials[(key, action_id)] = self.trials.get((key, action_id), 0) + 1
        return super().sampled_transition(state, action_id, rng)


def test_forced_coverage_stays_in_the_filter_and_prefers_least_tried_until_min_trials():
    spy = Spy(fx.make_env(horizon=3))
    tr.train(spy, 1, HP, 200, forced_min_trials=2)
    assert spy.log
    for action, offered, counts in spy.log:
        assert action in offered
        low = min(counts.values())
        if low < 2:
            assert counts[action] == low


def test_forced_ties_use_the_exploration_stream_and_skip_the_epsilon_draw():
    spy = Spy(fx.make_env(horizon=3))
    tr.train(spy, 7, HP, 1, forced_min_trials=2)
    first_action, offered, _ = spy.log[0]
    assert first_action == random.Random('7:exploration:split-v1').choice(offered)


def test_forced_min_trials_none_equals_the_old_trainer():
    assert sha(qc.train(view(), 3, HP, 300, counter_mode='c5_shared')[0]) == sha(tr.train(view(), 3, HP, 300, forced_min_trials=None)[0])


def test_trainer_reads_no_dp_probability_or_baseline():
    tree = ast.parse(inspect.getsource(tr))
    names = {n.attr if isinstance(n, ast.Attribute) else n.id for n in ast.walk(tree) if isinstance(n, (ast.Attribute, ast.Name))}
    assert not names & {'get_action_params', 'success_probability', 'failure_probability', 'detection_probability',
                        'outcome_distribution', 'solve', 'plan_static_path', 'greedy_chooser', 'manifest_sha256'}
    imports = {a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names} | \
              {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert not [m for m in imports if m and any(f in m for f in ('exact_eval', 'static_baselines', 'diagnosis', 'adaptive_gate'))]
