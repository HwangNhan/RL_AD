"""Replay candidate goal witnesses without relying on sliced transitions."""
from dataclasses import replace


def replay_witness_on_full_model(base, witness, *, horizon=None):
    """Return the final original-model state and goal predicate, rejecting illegal steps.

    This validates a path, not its optimality or completeness of any slice.
    """
    if base.sliced:
        raise ValueError('witness replay requires the unsliced model')
    steps = base.max_steps if horizon is None else horizon
    if steps < 0:
        raise ValueError('horizon must be nonnegative')
    state = replace(base.initial_state(), remaining_steps=steps)
    for action in witness:
        if state.remaining_steps <= 0 or base.is_goal(state):
            raise ValueError('witness continues after termination')
        if action not in base.get_available_actions(state):
            raise ValueError(f'illegal witness action: {action}')
        state = base.successor(state, action)
    return state, base.is_goal(state)
