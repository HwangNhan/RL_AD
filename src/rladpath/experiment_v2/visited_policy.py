"""Plan r7: visited-action policy extraction from a frozen Q-table.

Proposed AFTER the r6 failure was observed (greedy evaluation picked never-updated actions still at Q0 = 99) and developed on the
15 configuration-selection entries; it is not a hypothesis registered before r6.

Same as pilot_v22.q_chooser (locked) except for the candidate set: only legal actions with N(s, a) > 0 in the SAME run, where
N comes from the run's own `tried` counts (v23.CountingEnv: sampled transitions of (decision key, action) in training; every one
is updated once online and once per reverse-replay pass). "Visited" is never inferred from Q != q_init: an action that always
reaches the goal keeps exactly Q = 99 after its updates. Reads only env.legal_actions / env.decision_key, the Q-table and the
counts: no DP, maxprob, distance to goal or success probability.
"""


def visited_chooser(env, q_table, tried, counter=None):
    """Greedy over the actions this run actually updated; ties -> smallest action id (as q_chooser). No updated legal action ->
    the unchanged q_chooser fallback (smallest legal id), recorded once per decision key in counter['fallback_states']."""
    def choose(state):
        legal = env.legal_actions(state)
        if not legal:
            return None
        key = env.decision_key(state)
        row = q_table.get(key, {})
        candidates = [a for a in legal if a in row and tried.get((key, a), 0) > 0]
        if not candidates:
            if counter is not None:
                counter['fallback_states'].add(key)
            return sorted(legal)[0]
        best = max(row[a] for a in candidates)
        return sorted(a for a in candidates if row[a] == best)[0]
    return choose
