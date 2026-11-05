"""GD8: the candidate universe of the exhaustive Auto strategy, and the priority waves that order it.

Everything is structural and identity-based: ids, types, assurance, provenance. Display names are carried for people to read and never
decide eligibility, scope, order or a digest.
"""
import json
import random
from pathlib import Path

import networkx as nx
import pytest

from rladpath.actions.action_model import build_action_candidates
from rladpath.experiment_v2 import candidate_universe as cu
from rladpath.experiment_v2 import task_scope
from rladpath.experiment_v2.fixtures_v22 import build_graph
from test_task_scope import DA, DOMAIN, ENTRY, HOP, OPS, WIN, lab_graph

ROOT = Path(__file__).resolve().parents[1]


def many_users_graph(count=40):
    users = {f'S-1-5-21-9-9-9-{2000 + i}': 'User' for i in range(count)}
    nodes = {**users, 'S-1-5-21-9-9-9-512': 'Group', 'S-1-5-21-9-9-9-3000': 'Computer', 'S-1-5-21-9-9-9-3001': 'Computer'}
    edges = [(u, 'S-1-5-21-9-9-9-3000', 'ACLCapability', 'GenericAll') for u in users]
    edges.append(('S-1-5-21-9-9-9-3000', 'S-1-5-21-9-9-9-512', 'ACLCapability', 'GenericAll'))
    return build_graph(nodes, edges)


# ------------------------------------------------------------------------------------- the universe


def test_unscoped_targets_are_in_the_universe_not_only_identity_scoped_ones():
    graph, actions = lab_graph()
    universe = cu.build_universe(graph, actions)
    by_pair = {(p['entry'], p['target']): p for p in universe['pairs']}
    assert (ENTRY, WIN) in by_pair and by_pair[(ENTRY, WIN)]['target_scope'] is None          # a computer with no identity scope
    assert (ENTRY, OPS) in by_pair and by_pair[(ENTRY, OPS)]['target_scope'] is None          # an "admin"-looking name earns nothing
    assert by_pair[(ENTRY, DA)]['target_scope'] == 'tier0_sid' and by_pair[(ENTRY, DOMAIN)]['target_scope'] == 'domain_object'


def test_the_universe_is_not_capped_at_a_shortlist():
    graph, actions = many_users_graph(40)
    universe = cu.build_universe(graph, actions)
    entries = universe['counts']['entries_eligible']
    assert entries >= 40 and len(universe['pairs']) > 12
    assert len(universe['pairs']) == entries * universe['counts']['targets_selectable'] - universe['pair_exclusions']['entry_equals_target']


def test_every_candidate_pair_is_either_in_the_queue_or_counted_with_a_reason():
    graph, actions = lab_graph()
    universe = cu.build_universe(graph, actions)
    counts = universe['counts']
    all_entry_nodes = [n for n, d in graph.nodes(data=True) if d.get('type') in task_scope.ENTRY_KINDS]
    assert counts['entries_eligible'] + sum(counts['entries_excluded'].values()) == len(all_entry_nodes)
    assert len(universe['pairs']) + universe['pair_exclusions']['entry_equals_target'] == counts['entries_eligible'] * counts['targets_selectable']
    assert counts['entries_excluded'] == {'no_outgoing_action': 1}                          # WIN has no action of its own
    assert universe['excluded_entries'][WIN] == ['no_outgoing_action']


def test_known_privileged_entries_are_excluded_with_their_reason_and_unknown_ones_stay():
    graph, actions = lab_graph(**{ENTRY: {'highvalue': True}, HOP: {'admincount': True}})
    universe = cu.build_universe(graph, actions)
    assert ENTRY in universe['excluded_entries'] and 'known_privileged' in universe['excluded_entries'][ENTRY]
    assert HOP not in universe['excluded_entries']                                           # admincount is a warning, not a rejection
    assert {p['entry'] for p in universe['pairs']} == {HOP}
    assert {p['entry_assurance'] for p in universe['pairs']} == {'unknown'}


def test_virtual_attacker_nodes_are_excluded_targets_with_a_reason():
    graph, actions = lab_graph()
    graph.add_node('EXTERNAL_ATTACKER_SID', name='EXTERNAL_ATTACKER', type='Virtual')
    universe = cu.build_universe(graph, actions)
    assert 'EXTERNAL_ATTACKER_SID' not in {p['target'] for p in universe['pairs']}
    assert universe['excluded_targets']['EXTERNAL_ATTACKER_SID'] == ['target_not_selectable']


def test_goal_mapping_is_supported_by_the_pipeline_and_follows_identity():
    graph, actions = lab_graph()
    universe = cu.build_universe(graph, actions)
    assert {p['goal_mode'] for p in universe['pairs']} <= set(task_scope.USER_GOAL_MODES)
    by_target = {p['target']: (p['goal_mode'], p['horizon']) for p in universe['pairs']}
    assert by_target[DOMAIN] == ('REPLICATION_REACHED', 10) and by_target[WIN] == ('OBJECT_CONTROL', 8) and by_target[DA] == ('OBJECT_CONTROL', 8)


def test_the_universe_is_deterministic_and_independent_of_node_insertion_order():
    graph, actions = lab_graph()
    first = cu.build_universe(graph, actions)
    assert first == cu.build_universe(graph, actions)
    shuffled = nx.MultiDiGraph(**graph.graph)
    nodes = list(graph.nodes(data=True))
    random.Random(7).shuffle(nodes)
    shuffled.add_nodes_from(nodes)
    shuffled.add_edges_from((u, v, d) for u, v, d in graph.edges(data=True))
    again = cu.build_universe(shuffled, build_action_candidates(shuffled))
    assert again['fingerprint'] == first['fingerprint'] and [p['digest'] for p in again['pairs']] == [p['digest'] for p in first['pairs']]


def test_display_names_never_change_digests_order_scope_or_fingerprint():
    graph, actions = lab_graph()
    before = cu.build_universe(graph, actions)
    renamed, _ = lab_graph(**{ENTRY: {'name': 'DOMAIN ADMINS@TIER0'}, WIN: {'name': 'administrator'}, OPS: {'name': 'Tier0 Admins'}})
    after = cu.build_universe(renamed, build_action_candidates(renamed))
    assert after['fingerprint'] == before['fingerprint']
    assert [(p['digest'], p['target_scope']) for p in after['pairs']] == [(p['digest'], p['target_scope']) for p in before['pairs']]


def test_pairs_carry_the_fields_the_queue_needs_and_no_secret_names_in_the_digest():
    graph, actions = lab_graph()
    pair = cu.build_universe(graph, actions)['pairs'][0]
    assert {'digest', 'entry', 'target', 'goal_mode', 'horizon', 'target_scope', 'target_security_class', 'entry_assurance'} <= set(pair)
    assert json.dumps(pair).count(pair['digest']) == 1 and len(pair['digest']) == 64


def test_the_fingerprint_changes_when_the_set_of_candidate_pairs_changes():
    graph, actions = lab_graph()
    before = cu.build_universe(graph, actions)['fingerprint']
    graph.add_edge(WIN, DA, relation='ACLCapability', rights='GenericAll')
    after = cu.build_universe(graph, build_action_candidates(graph))
    assert after['fingerprint'] != before and WIN in {p['entry'] for p in after['pairs']}


def test_the_universe_module_never_reads_a_learned_quantity_or_a_name():
    source = (ROOT / 'src/rladpath/experiment_v2/candidate_universe.py').read_text(encoding='utf-8').lower()
    for word in ('q_table', 'qtable', 'reward', 'trainer', 'q_over_dp', "get('name')", 'localgroups', 'startswith(', '.lower() in'):
        assert word not in source, word


# ------------------------------------------------------------------------------------- priority waves


def row(**kw):
    return {'prescreen_status': 'found', 'bounded_path_count': 1, 'shared_branching_actions': 0, 'target_scope': None,
            'lower_bound_distance': 3, 'dependency_slice_size': 4, 'topology_score': 5, 'digest': 'd', **kw}


def test_the_waves_follow_the_agreed_order():
    assert cu.WAVES == ('wave1_path_and_branching', 'wave2_path_scoped_target', 'wave3_path_unscoped_target',
                        'wave4_inconclusive_with_signal', 'wave5_weak_signal', 'wave6_complete_unreachable')
    assert cu.priority(row(bounded_path_count=2))['wave'] == 1
    assert cu.priority(row(shared_branching_actions=2))['wave'] == 1
    assert cu.priority(row(target_scope='tier0_sid'))['wave'] == 2
    assert cu.priority(row(target_scope=None))['wave'] == 3
    assert cu.priority(row(prescreen_status='inconclusive', bounded_path_count=0))['wave'] == 4
    assert cu.priority(row(prescreen_status='inconclusive', bounded_path_count=0, lower_bound_distance=None, dependency_slice_size=0))['wave'] == 5
    assert cu.priority(row(prescreen_status='unreachable', bounded_path_count=0))['wave'] == 6


def test_a_general_unscoped_pair_with_a_path_signal_lands_in_a_path_wave_not_the_last_one():
    unscoped = cu.priority(row(target_scope=None, bounded_path_count=2))                  # the shape of the lab pair, no ids involved
    assert unscoped['wave'] == 1 and 'target_without_identity_scope' in unscoped['reasons']
    assert unscoped['band'] == 'wave1_path_and_branching'
    single = cu.priority(row(target_scope=None))
    assert single['wave'] == 3 and {'path_signal', 'target_without_identity_scope'} <= set(single['reasons'])


def test_priority_reasons_are_codes_and_name_nothing():
    for case in (row(), row(prescreen_status='unreachable', bounded_path_count=0), row(prescreen_status='skipped_deadline', bounded_path_count=0)):
        reasons = cu.priority(case)['reasons']
        assert reasons and all(r == r.lower() and ' ' not in r for r in reasons)


def test_ordering_is_by_wave_then_score_then_digest_and_never_by_name():
    rows = [row(digest='b', topology_score=5), row(digest='a', topology_score=5), row(digest='c', topology_score=9),
            row(digest='z', prescreen_status='unreachable', bounded_path_count=0, topology_score=99),
            row(digest='m', bounded_path_count=2, topology_score=1, entry_name='zzz', target_name='aaa')]
    order = [r['digest'] for r in cu.order_queue(rows)]
    assert order == ['m', 'c', 'a', 'b', 'z']
    renamed = [{**r, 'entry_name': 'x', 'target_name': 'y'} for r in rows]
    assert [r['digest'] for r in cu.order_queue(renamed)] == order
    random.Random(3).shuffle(rows)
    assert [r['digest'] for r in cu.order_queue(rows)] == order


def test_the_order_hash_reproduces_the_queue_and_changes_with_it():
    rows = [row(digest='a'), row(digest='b', bounded_path_count=2)]
    h = cu.order_sha256(cu.order_queue(rows))
    assert h == cu.order_sha256(cu.order_queue(list(reversed(rows)))) and h != cu.order_sha256([{'digest': 'b'}, {'digest': 'a'}][::-1] + [{'digest': 'x'}])


def test_recommendation_levels_map_the_waves_and_unreachable_is_the_only_not_recommended():
    assert [cu.RECOMMENDATION_LEVEL[w] for w in cu.WAVES] == ['very_high', 'high', 'medium', 'medium', 'unknown', 'not_recommended']
    assert cu.LEVEL_ORDER == ('very_high', 'high', 'medium', 'unknown', 'not_recommended')
