import pytest

from rladpath.experiment_v2 import adaptive_gate as ag


def row(best, values):
    return {'best': best, 'value': values[best] if best else 0.0, 'values': values}


def key(alert, failed=(), controlled=('e',), steps=4):
    return ((steps, controlled, (), ()), alert, tuple(failed))


def test_alert_switch_requires_a_different_optimum_with_real_regret():
    table = {key(0): row('A', {'A': 10.0, 'B': 6.0}), key(1): row('B', {'A': 2.0, 'B': 7.0})}
    (switch,) = ag.policy_switch_states(table, min_regret=0.1)
    assert switch['type'] == 'alert_switch' and switch['both_actions_legal'] and switch['regret'] == pytest.approx(4.0)
    assert [s['action'] for s in switch['states']] == ['A', 'B']


def test_near_ties_are_not_counted_as_adaptivity():
    table = {key(0): row('A', {'A': 10.0, 'B': 9.95}), key(1): row('B', {'A': 5.0, 'B': 5.02})}
    assert ag.policy_switch_states(table, min_regret=0.1) == []


def test_same_optimum_everywhere_means_no_switch():
    table = {key(0): row('A', {'A': 10.0, 'B': 6.0}), key(1): row('A', {'A': 3.0, 'B': 1.0}), key(2): row('A', {'A': -4.0})}
    assert ag.policy_switch_states(table) == []


def test_different_ad_states_or_remaining_steps_are_not_compared_for_value_switches():
    table = {key(0, steps=4): row('A', {'A': 10.0, 'B': 6.0}), key(1, steps=3): row('B', {'A': 2.0, 'B': 7.0}),
             key(1, controlled=('e', 'x')): row('B', {'A': 2.0, 'B': 7.0})}
    assert ag.policy_switch_states(table) == []


def test_failure_value_switch_when_both_actions_stay_legal():
    table = {key(0): row('A', {'A': 10.0, 'B': 6.0}), key(0, failed=('C',)): row('B', {'A': 1.0, 'B': 5.0, 'C': -3.0})}
    table[key(0, failed=('C',))]['values'] = {'A': 1.0, 'B': 5.0}
    table[key(0)]['values'] = {'A': 10.0, 'B': 6.0}
    (switch,) = ag.policy_switch_states(table)
    assert switch['type'] == 'failure_value_switch'


def test_failure_recovery_switch_when_the_old_optimum_failed_and_is_not_retryable():
    # one step was spent on the failed attempt, so the recovery state has fewer remaining steps
    table = {key(0, steps=4): row('A', {'A': 10.0, 'B': 6.0}), key(0, failed=('A',), steps=3): row('B', {'B': 5.0})}
    (switch,) = ag.policy_switch_states(table)
    assert switch['type'] == 'failure_recovery_switch' and not switch['both_actions_legal'] and switch['regret'] is None


def test_switch_carries_occupancy_and_depth():
    table = {key(0, steps=4): row('A', {'A': 10.0, 'B': 6.0}), key(1, steps=4): row('B', {'A': 2.0, 'B': 7.0})}
    (switch,) = ag.policy_switch_states(table, occupancy={key(0, steps=4): 0.6, key(1, steps=4): 0.1}, horizon=6)
    assert switch['occupancy'] == pytest.approx(0.1) and switch['depth'] == 2
    (unseen,) = ag.policy_switch_states(table, occupancy={key(0, steps=4): 1.0}, horizon=6)
    assert unseen['occupancy'] == 0.0


class Params:
    def __init__(self, success=0.5, retryable=True):
        self.success_probability, self.retryable = success, retryable


class TwoStepEnv:
    """Tiny deterministic-structure MDP: a path [a, b]; each action succeeds with 0.5 and costs 1 when it fails."""
    max_steps = 3

    def __init__(self, retryable):
        self.retryable = retryable

    def initial_state(self):
        return (0, 0, False)  # (index done, steps used, ...)

    def decision_key(self, state):
        return state

    def legal_actions(self, state):
        return {'a', 'b'}

    def get_action_params(self, action_id):
        return Params(0.5, self.retryable)

    def abandon(self, state):
        return -10.0, True

    def outcome_distribution(self, state, action_id):
        return [(0.5, True, False), (0.5, False, False)]

    def outcome(self, state, action_id, success, detected):
        done_count, used, _ = state
        nxt = (done_count + (1 if success else 0), used + 1, False)
        goal = nxt[0] == 2
        done = goal or nxt[1] >= self.max_steps
        return nxt, (20.0 if goal else -1.0), done, {}


def test_static_path_value_is_exact_for_retryable_and_non_retryable_actions():
    # retryable: success within 3 steps for 2 successes needs paths of length 2..3
    retry = ag.static_path_value(TwoStepEnv(True), ['a', 'b'])
    stop = ag.static_path_value(TwoStepEnv(False), ['a', 'b'])
    # non-retryable: V(after a) = 0.5*20 + 0.5*(-1-10) = 4.5; V = 0.5*(-1+4.5) + 0.5*(-1-10) = -3.75
    assert stop == pytest.approx(-3.75)
    assert retry > stop
    assert ag.static_path_value(TwoStepEnv(True), None) == -10.0
