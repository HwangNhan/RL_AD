"""Scoped cumulative top-k intervention benchmark; unknown reachability stays unknown."""
import copy
import heapq
import itertools
import json
import random
import time
from time import perf_counter as _real_perf_counter

import networkx as nx

from rladpath.planning import plan
from rladpath.security import rank_choke_points, remediate, analysis_scope
from rladpath.actions.evidence import action_dependency
from rladpath.utils.formatters import truncate_4dp

ORACLE_LIMITS = {'max_states': 2000, 'max_seconds': 1}
INTERVENTION_MODE = 'cumulative_top_k'
_default_plan = plan


def _astar_oracle(base, max_states=2000, max_seconds=1):
    clock = _real_perf_counter()
    if hasattr(base, 'G') and hasattr(base, 'entry_node') and hasattr(base, 'target_node'):
        if not nx.has_path(base.G, base.entry_node, base.target_node):
            return {
                'status': 'unreachable',
                'reachable': False,
                'path': None,
                'path_length': None,
                'total_cost': None,
                'expanded_states': 0,
                'transitions': 0,
                'seconds': _real_perf_counter() - clock,
                'limit_reason': 'topologically_unreachable',
            }
    try:
        distances = dict(nx.single_target_shortest_path_length(base.G, base.target_node))
    except Exception:
        distances = {}

    def h(state):
        dists = [distances[u] for u in state if u in distances]
        return min(dists) if dists else 999999

    initial = base.initial_state() if hasattr(base, 'initial_state') else frozenset({base.entry_node})
    counter = itertools.count()
    queue = [(h(initial), 0, next(counter), initial, [], 0)]
    best = {(initial, 0): 0}
    expanded = 0
    transitions = 0
    while queue:
        if expanded >= max_states or _real_perf_counter() - clock >= max_seconds:
            return {
                'status': 'inconclusive',
                'reachable': None,
                'path': None,
                'path_length': None,
                'total_cost': None,
                'expanded_states': expanded,
                'transitions': transitions,
                'seconds': _real_perf_counter() - clock,
                'limit_reason': 'max_states' if expanded >= max_states else 'max_seconds',
            }
        f, g, _, state, path, depth = heapq.heappop(queue)
        if g != best.get((state, depth)):
            continue
        expanded += 1
        if base.is_goal(state):
            return {
                'status': 'found',
                'reachable': True,
                'path': path,
                'path_length': len(path),
                'total_cost': len(path),
                'expanded_states': expanded,
                'transitions': transitions,
                'seconds': _real_perf_counter() - clock,
            }
        if depth >= base.max_steps:
            continue
        for aid in base.get_available_actions(state):
            if len(queue) >= max_states * 4:
                return {
                    'status': 'inconclusive',
                    'reachable': None,
                    'path': None,
                    'path_length': None,
                    'total_cost': None,
                    'expanded_states': expanded,
                    'transitions': transitions,
                    'seconds': _real_perf_counter() - clock,
                    'limit_reason': 'frontier_budget',
                }
            transitions += 1
            nxt, _, terminated, truncated, info = base.transition(state, aid, depth)
            if (terminated or truncated) and not info['reached_target']:
                continue
            new_g = g + 1
            key = (nxt, depth + 1)
            if new_g < best.get(key, float('inf')):
                best[key] = new_g
                new_f = new_g + h(nxt)
                heapq.heappush(queue, (new_f, new_g, next(counter), nxt, path + [aid], depth + 1))
    return {
        'status': 'unreachable',
        'reachable': False,
        'path': None,
        'path_length': None,
        'total_cost': None,
        'expanded_states': expanded,
        'transitions': transitions,
        'seconds': _real_perf_counter() - clock,
    }


def _oracle_plan(env, **limits):
    base = _base(env)
    if plan is not _default_plan:
        return plan(base, **limits)
    return _astar_oracle(base, **limits)


def _base(env):
    return env.base_env if hasattr(env, 'base_env') else env


def _normalize(candidates):
    """One candidate per source revocation; path aliases never multiply frequency."""
    unique = {}
    for candidate in candidates:
        if not candidate.get('remediable', False):
            continue
        c = copy.deepcopy(candidate)
        kind = c['kind']
        if kind == 'action':
            dep = action_dependency(c['action'])
            if dep:
                c = {**c, 'kind': 'permission', 'permission': dep}
                c.pop('action', None)
                kind = 'permission'
            elif c['action']['type'] in ('ASREP_ROAST', 'KERBEROAST'):
                # Property changes are simulated model interventions, not validated
                # operational recommendations. All actors share the same revocation.
                operation = {'kind': 'property', 'target': c['action']['target'], 'type': c['action']['type']}
            else:
                raise ValueError('Unsupported candidate action remediation')
        if kind == 'permission':
            dep = c['permission']
            operation = {'kind': kind, **{key: dep[key] for key in ('source','target','relation','capability')}}
        elif kind == 'membership':
            dep = c['edge']
            if dep.get('origin', 'graph') != 'graph':
                continue
            operation = {'kind': kind, 'source': dep['source'], 'target': dep['target'], 'relation': 'MemberOf'}
        elif kind != 'action':
            continue
        identity = json.dumps(operation, sort_keys=True, separators=(',', ':'))
        c['id'] = identity
        c['operation'] = operation
        c['simulation_only'] = True
        previous = unique.get(identity)
        if previous is not None:
            indices = sorted(set(previous.get('path_indices', [])) | set(c.get('path_indices', [])))
            previous['path_indices'] = indices
            previous['paths_affected'] = len(indices)
            denominator = previous.get('unique_path_denominator', 0)
            if denominator:
                previous['path_coverage'] = len(indices)/denominator
        else:
            unique[identity] = c
    return list(unique.values())


def get_remediable_candidates(env, paths=None):
    """Shared inventory independent of policy paths, limited to supported model operations.

    paths is retained for call compatibility and deliberately does not restrict the pool.
    This is not an assertion of complete AD collection or exhaustive reachable-path coverage.
    """
    base = _base(env)
    candidates = [{'kind': 'action', 'action': action, 'remediable': True}
                  for action in base.actions_dict.values()]
    for source, target, attrs in base.G.edges(data=True):
        if attrs.get('relation') == 'MemberOf':
            candidates.append({'kind': 'membership', 'remediable': True,
                               'edge': {'source': source, 'target': target, 'relation': 'MemberOf', 'origin': 'graph'}})
    return sorted(_normalize(candidates), key=lambda c: c['id'])


def rank_by_rl_paths(env, rl_paths):
    if not rl_paths:
        return []
    return sorted(_normalize(rank_choke_points(_base(env), rl_paths)['ranking']),
                  key=lambda c: (-c.get('paths_affected', 0), c['id']))


def rank_by_planner_paths(env, algorithm='bfs', *, limits=None):
    """Single-path ranking, not multi-path frequency statistics. Dijkstra uses unit-action-v1."""
    result = plan(_base(env), algorithm=algorithm, **(limits or ORACLE_LIMITS))
    return rank_by_rl_paths(env, [result['path']]) if result['status'] == 'found' and result.get('path') else []


def rank_by_centrality(env, candidates_pool=None):
    """Sum keyed-edge betweenness for precisely the source relations revoked by an operation.

    Parallel keys split shortest-path credit in NetworkX; revoking the same right
    on several keys removes all those keys/rights, hence their credits are summed.
    """
    base = _base(env)
    scores = nx.edge_betweenness_centrality(base.G)
    candidates = _normalize(get_remediable_candidates(base) if candidates_pool is None else candidates_pool)
    for c in candidates:
        dep = c.get('permission') or c.get('edge')
        score = 0.0
        matched = []
        if dep:
            source, target = dep['source'], dep['target']
            for key, attrs in (base.G.get_edge_data(source, target) or {}).items():
                relation = attrs.get('relation')
                wanted = dep['relation']
                matches = relation == wanted and relation in ('MemberOf','AdminTo','HasSession','DCSyncCapability')
                if relation == 'ACLCapability' and wanted in ('ACLCapability','DCSyncCapability'):
                    right = 'GetChangesAll' if wanted == 'DCSyncCapability' else dep['capability']
                    matches = right in attrs.get('rights', '').split(',')
                if matches:
                    score += scores.get((source, target, key), 0.)
                    matched.append([source, target, key])
        c['centrality_score'] = score
        c['centrality_edges'] = matched
        c['centrality_basis'] = 'sum_of_revoked_source_keyed_edge_credits' if dep else 'property_operation_without_relation_edge'
    return sorted(candidates, key=lambda c: (-c['centrality_score'], c['id']))


def _apply(graph, actions, candidate):
    """Isolate each attempt; failed/no-op attempts do not advance cumulative state."""
    try:
        changed, new_actions = remediate(copy.deepcopy(graph), candidate)
        if nx.utils.graphs_equal(graph, changed):
            return graph, actions, {'candidate_id': candidate['id'], 'status': 'no_op', 'message': 'Source graph unchanged'}
        return changed, new_actions, {'candidate_id': candidate['id'], 'status': 'applied', 'message': 'Source operation applied on clone'}
    except Exception as error:
        status = 'no_op' if isinstance(error, ValueError) and 'did not change a source' in str(error) else 'error'
        return graph, actions, {'candidate_id': candidate['id'], 'status': status,
                                'error_type': type(error).__name__, 'message': str(error)}


def rank_by_greedy_reduction(env, candidates_pool, k=1, *, limits=None, diagnostics=None):
    base = _base(env)
    limits = limits or ORACLE_LIMITS
    diagnostics = diagnostics if diagnostics is not None else []
    pool = _normalize(candidates_pool)
    selected = []
    graph, actions = copy.deepcopy(base.G), dict(base.actions_dict)
    for step in range(min(k, len(pool))):
        current = _oracle_plan(base.clone(graph, actions), **limits)
        if current['status'] != 'found' or current['reachable'] is not True:
            break
        best = None
        for c in pool:
            if any(c['id'] == previous['id'] for previous in selected):
                continue
            changed, new_actions, attempt = _apply(graph, actions, c)
            attempt['selection_step'] = step
            if attempt['status'] != 'applied':
                diagnostics.append(attempt)
                continue
            if plan is _default_plan and hasattr(base, 'entry_node') and hasattr(base, 'target_node') and not nx.has_path(changed, base.entry_node, base.target_node):
                after = {'status': 'unreachable', 'reachable': False, 'path': None, 'path_length': None,
                         'expanded_states': 0, 'limit_reason': 'topologically_unreachable'}
            else:
                after = _oracle_plan(base.clone(changed, new_actions), **limits)
            attempt['before'] = current
            attempt['after'] = after
            diagnostics.append(attempt)
            blocked = current['status'] == 'found' and current['reachable'] is True and after['status'] == 'unreachable' and after['reachable'] is False
            score = 1 if blocked else 0 if after['status'] == 'found' else -1
            if best is None or score > best[0]:
                best = score, c, changed, new_actions
            if best[0] == 1:
                break
        if best is None:
            break
        _, chosen, graph, actions = best
        selected.append(chosen)
    return selected


def rank_by_random(candidates_pool, seed=42):
    candidates = _normalize(candidates_pool)
    random.Random(seed).shuffle(candidates)
    return candidates


def _pairs(result):
    return None if result['reachable'] is None else int(result['reachable'])


def evaluate_choke_point_methods(env, rl_paths, k=2, seed=42, *, max_states=2000, max_seconds=1):
    """Same scope and oracle budgets; cumulative top-k for each ranking on a fresh clone."""
    if type(k) is not int or k < 0:
        raise ValueError('k must be a nonnegative integer')
    clock = time.perf_counter()
    base = _base(env)
    limits = {'max_states': max_states, 'max_seconds': max_seconds}
    before = _oracle_plan(base, **limits)
    pool = get_remediable_candidates(base)
    pool_ids = {c['id'] for c in pool}
    shared_seconds = time.perf_counter()-clock
    scope = analysis_scope(base)
    methods = ('rl_derived','bfs_single_path','dijkstra_single_path','centrality','greedy','random')
    results = {}
    for name in methods:
        start = time.perf_counter()
        diagnostics = []
        planner_result = None
        if name == 'rl_derived':
            ranked = rank_by_rl_paths(base, rl_paths)
        elif name.endswith('_single_path'):
            planner_result = plan(base, algorithm=name.split('_')[0], **limits)
            ranked = (rank_by_rl_paths(base, [planner_result['path']])
                      if planner_result['status'] == 'found' and planner_result.get('path') else [])
        elif name == 'centrality':
            ranked = rank_by_centrality(base, pool)
        elif name == 'greedy':
            ranked = rank_by_greedy_reduction(base, pool, k, limits=limits, diagnostics=diagnostics)
        else:
            ranked = rank_by_random(pool, seed)
        ranked = [c for c in _normalize(ranked) if c['id'] in pool_ids]
        ranked_count = len(ranked)
        selected = ranked[:k]
        if planner_result is not None:
            method_status = ('ranked_path_available' if planner_result['status'] == 'found'
                             else 'inconclusive_no_ranked_path' if planner_result['status'] == 'inconclusive'
                             else 'unreachable_no_path')
        elif name == 'rl_derived':
            method_status = 'ranked_paths_available' if ranked else 'no_replayed_rl_path'
        else:
            method_status = 'ranked_candidates_available' if ranked else 'no_ranked_candidate'
        ranking_seconds = time.perf_counter()-start
        validation_start = time.perf_counter()
        graph, actions = copy.deepcopy(base.G), dict(base.actions_dict)
        attempts = []
        for candidate in selected:
            graph, actions, attempt = _apply(graph, actions, candidate)
            attempts.append(attempt)
        if plan is _default_plan and hasattr(base, 'entry_node') and hasattr(base, 'target_node') and not nx.has_path(graph, base.entry_node, base.target_node):
            after = {'status': 'unreachable', 'reachable': False, 'path': None, 'path_length': None,
                     'expanded_states': 0, 'limit_reason': 'topologically_unreachable'}
        else:
            after = _oracle_plan(base.clone(graph, actions), **limits)
        validation_seconds = time.perf_counter()-validation_start
        eligible = before['status'] == 'found' and before['reachable'] is True
        blocked = eligible and after['status'] == 'unreachable' and after['reachable'] is False
        known_after = after['status'] in ('found', 'unreachable') and after['reachable'] is not None
        reduction = float(blocked) if eligible and known_after else None
        elapsed = time.perf_counter()-start
        total = shared_seconds + elapsed
        results[name] = {'method': name, 'candidate_budget_k': k, 'intervention_mode': INTERVENTION_MODE,
            'scope': scope, 'oracle_limits': limits, 'before': before, 'after': after,
            'candidates_selected': len(selected), 'candidates_applied': sum(a['status']=='applied' for a in attempts),
            'top_candidates': [c['id'] for c in selected], 'interventions': attempts, 'ranking_diagnostics': diagnostics,
            'ranked_candidates_available': ranked_count,
            'candidate_fill_count': 0,
            'candidate_selection_basis': 'method_ranking_only',
            'method_status': method_status,
            'planner_status': planner_result['status'] if planner_result is not None else None,
            'reachable_pairs_before': _pairs(before), 'reachable_pairs_after': _pairs(after),
            'reachable_before': before['reachable'], 'reachable_after': after['reachable'],
            'reachability_reduction': reduction, 'confirmed_blocked_pairs': int(blocked),
            'blocked_pairs': int(blocked), 'after_status': after['status'],
            'resource_limits': limits,
            'false_blocked_claims': None, 'false_blocked_claims_measurement': 'not_independently_measured',
            'alternative_paths_found': after['reachable'], 'alternative_path': after.get('path'),
            'ranking_seconds': ranking_seconds, 'remediation_validation_seconds': validation_seconds,
            'shared_preprocessing_seconds': shared_seconds, 'method_seconds': elapsed,
            'analysis_time_seconds': total, 'analysis_time_display': truncate_4dp(total)}
    return {'schema_version': 2, 'candidate_budget_k': k, 'intervention_mode': INTERVENTION_MODE,
        'scope': scope, 'oracle_limits': limits, 'before': before,
        'reachable_pairs_before': _pairs(before), 'reachable_before': before['reachable'],
        'candidate_pool': {'source': 'modeled_action_catalog_and_graph_memberships', 'path_independent': True,
            'count': len(pool), 'candidate_ids': sorted(pool_ids), 'bounded_survey': False,
            'completeness': 'supported_catalog_operations_only_not_global_AD_completeness'},
        'planner_ranking': {'basis': 'single_path', 'dijkstra_cost_config': {'version':'unit-action-v1','units':'modeled action','by_type':{}}},
        'shared_preprocessing_seconds': shared_seconds, 'total_seconds': time.perf_counter()-clock,
        'timing_note': 'Per-method total includes shared pool/oracle preprocessing; greedy trial remediation/planning is included in ranking. Do not sum duplicated shared time.',
        'methods': results}
