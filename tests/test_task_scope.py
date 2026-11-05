"""GD5: target scope with provenance, entry assurance, and validation of explicit tasks.

Nothing here infers privilege from a display name, and nothing validates a path, a choke point or an adaptive
opportunity: `user_selected_validated` only means the task inputs and their provenance are acceptable.
"""
import json
from pathlib import Path

import networkx as nx
import pytest
import yaml

from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.experiment_v2 import task_scope as scope
from rladpath.experiment_v2.fixtures_v22 import build_graph

DOMAIN = 'S-1-5-21-61-62-63'
DA = f'{DOMAIN}-512'
OPS = f'{DOMAIN}-1500'
ENTRY = f'{DOMAIN}-1200'
HOP = f'{DOMAIN}-1300'
WIN = f'{DOMAIN}-1400'
SERVER = '5C2B-ENTRY-SERVER'          # a non-SID object identifier, like BloodHound's GUID-style ids


def lab_graph(**attrs):
    """No HighValue anywhere: a low user, a hop, a computer, a Domain Admins group (by SID) and the domain object."""
    nodes = {ENTRY: 'User', HOP: 'User', WIN: 'Computer', DA: 'Group', OPS: 'Group', DOMAIN: 'Domain'}
    edges = [(ENTRY, HOP, 'ACLCapability', 'GenericAll'), (HOP, WIN, 'ACLCapability', 'GenericAll'),
             (HOP, DA, 'ACLCapability', 'GenericAll'), (ENTRY, OPS, 'ACLCapability', 'WriteOwner')]
    graph, actions = build_graph(nodes, edges)
    graph.nodes[ENTRY]['name'] = 'RL1.ENTRY'
    graph.nodes[WIN]['name'] = 'RLAD-WIN02'
    graph.nodes[DA]['name'] = 'DOMAIN ADMINS@LAB'
    graph.nodes[OPS]['name'] = 'ADMIN-OPERATORS@LAB'      # contains "admin", carries no SID mapping
    for node, values in attrs.items():
        graph.nodes[node].update(values)
    return graph, actions


# ------------------------------------------------------------------------------------- target scope


def test_source_highvalue_has_provenance_and_outranks_a_sid_mapping():
    graph, _ = lab_graph(**{OPS: {'highvalue': True}, DA: {'highvalue': True}})
    ops = scope.target_candidate(graph, OPS)
    assert ops['eligible'] and ops['target_scope'] == 'source_highvalue'
    assert ops['provenance'] == {'object_identifier': OPS, 'source_category': 'Group', 'source_property': 'highvalue',
                                 'source_value': True, 'evidence': 'source marks the object highvalue=true'}
    both = scope.target_candidate(graph, DA)
    assert both['target_scope'] == 'source_highvalue' and both['also_scopes'] == ['tier0_sid']


def test_a_tier0_sid_without_highvalue_is_tier0_sid_with_the_exact_mapping():
    graph, _ = lab_graph()
    found = scope.target_candidate(graph, DA)
    assert found['eligible'] and found['target_scope'] == 'tier0_sid' and found['security_class'] == 'tier0_group'
    assert found['provenance']['sid'] == DA and found['provenance']['rid'] == 512
    assert found['provenance']['mapping'] == 'Tier-0 SID mapping: Domain Admins'


def test_a_name_that_says_admin_is_not_tier0_without_an_identifier_or_source_evidence():
    graph, _ = lab_graph()
    graph.add_node('OPS-GUID', name='Domain Admins', type='Group', enabled=True)
    for node in (OPS, 'OPS-GUID'):
        found = scope.target_candidate(graph, node)
        assert found['eligible'] is False and found['target_scope'] is None
        assert found['security_class'] is None and 'tier0' not in json.dumps(found['provenance']).lower()


def test_the_domain_object_is_a_domain_object_by_type_and_id():
    graph, _ = lab_graph()
    found = scope.target_candidate(graph, DOMAIN)
    assert found['eligible'] and found['target_scope'] == 'domain_object' and found['provenance']['sid'] == DOMAIN


def test_an_excluded_principal_stays_ineligible_even_when_the_source_says_highvalue():
    graph, _ = lab_graph()
    graph.add_node(f'{DOMAIN}-513', name='Domain Users', type='Group', highvalue=True)
    found = scope.target_candidate(graph, f'{DOMAIN}-513')
    assert found['eligible'] is False and found['target_scope'] is None and 'excluded' in found['reason']


def test_any_ordinary_node_is_selectable_by_a_user_but_has_no_identity_scope():
    graph, _ = lab_graph()
    found = scope.target_candidate(graph, WIN)
    assert found['eligible'] is False and found['target_scope'] is None
    assert found['selectable'] is True and found['scope_if_user_selected'] == 'user_selected_validated'


def test_virtual_attacker_nodes_are_never_selectable():
    graph, _ = lab_graph()
    graph.add_node('EXTERNAL_ATTACKER_SID', name='EXTERNAL_ATTACKER', type='Virtual')
    assert scope.target_candidate(graph, 'EXTERNAL_ATTACKER_SID')['selectable'] is False


def test_the_scope_order_is_the_contract():
    assert scope.SCOPE_ORDER == ('user_selected_validated', 'registered_scenario', 'source_highvalue', 'tier0_sid',
                                 'high_privilege_sid', 'domain_object')


def test_a_zip_without_any_highvalue_still_lists_valid_targets():
    graph, _ = lab_graph()
    page = scope.list_targets(graph)
    scopes = {item['id']: item['target_scope'] for item in page['items'] if item['target_scope']}
    assert scopes == {DA: 'tier0_sid', DOMAIN: 'domain_object'}
    assert page['summary']['source_highvalue_count'] == 0 and page['summary']['eligible_count'] == 2
    assert {item['id'] for item in scope.list_targets(graph, selectable=True)['items']} >= {WIN, HOP}


# ------------------------------------------------------------------------------------- entry assurance


def test_a_plain_user_is_no_known_privileged_signal_never_explicit_low_privilege():
    graph, actions = lab_graph()
    found = scope.entry_assessment(graph, actions, ENTRY)
    assert found['assurance'] == 'no_known_privileged_signal' and found['eligible'] is True
    assert found['assurance'] != 'explicit_low_privilege'
    assert 'tuyệt đối' in found['note'] or 'not proof' in found['note'].lower()


def test_a_name_that_says_low_privilege_proves_nothing():
    graph, actions = lab_graph(**{ENTRY: {'name': 'low_privilege_standard_user'}})
    assert scope.entry_assessment(graph, actions, ENTRY)['assurance'] == 'no_known_privileged_signal'


def test_explicit_low_privilege_needs_explicit_source_evidence():
    graph, actions = lab_graph()
    found = scope.entry_assessment(graph, actions, ENTRY, explicit_evidence={'source': 'scenario', 'statement': 'x'})
    assert found['assurance'] == 'explicit_low_privilege' and found['evidence']['source'] == 'scenario'


def test_a_known_privileged_entry_is_rejected_by_highvalue_or_group_membership():
    graph, actions = lab_graph(**{ENTRY: {'highvalue': True}})
    assert scope.entry_assessment(graph, actions, ENTRY)['assurance'] == 'rejected_known_privileged'
    graph, actions = lab_graph()
    graph.add_edge(HOP, DA, relation='MemberOf')
    found = scope.entry_assessment(graph, actions, HOP)
    assert found['assurance'] == 'rejected_known_privileged' and found['eligible'] is False


def test_an_entry_with_no_outgoing_action_is_ineligible_not_privileged():
    graph, actions = lab_graph()
    found = scope.entry_assessment(graph, actions, WIN)
    assert found['eligible'] is False and 'no_outgoing_action' in found['rejections']
    assert found['assurance'] != 'rejected_known_privileged'


def test_unsupported_entry_types_and_missing_ids_are_reported_not_guessed():
    graph, actions = lab_graph()
    assert 'unsupported_entry_type' in scope.entry_assessment(graph, actions, DA)['rejections']
    missing = scope.entry_assessment(graph, actions, 'RL1.ENTRY')           # a display name is not an identifier
    assert missing['assurance'] == 'unknown' and missing['rejections'] == ['not_found']


def test_the_admincount_signal_is_a_warning_and_never_a_rejection_or_a_proof():
    graph, actions = lab_graph(**{ENTRY: {'admincount': True}})
    found = scope.entry_assessment(graph, actions, ENTRY)
    assert found['assurance'] == 'unknown' and found['eligible'] is True and 'admincount_true' in found['warnings']


def test_entries_are_listed_deterministically_with_paging_and_search():
    graph, actions = lab_graph()
    first = scope.list_entries(graph, actions, limit=1)
    again = scope.list_entries(graph, actions, limit=1)
    assert first == again and first['total'] >= 2 and len(first['items']) == 1
    page2 = scope.list_entries(graph, actions, limit=1, offset=1)
    assert page2['items'][0]['id'] != first['items'][0]['id']
    assert [i['id'] for i in scope.list_entries(graph, actions, q='rl1.entry')['items']] == [ENTRY]


# ------------------------------------------------------------------------------------- task validation


def task(**kw):
    return {'entry': ENTRY, 'target': DA, 'goal_mode': 'OBJECT_CONTROL', 'horizon': 8, **kw}


def test_a_structurally_reachable_pair_is_valid_and_claims_nothing_beyond_its_inputs():
    graph, actions = lab_graph()
    found = scope.validate_task(graph, actions, 'D', task(), mode='user_selected_validated')
    assert found['valid'] is True and found['prescreen']['status'] == 'prescreen_path_found'
    assert found['claims'] == {'inputs_valid': True, 'path_proven': None, 'choke_point_verified': None, 'adaptive_opportunity': None,
                               'path_status': 'prescreen_signal', 'choke_point_status': 'not_evaluated',
                               'adaptive_status': 'not_evaluated'}
    assert found['prescreen']['minimality_proven'] is False and 'routes' not in found
    assert found['target']['target_scope'] == 'user_selected_validated'
    assert found['target']['provenance']['underlying_scope'] == 'tier0_sid'
    assert found['entry']['assurance'] == 'no_known_privileged_signal'


def test_the_lab_pair_with_a_computer_target_is_accepted_without_a_highvalue_flag():
    graph, actions = lab_graph()
    found = scope.validate_task(graph, actions, 'D', task(target=WIN), mode='user_selected_validated')
    assert found['valid'] and found['target']['provenance']['underlying_scope'] is None
    assert found['target']['provenance']['underlying_evidence'] == 'not Tier-0 and not marked high value by the source'


@pytest.mark.parametrize('kw,code', [
    ({'entry': 'MISSING'}, 'entry_not_found'),
    ({'target': 'MISSING'}, 'target_not_found'),
    ({'entry': 'RL1.ENTRY'}, 'entry_not_found'),              # names are not identifiers
    ({'target': ENTRY}, 'entry_equals_target'),
    ({'goal_mode': 'NOPE'}, 'goal_mode_unsupported'),
    ({'goal_mode': 'TICKET_OBTAINED'}, 'pipeline_goal_mode_unsupported'),
    ({'goal_mode': 'REPLICATION_REACHED'}, 'goal_mode_target_mismatch'),
    ({'horizon': 0}, 'horizon_out_of_range'),
    ({'horizon': 13}, 'horizon_out_of_range'),
    ({'horizon': True}, 'horizon_out_of_range'),
    ({'horizon': '8'}, 'horizon_out_of_range'),
])
def test_invalid_task_inputs_are_rejected_with_a_specific_code(kw, code):
    graph, actions = lab_graph()
    found = scope.validate_task(graph, actions, 'D', task(**kw), mode='user_selected_validated')
    assert found['valid'] is False and code in found['rejections']
    assert 'prescreen' not in found or found['prescreen']['status'] == 'not_run'


def test_a_known_privileged_entry_is_refused_with_its_reason():
    graph, actions = lab_graph(**{ENTRY: {'highvalue': True}})
    found = scope.validate_task(graph, actions, 'D', task(), mode='user_selected_validated')
    assert found['valid'] is False and 'entry_known_privileged' in found['rejections']
    assert found['entry']['assurance'] == 'rejected_known_privileged'


def test_an_entry_without_a_starting_action_is_refused():
    graph, actions = lab_graph()
    found = scope.validate_task(graph, actions, 'D', task(entry=WIN, target=DA), mode='user_selected_validated')
    assert found['valid'] is False and 'entry_no_outgoing_action' in found['rejections']


def test_a_replication_goal_on_the_domain_object_is_accepted_by_the_current_validator():
    graph, actions = lab_graph()
    found = scope.validate_task(graph, actions, 'D', task(target=DOMAIN, goal_mode='REPLICATION_REACHED', horizon=10),
                                mode='user_selected_validated')
    assert 'goal_mode_target_mismatch' not in found['rejections']


def test_a_complete_unreachable_prescreen_is_the_only_reachability_refusal():
    graph, actions = lab_graph()
    graph.add_node('ISLAND', name='ISLAND', type='Group', enabled=True)
    found = scope.validate_task(graph, actions, 'D', task(target='ISLAND'), mode='user_selected_validated')
    assert found['valid'] is False and 'target_unreachable_complete' in found['rejections']
    assert found['prescreen']['status'] == 'prescreen_unreachable'


@pytest.mark.parametrize('status', ['inconclusive_timeout', 'inconclusive_max_states'])
def test_a_prescreen_that_ran_out_of_budget_is_inconclusive_and_the_task_stays_valid(monkeypatch, status):
    graph, actions = lab_graph()
    monkeypatch.setattr(gt, 'enumerate_minimal_paths', lambda *a, **k: {'status': status, 'paths': [], 'counters': {}})
    found = scope.validate_task(graph, actions, 'D', task(), mode='user_selected_validated')
    assert found['valid'] is True and found['prescreen']['status'] == 'prescreen_inconclusive'
    assert found['prescreen']['enumeration_status'] == status and found['warnings']


def test_the_prescreen_is_small_and_never_changes_the_module_defaults():
    before = dict(gt.DEFAULT_LIMITS)
    graph, actions = lab_graph()
    found = scope.validate_task(graph, actions, 'D', task(), mode='user_selected_validated')
    assert found['prescreen']['limits'] == scope.PRESCREEN_LIMITS and scope.PRESCREEN_LIMITS['max_seconds'] <= 5
    assert gt.DEFAULT_LIMITS == before


def test_an_unsupported_action_model_is_refused():
    graph, actions = lab_graph()
    graph.graph['action_model_version'] = 'a3-domain-auth-v1'
    found = scope.validate_task(graph, actions, 'D', task(), mode='user_selected_validated')
    assert found['valid'] is False and 'action_model_unsupported' in found['rejections']


# ------------------------------------------------------------------------------------- registered scenarios


def write_scenario(directory, name, dataset_id, **kw):
    body = {'name': name, 'dataset_id': dataset_id, 'entry_node': ENTRY, 'target_node': DA, 'status': 'functional_test_only',
            'expected_reachable': True, 'goal_mode': 'OBJECT_CONTROL',
            'expected_actions': [{'type': 'CONTROL_OBJECT', 'source': HOP, 'target': DA, 'capability': 'GenericAll'}], **kw}
    (directory / f'{name}.yaml').write_text(yaml.safe_dump(body), encoding='utf-8')


def test_only_registered_scenarios_of_this_dataset_are_listed_with_a_version(tmp_path):
    graph, actions = lab_graph()
    write_scenario(tmp_path, 'mine', 'D')
    write_scenario(tmp_path, 'theirs', 'OTHER')
    found = scope.registered_scenarios('D', graph, actions, tmp_path)
    assert [s['id'] for s in found['items']] == ['mine']
    item = found['items'][0]
    assert item['entry'] == ENTRY and item['target'] == DA and item['goal_mode'] == 'OBJECT_CONTROL'
    assert len(item['version']) == 16 and item['version'] == scope.registered_scenarios('D', graph, actions, tmp_path)['items'][0]['version']


def test_a_scenario_that_does_not_validate_is_reported_and_not_offered(tmp_path):
    graph, actions = lab_graph()
    write_scenario(tmp_path, 'broken', 'D', target_node='NOT_A_NODE')
    found = scope.registered_scenarios('D', graph, actions, tmp_path)
    assert found['items'] == [] and found['rejected'][0]['id'] == 'broken'


def test_no_scenario_files_means_no_registered_scenarios_never_a_discovered_one(tmp_path):
    graph, actions = lab_graph()
    assert scope.registered_scenarios('D', graph, actions, tmp_path)['items'] == []


def test_a_scenario_of_another_dataset_is_refused_by_id(tmp_path):
    graph, actions = lab_graph()
    write_scenario(tmp_path, 'theirs', 'OTHER')
    found = scope.resolve_scenario('D', graph, actions, tmp_path, 'theirs')
    assert found['valid'] is False and found['rejections'] == ['scenario_not_found']


def test_a_scenario_with_a_privileged_entry_is_refused_unless_it_declares_the_policy(tmp_path):
    graph, actions = lab_graph(**{ENTRY: {'highvalue': True}})
    write_scenario(tmp_path, 'priv', 'D')
    refused = scope.resolve_scenario('D', graph, actions, tmp_path, 'priv')
    assert refused['valid'] is False and 'entry_known_privileged' in refused['rejections']
    write_scenario(tmp_path, 'priv', 'D', allow_privileged_entry=True)
    allowed = scope.resolve_scenario('D', graph, actions, tmp_path, 'priv')
    assert allowed['valid'] is True and 'entry_privileged_by_scenario_policy' in allowed['warnings']


def test_a_registered_scenario_validates_with_its_scope_and_identity(tmp_path):
    graph, actions = lab_graph()
    write_scenario(tmp_path, 'mine', 'D')
    found = scope.resolve_scenario('D', graph, actions, tmp_path, 'mine')
    assert found['valid'] and found['target']['target_scope'] == 'registered_scenario'
    assert found['scenario']['id'] == 'mine' and len(found['scenario']['version']) == 16
    assert found['task'] == {'entry': ENTRY, 'target': DA, 'goal_mode': 'OBJECT_CONTROL', 'horizon': 8}


# ------------------------------------------------------------------------------------- source hygiene


def test_the_module_never_looks_for_privilege_words_in_names():
    source = Path(scope.__file__).read_text(encoding='utf-8').lower()
    for forbidden in ('localgroups', '.lower() in', "'admin'", '"admin"', 'domain admins', 'startswith(', 'endswith(',
                      'fnmatch', 're.search(', 'in name'):
        assert forbidden not in source, forbidden

# ------------------------------------------------------------------------------------- GD5.1: tri-state claims


def test_a_prescreen_path_leaves_choke_and_adaptive_unknown_not_false():
    graph, actions = lab_graph()
    found = scope.validate_task(graph, actions, 'D', task(), mode='user_selected_validated')
    claims = found['claims']
    assert found['prescreen']['status'] == 'prescreen_path_found'
    assert claims['inputs_valid'] is True and claims['path_status'] == 'prescreen_signal'
    assert claims['path_proven'] is None and claims['choke_point_verified'] is None and claims['adaptive_opportunity'] is None
    assert claims['choke_point_status'] == 'not_evaluated' and claims['adaptive_status'] == 'not_evaluated'
    assert found['prescreen']['minimality_proven'] is False and 'routes' not in found


def test_a_prescreen_that_ran_out_of_budget_keeps_all_three_outcomes_unknown(monkeypatch):
    graph, actions = lab_graph()
    monkeypatch.setattr(gt, 'enumerate_minimal_paths', lambda *a, **k: {'status': 'inconclusive_timeout', 'paths': []})
    claims = scope.validate_task(graph, actions, 'D', task(), mode='user_selected_validated')['claims']
    assert (claims['path_proven'], claims['choke_point_verified'], claims['adaptive_opportunity']) == (None, None, None)
    assert claims['path_status'] == 'not_evaluated'


def test_a_refused_task_and_a_missing_scenario_also_report_unknown_not_false(tmp_path):
    graph, actions = lab_graph()
    refused = scope.validate_task(graph, actions, 'D', task(target='NOPE'), mode='user_selected_validated')['claims']
    missing = scope.resolve_scenario('D', graph, actions, tmp_path, 'x')['claims']
    for claims in (refused, missing):
        assert claims['inputs_valid'] is False
        assert (claims['path_proven'], claims['choke_point_verified'], claims['adaptive_opportunity']) == (None, None, None)


def test_no_claim_field_other_than_inputs_valid_is_ever_a_boolean():
    graph, actions = lab_graph()
    for kw in ({}, {'target': WIN}, {'target': 'NOPE'}, {'horizon': 99}):
        claims = scope.validate_task(graph, actions, 'D', task(**kw), mode='user_selected_validated')['claims']
        assert type(claims['inputs_valid']) is bool
        assert all(claims[key] is None for key in ('path_proven', 'choke_point_verified', 'adaptive_opportunity'))


def test_claims_survive_a_json_round_trip_with_null_intact():
    graph, actions = lab_graph()
    found = scope.validate_task(graph, actions, 'D', task(), mode='user_selected_validated')
    again = json.loads(json.dumps(found))
    assert again['claims'] == found['claims'] and again['claims']['path_proven'] is None
    receipt = scope.explicit_task_receipt(found, graph, mode='user_selected_validated', dataset_id='D')
    assert json.loads(json.dumps(receipt))['validation']['claims']['adaptive_opportunity'] is None


# ------------------------------------------------------------------------------------- GD5.1: scopes


def test_tier0_and_high_privilege_are_different_scopes_by_the_unchanged_sid_table():
    graph, _ = lab_graph()
    graph.add_node('LAB-S-1-5-32-551', name='BACKUP', type='Group')
    graph.add_node('LAB-S-1-5-32-544', name='ADMINISTRATORS', type='Group')
    backup = scope.target_candidate(graph, 'LAB-S-1-5-32-551')
    assert backup['target_scope'] == 'high_privilege_sid' and backup['security_class'] == 'high_privilege_group'
    assert backup['provenance']['tier0'] is False and backup['provenance']['rid'] == 551
    admins = scope.target_candidate(graph, 'LAB-S-1-5-32-544')
    assert admins['target_scope'] == 'tier0_sid' and admins['provenance']['tier0'] is True
    assert scope.target_candidate(graph, DA)['target_scope'] == 'tier0_sid'


def test_scope_order_puts_high_privilege_after_tier0_and_before_domain():
    order = scope.SCOPE_ORDER
    assert order.index('tier0_sid') < order.index('high_privilege_sid') < order.index('domain_object')
    graph, _ = lab_graph()
    graph.add_node('LAB-S-1-5-32-551', name='BACKUP', type='Group')
    ids = [i['id'] for i in scope.list_targets(graph)['items']]
    assert ids.index(DA) < ids.index('LAB-S-1-5-32-551') < ids.index(DOMAIN)


def test_a_high_privilege_node_marked_highvalue_keeps_source_highvalue_first():
    graph, _ = lab_graph()
    graph.add_node('LAB-S-1-5-32-551', name='BACKUP', type='Group', highvalue=True)
    found = scope.target_candidate(graph, 'LAB-S-1-5-32-551')
    assert found['target_scope'] == 'source_highvalue' and found['also_scopes'] == ['high_privilege_sid']


def test_the_scope_filter_accepts_the_new_scope():
    graph, _ = lab_graph()
    graph.add_node('LAB-S-1-5-32-551', name='BACKUP', type='Group')
    items = scope.list_targets(graph, scope='high_privilege_sid')['items']
    assert [i['id'] for i in items] == ['LAB-S-1-5-32-551']


# ------------------------------------------------------------------------------------- GD5.1: goal modes


def test_the_goal_modes_of_task_scope_are_exactly_the_unified_pipeline_modes():
    from rladpath.experiment_v2 import unified_v22
    assert set(scope.USER_GOAL_MODES) == set(unified_v22.GOAL_MODES)


def test_membership_reached_is_accepted_by_validation():
    graph, actions = lab_graph()
    found = scope.validate_task(graph, actions, 'D', task(target=DA, goal_mode='MEMBERSHIP_REACHED'), mode='user_selected_validated')
    assert 'goal_mode_unsupported' not in found['rejections'] and 'pipeline_goal_mode_unsupported' not in found['rejections']


def test_ticket_obtained_is_refused_with_the_explicit_pipeline_reason_and_unknown_modes_differently():
    graph, actions = lab_graph()
    ticket = scope.validate_task(graph, actions, 'D', task(goal_mode='TICKET_OBTAINED'), mode='user_selected_validated')
    assert ticket['rejections'] == ['pipeline_goal_mode_unsupported']
    nope = scope.validate_task(graph, actions, 'D', task(goal_mode='NOPE'), mode='user_selected_validated')
    assert nope['rejections'] == ['goal_mode_unsupported']


def test_a_registered_scenario_with_membership_reached_is_not_refused_for_its_goal(tmp_path):
    graph, actions = lab_graph()
    write_scenario(tmp_path, 'm', 'D', goal_mode='MEMBERSHIP_REACHED')
    found = scope.resolve_scenario('D', graph, actions, tmp_path, 'm')
    assert found['rejections'] != ['scenario_not_found']
    assert 'goal_mode_unsupported' not in found['rejections'] and 'pipeline_goal_mode_unsupported' not in found['rejections']


def test_a_registered_scenario_with_ticket_obtained_is_refused_by_name(tmp_path):
    graph, actions = lab_graph()
    write_scenario(tmp_path, 't', 'D', goal_mode='TICKET_OBTAINED')
    listed = scope.registered_scenarios('D', graph, actions, tmp_path)['items']
    assert listed and listed[0]['goal_mode_supported'] is False
    found = scope.resolve_scenario('D', graph, actions, tmp_path, 't')
    assert found['valid'] is False and 'pipeline_goal_mode_unsupported' in found['rejections']


def test_a_scenario_needing_a_goal_spec_the_analyzer_cannot_take_is_refused_not_approximated(tmp_path):
    graph, actions = lab_graph()
    write_scenario(tmp_path, 'g', 'D', goal_mode='MEMBERSHIP_REACHED', goal_spec={'member_sid': HOP, 'group_sid': DA})
    found = scope.resolve_scenario('D', graph, actions, tmp_path, 'g')
    assert found['valid'] is False and 'pipeline_goal_spec_unsupported' in found['rejections']


# ------------------------------------------------------------------------------------- GD5.1: HighValue must be a real boolean


@pytest.mark.parametrize('raw', ['true', 'false', 'True', 'False', 'yes', 1, 0, [], {}])
def test_a_non_boolean_highvalue_is_never_source_evidence(raw):
    graph, _ = lab_graph(**{OPS: {'highvalue': raw}})
    found = scope.target_candidate(graph, OPS)
    assert found['eligible'] is False and found['target_scope'] is None
    assert found['provenance']['source_value'] is False and found['provenance']['source_value_ambiguous'] is True


def test_true_is_evidence_and_false_or_missing_is_not():
    graph, _ = lab_graph(**{OPS: {'highvalue': True}, HOP: {'highvalue': False}})
    assert scope.target_candidate(graph, OPS)['target_scope'] == 'source_highvalue'
    assert scope.target_candidate(graph, HOP)['provenance']['source_value_ambiguous'] is False
    assert scope.target_candidate(graph, WIN)['target_scope'] is None


@pytest.mark.parametrize('raw', ['true', 'false', 1])
def test_a_non_boolean_highvalue_on_an_entry_is_unknown_never_privileged_nor_low(raw):
    graph, actions = lab_graph(**{ENTRY: {'highvalue': raw}})
    found = scope.entry_assessment(graph, actions, ENTRY)
    assert found['assurance'] == 'unknown' and found['eligible'] is True and 'highvalue_not_boolean' in found['warnings']
