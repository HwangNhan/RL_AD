"""reward_profile_rigaki_goel_v1: R = -1 + 100*I(goal) - 50*I(detected); masked/no action = 0; no dead-end/horizon extra;
solver deadline = inconclusive (not an MDP outcome)."""
import pytest

from rladpath.env import grounded_exact_eval_v2 as ev
from rladpath.env import grounded_fixture_v2 as fx
from rladpath.env import reward_grounded_v2 as rw


def total(**kw):
    return rw.transition_reward(**kw)['total']


def test_normal_success_is_minus_1():
    assert total(action_taken=True) == -1


def test_failure_is_minus_1():
    breakdown = rw.transition_reward(True)
    assert breakdown['total'] == -1 and set(breakdown) == {'step', 'goal', 'detection', 'total'}


def test_goal_is_plus_99():
    assert total(action_taken=True, reached_goal=True) == 99


def test_detection_is_minus_51():
    assert total(action_taken=True, detected=True) == -51


def test_masked_or_no_action_is_0():
    assert total(action_taken=False) == 0


def test_dead_end_adds_nothing():
    assert total(action_taken=True, dead_end=True) == -1


def test_horizon_exhausted_adds_nothing():
    assert total(action_taken=True, horizon_exhausted=True) == -1


def test_detection_has_priority_over_a_goal_reported_on_the_same_step():
    assert total(action_taken=True, reached_goal=True, detected=True) == -51


def test_goal_or_detection_without_an_action_is_rejected():
    with pytest.raises(ValueError):
        rw.transition_reward(False, reached_goal=True)
    with pytest.raises(ValueError):
        rw.transition_reward(False, detected=True)


def test_breakdown_sums_to_total():
    for kw in ({'action_taken': False}, {'action_taken': True}, {'action_taken': True, 'reached_goal': True},
               {'action_taken': True, 'detected': True}, {'action_taken': True, 'reached_goal': True, 'detected': True}):
        b = rw.transition_reward(**kw)
        assert b['step'] + b['goal'] + b['detection'] == b['total']


def test_constants_come_from_the_reward_function():
    assert (rw.R_STEP, rw.R_GOAL_STEP, rw.R_DETECTED) == (-1.0, 99.0, -51.0)


def test_old_reward_reference_v1_is_not_touched_by_this_profile():
    from rladpath.env import reward_reference as rr
    assert rr.PROFILES['base']['goal'] == 100.0 and rr.PROFILES['defender']['status'] == 'not_ready'


def test_env_rewards_by_outcome_on_the_fixture():
    env = fx.make_env()
    s0 = env.initial_state()
    assert env.outcome(s0, 'a2', 'success')[1] == -1      # normal success
    assert env.outcome(s0, 'a2', 'failure')[1] == -1      # failure
    assert env.outcome(s0, 'a1', 'success')[1] == 99      # goal
    assert env.outcome(s0, 'a1', 'detected')[1] == -51    # detection


def test_dead_end_and_horizon_add_nothing_in_the_env():
    env = fx.make_env(horizon=1)
    s0 = env.initial_state()
    nxt, reward, done, info = env.outcome(s0, 'a2', 'success')  # A controlled, no step left
    assert done and info['terminal_reason'] == 'horizon' and reward == -1
    env = fx.make_env(horizon=3)
    s1 = env.outcome(env.initial_state(), 'a1', 'failure')[0]  # a1 masked, only a2 left
    s2, reward, done, info = env.outcome(s1, 'a2', 'failure') # a2 masked too: no legal action
    assert done and info['terminal_reason'] == 'dead_end' and reward == -1


def test_abandon_without_an_action_is_0():
    env = fx.make_env()
    assert env.abandon(env.initial_state()) == (0.0, True)


def test_solver_timeout_is_inconclusive_not_a_terminal():
    record = rw.solver_timeout('dp', 12.0)
    assert record['status'] == 'inconclusive' and record['reward'] is None and record['terminal'] is None


def test_a_past_deadline_raises_timeout_in_dp_and_evaluation():
    env = fx.make_env()
    with pytest.raises(ev.Timeout):
        ev.solve(env, deadline=0.0)
    with pytest.raises(ev.Timeout):
        ev.evaluate(env, ev.smallest_id_chooser(env), deadline=0.0)


def test_horizon_exhaustion_is_an_mdp_terminal_not_a_solver_timeout():
    env = fx.make_env(horizon=1)
    result = ev.evaluate(env, ev.smallest_id_chooser(env))  # a1 at the only step: horizon ends it, no Timeout
    assert result['return'] == pytest.approx(-1 + 100 * 0.7 - 50 * 0.1)
