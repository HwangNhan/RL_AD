"""Regression tests for Enterprise dataset integration, HasSession graph edges, and SESSION_CREDENTIAL_ACCESS actions."""
import pytest
from pathlib import Path

from rladpath.graph.capability_graph import build_multigraph
from rladpath.actions.action_model import build_action_candidates
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.reachability import shortest_action_path
from rladpath.scenarios import validate_scenario, validate_returned_path

ROOT = Path(__file__).resolve().parents[1]


def test_session_edge_creation_and_deduplication():
    """Verify valid sessions, duplicates, unknown SIDs, and empty results."""
    loaded_data = {
        'computers': [
            {
                'ObjectIdentifier': 'COMP_01',
                'Properties': {'name': 'PC01.TEST.LOCAL', 'enabled': True},
                'Sessions': {
                    'Collected': True,
                    'Results': []  # empty Results
                },
                'PrivilegedSessions': {
                    'Collected': True,
                    'Results': [
                        {'UserSID': 'USER_VALID', 'ComputerSID': 'COMP_01'},
                        {'UserSID': 'USER_VALID', 'ComputerSID': 'COMP_01'},  # duplicate
                        {'UserSID': 'USER_NONEXISTENT', 'ComputerSID': 'COMP_01'},  # unknown user SID
                        {'UserSID': 'COMP_01', 'ComputerSID': 'COMP_01'},  # self-loop
                        {'UserSID': None, 'ComputerSID': 'COMP_01'},  # null SID
                        'not_a_dict',  # malformed entry
                    ]
                },
                'RegistrySessions': {
                    'Collected': False,
                    'FailureReason': 'AccessDenied',
                    'Results': None  # null/non-list results
                }
            },
            {
                'ObjectIdentifier': 'COMP_UNCOLLECTED',
                'Properties': {'name': 'PC02.TEST.LOCAL', 'enabled': True},
                'Sessions': None,  # uncollected / missing field
                'PrivilegedSessions': 'not_a_dict'
            }
        ],
        'users': [
            {
                'ObjectIdentifier': 'USER_VALID',
                'Properties': {'name': 'USER.VALID@TEST.LOCAL', 'enabled': True}
            },
            {
                'ObjectIdentifier': 'USER_DISABLED',
                'Properties': {'name': 'USER.DISABLED@TEST.LOCAL', 'enabled': False}
            }
        ],
        'groups': [],
        'domains': []
    }

    G = build_multigraph(loaded_data)

    # Only 1 HasSession edge should exist: COMP_01 -> USER_VALID
    has_session_edges = [
        (u, v, d) for u, v, k, d in G.edges(keys=True, data=True)
        if d.get('relation') == 'HasSession'
    ]
    assert len(has_session_edges) == 1
    u, v, d = has_session_edges[0]
    assert u == 'COMP_01'
    assert v == 'USER_VALID'
    assert d['relation'] == 'HasSession'
    assert d['source'] == 'PrivilegedSessions'
    assert d['confidence'] == 'observed'
    assert d['collection_status'] == 'collected'


def test_session_credential_access_action_model():
    """Verify SESSION_CREDENTIAL_ACCESS action generation, masking, and transition."""
    loaded_data = {
        'computers': [
            {
                'ObjectIdentifier': 'COMP_01',
                'Properties': {'name': 'PC01.TEST.LOCAL', 'enabled': True},
                'PrivilegedSessions': {
                    'Collected': True,
                    'Results': [{'UserSID': 'USER_01', 'ComputerSID': 'COMP_01'}]
                }
            }
        ],
        'users': [
            {
                'ObjectIdentifier': 'USER_01',
                'Properties': {'name': 'USER.ONE@TEST.LOCAL', 'enabled': True}
            }
        ],
        'groups': [],
        'domains': []
    }
    G = build_multigraph(loaded_data)
    actions = build_action_candidates(G)

    # 1. Action catalog contains SESSION_CREDENTIAL_ACCESS
    session_actions = [a for a in actions.values() if a['type'] == 'SESSION_CREDENTIAL_ACCESS']
    assert len(session_actions) == 1
    act = session_actions[0]
    assert act['source'] == 'COMP_01'
    assert act['target'] == 'USER_01'
    assert act['capability'] == 'HasSession'

    # 2. Environment action masking and state transition
    env = AttackPathEnv(G, actions, entry_node='COMP_01', target_node='USER_01')
    state, info = env.reset()

    # Before taking action: COMP_01 is controlled, USER_01 is available
    available = env.get_available_actions(state)
    assert act['id'] in available

    # Transition
    next_state, reward, terminated, truncated, t_info = env.transition(state, act['id'], 0)
    assert t_info['valid_action'] is True
    assert 'USER_01' in next_state
    assert env.is_goal(next_state) is True
    assert terminated is True

    # Once target is controlled, action is masked out (no repeated application)
    next_available = env.get_available_actions(next_state)
    assert act['id'] not in next_available


def test_enterprise_scenario_end_to_end_reachability():
    """Verify Enterprise scenario on real dataset artifacts using the shortest-path reference."""
    from rladpath.data.dataset_loader import load_dataset

    data_dir = ROOT / 'datasets/A1/E1_ENTERPRISE_MAIN/json'
    manifest_path = ROOT / 'datasets/A1/E1_ENTERPRISE_MAIN/manifest.yaml'
    assert data_dir.is_dir()
    assert manifest_path.is_file()

    data = load_dataset(data_dir, manifest_path)
    G = build_multigraph(data)
    actions = build_action_candidates(G)

    # Known entity SIDs in Enterprise
    collector_sid = 'S-1-5-21-1466586123-1960960237-480500863-1126'  # SH.COLLECTOR
    dc_sid = 'S-1-5-21-1466586123-1960960237-480500863-1000'         # RLAD-DC-FSIU

    env = AttackPathEnv(G, actions, entry_node=collector_sid, target_node=dc_sid, max_steps=20)
    reachable, path = shortest_action_path(env)

    assert reachable is True
    assert len(path) == 3

    # Verify SESSION_CREDENTIAL_ACCESS is on the discovered attack path
    path_actions = [actions[aid] for aid in path]
    action_types = [a['type'] for a in path_actions]
    assert 'SESSION_CREDENTIAL_ACCESS' in action_types
    assert 'ADMIN_ACCESS' in action_types
