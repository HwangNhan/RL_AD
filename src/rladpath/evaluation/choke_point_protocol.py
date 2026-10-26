"""Structural qualification of choke-point benchmark tasks (no learned or planner output is used)."""
from __future__ import annotations

from itertools import combinations

import networkx as nx

from rladpath.evaluation.choke_point_ground_truth import INTERNAL

PRIMARY_K = 3
MIN_PATHS = 2
MIN_NEGATIVES = 2
MIN_POSITIVES = 1


def select_entry_disjoint(qualified, count, seed, min_targets=2):
    """Deterministic pick of `count` tasks with distinct entries and at most ceil(count/min_targets) per target.

    Solved as a bipartite flow (entry -> target -> sink), so an entry is never lost because an earlier
    pick used up a target it could have left to others. The same entry never fills several slots; None
    when no such selection exists.
    """
    from math import ceil
    from rladpath.evaluation.adsynth_discovery import stable_digest
    ordered = sorted(qualified, key=lambda t: stable_digest({'seed': seed, 'task': t['task_id']}))
    cap = max(1, ceil(count / min_targets))
    # the same RID in another graph is another principal, so keys carry the dataset id
    first = {}
    for task in ordered:
        first.setdefault(((task.get('dataset_id'), task['entry']), (task.get('dataset_id'), task['target'])), task)
    flow = nx.DiGraph()
    for (entry, target) in first:
        flow.add_edge('source', ('e', entry), capacity=1)
        flow.add_edge(('e', entry), ('t', target), capacity=1)
    for (_, target) in first:
        flow.add_edge(('t', target), 'sink', capacity=cap)
    if 'source' not in flow or 'sink' not in flow:
        return None
    capped = nx.DiGraph()
    capped.add_edges_from(flow.edges(data=True))
    capped.add_edge('sink', 'super', capacity=count)
    value, assignment = nx.maximum_flow(capped, 'source', 'super')
    if value < count:
        return None
    chosen = [first[(entry, target)] for (entry, target) in first
              if assignment.get(('e', entry), {}).get(('t', target), 0) == 1]
    chosen = chosen[:count] if len(chosen) >= count else chosen
    if len(chosen) < count or len({(t.get('dataset_id'), t['target']) for t in chosen}) < min_targets:
        return None
    return chosen

def _internal_keys(path, internal):
    return frozenset(key for step in path['dependency_steps'] for key in step if key in internal)


def qualification(result, k=PRIMARY_K):
    """Return the locked criteria for one labelled task; every criterion is a boolean."""
    candidates = result.get('candidates', [])
    internal_rows = [c for c in candidates if c['scope'] == INTERNAL]
    internal = {c['identity']['key'] for c in internal_rows}
    paths = result.get('paths', [])
    families = {_internal_keys(path, internal) for path in paths}
    differ = len(families) >= MIN_PATHS
    whole = [frozenset(key for step in path['dependency_steps'] for key in step) for path in paths]
    nested = any(a < b or b < a for a, b in combinations(whole, 2))  # sanity: minimal paths never nest
    labels = [c['label'] for c in internal_rows]
    criteria = {
        'exact_enumeration_complete': result.get('ground_truth_status') == 'complete'
        and result.get('reachable_before') is True,
        'at_least_two_minimal_paths': len(paths) >= MIN_PATHS,
        'all_paths_replay': bool(result.get('replay_all_passed')),
        'at_least_two_internal_route_families': differ,
        'no_route_family_contains_another': len(families) >= MIN_PATHS and not nested,
        'internal_universe_at_least_k_plus_2': len(internal_rows) >= k + 2,
        'has_hard_internal_choke_point': labels.count('hard_internal_choke_point') >= MIN_POSITIVES,
        'has_two_negative_candidates': labels.count('not_choke_point') >= MIN_NEGATIVES,
        'no_inconclusive_candidate': 'inconclusive' not in [c['label'] for c in candidates],
        'terminal_excluded_from_primary': not any(c['label'] == 'hard_terminal_transition' for c in internal_rows),
        'source_unchanged_after_counterfactuals': bool(result.get('clone_isolation', {}).get('source_unchanged')),
    }
    structure = {'minimal_path_count': len(paths), 'internal_route_family_count': len(families),
                 'internal_candidate_count': len(internal_rows),
                 'hard_positive_count': labels.count('hard_internal_choke_point'),
                 'negative_count': labels.count('not_choke_point'),
                 'subtype_counts': {s: sum(c['identity']['subtype'] == s for c in internal_rows)
                                    for s in ('permission_dependency', 'observed_relation',
                                              'capability_dependency')}}
    return {'criteria': criteria, 'qualified': all(criteria.values()), 'structure': structure}
