"""Telemetry replay v1: instrumentation is behaviour-neutral (same actions, rewards, Q updates, final policy, RNG use), the
locked q_trainer path equals the counted path, no DP is read in training, and the exact diagnosis helpers are correct."""
import ast
import inspect
import pickle

import pytest

from reward_grounded_v2_diagnosis import ValueDP
from rladpath.env import grounded_exact_eval_v2 as ev
from rladpath.env import grounded_fixture_v2 as fx
from rladpath.experiment_v2.pilot_v22 import q_chooser
from rladpath.training import grounded_q_trainer_v2 as gq
from rladpath.training import grounded_telemetry_v2 as tm

HP = {'alpha': 0.5, 'alpha_schedule': 'visit', 'gamma': 1.0, 'epsilon_start': 1.0, 'epsilon_min': 0.4,
      'epsilon_decay': 0.999, 'reverse_episode_replay': True, 'reverse_replay_passes': 1, 'exploration': 'count_based'}


def spied_env(horizon=3):
    env = fx.make_env(horizon=horizon)
    calls = []
    original = env.sampled_transition

    def spy(state, action_id, rng):
        result = original(state, action_id, rng)
        calls.append((env.decision_key(state), action_id, result[1], result[3]['outcome']))
        return result
    env.sampled_transition = spy
    return env, calls


def test_recording_gives_the_same_actions_rewards_q_updates_and_policy():
    env_a, calls_a = spied_env()
    q_a, tel_a = gq.train(env_a, 1, HP, 400)
    env_b, calls_b = spied_env()
    q_b, tel_b, snaps, outcomes = tm.train_recorded(env_b, 1, HP, 400, checkpoints=(100, 400))
    assert calls_a == calls_b                                   # same action, reward and sampled-outcome sequence
    assert pickle.dumps(q_a, protocol=4) == pickle.dumps(q_b, protocol=4)  # same Q updates -> same final table
    assert tel_a['online_q_updates'] == tel_b['online_q_updates'] and tel_a['replay_q_updates'] == tel_b['replay_q_updates']
    s = fx.make_env(horizon=3)
    assert ev.evaluate(s, q_chooser(s, q_a)) == ev.evaluate(s, q_chooser(s, q_b))  # same final policy value
    assert set(snaps) == {100, 400} and snaps[400]['state_actions_tried'] >= snaps[100]['state_actions_tried']
    assert sum(outcomes.values()) == tel_b['environment_steps']


def test_locked_q_trainer_path_gives_the_same_q_table_as_the_counted_path():
    q_counted = tm.train_recorded(fx.make_env(horizon=3), 1, HP, 300, checkpoints=(100, 300))[0]
    q_locked, copies, _ = tm.train_checkpointed(fx.make_env(horizon=3), 1, HP, 300, checkpoints=(100, 300))
    assert tm.q_sha256(q_counted) == tm.q_sha256(q_locked)
    assert set(copies) == {100, 300} and tm.q_sha256(copies[300]) == tm.q_sha256(q_locked)


def test_checkpoint_copies_do_not_change_the_rng_stream():
    env_a, calls_a = spied_env()
    tm.train_checkpointed(env_a, 1, HP, 300, checkpoints=(50, 100, 300))
    env_b, calls_b = spied_env()
    tm.train_checkpointed(env_b, 1, HP, 300, checkpoints=(300,))
    assert calls_a == calls_b


def test_two_counted_runs_have_the_same_q_sha():
    assert (tm.q_sha256(tm.train_recorded(fx.make_env(horizon=3), 2, HP, 300)[0])
            == tm.q_sha256(tm.train_recorded(fx.make_env(horizon=3), 2, HP, 300)[0]))


def test_online_and_replay_update_counts_are_consistent():
    _, tel, _, _ = tm.train_recorded(fx.make_env(horizon=3), 1, HP, 300)
    trials, lr = tel['action_trials'], tel['lr_counts']
    assert all(lr[k] >= trials[k] for k in trials)
    assert sum(trials.values()) == tel['online_q_updates'] == tel['environment_steps']
    assert sum(lr.values()) - sum(trials.values()) == tel['replay_q_updates']


def test_telemetry_module_reads_no_dp_or_baseline():
    names = set()
    for node in ast.walk(ast.parse(inspect.getsource(tm))):
        if isinstance(node, ast.ImportFrom):
            names.add(node.module or '')
            names.update(a.name for a in node.names)
        elif isinstance(node, ast.Import):
            names.update(a.name for a in node.names)
    assert not [n for n in names if any(f in n for f in ('exact_eval', 'static_baselines', 'diagnosis', 'adaptive_gate', 'reward_reference_exact'))]


def test_training_is_the_same_whether_or_not_a_dp_was_built_first():
    first = tm.train_recorded(fx.make_env(horizon=3), 1, HP, 300)[0]
    env = fx.make_env(horizon=3)
    ValueDP(env).v(env.initial_state())
    assert tm.q_sha256(tm.train_recorded(env, 1, HP, 300)[0]) == tm.q_sha256(first)


def test_episode_outcome_classification():
    assert tm.episode_outcomes([99, 96, -1, -4, -51, -54, -2], horizon=4) == (2, 2)


def test_policy_states_reach_probabilities_on_the_fixture():
    env = fx.make_env()
    dp = ValueDP(env)
    states = tm.policy_states(env, lambda s: dp.best(s)[1])
    reaches = sorted(round(p, 12) for _, p in states.values())
    assert reaches == [0.05, 0.9, 1.0]  # start; A controlled (a2 success); a2 failed at E


def test_hit_probability_on_the_fixture():
    env = fx.make_env()
    choose = ev.smallest_id_chooser(env)  # a1 at the start: failure (0.2) leads to the only remaining-1 decision state
    assert tm.hit_probability(env, choose, lambda s: s.ad_state.remaining_steps == 1) == pytest.approx(0.2)
    assert tm.hit_probability(env, choose, lambda s: False) == 0.0


def test_performance_difference_identity_on_the_fixture():
    env = fx.make_env()
    dp = ValueDP(env)
    choose = ev.smallest_id_chooser(env)
    total = sum(p * (dp.v(s) - dp.q(s, choose(s))) for s, p in tm.policy_states(env, choose).values())
    assert total == pytest.approx(dp.v(env.initial_state()) - ev.evaluate(env, choose)['return'], abs=1e-12)
    assert total == pytest.approx(fx.EXPECTED['dp'] - fx.EXPECTED['smallest_id'], abs=1e-9)
