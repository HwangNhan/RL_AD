"""Observed graph/action/property differences; limited collections remain visible."""
from collections import Counter
import json
from rladpath.data.quality import dataset_quality
from rladpath.data.validator import is_builtin_placeholder

VOLATILE_PROPERTIES = {'lastlogon', 'lastlogontimestamp', 'logoncount', 'collectiontimestamp'}


def properties(data):
    result = {}
    for obj_type, objects in data.items():
        for obj in objects:
            sid = obj['ObjectIdentifier']
            if sid in result and is_builtin_placeholder(obj_type, obj):
                continue
            result[sid] = dict(obj['Properties'])
    return result


def edges(graph):
    # NetworkX allocation keys are not semantic identities. Retain parallel multiplicity.
    return Counter(json.dumps({**{k: val for k, val in d.items() if k != 'source'},
                               'provenance': d.get('source'), 'source': u, 'target': v}, sort_keys=True)
                   for u, v, d in graph.edges(data=True))


def compare_snapshots(baseline_id, snapshot_id, baseline_data, snapshot_data,
                      baseline_graph, snapshot_graph, baseline_actions, snapshot_actions,
                      baseline_manifest, snapshot_manifest):
    before, after = edges(baseline_graph), edges(snapshot_graph)
    added = [json.loads(e) for e in sorted(after - before) for _ in range((after-before)[e])]
    removed = [json.loads(e) for e in sorted(before - after) for _ in range((before-after)[e])]
    action_added = [snapshot_actions[k] for k in sorted(snapshot_actions.keys()-baseline_actions.keys())]
    action_removed = [baseline_actions[k] for k in sorted(baseline_actions.keys()-snapshot_actions.keys())]
    props_before, props_after = properties(baseline_data), properties(snapshot_data)
    volatile, property_changes = [], []
    for sid in sorted(props_before.keys() & props_after.keys()):
        for key in sorted(props_before[sid].keys() | props_after[sid].keys()):
            left, right = props_before[sid].get(key), props_after[sid].get(key)
            if left != right:
                change = {'node': sid, 'name': snapshot_graph.nodes[sid].get('name'),
                          'property': key, 'before': left, 'after': right}
                (volatile if key.lower() in VOLATILE_PROPERTIES else property_changes).append(change)
    declarations = snapshot_manifest.get('expected_semantic_changes', [])
    expected, unexpected = [], []

    def classify(kind, change):
        matches = []
        for rule in declarations:
            if rule.get('kind') != kind:
                continue
            matches.append(all(change.get(k) == v for k, v in rule.items() if k != 'kind'))
        (expected if any(matches) else unexpected).append({'kind': kind, **change})

    for edge in added:
        classify('edge_added', edge)
    for edge in removed:
        classify('edge_removed', edge)
    for action in action_added:
        classify('action_added', action)
    for action in action_removed:
        classify('action_removed', action)
    for change in property_changes:
        classify('property_changed', change)
    nodes_added = sorted(snapshot_graph.nodes-baseline_graph.nodes)
    nodes_removed = sorted(baseline_graph.nodes-snapshot_graph.nodes)
    for node in nodes_added:
        classify('node_added', {'node': node})
    for node in nodes_removed:
        classify('node_removed', {'node': node})

    # Machine-scoped comparison requires equivalent availability in both collections.
    online_before = set((baseline_manifest.get('availability') or {}).get('expected_or_observed_online', []))
    online_after = set((snapshot_manifest.get('availability') or {}).get('expected_or_observed_online', []))
    common_machines = sorted(online_before & online_after)
    comparable_ids = {n for n, d in snapshot_graph.nodes(data=True)
                      if d.get('type') == 'Computer' and d.get('name') in common_machines}
    machine_edges = [e for e in added + removed if e.get('relation') == 'AdminTo']
    from rladpath.analysis import collection_equivalence
    consistency = collection_equivalence(baseline_manifest, snapshot_manifest)
    sufficient = consistency['status'] == 'equivalent'
    return {
        'baseline_dataset_id': baseline_id, 'snapshot_dataset_id': snapshot_id,
        'comparison_kind': 'self_reference' if baseline_id == snapshot_id else 'baseline_snapshot',
        'nodes_added': nodes_added, 'nodes_removed': nodes_removed,
        'edges_added': added, 'edges_removed': removed,
        'actions_added': action_added, 'actions_removed': action_removed,
        'volatile_property_changes': volatile, 'property_changes': property_changes,
        'expected_changes': expected, 'unexpected_changes': unexpected,
        'declared_expected_changes': declarations,
        'comparison_validity': dataset_quality(snapshot_manifest)['comparison_validity'],
        'machine_comparison': {
            'status': consistency['status'],
            'collection_consistency': consistency,
            'equivalent_available_machines': common_machines,
            'comparable_edges_added': [e for e in added if e.get('relation') == 'AdminTo' and e['target'] in comparable_ids] if sufficient else None,
            'comparable_edges_removed': [e for e in removed if e.get('relation') == 'AdminTo' and e['target'] in comparable_ids] if sufficient else None,
            'excluded_observed_deltas': [e for e in machine_edges if e['target'] not in comparable_ids],
            'collector_equivalent': (baseline_manifest.get('collection') or {}).get('collector_account')
                                    == (snapshot_manifest.get('collection') or {}).get('collector_account'),
            'note': 'All observed deltas above are retained; excluded machine deltas cannot support a controlled comparison.',
        },
    }
