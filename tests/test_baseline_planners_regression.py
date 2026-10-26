"""Comprehensive regression test suite for BFS and Dijkstra baseline planners.

Mandated by Audit A1(10) Phase 1 & 2 closure:
1. No cumulative rounding in Dijkstra search (micro-difference A_expensive=1.0000004 vs Z_cheaper=1.0000001).
2. Edge cost finite and non-negative validation (NaN, Inf, negative, equal-cost tie-break).
3. Outdated queue entry skipping on identical canonical SecurityAwareState.
4. Independent oracle solver comparison on small state graphs and deep immutability check.
5. Goal already at initial state, unreachable target, and horizon exhaustion.
6. Exact reproduction of Audit A1(10) on benchmark with max_steps=6, seeds 200..229:
   mean_return=93.0, success_rate=1.0, mean_detection_count=0.1.
"""
import copy
import math
import pytest
import networkx as nx
from rladpath.domain.state import ADState
from rladpath.domain.security_state import SecurityAwareState
from rladpath.env.security_aware_env import SecurityAwareEnv
from rladpath.risk_profiles import ActionSecurityParameters
from rladpath.benchmark.security_aware_benchmark import create_security_aware_benchmark_graph
from rladpath.policies.baseline_policies import (
    BFSHopPolicy,
    DijkstraEffortPolicy,
    DijkstraRiskStaticPolicy,
    evaluate_policy_stochastic,
)


def make_custom_test_env(edges_config, max_steps=10, initial_risk_budget=10.0):
    """Creates a controlled synthetic environment for testing graph planning properties."""
    G = nx.MultiDiGraph(action_model_version='a3-capabilities-v2', empirical=False)
    actions = {}
    sec_params = {}

    nodes = set()
    for e in edges_config:
        nodes.add(e['u'])
        nodes.add(e['v'])
    for n in nodes:
        ntype = 'Group' if n == 'TARGET' or n.startswith('G_') else 'User'
        G.add_node(n, name=n, type=ntype, distinguishedname=f'CN={n},DC=TEST,DC=LOCAL')

    for e in edges_config:
        aid = e['id']
        actions[aid] = {
            'type': 'CONTROL_OBJECT',
            'action_type': e.get('action_type', 'GenericAll'),
            'source': e['u'],
            'target': e['v'],
            'source_sid': e['u'],
            'target_sid': e['v'],
            'action_id': aid,
            'description': f'Test edge {aid}',
        }
        G.add_edge(e['u'], e['v'], key=aid, action_id=aid, action_type=actions[aid]['action_type'], relation=actions[aid]['action_type'])
        
        # When testing invalid edge cost exceptions, bypass dataclass check if requested
        if 'effort' in e and not (isinstance(e['effort'], (int, float)) and math.isfinite(e['effort']) and e['effort'] >= 0):
            # Object with invalid effort for testing validator in policy
            class MockSecParams:
                effort_cost = e['effort']
                detection_probability = e.get('det_prob', 0.0)
                alert_increment = e.get('alert_inc', 1)
                retryable = True
            sec_params[aid] = MockSecParams()
        else:
            sec_params[aid] = ActionSecurityParameters(
                success_probability=e.get('succ_prob', 1.0),
                detection_probability=e.get('det_prob', 0.0),
                effort_cost=e.get('effort', 1.0),
                alert_increment=e.get('alert_inc', 1),
                retryable=True,
                parameter_source='synthetic_test_fixture',
                parameter_status='synthetic_fixture',
                calibrated=False,
                evidence_level='designed_assumption',
            )

    return SecurityAwareEnv(
        G=G,
        actions_dict=actions,
        entry_node='ENTRY',
        target_node='TARGET',
        max_steps=max_steps,
        action_security_params=sec_params,
        risk_profile_id='balanced',
    )


# 1. No cumulative rounding regression test
def test_dijkstra_no_rounding_precision_micro_difference():
    """Verify that Dijkstra does NOT round cumulative costs during search.
    
    Given two actions to TARGET:
      ACT_A_EXPENSIVE: cost = 1.0000004
      ACT_Z_CHEAPER:   cost = 1.0000001
    If rounded to 6 decimal places, both become 1.000000 and alphabetical tie-break
    would pick ACT_A_EXPENSIVE.
    Without rounding, ACT_Z_CHEAPER has strictly lower cost and MUST be chosen.
    """
    edges = [
        {'id': 'ACT_A_EXPENSIVE', 'u': 'ENTRY', 'v': 'TARGET', 'effort': 1.0000004},
        {'id': 'ACT_Z_CHEAPER', 'u': 'ENTRY', 'v': 'TARGET', 'effort': 1.0000001},
    ]
    env = make_custom_test_env(edges, max_steps=5)
    policy = DijkstraEffortPolicy()
    state = env.initial_state()
    chosen = policy.select_action(state, env)
    assert chosen == 'ACT_Z_CHEAPER', (
        f"Dijkstra must select strictly cheaper action ACT_Z_CHEAPER (1.0000001 < 1.0000004), "
        f"but got {chosen}. Rounding bug detected!"
    )


# 2. Edge cost finite and non-negative validation
def test_dijkstra_validates_finite_nonnegative_edge_costs():
    """Validate that NaN, Infinity, and negative edge costs are rejected with ValueError."""
    for bad_cost in [-1.0, float('nan'), float('inf'), float('-inf')]:
        edges = [
            {'id': 'ACT_BAD', 'u': 'ENTRY', 'v': 'TARGET', 'effort': bad_cost},
        ]
        env = make_custom_test_env(edges, max_steps=5)
        
        # Test DijkstraEffortPolicy
        pol_eff = DijkstraEffortPolicy()
        with pytest.raises(ValueError, match="finite and non-negative"):
            pol_eff.select_action(env.initial_state(), env)
            
        # Test DijkstraRiskStaticPolicy
        pol_risk = DijkstraRiskStaticPolicy()
        with pytest.raises(ValueError, match="finite and non-negative"):
            pol_risk.select_action(env.initial_state(), env)


def test_dijkstra_equal_cost_deterministic_tie_breaking():
    """Two paths of exact identical cost should break ties deterministically."""
    edges = [
        {'id': 'ACT_ALPHA', 'u': 'ENTRY', 'v': 'TARGET', 'effort': 2.0},
        {'id': 'ACT_BETA', 'u': 'ENTRY', 'v': 'TARGET', 'effort': 2.0},
    ]
    env = make_custom_test_env(edges, max_steps=5)
    pol = DijkstraEffortPolicy()
    act1 = pol.select_action(env.initial_state(), env)
    act2 = pol.select_action(env.initial_state(), env)
    assert act1 == act2, "Equal cost tie breaking must be deterministic across calls"
    assert act1 in ('ACT_ALPHA', 'ACT_BETA')


# 3. Outdated queue entry skipping on identical canonical SecurityAwareState
def test_dijkstra_outdated_queue_entry_skipped_same_canonical_state():
    """Demonstrate that when multiple transitions lead to the EXACT SAME canonical state,
    the outdated queue entry with higher cost is popped and skipped.
    
    Setup:
      ENTRY -> A via ACT_1_EXPENSIVE (effort 5.0)
      ENTRY -> A via ACT_2_CHEAP (effort 1.0)
      A -> TARGET via ACT_TO_GOAL (effort 1.0)
      
    Both actions reach Node A with controlled={ENTRY, A}, remaining_steps=4, alert=0, budget=0.
    Their SecurityAwareState canonical keys are 100% IDENTICAL.
    Dijkstra evaluates ACT_1_EXPENSIVE (cost 5.0), then ACT_2_CHEAP (cost 1.0 < 5.0).
    When the second entry for that same state is popped, cum_cost (5.0) > best_cost (1.0),
    so it is skipped as outdated.
    """
    edges = [
        {'id': 'ACT_1_EXPENSIVE', 'action_type': 'GenericAll', 'u': 'ENTRY', 'v': 'A', 'effort': 5.0},
        {'id': 'ACT_2_CHEAP', 'action_type': 'WriteDacl', 'u': 'ENTRY', 'v': 'A', 'effort': 1.0},
        {'id': 'ACT_TO_GOAL', 'action_type': 'GenericAll', 'u': 'A', 'v': 'TARGET', 'effort': 10.0},
    ]
    env = make_custom_test_env(edges, max_steps=5)
    state = env.initial_state(initial_risk_budget=0.0)
    
    # Verify both reach the exact same canonical state
    s_exp, _, _, _ = env.expected_transition(state, 'ACT_1_EXPENSIVE')
    s_chp, _, _, _ = env.expected_transition(state, 'ACT_2_CHEAP')
    assert s_exp.canonical_sort_key() == s_chp.canonical_sort_key(), "Canonical states must be identical"
    
    policy = DijkstraEffortPolicy()
    chosen = policy.select_action(state, env)
    assert chosen == 'ACT_2_CHEAP'
    assert policy.stale_entries_skipped >= 1, (
        f"Expected at least 1 stale queue entry to be skipped, got {policy.stale_entries_skipped}"
    )


# 4. Independent oracle solver and deep immutability
def _exhaustive_oracle_find_optimal_effort(env, state, depth, max_depth, visited_actions):
    """Independent recursive oracle to compute optimal path cost on small graphs."""
    if env.is_goal(state):
        return 0.0, []
    if depth >= max_depth or state.ad_state.remaining_steps <= 0:
        return float('inf'), []
    
    best_cost = float('inf')
    best_path = []
    
    for aid in env.legal_actions(state):
        if aid in visited_actions:
            continue
        params = env.get_action_params(aid)
        nxt_st, _, _, _ = env.expected_transition(state, aid)
        cost_sub, path_sub = _exhaustive_oracle_find_optimal_effort(
            env, nxt_st, depth + 1, max_depth, visited_actions | {aid}
        )
        total_branch_cost = params.effort_cost + cost_sub
        if total_branch_cost < best_cost:
            best_cost = total_branch_cost
            best_path = [aid] + path_sub
            
    return best_cost, best_path


def test_independent_oracle_verification_on_small_graph():
    """Verify Dijkstra solution against independent exhaustive enumeration oracle."""
    edges = [
        {'id': 'ACT_EXP', 'u': 'ENTRY', 'v': 'TARGET', 'effort': 8.0},
        {'id': 'ACT_N1', 'u': 'ENTRY', 'v': 'N1', 'effort': 1.5},
        {'id': 'ACT_N2', 'u': 'N1', 'v': 'N2', 'effort': 1.5},
        {'id': 'ACT_N2_T', 'u': 'N2', 'v': 'TARGET', 'effort': 1.5},
        {'id': 'ACT_ALT1', 'u': 'ENTRY', 'v': 'M1', 'effort': 3.0},
        {'id': 'ACT_ALT2', 'u': 'M1', 'v': 'TARGET', 'effort': 3.0},
    ]
    env = make_custom_test_env(edges, max_steps=5)
    state = env.initial_state()
    
    oracle_cost, oracle_path = _exhaustive_oracle_find_optimal_effort(
        env, state, depth=0, max_depth=5, visited_actions=set()
    )
    assert oracle_cost == 4.5  # 1.5 * 3
    assert oracle_path == ['ACT_N1', 'ACT_N2', 'ACT_N2_T']
    
    policy = DijkstraEffortPolicy()
    chosen_action = policy.select_action(state, env)
    assert chosen_action == oracle_path[0], (
        f"Dijkstra chose {chosen_action}, oracle expected {oracle_path[0]}"
    )


def test_planner_deep_immutability():
    """Verify that planning execution leaves all graph/action/state attributes completely untouched."""
    G, actions, sec_params, meta = create_security_aware_benchmark_graph()
    env = SecurityAwareEnv(
        G=G,
        actions_dict=actions,
        entry_node=meta['entry_node'],
        target_node=meta['target_node'],
        max_steps=6,
        action_security_params=sec_params,
        risk_profile_id='balanced',
    )
    
    G_deep = copy.deepcopy(env.G)
    actions_deep = copy.deepcopy(env.actions_dict)
    sec_params_deep = copy.deepcopy(env.action_security_params)
    state = env.initial_state()
    state_deep = copy.deepcopy(state)
    
    # Run all baseline planners
    for pol in [BFSHopPolicy(), DijkstraEffortPolicy(), DijkstraRiskStaticPolicy()]:
        _ = pol.select_action(state, env)
        
    # Check deep immutability
    assert nx.utils.graphs_equal(env.G, G_deep)
    assert env.G.graph == G_deep.graph
    for n in env.G.nodes:
        assert env.G.nodes[n] == G_deep.nodes[n]
    for u, v, k in env.G.edges(keys=True):
        assert env.G.edges[u, v, k] == G_deep.edges[u, v, k]
    assert env.actions_dict == actions_deep
    assert env.action_security_params == sec_params_deep
    assert state == state_deep


# 5. Goal already at initial state, unreachable target, and horizon exhaustion
def test_dijkstra_early_discovery_expensive_vs_longer_cheaper():
    """Path 1: 1 hop effort 10.0 vs Path 2: 2 hops effort 4.0."""
    edges = [
        {'id': 'ACT_EXPENSIVE_DIRECT', 'u': 'ENTRY', 'v': 'TARGET', 'effort': 10.0},
        {'id': 'ACT_CHEAP_1', 'u': 'ENTRY', 'v': 'MID', 'effort': 2.0},
        {'id': 'ACT_CHEAP_2', 'u': 'MID', 'v': 'TARGET', 'effort': 2.0},
    ]
    env = make_custom_test_env(edges, max_steps=5)
    policy = DijkstraEffortPolicy()
    state = env.initial_state()
    action = policy.select_action(state, env)
    assert action == 'ACT_CHEAP_1'


def test_dijkstra_last_edge_expensive():
    """Path 1: 1.0 + 20.0 = 21.0 vs Path 2: 1.0 + 2.0 = 3.0."""
    edges = [
        {'id': 'ACT_P1_1', 'u': 'ENTRY', 'v': 'A', 'effort': 1.0},
        {'id': 'ACT_P1_2', 'u': 'A', 'v': 'TARGET', 'effort': 20.0},
        {'id': 'ACT_P2_1', 'u': 'ENTRY', 'v': 'B', 'effort': 1.0},
        {'id': 'ACT_P2_2', 'u': 'B', 'v': 'TARGET', 'effort': 2.0},
    ]
    env = make_custom_test_env(edges, max_steps=5)
    policy = DijkstraEffortPolicy()
    state = env.initial_state()
    action = policy.select_action(state, env)
    assert action == 'ACT_P2_1'


def test_dijkstra_goal_already_at_initial_state():
    """If state already satisfies goal, planner returns None."""
    edges = [{'id': 'ACT_DUMMY', 'u': 'ENTRY', 'v': 'OTHER', 'effort': 1.0}]
    env = make_custom_test_env(edges, max_steps=5)
    state = SecurityAwareState(
        ad_state=ADState(controlled_principals=frozenset({'ENTRY', 'TARGET'}), remaining_steps=5),
        alert_level=0,
        remaining_risk_budget=10.0,
    )
    assert env.is_goal(state)
    policy = DijkstraEffortPolicy()
    action = policy.select_action(state, env)
    assert action is None
    assert policy.last_planner_status == 'already_goal'


def test_dijkstra_unreachable_goal():
    """Target unreachable should flag status unreachable and not crash."""
    edges = [{'id': 'ACT_STUCK', 'u': 'ENTRY', 'v': 'DEAD_END', 'effort': 1.0}]
    env = make_custom_test_env(edges, max_steps=5)
    
    # With fallback enabled
    policy_fb = DijkstraEffortPolicy(allow_fallback=True)
    act_fb = policy_fb.select_action(env.initial_state(), env)
    assert act_fb == 'ACT_STUCK'
    assert policy_fb.last_planner_status == 'unreachable'
    assert policy_fb.last_fallback_used is True
    
    # Without fallback
    policy_no_fb = DijkstraEffortPolicy(allow_fallback=False)
    act_no_fb = policy_no_fb.select_action(env.initial_state(), env)
    assert act_no_fb is None
    assert policy_no_fb.last_planner_status == 'unreachable'
    assert policy_no_fb.last_fallback_used is False


def test_bfs_hop_fifo_and_horizon_exhaustion():
    """BFS-hop must find minimum hops and respect horizon."""
    edges = [
        {'id': 'ACT_2HOP_1', 'u': 'ENTRY', 'v': 'N1', 'effort': 5.0},
        {'id': 'ACT_2HOP_2', 'u': 'N1', 'v': 'TARGET', 'effort': 5.0},
        {'id': 'ACT_3HOP_1', 'u': 'ENTRY', 'v': 'N2', 'effort': 1.0},
        {'id': 'ACT_3HOP_2', 'u': 'N2', 'v': 'N3', 'effort': 1.0},
        {'id': 'ACT_3HOP_3', 'u': 'N3', 'v': 'TARGET', 'effort': 1.0},
    ]
    env = make_custom_test_env(edges, max_steps=2)
    bfs = BFSHopPolicy()
    assert bfs.select_action(env.initial_state(), env) == 'ACT_2HOP_1'

    # Horizon=1: Neither path fits
    env_short = make_custom_test_env(edges, max_steps=1)
    bfs_no_fb = BFSHopPolicy(allow_fallback=False)
    assert bfs_no_fb.select_action(env_short.initial_state(), env_short) is None
    assert bfs_no_fb.last_planner_status == 'unreachable'


# 6. Exact reproduction of Audit A1(10) baseline discrepancy
def test_reproduce_audit_a1_10_dijkstra_risk_discrepancy():
    """Exact reproduction of Audit A1(10) finding on evaluation seeds 200..229 with horizon=6.
    
    Confirmed Audit Baseline Metrics:
    - Dijkstra-risk with premature goal exit picked Path A (ACT_A1_NOISY) -> mean return 85.0333
    - Corrected Dijkstra-risk evaluates full static risk: Path B (3.69) < Path A (4.0) -> selects ACT_B1_WRITEDACL
    - Over seeds 200..229 with max_steps=6:
        mean_return = 93.0
        success_rate = 1.0
        mean_detection_count = 0.1
    """
    G, actions, sec_params, meta = create_security_aware_benchmark_graph()
    env = SecurityAwareEnv(
        G=G,
        actions_dict=actions,
        entry_node=meta['entry_node'],
        target_node=meta['target_node'],
        max_steps=6,
        action_security_params=sec_params,
        risk_profile_id='balanced',
    )

    policy = DijkstraRiskStaticPolicy()
    state = env.initial_state()
    selected_act = policy.select_action(state, env)
    assert selected_act == 'ACT_B1_WRITEDACL', (
        f"Corrected Dijkstra-risk must select Path B (ACT_B1_WRITEDACL) with static risk 3.69 < Path A (4.00), "
        f"but selected {selected_act}."
    )

    # Stochastic evaluation on seeds 200..229
    seeds = list(range(200, 230))
    res = evaluate_policy_stochastic(env, policy, seeds=seeds)
    assert res['mean_return'] == 93.0, f"Expected mean return 93.0, got {res['mean_return']}"
    assert res['success_rate'] == 1.0, f"Expected success rate 1.0, got {res['success_rate']}"
    assert res['mean_detection_count'] == 0.1, f"Expected detection count 0.1, got {res['mean_detection_count']}"
