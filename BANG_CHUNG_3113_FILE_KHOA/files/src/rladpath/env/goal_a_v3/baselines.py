"""Topology-only v3 baselines: STOP is never an attack edge."""

from rladpath.experiment_v2.traditional_baselines_v1 import TopologyGreedy, fewest_hop_path

from . import adapter


def shortest_path(env):
    adapter.install()
    return fewest_hop_path(env)


class Greedy(TopologyGreedy):
    def __init__(self, env, max_hops=None):
        adapter.install()
        super().__init__(env, max_hops)

    def __call__(self, state):
        legal = self.env.real_legal_actions(state)
        successors = {a: self.base.successor(state.ad_state, a) for a in legal}

        def reachable(ad, steps):
            if self.base.is_goal(ad):
                return True
            if steps <= 0:
                return False
            return any(reachable(self.base.successor(ad, action), steps - 1)
                       for action in self.base.get_available_actions(ad) if action not in state.failed_actions)

        for level in range(max(0, state.ad_state.remaining_steps)):
            hits = [a for a in legal if reachable(successors[a], level)]
            if hits:
                return min(hits, key=self._key)
        return None
