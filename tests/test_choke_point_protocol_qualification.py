import networkx as nx

from rladpath.actions.action_model import build_action_candidates
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.evaluation.choke_point_protocol import qualification

LIMITS = {'max_states': 50000, 'max_seconds': 30, 'max_raw_paths': 50000}


def env(edges, nodes, horizon=5):
    graph = nx.MultiDiGraph(action_model_version='a3-capabilities-v2')
    for name in 'E' + nodes:
        graph.add_node(name, name=name, type='User' if name == 'E' else 'Computer', enabled=True, domain_sid='D')
    for source, target in edges:
        graph.add_edge(source, target, relation='AdminTo')
    return AttackPathEnv(graph, build_action_candidates(graph), 'E', 'T', horizon, 'OBJECT_CONTROL',
                         action_model_version='a3-capabilities-v2')


def test_single_path_task_is_degenerate_and_rejected():
    result = qualification(gt.label_task(env([('E', 'A'), ('A', 'B'), ('B', 'T')], 'ABT'), **LIMITS))
    assert not result['qualified']
    assert result['criteria']['at_least_two_minimal_paths'] is False


def test_paths_that_differ_only_in_the_terminal_transition_are_degenerate():
    # Every internal dependency is on every route, so all of them would be trivially "hard".
    task = env([('E', 'A'), ('A', 'T')], 'AT')
    task.G.add_edge('A', 'T', relation='ACLCapability', rights='GenericAll')  # second terminal permission
    task = task.clone(graph=task.G, actions_dict=build_action_candidates(task.G))
    labelled = gt.label_task(task, **LIMITS)
    assert labelled['successful_path_count'] == 2
    result = qualification(labelled)
    assert result['criteria']['at_least_two_internal_route_families'] is False
    assert not result['qualified']


def test_two_independent_routes_fail_for_lack_of_hard_positive():
    result = qualification(gt.label_task(env([('E', 'A'), ('A', 'T'), ('E', 'B'), ('B', 'T')], 'ABT'), **LIMITS))
    assert result['criteria']['at_least_two_internal_route_families'] is True
    assert result['criteria']['has_hard_internal_choke_point'] is False
    assert not result['qualified']


def test_non_degenerate_task_qualifies():
    # Shared first hop E->C (hard), two branches through C, plus two independent negatives.
    edges = [('E', 'C'), ('C', 'A'), ('A', 'D'), ('D', 'T'), ('C', 'B'), ('B', 'F'), ('F', 'T')]
    result = qualification(gt.label_task(env(edges, 'ABCDFT', horizon=6), **LIMITS))
    assert result['qualified'], result['criteria']
    structure = result['structure']
    assert structure['minimal_path_count'] >= 2 and structure['hard_positive_count'] >= 1
    assert structure['negative_count'] >= 2 and structure['internal_candidate_count'] >= 5


def test_inconclusive_task_never_qualifies():
    result = qualification(gt.label_task(env([('E', 'A'), ('A', 'T')], 'AT'), max_states=1, max_seconds=5))
    assert not result['qualified'] and result['criteria']['exact_enumeration_complete'] is False
