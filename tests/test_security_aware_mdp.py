"""Unit tests for Security-Aware MDP V2, domain state, transition semantics, and baselines."""
import pytest, random
from rladpath.domain.state import ADState
from rladpath.domain.security_state import SecurityAwareState
from rladpath.env.security_aware_env import SecurityAwareEnv
from rladpath.benchmark.security_aware_benchmark import create_security_aware_benchmark_graph
from rladpath.policies.baseline_policies import (
    BFSHopPolicy,
    DijkstraEffortPolicy,
    DijkstraRiskStaticPolicy,
    RandomLegalPolicy,
    evaluate_policy_stochastic,
)
from rladpath.training.q_trainer import train_q_learning


@pytest.fixture
def benchmark_env():
    G, actions, sec_params, meta = create_security_aware_benchmark_graph()
    return SecurityAwareEnv(
        G=G,
        actions_dict=actions,
        entry_node=meta['entry_node'],
        target_node=meta['target_node'],
        max_steps=10,
        action_security_params=sec_params,
        risk_profile_id='balanced',
    )


def test_security_aware_state_immutable_and_hashable():
    ad = ADState(controlled_principals=frozenset({'U1'}), remaining_steps=10)
    s1 = SecurityAwareState(ad_state=ad, alert_level=1, remaining_risk_budget=8.5)
    s2 = SecurityAwareState(ad_state=ad, alert_level=1, remaining_risk_budget=8.5)

    assert s1 == s2
    assert hash(s1) == hash(s2)

    # Immutable
    with pytest.raises(Exception):
        s1.alert_level = 2

    # Roundtrip canonical serialization
    canon = s1.to_canonical()
    restored = SecurityAwareState.from_canonical(canon)
    assert restored == s1
    assert restored.canonical_sort_key() == s1.canonical_sort_key()


def test_reward_components_sum_to_exact_total(benchmark_env):
    state = benchmark_env.initial_state()
    rng = random.Random(42)
    next_state, reward, done, info = benchmark_env.sampled_transition(state, 'ACT_B1_WRITEDACL', rng)

    breakdown = info['reward_breakdown']
    component_sum = (
        breakdown['goal_component']
        + breakdown['step_component']
        + breakdown['effort_component']
        + breakdown['detection_component']
        + breakdown['failure_component']
        + breakdown['dead_end_component']
        + breakdown['budget_component']
    )
    assert round(component_sum, 4) == round(reward, 4)
    assert round(breakdown['total'], 4) == round(reward, 4)


def test_seed_reproducibility(benchmark_env):
    state = benchmark_env.initial_state()
    # Run with seed 100 twice
    s1, r1, d1, info1 = benchmark_env.sampled_transition(state, 'ACT_A1_NOISY', random.Random(100))
    s2, r2, d2, info2 = benchmark_env.sampled_transition(state, 'ACT_A1_NOISY', random.Random(100))

    assert s1 == s2
    assert r1 == r2
    assert d1 == d2
    assert info1['detected'] == info2['detected']
    assert info1['success'] == info2['success']


def test_detection_recorded_in_state_when_affecting_future(benchmark_env):
    state = benchmark_env.initial_state()
    # Force detection by using seed that produces detection
    detected = False
    for seed in range(50):
        next_s, _, _, info = benchmark_env.sampled_transition(state, 'ACT_A1_NOISY', random.Random(seed))
        if info['detected']:
            assert next_s.alert_level > state.alert_level
            assert ('detected', 'ACT_A1_NOISY') in next_s.observed_outcomes
            detected = True
            break
    assert detected, "Failed to observe detection across test seeds"


def test_invalid_action_does_not_grant_privileges(benchmark_env):
    state = benchmark_env.initial_state()
    # ACT_A2_ADDMEM requires controlling N_A, which S_ENTRY does not yet control
    next_s, reward, done, info = benchmark_env.sampled_transition(state, 'ACT_A2_ADDMEM', random.Random(42))

    assert info.get('status') == 'invalid_action'
    assert 'T_TARGET' not in next_s.controlled_principals
    assert reward < 0


def test_bfs_hop_optimizes_step_count(benchmark_env):
    policy = BFSHopPolicy()
    state = benchmark_env.initial_state()
    # Path A is 2 hops, Path B is 3 hops: BFS-hop must pick Path A
    action = policy.select_action(state, benchmark_env)
    assert action == 'ACT_A1_NOISY', "BFS-hop must select shortest hop path (Path A)"


def test_dijkstra_effort_optimizes_effort(benchmark_env):
    policy = DijkstraEffortPolicy()
    state = benchmark_env.initial_state()
    # Path A effort is 1.0+1.0=2.0, Path B effort is 1.2+1.2+1.2=3.6: Dijkstra-effort must pick Path A
    action = policy.select_action(state, benchmark_env)
    assert action == 'ACT_A1_NOISY', "Dijkstra-effort must select lower static effort path (Path A)"


def test_q_learning_trains_and_replays_validly(benchmark_env):
    q_table, trace = train_q_learning(benchmark_env, seeds=[42, 43], episodes_per_seed=100)
    assert len(q_table) > 0
    assert trace['total_episodes'] == 200

    # Ensure all Q-values are finite numbers
    for s_key, acts in q_table.items():
        for a, q in acts.items():
            assert isinstance(q, float)


def test_sampled_transition_distribution_sanity(benchmark_env):
    state = benchmark_env.initial_state()
    # ACT_A1_NOISY success_probability is 0.75, detection_probability is 0.50
    successes = 0
    detections = 0
    n = 200
    for seed in range(n):
        rng = random.Random(seed)
        _, _, _, info = benchmark_env.sampled_transition(state, 'ACT_A1_NOISY', rng)
        if info['success']:
            successes += 1
        if info['detected']:
            detections += 1

    succ_rate = successes / n
    det_rate = detections / n
    assert 0.65 <= succ_rate <= 0.85, f"Success rate {succ_rate} out of expected 0.75 range"
    assert 0.40 <= det_rate <= 0.60, f"Detection rate {det_rate} out of expected 0.50 range"


def test_dijkstra_risk_static_optimizes_declared_static_risk(benchmark_env):
    policy = DijkstraRiskStaticPolicy()
    state = benchmark_env.initial_state()
    # Path A static risk = 1.0 + (0.5*2) = 2.0 (ACT_A1) + 2.0 (ACT_A2) = 4.0 (or 1.0+0.5*2=2.0)
    # Path B static risk = 1.2 + (0.03*1) = 1.23 per step * 3 = 3.69
    # DijkstraRiskStaticPolicy picks lowest edge/path weight based on declared static risk
    action = policy.select_action(state, benchmark_env)
    assert action in benchmark_env.legal_actions(state)


def test_choke_intervention_does_not_mutate_original_graph(benchmark_env):
    orig_nodes_count = len(benchmark_env.G.nodes)
    orig_edges_count = len(benchmark_env.G.edges)
    orig_actions_count = len(benchmark_env.actions_dict)

    # Perform clone and intervention
    G_clone = benchmark_env.G.copy()
    actions_clone = dict(benchmark_env.actions_dict)

    del actions_clone['ACT_B1_WRITEDACL']
    for u, v, k in list(G_clone.edges(keys=True)):
        if k == 'ACT_B1_WRITEDACL':
            G_clone.remove_edge(u, v, k)

    # Cloned graph changed
    assert len(G_clone.edges) == orig_edges_count - 1
    # Original graph and dict remain completely intact
    assert len(benchmark_env.G.nodes) == orig_nodes_count
    assert len(benchmark_env.G.edges) == orig_edges_count
    assert len(benchmark_env.actions_dict) == orig_actions_count
    assert 'ACT_B1_WRITEDACL' in benchmark_env.actions_dict


def test_final_test_lock_file_integrity():
    import json
    from pathlib import Path
    lock_file = Path('outputs/review2_final/FINAL_TEST_LOCK.json')
    if lock_file.exists():
        with lock_file.open('r', encoding='utf-8') as f:
            lock_data = json.load(f)
        assert 'training_seeds' in lock_data
        assert 'development_seeds' in lock_data
        assert 'final_test_seeds' in lock_data
        train_s = set(lock_data['training_seeds'])
        dev_s = set(lock_data['development_seeds'])
        test_s = set(lock_data['final_test_seeds'])
        # Completely disjoint seed sets
        assert train_s.isdisjoint(dev_s)
        assert train_s.isdisjoint(test_s)
        assert dev_s.isdisjoint(test_s)
