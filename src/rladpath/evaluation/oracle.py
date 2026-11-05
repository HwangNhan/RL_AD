"""Exhaustive state-aware oracle for finding the true optimal policy.

Uses layer-by-layer/value-iteration style expansion over the full SecurityAwareState
space to compute the exact expected return of the optimal policy under the R3 MDP,
including stochastic success/detection outcomes.

This oracle is used to validate that the multi-path benchmark's "Branch B" truly has
the highest expected return, *before* training Q-learning on it.
"""
from __future__ import annotations

import collections
import math
from typing import Any, Dict, List, Optional, Set, Tuple

from rladpath.env.security_aware_env import SecurityAwareEnv
from rladpath.domain.security_state import SecurityAwareState


def exhaustive_value_iteration(
    env: SecurityAwareEnv,
    *,
    gamma: float = 1.0,
    tolerance: float = 1e-10,
    max_iterations: int = 500,
) -> Dict[str, Any]:
    """Compute exact V*(s) for every reachable SecurityAwareState.

    Because the MDP has a finite horizon (max_steps) and each action consumes
    a step, the state space is bounded.  We enumerate all reachable states first,
    then run synchronous value iteration until convergence.

    Returns
    -------
    dict with keys:
        v_star : dict[canonical_key, float]   — optimal value for every reachable state
        pi_star : dict[canonical_key, str]     — optimal action for every non-terminal state
        reachable_states : int                 — number of enumerated states
        iterations : int                       — VI iterations until convergence
        converged : bool
        initial_value : float                  — V*(s_0)
        initial_action : str | None            — π*(s_0)
    """
    # Phase 1: Enumerate all reachable states layer by layer
    s0 = env.initial_state()
    s0_key = s0.canonical_sort_key()

    visited: Dict[Any, SecurityAwareState] = {s0_key: s0}
    queue = collections.deque([s0])

    # For each (state_key, action_id), store the transition outcomes
    # (next_state_key, reward, done, prob_success, prob_detect)
    transitions: Dict[Tuple[Any, str], List[Tuple[Any, float, bool, float]]] = {}

    while queue:
        state = queue.popleft()
        s_key = state.canonical_sort_key()

        # Terminal states: goal reached, or no remaining steps
        if env.is_goal(state):
            continue
        if state.ad_state.remaining_steps <= 0:
            continue

        legal = env.legal_actions(state)
        if not legal:
            continue

        for action_id in legal:
            params = env.get_action_params(action_id)
            p_s = params.success_probability
            p_d = params.detection_probability

            # Four outcome branches: (success, detected) × {True, False}
            outcomes = []
            for success in [True, False]:
                for detected in [True, False]:
                    prob = (p_s if success else (1 - p_s)) * (p_d if detected else (1 - p_d))
                    if prob < 1e-15:
                        continue

                    # Simulate this exact outcome using fixed draws
                    class FixedRNG:
                        def __init__(self, success_val, detect_val):
                            self._calls = 0
                            self._s = success_val
                            self._d = detect_val
                        def random(self):
                            self._calls += 1
                            if self._calls == 1:
                                return 0.0 if self._s else 1.0  # success draw
                            return 0.0 if self._d else 1.0      # detection draw

                    rng = FixedRNG(success, detected)
                    next_state, reward, done, info = env.sampled_transition(state, action_id, rng)
                    ns_key = next_state.canonical_sort_key()

                    if ns_key not in visited:
                        visited[ns_key] = next_state
                        queue.append(next_state)

                    outcomes.append((ns_key, reward, done, prob))

            transitions[(s_key, action_id)] = outcomes

    # Phase 2: Value Iteration
    v: Dict[Any, float] = {key: 0.0 for key in visited}

    converged = False
    iteration = 0
    for iteration in range(1, max_iterations + 1):
        delta = 0.0
        for s_key, state in visited.items():
            if env.is_goal(state):
                continue  # terminal states have V=0
            if state.ad_state.remaining_steps <= 0:
                continue  # horizon-exhausted states are terminal

            legal = env.legal_actions(state)
            if not legal:
                continue

            best_q = -math.inf
            for action_id in legal:
                outcomes = transitions.get((s_key, action_id), [])
                q_val = 0.0
                for ns_key, reward, done, prob in outcomes:
                    future = 0.0 if done else gamma * v[ns_key]
                    q_val += prob * (reward + future)
                best_q = max(best_q, q_val)

            delta = max(delta, abs(best_q - v[s_key]))
            v[s_key] = best_q

        if delta < tolerance:
            converged = True
            break

    # Phase 3: Extract optimal policy
    pi_star: Dict[Any, Optional[str]] = {}
    for s_key, state in visited.items():
        if env.is_goal(state):
            pi_star[s_key] = None
            continue

        legal = env.legal_actions(state)
        if not legal:
            pi_star[s_key] = None
            continue

        best_action = None
        best_q = -math.inf
        for action_id in legal:
            outcomes = transitions.get((s_key, action_id), [])
            q_val = 0.0
            for ns_key, reward, done, prob in outcomes:
                future = 0.0 if done else gamma * v[ns_key]
                q_val += prob * (reward + future)
            if q_val > best_q:
                best_q = q_val
                best_action = action_id
        pi_star[s_key] = best_action

    return {
        'v_star': v,
        'pi_star': pi_star,
        'reachable_states': len(visited),
        'iterations': iteration,
        'converged': converged,
        'initial_value': v[s0_key],
        'initial_action': pi_star.get(s0_key),
    }


def verify_branch_optimality(
    env: SecurityAwareEnv,
    expected_optimal_first_action: str,
    *,
    gamma: float = 1.0,
) -> Dict[str, Any]:
    """Run the oracle and verify which first action is optimal.

    Returns a dict with the oracle result plus a boolean ``branch_confirmed``.
    """
    oracle = exhaustive_value_iteration(env, gamma=gamma)
    confirmed = oracle['initial_action'] == expected_optimal_first_action
    return {
        **oracle,
        'expected_optimal_first_action': expected_optimal_first_action,
        'actual_optimal_first_action': oracle['initial_action'],
        'branch_confirmed': confirmed,
    }
