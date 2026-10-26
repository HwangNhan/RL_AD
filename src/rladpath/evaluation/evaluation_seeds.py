"""Locked evaluation seed protocol for fair cross-policy comparison.

All policies (Q-learning trained, Q-learning untrained, Random, BFS, Dijkstra-effort,
Dijkstra-risk) MUST use the same set of evaluation seeds.  Seeds are deterministically
derived from a locked base to ensure independence from training seeds.
"""
from __future__ import annotations

import hashlib
from typing import List


# Fixed base — chosen once, never changed after results are observed.
_EVAL_SEED_BASE = 7_000_000
_EVAL_SEED_STRIDE = 31  # prime stride avoids aliasing with training derivations


def generate_evaluation_seeds(count: int = 30, *, base: int = _EVAL_SEED_BASE, stride: int = _EVAL_SEED_STRIDE) -> List[int]:
    """Return *count* deterministic, non-overlapping evaluation seeds.

    The formula ``base + i * stride`` is trivially reproducible and independent
    of any training seed derivation used elsewhere in the codebase.
    """
    if count < 1:
        raise ValueError('Need at least 1 evaluation seed')
    seeds = [base + i * stride for i in range(count)]
    if len(set(seeds)) != count:
        raise ValueError('Seed collision detected — stride too small for count')
    return seeds


def seed_set_fingerprint(seeds: List[int]) -> str:
    """Deterministic hash of a seed list for provenance tracking."""
    raw = ','.join(str(s) for s in seeds)
    return hashlib.sha256(raw.encode()).hexdigest()


def validate_no_training_overlap(eval_seeds: List[int], training_seeds: List[int]) -> None:
    """Raise if any evaluation seed appears in the training seed set."""
    overlap = set(eval_seeds) & set(training_seeds)
    if overlap:
        raise ValueError(f'Evaluation seeds overlap training seeds: {sorted(overlap)}')


# Development seeds used during prototyping — must be excluded from final locked evaluation
DEV_SEEDS: List[int] = [42, 3101, 3102, 3103]

# 20 pre-locked fresh training seeds strictly distinct from development & evaluation seeds
LOCKED_TRAINING_SEEDS_20: List[int] = [5001 + i * 17 for i in range(20)]


def validate_training_seeds(
    training_seeds: List[int],
    eval_seeds: List[int],
    dev_seeds: List[int] = DEV_SEEDS,
    min_count: int = 20,
) -> None:
    """Ensure training seeds meet Checkpoint C requirements:
    1. At least min_count (default 20) seeds.
    2. No duplicate seeds within the set.
    3. No overlap with evaluation seeds.
    4. No overlap with development prototyping seeds.
    """
    if len(training_seeds) < min_count:
        raise ValueError(f'Need at least {min_count} training seeds, got {len(training_seeds)}')
    if len(set(training_seeds)) != len(training_seeds):
        raise ValueError('Duplicate training seeds detected')
    
    validate_no_training_overlap(eval_seeds, training_seeds)

    dev_overlap = set(training_seeds) & set(dev_seeds)
    if dev_overlap:
        raise ValueError(f'Training seeds overlap development seeds: {sorted(dev_overlap)}')

