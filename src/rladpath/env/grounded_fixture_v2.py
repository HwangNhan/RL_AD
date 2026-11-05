"""Hand-computable fixture for reward_profile_rigaki_goel_v1 (tests and the step-3 fixture smoke).

Nodes E (entry), A, T (target), horizon H = 2. Edges, (pf, pd) -> ps:
  a1: E -> T  (0.20, 0.10) -> 0.70
  a2: E -> A  (0.05, 0.05) -> 0.90
  a3: A -> T  (0.00, 0.02) -> 0.98
Hand calculation (V1 = value with one step left; every child of a last step is terminal):
  V1(E, failed {a1}) : only a2 legal, its success does not reach T -> -1 - 50*0.05            = -3.5
  V1(E, failed {a2}) : only a1 legal -> -1 + 100*0.70 - 50*0.10                             = 64.0
  V1(A, no failure)  : a1 -> 64.0, a3 -> -1 + 100*0.98 - 50*0.02 = 96.0                      = 96.0
  Q(E, a1) = 0.7*99 + 0.2*(-1 - 3.5) + 0.1*(-51)       = 69.3 - 0.9 - 5.1                    = 63.3
  Q(E, a2) = 0.9*(-1 + 96) + 0.05*(-1 + 64) + 0.05*(-51) = 85.5 + 3.15 - 2.55               = 86.1   -> DP = 86.1, a2
  DP policy: P(goal) = 0.9*0.98 + 0.05*0.7 = 0.917; P(detected) = 0.05 + 0.9*0.02 + 0.05*0.1 = 0.073;
             E[actions] = 1 + 0.95 = 1.95; 100*0.917 - 50*0.073 - 1.95 = 86.1
  Dijkstra -ln ps: a1 0.3567 > a2+a3 0.1054+0.0202 = 0.1256 -> path [a2, a3]
    stop (main):     0.9*(-1 + 96) + 0.05*(-1 + 0) + 0.05*(-51) = 82.9
    fallback:        a2 failed -> smallest legal id a1 (64.0) -> 86.1
  Greedy (highest ps among filtered offer): a2 (0.9) at E, a3 (0.98) at A, a1 after a2 failed -> 86.1
  Smallest-id policy: a1 at E -> 63.3
"""
from __future__ import annotations

import networkx as nx

from rladpath.env import grounded_transition_v2 as gt2

PROBABILITIES = {'a1': (0.20, 0.10), 'a2': (0.05, 0.05), 'a3': (0.00, 0.02)}
EXPECTED = {'dp': 86.1, 'dp_best_start': 'a2', 'dp_p_goal': 0.917, 'dp_p_detected': 0.073, 'dp_expected_actions': 1.95,
            'q_a1': 63.3, 'dijkstra_path': ['a2', 'a3'], 'dijkstra_stop': 82.9, 'dijkstra_fallback': 86.1, 'greedy': 86.1,
            'smallest_id': 63.3}


def actions():
    def edge(i, s, t):
        return {'id': i, 'type': 'CONTROL_OBJECT', 'capability': 'GenericAll', 'source': s, 'target': t}
    return {'a1': edge('a1', 'E', 'T'), 'a2': edge('a2', 'E', 'A'), 'a3': edge('a3', 'A', 'T')}


def graph():
    g = nx.MultiDiGraph()
    for node in ('E', 'A', 'T'):
        g.add_node(node, type='User')
    for a in actions().values():
        g.add_edge(a['source'], a['target'], relation=a['capability'])
    return g


def make_env(horizon=2, manifest=None):
    acts = actions()
    manifest = manifest or gt2.explicit_manifest(acts, PROBABILITIES, scope={'fixture': 'grounded_fixture_v2'})
    return gt2.GroundedEnv(graph(), acts, 'E', 'T', horizon, manifest)
