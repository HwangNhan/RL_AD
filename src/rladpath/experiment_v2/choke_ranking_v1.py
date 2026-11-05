"""Choke-point ranking by a policy's own exact edge occupancy, and counterfactual edge removal (choke_remediation_v1).

Occupancy of edge e under a deterministic policy = expected number of attempts of e in one episode
    = sum over decision states s of P(policy reaches s) * 1[policy(s) = e],
computed exactly from the environment's outcome distribution (no sampling). For the static Dijkstra path the policy is the path
itself under static-abort: occupancy of the i-th path edge = P(the path reaches step i).

`rank_edges` orders candidate edges by occupancy (descending), ties by the stable edge identity (manifest edge_key), and returns
exactly k edges: when a method has fewer than k edges with positive occupancy, the remaining slots are filled with zero-occupancy
candidates in edge_key order (counted as `padded`), so every method blocks the same number of edges.

`remove_edges` builds the counterfactual environment: same graph, manifest, entry, target, horizon and goal, with the removed
actions deleted from the action set. Nothing here reads a DP value or a remediation result.
"""
from __future__ import annotations

from rladpath.env.grounded_transition_v2 import GroundedEnv


def policy_occupancy(env, choose):
    """{action_id: expected attempts} of a deterministic memoryless policy (exact)."""
    occupancy = {}
    layer = {env.decision_key(env.initial_state()): (env.initial_state(), 1.0)}
    while layer:
        nxt_layer = {}
        for state, prob in layer.values():
            legal = env.legal_actions(state)
            if not legal:
                continue
            action = choose(state)
            if action is None or action not in legal:
                continue
            occupancy[action] = occupancy.get(action, 0.0) + prob
            for p, kind in env.outcome_distribution(state, action):
                if p == 0.0:
                    continue
                nxt, _, done, _ = env.outcome(state, action, kind)
                if not done:
                    key = env.decision_key(nxt)
                    prev = nxt_layer.get(key)
                    nxt_layer[key] = (nxt, (prev[1] if prev else 0.0) + prob * p)
        layer = nxt_layer
    return occupancy


def static_path_occupancy(env, path):
    """Static-abort path: the i-th edge is attempted iff every earlier edge succeeded (a failure or a detection ends it)."""
    occupancy, reach = {}, 1.0
    for action in path or []:
        occupancy[action] = occupancy.get(action, 0.0) + reach
        reach *= env.get_action_params(action).success_probability
    return occupancy


def rank_edges(occupancy, candidates, k, edge_key):
    """Exactly k candidate edges: positive occupancy first (descending, ties by edge_key), then zero-occupancy padding."""
    candidates = set(candidates)
    positive = sorted((a for a, v in occupancy.items() if v > 0.0 and a in candidates), key=lambda a: (-occupancy[a], edge_key(a)))
    chosen = positive[:k]
    added = []
    if len(chosen) < k:
        taken = set(chosen)
        added = sorted((a for a in candidates if a not in taken), key=edge_key)[:k - len(chosen)]
    return chosen + added, len(added)


def remove_edges(env, graph, actions, removed, manifest):
    kept = {a: v for a, v in actions.items() if a not in set(removed)}
    return GroundedEnv(graph, kept, env.entry_node, env.target_node, env.max_steps, manifest, env.goal_mode)
