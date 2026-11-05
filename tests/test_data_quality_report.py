"""GD6: the data-quality report. Deterministic, schema-valid, atomic; it classifies a source and never decides an outcome.

No HighValue is a warning, not a rejection. Nothing here runs an exact search, deep analysis or RL, and no warning says a
path, a choke point or an adaptive opportunity does or does not exist.
"""
import json
import os
from pathlib import Path

import jsonschema
import pytest

from rladpath.actions.action_model import build_action_candidates
from rladpath.data import data_quality_report as dq
from rladpath.data import source_booleans as sb
from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.experiment_v2 import task_scope
from rladpath.graph.capability_graph import build_multigraph

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = 'S-1-5-21-61-62-63'
DA = f'{DOMAIN}-512'
SCHEMA = json.loads((ROOT / 'schemas/data_quality_report.schema.json').read_text(encoding='utf-8')) \
    if (ROOT / 'schemas/data_quality_report.schema.json').is_file() else None


def obj(sid, **props):
    return {'ObjectIdentifier': sid, 'Properties': {'name': sid, 'enabled': True, **props}, 'Aces': []}


def loaded(**extra):
    base = {'users': [obj(f'{DOMAIN}-1200', highvalue=False), obj(f'{DOMAIN}-1201', highvalue=False)],
            'groups': [{**obj(DA, highvalue=False), 'Members': [{'ObjectIdentifier': f'{DOMAIN}-1200'}]}],
            'computers': [obj(f'{DOMAIN}-1400', highvalue=False)],
            'domains': [obj(DOMAIN, highvalue=False)], 'gpos': [], 'ous': [], 'containers': []}
    base.update(extra)
    return base


MEMBERS = {'users': 'x_users.json', 'groups': 'x_groups.json', 'computers': 'x_computers.json', 'domains': 'x_domains.json',
           'gpos': 'x_gpos.json', 'ous': 'x_ous.json', 'containers': 'x_containers.json'}


def report(data=None, *, optional=('sites', 'siteservers'), scenarios=1, extra_edges=(), **kw):
    data = data or loaded()
    graph = build_multigraph(data, action_model_version='a3-capabilities-v2')
    for source, target, relation, rights in extra_edges:
        graph.add_edge(source, target, relation=relation, rights=rights)
    actions = build_action_candidates(graph)
    return dq.build_report(data, graph, actions, dataset_id='D', members=MEMBERS, optional_present=list(optional),
                           source_zip_sha256='ab' * 32, source_zip_name='x.zip', collector_version='2.17.1.0',
                           schema_versions={'x_users.json': 6}, parser_version='sharphound-loader-v3',
                           graph_schema_version='capability-multidigraph-v1', action_model_version='a3-capabilities-v2',
                           registered_scenarios=scenarios, scenarios_fingerprint='sc', **kw)


def codes(body):
    return {w['code']: w for w in body['warnings']}


# ------------------------------------------------------------------------------------- status and HighValue


def test_no_highvalue_is_a_warning_not_a_rejection():
    body = report()
    assert body['status'] == 'ready_with_warnings'
    assert body['booleans']['highvalue']['true'] == 0 and 'no_source_highvalue' in codes(body)
    assert body['readiness']['targets']['by_scope']['source_highvalue'] == 0
    assert body['readiness']['targets']['eligible'] > 0                       # tier0 by SID + the domain object


def test_a_source_with_highvalue_true_has_no_such_warning_and_keeps_the_scope():
    data = loaded(users=[obj(f'{DOMAIN}-1200', highvalue=True), obj(f'{DOMAIN}-1201', highvalue=False)])
    body = report(data)
    assert 'no_source_highvalue' not in codes(body)
    assert body['booleans']['highvalue']['true'] == 1 and body['readiness']['targets']['by_scope']['source_highvalue'] == 1
    graph = build_multigraph(data, action_model_version='a3-capabilities-v2')
    assert task_scope.target_candidate(graph, f'{DOMAIN}-1200')['target_scope'] == 'source_highvalue'


def test_missing_highvalue_is_counted_apart_from_false():
    data = loaded(users=[obj(f'{DOMAIN}-1200'), obj(f'{DOMAIN}-1201', highvalue=False)])
    body = report(data)
    assert body['booleans']['highvalue']['missing'] >= 1 and body['booleans']['highvalue']['false'] >= 1
    assert body['booleans']['highvalue']['by_category']['users'] == {'true': 0, 'false': 1, 'missing': 1, 'invalid': 0, 'invalid_types': {}}
    assert 'highvalue_missing' in codes(body)


def test_invalid_highvalue_is_a_warning_and_never_promotes_a_target():
    data = loaded(groups=[{**obj(f'{DOMAIN}-1700', highvalue='true'), 'Members': []}, {**obj(DA, highvalue=False), 'Members': []}])
    body = report(data)
    hv = body['booleans']['highvalue']
    assert hv['invalid'] == 1 and hv['invalid_types'] == {'str': 1} and body['status'] == 'ready_with_warnings'
    warning = codes(body)['highvalue_invalid_type']
    assert warning['count'] == 1 and warning['categories'] == ['groups'] and warning['severity'] == 'warning'
    assert body['readiness']['targets']['by_scope']['source_highvalue'] == 0
    assert 'true' not in json.dumps(hv['invalid_types'])


def test_admincount_missing_and_invalid_are_not_false():
    data = loaded(users=[obj(f'{DOMAIN}-1200', admincount=False), obj(f'{DOMAIN}-1201'), obj(f'{DOMAIN}-1202', admincount='yes')])
    body = report(data)
    admin = body['booleans']['admincount']
    assert (admin['false'], admin['missing'], admin['invalid']) == (1, admin['missing'], 1) and admin['missing'] >= 1
    assert 'admincount_invalid_type' in codes(body)


# ------------------------------------------------------------------------------------- identity


def test_local_groups_with_only_a_name_are_counted_warned_and_make_no_admin_to():
    comp = {**obj(f'{DOMAIN}-1400'), 'LocalGroups': [{'Name': 'ADMINISTRATORS@LAB', 'Results': [{'ObjectIdentifier': f'{DOMAIN}-1200'}]},
                                                      {'ObjectIdentifier': f'{DOMAIN}-1400-544', 'Name': 'x', 'Results': []}]}
    body = report(loaded(computers=[comp]))
    local = body['identity']['local_groups']
    assert local['groups_total'] == 2 and local['name_only'] == 1 and local['with_identifier'] == 1
    assert local['recognised_admin_groups'] == 1 and local['admin_to_edges'] == 0
    warning = codes(body)['local_group_identity_missing']
    assert warning['count'] == 1 and warning['categories'] == ['computers']


def test_missing_and_dangling_identity_is_counted():
    data = loaded(groups=[{**obj(DA, highvalue=False), 'Members': [{'ObjectIdentifier': 'GHOST'}]}],
                  users=[obj(f'{DOMAIN}-1200', highvalue=False), {'Properties': {'name': 'no-id'}}])
    body = report(data)
    assert body['identity']['objects_missing_identifier'] == 1 and body['identity']['dangling_references']['group_members'] == 1
    assert {'object_identifier_missing', 'dangling_references'} <= set(codes(body))


# ------------------------------------------------------------------------------------- collections


def test_collections_present_missing_empty_and_members_by_category():
    body = report(optional=('sites',))
    cols = body['collections']
    assert cols['missing_optional'] == ['siteservers'] and cols['missing_required'] == []
    assert cols['object_counts']['users'] == 2 and 'gpos' in cols['empty']
    assert body['provenance']['member_filenames']['users'] == 'x_users.json'
    assert 'optional_collection_missing' in codes(body)
    assert codes(body)['optional_collection_missing']['categories'] == ['siteservers']


def test_a_missing_registered_scenario_is_no_longer_a_warning_and_no_text_recommends_scenarios():
    assert 'no_registered_scenario' not in codes(report(scenarios=0)) and 'no_registered_scenario' not in codes(report(scenarios=2))
    from rladpath.data import data_quality_report as dq
    body = report(scenarios=0)
    assert 'scenario' not in json.dumps(body['warnings'], ensure_ascii=False).lower()
    assert 'scenario' not in ' '.join(dq.KNOWN_LIMITATIONS).lower()


def test_limited_entries_and_targets_are_reported_with_their_counts():
    data = loaded(users=[obj(f'{DOMAIN}-1200', highvalue=False)])
    body = report(data)
    assert body['readiness']['entries']['eligible'] <= 1 and 'limited_entry_candidates' in codes(body)
    assert codes(body)['limited_entry_candidates']['count'] == body['readiness']['entries']['eligible']
    bare = report({'users': [obj(f'{DOMAIN}-1200')], 'groups': [], 'computers': [], 'domains': [], 'gpos': [], 'ous': [], 'containers': []})
    assert 'limited_target_scope' in codes(bare) and codes(bare)['limited_target_scope']['severity'] == 'warning'


# ------------------------------------------------------------------------------------- readiness


def test_graph_and_action_readiness_without_any_exact_search(monkeypatch):
    monkeypatch.setattr(gt, 'enumerate_minimal_paths', lambda *a, **k: pytest.fail('diagnostics must not enumerate'))
    data = loaded()
    body = report(data, extra_edges=[(f'{DOMAIN}-1200', DA, 'ACLCapability', 'GenericAll')])
    ready = body['readiness']
    assert ready['nodes'] >= 5 and ready['edges'] >= 1 and ready['actions']['count'] >= 1
    assert sum(ready['actions']['by_type'].values()) == ready['actions']['count']
    assert set(ready['entries']['by_assurance']) == set(task_scope.ENTRY_ASSURANCES)
    assert ready['entries']['with_outgoing_action'] >= 1 and ready['targets']['selectable_without_identity_scope'] >= 1
    assert set(ready['targets']['by_scope']) == {'source_highvalue', 'tier0_sid', 'high_privilege_sid', 'domain_object'}
    assert ready['registered_scenarios'] == 1


# ------------------------------------------------------------------------------------- shape, honesty, determinism


def test_every_warning_has_the_required_fields_and_a_stable_code():
    body = report(scenarios=0, optional=())
    assert body['warnings']
    for warning in body['warnings']:
        assert set(warning) == {'code', 'severity', 'count', 'categories', 'impact', 'recommended_action'}
        assert warning['severity'] in ('info', 'warning') and isinstance(warning['count'], int)
        assert warning['impact'] and warning['recommended_action']
        assert warning['code'] == warning['code'].lower() and ' ' not in warning['code']


def test_the_report_never_turns_a_data_warning_into_an_analysis_conclusion():
    body = report(scenarios=0, optional=())
    text = json.dumps(body, ensure_ascii=False).lower()
    for phrase in ('không có đường', 'không thích ứng', '0 choke', 'không có cơ hội', 'no path', 'unreachable'):
        assert phrase not in text, phrase
    limits = ' '.join(body['known_limitations'])
    assert 'không phải lỗi' in limits and 'hai route độc lập' in limits and 'chưa kết luận' in limits and 'không biến thành false' in limits


def test_the_provenance_is_category_level_and_names_the_policies():
    prov = report()['provenance']
    assert prov['provenance_level'] == 'category' and prov['parser_version'] == 'sharphound-loader-v3'
    assert prov['canonicalisation_policy'] == sb.POLICY_VERSION and prov['source_zip_sha256'] == 'ab' * 32
    assert prov['graph_schema_version'] == 'capability-multidigraph-v1' and prov['action_model_version'] == 'a3-capabilities-v2'


def test_the_report_holds_no_raw_objects():
    data = loaded(users=[obj(f'{DOMAIN}-1200', description='TOP-SECRET-DESCRIPTION', highvalue='SECRET-TEXT')])
    assert 'SECRET' not in json.dumps(report(data))


def test_the_report_is_deterministic_json_and_valid_against_its_schema():
    first, second = report(), report()
    assert first == second and json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
    assert first['inputs_fingerprint'] == second['inputs_fingerprint']
    assert SCHEMA is not None, 'schemas/data_quality_report.schema.json must exist'
    jsonschema.validate(first, SCHEMA)
    jsonschema.validate(report(scenarios=0, optional=()), SCHEMA)
    jsonschema.validate(dq.blocked_report('D', 'malformed_zip', 'x'), SCHEMA)


def test_a_malformed_source_is_blocked_with_its_reason():
    body = dq.blocked_report('D', 'schema_unsupported', 'ObjectIdentifier must be a nonempty string')
    assert body['status'] == 'blocked_invalid_source' and body['blocked']['code'] == 'schema_unsupported'
    assert body['warnings'] == []


def test_the_fingerprint_changes_with_parser_version_and_scenarios():
    base = report()
    graph = build_multigraph(loaded(), action_model_version='a3-capabilities-v2')
    other = dq.build_report(loaded(), graph, build_action_candidates(graph), dataset_id='D', members=MEMBERS, optional_present=[],
                            source_zip_sha256='ab' * 32, source_zip_name='x.zip', collector_version=None, schema_versions={},
                            parser_version='sharphound-loader-v2', graph_schema_version='capability-multidigraph-v1',
                            action_model_version='a3-capabilities-v2', registered_scenarios=1, scenarios_fingerprint='sc')
    assert other['inputs_fingerprint'] != base['inputs_fingerprint']


# ------------------------------------------------------------------------------------- atomic persistence


def test_the_report_file_is_atomic_and_self_verifying(tmp_path, monkeypatch):
    path = tmp_path / 'D.report.json'
    body = report()
    dq.write_report(path, body)
    assert dq.read_report(path) == (body, None) and not list(tmp_path.glob('*.tmp'))
    before = path.read_bytes()
    monkeypatch.setattr(os, 'replace', lambda *a: (_ for _ in ()).throw(OSError('disk gone')))
    with pytest.raises(OSError):
        dq.write_report(path, {**body, 'status': 'ready'})
    assert path.read_bytes() == before


@pytest.mark.parametrize('damage,problem', [(lambda b: b[:30], 'unreadable'), (lambda b: b'', 'unreadable'),
                                            (lambda b: b.replace(b'ready_with_warnings', b'ready'), 'digest')])
def test_a_damaged_report_is_never_read_as_valid(tmp_path, damage, problem):
    path = tmp_path / 'D.report.json'
    dq.write_report(path, report())
    path.write_bytes(damage(path.read_bytes()))
    assert dq.read_report(path) == (None, problem)
    assert dq.read_report(tmp_path / 'none.json') == (None, 'missing')


def test_the_report_path_is_per_parser_version_so_an_older_report_is_never_overwritten(tmp_path):
    a = dq.report_path(tmp_path, 'D', 'sharphound-loader-v2')
    b = dq.report_path(tmp_path, 'D', 'sharphound-loader-v3')
    assert a != b and a.parent == b.parent == tmp_path


# ------------------------------------------------------------------------------------- the real no-HighValue upload (read-only)

REAL = ROOT / 'configs/datasets/UP_43bce4189c264c59.yaml'


@pytest.mark.skipif(not REAL.is_file(), reason='the registered upload config is absent in this workspace')
def test_the_real_zip_without_highvalue_is_ready_with_warnings_and_keeps_validated_candidates():
    from rladpath.data.loader import load_dataset
    from rladpath.data.dataset_config import load_dataset_config
    try:
        config = load_dataset_config(REAL, ROOT)
        data = load_dataset(config['dataset_dir'], config['manifest'])
    except Exception as error:  # noqa: BLE001 - missing backing data is a skip, never a pass
        pytest.skip(f'dataset backing data unavailable: {type(error).__name__}')
    graph = build_multigraph(data, action_model_version=config['action_model_version'])
    actions = build_action_candidates(graph)
    body = dq.build_report(data, graph, actions, dataset_id='UP_43bce4189c264c59',
                           members={k: Path(v).name for k, v in data.sources.items()}, optional_present=[],
                           source_zip_sha256=None, source_zip_name=None, collector_version=None, schema_versions={},
                           parser_version='sharphound-loader-v3', graph_schema_version='capability-multidigraph-v1',
                           action_model_version=config['action_model_version'], registered_scenarios=0, scenarios_fingerprint='')
    assert body['status'] in ('ready', 'ready_with_warnings') and body['status'] != 'blocked_invalid_source'
    assert body['booleans']['highvalue']['true'] == 0 and 'no_source_highvalue' in codes(body)
    assert body['readiness']['targets']['eligible'] > 0 and body['readiness']['entries']['eligible'] > 0
    by_name = {d.get('name'): n for n, d in graph.nodes(data=True)}
    entry = next((n for k, n in by_name.items() if k and k.startswith('RL1.ENTRY')), None)
    target = next((n for k, n in by_name.items() if k and k.startswith('RLAD-WIN02')), None)
    if entry and target:
        found = task_scope.validate_task(graph, actions, 'UP_43bce4189c264c59',
                                         {'entry': entry, 'target': target, 'goal_mode': 'OBJECT_CONTROL', 'horizon': 8},
                                         mode='user_selected_validated')
        assert found['valid'] is True and found['claims']['adaptive_opportunity'] is None
    jsonschema.validate(body, SCHEMA)
