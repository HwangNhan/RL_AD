"""Tests for Kerberoast action and environment semantics."""
import pytest
import networkx as nx
from rladpath.actions.action_model import build_action_candidates
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.domain.state import ADState


def test_kerberoast_transition_does_not_control_service_account():
    G = nx.MultiDiGraph()
    G.graph['action_model_version'] = 'a3-capabilities-v2'
    domain_sid = 'S-1-5-21-111-222-333'
    G.add_node(domain_sid, type='Domain', name='DOMAIN')
    user_sid = domain_sid + '-1001'
    svc_sid = domain_sid + '-1002'

    G.add_node(user_sid, type='User', enabled=True, name='USER1', domain_sid=domain_sid)
    G.add_node(svc_sid, type='User', enabled=True, name='SVC_SQL', domain_sid=domain_sid,
               hasspn=True, serviceprincipalnames=['MSSQLSvc/test:1433'])

    actions = build_action_candidates(G)
    kerb_actions = [a for a in actions.values() if a['type'] == 'KERBEROAST' and a['source'] == user_sid]
    assert len(kerb_actions) == 1
    action_id = kerb_actions[0]['id']

    # Test with goal_mode='TGS_ACQUIRED'
    env = AttackPathEnv(
        G, actions,
        entry_node=user_sid,
        target_node=svc_sid,
        goal_mode='TGS_ACQUIRED'
    )
    init_state, info = env.reset()
    assert isinstance(init_state, ADState)
    assert svc_sid not in init_state.obtained_tickets
    assert not env.is_goal(init_state)

    next_state, reward, term, trunc, step_info = env.transition(init_state, action_id, 0)

    # 1. Ticket obtained
    assert svc_sid in next_state.obtained_tickets
    # 2. Account is NOT controlled
    assert svc_sid not in next_state.controlled_principals
    # 3. TGS_ACQUIRED goal is reached
    assert env.is_goal(next_state)
    assert term is True

    # Test with goal_mode='OBJECT_CONTROL' (should NOT be reached)
    env_control = AttackPathEnv(
        G, actions,
        entry_node=user_sid,
        target_node=svc_sid,
        goal_mode='OBJECT_CONTROL'
    )
    init_state_c, _ = env_control.reset()
    next_state_c, _, term_c, _, _ = env_control.transition(init_state_c, action_id, 0)
    assert not env_control.is_goal(next_state_c)
