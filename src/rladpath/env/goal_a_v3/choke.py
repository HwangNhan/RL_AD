"""Real-edge occupancy and candidates for v3 choke analysis."""

from rladpath.experiment_v2.choke_ranking_v1 import rank_edges as _rank_edges
from .adapter import require_real_action_id


def edge_candidates(env, allowlist=None):
    candidates = set(env.actions_dict)
    if allowlist is not None:
        for action in allowlist:
            require_real_action_id(action)
        candidates.intersection_update(allowlist)
    return candidates


def policy_occupancy(env, choose):
    occupancy = {}
    layer = {env.decision_key(env.initial_state()): (env.initial_state(), 1.0)}
    while layer:
        next_layer = {}
        for state, reach in layer.values():
            action = choose(state)
            if action is None or env.is_stop_action(action):
                continue
            if action not in env.real_legal_actions(state):
                raise ValueError(f'illegal policy action: {action!r}')
            occupancy[action] = occupancy.get(action, 0.0) + reach
            for probability, kind in env.outcome_distribution(state, action):
                if probability == 0:
                    continue
                successor, _, done, _ = env.outcome(state, action, kind)
                if not done:
                    key = env.decision_key(successor)
                    previous = next_layer.get(key)
                    next_layer[key] = (successor, (previous[1] if previous else 0.0) + reach * probability)
        layer = next_layer
    return occupancy


def exact_policy_occupancy(env, choose, *, deadline=None):
    from time import perf_counter
    occupancy = {}
    terminal = {'p_stop': 0.0, 'p_goal': 0.0, 'p_detected': 0.0, 'p_other': 0.0}
    layer = {env.decision_key(env.initial_state()): (env.initial_state(), 1.0)}
    while layer:
        if deadline is not None and perf_counter() > deadline:
            raise TimeoutError('occupancy deadline exceeded')
        next_layer = {}
        for state, reach in layer.values():
            if env.is_goal(state) or state.detected or state.ad_state.remaining_steps <= 0:
                terminal['p_goal' if env.is_goal(state) else 'p_detected' if state.detected else 'p_other'] += reach
                continue
            action = choose(state)
            if action is None or env.is_stop_action(action):
                if not env.can_stop(state):
                    raise ValueError('STOP is illegal')
                terminal['p_stop'] += reach
                continue
            if action not in env.real_legal_actions(state):
                raise ValueError(f'illegal policy action: {action!r}')
            occupancy[action] = occupancy.get(action, 0.0) + reach
            for probability, kind in env.outcome_distribution(state, action):
                if not probability:
                    continue
                successor, _, done, info = env.outcome(state, action, kind)
                mass = reach * probability
                if done:
                    terminal['p_goal' if info['is_goal'] else 'p_detected' if info['detected'] else 'p_other'] += mass
                else:
                    key = env.decision_key(successor)
                    previous = next_layer.get(key)
                    next_layer[key] = (successor, (previous[1] if previous else 0.0) + mass)
        layer = next_layer
    return {'edge_attempt_occupancy': occupancy, **terminal, 'expected_real_actions': sum(occupancy.values())}


def rank_edges(env, occupancy, k, allowlist=None):
    candidates = edge_candidates(env, allowlist)
    return _rank_edges(occupancy, candidates, k, lambda action: env.get_action_params(action).edge_key)


def alternative_edge_coverage(env, occupancy, removed):
    real = edge_candidates(env)
    for action in removed:
        require_real_action_id(action)
        if action not in real:
            raise ValueError(f'unknown remediation edge: {action!r}')
    if not set(occupancy).issubset(real):
        raise ValueError('occupancy contains a non-edge')
    total = sum(occupancy.values())
    return sum(occupancy.get(action, 0.0) for action in set(removed)) / total if total else 0.0
