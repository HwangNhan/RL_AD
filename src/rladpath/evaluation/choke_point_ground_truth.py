"""Independent choke-point ground truth by exact action-state enumeration.

Labels never come from BFS, Dijkstra or a learned policy. For one entry/target/goal/horizon
the engine enumerates subsequence-minimal successful action paths in the original
environment, maps them to canonical transition dependencies, and checks each candidate by
counterfactual dependency validation on a graph clone (the source graph is never mutated).
This is a check of predicted importance, not a remediation step.
"""
from __future__ import annotations

from collections import OrderedDict
from itertools import combinations
import hashlib
import json
from time import perf_counter

import networkx as nx

from rladpath.actions.evidence import action_dependency, action_evidence, membership_witness
from rladpath.security import remediate

CONTRACT_VERSION = 'choke-point-ground-truth-v1'
KIND = 'transition_dependency'
SUBTYPES = ('permission_dependency', 'observed_relation', 'capability_dependency')
INTERNAL = 'internal_dependency'
TERMINAL = 'terminal_transition'
HIGH_IMPACT_COVERAGE = 0.8
HIGH_IMPACT_REDUCTION = 0.5
PROPERTY_RELATIONS = {'KERBEROAST': 'ServicePrincipalName', 'ASREP_ROAST': 'DoesNotRequirePreAuth'}
DEFAULT_LIMITS = {'max_states': 20000, 'max_seconds': 30.0, 'max_raw_paths': 20000}


class SearchLimit(Exception):
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def _text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{field} must be a nonempty string')
    return value.strip()


def candidate_identity(subtype, source, target, relation, capability=None, object_type=None, property_guid=None):
    """Canonical, normalized dependency identity shared by every method."""
    if subtype not in SUBTYPES:
        raise ValueError(f'Unsupported dependency subtype: {subtype}')
    identity = {'kind': KIND, 'subtype': subtype, 'source': _text(source, 'source'),
                'target': _text(target, 'target'), 'relation': _text(relation, 'relation'),
                'capability': None if capability is None else _text(capability, 'capability'),
                'qualifier': {'object_type': object_type, 'property_guid': property_guid}}
    identity['key'] = '|'.join([KIND, subtype, identity['source'], identity['target'], identity['relation'],
                                identity['capability'] or '', object_type or '', property_guid or ''])
    return identity


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), default=str)
                          .encode('utf-8')).hexdigest()


def graph_fingerprint(graph):
    nodes = sorted((str(n), str(d.get('type')), str(d.get('name')), str(d.get('hasspn')),
                    str(d.get('dontreqpreauth')), str(d.get('enabled'))) for n, d in graph.nodes(data=True))
    edges = sorted((str(u), str(v), str(d.get('relation')), str(d.get('rights')))
                   for u, v, d in graph.edges(data=True))
    return _digest({'nodes': nodes, 'edges': edges})


def catalog_fingerprint(actions):
    return _digest(sorted((a['id'], a['type'], a['source'], a['target'], a.get('capability'),
                           a.get('permission_holder'), a.get('actor')) for a in actions.values()))


def _core(state):
    if hasattr(state, 'controlled_principals'):
        return (state.controlled_principals, state.added_memberships, state.obtained_tickets)
    return frozenset(state)


def _step_dependencies(graph, action, state):
    """Canonical dependencies consumed by one action in one state."""
    found = []
    if action['type'] in PROPERTY_RELATIONS:
        found.append(candidate_identity('capability_dependency', action['target'], action['target'],
                                        PROPERTY_RELATIONS[action['type']], capability=action['capability']))
    else:
        dependency = action_dependency(action)
        if dependency:
            found.append(candidate_identity('permission_dependency', dependency['source'], dependency['target'],
                                            dependency['relation'], capability=dependency['capability']))
    evidence = action_evidence(graph, action, state)
    for edge in evidence['membership_witness']:
        if edge.get('origin') == 'graph':
            found.append(candidate_identity('observed_relation', edge['source'], edge['target'], 'MemberOf'))
    return found


def _goal_dependencies(env, state):
    witness = []
    if env.goal_mode == 'MEMBERSHIP_REACHED':
        spec = env.goal_spec
        witness = membership_witness(env.G, spec['member_sid'], spec['group_sid'], state)
    elif env.goal_mode == 'PRIVILEGE_REACHED':
        for principal in sorted(getattr(state, 'controlled_principals', state)):
            if principal == env.target_node:
                break
            witness = membership_witness(env.G, principal, env.target_node, state)
            if witness:
                break
    return [candidate_identity('observed_relation', e['source'], e['target'], 'MemberOf')
            for e in witness if e.get('origin') == 'graph']


def _succeeds(env, actions):
    state = env.initial_state()
    for depth, action_id in enumerate(actions):
        try:
            state, _, terminated, truncated, info = env.transition(state, action_id, depth)
        except ValueError:
            return False
        if not info['valid_action']:
            return False
        if info['reached_target']:
            return True
        if terminated or truncated:
            return False
    return False


def _check_deadline(deadline):
    if deadline is not None and perf_counter() >= deadline:
        raise SearchLimit('timeout')


def is_subsequence_minimal(env, path, deadline=None):
    """No proper ordered subsequence of the path also reaches the goal. `deadline` (absolute perf_counter, optional,
    amendment A1_reliability_v1) raises SearchLimit('timeout') inside the combination loop; None = unchanged."""
    length = len(path)
    for size in range(length - 1, 0, -1):
        for kept in combinations(range(length), size):
            _check_deadline(deadline)
            if _succeeds(env, [path[i] for i in kept]):
                return False
    return True


PRINCIPAL_FIELDS = ('source', 'actor', 'member', 'permission_holder')


def dependency_slice(graph, actions, target, goal_mode='OBJECT_CONTROL'):
    """Reverse dependency slice: every principal an action relies on (actor, member, permission holder,
    source) becomes a prerequisite of the action's target, so chains through permission holders survive."""
    reverse = nx.DiGraph()
    reverse.add_nodes_from(graph.nodes)
    for u, v, data in graph.edges(data=True):
        if data.get('relation') == 'MemberOf':
            reverse.add_edge(v, u)

    def used(action):
        return {action[f] for f in PRINCIPAL_FIELDS if action.get(f) in graph}

    candidates = {aid: a for aid, a in actions.items()
                  if not (goal_mode == 'OBJECT_CONTROL' and a.get('type') == 'KERBEROAST') and a.get('target') in graph}
    for a in candidates.values():
        for principal in used(a):
            reverse.add_edge(a['target'], principal)
    if target not in reverse:
        return {}
    reachable = nx.descendants(reverse, target) | {target}
    return {aid: a for aid, a in candidates.items() if a['target'] in reachable}

def _raw_paths(env, limits, clock=perf_counter, use_slice=True):
    """Every first-goal action sequence of state-changing actions within the horizon."""
    sliced = (env.clone(actions_dict=dependency_slice(env.G, env.actions_dict, env.target_node, goal_mode=env.goal_mode))
              if use_slice else env.clone())
    started = clock()
    raw, dead = [], set()
    counters = {'expanded': 0, 'transitions': 0}

    def visit(state, path, depth):
        key = (_core(state), depth)
        if key in dead:
            return False
        counters['expanded'] += 1
        if counters['expanded'] > limits['max_states']:
            raise SearchLimit('max_states')
        if clock() - started > limits['max_seconds']:
            raise SearchLimit('timeout')
        found = False
        here = _core(state)
        for action_id in sliced.get_available_actions(state):
            counters['transitions'] += 1
            following, _, terminated, truncated, info = sliced.transition(state, action_id, depth)
            if not info['valid_action'] or _core(following) == here:
                continue
            if info['reached_target']:
                raw.append(path + (action_id,))
                found = True
                if len(raw) > limits['max_raw_paths']:
                    raise SearchLimit('max_states')
            elif not (terminated or truncated) and depth + 1 < env.max_steps:
                if visit(following, path + (action_id,), depth + 1):
                    found = True
        if not found:
            dead.add(key)
        return found

    try:
        visit(sliced.initial_state(), tuple(), 0)
    except SearchLimit as limit:
        return None, limit.reason, counters, len(sliced.actions_dict)
    return raw, None, counters, len(sliced.actions_dict)


def _canonical_paths(env, raw, deadline=None):
    """Subsequence-minimal, replay-valid paths, one per normalized dependency sequence."""
    by_dependencies = OrderedDict()
    replay_failures = 0
    for path in sorted(raw):
        _check_deadline(deadline)
        state = env.initial_state()
        steps = []
        try:
            for depth, action_id in enumerate(path):
                action = env.actions_dict[action_id]
                steps.append(tuple(c['key'] for c in _step_dependencies(env.G, action, state)))
                state, _, _, _, info = env.transition(state, action_id, depth)
                if not info['valid_action']:
                    raise ValueError('invalid action')
            ok = env.is_goal(state)
        except (KeyError, ValueError):
            ok = False
        if not ok:
            replay_failures += 1
            continue
        if not is_subsequence_minimal(env, path, deadline):
            continue
        steps.append(tuple(c['key'] for c in _goal_dependencies(env, state)))
        # Route identity: the set of (action type, dependencies) signatures. Reorderings of the same
        # transitions are one route; a different transition anywhere makes a different route.
        signature = frozenset((env.actions_dict[a]['type'], step) for a, step in zip(path, steps))
        by_dependencies.setdefault((signature, steps[-1]), (path, steps))
    return by_dependencies, replay_failures


def enumerate_minimal_paths(env, limits=None, use_slice=True, deadline=None):
    """`deadline` (absolute perf_counter, optional, amendment A1_reliability_v1) bounds the raw search AND the
    canonicalisation/minimality checks; running out gives inconclusive_timeout, never unreachable. None = unchanged."""
    limits = {**DEFAULT_LIMITS, **(limits or {})}
    if deadline is not None:
        limits = {**limits, 'max_seconds': max(0.0, min(float(limits['max_seconds']), deadline - perf_counter()))}
    raw, reason, counters, slice_size = _raw_paths(env, limits, use_slice=use_slice)
    if raw is None:
        return {'status': 'inconclusive_timeout' if reason == 'timeout' else 'inconclusive_max_states',
                'paths': [], 'dependencies': {}, 'counters': counters, 'slice_action_count': slice_size}
    try:
        canonical, failures = _canonical_paths(env, raw, deadline)
    except SearchLimit:
        return {'status': 'inconclusive_timeout', 'paths': [], 'dependencies': {}, 'counters': counters,
                'slice_action_count': slice_size, 'raw_path_count': len(raw), 'timed_out_in': 'canonicalisation'}
    if failures:
        return {'status': 'replay_failed', 'paths': [], 'dependencies': {}, 'counters': counters,
                'raw_path_count': len(raw), 'replay_failures': failures, 'slice_action_count': slice_size}
    paths = [{'actions': list(path), 'dependency_steps': [list(step) for step in steps]}
             for path, steps in canonical.values()]
    return {'status': 'complete_reachable' if paths else 'complete_unreachable', 'paths': paths,
            'counters': counters, 'raw_path_count': len(raw), 'replay_failures': 0,
            'slice_action_count': slice_size}


def _change(identity):
    subtype = identity['subtype']
    if subtype == 'permission_dependency':
        return {'kind': 'permission', 'permission': {k: identity[k] for k in ('source', 'target', 'relation',
                                                                              'capability')}}
    if subtype == 'observed_relation':
        return {'kind': 'membership', 'edge': {'source': identity['source'], 'target': identity['target'],
                                               'origin': 'graph'}}
    kind = {'ServicePrincipalName': 'KERBEROAST', 'DoesNotRequirePreAuth': 'ASREP_ROAST'}[identity['relation']]
    return {'kind': 'action', 'action': {'type': kind, 'target': identity['target']}}


def counterfactual_env(env, identity):
    """Clone with exactly one dependency removed and the action catalog rebuilt from it."""
    clone, actions = remediate(env.G, _change(identity))
    return env.clone(graph=clone, actions_dict=actions)


def _candidate_rows(paths, target):
    rows = OrderedDict()
    for index, path in enumerate(paths):
        for step in path['dependency_steps']:
            for key in step:
                rows.setdefault(key, set()).add(index)
    out = []
    for key, indexes in rows.items():
        parts = key.split('|')
        identity = candidate_identity(parts[1], parts[2], parts[3], parts[4], capability=parts[5] or None,
                                      object_type=parts[6] or None, property_guid=parts[7] or None)
        out.append({'identity': identity, 'scope': TERMINAL if identity['target'] == target else INTERNAL,
                    'path_indices': sorted(indexes), 'coverage': len(indexes) / len(paths)})
    return sorted(out, key=lambda row: (-row['coverage'], row['identity']['key']))


def label_task(env, max_states=None, max_seconds=None, max_raw_paths=None, use_slice=True, deadline=None):
    """`deadline` (absolute perf_counter, optional, amendment A1_reliability_v1) is shared by the base search and
    every counterfactual removal; a removal not finished in time is 'inconclusive' and makes the whole ground truth
    inconclusive. None = unchanged."""
    limits = {k: v for k, v in (('max_states', max_states), ('max_seconds', max_seconds),
                                ('max_raw_paths', max_raw_paths)) if v is not None}
    limits = {**DEFAULT_LIMITS, **limits}
    before = {'graph': graph_fingerprint(env.G), 'actions': catalog_fingerprint(env.actions_dict)}
    timed = {} if deadline is None else {'deadline': deadline}  # deadline=None calls exactly as before
    base = enumerate_minimal_paths(env, limits, use_slice=use_slice, **timed)
    result = {'contract_version': CONTRACT_VERSION, 'limits': limits, 'dependency_slice': use_slice, 'search_status': base['status'],
              'reachable_before': True if base['status'] == 'complete_reachable' else
              False if base['status'] == 'complete_unreachable' else None,
              'successful_path_count': len(base['paths']), 'paths': base['paths'],
              'replay_all_passed': base['status'] in ('complete_reachable', 'complete_unreachable'),
              'search_counters': base['counters'], 'candidates': []}
    result['ground_truth_status'] = ('complete' if base['status'] in ('complete_reachable', 'complete_unreachable')
                                     else 'inconclusive')
    if base['status'] == 'complete_reachable':
        total = len(base['paths'])
        for row in _candidate_rows(base['paths'], env.target_node):
            row['label'], row['counterfactual'] = 'not_choke_point', None
            if row['coverage'] >= HIGH_IMPACT_COVERAGE:
                if deadline is not None and perf_counter() >= deadline:
                    row['label'], row['counterfactual'] = 'inconclusive', {'status': 'inconclusive_timeout',
                                                                          'paths_after_removal': None}
                    result['ground_truth_status'] = 'inconclusive'
                    result['candidates'].append(row)
                    continue
                try:
                    after = enumerate_minimal_paths(counterfactual_env(env, row['identity']), limits,
                                                    use_slice=use_slice, **timed)
                except ValueError as error:
                    row['label'], row['counterfactual'] = 'inconclusive', {'status': 'removal_not_applicable',
                                                                          'detail': str(error)}
                    continue
                if deadline is not None and after['status'] not in ('complete_reachable', 'complete_unreachable'):
                    # deadline mode reports honestly: no reduction from an unfinished search, whole result inconclusive
                    row['label'], row['counterfactual'] = 'inconclusive', {'status': after['status'],
                                                                          'paths_after_removal': None}
                    result['ground_truth_status'] = 'inconclusive'
                    result['candidates'].append(row)
                    continue
                reduction = 1 - len(after['paths']) / total
                row['counterfactual'] = {'status': after['status'], 'paths_after_removal': len(after['paths']),
                                         'success_path_reduction': reduction}
                if after['status'] not in ('complete_reachable', 'complete_unreachable'):
                    row['label'] = 'inconclusive'
                elif after['status'] == 'complete_unreachable' and row['coverage'] == 1.0:
                    row['label'] = ('hard_internal_choke_point' if row['scope'] == INTERNAL
                                    else 'hard_terminal_transition')
                elif reduction >= HIGH_IMPACT_REDUCTION:
                    row['label'] = 'high_impact_dependency'
            result['candidates'].append(row)
    after_state = {'graph': graph_fingerprint(env.G), 'actions': catalog_fingerprint(env.actions_dict)}
    result['clone_isolation'] = {'before': before, 'after': after_state, 'source_unchanged': before == after_state}
    return result


def not_applicable_record(reason, validation_role):
    return {'contract_version': CONTRACT_VERSION, 'ground_truth_status': 'not_applicable',
            'reason': reason, 'validation_role': validation_role, 'candidates': []}
