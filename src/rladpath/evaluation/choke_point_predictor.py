"""Shared choke-point candidate extraction and ranking for Q-learning, BFS and Dijkstra.

Every method hands this module replay-valid successful action sequences. The module reduces them to
subsequence-minimal sequences, normalizes them with the ground-truth dependency normalizer and ranks the primary
scope (internal permission dependencies). It never reads ground-truth labels, and nothing here is specific to a task.
"""
from __future__ import annotations

from collections import Counter, OrderedDict
import random

import networkx as nx

from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.planning import plan, replay

DEFAULT_WEIGHTS = {'coverage': 0.60, 'visit_frequency': 0.25, 'path_centrality': 0.15}
PRIMARY_SUBTYPE = 'permission_dependency'
SCHEMA_VERSION = 'choke-point-prediction-v2'
TOP_K = 3
DIJKSTRA_COSTS = {'version': 'type-weighted-v1', 'units': 'modeled action cost',
                  'by_type': {'CONTROL_OBJECT': 1, 'ADMIN_ACCESS': 1, 'DIRECTORY_REPLICATION_ACCESS': 1,
                              'SESSION_CREDENTIAL_ACCESS': 2, 'ASREP_ROAST': 2, 'KERBEROAST': 2}}


def task_env(env):
    """The shared task context: the same dependency slice for every method (target-derived, label-free)."""
    return env.clone(actions_dict=gt.dependency_slice(env.G, env.actions_dict, env.target_node,
                                                      goal_mode=env.goal_mode))


def minimize_path(env, path):
    """Greedy removal of actions that are not needed; the result is replay-valid and subsequence-minimal."""
    current = list(path)
    changed = True
    while changed:
        changed = False
        for index in range(len(current)):
            trial = current[:index] + current[index + 1:]
            if trial and gt._succeeds(env, trial):
                current, changed = trial, True
                break
    return current if gt.is_subsequence_minimal(env, current) else None


def path_dependencies(env, path):
    """Ordered canonical dependencies of one replayed path, or None when it does not replay to the goal."""
    state, steps = env.initial_state(), []
    try:
        for depth, action_id in enumerate(path):
            action = env.actions_dict[action_id]
            steps.append([d for d in gt._step_dependencies(env.G, action, state)])
            state, _, _, _, info = env.transition(state, action_id, depth)
            if not info['valid_action']:
                return None
        if not env.is_goal(state):
            return None
        steps.append(gt._goal_dependencies(env, state))
    except (KeyError, ValueError):
        return None
    ordered = OrderedDict()
    for step in steps:
        for dep in step:
            ordered.setdefault(dep['key'], dep)
    return list(ordered.values())


def _centrality(chains):
    graph = nx.DiGraph()
    for chain in chains:
        nodes = ['<entry>'] + chain + ['<goal>']
        for a, b in zip(nodes, nodes[1:]):
            graph.add_edge(a, b)
    if graph.number_of_nodes() < 3:
        return {}
    return nx.betweenness_centrality(graph, normalized=True)


def rank_candidates(env, evidence, weights=None, k_report=None):
    """Rank candidates from weighted evidence paths.

    evidence: list of {'actions': [...], 'weight': int}. Returns primary and secondary candidate lists.
    """
    weights = weights or DEFAULT_WEIGHTS
    total_weight = sum(e['weight'] for e in evidence)
    appear, visits, chains, identities, support = Counter(), Counter(), [], {}, {}
    visit_total = 0
    for item in evidence:
        deps = path_dependencies(env, item['actions'])
        if deps is None:
            continue
        keys = [d['key'] for d in deps]
        chains.append(keys)
        for dep in deps:
            identities[dep['key']] = dep
            appear[dep['key']] += item['weight']
            visits[dep['key']] += item['weight']
            visit_total += item['weight']
            support.setdefault(dep['key'], item['actions'])
    central = _centrality(chains)
    rows = []
    for key, dep in identities.items():
        scope = gt.TERMINAL if dep['target'] == env.target_node else gt.INTERNAL
        coverage = appear[key] / total_weight if total_weight else 0.0
        frequency = visits[key] / visit_total if visit_total else 0.0
        centrality = central.get(key, 0.0)
        score = (weights['coverage'] * coverage + weights['visit_frequency'] * frequency
                 + weights['path_centrality'] * centrality)
        rows.append({'identity': dep, 'key': key, 'subtype': dep['subtype'], 'scope': scope,
                     'score': round(score, 10), 'coverage': round(coverage, 10),
                     'visit_frequency': round(frequency, 10), 'path_centrality': round(centrality, 10),
                     'evidence_action_ids': list(support[key])})
    order = lambda r: (-r['score'], -r['coverage'], -r['path_centrality'], r['key'])  # noqa: E731
    primary = sorted((r for r in rows if r['scope'] == gt.INTERNAL and r['subtype'] == PRIMARY_SUBTYPE), key=order)
    secondary = sorted((r for r in rows if r not in primary), key=order)
    for rank, row in enumerate(primary, 1):
        row['rank'] = rank
    for rank, row in enumerate(secondary, 1):
        row['rank'] = rank
    return primary, secondary


def _prediction(method, task_id, seed, evidence_scope, evidence, replay_validity, primary, secondary, extra=None,
                k=TOP_K, shortfall=None):
    """One prediction record. At most k candidates are returned and nothing is added to reach k."""
    returned = primary[:k]
    reason = None
    if len(returned) < k:
        reason = shortfall or ('no_evidence_supported_candidate' if not returned else
                               f'only_{len(returned)}_evidence_supported_candidate{"s" if len(returned) > 1 else ""}')
    record = {'schema': SCHEMA_VERSION, 'method': method, 'task_id': task_id, 'seed': seed,
              'evidence_scope': evidence_scope, 'successful_path_count': len(evidence),
              'replay_validity': replay_validity, 'top_k': k, 'returned_candidate_count': len(returned),
              'no_evidence_padding': True, 'candidate_shortfall_reason': reason,
              'candidates': returned, 'extended_ranking_keys': [c['key'] for c in primary],
              'secondary_candidates': secondary,
              'minimization': [{'actions_before': e.get('actions_before'), 'actions_after': len(e['actions'])}
                               for e in evidence]}
    record.update(extra or {})
    return record


def minimize_checked(env, path):
    """Minimize, then replay the minimized sequence itself; None unless that replay reaches the goal."""
    minimal = minimize_path(env, path)
    if minimal is None or not replay(env, minimal)['success']:
        return None
    return minimal


def planner_prediction(env, task_id, algorithm, weights=None, max_states=5000, max_seconds=30, cost_config=None):
    """BFS or Dijkstra on the shared task context; a single replay-valid path or an explicit non-answer."""
    present = {a['type'] for a in env.actions_dict.values()}
    base_costs = cost_config or DIJKSTRA_COSTS
    costs = {**base_costs, 'by_type': {k: v for k, v in base_costs.get('by_type', {}).items() if k in present}}
    result = plan(env, algorithm, costs if algorithm == 'dijkstra' else None,
                  max_states=max_states, max_seconds=max_seconds)
    base = {'planner_status': result['status'], 'expanded_states': result['expanded_states'],
            'planner_seconds': round(result['seconds'], 3), 'cost_model': costs['version'] if algorithm == 'dijkstra'
            else 'unit-action-v1'}
    if result['status'] != 'found':
        return _prediction(algorithm, task_id, None, 'single_path', [], None, [], [],
                           {**base, 'outcome': result['status']},
                           shortfall=f"planner_{result['status']}")
    ok = replay(env, result['path'])['success']
    minimal = minimize_checked(env, result['path']) if ok else None
    if not ok or minimal is None:
        return _prediction(algorithm, task_id, None, 'single_path', [], 0.0, [], [], {**base, 'outcome': 'replay_failed'},
                           shortfall='replay_failed')
    evidence = [{'actions': minimal, 'weight': 1, 'actions_before': len(result['path'])}]
    primary, secondary = rank_candidates(env, evidence, weights)
    return _prediction(algorithm, task_id, None, 'single_path', evidence, 1.0, primary, secondary,
                       {**base, 'outcome': 'ranked'}, shortfall='only_one_evidence_path')


def planner_k_diverse_prediction(env, task_id, algorithm, k=3, weights=None, max_states=5000, max_seconds=30,
                                 max_plans=24, cost_config=None):
    """Diagnostic multi-path variant: up to k distinct planner paths by Yen-style single-action blocking."""
    present = {a['type'] for a in env.actions_dict.values()}
    base_costs = cost_config or DIJKSTRA_COSTS
    costs = {**base_costs, 'by_type': {t: c for t, c in base_costs.get('by_type', {}).items() if t in present}}
    pool, solved, chosen, statuses = {}, set(), [], []
    frontier = [frozenset()]
    plans = 0
    while len(chosen) < k and plans < max_plans:
        for blocked in frontier:
            if blocked in solved or plans >= max_plans:
                continue
            solved.add(blocked)
            plans += 1
            view = env.clone(actions_dict={a: v for a, v in env.actions_dict.items() if a not in blocked})
            types = {a['type'] for a in view.actions_dict.values()}
            view_costs = {**costs, 'by_type': {t: c for t, c in costs['by_type'].items() if t in types}}
            result = plan(view, algorithm, view_costs if algorithm == 'dijkstra' else None,
                          max_states=max_states, max_seconds=max_seconds)
            statuses.append(result['status'])
            if result['status'] == 'found' and replay(env, result['path'])['success']:
                minimal = minimize_checked(env, result['path'])
                deps = path_dependencies(env, minimal) if minimal is not None else None
                if deps is not None:
                    pool.setdefault(frozenset(d['key'] for d in deps),
                                    (result['total_cost'], len(minimal), tuple(minimal), len(result['path'])))
        frontier = []
        options = sorted((v, key) for key, v in pool.items() if key not in {c[0] for c in chosen})
        if not options:
            break
        value, key = options[0]
        chosen.append((key, value))
        # block each action of the chosen path alone, and on top of earlier single blocks
        frontier = [frozenset({a}) for a in value[2]]
        frontier += [blocked | {a} for blocked in sorted(solved, key=sorted) if len(blocked) == 1 for a in value[2]]
    evidence = [{'actions': list(value[2]), 'weight': 1, 'actions_before': value[3]} for _, value in chosen]
    base = {'planner_status': statuses, 'plans_run': plans,
            'outcome': 'ranked' if evidence else (statuses[0] if statuses else 'none'), 'diagnostic_variant': True}
    name = f'{algorithm}_k{k}'
    if not evidence:
        return _prediction(name, task_id, None, 'k_diverse_paths', [], None, [], [], base,
                           shortfall='planner_found_no_path')
    primary, secondary = rank_candidates(env, evidence, weights)
    return _prediction(name, task_id, None, 'k_diverse_paths', evidence, 1.0, primary, secondary, base,
                       shortfall='only_evidence_supported_candidates')


def greedy_rollouts(env, q_table, seed, rollouts, epsilon):
    """Read-only rollouts from a frozen Q-table. Counts learned, exploratory and fallback actions separately."""
    rng = random.Random(f'{seed}:evaluation-rollouts')
    counts = Counter()
    paths = []
    for _ in range(rollouts):
        state, path, reached = env.initial_state(), [], env.is_goal(env.initial_state())
        for depth in range(env.max_steps):
            if reached:
                break
            available = sorted(env.get_available_actions(state))
            if not available:
                break
            known = [a for a in available if (state, a) in q_table]
            if epsilon > 0 and rng.random() < epsilon:
                action = rng.choice(available)
                counts['exploration'] += 1
            elif known:
                best = max(q_table[(state, a)] for a in known)
                action = rng.choice([a for a in known if q_table[(state, a)] == best])
                counts['learned'] += 1
            else:
                action = rng.choice(available)
                counts['fallback'] += 1
            state, _, terminated, truncated, info = env.transition(state, action, depth)
            if not info['valid_action']:
                break
            path.append(action)
            reached = bool(info['reached_target'])
            if terminated or truncated:
                break
        paths.append((path, reached))
    return paths, counts


def q_learning_prediction(env, task_id, agent, seed, rollouts, epsilon=0.0, weights=None, training=None,
                          eval_seeds=(0,), mode='primary_greedy'):
    """Rank candidates from successful, replay-valid evaluation rollouts of a frozen agent.

    mode primary_greedy requires epsilon == 0; any exploratory rollout belongs to the separate diagnostic mode.
    """
    if mode == 'primary_greedy' and epsilon != 0:
        raise ValueError('primary evaluation is greedy: epsilon must be 0')
    if mode not in ('primary_greedy', 'exploratory_evidence'):
        raise ValueError(f'unknown evaluation mode {mode!r}')
    frozen = dict(agent.q_table)
    paths, counts = [], Counter()
    for eval_seed in eval_seeds:
        part, part_counts = greedy_rollouts(env, frozen, f'{seed}:{eval_seed}', rollouts, epsilon)
        paths += part
        counts.update(part_counts)
    kept, before, rejected = Counter(), {}, Counter()
    for path, reached in paths:
        if not reached:
            rejected['not_goal'] += 1
        elif not replay(env, path)['success']:
            rejected['replay_failed'] += 1
        else:
            minimal = minimize_checked(env, path)
            if minimal is None:
                rejected['minimized_path_failed_replay'] += 1
            else:
                kept[tuple(minimal)] += 1
                before[tuple(minimal)] = max(before.get(tuple(minimal), 0), len(path))
    evidence = [{'actions': list(p), 'weight': w, 'actions_before': before[p]} for p, w in sorted(kept.items())]
    total_actions = sum(counts.values())
    extra = {'rollouts': rollouts * len(eval_seeds), 'evaluation_epsilon': epsilon, 'evaluation_mode': mode,
             'evaluation_seeds': list(eval_seeds), 'excluded_from_primary_metrics': mode != 'primary_greedy',
             'successful_rollouts': sum(kept.values()), 'rejected_rollouts': dict(rejected),
             'action_counts': {k: counts.get(k, 0) for k in ('learned', 'exploration', 'fallback')},
             'fallback_fraction': (counts.get('fallback', 0) / total_actions) if total_actions else None,
             'q_table_entries': len(agent.q_table), 'training': training or {},
             'outcome': 'ranked' if evidence else 'no_successful_rollout'}
    primary, secondary = rank_candidates(env, evidence, weights) if evidence else ([], [])
    scope = 'multi_path' if len(evidence) > 1 else 'single_path'
    name = 'q_learning' if mode == 'primary_greedy' else 'q_learning_exploratory'
    return _prediction(name, task_id, seed, scope, evidence, 1.0 if evidence else None, primary, secondary, extra,
                       shortfall=None if evidence else 'no_successful_rollout')
