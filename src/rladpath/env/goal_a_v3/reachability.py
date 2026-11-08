"""Topology-only, bounded and fixed-point reachability for the v3 state model."""

from dataclasses import dataclass, replace

from .model import MAX_UNIVERSE_STATES, SpaceExplosion, V3State


@dataclass(frozen=True)
class StructuralReachability:
    reachable: bool
    final_state: V3State
    witness_actions: tuple[str, ...]
    effects_added: int
    legal_action_scans: int


def bounded_shortest_distance(base, horizon, *, max_states=MAX_UNIVERSE_STATES):
    if horizon < 0 or max_states < 1:
        raise ValueError('horizon must be nonnegative and max_states positive')
    initial = replace(base.initial_state(), remaining_steps=horizon)
    seen = {initial.key()}
    if base.is_goal(initial):
        return 0, 1
    frontier = [initial]
    for depth in range(1, horizon + 1):
        next_frontier = []
        for state in frontier:
            for action in sorted(base.get_available_actions(state)):
                successor = base.successor(state, action)
                key = successor.key()
                if key not in seen:
                    seen.add(key)
                    if len(seen) > max_states:
                        raise SpaceExplosion('bounded reachability state limit exceeded')
                    if base.is_goal(successor):
                        return depth, len(seen)
                    next_frontier.append(successor)
        frontier = next_frontier
        if not frontier:
            break
    return None, len(seen)


_FIELDS = ('accounts', 'admin_hosts', 'members_added', 'granted', 'owned')


def structural_closure(base, *, max_effects=MAX_UNIVERSE_STATES):
    if max_effects < 0:
        raise ValueError('max_effects must be nonnegative')
    state = replace(base.initial_state(), remaining_steps=max_effects + 1)
    witness, effects, scans = [], 0, 0
    while not base.is_goal(state):
        scans += 1
        changed = False
        for action in sorted(base.get_available_actions(state)):
            successor = base.successor(state, action)
            delta = 0
            for name in _FIELDS:
                before, after = getattr(state, name), getattr(successor, name)
                if not before <= after:
                    raise AssertionError(f'non-monotone successful transition: {name}')
                delta += len(after - before)
            if delta:
                effects += delta
                if effects > max_effects:
                    raise SpaceExplosion('structural reachability effect limit exceeded')
                state = successor
                witness.append(action)
                changed = True
                break
        if not changed:
            break
    return StructuralReachability(base.is_goal(state), state, tuple(witness), effects, scans)
