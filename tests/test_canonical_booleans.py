"""GD6: source booleans are read by one helper, never by truthiness; the graph keeps true/false/missing/invalid apart.

A JSON string "false" is non-empty text, so `bool("false")` is True: that exact coercion used to turn a source that said
nothing useful into HighValue evidence. Invalid and missing values are neither evidence of True nor confirmation of False.
"""
import hashlib
import json
from pathlib import Path

import pytest

from rladpath import graph_cache
from rladpath.data import source_booleans as sb
from rladpath.evaluation import choke_point_targets as targets
from rladpath.experiment_v2 import auto_task_selection as selection
from rladpath.graph.capability_graph import build_multigraph

DOMAIN = 'S-1-5-21-1-2-3'


# ------------------------------------------------------------------------------------- the helper


@pytest.mark.parametrize('props,value,status,raw', [
    ({'highvalue': True}, True, 'true', None),
    ({'highvalue': False}, False, 'false', None),
    ({}, None, 'missing', None),
    ({'highvalue': None}, None, 'missing', None),
    ({'highvalue': 'true'}, None, 'invalid', 'str'),
    ({'highvalue': 'false'}, None, 'invalid', 'str'),
    ({'highvalue': ''}, None, 'invalid', 'str'),
    ({'highvalue': 1}, None, 'invalid', 'int'),
    ({'highvalue': 0}, None, 'invalid', 'int'),
    ({'highvalue': 1.0}, None, 'invalid', 'float'),
    ({'highvalue': []}, None, 'invalid', 'list'),
    ({'highvalue': {}}, None, 'invalid', 'dict'),
    ({'highvalue': [True]}, None, 'invalid', 'list'),
])
def test_the_helper_reads_only_json_booleans(props, value, status, raw):
    assert sb.read_source_boolean(props, 'highvalue') == {'value': value, 'status': status, 'raw_type': raw}


def test_invalid_is_neither_true_nor_false():
    for raw in ('true', 'false', 0, 1, [], {}):
        got = sb.read_source_boolean({'highvalue': raw}, 'highvalue')
        assert got['value'] is None and got['status'] == 'invalid'


def test_the_first_present_key_wins_and_the_capitalised_spelling_is_a_fallback():
    assert sb.read_source_boolean({'HighValue': True}, 'highvalue', 'HighValue')['status'] == 'true'
    assert sb.read_source_boolean({'highvalue': False, 'HighValue': True}, 'highvalue', 'HighValue')['status'] == 'false'
    assert sb.read_source_boolean({'highvalue': None, 'HighValue': True}, 'highvalue', 'HighValue')['status'] == 'missing'


def test_a_non_mapping_is_missing_not_an_error():
    assert sb.read_source_boolean(None, 'highvalue')['status'] == 'missing'


def test_the_policy_is_versioned():
    assert sb.POLICY_VERSION == 'source-boolean-canonicalisation-v1'


def test_tally_counts_each_state_and_the_invalid_types_without_raw_values():
    rows = [{'highvalue': True}, {'highvalue': False}, {}, {'highvalue': 'false'}, {'highvalue': 'true'}, {'highvalue': 1}]
    tally = sb.tally(rows, 'highvalue')
    assert tally == {'true': 1, 'false': 1, 'missing': 1, 'invalid': 3, 'invalid_types': {'int': 1, 'str': 2}}
    assert 'false' not in json.dumps(tally['invalid_types'])          # types and counts only


# ------------------------------------------------------------------------------------- the graph builder


def dataset(users=(), computers=(), groups=()):
    return {'users': list(users), 'groups': list(groups), 'computers': list(computers), 'domains': [],
            'gpos': [], 'ous': [], 'containers': []}


def user(sid, **props):
    return {'ObjectIdentifier': sid, 'Properties': {'name': sid, 'enabled': True, **props}, 'Aces': []}


def test_the_graph_keeps_the_four_states_apart():
    graph = build_multigraph(dataset(users=[
        user('U-T', highvalue=True), user('U-F', highvalue=False), user('U-M'), user('U-S', highvalue='false'),
        user('U-N', highvalue=1)]), action_model_version='a3-capabilities-v2')
    got = {n: (graph.nodes[n]['highvalue'], graph.nodes[n]['highvalue_status'], graph.nodes[n]['highvalue_raw_type'])
           for n in ('U-T', 'U-F', 'U-M', 'U-S', 'U-N')}
    assert got == {'U-T': (True, 'true', None), 'U-F': (False, 'false', None), 'U-M': (None, 'missing', None),
                   'U-S': (None, 'invalid', 'str'), 'U-N': (None, 'invalid', 'int')}


def test_the_string_false_never_becomes_highvalue_evidence_in_the_graph():
    graph = build_multigraph(dataset(users=[user('U-S', highvalue='false')]), action_model_version='a3-capabilities-v2')
    assert graph.nodes['U-S']['highvalue'] is not True


def test_admincount_missing_is_not_false():
    graph = build_multigraph(dataset(users=[user('U-A', admincount=True), user('U-B', admincount=False), user('U-C'),
                                            user('U-D', admincount='1')]), action_model_version='a3-capabilities-v2')
    got = {n: (graph.nodes[n]['admincount'], graph.nodes[n]['admincount_status']) for n in ('U-A', 'U-B', 'U-C', 'U-D')}
    assert got == {'U-A': (True, 'true'), 'U-B': (False, 'false'), 'U-C': (None, 'missing'), 'U-D': (None, 'invalid')}


def test_only_the_raw_type_is_kept_for_an_invalid_value_never_the_value():
    graph = build_multigraph(dataset(users=[user('U-S', highvalue='secret-looking-text')]), action_model_version='a3-capabilities-v2')
    assert 'secret-looking-text' not in json.dumps({k: v for k, v in graph.nodes['U-S'].items()}, default=str)


def computer(sid, local_groups):
    return {'ObjectIdentifier': sid, 'Properties': {'name': sid, 'enabled': True}, 'Aces': [], 'LocalGroups': local_groups}


def test_a_local_group_with_only_a_name_never_creates_admin_to():
    comp = computer('C1', [{'Name': 'ADMINISTRATORS@LAB', 'Results': [{'ObjectIdentifier': 'U-1'}]}])
    graph = build_multigraph(dataset(users=[user('U-1')], computers=[comp]), action_model_version='a3-capabilities-v2')
    assert not [e for _, _, e in graph.edges(data=True) if e.get('relation') == 'AdminTo']


def test_a_local_group_with_the_real_identity_still_creates_admin_to():
    comp = computer('C1', [{'ObjectIdentifier': 'C1-544', 'Name': 'x', 'Results': [{'ObjectIdentifier': 'U-1'}]}])
    graph = build_multigraph(dataset(users=[user('U-1')], computers=[comp]), action_model_version='a3-capabilities-v2')
    assert [(u, v) for u, v, e in graph.edges(data=True) if e.get('relation') == 'AdminTo'] == [('U-1', 'C1')]


# ------------------------------------------------------------------------------------- consumers never use truthiness


def test_the_target_gate_ignores_a_non_boolean_source_flag():
    assert targets.target_eligibility('GROUP-1', {'type': 'Group'}, source_highvalue='false')['eligible'] is False
    assert targets.target_eligibility('GROUP-1', {'type': 'Group'}, source_highvalue='true')['eligible'] is False
    assert targets.target_eligibility('GROUP-1', {'type': 'Group'}, source_highvalue=1)['eligible'] is False
    assert targets.target_eligibility('GROUP-1', {'type': 'Group'}, source_highvalue=True)['eligible'] is True
    meta = targets.target_eligibility('GROUP-1', {'type': 'Group'}, source_highvalue='false')
    assert meta['source_highvalue_property'] is False


def test_the_entry_gate_is_not_triggered_by_a_string_flag():
    graph = build_multigraph(dataset(users=[user('U-1')]), action_model_version='a3-capabilities-v2')
    assert targets.entry_eligibility(graph, 'U-1', 'false', 'T')['eligible'] is True
    assert targets.entry_eligibility(graph, 'U-1', True, 'T')['eligible'] is False


def test_the_auto_selector_reads_highvalue_strictly():
    assert selection._highvalue({'highvalue': True}) is True
    for raw in ('true', 'false', 1, 0, None, [], {}):
        assert selection._highvalue({'highvalue': raw}) is False
    assert selection._highvalue(None) is False


def test_the_experiment_data_path_reads_highvalue_strictly(monkeypatch, tmp_path):
    from rladpath.experiment_v2 import data
    loaded = {'users': [user('U-T', highvalue=True), user('U-S', highvalue='false'), user('U-M')], 'groups': [],
              'computers': [], 'domains': [], 'gpos': [], 'ous': [], 'containers': []}
    monkeypatch.setattr(data, 'load_dataset', lambda *a, **k: loaded)
    _, _, highvalue = data.load_model({'dataset_dir': 'x', 'manifest': 'y'})
    assert highvalue == {'U-T': True, 'U-S': False, 'U-M': False}


def test_no_source_still_uses_bool_on_a_highvalue_value():
    root = Path(__file__).resolve().parents[1] / 'src/rladpath'
    for rel in ('graph/capability_graph.py', 'evaluation/choke_point_targets.py', 'experiment_v2/auto_task_selection.py',
                'experiment_v2/data.py'):
        text = (root / rel).read_text(encoding='utf-8')
        assert 'bool(props.get' not in text and "bool((data or {}).get('highvalue'))" not in text, rel
        assert "bool(obj['Properties'].get('highvalue'))" not in text and 'bool(source_highvalue)' not in text, rel


# ------------------------------------------------------------------------------------- parser and cache versions


def test_the_parser_version_is_v3_and_has_one_source():
    assert graph_cache.PARSER_VERSION == 'sharphound-loader-v3'
    root = Path(__file__).resolve().parents[1] / 'src/rladpath'
    for path in root.rglob('*.py'):
        if path.name == 'graph_cache.py':
            continue
        assert 'sharphound-loader-v' not in path.read_text(encoding='utf-8'), path


def test_v2_and_v3_have_different_cache_keys():
    one = graph_cache.cache_identity(source_hash='h', action_model_version='a', parser_version='sharphound-loader-v2')
    two = graph_cache.cache_identity(source_hash='h', action_model_version='a')
    assert one[0] != two[0] and one[1]['parser_version'] == 'sharphound-loader-v2' and two[1]['parser_version'] == 'sharphound-loader-v3'


def test_a_v2_cache_entry_is_not_reused_for_a_v3_graph(tmp_path):
    source = tmp_path / 'src'
    source.mkdir()
    body = json.dumps({'data': []}).encode()
    (source / 'x_users.json').write_bytes(body)
    (source / 'manifest.json').write_text(json.dumps({'x_users.json': hashlib.sha256(body).hexdigest()}), encoding='utf-8')
    calls = []

    def builder(label):
        def build():
            calls.append(label)
            return build_multigraph(dataset(users=[user('U-1')]), action_model_version='a3-capabilities-v2')
        return build
    common = dict(dataset_id='D', dataset_dir=source, manifest_path=source / 'manifest.json',
                  action_model_version='a3-capabilities-v2', cache_dir=tmp_path / 'cache')
    graph_cache.load_or_build(**common, builder=builder('v2'), parser_version='sharphound-loader-v2')
    _, meta = graph_cache.load_or_build(**common, builder=builder('v3'))
    assert calls == ['v2', 'v3'] and meta['cache_status'] == 'miss_rebuilt'
    assert meta['context']['parser_version'] == 'sharphound-loader-v3'
    _, again = graph_cache.load_or_build(**common, builder=builder('never'))
    assert calls == ['v2', 'v3'] and again['cache_status'] == 'hit'


def test_a_parser_version_difference_blocks_checkpoint_reuse():
    from rladpath.experiment_v2 import retry_checkpoint as ck
    assert [m['field'] for m in ck.mismatches({'parser_version': 'sharphound-loader-v2'}, {'parser_version': graph_cache.PARSER_VERSION})] == ['parser_version']


def test_task_scope_recognises_an_invalid_flag_recorded_by_the_graph_builder():
    from rladpath.actions.action_model import build_action_candidates
    from rladpath.experiment_v2 import task_scope
    group = {'ObjectIdentifier': f'{DOMAIN}-1600', 'Properties': {'name': 'G', 'highvalue': 'true'}, 'Aces': [], 'Members': []}
    graph = build_multigraph(dataset(users=[user('U-S', highvalue='false'), user('U-T', highvalue=True)], groups=[group]),
                             action_model_version='a3-capabilities-v2')
    entry = task_scope.entry_assessment(graph, build_action_candidates(graph), 'U-S')
    assert entry['assurance'] == 'unknown' and 'highvalue_not_boolean' in entry['warnings']
    assert task_scope.entry_assessment(graph, build_action_candidates(graph), 'U-T')['assurance'] == 'rejected_known_privileged'
    target = task_scope.target_candidate(graph, f'{DOMAIN}-1600')
    assert target['eligible'] is False and target['provenance']['source_value_ambiguous'] is True