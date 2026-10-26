import json

import pytest

from rladpath.experiment_v2 import overlay_v22 as ov

DOMAIN_SID = 'S-1-5-21-1-2-3'


def node(i, labels, name, **props):
    base = {'domain': 'TESTLAB.LOCALE', 'name': name, 'objectid': f'{DOMAIN_SID}-{1000 + i}', 'highvalue': False}
    return {'id': str(i), 'labels': labels, 'properties': {**base, **props}, 'type': 'node'}


def rel(i, label, start, end):
    return {'type': 'relationship', 'id': f'r_{i}', 'label': label, 'properties': {'isacl': label not in ('HasSession', 'AdminTo')},
            'start': {'id': start['id'], 'labels': start['labels']}, 'end': {'id': end['id'], 'labels': end['labels']}}


@pytest.fixture
def base_lines():
    domain = node(0, ['Base', 'Domain'], 'TESTLAB.LOCALE', objectid=DOMAIN_SID, highvalue=True)
    user = node(1, ['Base', 'User'], 'ALICE@TESTLAB.LOCALE', enabled=True, hasspn=False, dontreqpreauth=False)
    computer = node(2, ['Base', 'Computer'], 'PC1.TESTLAB.LOCALE', enabled=True)
    group = node(3, ['Base', 'Group'], 'STAFF@TESTLAB.LOCALE')
    targets = [node(10 + i, ['Base', 'Group'], name, highvalue=True) for i, name in enumerate(ov.TARGET_NAMES)]
    records = [domain, user, computer, group, *targets]
    labels = ['HasSession', 'AdminTo', 'GenericAll', 'WriteDacl', 'WriteOwner', 'GenericWrite', 'Owns']
    records += [rel(i, label, user, group) for i, label in enumerate(labels)]
    return [json.dumps(r) for r in records]


def test_overlay_is_deterministic_and_never_edits_the_base(base_lines):
    plan = ov.module_plan(2)
    cfg = {'modules': plan}
    lines_a, receipt_a = ov.build_overlay(base_lines, 7, plan, cfg)
    lines_b, receipt_b = ov.build_overlay(base_lines, 7, plan, cfg)
    assert lines_a == lines_b and receipt_a == receipt_b
    assert not set(lines_a) & set(base_lines)                    # only new records
    assert receipt_a['config_sha256'] == ov.config_hash(cfg)
    assert receipt_a['dataset_class'] == 'adsynth_derived_controlled' and receipt_a['synthetic'] and not receipt_a['empirical']
    assert receipt_a['topology_overlay'] is True


def test_receipt_lists_every_added_node_and_edge_and_entries_are_distinct(base_lines):
    plan = ov.module_plan(2)
    lines, receipt = ov.build_overlay(base_lines, 7, plan, {})
    records = [json.loads(line) for line in lines]
    assert receipt['counts'] == {'nodes_added': sum(r['type'] == 'node' for r in records),
                                 'edges_added': sum(r['type'] == 'relationship' for r in records)}
    assert len({t['entry'] for t in receipt['tasks']}) == len(plan) == 6
    assert len({t['target'] for t in receipt['tasks']}) == 3 and len({t['template'] for t in receipt['tasks']}) == 3
    ids = [r['id'] for r in records]
    assert len(ids) == len(set(ids))
    sids = [r['properties']['objectid'] for r in records if r['type'] == 'node']
    assert len(sids) == len(set(sids)) and all(s.startswith(DOMAIN_SID + '-') for s in sids)


def test_only_the_final_edge_touches_an_existing_object(base_lines):
    lines, receipt = ov.build_overlay(base_lines, 7, ov.module_plan(1), {})
    base_ids = {json.loads(l)['id'] for l in base_lines if json.loads(l)['type'] == 'node'}
    touching = [r for r in map(json.loads, lines) if r['type'] == 'relationship'
                and (r['start']['id'] in base_ids or r['end']['id'] in base_ids)]
    assert len(touching) == 3                                    # one per module
    assert all(r['end']['id'] in base_ids and r['start']['id'] not in base_ids for r in touching)


def test_relations_are_only_those_the_action_model_supports():
    supported = {'HasSession', 'AdminTo', 'GenericAll', 'GenericWrite', 'WriteDacl', 'WriteOwner', 'Owns'}
    for template in ov.TEMPLATES.values():
        assert {label for *_, label in template['edges']} <= supported


def test_missing_target_or_relation_fails_loudly(base_lines):
    with pytest.raises(ValueError, match='not in the base graph'):
        ov.build_overlay(base_lines, 7, [{'template': 't1_admin_vs_acl', 'target_name': 'NOPE@TESTLAB.LOCALE'}], {})
    thin = [l for l in base_lines if json.loads(l).get('label') != 'Owns']
    with pytest.raises(ValueError, match='Owns'):
        ov.build_overlay(thin, 7, ov.module_plan(1), {})
