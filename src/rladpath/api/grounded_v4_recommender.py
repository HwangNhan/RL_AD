"""Automatic task recommendation, selector contract goal-a-v4-topology-selector-v2.

Selector v1 (goal-a-v4-topology-selector-v1, `grounded_v4_selector.survey`) recommends by a fixed profile priority
(MIXED > GPO > KERBEROS > ACL > FULL), then the shortest d*, then the stable identity; the route / branch / bypass analysis of
the task profiles was only displayed. Selector v2 ranks every reachable surveyed pair by pre-training topology features only
and binds the recommendation to the resource gate: the recommended task is the first ranked candidate whose FULL_PROFILE
build passes the gate. Nothing here reads a Q table, a return, a DP value, P(goal), P(detected), a verified choke or any
post-training outcome; no name, SID or dataset is special-cased.

Lexicographic ranking (smaller key = better):
  A. two or more representative routes;
  B. two or more distinct first actions, or a branch point;
  C. bypass routes or actions shared by every route (useful for choke analysis), with two or more routes;
  D. more technique (action) types;
  E. d* >= 3;
  F. more modeled actions (always within the budget: an estimate over it is rejected before ranking matters);
  G. not a mid-route start (another start's routes gain this start's principal), then fewer initial privileges;
  H. smaller resource estimate;
  I. stable task identity (entry, target).
"""
from __future__ import annotations

from . import grounded_v4_resource_gate as rg

SELECTOR_CONTRACT = 'goal-a-v4-topology-selector-v2'
RECOMMENDED, NONE = 'RECOMMENDED', 'NO_RECOMMENDABLE_TASK'
MAX_GATE_CHECKS = 8
_PROFILE_ORDER = ('ACL_PROFILE', 'KERBEROS_PROFILE', 'GPO_PROFILE', 'MIXED_PROFILE', 'FULL_PROFILE')


def features(row):
    """Pre-training features of one surveyed pair (from the survey row and its topology profile)."""
    p = row.get('profile') or {}
    return {'dStar': int(p.get('dStar') or 0), 'modeledActionCount': int(p.get('modeledActions') or 0),
            'representativeRouteCount': int(p.get('routeCount') or 0),
            'distinctFirstActionCount': int(p.get('distinctFirstActionCount') or 0),
            'branchPointCount': int(p.get('decisionPoints') or 0), 'bypassRouteCount': int(p.get('bypassRoutes') or 0),
            'techniqueTypeCount': len(set(p.get('actionTypes') or [])), 'sharedSuffixCount': len(p.get('sharedActions') or []),
            'initialPrivilegeCount': int(p.get('initialPrivilegeCount') or 0),
            'midRouteStart': bool(p.get('intermediateOf')),
            'estimatedStateCount': int(p.get('estimatedStateCount') or 0),
            'estimatedActionCount': int(p.get('estimatedActionCount') or p.get('modeledActions') or 0),
            'countsAreLowerBounds': bool(p.get('countsAreLowerBounds')),
            'stableTaskIdentity': [row['entry'], row['target']]}


def eligible(row):
    p = row.get('profile') or {}
    return (row.get('status') == 'reachable' and p.get('status') == 'reachable' and int(p.get('dStar') or 0) >= 1
            and int(p.get('modeledActions') or 0) >= 1)


def rank_key(f):
    routes = f['representativeRouteCount']
    return (-(routes >= 2),
            -(f['distinctFirstActionCount'] >= 2 or f['branchPointCount'] >= 1),
            -(routes >= 2 and (f['bypassRouteCount'] >= 1 or f['sharedSuffixCount'] >= 1)),
            -f['techniqueTypeCount'],
            -(f['dStar'] >= 3),
            -f['modeledActionCount'],
            (f['midRouteStart'], f['initialPrivilegeCount']),
            (f['estimatedStateCount'], f['estimatedActionCount']),
            tuple(f['stableTaskIdentity']))


def reasons(f, gate=None):
    out = [f"{f['representativeRouteCount']} representative route(s)",
           f"{f['distinctFirstActionCount']} distinct first action(s), {f['branchPointCount']} branch point(s)",
           f"{f['bypassRouteCount']} bypass route(s), {f['sharedSuffixCount']} action(s) shared by every route",
           f"{f['techniqueTypeCount']} technique type(s)", f"d* = {f['dStar']}", f"{f['modeledActionCount']} modeled action(s)",
           ('mid-route start' if f['midRouteStart'] else 'not a mid-route start') + f", {f['initialPrivilegeCount']} initial privilege(s)"]
    if f['countsAreLowerBounds']:
        out.append('topology counts are lower bounds (exploration budget reached)')
    if gate and gate.get('status') == rg.OK:
        out.append(f"resource gate passed: {gate.get('observedStates')} universe states ≤ {gate.get('stateLimit')}, "
                   f"{gate.get('observedActions')} actions ≤ {gate.get('actionLimit')}")
    return out


def _lower_bound_rejection(f, budget):
    """Sound early rejection: explored states / actions are a subset of the worker's universe, so an estimate over the budget
    already proves the universe is over it (whether or not the counts are lower bounds)."""
    if f['estimatedStateCount'] > budget['maxUniverseStates'] or f['estimatedActionCount'] > budget['maxUniverseActions']:
        return {'status': rg.EXCEEDED, 'trainable': False, 'stage': 'topology_lower_bound',
                'observedStatesLowerBound': f['estimatedStateCount'], 'observedActions': f['estimatedActionCount'],
                'stateLimit': budget['maxUniverseStates'], 'actionLimit': budget['maxUniverseActions'],
                'resourceGateContract': rg.RESOURCE_GATE_CONTRACT}
    return None


def _selector_profile(row):
    profiles = (row.get('profile') or {}).get('selectorProfiles') or []
    return next((p for p in _PROFILE_ORDER if p in profiles), 'FULL_PROFILE')


def _estimate(gate):
    keys = ('status', 'stage', 'observedStates', 'observedStatesLowerBound', 'observedActions', 'stateLimit', 'actionLimit', 'exact')
    return {k: gate.get(k) for k in keys} if gate else None


def _task(row, rank, f, gate):
    return {'entry': row['entry'], 'entryName': row.get('entryName'), 'target': row['target'], 'targetName': row.get('targetName'),
            'selectorProfile': _selector_profile(row), 'lexicographicRank': rank, 'features': f,
            'recommendationReasons': reasons(f, gate), 'resourceStatus': gate['status'] if gate else rg.UNKNOWN,
            'resourceEstimate': _estimate(gate)}


def recommend(rows, gate, *, budget=None, max_checks=MAX_GATE_CHECKS):
    """`gate(row)` returns a resource-gate decision for the row's pair. Candidates are tried in rank order; the first one that
    passes is recommended. A candidate whose gate is not OK (too large, unknown, cancelled) is never recommended."""
    budget = budget or rg.BUDGET
    ranked = sorted(((rank_key(features(r)), r) for r in rows if eligible(r)), key=lambda x: x[0])
    chosen, rejected, alternatives, checks = None, [], [], 0
    for rank, (_, row) in enumerate(ranked, 1):
        f = features(row)
        early = _lower_bound_rejection(f, budget)
        if early:
            rejected.append({**_task(row, rank, f, early), 'stage': early['stage'],
                             'reason': 'resource estimate already over the operational budget'})
            continue
        if chosen is not None or checks >= max_checks:
            alternatives.append(_task(row, rank, f, None))
            continue
        decision = gate(row)
        checks += 1
        if decision.get('status') == rg.OK and decision.get('trainable'):
            chosen = _task(row, rank, f, decision)
        else:
            why = ('resource budget exceeded at ' + str(decision.get('stage'))) if decision.get('status') == rg.EXCEEDED else \
                  ('resource status unknown (' + str(decision.get('stage')) + ')')
            rejected.append({**_task(row, rank, f, decision), 'stage': decision.get('stage'), 'reason': why})
    return {'selectorContract': SELECTOR_CONTRACT, 'resourceGateContract': rg.RESOURCE_GATE_CONTRACT,
            'budgetVersion': budget['budgetVersion'], 'status': RECOMMENDED if chosen else NONE, 'recommendedTask': chosen,
            'alternatives': alternatives, 'rejected': rejected, 'candidates': len(ranked), 'gateChecks': checks}
