"""Tests for AddMember edge preservation, action generation, and environment semantics."""
import pytest
import networkx as nx
from rladpath.graph.capability_graph import build_multigraph
from rladpath.actions.action_model import build_action_candidates
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.domain.state import ADState


def test_graph_preserves_addmember_edge():
    data = {
        'users': [{
            'ObjectIdentifier': 'USER_1',
            'Properties': {'name': 'USER_1', 'enabled': True}
        }],
        'groups': [{
            'ObjectIdentifier': 'GROUP_TARGET',
            'Properties': {'name': 'GROUP_TARGET'},
            'Aces': [{
                'PrincipalSID': 'USER_1',
                'RightName': 'AddMember'
            }]
        }],
        'computers': [],
        'domains': [],
        'ous': [],
        'gpos': [],
        'containers': []
    }
    G = build_multigraph(data, action_model_version='a3-capabilities-v2')
    assert G.has_edge('USER_1', 'GROUP_TARGET')
    edge_data = G['USER_1']['GROUP_TARGET'][0]
    assert edge_data['relation'] == 'ACLCapability'
    assert 'AddMember' in edge_data['rights']


def test_action_candidates_includes_add_member():
    G = nx.MultiDiGraph()
    G.graph['action_model_version'] = 'a3-capabilities-v2'
    G.add_node('USER_1', type='User', enabled=True, name='USER_1')
    G.add_node('GROUP_TARGET', type='Group', name='GROUP_TARGET')
    G.add_edge('USER_1', 'GROUP_TARGET', relation='ACLCapability', rights='AddMember')

    actions = build_action_candidates(G)
    add_member_actions = [a for a in actions.values() if a['type'] == 'ADD_MEMBER']
    assert len(add_member_actions) == 1
    act = add_member_actions[0]
    assert act['source'] == 'USER_1'
    assert act['target'] == 'GROUP_TARGET'
    assert act['capability'] == 'AddMember'


def test_add_member_transition_does_not_control_group_object():
    G = nx.MultiDiGraph()
    G.graph['action_model_version'] = 'a3-capabilities-v2'
    G.add_node('USER_1', type='User', enabled=True, name='USER_1')
    G.add_node('GROUP_TARGET', type='Group', name='GROUP_TARGET')
    G.add_node('HIGH_VALUE_GROUP', type='Group', name='HIGH_VALUE_GROUP')
    # USER_1 has AddMember to GROUP_TARGET
    G.add_edge('USER_1', 'GROUP_TARGET', relation='ACLCapability', rights='AddMember')
    # GROUP_TARGET is MemberOf HIGH_VALUE_GROUP
    G.add_edge('GROUP_TARGET', 'HIGH_VALUE_GROUP', relation='MemberOf')

    actions = build_action_candidates(G)
    env = AttackPathEnv(
        G, actions,
        entry_node='USER_1',
        target_node='GROUP_TARGET',
        goal_mode='PRIVILEGE_REACHED'
    )
    init_state, info = env.reset()
    assert isinstance(init_state, ADState)
    assert init_state.controlled_principals == frozenset({'USER_1'})
    assert init_state.added_memberships == frozenset()
    assert not env.is_goal(init_state)

    available = env.get_available_actions(init_state)
    assert len(available) == 1
    action_id = available[0]

    next_state, reward, term, trunc, step_info = env.transition(init_state, action_id, 0)

    # 1. Group is NOT directly controlled
    assert 'GROUP_TARGET' not in next_state.controlled_principals
    # 2. Membership is recorded in added_memberships
    assert ('USER_1', 'GROUP_TARGET') in next_state.added_memberships
    # 3. Target is now in effective privileges
    eff = env.get_effective_privileges(next_state)
    assert 'GROUP_TARGET' in eff
    assert 'HIGH_VALUE_GROUP' in eff
    # 4. Goal reached via PRIVILEGE_REACHED
    assert env.is_goal(next_state)
    assert term is True
