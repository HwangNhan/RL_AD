import networkx as nx
import pytest
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.baselines.bfs import check_reachability_bfs
from rladpath.agents.qlearning import QLearningAgent
from rladpath.actions.action_model import build_action_candidates


def membership_graph():
    graph = nx.MultiDiGraph()
    for sid, kind in [('U', 'User'), ('G1', 'Group'), ('G2', 'Group'), ('ENTRY', 'User')]:
        graph.add_node(sid, type=kind)
    graph.add_edge('U', 'G1', relation='MemberOf')
    graph.add_edge('G1', 'G2', relation='MemberOf')
    graph.add_edge('G2', 'G1', relation='MemberOf')
    return graph


@pytest.mark.parametrize('target', ['G1', 'G2'])
def test_membership_goal_at_reset_is_shared_by_bfs_training_evaluation(target):
    graph = membership_graph()
    env = AttackPathEnv(graph, {}, 'U', target, goal_mode='PRIVILEGE_REACHED')
    state, info = env.reset()
    assert state == frozenset({'U'}) and env.directly_controlled_nodes == {'U'}
    assert info['reached_target'] and not info['dead_end']
    assert check_reachability_bfs(env) == (True, [])
    agent = QLearningAgent(env)
    assert all(row['success'] and row['episode_length'] == 0 for row in agent.train(3))
    assert agent.evaluate()['success'] and agent.evaluate()['path_length'] == 0
    with pytest.raises(ValueError, match='completed'):
        env.transition(state, 'missing', 0)
    assert not build_action_candidates(graph)


def test_object_control_does_not_accept_membership():
    env = AttackPathEnv(membership_graph(), {}, 'U', 'G2', goal_mode='OBJECT_CONTROL')
    _, info = env.reset()
    assert not info['reached_target']
    assert 'G2' in env.get_effective_privileges()
    assert check_reachability_bfs(env) == (False, [])
    assert not QLearningAgent(env).evaluate()['success']


@pytest.mark.parametrize('mode,success', [('PRIVILEGE_REACHED', True), ('OBJECT_CONTROL', False)])
def test_transition_reaches_inherited_privilege_only_in_privilege_mode(mode, success):
    actions = {'a': {'id': 'a', 'type': 'CONTROL_OBJECT', 'source': 'ENTRY', 'target': 'U', 'capability': 'GenericAll'}}
    env = AttackPathEnv(membership_graph(), actions, 'ENTRY', 'G2', goal_mode=mode)
    state, _ = env.reset()
    next_state, _, _, _, info = env.transition(state, 'a', 0)
    assert next_state == frozenset({'ENTRY', 'U'})
    assert info['reached_target'] is success
    assert check_reachability_bfs(env)[0] is success
    agent = QLearningAgent(env)
    agent.train(10)
    assert agent.evaluate()['success'] is success


def test_unknown_goal_mode_rejected():
    with pytest.raises(ValueError, match='goal mode'):
        AttackPathEnv(membership_graph(), {}, 'U', 'G1', goal_mode='unknown')
