"""Benchmark families supporting comparative evaluation where learning matters (Section 9).

Families:
1. static_deterministic: Historical regression baseline (Path A noisy, Path B stealthy, Path C dead-end, Path D alt).
2. dynamic_recourse_failure: Action failure requires dynamic branch switching / closed-loop recourse.
3. deceptive_honey_branch: Low initial detection lures greedy heuristic into a severe detection trap/exhaustion.
4. shared_permission_bottleneck: Multi-path topology converging on a critical bridge permission for choke-point benchmarking.
"""
import copy
import random
from typing import Dict, Any, Tuple
import networkx as nx

from rladpath.risk_profiles import ActionSecurityParameters
from rladpath.benchmark.security_aware_benchmark import create_security_aware_benchmark_graph


def create_benchmark_family(
    family_name: str,
    seed: int = 42,
    **kwargs
) -> Tuple[nx.MultiDiGraph, Dict[str, Any], Dict[str, ActionSecurityParameters], Dict[str, Any]]:
    """Factory creating versioned benchmark instances across distinct problem families."""
    rng = random.Random(seed)

    if family_name == 'static_deterministic':
        G, actions, params, meta = create_security_aware_benchmark_graph()
        meta['family'] = 'static_deterministic'
        meta['seed'] = seed
        return G, actions, params, meta

    elif family_name == 'deceptive_honey_branch':
        # Topology:
        # S_ENTRY -> T_TARGET (ACT_HONEY: 1-hop decoy with 0.5 effort, but alert=+10 and detection=0.99)
        # S_ENTRY -> N_SAFE_1 -> T_TARGET (ACT_SAFE_1, ACT_SAFE_2: 2-hop stealth path with 1.0 effort, 0 alert, 0.05 detection)
        G = nx.MultiDiGraph(
            action_model_version='a3-capabilities-v2',
            benchmark_name='deceptive_honey_branch',
            family='deceptive_honey_branch',
            empirical=False,
            synthetic_fixture=True,
            seed=seed,
        )
        nodes = {
            'S_ENTRY': {'name': 'U_ENTRY', 'type': 'User', 'enabled': True},
            'N_SAFE_1': {'name': 'U_SAFE_1', 'type': 'User', 'enabled': True},
            'T_TARGET': {'name': 'G_TARGET_DA', 'type': 'Group'},
        }
        for n, attrs in nodes.items():
            G.add_node(n, **attrs)

        actions_dict = {
            'ACT_HONEY': {
                'id': 'ACT_HONEY',
                'type': 'CONTROL_OBJECT',
                'action_type': 'GenericAll',
                'source': 'S_ENTRY',
                'target': 'T_TARGET',
                'source_sid': 'S_ENTRY',
                'target_sid': 'T_TARGET',
                'description': '1-hop honeypot decoy path (cheap effort 0.5, but alert=+10 and high detection)',
            },
            'ACT_SAFE_1': {
                'id': 'ACT_SAFE_1',
                'type': 'CONTROL_OBJECT',
                'action_type': 'WriteDacl',
                'source': 'S_ENTRY',
                'target': 'N_SAFE_1',
                'source_sid': 'S_ENTRY',
                'target_sid': 'N_SAFE_1',
                'description': 'Stealth path hop 1 (effort 1.0, 0 alert, 0.05 detection)',
            },
            'ACT_SAFE_2': {
                'id': 'ACT_SAFE_2',
                'type': 'CONTROL_OBJECT',
                'action_type': 'GenericAll',
                'source': 'N_SAFE_1',
                'target': 'T_TARGET',
                'source_sid': 'N_SAFE_1',
                'target_sid': 'T_TARGET',
                'description': 'Stealth path hop 2 to target',
            },
        }

        for act_id, act in actions_dict.items():
            G.add_edge(act['source_sid'], act['target_sid'], key=act_id, action_id=act_id,
                       action_type=act['action_type'], relation=act['action_type'])

        params = {
            'ACT_HONEY': ActionSecurityParameters(
                success_probability=1.0,
                detection_probability=0.99,  # Severe trap
                effort_cost=0.5,             # Looks cheaper to Dijkstra (0.5 < 2.0)
                alert_increment=10,          # Exhausts risk budget
                retryable=False,
                parameter_source="Designed honeypot decoy parameter",
                parameter_status="synthetic_fixture",
                calibrated=False,
                evidence_level="designed_assumption",
            ),
            'ACT_SAFE_1': ActionSecurityParameters(
                success_probability=0.99,
                detection_probability=0.05,
                effort_cost=1.0,
                alert_increment=0,
                retryable=True,
                parameter_source="Designed stealth path hop 1",
                parameter_status="synthetic_fixture",
                calibrated=False,
                evidence_level="designed_assumption",
            ),
            'ACT_SAFE_2': ActionSecurityParameters(
                success_probability=0.99,
                detection_probability=0.05,
                effort_cost=1.0,
                alert_increment=0,
                retryable=True,
                parameter_source="Designed stealth path hop 2",
                parameter_status="synthetic_fixture",
                calibrated=False,
                evidence_level="designed_assumption",
            ),
        }

        meta = {
            'benchmark_id': f'deceptive_honey_branch_seed_{seed}',
            'family': 'deceptive_honey_branch',
            'entry_node': 'S_ENTRY',
            'target_node': 'T_TARGET',
            'recommended_risk_profile': 'strict_risk_budget',
            'seed': seed,
            'paths': {
                'honeypot_trap': ['ACT_HONEY'],
                'stealth_path': ['ACT_SAFE_1', 'ACT_SAFE_2'],
            },
        }
        return G, actions_dict, params, meta

    elif family_name == 'dynamic_recourse_failure':
        # Topology:
        # S_ENTRY -> N_BRITTLE (Path A: Fast, but 40% non-retryable failure) -> T_TARGET
        # S_ENTRY -> N_RECOURSE_1 -> N_RECOURSE_2 -> T_TARGET (Path B: Robust backup recourse)
        G = nx.MultiDiGraph(
            action_model_version='a3-capabilities-v2',
            benchmark_name='dynamic_recourse_failure',
            family='dynamic_recourse_failure',
            empirical=False,
            synthetic_fixture=True,
            seed=seed,
        )
        nodes = {
            'S_ENTRY': {'name': 'U_ENTRY', 'type': 'User', 'enabled': True},
            'N_BRITTLE': {'name': 'U_BRITTLE', 'type': 'User', 'enabled': True},
            'N_RECOURSE_1': {'name': 'U_REC_1', 'type': 'User', 'enabled': True},
            'N_RECOURSE_2': {'name': 'G_REC_2', 'type': 'Group'},
            'T_TARGET': {'name': 'G_TARGET_DA', 'type': 'Group'},
        }
        for n, attrs in nodes.items():
            G.add_node(n, **attrs)

        actions_dict = {
            'ACT_BRITTLE_1': {
                'type': 'CONTROL_OBJECT',
                'action_type': 'GenericAll',
                'source': 'S_ENTRY',
                'target': 'N_BRITTLE',
                'source_sid': 'S_ENTRY',
                'target_sid': 'N_BRITTLE',
                'action_id': 'ACT_BRITTLE_1',
                'description': 'Brittle high-reward direct path with non-zero failure',
            },
            'ACT_BRITTLE_2': {
                'type': 'CONTROL_OBJECT',
                'action_type': 'GenericAll',
                'source': 'N_BRITTLE',
                'target': 'T_TARGET',
                'source_sid': 'N_BRITTLE',
                'target_sid': 'T_TARGET',
                'action_id': 'ACT_BRITTLE_2',
                'description': 'Direct step to target',
            },
            'ACT_REC_1': {
                'type': 'CONTROL_OBJECT',
                'action_type': 'WriteDacl',
                'source': 'S_ENTRY',
                'target': 'N_RECOURSE_1',
                'source_sid': 'S_ENTRY',
                'target_sid': 'N_RECOURSE_1',
                'action_id': 'ACT_REC_1',
                'description': 'Recourse branch hop 1',
            },
            'ACT_REC_2': {
                'type': 'CONTROL_OBJECT',
                'action_type': 'GenericAll',
                'source': 'N_RECOURSE_1',
                'target': 'N_RECOURSE_2',
                'source_sid': 'N_RECOURSE_1',
                'target_sid': 'N_RECOURSE_2',
                'action_id': 'ACT_REC_2',
                'description': 'Recourse branch hop 2',
            },
            'ACT_REC_3': {
                'type': 'CONTROL_OBJECT',
                'action_type': 'GenericAll',
                'source': 'N_RECOURSE_2',
                'target': 'T_TARGET',
                'source_sid': 'N_RECOURSE_2',
                'target_sid': 'T_TARGET',
                'action_id': 'ACT_REC_3',
                'description': 'Recourse branch hop 3 to target',
            },
        }

        for act_id, act in actions_dict.items():
            G.add_edge(act['source_sid'], act['target_sid'], key=act_id, action_id=act_id,
                       action_type=act['action_type'], relation=act['action_type'])

        params = {
            'ACT_BRITTLE_1': ActionSecurityParameters(
                success_probability=0.60,
                detection_probability=0.10,
                effort_cost=0.5,
                alert_increment=1,
                retryable=False,  # If failed, agent cannot retry; must dynamically switch to recourse
                parameter_source="Designed benchmark parameter for brittle path",
                parameter_status="synthetic_fixture",
                calibrated=False,
                evidence_level="designed_assumption",
            ),
            'ACT_BRITTLE_2': ActionSecurityParameters(
                success_probability=0.99,
                detection_probability=0.10,
                effort_cost=0.5,
                alert_increment=1,
                retryable=True,
                parameter_source="Designed benchmark parameter for brittle path step 2",
                parameter_status="synthetic_fixture",
                calibrated=False,
                evidence_level="designed_assumption",
            ),
            'ACT_REC_1': ActionSecurityParameters(
                success_probability=0.99,
                detection_probability=0.05,
                effort_cost=1.0,
                alert_increment=1,
                retryable=True,
                parameter_source="Designed benchmark parameter for recourse hop 1",
                parameter_status="synthetic_fixture",
                calibrated=False,
                evidence_level="designed_assumption",
            ),
            'ACT_REC_2': ActionSecurityParameters(
                success_probability=0.99,
                detection_probability=0.05,
                effort_cost=1.0,
                alert_increment=1,
                retryable=True,
                parameter_source="Designed benchmark parameter for recourse hop 2",
                parameter_status="synthetic_fixture",
                calibrated=False,
                evidence_level="designed_assumption",
            ),
            'ACT_REC_3': ActionSecurityParameters(
                success_probability=0.99,
                detection_probability=0.05,
                effort_cost=1.0,
                alert_increment=1,
                retryable=True,
                parameter_source="Designed benchmark parameter for recourse hop 3",
                parameter_status="synthetic_fixture",
                calibrated=False,
                evidence_level="designed_assumption",
            ),
        }

        meta = {
            'benchmark_id': f'dynamic_recourse_seed_{seed}',
            'family': 'dynamic_recourse_failure',
            'entry_node': 'S_ENTRY',
            'target_node': 'T_TARGET',
            'seed': seed,
            'paths': {
                'brittle_path': ['ACT_BRITTLE_1', 'ACT_BRITTLE_2'],
                'recourse_path': ['ACT_REC_1', 'ACT_REC_2', 'ACT_REC_3'],
            },
        }
        return G, actions_dict, params, meta

    elif family_name == 'shared_permission_bottleneck':
        # Topology:
        # Multiple entry/paths converging on a single bottleneck permission:
        # Path 1: S_ENTRY -> N_BRANCH_1 -> G_BOTTLENECK -> T_TARGET
        # Path 2: S_ENTRY -> N_BRANCH_2 -> G_BOTTLENECK -> T_TARGET
        # G_BOTTLENECK -> T_TARGET is the single true choke point permission.
        G = nx.MultiDiGraph(
            action_model_version='a3-capabilities-v2',
            benchmark_name='shared_permission_bottleneck',
            family='shared_permission_bottleneck',
            empirical=False,
            synthetic_fixture=True,
            seed=seed,
        )
        nodes = {
            'S_ENTRY': {'name': 'U_ENTRY', 'type': 'User', 'enabled': True},
            'N_BRANCH_1': {'name': 'U_BRANCH_1', 'type': 'User', 'enabled': True},
            'N_BRANCH_2': {'name': 'U_BRANCH_2', 'type': 'User', 'enabled': True},
            'G_BOTTLENECK': {'name': 'G_BOTTLENECK', 'type': 'Group'},
            'T_TARGET': {'name': 'G_TARGET_DA', 'type': 'Group'},
        }
        for n, attrs in nodes.items():
            G.add_node(n, **attrs)

        actions_dict = {
            'ACT_B1_GEN': {
                'type': 'CONTROL_OBJECT',
                'action_type': 'GenericAll',
                'source': 'S_ENTRY',
                'target': 'N_BRANCH_1',
                'source_sid': 'S_ENTRY',
                'target_sid': 'N_BRANCH_1',
                'action_id': 'ACT_B1_GEN',
                'description': 'Branch 1 access',
            },
            'ACT_B1_TO_BOTTLENECK': {
                'type': 'CONTROL_OBJECT',
                'action_type': 'GenericAll',
                'source': 'N_BRANCH_1',
                'target': 'G_BOTTLENECK',
                'source_sid': 'N_BRANCH_1',
                'target_sid': 'G_BOTTLENECK',
                'action_id': 'ACT_B1_TO_BOTTLENECK',
                'description': 'Branch 1 to bottleneck',
            },
            'ACT_B2_GEN': {
                'type': 'CONTROL_OBJECT',
                'action_type': 'WriteDacl',
                'source': 'S_ENTRY',
                'target': 'N_BRANCH_2',
                'source_sid': 'S_ENTRY',
                'target_sid': 'N_BRANCH_2',
                'action_id': 'ACT_B2_GEN',
                'description': 'Branch 2 access',
            },
            'ACT_B2_TO_BOTTLENECK': {
                'type': 'CONTROL_OBJECT',
                'action_type': 'GenericAll',
                'source': 'N_BRANCH_2',
                'target': 'G_BOTTLENECK',
                'source_sid': 'N_BRANCH_2',
                'target_sid': 'G_BOTTLENECK',
                'action_id': 'ACT_B2_TO_BOTTLENECK',
                'description': 'Branch 2 to bottleneck',
            },
            'ACT_CHOKE_POINT': {
                'type': 'CONTROL_OBJECT',
                'action_type': 'GenericAll',
                'source': 'G_BOTTLENECK',
                'target': 'T_TARGET',
                'source_sid': 'G_BOTTLENECK',
                'target_sid': 'T_TARGET',
                'action_id': 'ACT_CHOKE_POINT',
                'description': 'Bottleneck bridge permission controlling Target group',
            },
        }

        for act_id, act in actions_dict.items():
            G.add_edge(act['source_sid'], act['target_sid'], key=act_id, action_id=act_id,
                       action_type=act['action_type'], relation=act['action_type'])

        params = {
            aid: ActionSecurityParameters(
                success_probability=0.98,
                detection_probability=0.10,
                effort_cost=1.0,
                alert_increment=1,
                retryable=True,
                parameter_source="Designed benchmark parameter for shared bottleneck topology",
                parameter_status="synthetic_fixture",
                calibrated=False,
                evidence_level="designed_assumption",
            )
            for aid in actions_dict
        }

        meta = {
            'benchmark_id': f'shared_permission_bottleneck_seed_{seed}',
            'family': 'shared_permission_bottleneck',
            'entry_node': 'S_ENTRY',
            'target_node': 'T_TARGET',
            'true_choke_point_permission': 'ACT_CHOKE_POINT',
            'seed': seed,
        }
        return G, actions_dict, params, meta

    else:
        raise ValueError(f"Unknown benchmark family: {family_name}")
