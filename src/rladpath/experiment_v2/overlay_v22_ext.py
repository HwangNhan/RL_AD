"""Structural extension of the V2.2 overlay: three templates that are structurally different from t1-t3.

Same rules as overlay_v22 (deterministic, base lines copied unchanged, only new objects appended, receipt lists every addition,
label adsynth_derived_controlled). Differences: three target kinds (Tier-0 group, high-value computer, domain replication capability)
and a goal mode and horizon per template.

t4_three_routes   three complete routes of increasing length behind one prefix action;
t5_late_branch    a three-action common prefix, then the branch;
t6_nested_switch  two consecutive decision points (four complete routes).

A replication-capability (domain) target is supported by the action model but not used: its dependency slice on the stock graph has\n~21,000 actions, which neither the exact enumeration (30 s) nor the exact DP (60 s) finishes. That is recorded as a finding.
"""
from __future__ import annotations

import copy
import json

from rladpath.experiment_v2 import overlay_v22 as base

USER, COMPUTER, GROUP = base.USER, base.COMPUTER, base.GROUP

TEMPLATES = {
    't4_three_routes': {
        'target_kind': 'group', 'goal_mode': 'OBJECT_CONTROL', 'horizon': 8, 'target_name': 'DOMAIN ADMINS@TESTLAB.LOCALE',
        'nodes': {'C0': COMPUTER, 'U1': USER, 'C1': COMPUTER, 'C2': COMPUTER, 'U4': USER, 'G3a': GROUP, 'U3a': USER, 'G3b': GROUP,
                  'M': USER, 'M2': GROUP},
        'edges': [('C0', 'U1', 'HasSession'),
                  ('U1', 'C1', 'AdminTo'), ('C1', 'M', 'HasSession'),
                  ('U1', 'C2', 'GenericAll'), ('C2', 'U4', 'HasSession'), ('U4', 'M', 'WriteOwner'),
                  ('U1', 'G3a', 'GenericAll'), ('G3a', 'U3a', 'GenericAll'), ('U3a', 'G3b', 'WriteOwner'), ('G3b', 'M', 'GenericAll'),
                  ('M', 'M2', 'GenericAll'), ('M2', 'TARGET', 'Owns')]},
    't5_late_branch': {
        'target_kind': 'hv_computer', 'goal_mode': 'OBJECT_CONTROL', 'horizon': 9,
        'nodes': {'C0': COMPUTER, 'U1': USER, 'U2': USER, 'G1': GROUP, 'C1': COMPUTER, 'M': USER, 'U3': USER, 'G2': GROUP,
                  'M2': USER},
        'edges': [('C0', 'U1', 'HasSession'), ('U1', 'U2', 'GenericAll'), ('U2', 'G1', 'WriteOwner'),
                  ('G1', 'C1', 'AdminTo'), ('C1', 'M', 'HasSession'),
                  ('G1', 'U3', 'GenericAll'), ('U3', 'G2', 'WriteOwner'), ('G2', 'M', 'GenericAll'),
                  ('M', 'M2', 'WriteOwner'), ('M2', 'TARGET', 'GenericAll')]},
    't6_nested_switch': {
        'target_kind': 'group', 'goal_mode': 'OBJECT_CONTROL', 'horizon': 10, 'target_name': 'ENTERPRISE ADMINS@TESTLAB.LOCALE',
        'nodes': {'C0': COMPUTER, 'U1': USER, 'C1': COMPUTER, 'U2': USER, 'G1': GROUP, 'G1b': GROUP, 'C3': COMPUTER, 'U5': USER,
                  'G4': GROUP, 'U6': USER, 'P': GROUP},
        'edges': [('C0', 'U1', 'HasSession'),
                  ('U1', 'C1', 'AdminTo'), ('C1', 'U2', 'HasSession'),
                  ('U1', 'G1', 'GenericAll'), ('G1', 'G1b', 'WriteOwner'), ('G1b', 'U2', 'GenericAll'),
                  ('U2', 'C3', 'AdminTo'), ('C3', 'U5', 'HasSession'),
                  ('U2', 'G4', 'WriteOwner'), ('G4', 'U6', 'GenericAll'), ('U6', 'U5', 'GenericAll'),
                  ('U5', 'P', 'GenericAll'), ('P', 'TARGET', 'Owns')]},
}


def build_extension_overlay(base_lines, graph_seed: int, template_names, config: dict, first_module_index=0):
    """Same contract as overlay_v22.build_overlay. Returns (new_lines, receipt)."""
    records = [json.loads(line) for line in base_lines if line.strip()]
    nodes = [r for r in records if r['type'] == 'node']
    rels = [r for r in records if r['type'] == 'relationship']
    domain = next(n for n in nodes if 'Domain' in n['labels'])
    domain_sid = domain['properties']['objectid']
    by_name = {n['properties'].get('name'): n for n in nodes}
    templates = base._templates_from(nodes)
    rel_props = {}
    for rel in rels:
        rel_props.setdefault(rel['label'], rel['properties'])
    next_id = max(int(n['id']) for n in nodes) + 1
    next_rid = 910000 + (graph_seed % 1000) * 100
    out, added_nodes, added_edges, tasks = [], [], [], []
    for offset, name in enumerate(template_names):
        index = first_module_index + offset
        template = TEMPLATES[name]
        ids = {}
        for role, kind in template['nodes'].items():
            node_name = f'EX{index:02d}{role}@TESTLAB.LOCALE'.upper()
            sid = f'{domain_sid}-{next_rid}'
            next_rid += 1
            record = base._node(templates[kind], kind, next_id, node_name, sid, graph_seed, index, role)
            ids[role] = record
            next_id += 1
            out.append(record)
            added_nodes.append({'module': index, 'role': role, 'type': kind, 'id': record['id'], 'name': node_name, 'objectid': sid})
        kind = template['target_kind']
        if kind == 'group':
            target = by_name[template['target_name']]
        elif kind == 'domain':
            target = domain
        else:  # a new high-value computer: the only way to have a high-value computer target without editing an existing object
            node_name = f'EX{index:02d}HVCOMPUTER.TESTLAB.LOCALE'.upper()
            sid = f'{domain_sid}-{next_rid}'
            next_rid += 1
            target = base._node(templates[COMPUTER], COMPUTER, next_id, node_name, sid, graph_seed, index, 'HVCOMPUTER')
            target['properties']['highvalue'] = True
            next_id += 1
            out.append(target)
            added_nodes.append({'module': index, 'role': 'HVCOMPUTER', 'type': COMPUTER, 'id': target['id'], 'name': node_name,
                                'objectid': sid, 'highvalue': True})
        ids['TARGET'] = target
        for source, destination, labels in template['edges']:
            for label in ([labels] if isinstance(labels, str) else labels):
                if label not in rel_props:
                    raise ValueError(f'base graph has no {label} relationship to copy properties from')
                out.append({'type': 'relationship', 'id': f'ov_x_{graph_seed}_{len(added_edges)}', 'label': label,
                            'properties': copy.deepcopy(rel_props[label]),
                            'start': {'id': ids[source]['id'], 'labels': ids[source]['labels']},
                            'end': {'id': ids[destination]['id'], 'labels': ids[destination]['labels']}})
                added_edges.append({'module': index, 'label': label, 'source': ids[source]['properties']['name'],
                                    'target': ids[destination]['properties']['name']})
        tasks.append({'module': index, 'template': name, 'entry': ids['C0']['properties']['objectid'],
                      'entry_name': ids['C0']['properties']['name'], 'target': target['properties']['objectid'],
                      'target_name': target['properties']['name'], 'target_kind': kind, 'goal_mode': template['goal_mode'],
                      'horizon': template['horizon']})
    lines = [json.dumps(record, separators=(',', ':')) for record in out]
    receipt = {**base.DATASET_CLASS, 'graph_seed': graph_seed, 'config_sha256': base.config_hash(config),
               'templates': list(template_names), 'added_nodes': added_nodes, 'added_edges': added_edges, 'tasks': tasks,
               'counts': {'nodes_added': len(added_nodes), 'edges_added': len(added_edges)},
               'rule': 'base lines are copied unchanged; overlay records are appended; no existing object is modified'}
    return lines, receipt
