import json
import sys
from pathlib import Path

import networkx as nx
import pytest

from rladpath.evaluation.choke_point_protocol import select_entry_disjoint
from rladpath.evaluation.choke_point_targets import (REQUIRED_TASK_FIELDS, entry_eligibility, parse_sid,
                                                     target_eligibility, validate_task_semantics)

ROOT = Path(__file__).resolve().parents[1]
DOM = 'S-1-5-21-1-2-3'


@pytest.mark.parametrize('node', [
    'TESTLAB.LOCALE-S-1-5-32-546', f'{DOM}-514', 'TESTLAB.LOCALE-S-1-5-32-555', 'TESTLAB.LOCALE-S-1-5-32-558',
    'TESTLAB.LOCALE-S-1-5-32-559', 'TESTLAB.LOCALE-S-1-5-32-560', f'{DOM}-553', 'TESTLAB.LOCALE-S-1-5-32-575',
    'TESTLAB.LOCALE-S-1-1-0', 'TESTLAB.LOCALE-S-1-5-11', 'TESTLAB.LOCALE-S-1-5-32-545'])
def test_generic_builtin_groups_are_rejected_even_when_source_marks_them_highvalue(node):
    result = target_eligibility(node, {'type': 'Group'}, source_highvalue=True)
    assert result['eligible'] is False and result['target_security_class'] is None
    assert result['target_eligibility_reason'].startswith('excluded')


def test_unflagged_ordinary_group_is_rejected():
    result = target_eligibility(f'{DOM}-1234', {'type': 'Group'}, source_highvalue=False)
    assert not result['eligible'] and 'not marked high value' in result['target_eligibility_reason']


def test_source_highvalue_property_is_accepted():
    result = target_eligibility(f'{DOM}-1001', {'type': 'Group'}, source_highvalue=True)
    assert result['eligible'] and result['target_security_class'] == 'source_highvalue_object'
    assert result['source_highvalue_property'] is True


@pytest.mark.parametrize('node,label', [
    (f'{DOM}-512', 'Domain Admins'), (f'{DOM}-519', 'Enterprise Admins'), (f'{DOM}-518', 'Schema Admins'),
    (f'{DOM}-526', 'Key Admins'), (f'{DOM}-527', 'Enterprise Key Admins'), (f'{DOM}-516', 'Domain Controllers'),
    ('TESTLAB.LOCALE-S-1-5-32-544', 'Administrators')])
def test_tier0_sid_is_accepted_without_the_source_flag_or_name(node, label):
    result = target_eligibility(node, {'type': 'Group', 'name': 'RENAMED'}, source_highvalue=False)
    assert result['eligible'] and result['target_security_class'] == 'tier0_group'
    assert label in result['target_eligibility_reason']


@pytest.mark.parametrize('node,label', [
    ('TESTLAB.LOCALE-S-1-5-32-548', 'Account Operators'), ('TESTLAB.LOCALE-S-1-5-32-549', 'Server Operators'),
    ('TESTLAB.LOCALE-S-1-5-32-551', 'Backup Operators')])
def test_operator_groups_are_high_privilege_but_not_tier0(node, label):
    result = target_eligibility(node, {'type': 'Group'}, source_highvalue=False)
    assert result['eligible'] and result['target_security_class'] == 'high_privilege_group'
    assert label in result['target_eligibility_reason'] and 'Tier-0' not in result['target_eligibility_reason'].replace(
        '(not Tier-0)', '')


def test_domain_object_is_a_replication_capable_objective():
    result = target_eligibility(DOM, {'type': 'Domain'}, source_highvalue=True)
    assert result['eligible'] and result['target_security_class'] == 'domain_object'


def test_sid_parsing_uses_identifiers_not_names():
    assert parse_sid('TESTLAB.LOCALE-S-1-5-32-544') == ('S-1-5-32-544', 544, 'builtin')
    assert parse_sid(f'{DOM}-512') == (f'{DOM}-512', 512, 'domain')
    assert parse_sid(DOM)[2] == 'domain_object'


def entry_graph():
    graph = nx.MultiDiGraph()
    for name, kind in (('U1', 'User'), ('U2', 'User'), ('C1', 'Computer'), ('ADM', 'User')):
        graph.add_node(name, type=kind, enabled=True)
    graph.add_node(f'{DOM}-512', type='Group')
    graph.add_node(f'{DOM}-1500', type='Group')
    graph.add_edge('ADM', f'{DOM}-512', relation='MemberOf')
    graph.add_edge('U2', f'{DOM}-1500', relation='MemberOf')
    graph.add_edge(f'{DOM}-1500', f'{DOM}-512', relation='MemberOf')
    return graph


def test_low_privilege_user_and_machine_entries_are_accepted():
    graph = entry_graph()
    assert entry_eligibility(graph, 'U1', False, 'T')['entry_security_class'] == 'low_privilege_user'
    assert entry_eligibility(graph, 'C1', False, 'T')['entry_security_class'] == 'low_privilege_machine'


def test_privileged_entries_are_rejected():
    graph = entry_graph()
    assert not entry_eligibility(graph, 'U1', True, 'T')['eligible']  # source marks it high value
    assert 'Tier-0' in entry_eligibility(graph, 'ADM', False, 'T')['entry_reason']  # direct member
    assert 'Tier-0' in entry_eligibility(graph, 'U2', False, 'T')['entry_reason']  # nested membership
    assert not entry_eligibility(graph, 'U1', False, 'U1')['eligible']  # entry equals target


def task(i, entry, target='T1'):
    return {'task_id': f't{i}', 'entry': entry, 'target': target}


def test_one_entry_cannot_fill_four_test_slots():
    same = [task(i, 'PAW-00033', f'T{i}') for i in range(16)]
    assert select_entry_disjoint(same, 4, seed=1) is None


def test_distinct_entries_with_target_diversity_are_picked_deterministically():
    pool = [task(i, f'E{i}', f'T{i % 3}') for i in range(10)]
    first = select_entry_disjoint(pool, 4, seed=7)
    assert first == select_entry_disjoint(list(reversed(pool)), 4, seed=7)
    assert len({t['entry'] for t in first}) == 4 and len({t['target'] for t in first}) >= 2


def test_single_target_pool_is_rejected():
    assert select_entry_disjoint([task(i, f'E{i}') for i in range(8)], 4, seed=1) is None


def complete_task():
    return {'task_id': 'x', 'target_security_class': 'tier0_group', 'target_eligibility_reason': 'Tier-0 SID mapping',
            'target_sid': f'{DOM}-512', 'source_highvalue_property': False,
            'entry_security_class': 'low_privilege_user'}


def test_semantic_validation_accepts_complete_metadata_and_blocks_missing_fields():
    assert validate_task_semantics(complete_task())
    for field in REQUIRED_TASK_FIELDS:
        broken = complete_task()
        broken.pop(field)
        with pytest.raises(ValueError, match='semantic metadata'):
            validate_task_semantics(broken)
    bad = {**complete_task(), 'target_security_class': 'generic_group'}
    with pytest.raises(ValueError, match='disallowed target'):
        validate_task_semantics(bad)


def test_publish_is_blocked_without_semantic_metadata(tmp_path, monkeypatch):
    sys.path.insert(0, str(ROOT))
    from scripts import discover_choke_point_protocol_v2 as cli
    monkeypatch.setattr(cli, 'CONFIG', tmp_path / 'protocol.yaml')
    run = tmp_path / 'run'
    run.mkdir()
    tasks = [{k: v for k, v in complete_task().items() if k != 'target_sid'}]
    (run / 'protocol.json').write_text(json.dumps({'train_tasks': tasks, 'development_tasks': [],
                                                   'test_tasks': []}), encoding='utf-8')
    (run / 'discovery_manifest.json').write_text('{}', encoding='utf-8')
    with pytest.raises(ValueError, match='semantic metadata'):
        cli.publish(run, {'files': {'protocol.json': cli.sha256_file(run / 'protocol.json')},
                          'run_id': 'r', 'seed': 1})
    assert not (tmp_path / 'protocol.yaml').exists() and not (tmp_path / 'current.json').exists()


def test_selector_recovers_an_entry_whose_first_target_was_taken():
    pool = [task(0, 'E1', 'A'), task(1, 'E1', 'B'), task(2, 'E2', 'A'), task(3, 'E3', 'A'), task(4, 'E4', 'B')]
    for seed in range(25):
        picked = select_entry_disjoint(pool, 4, seed=seed)
        assert picked is not None and len({t['entry'] for t in picked}) == 4
        assert max(sum(t['target'] == x for t in picked) for x in ('A', 'B')) <= 2
        assert picked == select_entry_disjoint(list(reversed(pool)), 4, seed=seed)
