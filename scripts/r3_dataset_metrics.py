"""R3: cheap, comparable metrics of one ADSynth JSONL export, used to judge a dataset before any training (and in the parameter sweep).

    python scripts/r3_dataset_metrics.py datasets/ad_medium.jsonl [--no-inherit] [--out outputs/review3/x.json]

Every number is measured on the converted graph and the scaled extended catalogue (`actions.scaled_catalog`, `catalog=scaled_extended_v1`).
`reach_*` is an OVER-approximation: an entry "reaches" a target when a chain of action source -> action target / MemberOf edges connects them, ignoring
preconditions. It can only say "no route" for sure; a positive count is confirmed later by the exact analysis (`r3_assumed_breach.py`).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter, defaultdict, deque
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'scripts'))

from r3_build_graph import peak_memory_mib, sha256  # noqa: E402
from rladpath.actions import scaled_catalog  # noqa: E402
from rladpath.data import neo4j_jsonl  # noqa: E402
from rladpath.evaluation.choke_point_targets import target_eligibility  # noqa: E402
from rladpath.experiment_v2 import scoped_universe, task_scope  # noqa: E402
from rladpath.graph.capability_graph import build_multigraph  # noqa: E402


def _distances(graph, actions, targets):
    """Reverse layer-by-layer search from every target over (action source -> target) and MemberOf edges; distance in edges."""
    reverse = defaultdict(set)
    for action in actions.values():
        source = scoped_universe.action_origin(action)
        if source and action.get('target'):
            reverse[action['target']].add(source)
    for u, v, d in graph.edges(data=True):
        if d.get('relation') == 'MemberOf':
            reverse[v].add(u)
    dist, queue = {t: 0 for t in targets}, deque(targets)
    while queue:
        x = queue.popleft()
        for y in reverse[x]:
            if y not in dist:
                dist[y] = dist[x] + 1
                queue.append(y)
    return dist


def measure(path, inherit=True):
    t0 = time.perf_counter()
    data, report = neo4j_jsonl.convert(path, inherit_ou_aces=inherit)
    graph = build_multigraph(data, action_model_version='a3-capabilities-v2')
    extended = scaled_catalog.add_extended_edges(graph, report['extended_aces'])
    actions = scaled_catalog.build(graph, extended=True, prune_add_member=True)
    t1 = time.perf_counter()
    users = [n for n, d in graph.nodes(data=True) if d.get('type') == 'User' and d.get('enabled') is True]
    privileged = {u for u in users if task_scope._privileged_groups(graph, u)}
    sources = scoped_universe.action_sources(actions)
    eligible = [u for u in users if scoped_universe.membership_aware_entry(graph, actions, u, sources=sources)['eligible']]
    targets = {n for n, d in graph.nodes(data=True)
               if target_eligibility(n, d).get('target_security_class') in scoped_universe.IDENTITY_TARGET_CLASSES}
    dist = _distances(graph, actions, targets)
    regular = [u for u in users if u not in privileged]
    reach_regular = Counter(dist[u] for u in regular if u in dist)
    reach_eligible = Counter(dist[u] for u in eligible if u in dist)
    marked = [h['objectid'] for h in report['entry_hints']]
    return {
        'source': Path(path).name, 'source_sha256': sha256(path), 'ou_inheritance': report['ou_inheritance'],
        'nodes': report['nodes'], 'relationships': report['relationships'], 'objects_by_type': report['objects_by_type'],
        'unsupported_relationships': report['unsupported_relationships'], 'extended_edges': extended,
        'actions': len(actions), 'actions_by_type': dict(Counter(a['type'] for a in actions.values())),
        'enabled_users': len(users), 'privileged_users': len(privileged), 'privileged_pct': round(100 * len(privileged) / max(len(users), 1), 2),
        'eligible_entries': len(eligible), 'targets': len(targets),
        'regular_reaching_target': sum(reach_regular.values()), 'regular_reach_pct': round(100 * sum(reach_regular.values()) / max(len(regular), 1), 2),
        'regular_reach_hist': dict(sorted(reach_regular.items())),
        'eligible_reaching_target': sum(reach_eligible.values()), 'eligible_reach_hist': dict(sorted(reach_eligible.items())),
        'marked_entries': len(marked), 'marked_eligible': sum(1 for m in marked if m in set(eligible)),
        'marked_reaching_target': sum(1 for m in marked if m in set(eligible) and m in dist),
        'seconds': {'build': round(t1 - t0, 2), 'metrics': round(time.perf_counter() - t1, 2)}, 'peak_working_set_mib': peak_memory_mib(),
        'reach_is_over_approximation': True}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('source')
    parser.add_argument('--no-inherit', action='store_true')
    parser.add_argument('--out')
    a = parser.parse_args()
    out = measure(a.source, inherit=not a.no_inherit)
    text = json.dumps(out, indent=1, ensure_ascii=False, default=str)
    if a.out:
        Path(a.out).write_text(text, encoding='utf-8')
    print(text)


if __name__ == '__main__':
    main()
