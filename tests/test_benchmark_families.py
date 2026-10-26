"""Unit tests for benchmark families and estimating replanning baseline (Section 9)."""
import random
import pytest
from rladpath.benchmark.benchmark_families import create_benchmark_family
from rladpath.env.security_aware_env import SecurityAwareEnv
from rladpath.policies.baseline_policies import (
    LowestDetectionPolicy,
    TrainedQLearningPolicy,
    EstimatingReplanningPlannerPolicy,
    evaluate_policy_stochastic,
)
from rladpath.training.q_trainer import train_q_learning


def test_benchmark_families_instantiation():
    families = [
        'static_deterministic',
        'deceptive_honey_branch',
        'dynamic_recourse_failure',
        'shared_permission_bottleneck',
    ]
    for fam in families:
        graph, actions, params, meta = create_benchmark_family(fam, seed=42)
        assert graph.number_of_nodes() > 0
        assert graph.number_of_edges() > 0
        assert len(actions) > 0
        assert len(params) == len(actions)
        assert meta['family'] == fam
        assert graph.graph.get('synthetic_fixture') is True


def test_deceptive_honey_branch_heuristic_trap():
    """Verifies that BFS and Dijkstra-effort fall into the honeypot trap, while Q-learning learns the safe stealth path."""
    from rladpath.policies.baseline_policies import BFSHopPolicy, DijkstraEffortPolicy
    graph, actions, params, meta = create_benchmark_family('deceptive_honey_branch', seed=42)
    env = SecurityAwareEnv(
        graph,
        actions,
        meta['entry_node'],
        meta['target_node'],
        max_steps=4,
        action_security_params=params,
        risk_profile_id='strict_risk_budget',
        semantics_version='security-mdp-v3',
    )

    eval_seeds = list(range(501, 521))
    res_bfs = evaluate_policy_stochastic(env, BFSHopPolicy(), eval_seeds, rng_protocol='split-v1')
    res_dijk = evaluate_policy_stochastic(env, DijkstraEffortPolicy(), eval_seeds, rng_protocol='split-v1')
    
    # BFS and Dijkstra both greedily choose the 1-hop honeypot trap
    assert res_bfs['paths'][0] == ['ACT_HONEY']
    assert res_dijk['paths'][0] == ['ACT_HONEY']

    # Train Q-learning on this environment
    q_table, trace = train_q_learning(env, seeds=[42], episodes_per_seed=1000, rng_protocol='split-v1', alpha=0.2, gamma=0.9, epsilon_decay=0.99)
    trained_policy = TrainedQLearningPolicy(q_table, fallback='random')
    res_trained = evaluate_policy_stochastic(env, trained_policy, eval_seeds, rng_protocol='split-v1')
    
    # Q-learning explores and learns to avoid the honeypot trap, choosing the stealth path
    assert res_trained['paths'][0] == ['ACT_SAFE_1', 'ACT_SAFE_2']
    assert res_trained['mean_return'] > res_bfs['mean_return']
    assert res_trained['mean_return'] > res_dijk['mean_return']


def test_estimating_replanning_policy():
    """Verifies the interaction-estimating baseline learns from environment interactions."""
    graph, actions, params, meta = create_benchmark_family('static_deterministic', seed=42)
    env = SecurityAwareEnv(
        graph,
        actions,
        meta['entry_node'],
        meta['target_node'],
        max_steps=6,
        action_security_params=params,
        semantics_version='security-mdp-v3',
    )

    policy = EstimatingReplanningPlannerPolicy()
    assert policy.trained_interactions == 0
    policy.fit_from_interactions(env, seeds=[101, 102], episodes_per_seed=20, rng_protocol='split-v1')
    assert policy.trained_interactions > 0
    assert len(policy.action_stats) > 0

    # Policy can select action from initial state
    st = env.initial_state()
    act = policy.select_action(st, env, rng=random.Random(42))
    assert act in env.legal_actions(st)

    # Evaluate stochastic trace
    res = evaluate_policy_stochastic(env, policy, seeds=[201], rng_protocol='split-v1')
    assert res['episodes_evaluated'] == 1
    assert len(res['traces']) == 1
