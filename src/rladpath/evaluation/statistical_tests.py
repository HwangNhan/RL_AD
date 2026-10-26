"""Paired difference, bootstrap CI95, and win/tie/loss statistics.

All comparisons use per-seed paired differences to control for seed-level variance.
"""
from __future__ import annotations

import math
import random
import statistics
from typing import Any, Dict, List, Tuple


def paired_differences(returns_a: List[float], returns_b: List[float]) -> List[float]:
    """Compute per-seed paired difference a[i] - b[i]."""
    if len(returns_a) != len(returns_b):
        raise ValueError(f'Return lists must have same length: {len(returns_a)} vs {len(returns_b)}')
    return [a - b for a, b in zip(returns_a, returns_b)]


def bootstrap_ci95(
    differences: List[float],
    *,
    n_bootstrap: int = 10_000,
    seed: int = 42,
) -> Dict[str, Any]:
    """Non-parametric bootstrap 95% confidence interval for the mean of differences.

    Returns dict with keys: mean, ci95_lower, ci95_upper, n_bootstrap, positive.
    """
    if not differences:
        raise ValueError('Cannot compute CI on empty differences')

    rng = random.Random(seed)
    n = len(differences)
    means = []
    for _ in range(n_bootstrap):
        sample = [rng.choice(differences) for _ in range(n)]
        means.append(math.fsum(sample) / n)

    means.sort()
    lower_idx = int(0.025 * n_bootstrap)
    upper_idx = int(0.975 * n_bootstrap) - 1
    mean_diff = math.fsum(differences) / n

    ci_lower = means[lower_idx]
    ci_upper = means[upper_idx]

    return {
        'mean': mean_diff,
        'ci95_lower': ci_lower,
        'ci95_upper': ci_upper,
        'n_bootstrap': n_bootstrap,
        'positive': ci_lower > 0,
    }


def win_tie_loss(returns_a: List[float], returns_b: List[float], *, tolerance: float = 1e-9) -> Dict[str, int]:
    """Count per-seed win/tie/loss for method A vs method B."""
    if len(returns_a) != len(returns_b):
        raise ValueError('Return lists must have same length')
    wins = ties = losses = 0
    for a, b in zip(returns_a, returns_b):
        diff = a - b
        if diff > tolerance:
            wins += 1
        elif diff < -tolerance:
            losses += 1
        else:
            ties += 1
    return {'win': wins, 'tie': ties, 'loss': losses}


def superiority_test(
    ql_returns: List[float],
    baseline_returns: Dict[str, List[float]],
    *,
    n_bootstrap: int = 10_000,
    bootstrap_seed: int = 42,
    tolerance: float = 1e-9,
) -> Dict[str, Any]:
    """Full superiority test: QL vs every baseline.

    Returns a dict with per-baseline paired stats and an overall verdict.
    """
    baselines = {}
    all_beaten = True
    strongest_baseline_name = None
    strongest_baseline_mean = -math.inf

    for name, bl_returns in baseline_returns.items():
        diffs = paired_differences(ql_returns, bl_returns)
        ci = bootstrap_ci95(diffs, n_bootstrap=n_bootstrap, seed=bootstrap_seed)
        wtl = win_tie_loss(ql_returns, bl_returns, tolerance=tolerance)
        bl_mean = math.fsum(bl_returns) / len(bl_returns) if bl_returns else 0.0
        ql_mean = math.fsum(ql_returns) / len(ql_returns) if ql_returns else 0.0

        beaten = ql_mean > bl_mean
        if not beaten:
            all_beaten = False

        if bl_mean > strongest_baseline_mean:
            strongest_baseline_mean = bl_mean
            strongest_baseline_name = name

        baselines[name] = {
            'baseline_mean': bl_mean,
            'ql_mean': ql_mean,
            'mean_diff': ci['mean'],
            'ci95_lower': ci['ci95_lower'],
            'ci95_upper': ci['ci95_upper'],
            'ci95_positive': ci['positive'],
            'win': wtl['win'],
            'tie': wtl['tie'],
            'loss': wtl['loss'],
            'win_gt_loss': wtl['win'] > wtl['loss'],
            'beaten': beaten,
        }

    # Strongest baseline analysis
    strongest = baselines.get(strongest_baseline_name, {})
    ci95_lower_positive = strongest.get('ci95_positive', False)
    win_exceeds_loss = strongest.get('win_gt_loss', False)

    return {
        'baselines': baselines,
        'strongest_baseline': strongest_baseline_name,
        'all_baselines_beaten': all_beaten,
        'ci95_lower_bound_positive': ci95_lower_positive,
        'win_gt_loss': win_exceeds_loss,
    }


def hierarchical_bootstrap_ci95(
    model_eval_matrix: Dict[int, List[float]],
    baseline_returns: List[float],
    *,
    n_bootstrap: int = 2_000,
    seed: int = 42,
) -> Dict[str, Any]:
    """Hierarchical two-level bootstrap for paired (QL - Baseline) return difference.

    Level 1: evaluation seed indices sampled with replacement (paired under CRN).
    Level 2: training model variability sampled with replacement.
    """
    model_seeds = list(model_eval_matrix.keys())
    M = len(model_seeds)
    S = len(baseline_returns)
    if M == 0 or S == 0:
        raise ValueError("Model matrix and baseline returns must not be empty")

    for ms, rets in model_eval_matrix.items():
        if len(rets) != S:
            raise ValueError(f"Model {ms} has {len(rets)} eval returns, expected {S}")

    rng = random.Random(seed)
    bootstrap_diffs = []
    bl_mean = math.fsum(baseline_returns) / S

    for _ in range(n_bootstrap):
        # Level 1: resample evaluation seed indices with replacement (paired CRN)
        eval_idx_sample = [rng.choice(range(S)) for _ in range(S)]
        bl_sample_mean = math.fsum(baseline_returns[i] for i in eval_idx_sample) / S

        # Level 2: sample M models with replacement
        sample_model_seeds = [rng.choice(model_seeds) for _ in range(M)]
        model_sample_means = []
        for ms in sample_model_seeds:
            rets = model_eval_matrix[ms]
            model_sample_means.append(math.fsum(rets[i] for i in eval_idx_sample) / S)

        ql_boot_mean = math.fsum(model_sample_means) / M
        diff = ql_boot_mean - bl_sample_mean
        bootstrap_diffs.append(diff)

    bootstrap_diffs.sort()
    lower_idx = int(0.025 * n_bootstrap)
    upper_idx = int(0.975 * n_bootstrap) - 1

    model_means = [math.fsum(model_eval_matrix[ms]) / S for ms in model_seeds]
    observed_ql_mean = math.fsum(model_means) / M
    observed_mean_diff = observed_ql_mean - bl_mean

    ci_lower = bootstrap_diffs[lower_idx]
    ci_upper = bootstrap_diffs[upper_idx]

    return {
        'observed_ql_mean': observed_ql_mean,
        'baseline_mean': bl_mean,
        'observed_mean_diff': observed_mean_diff,
        'ci95_lower': ci_lower,
        'ci95_upper': ci_upper,
        'ci95_positive': ci_lower > 0,
        'n_bootstrap': n_bootstrap,
    }


def compute_training_seed_stability(
    model_eval_matrix: Dict[int, List[float]],
    baseline_returns: Dict[str, List[float]],
    tolerance: float = 1e-9,
) -> Dict[str, Any]:
    """Compute Level 2 metrics across all training models:
    - mean, median, std, min, max of model returns
    - per-training-seed win/tie/loss against baselines
    - win rate across training seeds
    """
    model_seeds = list(model_eval_matrix.keys())
    M = len(model_seeds)
    S = len(next(iter(model_eval_matrix.values())))

    model_means = {ms: math.fsum(model_eval_matrix[ms]) / S for ms in model_seeds}
    mean_vals = list(model_means.values())

    stats = {
        'count': M,
        'mean': statistics.mean(mean_vals),
        'median': statistics.median(mean_vals),
        'std': statistics.stdev(mean_vals) if M > 1 else 0.0,
        'min': min(mean_vals),
        'max': max(mean_vals),
        'per_model_means': model_means,
    }

    vs_baselines = {}
    for b_name, b_rets in baseline_returns.items():
        b_mean = math.fsum(b_rets) / len(b_rets)
        wins = ties = losses = 0
        per_model_diffs = {}
        for ms, m_mean in model_means.items():
            d = m_mean - b_mean
            per_model_diffs[ms] = d
            if d > tolerance:
                wins += 1
            elif d < -tolerance:
                losses += 1
            else:
                ties += 1

        win_rate = wins / M if M else 0.0
        vs_baselines[b_name] = {
            'baseline_mean': b_mean,
            'wins': wins,
            'ties': ties,
            'losses': losses,
            'win_rate': win_rate,
            'per_model_diffs': per_model_diffs,
            'passed_80pct_gate': win_rate >= 0.80,
        }

    stats['vs_baselines'] = vs_baselines
    return stats

