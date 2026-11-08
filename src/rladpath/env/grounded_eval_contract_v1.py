"""One definition of the start-is-already-goal case for the active path (rl_final_completion_v1).

`grounded_exact_eval_v2` is locked by the final evidence manifest and stays byte-identical. Its `solve` treats a goal start as terminal,
while its `evaluate` asks the policy for an action anyway, because `GroundedEnv.legal_actions` does not look at the goal. This module
gives one answer for that case and delegates every other case unchanged:

    no action is taken, return = 0, P(goal) = 1, P(detected) = 0, expected actions = 0.

The identity return = 100 P(goal) - 50 P(detected) - E[actions] holds only when the goal is reached by an action. At a goal start the
100 was never paid, so `identity_error` is measured against return = 0 and `initial_goal` is set.
"""
from __future__ import annotations

from rladpath.env import grounded_exact_eval_v2 as ev

Timeout, TooManyStates = ev.Timeout, ev.TooManyStates
INITIAL_GOAL_RESULT = {'return': 0.0, 'p_goal': 1.0, 'expected_actions': 0.0, 'p_detected': 0.0, 'identity_error': 0.0, 'initial_goal': True}


def _no_action(_state):
    return None


def starts_at_goal(env):
    return env.is_goal(env.initial_state())


def solve(env, *args, **kwargs):
    if starts_at_goal(env):
        return {'value': 0.0, 'choose': _no_action, 'stats': {'decision_states': 0, 'last_step_ad_states': 0, 'actions_valued': 0, 'last_step_actions_valued': 0}, 'terminal_at_start': True, 'initial_goal': True}
    return ev.solve(env, *args, **kwargs)


def evaluate(env, choose, *args, **kwargs):
    return dict(INITIAL_GOAL_RESULT) if starts_at_goal(env) else ev.evaluate(env, choose, *args, **kwargs)


def static_path_evaluate(env, path, on_break='stop', *args, **kwargs):
    return dict(INITIAL_GOAL_RESULT) if starts_at_goal(env) else ev.static_path_evaluate(env, path, on_break, *args, **kwargs)
