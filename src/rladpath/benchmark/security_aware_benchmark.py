"""Generator for the controlled research benchmark topology and security-aware scenarios.
Creates multi-branch AD graph with Đường A (short noisy), Đường B (longer stealthy),
Đường C (dead end), and Đường D (alternative path).
Outputs to outputs/research_benchmark/generated_inputs/ with explicit synthetic_fixture metadata.
"""
import networkx as nx
import json
from pathlib import Path
from typing import Dict, Any, Tuple
from rladpath.risk_profiles import ActionSecurityParameters


def create_security_aware_benchmark_graph() -> Tuple[nx.MultiDiGraph, Dict[str, Any], Dict[str, ActionSecurityParameters], Dict[str, Any]]:
    """Builds the controlled multi-branch research benchmark graph and action catalog."""
    G = nx.MultiDiGraph(
        action_model_version='a3-capabilities-v2',
        benchmark_name='security_aware_multi_branch',
        empirical=False,
        synthetic_fixture=True,
    )

    # Nodes
    # S = Entry user
    # A = Intermediate noisy hop
    # B, C = Intermediate stealthy hops
    # D, E = Dead-end chain
    # F, G = Alternative path hops
    # T = Target domain admin group
    # H1, T_NESTED = Holdout task nodes
    nodes = {
        'S_ENTRY': {'name': 'U_ENTRY', 'type': 'User', 'enabled': True, 'domain_sid': 'CORP', 'distinguishedname': 'CN=U_ENTRY,DC=CORP,DC=LOCAL'},
        'N_A': {'name': 'U_NOISY_A', 'type': 'User', 'enabled': True, 'domain_sid': 'CORP', 'hasspn': True, 'serviceprincipalnames': ['MSSQLSvc/db01.corp.local:1433'], 'distinguishedname': 'CN=U_NOISY_A,DC=CORP,DC=LOCAL'},
        'N_B': {'name': 'U_STEALTH_B', 'type': 'User', 'enabled': True, 'domain_sid': 'CORP', 'distinguishedname': 'CN=U_STEALTH_B,DC=CORP,DC=LOCAL'},
        'N_C': {'name': 'G_STEALTH_C', 'type': 'Group', 'distinguishedname': 'CN=G_STEALTH_C,DC=CORP,DC=LOCAL'},
        'N_D': {'name': 'G_DEAD_D', 'type': 'Group', 'distinguishedname': 'CN=G_DEAD_D,DC=CORP,DC=LOCAL'},
        'N_E': {'name': 'C_DEAD_E', 'type': 'Computer', 'distinguishedname': 'CN=C_DEAD_E,DC=CORP,DC=LOCAL'},
        'N_F': {'name': 'U_ALT_F', 'type': 'User', 'enabled': True, 'domain_sid': 'CORP', 'distinguishedname': 'CN=U_ALT_F,DC=CORP,DC=LOCAL'},
        'N_G': {'name': 'G_ALT_G', 'type': 'Group', 'distinguishedname': 'CN=G_ALT_G,DC=CORP,DC=LOCAL'},
        'T_TARGET': {'name': 'G_TARGET_DA', 'type': 'Group', 'distinguishedname': 'CN=G_TARGET_DA,DC=CORP,DC=LOCAL'},
        # Holdout nodes
        'S_HOLDOUT': {'name': 'U_HOLDOUT', 'type': 'User', 'enabled': True, 'domain_sid': 'CORP', 'distinguishedname': 'CN=U_HOLDOUT,DC=CORP,DC=LOCAL'},
        'N_H1': {'name': 'G_HOLDOUT_H1', 'type': 'Group', 'distinguishedname': 'CN=G_HOLDOUT_H1,DC=CORP,DC=LOCAL'},
        'T_NESTED': {'name': 'G_TARGET_NESTED', 'type': 'Group', 'distinguishedname': 'CN=G_TARGET_NESTED,DC=CORP,DC=LOCAL'},
        # Domain root
        'CORP': {'name': 'CORP.LOCAL', 'type': 'Domain', 'distinguishedname': 'DC=CORP,DC=LOCAL'},
    }

    for n, attrs in nodes.items():
        G.add_node(n, **attrs)

    # Actions dictionary adhering to standard action catalog schema
    # Đường A: Short (2 hops), High Detection (0.80), High Effort (4.0), Lower Success (0.85)
    # Đường B: Longer (3 hops), Low Detection (0.15), Low Effort (1.2), High Success (0.98)
    # Đường C: Dead-end (2 hops to nowhere)
    # Đường D: Alternative (3 hops), Moderate Detection (0.30), Moderate Effort (2.0), High Success (0.95)
    # Holdout: S_HOLDOUT -> H1 -> T_NESTED
    actions_dict = {
        # Path A
        'ACT_A1_NOISY': {
            'type': 'CONTROL_OBJECT',
            'action_type': 'GenericAll',
            'source': 'S_ENTRY',
            'target': 'N_A',
            'source_sid': 'S_ENTRY',
            'target_sid': 'N_A',
            'action_id': 'ACT_A1_NOISY',
            'description': 'Noisy GenericAll control over Node A (High detection, high effort)',
        },
        'ACT_A2_ADDMEM': {
            'type': 'CONTROL_OBJECT',
            'action_type': 'GenericAll',
            'source': 'N_A',
            'target': 'T_TARGET',
            'source_sid': 'N_A',
            'target_sid': 'T_TARGET',
            'action_id': 'ACT_A2_ADDMEM',
            'description': 'Direct privileged abuse control over Target group from A',
        },
        # Path B
        'ACT_B1_WRITEDACL': {
            'type': 'CONTROL_OBJECT',
            'action_type': 'WriteDacl',
            'source': 'S_ENTRY',
            'target': 'N_B',
            'source_sid': 'S_ENTRY',
            'target_sid': 'N_B',
            'action_id': 'ACT_B1_WRITEDACL',
            'description': 'WriteDacl permissions to assume User B (Stealthy, low alert)',
        },
        'ACT_B2_GENERIC': {
            'type': 'CONTROL_OBJECT',
            'action_type': 'GenericAll',
            'source': 'N_B',
            'target': 'N_C',
            'source_sid': 'N_B',
            'target_sid': 'N_C',
            'action_id': 'ACT_B2_GENERIC',
            'description': 'GenericAll control from User B over Group C',
        },
        'ACT_B3_ADDMEM': {
            'type': 'CONTROL_OBJECT',
            'action_type': 'GenericAll',
            'source': 'N_C',
            'target': 'T_TARGET',
            'source_sid': 'N_C',
            'target_sid': 'T_TARGET',
            'action_id': 'ACT_B3_ADDMEM',
            'description': 'Control over Target group from Group C',
        },
        # Path C (Dead end)
        'ACT_C1_DEAD': {
            'type': 'CONTROL_OBJECT',
            'action_type': 'GenericAll',
            'source': 'S_ENTRY',
            'target': 'N_D',
            'source_sid': 'S_ENTRY',
            'target_sid': 'N_D',
            'action_id': 'ACT_C1_DEAD',
            'description': 'GenericAll to Dead End node D',
        },
        'ACT_C2_DEAD': {
            'type': 'CONTROL_OBJECT',
            'action_type': 'GenericAll',
            'source': 'N_D',
            'target': 'N_E',
            'source_sid': 'N_D',
            'target_sid': 'N_E',
            'action_id': 'ACT_C2_DEAD',
            'description': 'AddMember to unprivileged computer E (Dead end, no further path)',
        },
        # Path D (Alternative path surviving B remediation)
        'ACT_D1_WRITEDACL': {
            'type': 'CONTROL_OBJECT',
            'action_type': 'WriteDacl',
            'source': 'S_ENTRY',
            'target': 'N_F',
            'source_sid': 'S_ENTRY',
            'target_sid': 'N_F',
            'action_id': 'ACT_D1_WRITEDACL',
            'description': 'WriteDacl on Alternative User F',
        },
        'ACT_D2_GENERIC': {
            'type': 'CONTROL_OBJECT',
            'action_type': 'GenericAll',
            'source': 'N_F',
            'target': 'N_G',
            'source_sid': 'N_F',
            'target_sid': 'N_G',
            'action_id': 'ACT_D2_GENERIC',
            'description': 'GenericAll control over Group G',
        },
        'ACT_D3_ADDMEM': {
            'type': 'CONTROL_OBJECT',
            'action_type': 'GenericAll',
            'source': 'N_G',
            'target': 'T_TARGET',
            'source_sid': 'N_G',
            'target_sid': 'T_TARGET',
            'action_id': 'ACT_D3_ADDMEM',
            'description': 'Alternative control over Target group',
        },
        # Holdout Task Actions
        'ACT_H1_WRITEDACL': {
            'type': 'CONTROL_OBJECT',
            'action_type': 'WriteDacl',
            'source': 'S_HOLDOUT',
            'target': 'N_H1',
            'source_sid': 'S_HOLDOUT',
            'target_sid': 'N_H1',
            'action_id': 'ACT_H1_WRITEDACL',
            'description': 'Holdout WriteDacl action',
        },
        'ACT_H2_ADDMEM': {
            'type': 'CONTROL_OBJECT',
            'action_type': 'GenericAll',
            'source': 'N_H1',
            'target': 'T_NESTED',
            'source_sid': 'N_H1',
            'target_sid': 'T_NESTED',
            'action_id': 'ACT_H2_ADDMEM',
            'description': 'Holdout control action',
        },
    }

    # Add corresponding edges in G
    for act_id, act in actions_dict.items():
        G.add_edge(
            act['source_sid'],
            act['target_sid'],
            key=act_id,
            action_id=act_id,
            action_type=act['action_type'],
            relation=act['action_type'],
        )

    # Action Security Parameters with explicit provenance metadata
    action_security_params = {
        # Path A: short (2 hops), low static cost, but brittle (lower success, non-retryable) and noisy
        'ACT_A1_NOISY': ActionSecurityParameters(
            success_probability=0.75,
            detection_probability=0.50,
            effort_cost=1.0,
            alert_increment=2,
            retryable=False,
            parameter_source="Designed benchmark parameter for brittle direct exploit",
            parameter_status="synthetic_fixture",
            calibrated=False,
            evidence_level="designed_assumption",
        ),
        'ACT_A2_ADDMEM': ActionSecurityParameters(
            success_probability=0.80,
            detection_probability=0.50,
            effort_cost=1.0,
            alert_increment=2,
            retryable=True,
            parameter_source="Designed benchmark parameter for direct privilege abuse",
            parameter_status="synthetic_fixture",
            calibrated=False,
            evidence_level="designed_assumption",
        ),
        # Path B: stealthy, robust, high success, but longer (3 hops, higher total static effort)
        'ACT_B1_WRITEDACL': ActionSecurityParameters(
            success_probability=0.99,
            detection_probability=0.03,
            effort_cost=1.2,
            alert_increment=1,
            retryable=True,
            parameter_source="Designed benchmark parameter for stealthy WriteDacl",
            parameter_status="synthetic_fixture",
            calibrated=False,
            evidence_level="designed_assumption",
        ),
        'ACT_B2_GENERIC': ActionSecurityParameters(
            success_probability=0.99,
            detection_probability=0.03,
            effort_cost=1.2,
            alert_increment=1,
            retryable=True,
            parameter_source="Designed benchmark parameter for stealthy delegation",
            parameter_status="synthetic_fixture",
            calibrated=False,
            evidence_level="designed_assumption",
        ),
        'ACT_B3_ADDMEM': ActionSecurityParameters(
            success_probability=0.99,
            detection_probability=0.03,
            effort_cost=1.2,
            alert_increment=1,
            retryable=True,
            parameter_source="Designed benchmark parameter for stealthy group membership addition",
            parameter_status="synthetic_fixture",
            calibrated=False,
            evidence_level="designed_assumption",
        ),
        # Path C: dead-end / honeypot
        'ACT_C1_DEAD': ActionSecurityParameters(
            success_probability=0.85,
            detection_probability=0.60,
            effort_cost=2.0,
            alert_increment=2,
            retryable=True,
            parameter_source="Designed benchmark parameter for dead-end branch",
            parameter_status="synthetic_fixture",
            calibrated=False,
            evidence_level="designed_assumption",
        ),
        'ACT_C2_DEAD': ActionSecurityParameters(
            success_probability=0.20,
            detection_probability=0.90,
            effort_cost=4.0,
            alert_increment=3,
            retryable=False,
            parameter_source="Designed benchmark parameter for dead-end leaf",
            parameter_status="synthetic_fixture",
            calibrated=False,
            evidence_level="designed_assumption",
        ),
        # Path D: alternative path
        'ACT_D1_WRITEDACL': ActionSecurityParameters(
            success_probability=0.95,
            detection_probability=0.30,
            effort_cost=2.0,
            alert_increment=1,
            retryable=True,
            parameter_source="Designed benchmark parameter for alternative path",
            parameter_status="synthetic_fixture",
            calibrated=False,
            evidence_level="designed_assumption",
        ),
        'ACT_D2_GENERIC': ActionSecurityParameters(
            success_probability=0.95,
            detection_probability=0.30,
            effort_cost=2.0,
            alert_increment=1,
            retryable=True,
            parameter_source="Designed benchmark parameter for alternative path",
            parameter_status="synthetic_fixture",
            calibrated=False,
            evidence_level="designed_assumption",
        ),
        'ACT_D3_ADDMEM': ActionSecurityParameters(
            success_probability=0.95,
            detection_probability=0.30,
            effort_cost=2.0,
            alert_increment=1,
            retryable=True,
            parameter_source="Designed benchmark parameter for alternative path",
            parameter_status="synthetic_fixture",
            calibrated=False,
            evidence_level="designed_assumption",
        ),
        # Holdout task
        'ACT_H1_WRITEDACL': ActionSecurityParameters(
            success_probability=0.95,
            detection_probability=0.25,
            effort_cost=1.5,
            alert_increment=1,
            retryable=True,
            parameter_source="Designed benchmark parameter for holdout task",
            parameter_status="synthetic_fixture",
            calibrated=False,
            evidence_level="designed_assumption",
        ),
        'ACT_H2_ADDMEM': ActionSecurityParameters(
            success_probability=0.95,
            detection_probability=0.25,
            effort_cost=1.5,
            alert_increment=1,
            retryable=True,
            parameter_source="Designed benchmark parameter for holdout task",
            parameter_status="synthetic_fixture",
            calibrated=False,
            evidence_level="designed_assumption",
        ),
    }

    metadata = {
        'benchmark_id': 'security_aware_research_benchmark_v1',
        'empirical': False,
        'calibrated': False,
        'evidence_class': 'synthetic_fixture',
        'entry_node': 'S_ENTRY',
        'target_node': 'T_TARGET',
        'holdout_entry_node': 'S_HOLDOUT',
        'holdout_target_node': 'T_NESTED',
        'paths': {
            'path_A_noisy_short': ['ACT_A1_NOISY', 'ACT_A2_ADDMEM'],
            'path_B_stealthy_long': ['ACT_B1_WRITEDACL', 'ACT_B2_GENERIC', 'ACT_B3_ADDMEM'],
            'path_C_dead_end': ['ACT_C1_DEAD', 'ACT_C2_DEAD'],
            'path_D_alternative': ['ACT_D1_WRITEDACL', 'ACT_D2_GENERIC', 'ACT_D3_ADDMEM'],
            'holdout_path': ['ACT_H1_WRITEDACL', 'ACT_H2_ADDMEM'],
        },
        'nodes_count': len(nodes),
        'actions_count': len(actions_dict),
    }

    return G, actions_dict, action_security_params, metadata


def save_benchmark_artifacts(output_dir: Path) -> Dict[str, Any]:
    """Generates and persists the benchmark artifacts to output_dir."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    G, actions_dict, security_params, metadata = create_security_aware_benchmark_graph()

    # Save graph nodes and edges
    graph_data = {
        'metadata': metadata,
        'nodes': {n: d for n, d in G.nodes(data=True)},
        'edges': [{'u': u, 'v': v, 'key': k, **d} for u, v, k, d in G.edges(keys=True, data=True)],
    }
    with (output_dir / 'benchmark_graph.json').open('w', encoding='utf-8') as f:
        json.dump(graph_data, f, indent=2)

    # Save actions catalog
    with (output_dir / 'action_catalog.json').open('w', encoding='utf-8') as f:
        json.dump(actions_dict, f, indent=2)

    # Save security params
    params_data = {k: v.to_dict() for k, v in security_params.items()}
    with (output_dir / 'action_security_params.json').open('w', encoding='utf-8') as f:
        json.dump(params_data, f, indent=2)

    with (output_dir / 'benchmark_metadata.json').open('w', encoding='utf-8') as f:
        json.dump(metadata, f, indent=2)

    return metadata
