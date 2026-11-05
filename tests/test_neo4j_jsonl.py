"""R3: the Neo4j-style JSONL export is rewritten into the SharpHound-shaped data the project's own graph and action builders read. Synthetic fixtures only."""
import json
from collections import Counter

import pytest

from rladpath.actions.action_model import build_action_candidates
from rladpath.data import neo4j_jsonl as nj
from rladpath.graph.capability_graph import build_multigraph

DOMAIN = 'S-1-5-21-1-2-3'


def node(internal, label, name, objectid, **props):
    return {'id': str(internal), 'labels': ['Base', *label], 'type': 'node',
            'properties': {'domain': 'LAB.LOCAL', 'name': name, 'objectid': objectid, 'enabled': True, **props}}


def rel(number, label, start, start_labels, end, end_labels):
    return {'type': 'relationship', 'id': f'r_{number}', 'label': label, 'properties': {},
            'start': {'id': str(start), 'labels': start_labels}, 'end': {'id': str(end), 'labels': end_labels}}


def fixture(names=('alice', 'ws1', 'admins', 'bob')):
    alice, ws, grp, bob = names
    rows = [node(0, ['Domain'], 'LAB.LOCAL', DOMAIN, highvalue=True),
            node(1, ['User'], alice, f'{DOMAIN}-1001'), node(2, ['Computer'], ws, f'{DOMAIN}-2001'),
            node(3, ['Group'], grp, f'{DOMAIN}-3001'), node(4, ['User', 'Compromised'], bob, f'{DOMAIN}-1002'),
            node(5, ['Group', 'User'], 'odd', f'{DOMAIN}-3002')]
    rows += [rel(0, 'AdminTo', 1, ['User'], 2, ['Computer']), rel(1, 'MemberOf', 1, ['User'], 3, ['Group']),
             rel(2, 'GenericAll', 3, ['Group'], 4, ['User']), rel(3, 'HasSession', 2, ['Computer'], 4, ['User']),
             rel(4, 'CanRDP', 1, ['User'], 2, ['Computer']), rel(5, 'Contains', 0, ['Domain'], 1, ['User']),
             rel(6, 'GenericAll', 1, ['User'], 99, ['User'])]
    return rows


def write(tmp_path, rows, name='g.jsonl'):
    path = tmp_path / name
    path.write_text('\n'.join(json.dumps(r) for r in rows) + '\n', encoding='utf-8')
    return path


def build(path):
    data, report = nj.convert(path)
    graph = build_multigraph(data, action_model_version='a3-capabilities-v2')
    return graph, build_action_candidates(graph), report


def test_the_projects_builders_see_the_same_objects_and_rights(tmp_path):
    graph, actions, report = build(write(tmp_path, fixture()))
    relations = Counter(d['relation'] for _, _, d in graph.edges(data=True))
    assert relations['MemberOf'] == 1 and relations['AdminTo'] == 1 and relations['ACLCapability'] == 1 and relations['HasSession'] == 1
    assert Counter(a['type'] for a in actions.values()) >= Counter({'ADMIN_ACCESS': 1, 'CONTROL_OBJECT': 1, 'SESSION_CREDENTIAL_ACCESS': 1})
    assert graph.nodes[f'{DOMAIN}-1001']['domain_sid'] == DOMAIN
    assert graph.nodes[f'{DOMAIN}-3002']['type'] == 'Group'            # labelled Group and User: Group wins


def test_unsupported_relationships_are_counted_and_never_become_actions(tmp_path):
    graph, actions, report = build(write(tmp_path, fixture()))
    assert report['unsupported_relationships'] == {'CanRDP': 1, 'Contains': 1}
    assert report['dangling_relationships'] == 1
    assert not any(a['capability'] in ('CanRDP', 'Contains') for a in actions.values())


def test_the_report_names_the_hinted_entries_from_the_export_itself(tmp_path):
    _, _, report = build(write(tmp_path, fixture()))
    assert [h['objectid'] for h in report['entry_hints']] == [f'{DOMAIN}-1002']
    assert report['nodes'] == 6 and report['relationships'] == 7 and report['domains'] == {'LAB.LOCAL': DOMAIN}


def test_display_names_do_not_change_the_structure(tmp_path):
    a = build(write(tmp_path, fixture(), 'a.jsonl'))
    b = build(write(tmp_path, fixture(('zed', 'box9', 'crew', 'yan')), 'b.jsonl'))
    shape = lambda g, acts: (sorted((u, v, d['relation']) for u, v, d in g.edges(data=True)), sorted(x['id'] for x in acts.values()))  # noqa: E731
    assert shape(a[0], a[1]) == shape(b[0], b[1])


def test_a_malformed_line_or_an_unknown_record_fails_closed_with_the_line_number(tmp_path):
    bad = tmp_path / 'bad.jsonl'
    bad.write_text(json.dumps(fixture()[0]) + '\n{not json}\n', encoding='utf-8')
    with pytest.raises(nj.JsonlError, match='dòng 2'):
        nj.convert(bad)
    other = write(tmp_path, [{'type': 'mystery'}], 'o.jsonl')
    with pytest.raises(nj.JsonlError, match='dòng 1'):
        nj.convert(other)


def test_a_duplicate_node_id_or_a_missing_objectid_is_refused(tmp_path):
    rows = fixture()
    with pytest.raises(nj.JsonlError, match='trùng'):
        nj.convert(write(tmp_path, rows + [rows[1]], 'd.jsonl'))
    broken = node(9, ['User'], 'x', None)
    broken['properties'].pop('objectid')
    with pytest.raises(nj.JsonlError, match='objectid'):
        nj.convert(write(tmp_path, rows + [broken], 'm.jsonl'))


def test_the_module_reads_no_learned_quantity():
    from pathlib import Path
    source = Path(nj.__file__).read_text(encoding='utf-8').lower()
    assert not [w for w in ('q_table', 'qtable', 'trainer', 'pickle', 'eval(', 'exec(') if w in source]


def test_property_types_are_normalised_to_sharphound_types(tmp_path):
    rows = [node(0, ['Domain'], 'LAB.LOCAL', DOMAIN), node(1, ['User'], 'administrator', f'{DOMAIN}-500', enabled=[True]),
            node(2, ['User'], 'krbtgt', f'{DOMAIN}-502', enabled=[False], serviceprincipalnames='kadmin/changepw'),
            node(3, ['Computer'], 'ws1', f'{DOMAIN}-2001', serviceprincipalnames='HOST/ws1,cifs/ws1', sidhistory=''),
            node(4, ['Group'], 'g', f'{DOMAIN}-3001', admincount='null', highvalue='null')]
    data, report = nj.convert(write(tmp_path, rows))
    props = {o['ObjectIdentifier']: o['Properties'] for bucket in data.values() for o in bucket}
    assert props[f'{DOMAIN}-500']['enabled'] is True and props[f'{DOMAIN}-502']['enabled'] is False
    assert props[f'{DOMAIN}-502']['serviceprincipalnames'] == ['kadmin/changepw']
    assert props[f'{DOMAIN}-2001']['serviceprincipalnames'] == ['HOST/ws1', 'cifs/ws1'] and props[f'{DOMAIN}-2001']['sidhistory'] == []
    assert 'admincount' not in props[f'{DOMAIN}-3001'] and 'highvalue' not in props[f'{DOMAIN}-3001']
    assert report['normalised_fields'] == {'enabled': 2, 'serviceprincipalnames': 2, 'sidhistory': 1, 'admincount': 1, 'highvalue': 1}
    graph = build_multigraph(data, action_model_version='a3-capabilities-v2')
    actions = build_action_candidates(graph)
    assert not any(a['type'] == 'KERBEROAST' and a['target'] == f'{DOMAIN}-502' for a in actions.values())  # disabled krbtgt is not roastable
