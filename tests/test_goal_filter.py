"""R3: `goal_filter.GoalFilteredEnv` only removes actions that cannot lead to the goal, and changes nothing else. Synthetic graphs."""
import pytest

from rladpath.env.goal_filter import GoalFilteredEnv
from rladpath.experiment_v2 import v22
from test_legal_cache import CFG, P_MAX, TABLE, states, tasks


def brute_force_reachable(base, ad_state):
    """Independent check: depth-first over successful transitions, no memo."""
    if base.is_goal(ad_state):
        return True
    if ad_state.remaining_steps <= 0:
        return False
    elapsed = base.max_steps - ad_state.remaining_steps
    return any(brute_force_reachable(base, base.transition(ad_state, a, elapsed)[0]) for a in base.get_available_actions(ad_state))


@pytest.mark.parametrize('seed', range(8))
def test_only_hopeless_actions_are_removed(seed):
    for graph, actions, task in tasks(seed):
        for horizon in (2, 3, 4):
            env = v22.make_env22(CFG, TABLE, P_MAX, graph, actions, {**task, 'horizon': horizon})
            if not env.actions_dict:
                continue
            wrapped = GoalFilteredEnv(env)
            base = env.base_env
            for state in states(env, limit=150):
                if env.is_goal(state) or state.ad_state.remaining_steps <= 0:
                    continue
                original, filtered = env.legal_actions(state), wrapped.legal_actions(state)
                assert set(filtered) <= set(original)
                assert bool(filtered) == bool(original)
                elapsed = base.max_steps - state.ad_state.remaining_steps
                hopeless = {a for a in original if not brute_force_reachable(base, base.transition(state.ad_state, a, elapsed)[0])}
                if hopeless == set(original):
                    assert filtered == original  # nothing to keep: the original list is offered unchanged
                else:
                    assert set(original) - set(filtered) == hopeless


def test_some_actions_are_removed_somewhere_and_transitions_are_untouched():
    removed = offered = 0
    for seed in range(8):
        for graph, actions, task in tasks(seed):
            env = v22.make_env22(CFG, TABLE, P_MAX, graph, actions, {**task, 'horizon': 3})
            if not env.actions_dict:
                continue
            wrapped = GoalFilteredEnv(env)
            for state in states(env, limit=100):
                if env.is_goal(state) or state.ad_state.remaining_steps <= 0:
                    continue
                removed += len(env.legal_actions(state)) - len(wrapped.legal_actions(state))
                offered += len(wrapped.legal_actions(state))
                for action_id in wrapped.legal_actions(state):
                    for _, success, detected in env.outcome_distribution(state, action_id):
                        assert wrapped.outcome(state, action_id, success, detected) == env.outcome(state, action_id, success, detected)
    assert removed > 0 and offered > 0
