"""Exact meanings of the numbers shown next to choke points (choke_semantics_alignment_v1). No training, no ranking.

Five different things, never interchangeable:
  A  expected edge-attempt occupancy   expected attempts of an edge per episode under one policy (choke_ranking_v1)
  B  probability of attempting an edge P(the policy attempts it at least once in an episode)
  C  policy P(goal)                    probability that one specific policy reaches the goal
  D  goal reachability                 whether some valid action sequence reaches the goal within H steps
  E  remediation impact                the change in the optimal attacker's results after removing edges in the simulator

`goal_reachability` answers D. It reads the model's own legal actions and successor function, the remaining steps and the removed
actions. It searches on AD states: a failure leaves the AD state unchanged and uses a step, so it can never shorten a route, and
visiting an AD state first at the smallest depth keeps the most remaining steps. `unreachable` is returned only after the whole
search space within H is exhausted; a time or state limit gives `inconclusive`. Probabilities are read only when
`positive_probability=True`, and this module is imported by neither the trainer nor the ranking.
"""
from __future__ import annotations

from collections import deque
from time import perf_counter

from rladpath.env.grounded_transition_v2 import GroundedEnv, GroundedState

SEMANTICS_VERSION = 'choke-semantics-v1'
DEFAULT_MAX_STATES = 500_000
DEFAULT_SECONDS = 30.0
OCCUPANCY_UNIT = 'expected_attempts_per_episode'
REACHABLE, UNREACHABLE, INCONCLUSIVE = 'reachable', 'unreachable', 'inconclusive'


def _result(status, env, removed, *, witness=None, explored=0, reason=None, positive=False, already_goal=False):
    edge = env.get_action_params
    known = [a for a in sorted(removed) if a in getattr(env, '_params', {})]
    return {'status': status, 'horizon': env.max_steps, 'removed_action_ids': sorted(removed), 'removed_edge_ids': [edge(a).edge_key for a in known],
            'witness_actions': witness, 'explored_state_count': explored, 'reason': reason, 'already_goal': already_goal,
            'requires_positive_success_probability': positive, 'semantics_version': SEMANTICS_VERSION}


def goal_reachability(env, removed=(), *, positive_probability=False, max_states=DEFAULT_MAX_STATES, deadline=None, goal_predicate=None):
    """Does a valid action sequence reach the goal within env.max_steps, with `removed` actions deleted?

    `goal_predicate(base_env, ad_state)` asks about another goal on the same model, for evaluation only; the default is the env's own goal."""
    removed = frozenset(removed)
    start = env.initial_state().ad_state
    is_goal = env.base_env.is_goal if goal_predicate is None else (lambda ad: goal_predicate(env.base_env, ad))
    if is_goal(start):
        return _result(REACHABLE, env, removed, witness=[], positive=positive_probability, already_goal=True)
    key = lambda ad: (ad.controlled_principals, ad.added_memberships, ad.obtained_tickets)  # noqa: E731
    seen = {key(start)}
    queue = deque([(start, ())])
    try:
        while queue:
            if deadline is not None and perf_counter() >= deadline:
                return _result(INCONCLUSIVE, env, removed, explored=len(seen), reason='time_limit', positive=positive_probability)
            ad, path = queue.popleft()
            if ad.remaining_steps <= 0:
                continue
            for action in env.available(ad):
                if action in removed or (positive_probability and env.get_action_params(action).success_probability <= 0.0):
                    continue
                state = env.next_state(GroundedState(ad), action, 'success').ad_state
                witness = path + (action,)
                if is_goal(state):
                    return _result(REACHABLE, env, removed, witness=list(witness), explored=len(seen), positive=positive_probability)
                identity = key(state)
                if identity in seen:
                    continue
                if len(seen) >= max_states:
                    return _result(INCONCLUSIVE, env, removed, explored=len(seen), reason='state_limit', positive=positive_probability)
                seen.add(identity)
                queue.append((state, witness))
    except MemoryError:
        return _result(INCONCLUSIVE, env, removed, explored=len(seen), reason='memory_limit', positive=positive_probability)
    return _result(UNREACHABLE, env, removed, explored=len(seen), positive=positive_probability)


def with_horizon(env, graph, actions, manifest, horizon):
    """The same task, graph, action set and manifest with another horizon. An evaluator's copy; the run's own env is not changed."""
    return GroundedEnv(graph, actions, env.entry_node, env.target_node, int(horizon), manifest, env.goal_mode)


def required_edges(env, *, max_states=DEFAULT_MAX_STATES, deadline=None):
    """Actions without which no action sequence reaches the goal within env.max_steps. Only actions on a witness can qualify."""
    base = goal_reachability(env, max_states=max_states, deadline=deadline)
    out = {'status': 'complete', 'horizon': env.max_steps, 'baseline': base['status'], 'required': [], 'not_required': [], 'inconclusive': [], 'semantics_version': SEMANTICS_VERSION}
    if base['status'] != REACHABLE:
        out['status'] = 'not_applicable' if base['status'] == UNREACHABLE else INCONCLUSIVE
        return out
    for action in base['witness_actions']:
        after = goal_reachability(env, {action}, max_states=max_states, deadline=deadline)
        bucket = {UNREACHABLE: 'required', REACHABLE: 'not_required', INCONCLUSIVE: 'inconclusive'}[after['status']]
        out[bucket].append(action)
    if out['inconclusive']:
        out['status'] = INCONCLUSIVE
    return out


def edge_attempt_statistics(env, choose, *, max_nodes=2_000_000):
    """A and B for a deterministic policy, from the exact outcome tree, so an edge attempted twice is not counted as probability 2.

    Returns {action: {'expected_attempts', 'attempt_probability'}}, plus 'repeat_possible': whether any branch attempts one edge twice.
    """
    expected, reached, repeat, nodes = {}, {}, False, 0
    layer = {(env.decision_key(env.initial_state()), frozenset()): (env.initial_state(), frozenset(), 1.0)}
    while layer:
        following = {}
        for state, attempted, prob in layer.values():
            nodes += 1
            if nodes > max_nodes:
                return {'status': INCONCLUSIVE, 'reason': 'node_limit', 'edges': {}, 'repeat_possible': None}
            legal = env.legal_actions(state)
            action = choose(state) if legal else None
            if action is None or action not in legal:
                continue
            expected[action] = expected.get(action, 0.0) + prob
            if action in attempted:
                repeat = True
            else:
                reached[action] = reached.get(action, 0.0) + prob
            now = attempted | {action}
            for p, kind in env.outcome_distribution(state, action):
                if p == 0.0:
                    continue
                nxt, _, done, _ = env.outcome(state, action, kind)
                if not done:
                    key = (env.decision_key(nxt), now)
                    before = following.get(key)
                    following[key] = (nxt, now, (before[2] if before else 0.0) + prob * p)
        layer = following
    return {'status': 'complete', 'reason': None, 'repeat_possible': repeat,
            'edges': {a: {'expected_attempts': expected[a], 'attempt_probability': reached.get(a, 0.0)} for a in expected}}


def edge_usage(env, occupancy, attempts, top, action_view):
    """Every edge the policy can use, ordered as `rank_edges` orders them, with the unit of each number."""
    edge_key = lambda a: env.get_action_params(a).edge_key  # noqa: E731
    ordered = sorted((a for a, v in occupancy.items() if v > 0.0), key=lambda a: (-occupancy[a], edge_key(a)))
    edges = (attempts or {}).get('edges') or {}
    rows = []
    for rank, action in enumerate(ordered, 1):
        row = {**action_view(action), 'rank': rank, 'occupancy': occupancy[action], 'in_top_k': action in top}
        if action in edges:
            row['attempt_probability'] = edges[action]['attempt_probability']
        rows.append(row)
    return rows


def removal_semantics(env, graph, actions, manifest, removed, horizons=(), *, max_states=DEFAULT_MAX_STATES, seconds=DEFAULT_SECONDS):
    """Reachability after removing exactly `removed`, at the run's own horizon and at any other stated horizon, with and without positive probability."""
    out = []
    for horizon in dict.fromkeys([env.max_steps, *horizons]):
        copy = env if horizon == env.max_steps else with_horizon(env, graph, actions, manifest, horizon)
        deadline = perf_counter() + seconds
        out.append({'horizon': horizon, 'structural': goal_reachability(copy, removed, max_states=max_states, deadline=deadline),
                    'positive_probability': goal_reachability(copy, removed, positive_probability=True, max_states=max_states, deadline=deadline)})
    return out
