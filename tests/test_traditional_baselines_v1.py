"""Traditional static fewest-hop Dijkstra and topology-only Greedy: topology only (no probability, reward, Q, DP), stable
edge-identity tie-breaks, legal actions only, re-choice after a failure."""
import ast
import inspect

import networkx as nx

from rladpath.env import grounded_fixture_v2 as fx
from rladpath.env import grounded_transition_v2 as gt2
from rladpath.experiment_v2 import traditional_baselines_v1 as tb

OTHER = {'a1': (0.0, 0.2), 'a2': (0.2, 0.0), 'a3': (0.1, 0.1)}


def env_with(probs, horizon=3):
    return fx.make_env(horizon=horizon, manifest=gt2.explicit_manifest(fx.actions(), probs, scope={'fixture': 'other'}))


def parallel_env():
    acts = {'p1': {'id': 'p1', 'type': 'CONTROL_OBJECT', 'capability': 'GenericAll', 'source': 'E', 'target': 'T'},
            'p2': {'id': 'p2', 'type': 'CONTROL_OBJECT', 'capability': 'WriteDacl', 'source': 'E', 'target': 'T'},
            'q1': {'id': 'q1', 'type': 'CONTROL_OBJECT', 'capability': 'GenericAll', 'source': 'E', 'target': 'A'}}
    g = nx.MultiDiGraph()
    for n in ('E', 'A', 'T'):
        g.add_node(n, type='User')
    return gt2.GroundedEnv(g, acts, 'E', 'T', 2, gt2.explicit_manifest(acts, {'p1': (0.2, 0.2), 'p2': (0.0, 0.0), 'q1': (0.0, 0.0)}))


def reachable(env):
    out, frontier = [], [env.initial_state()]
    while frontier:
        s = frontier.pop()
        if not env.legal_actions(s):
            continue
        out.append(s)
        for a in env.legal_actions(s):
            for _, kind in env.outcome_distribution(s, a):
                n, _, done, _ = env.outcome(s, a, kind)
                if not done:
                    frontier.append(n)
    return out


def test_dijkstra_path_is_fewest_hops_and_ignores_probabilities():
    assert tb.fewest_hop_path(fx.make_env()) == ['a1']                 # 1 hop beats E->A->T
    assert tb.fewest_hop_path(env_with(OTHER)) == ['a1']               # same topology, other probabilities: same path


def test_dijkstra_tie_break_is_the_smallest_stable_edge_identity():
    env = parallel_env()
    keys = {a: gt2.edge_key(a, env.actions_dict[a]) for a in ('p1', 'p2')}
    assert tb.fewest_hop_path(env) == [min(keys, key=keys.get)]


def test_greedy_actions_do_not_depend_on_probabilities():
    a, b = fx.make_env(horizon=3), env_with(OTHER)
    ga, gb = tb.TopologyGreedy(a), tb.TopologyGreedy(b)
    states = reachable(a)
    assert len(states) > 3
    assert all(ga(s) == gb(s) for s in states)      # same states (same topology), different probabilities: same actions


def test_greedy_prefers_the_goal_completing_action_and_stays_legal():
    env = fx.make_env(horizon=3)
    g = tb.TopologyGreedy(env)
    s0 = env.initial_state()
    assert g(s0) == 'a1'                                               # h(T) = 0
    for s in reachable(env):
        assert g(s) in env.legal_actions(s)


def test_greedy_rechooses_the_remaining_legal_action_after_a_failure():
    env = fx.make_env(horizon=3)
    g = tb.TopologyGreedy(env)
    after = env.next_state(env.initial_state(), 'a1', 'failure')       # a1 masked
    assert env.legal_actions(after) == ['a2'] and g(after) == 'a2'


def test_greedy_tie_break_is_deterministic_by_edge_identity():
    env = parallel_env()
    keys = {a: gt2.edge_key(a, env.actions_dict[a]) for a in ('p1', 'p2')}
    choices = {tb.TopologyGreedy(env)(env.initial_state()) for _ in range(5)}
    assert choices == {min(keys, key=keys.get)}


def test_module_reads_no_probability_reward_q_dp_or_evaluator():
    tree = ast.parse(inspect.getsource(tb))
    names = {n.attr if isinstance(n, ast.Attribute) else n.id for n in ast.walk(tree) if isinstance(n, (ast.Attribute, ast.Name))}
    assert not names & {'get_action_params', 'success_probability', 'failure_probability', 'detection_probability', 'outcome_distribution',
                        'outcome', 'sampled_transition', 'transition_reward', 'R_STEP', 'R_GOAL_STEP', 'R_DETECTED', 'reward',
                        'manifest_sha256', 'solve', 'evaluate', 'q_table'}
    imports = {a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names} | \
              {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
    assert not [m for m in imports if any(f in m for f in ('exact_eval', 'static_baselines', 'diagnosis', 'reward_grounded', 'q_trainer'))]
