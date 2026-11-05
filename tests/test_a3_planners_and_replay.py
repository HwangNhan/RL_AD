"""Tests for planning, replay, scenario validation and Q-learning on A3 state."""
import pytest
import networkx as nx
from rladpath.actions.action_model import build_action_candidates
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.reachability import shortest_action_path
from rladpath.planning import plan, replay
from rladpath.agents.qlearning import QLearningAgent
from rladpath.scenarios import validate_returned_path


def make_a3_acl_graph():
    G = nx.MultiDiGraph()
    G.graph['action_model_version'] = 'a3-capabilities-v2'
    G.add_node('USER_ENTRY', type='User', enabled=True, name='USER_ENTRY')
    G.add_node('GROUP_TARGET', type='Group', name='GROUP_TARGET')
    G.add_edge('USER_ENTRY', 'GROUP_TARGET', relation='ACLCapability', rights='AddMember')
    return G


def make_a3_kerberoast_graph():
    G = nx.MultiDiGraph()
    G.graph['action_model_version'] = 'a3-capabilities-v2'
    domain_sid = 'S-1-5-21-999-888-777'
    G.add_node(domain_sid, type='Domain', name='DOMAIN')
    user_sid = domain_sid + '-1111'
    svc_sid = domain_sid + '-2222'
    G.add_node(user_sid, type='User', enabled=True, name='USER_ENTRY', domain_sid=domain_sid)
    G.add_node(svc_sid, type='User', enabled=True, name='SVC_SQL', domain_sid=domain_sid,
               hasspn=True, serviceprincipalnames=['MSSQLSvc/test:1433'])
    return G, user_sid, svc_sid


def test_reachability_and_replay_on_a3_acl():
    G = make_a3_acl_graph()
    actions = build_action_candidates(G)
    env = AttackPathEnv(
        G, actions,
        entry_node='USER_ENTRY',
        target_node='GROUP_TARGET',
        goal_mode='PRIVILEGE_REACHED'
    )

    # 1. Reachability check
    reachable, path = shortest_action_path(env)
    assert reachable is True
    assert len(path) == 1
    assert actions[path[0]]['type'] == 'ADD_MEMBER'

    # 2. Planning
    plan_result = plan(env, algorithm='dijkstra')
    assert plan_result['status'] == 'found'
    assert plan_result['reachable'] is True
    assert plan_result['path_length'] == 1
    assert plan_result['path'] == path

    # 3. Replay
    replay_result = replay(env, path)
    assert replay_result['success'] is True
    assert replay_result['path_length'] == 1
    assert replay_result['total_reward'] == 100.0  # Step penalty + goal reward
    assert replay_result['termination_reason'] == 'goal'

    # 4. Scenario validation
    scenario = {
        'name': 'a3_acl_addmember',
        'entry_node': 'USER_ENTRY',
        'target_node': 'GROUP_TARGET',
        'goal_mode': 'PRIVILEGE_REACHED',
        'expected_reachable': True,
        'expected_actions': [{
            'type': 'ADD_MEMBER',
            'source': 'USER_ENTRY',
            'target': 'GROUP_TARGET',
            'capability': 'AddMember'
        }]
    }
    seen = validate_returned_path(scenario, env, path)
    assert seen is True


def test_reachability_and_replay_on_a3_kerberoast():
    G, user_sid, svc_sid = make_a3_kerberoast_graph()
    actions = build_action_candidates(G)
    env = AttackPathEnv(
        G, actions,
        entry_node=user_sid,
        target_node=svc_sid,
        goal_mode='TGS_ACQUIRED'
    )

    reachable, path = shortest_action_path(env)
    assert reachable is True
    assert len(path) == 1
    assert actions[path[0]]['type'] == 'KERBEROAST'

    plan_result = plan(env, algorithm='dijkstra')
    assert plan_result['status'] == 'found'
    assert plan_result['path_length'] == 1

    replay_result = replay(env, path)
    assert replay_result['success'] is True
    assert replay_result['path_length'] == 1

    scenario = {
        'name': 'a3_kerberoast_tgs',
        'entry_node': user_sid,
        'target_node': svc_sid,
        'goal_mode': 'TGS_ACQUIRED',
        'expected_reachable': True,
        'expected_actions': [{
            'type': 'KERBEROAST',
            'source': user_sid,
            'target': svc_sid,
            'capability': 'hasspn'
        }]
    }
    seen = validate_returned_path(scenario, env, path)
    assert seen is True


def test_qlearning_train_and_evaluate_on_a3():
    G = make_a3_acl_graph()
    actions = build_action_candidates(G)
    env = AttackPathEnv(
        G, actions,
        entry_node='USER_ENTRY',
        target_node='GROUP_TARGET',
        goal_mode='PRIVILEGE_REACHED'
    )
    agent = QLearningAgent(env, seed=42)
    history = agent.train(num_episodes=50)
    assert len(history) == 50
    assert any(h['success'] for h in history)

    eval_result = agent.evaluate()
    assert eval_result['success'] is True
    assert eval_result['path_length'] == 1
    assert eval_result['termination_reason'] == 'goal'
