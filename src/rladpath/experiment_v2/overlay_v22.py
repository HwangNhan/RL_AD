"""Deterministic topology overlay for the V2.2 controlled adaptive benchmark.

ADSynth's knobs (configs/ADSynth experiment_params/*.json) set probabilities of randomly placed edges and session / admin
counts. None of them can place a given prefix, branch, merge or per-route edge types, so the adaptive structure is added as a
declared overlay on top of a stock ADSynth graph:

* the base file is copied line by line (byte-identical); overlay node and relationship records are only appended;
* every overlay object is new (no overlay edge touches an existing object except the final edge into a Tier-0 target group);
* the module list comes from the config, the names/ids/SIDs from a counter, so the same inputs give the same bytes;
* the receipt lists every added node and edge, the source hash, the config hash and the seed.

The result is a synthetic, non-empirical, controlled benchmark (dataset_class adsynth_derived_controlled).
"""
from __future__ import annotations

import copy
import hashlib
import json

DATASET_CLASS = {'dataset_class': 'adsynth_derived_controlled', 'synthetic': True, 'empirical': False,
                 'topology_overlay': True, 'purpose': 'adaptive_policy_benchmark'}

USER, COMPUTER, GROUP = 'User', 'Computer', 'Group'
OVERLAY_OU = 'OU=V22 OVERLAY,DC=TESTLAB,DC=LOCALE'

# role -> node type; edges (source role, target role, ADSynth relationship label). 'TARGET' is the existing Tier-0 group.
TEMPLATES = {
    # short remote-admin route vs longer ACL route, merge, then two ACL edges into the target
    't1_admin_vs_acl': {
        'nodes': {'C0': COMPUTER, 'U1': USER, 'C1': COMPUTER, 'M': USER, 'U3': USER, 'G1': GROUP, 'M2': GROUP},
        'edges': [('C0', 'U1', 'HasSession'), ('U1', 'C1', 'AdminTo'), ('C1', 'M', 'HasSession'),
                  ('U1', 'U3', 'GenericAll'), ('U3', 'G1', 'WriteOwner'), ('G1', 'M', 'GenericAll'),
                  ('M', 'M2', 'GenericAll'), ('M2', 'TARGET', 'Owns')]},
    # two-action common prefix, then the same remote-admin vs three-step ACL branch (longest witness: 7 actions)
    't2_two_step_prefix': {
        'nodes': {'C0': COMPUTER, 'U1': USER, 'U2': USER, 'X': COMPUTER, 'M': USER, 'G1': GROUP, 'U3': USER, 'M2': GROUP},
        'edges': [('C0', 'U1', 'HasSession'), ('U1', 'U2', 'GenericAll'), ('U2', 'X', 'AdminTo'), ('X', 'M', 'HasSession'),
                  ('U2', 'G1', 'WriteOwner'), ('G1', 'U3', 'GenericAll'), ('U3', 'M', 'WriteOwner'),
                  ('M', 'M2', 'GenericAll'), ('M2', 'TARGET', 'Owns')]},
    # like t1 with a different ACL chain and merge, so it forms its own structural cluster
    't3_admin_vs_acl_variant': {
        'nodes': {'C0': COMPUTER, 'U1': USER, 'C1': COMPUTER, 'M': USER, 'G1': GROUP, 'U3': USER, 'M2': GROUP},
        'edges': [('C0', 'U1', 'HasSession'), ('U1', 'C1', 'AdminTo'), ('C1', 'M', 'HasSession'),
                  ('U1', 'G1', 'GenericWrite'), ('G1', 'U3', 'GenericAll'), ('U3', 'M', 'WriteOwner'),
                  ('M', 'M2', 'Owns'), ('M2', 'TARGET', 'GenericAll')]},
}
TARGET_NAMES = ('DOMAIN ADMINS@TESTLAB.LOCALE', 'ADMINISTRATORS@TESTLAB.LOCALE', 'ENTERPRISE ADMINS@TESTLAB.LOCALE')


def config_hash(config: dict) -> str:
    return hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()


def module_plan(modules_per_template: int):
    """Template i takes targets (i + j) mod 3, j = 0..n-1, so every template and every target is used."""
    plan = []
    for j in range(modules_per_template):
        for i, template in enumerate(TEMPLATES):
            plan.append({'template': template, 'target_name': TARGET_NAMES[(i + j) % len(TARGET_NAMES)]})
    return plan


def _node(template_record, kind, node_id, name, sid, graph_seed, module_index, role):
    record = copy.deepcopy(template_record)
    record['id'] = str(node_id)
    props = record['properties']
    props.update(name=name, objectid=sid, distinguishedname=f'CN={name.split("@")[0]},{OVERLAY_OU}', highvalue=False,
                 owned=False, admincount=False, description='v2_2 overlay object',
                 overlay='v2_2', overlay_module=module_index, overlay_role=role, overlay_seed=graph_seed)
    if kind in (USER, COMPUTER):
        props.update(enabled=True, hasspn=False, serviceprincipalnames='' if kind == COMPUTER else [])
    if kind == USER:
        props.update(dontreqpreauth=False)
    record['labels'] = ['Base', kind]
    return record


def _templates_from(base_nodes):
    found = {}
    for record in base_nodes:
        labels = tuple(record['labels'])
        p = record['properties']
        if labels == ('Base', USER) and p.get('enabled') is True and not p.get('highvalue') and not p.get('hasspn') \
                and 'dontreqpreauth' in p and USER not in found:
            found[USER] = record
        elif labels == ('Base', COMPUTER) and p.get('enabled') is True and not p.get('highvalue') and COMPUTER not in found:
            found[COMPUTER] = record
        elif labels == ('Base', GROUP) and not p.get('highvalue') and GROUP not in found:
            found[GROUP] = record
    if len(found) != 3:
        raise ValueError('base file lacks a usable User / Computer / Group node to use as a property template')
    return found


def build_overlay(base_lines, graph_seed: int, modules, config: dict):
    """base_lines: raw JSONL lines (str, no newline). Returns (new_lines, receipt)."""
    records = [json.loads(line) for line in base_lines if line.strip()]
    nodes = [r for r in records if r['type'] == 'node']
    rels = [r for r in records if r['type'] == 'relationship']
    domain_sid = next(n['properties']['objectid'] for n in nodes if 'Domain' in n['labels'])
    by_name = {n['properties'].get('name'): n for n in nodes}
    templates = _templates_from(nodes)
    rel_props = {}
    for rel in rels:
        rel_props.setdefault(rel['label'], rel['properties'])
    next_id = max(int(n['id']) for n in nodes) + 1
    next_rid = 900000 + (graph_seed % 1000) * 100  # RIDs of overlay objects; never reused by ADSynth in this range
    out, added_nodes, added_edges, tasks = [], [], [], []
    for index, module in enumerate(modules):
        template = TEMPLATES[module['template']]
        target = by_name.get(module['target_name'])
        if target is None:
            raise ValueError(f"target {module['target_name']} not in the base graph")
        ids = {}
        for role, kind in template['nodes'].items():
            name = f'OV{index:02d}{role}@TESTLAB.LOCALE'.upper()
            sid = f'{domain_sid}-{next_rid}'
            next_rid += 1
            record = _node(templates[kind], kind, next_id, name, sid, graph_seed, index, role)
            ids[role] = record
            next_id += 1
            out.append(record)
            added_nodes.append({'module': index, 'role': role, 'type': kind, 'id': record['id'], 'name': name, 'objectid': sid})
        ids['TARGET'] = target
        for source, destination, label in template['edges']:
            if label not in rel_props:
                raise ValueError(f'base graph has no {label} relationship to copy properties from')
            rid = f'ov_r_{graph_seed}_{len(added_edges)}'
            out.append({'type': 'relationship', 'id': rid, 'label': label, 'properties': copy.deepcopy(rel_props[label]),
                        'start': {'id': ids[source]['id'], 'labels': ids[source]['labels']},
                        'end': {'id': ids[destination]['id'], 'labels': ids[destination]['labels']}})
            added_edges.append({'module': index, 'label': label, 'source': ids[source]['properties']['name'],
                                'target': ids[destination]['properties']['name']})
        tasks.append({'module': index, 'template': module['template'], 'entry': ids['C0']['properties']['objectid'],
                      'entry_name': ids['C0']['properties']['name'], 'target': target['properties']['objectid'],
                      'target_name': module['target_name']})
    lines = [json.dumps(record, separators=(',', ':')) for record in out]
    receipt = {**DATASET_CLASS, 'graph_seed': graph_seed, 'config_sha256': config_hash(config), 'modules': list(modules),
               'added_nodes': added_nodes, 'added_edges': added_edges, 'tasks': tasks,
               'counts': {'nodes_added': len(added_nodes), 'edges_added': len(added_edges)},
               'rule': 'base lines are copied unchanged; overlay records are appended; no existing object is modified'}
    return lines, receipt
