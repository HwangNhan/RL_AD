"""Multi-path benchmark for Checkpoint C fair evaluation.

Separate from the existing security_aware_benchmark and the four A3 snapshots.
Designed to demonstrate WHY RL is useful vs shortest-path/static planners:

    Branch A: short (2 hops), low effort, but HIGH detection + LOWER success → risky
    Branch B: longer (3 hops), higher per-hop effort, LOW detection, HIGH success → safe
    Branch C: dead-end / decoy — reaches a node with no path to target

There are at least two replayable paths to the target (A and B).
The oracle must confirm that Branch B has the highest expected return before any QL runs.

IMPORTANT: No hardcoding of Branch B into Q-table or exploration.
           No reward changes after observing results.
"""
from __future__ import annotations

import networkx as nx
from typing import Any, Dict, Tuple

from rladpath.risk_profiles import ActionSecurityParameters
from rladpath.actions.action_model import build_action_candidates
from rladpath.env.security_aware_env import SecurityAwareEnv


def create_multi_path_benchmark() -> Tuple[nx.MultiDiGraph, Dict[str, Any], Dict[str, ActionSecurityParameters], Dict[str, Any]]:
    """Build the Checkpoint C multi-path benchmark graph.

    Returns (graph, actions_dict, action_security_params, metadata).
    """
    G = nx.MultiDiGraph(
        action_model_version='a3-capabilities-v2',
        benchmark_name='checkpoint_c_multi_path',
        empirical=False,
        synthetic_fixture=True,
    )

    nodes = {
        # Entry
        'MP_ENTRY': {
            'name': 'U_MP_ENTRY', 'type': 'User', 'enabled': True,
            'domain_sid': 'MPDOM', 'distinguishedname': 'CN=U_MP_ENTRY,DC=MPDOM,DC=LOCAL',
        },
        # Branch A nodes (short risky)
        'MP_A1': {
            'name': 'U_MP_RISKY_A1', 'type': 'User', 'enabled': True,
            'domain_sid': 'MPDOM', 'distinguishedname': 'CN=U_MP_RISKY_A1,DC=MPDOM,DC=LOCAL',
        },
        # Branch B nodes (long safe)
        'MP_B1': {
            'name': 'U_MP_SAFE_B1', 'type': 'User', 'enabled': True,
            'domain_sid': 'MPDOM', 'distinguishedname': 'CN=U_MP_SAFE_B1,DC=MPDOM,DC=LOCAL',
        },
        'MP_B2': {
            'name': 'G_MP_SAFE_B2', 'type': 'Group',
            'distinguishedname': 'CN=G_MP_SAFE_B2,DC=MPDOM,DC=LOCAL',
        },
        # Branch C nodes (dead-end)
        'MP_C1': {
            'name': 'G_MP_DECOY_C1', 'type': 'Group',
            'distinguishedname': 'CN=G_MP_DECOY_C1,DC=MPDOM,DC=LOCAL',
        },
        'MP_C2': {
            'name': 'C_MP_DEAD_C2', 'type': 'Computer',
            'distinguishedname': 'CN=C_MP_DEAD_C2,DC=MPDOM,DC=LOCAL',
        },
        # Target
        'MP_TARGET': {
            'name': 'G_MP_TARGET_DA', 'type': 'Group',
            'distinguishedname': 'CN=G_MP_TARGET_DA,DC=MPDOM,DC=LOCAL',
        },
        # Domain root
        'MPDOM': {
            'name': 'MPDOM.LOCAL', 'type': 'Domain',
            'distinguishedname': 'DC=MPDOM,DC=LOCAL',
        },
    }

    for node_id, attrs in nodes.items():
        G.add_node(node_id, **attrs)

    # Actions catalog
    actions_dict = {
        # Branch A: ENTRY → A1 → TARGET (2 hops, risky)
        'MP_ACT_A1': {
            'type': 'CONTROL_OBJECT', 'action_type': 'GenericAll',
            'source': 'MP_ENTRY', 'target': 'MP_A1',
            'source_sid': 'MP_ENTRY', 'target_sid': 'MP_A1',
            'action_id': 'MP_ACT_A1',
            'description': 'Branch A step 1: risky GenericAll to A1',
        },
        'MP_ACT_A2': {
            'type': 'CONTROL_OBJECT', 'action_type': 'GenericAll',
            'source': 'MP_A1', 'target': 'MP_TARGET',
            'source_sid': 'MP_A1', 'target_sid': 'MP_TARGET',
            'action_id': 'MP_ACT_A2',
            'description': 'Branch A step 2: risky GenericAll to TARGET',
        },
        # Branch B: ENTRY → B1 → B2 → TARGET (3 hops, safe)
        'MP_ACT_B1': {
            'type': 'CONTROL_OBJECT', 'action_type': 'WriteDacl',
            'source': 'MP_ENTRY', 'target': 'MP_B1',
            'source_sid': 'MP_ENTRY', 'target_sid': 'MP_B1',
            'action_id': 'MP_ACT_B1',
            'description': 'Branch B step 1: stealthy WriteDacl to B1',
        },
        'MP_ACT_B2': {
            'type': 'CONTROL_OBJECT', 'action_type': 'GenericAll',
            'source': 'MP_B1', 'target': 'MP_B2',
            'source_sid': 'MP_B1', 'target_sid': 'MP_B2',
            'action_id': 'MP_ACT_B2',
            'description': 'Branch B step 2: stealthy GenericAll to B2',
        },
        'MP_ACT_B3': {
            'type': 'CONTROL_OBJECT', 'action_type': 'GenericAll',
            'source': 'MP_B2', 'target': 'MP_TARGET',
            'source_sid': 'MP_B2', 'target_sid': 'MP_TARGET',
            'action_id': 'MP_ACT_B3',
            'description': 'Branch B step 3: stealthy GenericAll to TARGET',
        },
        # Branch C: ENTRY → C1 → C2 (dead-end, no path to target)
        'MP_ACT_C1': {
            'type': 'CONTROL_OBJECT', 'action_type': 'GenericAll',
            'source': 'MP_ENTRY', 'target': 'MP_C1',
            'source_sid': 'MP_ENTRY', 'target_sid': 'MP_C1',
            'action_id': 'MP_ACT_C1',
            'description': 'Branch C step 1: decoy GenericAll to C1',
        },
        'MP_ACT_C2': {
            'type': 'CONTROL_OBJECT', 'action_type': 'GenericAll',
            'source': 'MP_C1', 'target': 'MP_C2',
            'source_sid': 'MP_C1', 'target_sid': 'MP_C2',
            'action_id': 'MP_ACT_C2',
            'description': 'Branch C step 2: dead-end to C2',
        },
    }

    # Add edges
    for act_id, act in actions_dict.items():
        G.add_edge(
            act['source_sid'], act['target_sid'],
            key=act_id,
            action_id=act_id,
            action_type=act['action_type'],
            relation=act['action_type'],
        )

    # Security parameters — designed so Branch B has higher expected return
    # Branch A: short but risky
    #   success=0.65 (lower), detection=0.55 (high), effort=1.0, alert=2 (high), not retryable
    # Branch B: longer but safe
    #   success=0.98 (high), detection=0.05 (low), effort=1.5, alert=1 (low), retryable
    # Branch C: dead-end with moderate risk
    #   doesn't reach target
    params = {
        # Branch A
        'MP_ACT_A1': ActionSecurityParameters(
            success_probability=0.65,
            detection_probability=0.55,
            effort_cost=1.0,
            alert_increment=2,
            retryable=False,
            parameter_source='Checkpoint C benchmark: risky branch A step 1',
            parameter_status='synthetic_fixture',
            calibrated=False,
            evidence_level='designed_assumption',
        ),
        'MP_ACT_A2': ActionSecurityParameters(
            success_probability=0.65,
            detection_probability=0.55,
            effort_cost=1.0,
            alert_increment=2,
            retryable=False,
            parameter_source='Checkpoint C benchmark: risky branch A step 2',
            parameter_status='synthetic_fixture',
            calibrated=False,
            evidence_level='designed_assumption',
        ),
        # Branch B
        'MP_ACT_B1': ActionSecurityParameters(
            success_probability=0.98,
            detection_probability=0.05,
            effort_cost=1.5,
            alert_increment=1,
            retryable=True,
            parameter_source='Checkpoint C benchmark: safe branch B step 1',
            parameter_status='synthetic_fixture',
            calibrated=False,
            evidence_level='designed_assumption',
        ),
        'MP_ACT_B2': ActionSecurityParameters(
            success_probability=0.98,
            detection_probability=0.05,
            effort_cost=1.5,
            alert_increment=1,
            retryable=True,
            parameter_source='Checkpoint C benchmark: safe branch B step 2',
            parameter_status='synthetic_fixture',
            calibrated=False,
            evidence_level='designed_assumption',
        ),
        'MP_ACT_B3': ActionSecurityParameters(
            success_probability=0.98,
            detection_probability=0.05,
            effort_cost=1.5,
            alert_increment=1,
            retryable=True,
            parameter_source='Checkpoint C benchmark: safe branch B step 3',
            parameter_status='synthetic_fixture',
            calibrated=False,
            evidence_level='designed_assumption',
        ),
        # Branch C (dead-end)
        'MP_ACT_C1': ActionSecurityParameters(
            success_probability=0.70,
            detection_probability=0.60,
            effort_cost=2.0,
            alert_increment=2,
            retryable=True,
            parameter_source='Checkpoint C benchmark: decoy branch C step 1',
            parameter_status='synthetic_fixture',
            calibrated=False,
            evidence_level='designed_assumption',
        ),
        'MP_ACT_C2': ActionSecurityParameters(
            success_probability=0.30,
            detection_probability=0.80,
            effort_cost=3.0,
            alert_increment=3,
            retryable=False,
            parameter_source='Checkpoint C benchmark: dead-end branch C step 2',
            parameter_status='synthetic_fixture',
            calibrated=False,
            evidence_level='designed_assumption',
        ),
    }

    metadata = {
        'benchmark_id': 'checkpoint_c_multi_path_v1',
        'empirical': False,
        'calibrated': False,
        'evidence_class': 'synthetic_fixture',
        'entry_node': 'MP_ENTRY',
        'target_node': 'MP_TARGET',
        'designed_paths': {
            'branch_A_risky_short': ['MP_ACT_A1', 'MP_ACT_A2'],
            'branch_B_safe_long': ['MP_ACT_B1', 'MP_ACT_B2', 'MP_ACT_B3'],
            'branch_C_dead_end': ['MP_ACT_C1', 'MP_ACT_C2'],
        },
        'expected_optimal_first_action': 'MP_ACT_B1',
        'nodes_count': len(nodes),
        'actions_count': len(actions_dict),
        'reward_locked_before_results': True,
    }

    return G, actions_dict, params, metadata


def create_multi_path_env(
    *,
    max_steps: int = 8,
    gamma: float = 1.0,
    semantics_version: str = 'security-mdp-v3',
    reward_config: Dict[str, Any] | None = None,
) -> Tuple[SecurityAwareEnv, Dict[str, Any]]:
    """Create the multi-path benchmark environment ready for evaluation.

    Returns (env, metadata).
    """
    graph, actions, params, metadata = create_multi_path_benchmark()
    env = SecurityAwareEnv(
        graph, actions, metadata['entry_node'], metadata['target_node'],
        max_steps=max_steps,
        action_security_params=params,
        reward_config=reward_config,
        semantics_version=semantics_version,
    )
    return env, metadata
