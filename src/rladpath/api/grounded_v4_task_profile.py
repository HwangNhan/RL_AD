"""Topology-only profile of a reachable Goal A V4 pair, for task selection (contract goal-a-v4-task-profile-v1).

Read-only presentation layer. It does not change the survey, its pair statuses, the selector's recommendation, H = 8 or
any analysis. It explores the same bounded goal slice the survey searches (`build_goal_slice`, H = 8) in the
deterministic success-only topology: every action is assumed to succeed; no probability, reward, Q table, DP value or
run outcome is read.

An *action route* is a minimal set of modelled actions that reaches Goal A within H steps (in some executable order):
removing any one action no longer reaches the goal. Routes are enumerated breadth-first by size, so a route is recorded
only if no smaller subset of it already reached the goal. Action routes that gain the same principals (they differ only
in an equivalent variant of a step) form one *representative route*; the selection rules use representative routes. Exploration stops at a state budget; counts from a capped
exploration are lower bounds and are reported as such.
"""
from rladpath.env.goal_a_v3.model import SpaceExplosion
from rladpath.env.goal_a_v4.mdp import shortest_witness
from rladpath.env.goal_a_v4.slice import build_goal_slice

from .grounded_v4_selector import _features

PROFILE_CONTRACT = 'goal-a-v4-task-profile-v2'   # v2 adds the selector-v2 features; v1 fields unchanged
MAX_ROUTE_STATES = 20000
HORIZON = 8
SIMPLE, BRANCHED, MULTI = 'Simple', 'Branched', 'Multi-technique'
POLICY, CHOKE, DEMONSTRATION = 'policy_comparison', 'choke_analysis', 'simple_demonstration'


def _explore(base, horizon, max_states):
    """Minimal goal-reaching action sets, the explored prefix sets, the actions seen, and whether the budget was hit."""
    start = base.initial_state()
    level = {frozenset(): start}
    explored = dict(level)
    seen_actions, goals, capped = set(), [], False
    for _ in range(horizon):
        nxt = {}
        for taken, state in level.items():
            key = state.key()
            for action in base.get_available_actions(state):
                seen_actions.add(action)
                if action in taken:
                    continue
                succ = base.successor(state, action)
                if succ.key() == key:
                    continue                      # grants nothing new: never part of a minimal route
                grown = taken | {action}
                if grown in nxt or grown in explored or any(g <= grown for g in goals):
                    continue                      # already seen, or contains a smaller route
                if base.is_goal(succ):
                    goals.append(grown)
                    continue
                nxt[grown] = succ
                if len(explored) + len(nxt) >= max_states:
                    capped = True
                    break
            if capped:
                break
        explored.update(nxt)
        level = nxt
        if capped or not level:
            break
    goals = [g for g in goals if not any(o < g for o in goals)]
    return goals, explored, seen_actions, capped


def _signature(base, route):
    """Principals a route gains (targets of its actions). Two action routes with the same signature differ only in an
    equivalent variant of a step (e.g. which controlled account is added to the group): one representative route."""
    return frozenset(base.actions_dict[a].get('target') for a in route)


def _decision_points(base, explored, routes):
    """Explored prefix states where the available route actions lead to different representative routes."""
    sigs = [_signature(base, r) for r in routes]
    count = 0
    for taken, state in explored.items():
        if not any(taken <= r for r in routes):
            continue
        reach = set()
        for a in base.get_available_actions(state):
            if a in taken:
                continue
            reach.add(frozenset(s for r, s in zip(routes, sigs) if (taken | {a}) <= r) or None)
        reach.discard(None)
        count += len(reach) >= 2
    return count


def classify(*, d_star, route_count, decisions, shared, bypass, families):
    """Selection rules (general; no name or SID): complexity, purposes and the measured reason for each purpose."""
    complexity = MULTI if len(families) >= 2 else BRANCHED if route_count >= 2 else SIMPLE
    purposes, reasons = [], []
    if (decisions >= 1 or route_count >= 2) and d_star >= 3:
        purposes.append(POLICY)
        reasons.append(f'{route_count} representative route(s) and {decisions} decision point(s) where actions lead to different routes; d* = {d_star} ≥ 3')
    if route_count >= 2 and (shared or bypass):
        purposes.append(CHOKE)
        reasons.append((f'No action is shared by all {route_count} representative routes.' if not shared else
                        f'{shared} action(s) are shared by all {route_count} representative routes.') +
                       f' {bypass} route(s) avoid part of the shortest route (topology only; not a verified choke).')
    if route_count == 1:
        purposes.append(DEMONSTRATION)
        reasons.append('only one representative route: every method has to gain the same privileges')
    elif not purposes:
        purposes.append(DEMONSTRATION)
        reasons.append(f'd* = {d_star} < 3: too short for a policy comparison')
    return complexity, purposes, reasons


def task_profile(facts, entry, target, *, horizon=HORIZON, max_states=MAX_ROUTE_STATES):
    try:
        base, _ = build_goal_slice(facts, entry, target, horizon)
        witness, _ = shortest_witness(base, horizon)
    except (SpaceExplosion, RuntimeError, ValueError) as error:
        return {'profileContract': PROFILE_CONTRACT, 'status': 'profile_unavailable', 'reason': f'{type(error).__name__}: {error}'[:300]}
    if witness is None:
        return {'profileContract': PROFILE_CONTRACT, 'status': 'no_path_within_horizon'}
    if len(witness) == 0:
        return {'profileContract': PROFILE_CONTRACT, 'status': 'goal_already_satisfied'}
    routes, explored, seen_actions, capped = _explore(base, horizon, max_states)
    witness = list(witness)
    order = {a: i for i, a in enumerate(witness)}
    acts = base.actions_dict
    union = set().union(*routes) if routes else set()
    shared = set.intersection(*(set(r) for r in routes)) if routes else set()
    representative = {_signature(base, r) for r in routes}
    witness_sig = _signature(base, witness)
    bypass = [s for s in representative if s != witness_sig]
    decisions = _decision_points(base, explored, routes)
    families = _features([acts[a] for a in union]) if union else []
    complexity, purposes, reasons = classify(d_star=len(witness), route_count=len(representative), decisions=decisions,
                                             shared=len(shared), bypass=len(bypass), families=families)

    start = base.initial_state()
    first = {a for r in routes for a in r if a in set(base.get_available_actions(start))}
    groups, todo = set(), list(facts.base.member_of.get(entry, ()))
    while todo:                                   # transitive static group memberships of the start
        g = todo.pop()
        if g not in groups:
            groups.add(g)
            todo.extend(facts.base.member_of.get(g, ()))

    def view(a):
        x = acts[a]
        return {'id': a, 'type': x.get('type'), 'source': x.get('source'), 'target': x.get('target')}
    return {'profileContract': PROFILE_CONTRACT, 'status': 'reachable', 'horizon': horizon, 'dStar': len(witness),
            'modeledActions': len(seen_actions), 'routeCount': len(representative), 'actionRouteCount': len(routes),
            'countsAreLowerBounds': capped,
            # selector-v2 features (pre-training only); estimates are lower bounds of the worker's FULL_PROFILE universe
            'distinctFirstActionCount': len(first), 'branchPointCount': decisions, 'sharedSuffixCount': len(shared),
            'techniqueTypeCount': len({acts[a].get('type') for a in union}),
            'initialPrivilegeCount': 1 + len(groups),
            'estimatedStateCount': len({state.key() for state in explored.values()}), 'estimatedActionCount': len(seen_actions),
            'routeActions': len(union), 'decisionPoints': decisions, 'bypassRoutes': len(bypass),
            'sharedActions': [view(a) for a in sorted(shared, key=lambda a: (order.get(a, len(order)), a))],
            'actionTypes': sorted({acts[a].get('type') for a in union}), 'techniqueFamilies': families,
            'complexity': complexity, 'purposes': purposes, 'reasons': reasons, 'witness': [view(a) for a in witness],
            # principals gained along any route: another start that is one of them sits in the middle of this route
            'acquired': sorted({acts[a].get('target') for a in union if acts[a].get('target') not in (None, entry)})}
