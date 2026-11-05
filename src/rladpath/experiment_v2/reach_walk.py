"""Exact reach probabilities of the decision states of a memoryless deterministic policy (reward_reference_v1_base)."""
from __future__ import annotations


def reach(env, choose, absorbing=frozenset()):
    """Exact reach probability of every decision state under a memoryless deterministic policy (same successor rules as the
    exact evaluator). Every transition takes one step, so visiting the states layer by layer sees all parents before a child. A
    decision key in `absorbing` is not expanded: then prob[k] of such a key is the probability that an episode reaches it before any
    other absorbing key (summed over them: the probability of reaching at least one). Without it, a sum of prob over a set of keys is
    the expected NUMBER of such decisions per episode (a state per step; it can exceed 1)."""
    from rladpath.env import reward_reference_exact as rx
    start = env.initial_state()
    prob, frontier, seen, decisions = {env.decision_key(start): 1.0}, [start], {env.decision_key(start)}, []
    while frontier:
        state = frontier.pop(0)
        key = env.decision_key(state)
        action = choose(state)
        decisions.append((state, key, action))
        if action is None or key in absorbing:
            continue
        for p, success, _ in env.outcome_distribution(state, action):
            if p == 0.0:
                continue
            nxt, _, done, _ = rx.outcome(env, state, action, success)
            if done:
                continue
            k = env.decision_key(nxt)
            prob[k] = prob.get(k, 0.0) + prob[key] * p
            if k not in seen:
                seen.add(k)
                frontier.append(nxt)
    return prob, decisions
