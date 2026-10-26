"""Action-indexed Common Random Numbers (CRN) outcome generator.

Permits genuine CRN evaluation across distinct policies by anchoring stochastic
draws to (eval_seed, step, action_id, outcome_type) rather than an arbitrary
call-order sequence.
"""
from __future__ import annotations

import hashlib
import random
from typing import Optional


class ActionIndexedRNG:
    """Deterministic, action-indexed PRNG for genuine Common Random Numbers (CRN).

    For any policy executing `action_id` at step `step` under `eval_seed`,
    the random draws for 'success' and 'detection' are identical regardless
    of what prior actions were taken by that policy or other policies.
    """

    def __init__(self, eval_seed: int):
        self.eval_seed = int(eval_seed)
        self._fallback_rng = random.Random(eval_seed)
        self.is_action_indexed: bool = True

    def draw_outcome(self, step: int, action_id: str, outcome_type: str) -> float:
        """Return a uniform float in [0.0, 1.0) for (eval_seed, step, action_id, outcome_type)."""
        key = f"{self.eval_seed}:{step}:{action_id}:{outcome_type}"
        h = hashlib.sha256(key.encode('utf-8')).hexdigest()
        # Take first 16 hex characters (64 bits) and divide by 2^64
        val = int(h[:16], 16) / float(1 << 64)
        return val

    def random(self) -> float:
        """Fallback for unindexed calls."""
        return self._fallback_rng.random()


def make_eval_rng(seed: int, protocol: str = 'action-indexed-v1') -> ActionIndexedRNG | random.Random:
    """Instantiate appropriate RNG according to locked protocol."""
    if protocol == 'action-indexed-v1':
        return ActionIndexedRNG(seed)
    elif protocol == 'split-v1':
        return random.Random(seed)
    else:
        raise ValueError(f"Unknown RNG protocol: {protocol}")
