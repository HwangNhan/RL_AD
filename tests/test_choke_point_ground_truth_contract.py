"""Choke-point ground-truth contract and engine tests (rladpath.evaluation.choke_point_ground_truth)."""
import copy
import json
from pathlib import Path

import networkx as nx
import pytest
import yaml

from rladpath.actions.action_model import build_action_candidates
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.evaluation import choke_point_ground_truth as gt

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = yaml.safe_load((ROOT / 'configs/evaluation/choke_point_ground_truth_contract.yaml').read_text(encoding='utf-8'))


def build(edges, nodes='EABCDXYT', horizon=5, relation='AdminTo'):
    graph = nx.MultiDiGraph(action_model_version='a3-capabilities-v2')
    for node in nodes:
        graph.add_node(node, name=node, type='Computer' if node != 'E' else 'User', enabled=True, domain_sid='D')
    for source, target in edges:
        graph.add_edge(source, target, relation=relation, source='test')
    actions = build_action_candidates(graph)
    return AttackPathEnv(graph, actions, 'E', 'T', horizon, 'OBJECT_CONTROL',
                         action_model_version='a3-capabilities-v2')


def labels(result, scope=gt.INTERNAL):
    return {c['identity']['source'] + c['identity']['target']: c['label']
            for c in result['candidates'] if scope is None or c['scope'] == scope}


SHARED = [('E', 'C'), ('C', 'A'), ('C', 'B'), ('A', 'T'), ('B', 'T')]


# ---- contract shape ---------------------------------------------------------

def test_contract_declares_independent_exact_labels_and_no_mutation():
    assert CONTRACT['contract_version'] == gt.CONTRACT_VERSION
    assert set(CONTRACT['independence']['forbidden_label_sources']) == {'bfs', 'dijkstra', 'q_learning'}
    assert CONTRACT['independence']['graph_mutation'].startswith('never')
    assert CONTRACT['successful_path_set']['must_be_complete'] is True


def test_contract_uses_one_transition_dependency_universe_with_three_subtypes():
    identity = CONTRACT['candidate_identity']
    assert identity['kind'] == 'transition_dependency'
    assert tuple(identity['subtypes']) == gt.SUBTYPES
    assert CONTRACT['levels']['primary_candidate_universe'] == 'transition_dependency'
    assert CONTRACT['levels']['node_candidates'] == 'excluded_from_primary_top_k'
    assert set(CONTRACT['levels']['secondary_tables']) == set(gt.SUBTYPES)
    assert CONTRACT['scopes']['primary'] == 'internal_dependency'
    assert 'terminal_transition_into_target' in CONTRACT['scopes']['internal_dependency_excludes']


def test_contract_minimal_path_is_subsequence_minimal_not_shortest():
    spec = CONTRACT['successful_path_set']
    assert spec['path_kind'] == 'subsequence_minimal_successful_action_path'
    assert spec['not_globally_shortest'] is True
    assert spec['stop_at_first_goal'] is True


def test_contract_thresholds_scorer_and_acceptance_criteria():
    high = CONTRACT['labels']['high_impact_dependency']
    assert (high['min_path_coverage'], high['min_success_path_reduction']) == (
        gt.HIGH_IMPACT_COVERAGE, gt.HIGH_IMPACT_REDUCTION)
    assert CONTRACT['ground_truth_status']['inconclusive_tasks_in_metric_denominator'] is False
    scorer = CONTRACT['comparison_scorer']
    assert 'q_value_margin' not in scorer['features']
    assert sum(scorer['initial_weights'].values()) == pytest.approx(1.0)
    assert scorer['tune_on'] == ['train', 'development'] and scorer['freeze_before_test'] is True
    assert 'acceptance_criteria_not_results' in CONTRACT['metrics'] and 'results' not in CONTRACT


def test_a3_registry_labels_follow_the_contract():
    registry = json.loads((ROOT / 'outputs/a3_real_v2/evidence_registry.json').read_text(encoding='utf-8'))
    acl, kerberoast = registry['scenarios']
    candidate = acl['choke_point_ground_truth']['candidate']
    assert candidate['subtype'] in gt.SUBTYPES and candidate['kind'] == 'transition_dependency'
    assert acl['choke_point_ground_truth']['scope'] == CONTRACT['scopes']['primary']
    expected = CONTRACT['a3_labels']['A3_REAL_V2_KERBEROAST_TGS']
    assert kerberoast['choke_point_ground_truth']['status'] == expected['choke_point_ground_truth_status']


# ---- identity ---------------------------------------------------------------

def test_candidate_identity_is_normalized_and_stable():
    first = gt.candidate_identity('permission_dependency', 'S-1', 'S-2', 'ACLCapability', capability='AddMember')
    again = gt.candidate_identity('permission_dependency', ' S-1', 'S-2 ', 'ACLCapability', capability='AddMember')
    other = gt.candidate_identity('permission_dependency', 'S-1', 'S-2', 'ACLCapability', capability='GenericAll')
    assert first['kind'] == 'transition_dependency' and first['qualifier'] == {
        'object_type': None, 'property_guid': None}
    assert first['key'] == again['key'] != other['key']
    for subtype in ('node', 'edge', ''):
        with pytest.raises(ValueError):
            gt.candidate_identity(subtype, 'S-1', 'S-2', 'MemberOf')
    with pytest.raises(ValueError):
        gt.candidate_identity('observed_relation', '', 'S-2', 'MemberOf')


# ---- engine -----------------------------------------------------------------

def test_shared_first_hop_is_hard_internal_choke_and_terminal_is_secondary_scope():
    result = gt.label_task(build(SHARED), max_states=5000, max_seconds=10)
    assert result['ground_truth_status'] == 'complete' and result['search_status'] == 'complete_reachable'
    assert result['reachable_before'] is True and result['replay_all_passed'] is True
    assert result['successful_path_count'] == 2
    internal = labels(result)
    assert internal['EC'] == 'hard_internal_choke_point'
    assert internal['CA'] == internal['CB'] == 'not_choke_point'
    assert 'AT' not in internal and 'BT' not in internal  # terminal transitions leave the primary scope
    assert set(labels(result, gt.TERMINAL)) == {'AT', 'BT'}
    assert set(labels(result, None)) == {'EC', 'CA', 'CB', 'AT', 'BT'}


def test_single_terminal_transition_is_hard_only_in_the_secondary_scope():
    result = gt.label_task(build([('E', 'T')]), max_states=5000, max_seconds=10)
    assert labels(result) == {}
    assert labels(result, gt.TERMINAL) == {'ET': 'hard_terminal_transition'}
    assert 'hard_internal_choke_point' not in {c['label'] for c in result['candidates']}


def test_independent_alternatives_have_no_hard_internal_choke():
    result = gt.label_task(build([('E', 'A'), ('A', 'T'), ('E', 'B'), ('B', 'T')]), max_states=5000, max_seconds=10)
    assert result['ground_truth_status'] == 'complete' and result['successful_path_count'] == 2
    assert 'hard_internal_choke_point' not in labels(result).values()


def test_high_impact_is_secondary_and_not_hard():
    # Four of five paths use E->X (coverage 0.8000, 80% fewer paths if removed); E->Y->T remains.
    edges = [('E', 'X')] + [('X', n) for n in 'ABCD'] + [(n, 'T') for n in 'ABCD'] + [('E', 'Y'), ('Y', 'T')]
    result = gt.label_task(build(edges, horizon=4), max_states=20000, max_seconds=20)
    assert result['successful_path_count'] == 5
    assert labels(result)['EX'] == 'high_impact_dependency'


def test_longer_path_without_redundant_action_is_kept_and_redundant_one_is_not():
    # E->A->T is shortest; E->B->C->T has no redundant action and must stay.
    env = build([('E', 'A'), ('A', 'T'), ('E', 'B'), ('B', 'C'), ('C', 'T')])
    result = gt.label_task(env, max_states=20000, max_seconds=20)
    lengths = sorted(len(p['actions']) for p in result['paths'])
    assert lengths == [2, 3]  # no path carrying a redundant detour action
    for path in result['paths']:
        assert gt.is_subsequence_minimal(env, path['actions'])
    # A path that visits an unneeded node first is rejected by the proper-subsequence test.
    action = {(a['source'], a['target']): aid for aid, a in env.actions_dict.items()}
    padded = [action[('E', 'B')], action[('E', 'A')], action[('A', 'T')]]
    assert not gt.is_subsequence_minimal(env, padded)


def test_path_stops_at_first_goal_and_has_no_action_after_goal():
    result = gt.label_task(build([('E', 'T'), ('T', 'A'), ('E', 'A')]), max_states=5000, max_seconds=10)
    env_actions = build([('E', 'T'), ('T', 'A'), ('E', 'A')]).actions_dict
    for path in result['paths']:
        assert env_actions[path['actions'][-1]]['target'] == 'T'
        assert all(env_actions[a]['target'] != 'T' for a in path['actions'][:-1])


def test_equivalent_action_ids_with_same_dependencies_are_one_path():
    graph = nx.MultiDiGraph(action_model_version='a3-capabilities-v2')
    for node, kind in (('E', 'User'), ('A', 'Computer'), ('T', 'Computer')):
        graph.add_node(node, name=node, type=kind, enabled=True, domain_sid='D')
    graph.add_edge('E', 'A', relation='AdminTo')
    graph.add_edge('E', 'A', relation='AdminTo')  # parallel evidence of the same dependency
    graph.add_edge('A', 'T', relation='AdminTo')
    env = AttackPathEnv(graph, build_action_candidates(graph), 'E', 'T', 4, 'OBJECT_CONTROL',
                        action_model_version='a3-capabilities-v2')
    result = gt.label_task(env, max_states=5000, max_seconds=10)
    assert result['successful_path_count'] == 1


def test_label_task_never_mutates_the_source_graph_or_actions():
    env = build(SHARED)
    graph_before = nx.to_dict_of_dicts(env.G)
    actions_before = copy.deepcopy(env.actions_dict)
    result = gt.label_task(env, max_states=5000, max_seconds=10)
    assert nx.to_dict_of_dicts(env.G) == graph_before and env.actions_dict == actions_before
    assert result['clone_isolation']['source_unchanged'] is True


def test_exhausted_state_budget_is_inconclusive_and_labels_nothing():
    result = gt.label_task(build(SHARED), max_states=1, max_seconds=10)
    assert result['ground_truth_status'] == 'inconclusive'
    assert result['search_status'] == 'inconclusive_max_states' and result['reachable_before'] is None
    assert result['candidates'] == []


def test_exhausted_time_budget_is_inconclusive_timeout():
    result = gt.label_task(build(SHARED), max_states=5000, max_seconds=-1)
    assert result['search_status'] == 'inconclusive_timeout' and result['candidates'] == []


def test_unreachable_task_is_complete_unreachable_and_not_labelled():
    result = gt.label_task(build([('E', 'A')]), max_states=5000, max_seconds=10)
    assert result['search_status'] == 'complete_unreachable' and result['reachable_before'] is False
    assert result['candidates'] == [] and result['ground_truth_status'] == 'complete'


def test_membership_edges_are_observed_relation_candidates():
    graph = nx.MultiDiGraph(action_model_version='a3-capabilities-v2')
    for node, kind in (('E', 'User'), ('G', 'Group'), ('T', 'Computer')):
        graph.add_node(node, name=node, type=kind, enabled=True, domain_sid='D')
    graph.add_edge('E', 'G', relation='MemberOf')
    graph.add_edge('G', 'T', relation='AdminTo')
    env = AttackPathEnv(graph, build_action_candidates(graph), 'E', 'T', 4, 'OBJECT_CONTROL',
                        action_model_version='a3-capabilities-v2')
    result = gt.label_task(env, max_states=5000, max_seconds=10)
    subtypes = {c['identity']['subtype'] for c in result['candidates']}
    assert subtypes == {'permission_dependency', 'observed_relation'}
    relation = next(c for c in result['candidates'] if c['identity']['subtype'] == 'observed_relation')
    assert relation['label'] == 'hard_internal_choke_point' and relation['identity']['relation'] == 'MemberOf'


def test_not_applicable_record_keeps_validation_role():
    record = gt.not_applicable_record('kerberoast_corroboration_only', 'action_and_event_corroboration')
    assert record['ground_truth_status'] == 'not_applicable' and record['candidates'] == []
    assert record['validation_role'] == 'action_and_event_corroboration'
