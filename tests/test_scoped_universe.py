"""R3: assumed-breach universe for large graphs. Synthetic fixture only."""
import json

import pytest

from rladpath.actions import scaled_catalog
from rladpath.data import neo4j_jsonl as nj
from rladpath.experiment_v2 import lazy_universe, scoped_universe
from rladpath.graph.capability_graph import build_multigraph
from test_neo4j_jsonl import DOMAIN, node, rel, write


def lab(tmp_path, names=('alice', 'bob', 'carol', 'Domain Admins', 'Staff')):
    alice, bob, carol, da, staff = names
    rows = [node(0, ['Domain'], 'LAB.LOCAL', DOMAIN, highvalue=True),
            node(1, ['User', 'Compromised'], alice, f'{DOMAIN}-1001'), node(2, ['User'], bob, f'{DOMAIN}-1002', highvalue=True),
            node(3, ['User'], carol, f'{DOMAIN}-1003', hasspn=True), node(4, ['Group'], da, f'{DOMAIN}-512'),
            node(5, ['Group'], staff, f'{DOMAIN}-3001', highvalue=True)]
    rows += [rel(0, 'GenericAll', 1, ['User'], 2, ['User']), rel(1, 'GenericAll', 2, ['User'], 4, ['Group']),
             rel(2, 'MemberOf', 3, ['User'], 5, ['Group']), rel(3, 'GenericAll', 3, ['User'], 5, ['Group'])]
    data, report = nj.convert(write(tmp_path, rows, f'{names[0]}.jsonl'))
    graph = build_multigraph(data, action_model_version='a3-capabilities-v2')
    return graph, scaled_catalog.build(graph), report


def test_entries_come_only_from_the_data_s_compromised_marking(tmp_path):
    graph, actions, report = lab(tmp_path)
    universe = scoped_universe.build(graph, actions, scoped_universe.evidence_entries(report))
    assert [e for e, _ in universe.entries] == [f'{DOMAIN}-1001']
    full = lazy_universe.build_lazy_universe(graph, actions)
    assert len(full.entries) > len(universe.entries)


def test_targets_are_chosen_by_identity_never_by_the_source_highvalue_flag(tmp_path):
    graph, actions, report = lab(tmp_path)
    universe = scoped_universe.build(graph, actions, scoped_universe.evidence_entries(report))
    kept = {t for t, *_ in universe.targets}
    assert f'{DOMAIN}-512' in kept and DOMAIN in kept
    assert f'{DOMAIN}-1002' not in kept and f'{DOMAIN}-3001' not in kept
    assert universe.excluded_targets[f'{DOMAIN}-3001'] == ['outside_target_scope']


def test_a_goal_mode_the_scaled_catalogue_cannot_serve_is_excluded_with_its_reason(tmp_path):
    graph, actions, report = lab(tmp_path)
    universe = scoped_universe.build(graph, actions, scoped_universe.evidence_entries(report), target_classes=('tier0_group', 'domain_object', 'kerberoastable_account'))
    assert all(goal not in ('TGS_ACQUIRED', 'TICKET_OBTAINED') for _, _, _, goal, _ in universe.targets)
    assert universe.counts['scope']['excluded_goal_modes'] == scoped_universe.SCALED_CATALOG_EXCLUSIONS


def test_the_scope_is_part_of_the_universe_identity_and_names_do_not_change_it(tmp_path):
    graph, actions, report = lab(tmp_path)
    a = scoped_universe.build(graph, actions, scoped_universe.evidence_entries(report))
    graph2, actions2, report2 = lab(tmp_path, ('x1', 'x2', 'x3', 'Renamed Admins', 'Other'))
    b = scoped_universe.build(graph2, actions2, scoped_universe.evidence_entries(report2))
    assert a.fingerprint == b.fingerprint and len(a) == len(b)
    assert a.fingerprint != lazy_universe.build_lazy_universe(graph, actions).fingerprint


def group_lab(tmp_path, alice_in_da=False, flag=False):
    rows = [node(0, ['Domain'], 'LAB.LOCAL', DOMAIN), node(1, ['User', 'Compromised'], 'alice', f'{DOMAIN}-1001', highvalue=flag),
            node(2, ['Group'], 'Helpdesk', f'{DOMAIN}-3001'), node(3, ['User'], 'bob', f'{DOMAIN}-1002'), node(4, ['Group'], 'Domain Admins', f'{DOMAIN}-512')]
    rows += [rel(0, 'MemberOf', 1, ['User'], 2, ['Group']), rel(1, 'GenericAll', 2, ['Group'], 3, ['User']),
             rel(2, 'GenericAll', 3, ['User'], 4, ['Group'])]
    if alice_in_da:
        rows.append(rel(3, 'MemberOf', 1, ['User'], 4, ['Group']))
    data, report = nj.convert(write(tmp_path, rows, f'g{int(alice_in_da)}{int(flag)}.jsonl'))
    graph = build_multigraph(data, action_model_version='a3-capabilities-v2')
    return graph, scaled_catalog.build(graph), report


def test_an_account_whose_rights_come_from_its_group_is_an_eligible_entry(tmp_path):
    graph, actions, report = group_lab(tmp_path)
    universe = scoped_universe.build(graph, actions, scoped_universe.evidence_entries(report))
    assert [e for e, _ in universe.entries] == [f'{DOMAIN}-1001']
    verdict = scoped_universe.membership_aware_entry(graph, actions, f'{DOMAIN}-1001')
    assert verdict['evidence']['direct_action_source'] is False and verdict['evidence']['action_source_groups'] == [f'{DOMAIN}-3001']
    from rladpath.experiment_v2 import task_scope
    assert 'no_outgoing_action' in task_scope.entry_assessment(graph, actions, f'{DOMAIN}-1001')['rejections']   # the default Auto gate is unchanged


def test_the_source_highvalue_flag_only_warns_but_a_tier0_membership_rejects(tmp_path):
    graph, actions, _ = group_lab(tmp_path, flag=True)
    flagged = scoped_universe.membership_aware_entry(graph, actions, f'{DOMAIN}-1001')
    assert flagged['eligible'] is True and flagged['warnings'] == ['source_highvalue_flag']
    graph, actions, _ = group_lab(tmp_path, alice_in_da=True)
    member = scoped_universe.membership_aware_entry(graph, actions, f'{DOMAIN}-1001')
    assert member['eligible'] is False and 'known_privileged' in member['rejections']


def test_an_account_with_no_right_at_all_is_still_rejected(tmp_path):
    graph, actions, _ = lab(tmp_path)
    verdict = scoped_universe.membership_aware_entry(graph, actions, f'{DOMAIN}-1003')
    assert verdict['eligible'] is True
    lonely = scoped_universe.membership_aware_entry(graph, actions, DOMAIN)
    assert 'unsupported_entry_type' in lonely['rejections']


def test_no_entry_is_refused(tmp_path):
    graph, actions, _ = lab(tmp_path)
    with pytest.raises(ValueError):
        scoped_universe.build(graph, actions, [])
