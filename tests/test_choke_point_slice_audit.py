"""Dependency-slice vs full-graph equivalence for choke-point ground truth (bounded evidence, not a proof)."""
import random

import networkx as nx
import pytest

from rladpath.actions.action_model import build_action_candidates
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.evaluation import choke_point_ground_truth as gt

LIMITS = {'max_states': 200000, 'max_seconds': 60, 'max_raw_paths': 200000}


def node(graph, name, kind, **extra):
    graph.add_node(name, name=name, type=kind, enabled=True, domain_sid='D', **extra)


def env_for(graph, target='T', horizon=5, goal='OBJECT_CONTROL', spec=None):
    return AttackPathEnv(graph, build_action_candidates(graph), 'E', target, horizon, goal, goal_spec=spec,
                         action_model_version='a3-capabilities-v2')


def new_graph():
    graph = nx.MultiDiGraph(action_model_version='a3-capabilities-v2')
    node(graph, 'E', 'User')
    return graph


def admin_graph(edges, extra_nodes='ABCDT'):
    graph = new_graph()
    for name in extra_nodes:
        node(graph, name, 'Computer')
    for source, target in edges:
        graph.add_edge(source, target, relation='AdminTo')
    return env_for(graph)


def membership_graph():
    graph = new_graph()
    node(graph, 'G', 'Group')
    node(graph, 'H', 'Group')
    node(graph, 'T', 'Computer')
    graph.add_edge('E', 'G', relation='MemberOf')
    graph.add_edge('G', 'H', relation='MemberOf')
    graph.add_edge('H', 'T', relation='AdminTo')
    graph.add_edge('G', 'T', relation='AdminTo')
    return env_for(graph)


def permission_graph():
    graph = new_graph()
    for name, kind in (('U', 'User'), ('G', 'Group'), ('T', 'Computer')):
        node(graph, name, kind)
    graph.add_edge('E', 'U', relation='ACLCapability', rights='GenericAll')
    graph.add_edge('E', 'G', relation='ACLCapability', rights='GenericAll')
    graph.add_edge('U', 'T', relation='AdminTo')
    graph.add_edge('G', 'T', relation='AdminTo')
    return env_for(graph)


def add_member_graph():
    graph = new_graph()
    node(graph, 'G', 'Group')
    node(graph, 'H', 'Group')
    node(graph, 'T', 'Computer')
    graph.add_edge('E', 'G', relation='ACLCapability', rights='AddMember')
    graph.add_edge('G', 'H', relation='MemberOf')
    graph.add_edge('H', 'T', relation='AdminTo')
    return env_for(graph)


def ticket_graph():
    graph = nx.MultiDiGraph(action_model_version='a3-capabilities-v2')
    graph.add_node('D', name='D', type='Domain')
    for name, extra in (('D-1', {}), ('D-2', {'hasspn': True, 'serviceprincipalnames': ['MSSQLSvc/x']}),
                        ('D-3', {'hasspn': True, 'serviceprincipalnames': ['MSSQLSvc/y']})):
        node(graph, name, 'User', **extra)
        graph.nodes[name]['domain_sid'] = 'D'
    return AttackPathEnv(graph, build_action_candidates(graph), 'D-1', 'D-2', 5, 'TGS_ACQUIRED',
                         goal_spec={'target_sid': 'D-2'}, action_model_version='a3-capabilities-v2')

def chained_add_member_graph():
    graph = new_graph()
    for name in ('G', 'H'):
        node(graph, name, 'Group')
    node(graph, 'T', 'Computer')
    graph.add_edge('E', 'H', relation='ACLCapability', rights='AddMember')
    graph.add_edge('H', 'G', relation='ACLCapability', rights='AddMember')
    graph.add_edge('G', 'T', relation='AdminTo')
    return env_for(graph)


def test_chained_add_member_prerequisite_is_kept_by_the_slice():
    env = chained_add_member_graph()
    full = gt.enumerate_minimal_paths(env, LIMITS, use_slice=False)
    sliced = gt.enumerate_minimal_paths(env, LIMITS, use_slice=True)
    assert full['status'] == 'complete_reachable' and len(full['paths']) >= 1
    assert max(len(p['dependency_steps']) for p in full['paths']) >= 3
    assert sorted(map(str, (p['dependency_steps'] for p in sliced['paths']))) == sorted(map(str, (p['dependency_steps'] for p in full['paths'])))
    assert sliced['status'] == full['status'] and len(sliced['paths']) == len(full['paths'])
    assert_equivalent(env, 'chained_add_member')

FIXTURES = {
    'single_path': lambda: admin_graph([('E', 'A'), ('A', 'T')]),
    'two_independent': lambda: admin_graph([('E', 'A'), ('A', 'T'), ('E', 'B'), ('B', 'T')]),
    'shared_choke': lambda: admin_graph([('E', 'C'), ('C', 'A'), ('C', 'B'), ('A', 'T'), ('B', 'T')], 'ABCT'),
    'cycle': lambda: admin_graph([('E', 'A'), ('A', 'B'), ('B', 'A'), ('B', 'T'), ('A', 'E')]),
    'dead_end': lambda: admin_graph([('E', 'A'), ('A', 'D'), ('E', 'B'), ('B', 'T')]),
    'redundant_detour': lambda: admin_graph([('E', 'A'), ('E', 'B'), ('A', 'T'), ('B', 'C'), ('C', 'T')]),
    'observed_relation': membership_graph,
    'permission_dependency': permission_graph,
    'stateful_add_member': add_member_graph,
    'ticket_capability': ticket_graph,
}


def comparable(result):
    paths = sorted(tuple(map(tuple, p['dependency_steps'])) for p in result['paths'])
    labels = sorted((c['identity']['key'], c['scope'], c['label'], round(c['coverage'], 6))
                    for c in result['candidates'])
    return {'status': result['search_status'], 'replay': result['replay_all_passed'], 'paths': paths,
            'labels': labels, 'ground_truth_status': result['ground_truth_status']}


def assert_equivalent(env, context):
    sliced = gt.label_task(env, use_slice=True, **LIMITS)
    full = gt.label_task(env, use_slice=False, **LIMITS)
    assert comparable(sliced) == comparable(full), context
    return sliced


@pytest.mark.parametrize('name', sorted(FIXTURES))
def test_fixture_full_and_sliced_enumeration_agree(name):
    result = assert_equivalent(FIXTURES[name](), name)
    assert result['ground_truth_status'] == 'complete'


def test_fixtures_cover_every_dependency_subtype_and_path_shape():
    subtypes, counts = set(), {}
    for name, build in FIXTURES.items():
        result = gt.label_task(build(), **LIMITS)
        counts[name] = result['successful_path_count']
        subtypes |= {c['identity']['subtype'] for c in result['candidates']}
    assert subtypes == set(gt.SUBTYPES)
    assert counts['single_path'] == 1 and counts['two_independent'] == 2 and counts['shared_choke'] == 2
    assert counts['stateful_add_member'] >= 1 and counts['ticket_capability'] >= 1


def random_graph(seed):
    rng = random.Random(seed)
    graph = new_graph()
    middle = [f'N{i}' for i in range(rng.randint(3, 6))]
    for name in middle:
        node(graph, name, rng.choice(['Computer', 'Group', 'User']))
    node(graph, 'T', 'Computer')
    names = ['E'] + middle + ['T']
    for _ in range(rng.randint(len(middle) * 2, len(middle) * 4)):
        source, target = rng.sample(names, 2)
        kind = graph.nodes[target]['type']
        choice = rng.choice(['AdminTo', 'MemberOf', 'ACL', 'ACL'])
        if choice == 'AdminTo' and kind == 'Computer':
            graph.add_edge(source, target, relation='AdminTo')
        elif choice == 'MemberOf' and kind == 'Group' and graph.nodes[source]['type'] != 'Computer':
            graph.add_edge(source, target, relation='MemberOf')
        elif choice == 'ACL' and kind in ('User', 'Group', 'Computer'):
            graph.add_edge(source, target, relation='ACLCapability', rights='GenericAll')
    return env_for(graph, horizon=4)


@pytest.mark.parametrize('seed', range(40))
def test_generated_bounded_graphs_full_and_sliced_agree(seed):
    # The seed is in the test id, so a failure is reproducible.
    assert_equivalent(random_graph(seed), f'seed={seed}')


def test_generated_graphs_include_reachable_multi_path_cases():
    stats = [gt.label_task(random_graph(seed), **LIMITS) for seed in range(40)]
    assert sum(r['search_status'] == 'complete_reachable' for r in stats) >= 8
    assert sum(r['successful_path_count'] >= 2 for r in stats) >= 3
