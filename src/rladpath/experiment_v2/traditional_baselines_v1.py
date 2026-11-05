"""Traditional baselines of the registered proposal (baseline_alignment_v1). Topology only: no ps / pf / pd, no reward, no Q, no DP.

* Traditional static fewest-hop Dijkstra (`fewest_hop_path`): every edge costs 1. Breadth-first over AD states from the start
  (successor of an action = its deterministic effect on the AD state, the same structural semantics the environment uses for a
  success), up to the horizon. Among all paths with the fewest hops, the one whose sequence of stable edge identities
  (grounded_transition_v2.edge_key: SHA-256 of the edge's identity fields, no probability) is lexicographically smallest.
  Planned once before the episode, never re-planned; it is evaluated under static-abort semantics by the shared exact evaluator.
* Traditional topology-only Greedy (`TopologyGreedy`): h(x) = unweighted hop distance from AD state x to the goal (0 at the goal;
  infinity when the goal is not reachable within the horizon by topology). In a state it chooses, among the LEGAL actions (failed
  edges already masked by the environment), argmin (h(successor(a)), edge_key(a)). After a failure it simply chooses again among the
  remaining legal actions. The distance is computed lazily level by level, which gives the same argmin as a full table.
"""
from __future__ import annotations

from rladpath.env.grounded_transition_v2 import edge_key
from rladpath.env.reward_reference_exact import successor_ad


def _ad_key(ad):
    return (ad.controlled_principals, ad.added_memberships, ad.obtained_tickets)


def fewest_hop_path(env, max_hops=None):
    """List of action ids of the lexicographically smallest (by edge identity) fewest-hop path, or None."""
    base = env.base_env
    max_hops = env.max_steps if max_hops is None else max_hops
    ident = {}

    def key(a):
        if a not in ident:
            ident[a] = edge_key(a, env.actions_dict[a])
        return ident[a]

    start = env.initial_state().ad_state
    if base.is_goal(start):
        return []
    frontier = {_ad_key(start): (start, (), ())}           # ad key -> (ad, edge-key sequence, action sequence)
    seen = {_ad_key(start)}
    for _ in range(max_hops):
        goals, nxt = [], {}
        for ad, seq, acts in frontier.values():
            for a in base.get_available_actions(ad):
                succ = successor_ad(base, ad, a)
                s2, a2 = seq + (key(a),), acts + (a,)
                if base.is_goal(succ):
                    goals.append((s2, a2))
                    continue
                k = _ad_key(succ)
                if k in seen:
                    continue
                if k not in nxt or s2 < nxt[k][1]:
                    nxt[k] = (succ, s2, a2)
        if goals:
            return list(min(goals)[1])
        seen |= set(nxt)
        frontier = nxt
    return None


class TopologyGreedy:
    """Chooser: argmin over legal actions of (hop distance of the success successor to the goal, edge identity)."""

    def __init__(self, env, max_hops=None):
        self.env = env
        self.base = env.base_env
        self.max_hops = env.max_steps if max_hops is None else max_hops
        self._reach = {}
        self._ident = {}

    def _key(self, a):
        if a not in self._ident:
            self._ident[a] = edge_key(a, self.env.actions_dict[a])
        return self._ident[a]

    def reach_within(self, ad, hops):
        """True if the goal is reachable from AD state `ad` in at most `hops` topological steps."""
        if self.base.is_goal(ad):
            return True
        if hops <= 0:
            return False
        k = (_ad_key(ad), hops)
        cached = self._reach.get(k)
        if cached is None:
            cached = any(self.reach_within(successor_ad(self.base, ad, b), hops - 1) for b in self.base.get_available_actions(ad))
            self._reach[k] = cached
        return cached

    def __call__(self, state):
        legal = self.env.legal_actions(state)
        if not legal:
            return None
        succ = {a: successor_ad(self.base, state.ad_state, a) for a in legal}
        for level in range(self.max_hops + 1):          # smallest level with a candidate = min h; ties by edge identity
            hits = [a for a in legal if self.reach_within(succ[a], level)]
            if hits:
                return min(hits, key=self._key)
        return min(legal, key=self._key)                 # every successor has h = infinity
