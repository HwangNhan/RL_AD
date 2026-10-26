from copy import deepcopy
import networkx as nx
import pytest
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.baselines.bfs import check_reachability_bfs
from rladpath.agents.qlearning import QLearningAgent


def toy_env(edges, target='T', max_steps=10):
    graph = nx.MultiDiGraph()
    graph.add_nodes_from(['S', target])
    actions = {}
    for i, (source, destination) in enumerate(edges):
        graph.add_nodes_from([source, destination])
        aid = str(i)
        actions[aid] = {'id': aid, 'source': source, 'target': destination,
                        'type': 'CONTROL_OBJECT', 'capability': 'GenericAll'}
    return AttackPathEnv(graph, actions, 'S', target, max_steps)


@pytest.mark.parametrize('edges,target,limit,reachable,length', [
    ([('S','A'),('S','B'),('A','T'),('B','T')], 'T', 10, True, 2),
    ([('S','DEAD'),('S','B'),('B','T')], 'T', 10, True, 2),
    ([('S','A'),('A','B'),('B','T'),('S','C'),('C','T')], 'T', 10, True, 2),
    ([('S','A'),('A','B'),('B','T')], 'T', 2, False, 0),
    ([('S','A')], 'T', 10, False, 0),
    ([('S','A')], 'S', 10, True, 0),
    ([('S','A'),('A','T')], 'T', 2, True, 2),
])
def test_bfs_branches_limits_and_environment_preserved(edges, target, limit, reachable, length):
    env = toy_env(edges, target, limit)
    env.controlled_nodes = {'UNRELATED'}
    env.step_count = 7
    env.history = [{'sentinel': True}]
    before = (env.get_tabular_state(), env.step_count, deepcopy(env.history))
    result, path = check_reachability_bfs(env)
    assert result == reachable and len(path) == length
    assert (env.get_tabular_state(), env.step_count, env.history) == before


def test_pure_transition_and_invalid_action_timeout():
    env = toy_env([('S','T')], max_steps=1)
    state, info = env.reset()
    assert info['entry_node'] == 'S' and info['target_node'] == 'T'
    assert info['available_action_count'] == 1
    pure = env.transition(state, 'fake', 0)
    assert env.step_count == 0 and env.get_tabular_state() == state and env.history == []
    new_state, reward, terminated, truncated, info = env.step('fake')
    assert new_state == state and reward == -5
    assert not terminated and truncated
    assert info['invalid_action'] and info['termination_reason'] == 'max_steps'
    assert env.history == [info]
    with pytest.raises(ValueError, match='completed episode'):
        env.step('0')
    assert pure == (new_state, reward, terminated, truncated, info)


def test_known_but_unavailable_action_is_invalid():
    env = toy_env([('S','T'),('OTHER','T')])
    state, _ = env.reset()
    result = env.step('1')
    assert result[0] == state and result[1] == -5 and result[4]['invalid_action']


def test_goal_is_termination_and_dead_end_recorded():
    env = toy_env([('S','T')], max_steps=1)
    env.reset()
    _, reward, term, trunc, info = env.step('0')
    assert reward == 100 and term and not trunc and info['reached_target']
    dead = toy_env([('S','A')])
    dead.reset()
    _, reward, term, trunc, info = dead.step('0')
    assert reward == -10 and term and not trunc
    assert dead.history[-1]['dead_end']


def test_membership_is_transitive_propagation_only():
    env = toy_env([('GROUP2','T')])
    env.G.add_edge('S', 'GROUP1', relation='MemberOf')
    env.G.add_edge('GROUP1', 'GROUP2', relation='MemberOf')
    env.G.add_edge('GROUP2', 'GROUP1', relation='MemberOf')
    state, _ = env.reset()
    assert state == frozenset({'S'})
    assert env.get_effective_privileges() == {'S','GROUP1','GROUP2'}
    assert env.get_available_actions() == ['0']


def test_production_q_update_terminal_and_bootstrap():
    agent = QLearningAgent(toy_env([('S','A'),('A','T')]), alpha=1, gamma=0.9,
                           ep_start=0, ep_min=0, seed=42)
    agent.train(1)
    assert agent.q_table[(frozenset({'S'}),'0')] == -1
    assert agent.q_table[(frozenset({'S','A'}),'1')] == 100
    agent.train(1)
    assert agent.q_table[(frozenset({'S'}),'0')] == 89
    assert agent.evaluate()['success']


def test_initial_goal_and_dead_end_are_in_training_history():
    agent = QLearningAgent(toy_env([], target='S'), seed=42)
    assert agent.train(2)[0]['termination_reason'] == 'goal'
    assert agent.history[0]['episode_length'] == 0 and agent.history[0]['success']
    assert agent.evaluate()['path_length'] == 0
    dead = QLearningAgent(toy_env([]), seed=42)
    assert dead.train(1)[0]['termination_reason'] == 'dead_end'
    assert dead.history[0]['episode_return'] == -10
    assert dead.evaluate()['termination_reason'] == 'dead_end'


def test_evaluation_limit_and_loop_detection(monkeypatch):
    env = toy_env([('S','A'),('A','T')])
    agent = QLearningAgent(env, seed=42)
    assert agent.evaluate(max_steps=1)['termination_reason'] == 'max_steps'
    original = env.transition
    def repeat(state, action, depth):
        _, reward, _, _, info = original(state, action, depth)
        info['termination_reason'] = 'ongoing'
        return state, reward, False, False, info
    monkeypatch.setattr(env, 'transition', repeat)
    assert agent.evaluate()['termination_reason'] == 'loop_detected'
