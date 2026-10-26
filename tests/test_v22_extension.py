import json

import pytest

from rladpath.experiment_v2 import adaptive_gate as ag
from rladpath.experiment_v2 import fixtures_v22 as fx
from rladpath.experiment_v2 import overlay_v22 as ov
from rladpath.experiment_v2 import overlay_v22_ext as ext
from rladpath.experiment_v2 import pilot_v22 as pilot
from rladpath.experiment_v2 import structural_v22 as st
from rladpath.experiment_v2 import v22

DOMAIN_SID = 'S-1-5-21-1-2-3'


def node(i, labels, name, **props):
    base = {'domain': 'TESTLAB.LOCALE', 'name': name, 'objectid': f'{DOMAIN_SID}-{1000 + i}', 'highvalue': False}
    return {'id': str(i), 'labels': labels, 'properties': {**base, **props}, 'type': 'node'}


def rel(i, label, start, end):
    return {'type': 'relationship', 'id': f'r_{i}', 'label': label, 'properties': {'isacl': True},
            'start': {'id': start['id'], 'labels': start['labels']}, 'end': {'id': end['id'], 'labels': end['labels']}}


@pytest.fixture
def base_lines():
    domain = node(0, ['Base', 'Domain'], 'TESTLAB.LOCALE', objectid=DOMAIN_SID, highvalue=True)
    user = node(1, ['Base', 'User'], 'ALICE@TESTLAB.LOCALE', enabled=True, hasspn=False, dontreqpreauth=False)
    computer = node(2, ['Base', 'Computer'], 'PC1.TESTLAB.LOCALE', enabled=True)
    group = node(3, ['Base', 'Group'], 'STAFF@TESTLAB.LOCALE')
    targets = [node(10 + i, ['Base', 'Group'], name, highvalue=True) for i, name in enumerate(ov.TARGET_NAMES)]
    records = [domain, user, computer, group, *targets]
    labels = ['HasSession', 'AdminTo', 'GenericAll', 'WriteDacl', 'WriteOwner', 'GenericWrite', 'Owns', 'GetChanges', 'GetChangesAll']
    records += [rel(i, label, user, group) for i, label in enumerate(labels)]
    return [json.dumps(r) for r in records]


def test_extension_overlay_is_deterministic_labelled_and_never_edits_the_base(base_lines):
    names = list(ext.TEMPLATES)
    a, ra = ext.build_extension_overlay(base_lines, 5, names, {'t': names})
    b, rb = ext.build_extension_overlay(base_lines, 5, names, {'t': names})
    assert a == b and ra == rb and not set(a) & set(base_lines)
    assert ra['dataset_class'] == 'adsynth_derived_controlled' and ra['synthetic'] and not ra['empirical'] and ra['topology_overlay']
    assert ra['counts']['nodes_added'] == sum(1 for r in map(json.loads, a) if r['type'] == 'node')
    assert len({t['entry'] for t in ra['tasks']}) == 3


def test_target_kinds_and_goal_modes_are_the_declared_ones(base_lines):
    _, receipt = ext.build_extension_overlay(base_lines, 5, list(ext.TEMPLATES), {})
    kinds = {t['template']: (t['target_kind'], t['goal_mode'], t['horizon']) for t in receipt['tasks']}
    assert kinds == {'t4_three_routes': ('group', 'OBJECT_CONTROL', 8), 't5_late_branch': ('hv_computer', 'OBJECT_CONTROL', 9),
                     't6_nested_switch': ('group', 'OBJECT_CONTROL', 10)}
    hv = [n for n in receipt['added_nodes'] if n['role'] == 'HVCOMPUTER']
    assert len(hv) == 1 and hv[0]['highvalue'] is True
    targets = {t['target_name'] for t in receipt['tasks'] if t['target_kind'] == 'group'}
    assert len(targets) == 2                                   # two different Tier-0 groups


def test_only_supported_relations_and_final_edges_are_the_only_ones_touching_existing_objects(base_lines):
    supported = {'HasSession', 'AdminTo', 'GenericAll', 'GenericWrite', 'WriteDacl', 'WriteOwner', 'Owns', 'GetChanges', 'GetChangesAll'}
    for template in ext.TEMPLATES.values():
        labels = {x for *_, lab in template['edges'] for x in ([lab] if isinstance(lab, str) else lab)}
        assert labels <= supported
    lines, _ = ext.build_extension_overlay(base_lines, 5, list(ext.TEMPLATES), {})
    base_ids = {json.loads(l)['id'] for l in base_lines if json.loads(l)['type'] == 'node'}
    touching = [r for r in map(json.loads, lines) if r['type'] == 'relationship'
                and (r['start']['id'] in base_ids or r['end']['id'] in base_ids)]
    assert len(touching) == 2                                  # t4 and t6 end in an existing group; t5 ends in its own computer


# ---- structural gate pieces on a fixture (exact only)
@pytest.fixture(scope='module')
def solved():
    cfg = v22.read_config()
    table, p_max = v22.load_table22(v22.ROOT / cfg['data']['action_table'])
    f = fx.alert_switch()
    env = v22.make_env22(cfg, table, p_max, f['graph'], f['actions'], {'entry': 'C0', 'target': 'T', 'horizon': 8})
    return env, ag.solve_with_action_values(env), cfg, table, p_max, f


def test_optimal_route_masses_add_up_to_the_goal_probability(solved):
    env, dp, *_ = solved
    masses = st.optimal_route_masses(env, dp)
    _, goal = pilot.exact_policy_value(env, pilot.dp_chooser(env, dp))
    assert sum(masses.values()) == pytest.approx(goal)
    assert len(masses) >= 2                                    # the optimal policy completes the goal through different routes


def test_extension_gate_reports_each_condition(solved):
    env, dp, cfg, table, p_max, f = solved
    row = st.audit_extension_task(cfg, table, p_max, f['graph'], f['actions'],
                                  {'entry': 'C0', 'target': 'T', 'horizon': 8, 'task_id': 'fx'}, 'fixture')
    verdict = st.extension_gate(row, 't4_three_routes')
    assert row['hard_internal_choke_points'] >= 1 and row['negative_candidates_gt'] >= 2 and row['replay_validity']
    assert row['ground_truth_status'] == 'complete' and row['clone_isolation_ok']
    assert verdict['checks']['alert_switch_occupancy'] and verdict['checks']['adaptive_gap']
    assert not verdict['checks']['route_count']                # the fixture has two routes, t4 needs three
    assert not verdict['pass']
