"""rladpath.training.q_trainer_counted (trainer counted-v1): separated telemetry counters.

* golden: counter_mode 'c5_shared' reproduces the locked trainer (v23.train -> q_trainer.train_q_learning) bit for bit:
  Q-table, tried pairs (== action_trials), episode returns and successes;
* hand-computed counters on scripted environments: no replay, one replay pass, several passes, early terminal, horizon,
  dead end, failure, retryable and non-retryable failures;
* replay never raises environment_steps; the legacy `sum(visits)` equals total_q_updates, not environment_steps;
* counter_mode 'trials': exploration counter == real action trials; the learning-rate counter is unchanged in meaning.
"""
import pytest

from rladpath.env import reward_reference_fast_train as ft
from rladpath.experiment_v2 import v23
from rladpath.training import q_trainer_counted as qc
from rladpath.training.q_trainer import train_q_learning
from test_reward_reference_exact import envs, hand_env, U, T

BASE = {'alpha': 0.5, 'alpha_schedule': 'visit', 'gamma': 1.0, 'epsilon_start': 1.0, 'reverse_episode_replay': True,
        'reverse_replay_passes': 1, 'exploration': 'count_based'}
SCHEDULES = [(0.05, 0.99), (0.4, 0.95)]


def trained_envs():
    for env in envs((2, 3, 4), range(4)):
        if env.legal_actions(env.initial_state()):
            yield env


@pytest.mark.parametrize('eps_min,decay', SCHEDULES)
def test_c5_shared_is_bit_identical_to_the_locked_trainer(eps_min, decay):
    hp = {**BASE, 'epsilon_min': eps_min, 'epsilon_decay': decay}
    checked = 0
    for seed, env in enumerate(trained_envs(), start=1):
        q_old, tried, info = v23.train(ft.FastTrainEnv(env), seed, hp, 150)
        q_new, tel = qc.train(ft.FastTrainEnv(env), seed, hp, 150, counter_mode='c5_shared')
        assert q_new == q_old
        assert dict(tel['action_trials']) == tried
        assert tel['q_table_states'] == info['q_table_size']
        assert sum(tel['episode_successes']) / 150 == info['training_success_rate']
        assert tel['exploration_counts'] is tel['lr_counts']
        checked += 1
    assert checked > 5


def test_epsilon_greedy_fixed_alpha_without_replay_matches_the_locked_trainer():
    for seed, env in enumerate(trained_envs(), start=1):
        kw = dict(alpha=0.3, gamma=1.0, epsilon_start=1.0, epsilon_min=0.1, epsilon_decay=0.97)
        q_old, trace = train_q_learning(ft.FastTrainEnv(env), [seed], episodes_per_seed=80, rng_protocol='split-v1',
                                        alpha_schedule='fixed', state_representation='decision-v3', exploration='epsilon_greedy', **kw)
        q_new, tel = qc.train_counted(ft.FastTrainEnv(env), seed, episodes=80, alpha_schedule='fixed', exploration='epsilon_greedy', **kw)
        assert q_new == q_old and tel['episode_returns'] == trace['episode_returns']
        # without replay the locked trace field happens to equal the environment steps
        assert trace['training_interactions'] == tel['environment_steps'] == tel['total_q_updates']


class Scripted:
    """Deterministic MDP on integer states. `edges[(s, a)] = (next, reward, done, is_goal)`; `legal[s]` lists actions."""
    is_v3 = True

    def __init__(self, edges, legal, goals=(), max_steps=10, start=0):
        self.edges, self.legal, self.goals, self.max_steps, self.start = edges, legal, set(goals), max_steps, start

    def initial_state(self):
        return self.start

    def is_goal(self, state):
        return state in self.goals

    def legal_actions(self, state):
        return list(self.legal.get(state, []))

    def decision_key(self, state):
        return state

    def sampled_transition(self, state, action, rng):
        nxt, reward, done, goal = self.edges[(state, action)]
        return nxt, reward, done, {'is_goal': goal}


HP = dict(alpha=0.5, gamma=1.0, epsilon_start=1.0, epsilon_min=1.0, epsilon_decay=1.0, alpha_schedule='visit')
CHAIN = Scripted({(0, 'a'): (1, -1.0, False, False), (1, 'b'): (2, -1.0, False, False), (2, 'c'): (3, 99.0, True, True)},
                 {0: ['a'], 1: ['b'], 2: ['c']}, goals={3})


@pytest.mark.parametrize('replay,passes,expected_replay', [(False, 1, 0), (True, 1, 6), (True, 3, 18)])
def test_chain_counts_no_replay_one_pass_and_several_passes(replay, passes, expected_replay):
    _, t = qc.train_counted(CHAIN, 1, episodes=2, reverse_episode_replay=replay, reverse_replay_passes=passes, **HP)
    assert t['environment_steps'] == 6 and t['online_q_updates'] == 6
    assert t['replay_q_updates'] == expected_replay and t['total_q_updates'] == 6 + expected_replay
    assert t['episodes_started'] == t['episodes_completed'] == t['successful_episodes'] == 2
    assert t['episode_end_reasons'] == {'goal': 2, 'terminal_failure': 0, 'dead_end': 0, 'horizon': 0}
    assert t['action_trials'] == {(0, 'a'): 2, (1, 'b'): 2, (2, 'c'): 2} and t['action_trials_total'] == 6
    assert t['state_visits'] == {0: 2, 1: 2, 2: 2}
    # the locked trainer's `training_interactions` is sum(visits) == total Q updates, NOT environment steps
    assert sum(t['lr_counts'].values()) == t['total_q_updates']


def test_early_terminal_failure_stops_the_episode():
    env = Scripted({(0, 'x'): (9, -1.0, True, False), (0, 'a'): (1, -1.0, False, False)}, {0: ['x'], 1: ['a']})
    _, t = qc.train_counted(env, 1, episodes=3, reverse_episode_replay=True, **HP)
    assert t['environment_steps'] == 3 and t['replay_q_updates'] == 3 and t['successful_episodes'] == 0
    assert t['episode_end_reasons'] == {'goal': 0, 'terminal_failure': 3, 'dead_end': 0, 'horizon': 0}


def test_horizon_bounds_the_episode():
    env = Scripted({(0, 'loop'): (0, -1.0, False, False)}, {0: ['loop']}, max_steps=4)
    _, t = qc.train_counted(env, 1, episodes=2, reverse_episode_replay=True, **HP)
    assert t['environment_steps'] == 8 and t['replay_q_updates'] == 8 and t['total_q_updates'] == 16
    assert t['episode_end_reasons']['horizon'] == 2 and t['state_visits'] == {0: 8}


def test_dead_end_ends_without_an_environment_step():
    env = Scripted({(0, 'a'): (1, -1.0, False, False)}, {0: ['a'], 1: []})
    _, t = qc.train_counted(env, 1, episodes=2, **HP)
    assert t['environment_steps'] == 2 and t['episode_end_reasons']['dead_end'] == 2
    assert t['state_visits'] == {0: 2}  # the dead-end state has no decision


def test_retryable_failure_repeats_the_same_pair():
    # a failed retryable action stays legal (states 10, 11 = same position after 1, 2 failures); the third try succeeds
    env = Scripted({(0, 'r'): (10, -1.0, False, False), (10, 'r'): (11, -1.0, False, False), (11, 'r'): (12, 99.0, True, True)},
                   {0: ['r'], 10: ['r'], 11: ['r']}, goals={12})
    _, t = qc.train_counted(env, 1, episodes=1, reverse_episode_replay=True, **HP)
    assert t['environment_steps'] == 3 and t['replay_q_updates'] == 3 and t['successful_episodes'] == 1


def test_non_retryable_failure_removes_the_action():
    # 'n' fails and becomes illegal (state 20 offers only 'b'); 'b' reaches the goal
    env = Scripted({(0, 'n'): (20, -1.0, False, False), (20, 'b'): (21, 99.0, True, True)}, {0: ['n'], 20: ['b']}, goals={21})
    _, t = qc.train_counted(env, 1, episodes=2, **HP)
    assert t['action_trials'] == {(0, 'n'): 2, (20, 'b'): 2} and (20, 'n') not in t['action_trials']
    assert t['environment_steps'] == 4 and t['successful_episodes'] == 2


@pytest.mark.parametrize('edges,horizon', [([(U, T, 'ACLCapability', 'GenericAll')], 3), ([(U, T, 'ACLCapability', 'WriteDacl')], 2)])
def test_real_retryable_and_non_retryable_actions_keep_the_identities(edges, horizon):
    env = hand_env(edges, horizon, target=T)
    hp = {**BASE, 'epsilon_min': 0.4, 'epsilon_decay': 0.95}
    _, t = qc.train(ft.FastTrainEnv(env), 3, hp, 60)
    assert t['environment_steps'] == t['online_q_updates'] == t['action_trials_total']
    assert t['replay_q_updates'] == t['environment_steps']  # one replay pass replays every real transition once
    assert sum(t['episode_end_reasons'].values()) == t['episodes_completed'] == 60
    assert t['successful_episodes'] == t['episode_end_reasons']['goal']
    # the reference env reports why an episode ended; a run that never reaches the goal ends on the horizon or a dead end
    assert t['episode_end_reasons']['terminal_failure'] == 0


def test_env_reported_horizon_and_dead_end_are_classified():
    env = Scripted({(0, 'a'): (1, -1.0, False, False), (1, 'b'): (2, -1.0, True, False), (1, 'c'): (3, -1.0, True, False)},
                   {0: ['a'], 1: ['b']})
    env.sampled_transition = lambda s, a, rng: (*Scripted.sampled_transition(env, s, a, rng)[:3],
                                                {'is_goal': False, 'terminal_reason': 'horizon' if a == 'b' else None})
    _, t = qc.train_counted(env, 1, episodes=2, **HP)
    assert t['episode_end_reasons'] == {'goal': 0, 'terminal_failure': 0, 'dead_end': 0, 'horizon': 2}


def test_trials_mode_counts_exploration_by_real_samples_only():
    _, t = qc.train_counted(CHAIN, 1, episodes=3, reverse_episode_replay=True, counter_mode='trials', **HP)
    assert t['exploration_counts'] == t['action_trials'] and t['exploration_counts'] is not t['lr_counts']
    assert sum(t['lr_counts'].values()) == t['total_q_updates'] == 2 * t['environment_steps']


@pytest.mark.parametrize('passes', [1, 2])
def test_trials_counter_is_equivalent_to_c5_under_uniform_replay(passes):
    """Every real transition is replayed `passes` times, so the shared counter is (1 + passes) x the trial counter for every pair;
    the count_based argmin sets coincide and the two modes train the same table (the overnight ablation measured this too)."""
    hp = {**BASE, 'epsilon_min': 0.4, 'epsilon_decay': 0.95, 'reverse_replay_passes': passes}
    for seed, env in enumerate(trained_envs(), start=1):
        q_c5, t_c5 = qc.train(ft.FastTrainEnv(env), seed, hp, 120, counter_mode='c5_shared')
        q_tr, t_tr = qc.train(ft.FastTrainEnv(env), seed, hp, 120, counter_mode='trials')
        assert q_c5 == q_tr
        assert all(t_c5['lr_counts'][k] == (1 + passes) * n for k, n in t_c5['action_trials'].items())


def test_lr_online_replays_with_the_online_count_by_hand():
    """One CHAIN episode, alpha 0.5 visit, gamma 1. Online: Q(0,a) = -0.5, Q(1,b) = -0.5, Q(2,c) = 49.5.
    Replay (reversed) with rate 0.5 / sqrt(1): Q(2,c) = 74.25, Q(1,b) = -0.5 + 0.5 (-1 + 74.25 + 0.5) = 36.375,
    Q(0,a) = -0.5 + 0.5 (-1 + 36.375 + 0.5) = 17.4375. The shared counter would replay at 0.5 / sqrt(2) instead."""
    q, t = qc.train_counted(CHAIN, 1, episodes=1, reverse_episode_replay=True, counter_mode='lr_online', **HP)
    assert q[2]['c'] == pytest.approx(74.25) and q[1]['b'] == pytest.approx(36.375) and q[0]['a'] == pytest.approx(17.4375)
    assert t['lr_counts'] == {(0, 'a'): 1, (1, 'b'): 1, (2, 'c'): 1} and t['replay_q_updates'] == 3
    q5, _ = qc.train_counted(CHAIN, 1, episodes=1, reverse_episode_replay=True, counter_mode='c5_shared', **HP)
    assert q5[2]['c'] == pytest.approx(49.5 + 0.5 / 2 ** 0.5 * 49.5)


def test_invalid_counter_mode_is_refused():
    with pytest.raises(ValueError):
        qc.train_counted(CHAIN, 1, episodes=1, counter_mode='mixed', **HP)
