"""Fair multi-policy evaluator producing separated metric columns.

Every policy is evaluated through the SAME SecurityAwareEnv.sampled_transition,
the SAME evaluation seeds, the SAME R3 reward, gamma, horizon, and RNG protocol.

Output metrics per method:
    expected_path_score            — deterministic expected-transition score (planners only)
    sampled_mean_return            — mean undiscounted return across N sampled rollouts
    discounted_sampled_mean_return — mean γ-discounted return across N sampled rollouts
    success_rate                   — fraction of rollouts reaching goal
    detection_rate                 — fraction of rollouts with ≥1 detection
    terminal_failure_rate          — fraction of rollouts terminating without goal
    mean_successful_path_length    — mean step count of successful rollouts
    replay_validity                — fraction of traces passing independent replay
"""
from __future__ import annotations

import math
import statistics
from typing import Any, Dict, List, Optional

from rladpath.env.security_aware_env import SecurityAwareEnv
from rladpath.policies.baseline_policies import (
    BasePolicy,
    evaluate_policy_stochastic,
    replay_stochastic_trace,
)
from rladpath.training.r3_analysis import _score_expected_path
from rladpath.planning import plan, replay


def _planner_expected_score(env: SecurityAwareEnv, algorithm: str, max_states: int, max_seconds: float, gamma: float) -> Optional[Dict[str, Any]]:
    """Compute deterministic expected-path score for a planner (BFS or Dijkstra)."""
    costs = None
    if algorithm == 'dijkstra':
        costs = {
            'version': 'r3-declared-effort-v1',
            'units': 'designed ordinal effort',
            'by_action': {
                action_id: env.get_action_params(action_id).effort_cost
                for action_id in env.action_ids
            },
        }
    result = plan(
        env.base_env, algorithm=algorithm, cost_config=costs,
        max_states=max_states, max_seconds=max_seconds,
    )
    if result['status'] != 'found':
        return None
    validation = replay(env.base_env, result['path'])
    if not validation['success']:
        return None
    return _score_expected_path(env, result['path'], gamma)


def evaluate_policy_fair(
    env: SecurityAwareEnv,
    policy: BasePolicy,
    evaluation_seeds: List[int],
    *,
    rng_protocol: str = 'split-v1',
    gamma: float = 0.9,
    expected_path_score: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Evaluate one policy and produce the standardised separated metric dict.

    ``expected_path_score`` should be supplied only for deterministic planners;
    it is NOT mixed with sampled metrics in comparison tables.
    """
    result = evaluate_policy_stochastic(
        env, policy, evaluation_seeds,
        rng_protocol=rng_protocol, gamma=gamma,
    )

    # Independent replay verification
    replay_rows = [replay_stochastic_trace(env, trace) for trace in result['traces']]
    replay_valid_count = sum(1 for row in replay_rows if row['trace_valid'])
    replay_validity = replay_valid_count / len(replay_rows) if replay_rows else 0.0

    # Separated metrics
    n = result['episodes_evaluated']
    successful_lengths = [
        length for length, success in zip(result['path_lengths'], result['successes']) if success
    ]
    failed_count = sum(1 for s in result['successes'] if not s)

    metrics = {
        # Research detail — NOT used in primary comparison table
        'expected_path_score': expected_path_score.get('discounted_return') if expected_path_score else None,
        'expected_path_score_detail': expected_path_score,

        # Primary comparison metric
        'sampled_mean_return': result['mean_return'],
        'sampled_return_std': statistics.stdev(result['returns']) if n > 1 else 0.0,
        'sampled_returns': result['returns'],

        # Secondary metrics
        'discounted_sampled_mean_return': statistics.mean(result['discounted_returns']) if n else 0.0,
        'success_rate': result['success_rate'],
        'detection_rate': result['detection_rate'],
        'terminal_failure_rate': failed_count / n if n else 0.0,
        'mean_path_length': result.get('mean_path_length', statistics.mean(result['path_lengths']) if result.get('path_lengths') else 0.0),
        'mean_successful_path_length': statistics.mean(successful_lengths) if successful_lengths else None,
        'path_lengths': result.get('path_lengths', []),

        # Integrity
        'replay_validity': replay_validity,

        # Attribution
        'q_table_hit_rate': result['q_table_hit_rate'],
        'fallback_rate': result['fallback_rate'],

        # Pass-through for downstream
        'traces': result['traces'],
        'paths': result['paths'],
        'successes': result['successes'],
        'returns': result['returns'],
        'discounted_returns': result['discounted_returns'],
        'evaluation_seed_count': n,
        'replay_rows': replay_rows,
    }
    return metrics


def evaluate_all_policies(
    env: SecurityAwareEnv,
    policies: Dict[str, BasePolicy],
    evaluation_seeds: List[int],
    *,
    rng_protocol: str = 'split-v1',
    gamma: float = 0.9,
    max_states: int = 5000,
    planner_seconds: float = 2.0,
) -> Dict[str, Dict[str, Any]]:
    """Evaluate every policy on the same env/seeds/reward and return separated metrics.

    The keys of ``policies`` are method names (e.g. 'q_learning', 'bfs', 'random').
    """
    # Pre-compute expected path scores for planners
    bfs_score = _planner_expected_score(env, 'bfs', max_states, planner_seconds, gamma)
    dijkstra_score = _planner_expected_score(env, 'dijkstra', max_states, planner_seconds, gamma)

    planner_scores = {
        'bfs': bfs_score,
        'dijkstra_effort': dijkstra_score,
    }

    results = {}
    for name, policy in policies.items():
        eps = planner_scores.get(name)
        metrics = evaluate_policy_fair(
            env, policy, evaluation_seeds,
            rng_protocol=rng_protocol, gamma=gamma,
            expected_path_score=eps,
        )
        metrics['method'] = name
        metrics['policy_name'] = policy.name
        results[name] = metrics

    return results
