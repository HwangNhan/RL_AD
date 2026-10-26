"""Fair comparison contract — replaces the single `comparison.valid` boolean.

The protocol separates four orthogonal validity claims:
    contract_valid        — all methods ran on the same dataset/entry/target/goal/horizon/reward/MDP
    outcomes_comparable   — all methods produced valid sampled rollouts and replay-verified traces
    objectives_aligned    — FALSE for BFS/Dijkstra vs Q-learning (different optimization objectives)
    superiority_claim_allowed — statistical gates passed (CI95, win>loss, success>=95%, replay=100%)

Each claim has a list of ``reason_codes`` explaining why it is true or false.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List


@dataclass
class ComparisonContract:
    """Structured fairness contract for cross-policy comparison."""

    contract_valid: bool = False
    outcomes_comparable: bool = False
    objectives_aligned: bool = False
    superiority_claim_allowed: bool = False
    reason_codes: List[str] = field(default_factory=list)

    # Provenance of the shared experimental setup
    shared_setup: Dict[str, Any] = field(default_factory=dict)
    # Scope of claims — strictly limited to synthetic benchmark
    claims_scope: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def build(
        cls,
        *,
        # Shared setup facts
        dataset_id: str,
        entry: str,
        target: str,
        goal_mode: str,
        goal_spec: Any,
        horizon: int,
        reward_profile: str,
        reward_fingerprint: str,
        transition_semantics: str,
        action_model_version: str,
        gamma: float,
        evaluation_seed_fingerprint: str,
        evaluation_seed_count: int,
        rng_protocol: str,
        # Outcome facts (per-method)
        all_methods_ran: bool,
        all_replay_valid: bool,
        all_same_seeds: bool,
        all_same_reward: bool,
        all_same_env: bool,
        # Primary comparison statistical facts (Q-learning vs BFS & Dijkstra)
        ql_success_rate: float,
        ql_replay_validity: float,
        ql_beats_bfs: Optional[bool] = None,
        ql_beats_dijkstra: Optional[bool] = None,
        ci95_vs_bfs_positive: Optional[bool] = None,
        ci95_vs_dijkstra_positive: Optional[bool] = None,
        training_seed_win_rate_vs_bfs: Optional[float] = None,
        training_seed_win_rate_vs_dijkstra: Optional[float] = None,
        # Statistical evidence defaults (fail-closed: missing evidence defaults to False/0.0)
        ql_beats_all_baselines: bool = False,
        ci95_lower_bound_positive: bool = False,
        win_gt_loss: bool = False,
        fallback_rate: float = 1.0,
        training_seed_win_rate: float = 0.0,
        hierarchical_ci95_lower_bound_positive: bool = False,
        claims_scope: Optional[Dict[str, Any]] = None,
    ) -> 'ComparisonContract':
        reasons: List[str] = []

        # Resolve primary baseline gates
        effective_beats_bfs = ql_beats_bfs if ql_beats_bfs is not None else ql_beats_all_baselines
        effective_beats_dijkstra = ql_beats_dijkstra if ql_beats_dijkstra is not None else ql_beats_all_baselines
        effective_ci_bfs = ci95_vs_bfs_positive if ci95_vs_bfs_positive is not None else (ci95_lower_bound_positive and hierarchical_ci95_lower_bound_positive)
        effective_ci_dijkstra = ci95_vs_dijkstra_positive if ci95_vs_dijkstra_positive is not None else (ci95_lower_bound_positive and hierarchical_ci95_lower_bound_positive)
        effective_win_rate_bfs = training_seed_win_rate_vs_bfs if training_seed_win_rate_vs_bfs is not None else training_seed_win_rate
        effective_win_rate_dijkstra = training_seed_win_rate_vs_dijkstra if training_seed_win_rate_vs_dijkstra is not None else training_seed_win_rate

        # --- contract_valid ---
        contract_checks = [all_same_seeds, all_same_reward, all_same_env, all_methods_ran]
        contract_valid = all(contract_checks)
        if not all_same_seeds:
            reasons.append('EVAL_SEED_MISMATCH: not all methods used same evaluation seeds')
        if not all_same_reward:
            reasons.append('REWARD_MISMATCH: not all methods scored under same R3 reward')
        if not all_same_env:
            reasons.append('ENV_MISMATCH: environment/transition semantics differ')
        if not all_methods_ran:
            reasons.append('INCOMPLETE: not all methods produced results')
        if contract_valid:
            reasons.append('CONTRACT_OK: shared dataset, seeds, reward, env confirmed')

        # --- outcomes_comparable ---
        outcomes_comparable = all_replay_valid and all_methods_ran
        if not all_replay_valid:
            reasons.append('REPLAY_INVALID: not all traces passed independent replay')
        if outcomes_comparable:
            reasons.append('OUTCOMES_OK: all methods produced replay-verified sampled returns')

        # --- objectives_aligned ---
        # By definition BFS/Dijkstra optimize different objectives than Q-learning
        objectives_aligned = False
        reasons.append('OBJECTIVES_NOT_ALIGNED: BFS=min hops, Dijkstra=min cost, QL=max expected R3 return')

        # --- superiority_claim_allowed (Primary Comparison Gate: QL vs BFS & Dijkstra) ---
        superiority_gates = [
            ql_replay_validity >= 1.0,
            ql_success_rate >= 0.95,
            effective_beats_bfs,
            effective_beats_dijkstra,
            effective_ci_bfs,
            effective_ci_dijkstra,
            win_gt_loss,
            fallback_rate < 0.50,
            effective_win_rate_bfs >= 0.80,
            effective_win_rate_dijkstra >= 0.80,
            contract_valid,
            outcomes_comparable,
        ]
        superiority_claim_allowed = all(superiority_gates)
        if ql_replay_validity < 1.0:
            reasons.append(f'REPLAY_GATE_FAIL: QL replay validity {ql_replay_validity:.4f} < 1.0')
        if ql_success_rate < 0.95:
            reasons.append(f'SUCCESS_GATE_FAIL: QL success rate {ql_success_rate:.4f} < 0.95')
        if not effective_beats_bfs:
            reasons.append('BFS_RETURN_GATE_FAIL: QL does not beat BFS on mean return')
        if not effective_beats_dijkstra:
            reasons.append('DIJKSTRA_RETURN_GATE_FAIL: QL does not beat Dijkstra on mean return')
        if not effective_ci_bfs:
            reasons.append('BFS_CI_GATE_FAIL: hierarchical CI95 lower bound vs BFS <= 0')
        if not effective_ci_dijkstra:
            reasons.append('DIJKSTRA_CI_GATE_FAIL: hierarchical CI95 lower bound vs Dijkstra <= 0')
        if not win_gt_loss:
            reasons.append('WINLOSS_GATE_FAIL: win count <= loss count')
        if effective_win_rate_bfs < 0.80:
            reasons.append(f'TRAINING_SEED_WIN_RATE_FAIL: win rate vs BFS {effective_win_rate_bfs:.2%} < 80%')
        if effective_win_rate_dijkstra < 0.80:
            reasons.append(f'DIJKSTRA_WIN_RATE_FAIL: win rate vs Dijkstra {effective_win_rate_dijkstra:.2%} < 80%')
        if fallback_rate >= 0.50:
            reasons.append(f'FALLBACK_GATE_FAIL: fallback rate {fallback_rate:.4f} >= 0.50')
        if superiority_claim_allowed:
            reasons.append('PRIMARY_COMPARISON_OK: all statistical gates passed vs BFS and Dijkstra')

        shared_setup = {
            'dataset_id': dataset_id,
            'entry': entry,
            'target': target,
            'goal_mode': goal_mode,
            'goal_spec': goal_spec,
            'horizon': horizon,
            'reward_profile': reward_profile,
            'reward_fingerprint': reward_fingerprint,
            'transition_semantics': transition_semantics,
            'action_model_version': action_model_version,
            'gamma': gamma,
            'evaluation_seed_fingerprint': evaluation_seed_fingerprint,
            'evaluation_seed_count': evaluation_seed_count,
            'rng_protocol': rng_protocol,
        }

        default_scope = {
            'claim': 'Q-learning vượt BFS và Dijkstra trên benchmark đa đường đã khóa (checkpoint_c_multi_path_v1).',
            'primary_comparison': ['q_learning', 'bfs', 'dijkstra'],
            'internal_validation': ['oracle', 'random', 'untrained_q_learning', 'estimating_replanning_dijkstra'],
            'general_superiority_claim_allowed': False,
            'a3_empirical_claim_allowed': False,
            'benchmark_type': 'synthetic_fixture',
            'calibrated': False,
            'limitations': [
                'Benchmark fixture được thiết kế để kiểm chứng khả năng học chính sách né rủi ro.',
                'Không tuyên bố thắng mọi planner trên đồ thị bất kỳ.',
                'Không tuyên bố A3 thực nghiệm chứng minh superiority.',
            ],
        }

        return cls(
            contract_valid=contract_valid,
            outcomes_comparable=outcomes_comparable,
            objectives_aligned=objectives_aligned,
            superiority_claim_allowed=superiority_claim_allowed,
            reason_codes=reasons,
            shared_setup=shared_setup,
            claims_scope=claims_scope or default_scope,
        )
