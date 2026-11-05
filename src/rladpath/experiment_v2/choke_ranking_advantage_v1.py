"""q_advantage_occupancy_v1: choke ranking from the frozen Q-table and the exact occupancy of the Q policy only.

score(e) = sum over decision states s reached by the greedy Q policy pi_Q with pi_Q(s) = e of
           reach(s) * adv(s),   adv(s) = max(0, Q(s, e) - max_{b != e} Q(s, b))
where Q(s, .) is the learned Q-table row restricted to the legal actions it contains (the values the greedy chooser compares).
Locked conventions: no other known legal action in the row -> the alternative is the table's initial value 0.0; a state where
the chooser falls back (its action has no Q value) -> adv = 0. Attempts per visit are 1 (deterministic policy), so
reach * attempts * adv = reach * adv.

Ranking (exactly k edges from the allowlist, stable ties by the manifest edge_key): positive score descending; then edges with
positive occupancy and zero advantage by occupancy descending; then zero-occupancy candidates (filler) in edge_key order.
Reads the Q-table, the Q policy and the environment's outcome distribution for the occupancy recursion (as the old occupancy
ranking does); never a DP value / action, a probability for scoring, a baseline or a remediation result.
"""
from __future__ import annotations


def advantage_occupancy(env, q_table, choose):
    """({edge: occupancy}, {edge: score}, [per-state rows]) of the greedy Q policy (exact)."""
    occupancy, score, states = {}, {}, []
    layer = {env.decision_key(env.initial_state()): (env.initial_state(), 1.0)}
    while layer:
        nxt_layer = {}
        for key, (state, prob) in layer.items():
            legal = env.legal_actions(state)
            if not legal:
                continue
            action = choose(state)
            if action is None or action not in legal:
                continue
            row = q_table.get(key, {})
            if action in row:
                others = [row[b] for b in legal if b in row and b != action]
                adv = max(0.0, row[action] - (max(others) if others else 0.0))
            else:
                adv = 0.0
            occupancy[action] = occupancy.get(action, 0.0) + prob
            score[action] = score.get(action, 0.0) + prob * adv
            states.append({'reach': prob, 'action': action, 'advantage': adv, 'remaining_steps': state.ad_state.remaining_steps})
            for p, kind in env.outcome_distribution(state, action):
                if p == 0.0:
                    continue
                nxt, _, done, _ = env.outcome(state, action, kind)
                if not done:
                    k = env.decision_key(nxt)
                    prev = nxt_layer.get(k)
                    nxt_layer[k] = (nxt, (prev[1] if prev else 0.0) + prob * p)
        layer = nxt_layer
    return occupancy, score, states


def rank_advantage(score, occupancy, candidates, k, edge_key):
    """(edges, {'positive_score', 'zero_advantage_occupied', 'filler'}) - exactly k edges when the allowlist allows."""
    candidates = set(candidates)
    first = sorted((a for a in candidates if score.get(a, 0.0) > 0.0), key=lambda a: (-score[a], edge_key(a)))
    second = sorted((a for a in candidates if score.get(a, 0.0) <= 0.0 and occupancy.get(a, 0.0) > 0.0),
                    key=lambda a: (-occupancy[a], edge_key(a)))
    taken = set(first) | set(second)
    third = sorted((a for a in candidates if a not in taken), key=edge_key)
    chosen = (first + second + third)[:k]
    info = {'positive_score': sum(1 for a in chosen if a in set(first)),
            'zero_advantage_occupied': sum(1 for a in chosen if a in set(second)),
            'filler': sum(1 for a in chosen if occupancy.get(a, 0.0) <= 0.0)}
    return chosen, info
