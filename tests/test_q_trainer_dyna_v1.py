"""Dyna-Q model-assisted RL (dyna-v1): planning_steps=0 equals C5 bit for bit; the model holds only observed counts; planning only
on observed pairs; no bootstrap after a terminal; failure semantics kept; separate planning RNG; no DP/probability/baseline read."""
import ast
import inspect
import pickle

import pytest

from rladpath.env import grounded_exact_eval_v2 as ev
from rladpath.env import grounded_fixture_v2 as fx
from rladpath.experiment_v2.pilot_v22 import q_chooser
from rladpath.training import grounded_q_trainer_v2 as gq
from rladpath.training import q_trainer_counted as qc
from rladpath.training import q_trainer_dyna_v1 as dq

HP = {'alpha': 0.5, 'alpha_schedule': 'visit', 'gamma': 1.0, 'epsilon_start': 1.0, 'epsilon_min': 0.4,
      'epsilon_decay': 0.999, 'reverse_episode_replay': True, 'reverse_replay_passes': 1, 'exploration': 'count_based'}


def sha(q):
    return pickle.dumps(q, protocol=4)


def view(horizon=3):
    return gq.TrainView(fx.make_env(horizon=horizon), True)


class Spy(gq.TrainView):
    def __init__(self, env):
        super().__init__(env, True)
        self.log = []

    def sampled_transition(self, state, action_id, rng):
        result = super().sampled_transition(state, action_id, rng)
        self.log.append((self._env.decision_key(state), action_id, result[1], result[3]['outcome']))
        return result


@pytest.mark.parametrize('seed', [1, 2, 3])
def test_planning_zero_reproduces_c5_bit_for_bit(seed):
    old = qc.train(view(), seed, HP, 400, counter_mode='c5_shared')
    new = dq.train(view(), seed, HP, 400, 0)
    assert sha(old[0]) == sha(new[0]) and old[1]['episode_returns'] == new[1]['episode_returns']
    assert new[1]['planning_backups'] == 0 and new[1]['model_pairs'] == 0


def test_model_probabilities_are_only_observed_counts():
    _, tel = dq.train(view(), 1, HP, 400, 5)
    for (s, a), results in tel['model'].items():
        assert sum(c for c, _ in results.values()) == tel['action_trials'][(s, a)]   # every real trial counted once, nothing else
        assert all(isinstance(c, int) and c >= 1 for c, _ in results.values())


def test_planning_only_on_observed_pairs():
    _, tel = dq.train(view(), 1, HP, 300, 20)
    assert tel['planned'] and set(tel['planned']) <= set(tel['action_trials'])
    assert tel['planning_backups'] == 20 * tel['environment_steps']


def test_terminal_results_do_not_bootstrap():
    values = {'s1': 80.0}
    results = {('s1', -51.0, True): (1, ('x',)),       # detection into a valued state: no bootstrap
               ('G', 99.0, True): (1, ('y',)),         # goal: no bootstrap
               ('s1', -1.0, False): (2, ('x',))}        # non-terminal: bootstrap
    target = dq.expected_backup(results, values.get, 1.0)
    assert target == pytest.approx(0.25 * -51.0 + 0.25 * 99.0 + 0.5 * (-1.0 + 80.0))


def test_failure_successor_keeps_the_failed_edge_and_is_non_terminal():
    env = fx.make_env(horizon=3)
    _, tel = dq.train(gq.TrainView(env, True), 1, HP, 400, 5)
    failures = [(s, a, k) for (s, a), r in tel['model'].items() for k in r if k[1] == -1.0 and not k[2] and a in k[0][1]]
    assert failures                                     # observed failures: same AD, failed edge in the successor key, done False
    for s, a, k in failures:
        assert k[0][0][1:] == s[0][1:] and k[0][0][0] == s[0][0] - 1


def test_same_seed_same_sha():
    assert sha(dq.train(view(), 4, HP, 300, 20)[0]) == sha(dq.train(view(), 4, HP, 300, 20)[0])


def test_planning_does_not_touch_the_real_rng_streams():
    hp = {**HP, 'epsilon_min': 1.0, 'epsilon_start': 1.0}   # choices then depend only on counts, never on Q
    a, b = Spy(fx.make_env(horizon=3)), Spy(fx.make_env(horizon=3))
    dq.train(a, 1, hp, 300, 0)
    dq.train(b, 1, hp, 300, 50)
    assert a.log == b.log                               # same actions, rewards, outcomes: real experience unchanged


def test_q_never_exceeds_dp_and_rewards_unchanged():
    env = fx.make_env()
    q, _ = dq.train(gq.TrainView(env, True), 1, HP, 1000, 20)
    assert ev.evaluate(env, q_chooser(env, q))['return'] <= ev.solve(env)['value'] + 1e-9
    a, b = Spy(fx.make_env()), Spy(fx.make_env())
    dq.train(a, 1, HP, 50, 0)
    dq.train(b, 1, HP, 50, 0)
    assert {r for _, _, r, _ in a.log} <= {-1.0, 99.0, -51.0}


def test_trainer_reads_no_manifest_dp_or_baseline():
    tree = ast.parse(inspect.getsource(dq))
    names = {n.attr if isinstance(n, ast.Attribute) else n.id for n in ast.walk(tree) if isinstance(n, (ast.Attribute, ast.Name))}
    assert not names & {'get_action_params', 'success_probability', 'failure_probability', 'detection_probability',
                        'outcome_distribution', 'solve', 'plan_static_path', 'greedy_chooser', 'manifest_sha256', 'successor_ad'}
    imports = {a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names} | \
              {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
    assert not [m for m in imports if any(f in m for f in ('exact_eval', 'static_baselines', 'diagnosis', 'transition_v2', 'manifest'))]
