"""Upload-demo analysis contract goal-a-v4-demo-fixed-h8-myopic-v1.

Fixed horizon H = 8 and FULL_PROFILE for every method of a demo task, as announced by the task survey. d* is reported as
the length of the shortest witness only; it never sets the horizon (the adaptive `analyze()` with H = d* + 1 is no longer
used by the demo).

Methods (all on the same facts, action mask, manifest, H = 8 and the environment's own C5 reward):
- q, dijkstra, dp and topology_greedy come from `env.goal_a_v4.analysis.analyze_research` (locked research code, fixed
  H = 8 builder), called unchanged. Its `greedy` is the historical TopologyGreedy with bounded reachability lookahead;
  here it is reported as `topology_greedy` (TopologyGreedyLookahead).
- greedy is MyopicGreedyV1: one-step expected immediate reward, no future value.

This module lives outside `env.goal_a_v4`, so the research model source digest is unchanged. Demo results are never
written to research evidence and are not part of the 615 registered runs.
"""
from rladpath.env.goal_a_v3 import baselines, choke, exact
from rladpath.env.goal_a_v3.adapter import v3_edge_key
from rladpath.env.goal_a_v3.reachability import bounded_shortest_distance
from rladpath.env.goal_a_v4.analysis import analyze_research
from rladpath.env.goal_a_v4.mdp import build_research_task, make_env, remove_edges
from rladpath.env.goal_a_v4.task_profiles import FULL_PROFILE

DEMO_CONTRACT_VERSION = 'goal-a-v4-demo-fixed-h8-myopic-v1'
DEMO_HORIZON = 8
GREEDY_VERSION = 'myopic-greedy-v1'
TOPOLOGY_GREEDY_VERSION = 'topology-greedy-lookahead-v1'
# The historical Greedy of the 615 research runs, unchanged (bounded reachability lookahead over the topology).
TopologyGreedyLookahead = baselines.Greedy
edge_identity = v3_edge_key
METHOD_KEYS = ('q', 'dijkstra', 'greedy', 'topology_greedy', 'dp')


class MyopicGreedyV1:
    """Greedy in the one-step sense.

    At each state: among the real legal actions (STOP is not an attack edge), pick the action with the largest
    immediate expected reward  sum over outcomes of P(outcome | state, action) * reward(outcome), both taken from the
    environment's own outcome_distribution / outcome API. No future value, no shortest path, no reachability, no
    topology distance, no Q table, no DP. Ties: smallest stable edge identity. After a failure the failed action is no
    longer a real legal action, so the same rule re-chooses among the rest. With no real action left it returns None and
    the exact evaluator applies its own STOP rule.
    """
    version = GREEDY_VERSION

    def __init__(self, env):
        self.env = env
        self._identity = {}

    def identity(self, action):
        if action not in self._identity:
            self._identity[action] = edge_identity(action, self.env.actions_dict[action])
        return self._identity[action]

    def immediate_value(self, state, action):
        total = 0.0
        for probability, kind in self.env.outcome_distribution(state, action):
            if probability:
                _, reward, _, _ = self.env.outcome(state, action, kind)
                total += probability * reward
        return total

    def __call__(self, state):
        actions = self.env.real_legal_actions(state)
        if not actions:
            return None
        return min(actions, key=lambda action: (-self.immediate_value(state, action), self.identity(action)))


def _plain(result):
    return {k: v for k, v in result.items() if k not in ('choose', 'stats')}


def _remediation(env, policy, dp, dp_metrics, dp_occupancy, budget, horizon):
    """Same remediation definition as the research analysis, for one extra policy (orchestration only; every number
    comes from the shared choke / exact / reachability modules)."""
    occupancy = choke.exact_policy_occupancy(env, policy)['edge_attempt_occupancy']
    selected, padding = choke.rank_edges(env, occupancy, budget)
    after = remove_edges(env, selected)
    post = _plain(exact.solve(after))
    distance, _ = bounded_shortest_distance(after.base_env, horizon)
    return {'removed': list(selected), 'padding': padding, 'delta_V': dp['value'] - post['value'],
            'delta_P_goal': dp_metrics['p_goal'] - post['p_goal'],
            'delta_P_detected': post['p_detected'] - dp_metrics['p_detected'],
            'bounded_reachable': distance is not None,
            'alternative_edge_coverage': choke.alternative_edge_coverage(env, dp_occupancy, selected)}


def _contract():
    return {'demo_contract_version': DEMO_CONTRACT_VERSION, 'greedy_version': GREEDY_VERSION,
            'topology_greedy_version': TOPOLOGY_GREEDY_VERSION, 'mode': 'demo', 'part_of_registered_615': False}


def analyze_demo(facts, entry, target, *, dataset_sha256, manifest_seed, q_seed, hp, episodes, choke_budget=3,
                 progress=lambda stage: None):
    research = analyze_research(facts, entry, target, dataset_sha256=dataset_sha256, profile=FULL_PROFILE,
                                manifest_seed=manifest_seed, q_seed=q_seed, hp=hp, episodes=episodes,
                                choke_budget=choke_budget, progress=progress)
    if research['status'] != 'complete':
        return {**research, **_contract(), 'horizon': DEMO_HORIZON}
    progress('myopic_greedy')
    task = build_research_task(facts, entry, target, dataset_sha256=dataset_sha256, profile=FULL_PROFILE,
                               manifest_seed=manifest_seed)
    if task['horizon'] != DEMO_HORIZON or research['horizon'] != DEMO_HORIZON:
        raise RuntimeError('demo contract requires H=8')
    if task['manifest']['sha256'] != research['manifest_sha256'] or task['witness'] != research['witness']:
        raise RuntimeError('MyopicGreedyV1 environment differs from the research analysis environment')
    env = make_env(facts, entry, target, task)
    dp = exact.solve(env)
    if abs(dp['value'] - research['metrics']['dp']['return']) > 1e-9:
        raise RuntimeError('DP differs between the two builds of the same task')
    myopic = MyopicGreedyV1(env)
    metrics = _plain(exact.evaluate(env, myopic))
    if metrics['return'] > dp['value'] + 1e-9:
        raise RuntimeError('MyopicGreedyV1 exceeds exact DP')
    dp_occupancy = choke.exact_policy_occupancy(env, dp['choose'])['edge_attempt_occupancy']
    remediation = _remediation(env, myopic, dp, research['metrics']['dp'], dp_occupancy, choke_budget, DEMO_HORIZON)
    result = dict(research)
    result['metrics'] = {**{k: v for k, v in research['metrics'].items() if k != 'greedy'},
                         'topology_greedy': research['metrics']['greedy'], 'greedy': metrics}
    result['remediation'] = {**{k: v for k, v in research['remediation'].items() if k != 'greedy'},
                             'topology_greedy': research['remediation']['greedy'], 'greedy': remediation}
    result.update(_contract(), horizon=DEMO_HORIZON, profile=FULL_PROFILE,
                  slice_claim='UPLOAD_DEMO_SLICE_H8', value_equivalence_claimed=False,
                  method_environment={'horizon': DEMO_HORIZON, 'manifest_sha256': research['manifest_sha256'],
                                      'profile': FULL_PROFILE, 'reward': 'C5 frozen (environment reward, not re-implemented)'})
    return result
