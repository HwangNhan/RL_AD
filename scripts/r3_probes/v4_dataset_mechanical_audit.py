"""Mechanical, interpretation-free audit of a V4 ADSynth-derived JSONL dataset.

Counts and integrity only. No attack-chain interpretation, no redesign. Read-only.
usage: python -I scripts/r3_probes/v4_dataset_mechanical_audit.py <dataset.jsonl> <out.json>
"""
import json
import re
import sys
from collections import Counter

SID_RE = re.compile(r'^S-1-5-21-\d+-\d+-\d+(-\d+)?$')


def main(path, out):
    records = [json.loads(line) for line in open(path, encoding='utf-8') if line.strip()]
    nodes = [r for r in records if r.get('type') == 'node']
    edges = [r for r in records if r.get('type') == 'relationship']
    node_by_id = {}
    dup_node_ids = []
    for n in nodes:
        i = str(n.get('id'))
        if i in node_by_id:
            dup_node_ids.append(i)
        node_by_id[i] = n

    def oid(n):
        return (n.get('properties') or {}).get('objectid')

    label_node = Counter(l for n in nodes for l in n.get('labels', []))
    label_edge = Counter(e.get('label') for e in edges)

    edge_ids = Counter(str(e.get('id')) for e in edges)
    dup_edge_ids = sorted(k for k, v in edge_ids.items() if v > 1)
    missing_endpoint = [str(e.get('id')) for e in edges
                        if str(e['start']['id']) not in node_by_id or str(e['end']['id']) not in node_by_id]

    invalid_sid = [str(n.get('id')) for n in nodes
                   if any(l in n.get('labels', []) for l in ('User', 'Group', 'Computer'))
                   and not (isinstance(oid(n), str) and SID_RE.match(oid(n)))]
    disabled = sum(1 for n in nodes if (n.get('properties') or {}).get('enabled') is False)
    enabled = sum(1 for n in nodes if (n.get('properties') or {}).get('enabled') is True)

    spn_users = [n for n in nodes if 'User' in n.get('labels', []) and (n.get('properties') or {}).get('hasspn') is True]
    malformed_spn = [str(n.get('id')) for n in spn_users
                     if not (n.get('properties') or {}).get('serviceprincipalnames')]

    gplink = [e for e in edges if e.get('label') == 'GpLink']
    invalid_gplink = [str(e.get('id')) for e in gplink
                      if 'GPO' not in node_by_id.get(str(e['start']['id']), {}).get('labels', [])
                      or 'OU' not in node_by_id.get(str(e['end']['id']), {}).get('labels', [])]

    aug = [e for e in edges if str(e.get('id')).startswith('controlled_synthetic_')]
    aug_flag_ok = all((e.get('properties') or {}).get('synthetic_controlled_augmentation') is True for e in aug)
    aug_has_scenario_role = sum(1 for e in aug if 'scenario_role' in (e.get('properties') or {}))
    aug_has_builder_version = sum(1 for e in aug if 'builder_version' in (e.get('properties') or {}))
    aug_by_label = Counter(e.get('label') for e in aug)

    report = {
        'dataset': path,
        'counts': {'records': len(records), 'nodes': len(nodes), 'edges': len(edges),
                   'node_labels': dict(sorted(label_node.items())), 'edge_labels': dict(sorted(label_edge.items()))},
        'enabled_nodes': enabled, 'disabled_nodes': disabled,
        'integrity': {'duplicate_node_ids': sorted(set(dup_node_ids)), 'duplicate_edge_ids': dup_edge_ids,
                      'edges_with_missing_endpoint': missing_endpoint,
                      'nodes_invalid_sid_objectid': invalid_sid},
        'spn': {'users_with_hasspn': len(spn_users), 'malformed_spn_empty_list': malformed_spn},
        'gplink': {'total': len(gplink), 'invalid_start_or_end_label': invalid_gplink},
        'augmentation': {'controlled_synthetic_edges': len(aug), 'by_label': dict(sorted(aug_by_label.items())),
                         'all_have_synthetic_flag': aug_flag_ok,
                         'have_scenario_role_property': aug_has_scenario_role,
                         'have_builder_version_property': aug_has_builder_version},
        'clean': {
            'no_duplicate_node_ids': not dup_node_ids,
            'no_duplicate_edge_ids': not dup_edge_ids,
            'no_missing_endpoints': not missing_endpoint,
            'no_invalid_sids': not invalid_sid,
            'no_malformed_spn': not malformed_spn,
            'no_invalid_gplink': not invalid_gplink,
            'augmentation_flagged': aug_flag_ok,
        },
    }
    open(out, 'w', encoding='utf-8').write(json.dumps(report, indent=1, sort_keys=True) + '\n')
    print('audit written', out)
    print('clean:', report['clean'])


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
