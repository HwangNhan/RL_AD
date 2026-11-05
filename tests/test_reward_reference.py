"""reward_reference_v1: sourced reward profiles (Rigaki et al., ICAART 2024, NetSecGame 'Reward Function').

base: +100 on reaching the goal, -1 per action actually taken, no defender (no detection, no alert, no SOC block).
defender: base + -50 when the defender ends the episode; NOT READY (no verified detection model) and must be refused.
Fixture numbers are reward arithmetic, not evidence about a real SOC.
"""
import math
import random

import pytest

from rladpath.env import reward_reference as rr
from rladpath.experiment_v2 import adaptive_gate as ag
from rladpath.experiment_v2 import pilot_v22 as pilot
from rladpath.experiment_v2 import v22
from rladpath.training.state_keys import decision_key
from test_legal_cache import CFG, P_MAX, TABLE, states, tasks

STEP = {'action_taken': True}
GOAL = {'action_taken': True, 'reached_goal': True}


def total(profile, events):
    return sum(rr.transition_reward(profile, **e)['total'] for e in events)


# ---- reward arithmetic (pure) -----------------------------------------------------------------------------------------
def test_goal_after_5_actions_is_95():
    assert total('base', [STEP] * 4 + [GOAL]) == 95


def test_goal_after_8_actions_is_92():
    assert total('base', [STEP] * 7 + [GOAL]) == 92


def test_8_actions_without_goal_is_minus_8():
    assert total('base', [STEP] * 8) == -8


def test_defender_end_at_action_3_is_minus_53_in_fixture_arithmetic():
    events = [STEP, STEP, {'action_taken': True, 'defender_terminated': True}]
    assert sum(rr.transition_reward('defender', _allow_not_ready=True, **e)['total'] for e in events) == -53


def test_goal_step_is_99_and_defender_step_is_minus_51():
    assert rr.transition_reward('base', **GOAL)['total'] == 99
    assert rr.transition_reward('defender', _allow_not_ready=True, action_taken=True, defender_terminated=True)['total'] == -51


def test_failure_has_only_the_step_cost():
    breakdown = rr.transition_reward('base', action_taken=True, action_succeeded=False)
    assert breakdown['total'] == -1 and 'failure' not in breakdown


def test_dead_end_and_horizon_have_no_extra_penalty():
    assert rr.transition_reward('base', action_taken=True, dead_end=True)['total'] == -1
    assert rr.transition_reward('base', action_taken=True, horizon_exhausted=True)['total'] == -1


def test_no_action_no_step_cost():
    assert rr.transition_reward('base', action_taken=False)['total'] == 0


def test_goal_without_an_action_is_rejected():
    with pytest.raises(ValueError):
        rr.transition_reward('base', action_taken=False, reached_goal=True)


def test_breakdown_sums_to_total():
    for event in ({}, STEP, GOAL, {'action_taken': True, 'action_succeeded': False}):
        breakdown = rr.transition_reward('base', **{'action_taken': False, **event})
        assert sum(v for k, v in breakdown.items() if k != 'total') == breakdown['total']


def test_base_rejects_defender_events():
    with pytest.raises(ValueError):
        rr.transition_reward('base', action_taken=True, defender_terminated=True)


def test_defender_profile_is_refused():
    assert rr.PROFILES['defender']['status'] == 'not_ready'
    with pytest.raises(rr.ProfileNotReady):
        rr.transition_reward('defender', action_taken=True)
    with pytest.raises(rr.ProfileNotReady):
        rr.make_reference_env('defender', CFG, TABLE, P_MAX, *next(tasks(0)))


def test_unknown_profile_is_refused():
    with pytest.raises(ValueError):
        rr.transition_reward('R3_SECURITY_AWARE_V1', action_taken=True)


def test_computation_timeout_is_inconclusive_not_an_mdp_outcome():
    result = rr.timeout_result('dp', seconds=900)
    assert result == {'status': 'inconclusive', 'reason': 'computation_timeout', 'stage': 'dp', 'seconds': 900,
                      'reward': None, 'terminal': None}


# ---- environment profile ------------------------------------------------------------------------------------------------
def envs(horizons=(2, 3, 4)):
    for seed in range(4):
        for graph, actions, task in tasks(seed):
            for horizon in horizons:
                env = rr.make_reference_env('base', CFG, TABLE, P_MAX, graph, actions, {**task, 'horizon': horizon})
                if env.actions_dict:
                    yield env


def test_base_env_has_no_hidden_defender():
    checked = 0
    for env in envs():
        for state in states(env, limit=150):
            assert state.alert_level == 0
            if env.is_goal(state) or state.ad_state.remaining_steps <= 0:
                continue
            for action_id in env.legal_actions(state):
                assert env.detection_probability(action_id, state.alert_level) == 0.0
                outcomes = env.outcome_distribution(state, action_id)
                assert all(not detected for _, _, detected in outcomes)
                assert abs(sum(p for p, _, _ in outcomes) - 1.0) < 1e-12
                for _, success, detected in outcomes:
                    nxt, reward, done, info = env.outcome(state, action_id, success, detected)
                    assert nxt.alert_level == 0 and info['blocked'] is False and info['detected'] is False
                    assert reward == info['reward_breakdown']['total'] == (99.0 if info['is_goal'] else -1.0)
                    checked += 1
                with pytest.raises(ValueError):
                    env.outcome(state, action_id, True, True)
    assert checked > 0


def test_abandon_and_illegal_actions_carry_no_hidden_penalty():
    env = next(envs())
    assert env.abandon(env.initial_state()) == (0.0, True)
    with pytest.raises(ValueError):
        env.sampled_transition(env.initial_state(), '__not_an_action__', random.Random(0))
    illegal = sorted(set(env.actions_dict) - set(env.legal_actions(env.initial_state())))
    if illegal:
        with pytest.raises(ValueError):
            env.sampled_transition(env.initial_state(), illegal[0], random.Random(0))
    with pytest.raises(NotImplementedError):
        env.expected_transition(env.initial_state(), sorted(env.actions_dict)[0])


def test_sampled_episode_return_matches_hand_count():
    episodes = 0
    for env in envs((3, 4)):
        rng = random.Random(7)
        for _ in range(20):
            state, actions_taken, rewards, goal = env.initial_state(), 0, [], 0
            while True:
                legal = env.legal_actions(state)
                if not legal:
                    rewards.append(env.abandon(state)[0])
                    break
                state, reward, done, info = env.sampled_transition(state, rng.choice(legal), rng)
                actions_taken += 1
                rewards.append(reward)
                goal += info['is_goal']
                if done:
                    break
            assert goal <= 1
            assert actions_taken <= env.max_steps
            assert sum(rewards) == 100 * goal - actions_taken
            episodes += 1
    assert episodes > 0


def test_dp_and_evaluator_share_reward_transition_and_horizon():
    compared = 0
    for env in envs():
        dp = ag.solve_with_action_values(env)
        value, goal = pilot.exact_policy_value(env, pilot.dp_chooser(env, dp))
        assert abs(value - dp[env.decision_key(env.initial_state())]['value']) < 1e-9
        assert 0.0 <= goal <= 1.0
        assert value <= 100 - 1 + 1e-9  # at least one action is needed to reach a goal that is not the entry
        assert value >= -env.max_steps - 1e-9
        compared += 1
    assert compared > 0


def test_reverse_replay_uses_recorded_transition_rewards():
    from rladpath.experiment_v2 import v23
    env = next(e for e in envs((3,)) if e.legal_actions(e.initial_state()) and not e.is_goal(e.initial_state()))
    recorded = []

    class Recorder:
        def __init__(self, inner):
            self._inner = inner

        def __getattr__(self, name):
            return getattr(self._inner, name)

        def sampled_transition(self, state, action_id, rng):
            out = self._inner.sampled_transition(state, action_id, rng)
            recorded.append((decision_key(state, self._inner, 'decision-v3'), action_id, out[1], out[2]))
            return out

    hp = {'alpha': 0.5, 'gamma': 1.0, 'epsilon_start': 1.0, 'epsilon_min': 0.05, 'epsilon_decay': 0.999,
          'alpha_schedule': 'visit', 'exploration': 'epsilon_greedy', 'reverse_episode_replay': True, 'reverse_replay_passes': 1}
    q_table, _, _ = v23.train(Recorder(env), 1, hp, 1)
    assert recorded and all(r in (-1.0, 99.0) for _, _, r, _ in recorded)
    key, action, reward, done = recorded[-1]
    assert done and sum(1 for k, a, _, _ in recorded if (k, a) == (key, action)) == 1
    # terminal transition: forward update with rate 0.5/sqrt(1) toward its own reward, then one reverse pass with rate
    # 0.5/sqrt(2) toward the same recorded reward. Using the episode return instead would give a different value.
    forward = 0.5 * reward
    expected = forward + 0.5 / math.sqrt(2) * (reward - forward)
    assert q_table[key][action] == pytest.approx(expected, abs=1e-12)


def test_historical_profile_is_unchanged():
    graph, actions, task = next(tasks(0))
    old = v22.make_env22(CFG, TABLE, P_MAX, graph, actions, task)
    assert old.reward_config['failure_penalty'] == -5.0 and old.reward_config['dead_end_penalty'] == -10.0
    assert old.v3['soc_block_penalty'] == 50.0 and old.alert_threshold == 3
    assert old.abandon(old.initial_state()) == (-10.0, True)
