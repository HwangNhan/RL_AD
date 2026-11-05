"""R3: ACEs on an OU are inherited by the objects the OU contains (opt-in, `inherit_ou_aces=True`). Synthetic fixtures only."""
from rladpath.actions import scaled_catalog as sc
from rladpath.data import neo4j_jsonl as nj
from rladpath.experiment_v2 import scoped_universe
from rladpath.graph.capability_graph import build_multigraph
from test_neo4j_jsonl import DOMAIN, node, rel, write

ALICE, WS, CAROL, HELPDESK, EVE = (f'{DOMAIN}-{n}' for n in (1001, 2001, 1003, 3001, 1004))


def lab(tmp_path, right='GenericAll', inherit=True):
    rows = [node(0, ['Domain'], 'LAB.LOCAL', DOMAIN), node(1, ['OU'], 'Staff', f'{DOMAIN}-OU1'), node(2, ['OU'], 'Sales', f'{DOMAIN}-OU2'),
            node(3, ['OU'], 'Locked', f'{DOMAIN}-OU3', blocksInheritance=True), node(4, ['User'], 'alice', ALICE), node(5, ['Computer'], 'ws1', WS),
            node(6, ['User'], 'carol', CAROL), node(7, ['User'], 'eve', EVE), node(8, ['Group'], 'helpdesk', HELPDESK)]
    rows += [rel(0, 'Contains', 0, ['Domain'], 1, ['OU']), rel(1, 'Contains', 1, ['OU'], 2, ['OU']), rel(2, 'Contains', 1, ['OU'], 3, ['OU']),
             rel(3, 'Contains', 2, ['OU'], 4, ['User']), rel(4, 'Contains', 1, ['OU'], 5, ['Computer']), rel(5, 'Contains', 3, ['OU'], 6, ['User']),
             rel(6, 'MemberOf', 7, ['User'], 8, ['Group']), rel(7, right, 8, ['Group'], 1, ['OU'])]
    return nj.convert(write(tmp_path, rows), inherit_ou_aces=inherit)


def aces_on(data, objectid):
    return [a for bucket in data.values() for o in bucket if o['ObjectIdentifier'] == objectid for a in o['Aces']]


def test_off_by_default_nothing_is_inherited(tmp_path):
    data, report = lab(tmp_path, inherit=False)
    assert report['ou_inheritance'] == {'enabled': False}
    assert aces_on(data, ALICE) == [] and aces_on(data, WS) == []


def test_ace_reaches_nested_objects_but_not_through_a_blocking_ou(tmp_path):
    data, report = lab(tmp_path)
    assert aces_on(data, ALICE) == [{'PrincipalSID': HELPDESK, 'RightName': 'GenericAll', 'IsInherited': True}]
    assert aces_on(data, WS) == [{'PrincipalSID': HELPDESK, 'RightName': 'GenericAll', 'IsInherited': True}]
    assert aces_on(data, CAROL) == [] and aces_on(data, f'{DOMAIN}-OU3') == []
    assert aces_on(data, f'{DOMAIN}-OU1') == [{'PrincipalSID': HELPDESK, 'RightName': 'GenericAll', 'IsInherited': False}]
    assert report['ou_inheritance'] == {'enabled': True, 'ou_aces': 1, 'inherited_by_right': {'GenericAll': 3}, 'inherited_total': 3}


def test_admin_to_on_an_ou_reaches_computers_only(tmp_path):
    data, report = lab(tmp_path, right='AdminTo')
    ws = next(o for o in data['computers'] if o['ObjectIdentifier'] == WS)
    assert ws['LocalGroups'] == [{'ObjectIdentifier': f'{WS}-544', 'Results': [{'ObjectIdentifier': HELPDESK}]}]
    assert report['ou_inheritance']['inherited_by_right'] == {'AdminTo': 1}


def test_extended_rights_are_inherited_with_the_child_object_type(tmp_path):
    _, report = lab(tmp_path, right='ForceChangePassword')
    assert sorted((a['object'], a['object_type']) for a in report['extended_aces']) == sorted(
        [(f'{DOMAIN}-OU1', 'ous'), (f'{DOMAIN}-OU2', 'ous'), (ALICE, 'users'), (WS, 'computers')])


def test_member_of_the_trustee_gets_control_of_the_inherited_object(tmp_path):
    for right in ('GenericAll', 'ForceChangePassword'):
        data, report = lab(tmp_path, right=right)
        graph = build_multigraph(data, action_model_version='a3-capabilities-v2')
        sc.add_extended_edges(graph, report['extended_aces'])
        controlled = {(a['source'], a['target']) for a in sc.build(graph, extended=True).values() if a['type'] == 'CONTROL_OBJECT'}
        assert (HELPDESK, ALICE) in controlled, right
        assert (HELPDESK, CAROL) not in controlled, right


def test_group_granted_add_member_counts_only_for_members_of_the_holder(tmp_path):
    sales = f'{DOMAIN}-3002'
    rows = [node(0, ['Domain'], 'LAB.LOCAL', DOMAIN), node(1, ['OU'], 'Groups', f'{DOMAIN}-OU1'), node(2, ['Group'], 'sales', sales),
            node(3, ['User'], 'eve', EVE), node(4, ['User'], 'alice', ALICE), node(5, ['Group'], 'helpdesk', HELPDESK)]
    rows += [rel(0, 'Contains', 1, ['OU'], 2, ['Group']), rel(1, 'MemberOf', 3, ['User'], 5, ['Group']), rel(2, 'AddMember', 5, ['Group'], 1, ['OU'])]
    data, report = nj.convert(write(tmp_path, rows), inherit_ou_aces=True)
    graph = build_multigraph(data, action_model_version='a3-capabilities-v2')
    actions = sc.build(graph, extended=True)
    adds = [a for a in actions.values() if a['type'] == 'ADD_MEMBER' and a['target'] == sales]
    assert {a['actor'] for a in adds} == {EVE, ALICE}  # the protected builder lists every enabled user; membership is checked when it runs
    assert {scoped_universe.action_origin(a) for a in adds} == {HELPDESK}
    assert scoped_universe.membership_aware_entry(graph, actions, EVE)['eligible'] is True
    assert scoped_universe.membership_aware_entry(graph, actions, ALICE)['rejections'] == ['no_outgoing_action']
