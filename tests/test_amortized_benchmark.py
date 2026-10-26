"""Unit and integration tests for Amortized Query Benchmark and Policy Fallback Latency."""
import copy
import math
from pathlib import Path
import pytest
import yaml

from scripts.benchmark_amortized_query import (
    compute_break_even_n,
    compute_amortized_table,
    select_fallback_action,
    evaluate_greedy_policy,
    measure_fallback_latency,
    validity_gated_amortized,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_break_even_n_calculation_standard_cases():
    """Verify standard break-even query calculation across typical cost configurations."""
    # Example 1: High BFS cost (e.g., cold BFS: 1.25s) vs low training cost (0.5s)
    # T_RL(1) = 0.5 + 0.001 = 0.501 <= 1.25 -> N* = 1
    assert compute_break_even_n(t_train=0.5, t_eval=0.001, t_bfs=1.25) == 1

    # Example 2: Warm BFS cost (0.16s) vs training cost (0.53s)
    # diff = 0.16 - 0.001 = 0.159 -> 0.53 / 0.159 = 3.333 -> ceil = 4
    assert compute_break_even_n(t_train=0.53, t_eval=0.001, t_bfs=0.16) == 4

    # Example 3: Small difference
    # t_train = 10.0, diff = 0.05 - 0.01 = 0.04 -> 10.0 / 0.04 = 250
    assert compute_break_even_n(t_train=10.0, t_eval=0.01, t_bfs=0.05) == 250


def test_break_even_n_edge_cases():
    """Verify edge cases for break-even calculation: BFS faster or zero training cost."""
    # BFS is faster than RL evaluation -> RL can never break even
    assert compute_break_even_n(t_train=1.0, t_eval=0.01, t_bfs=0.005) is None

    # BFS is exactly equal to RL evaluation -> RL can never break even
    assert compute_break_even_n(t_train=1.0, t_eval=0.01, t_bfs=0.01) is None

    # Zero training cost (pre-trained model downloaded at zero local training time) -> breaks even at N* = 1
    assert compute_break_even_n(t_train=0.0, t_eval=0.001, t_bfs=0.1) == 1
    assert compute_break_even_n(t_train=-0.5, t_eval=0.001, t_bfs=0.1) == 1


def test_amortized_table_properties():
    """Verify mathematical properties of the generated amortized query table."""
    t_train = 0.5307
    t_eval = 0.000135
    t_bfs = 0.1602  # warm BFS
    n_star = compute_break_even_n(t_train, t_eval, t_bfs)
    assert n_star == 4

    counts = [1, 2, 3, 4, 5, 10, 50, 100]
    table = compute_amortized_table(t_train, t_eval, t_bfs, counts)

    for i, row in enumerate(table):
        n = row['query_count']
        # T_RL must equal t_train + n * t_eval
        expected_t_rl = t_train + n * t_eval
        assert pytest.approx(row['t_rl_total_seconds'], abs=1e-8) == expected_t_rl

        # T_BFS must equal n * t_bfs
        expected_t_bfs = n * t_bfs
        assert pytest.approx(row['t_bfs_total_seconds'], abs=1e-8) == expected_t_bfs

        # Amortized RL time per query must equal T_RL / n
        assert pytest.approx(row['t_rl_amortized_per_query_seconds'], abs=1e-8) == expected_t_rl / n

        # Break-even flag must be True iff n >= n_star
        if n >= n_star:
            assert row['rl_faster'] is True
        else:
            assert row['rl_faster'] is False

        # Monotonicity checks
        if i > 0:
            prev = table[i - 1]
            # Total times strictly increase
            assert row['t_rl_total_seconds'] > prev['t_rl_total_seconds']
            assert row['t_bfs_total_seconds'] > prev['t_bfs_total_seconds']
            # Amortized RL cost per query strictly decreases towards t_eval
            assert row['t_rl_amortized_per_query_seconds'] < prev['t_rl_amortized_per_query_seconds']
            # Speedup strictly increases
            assert row['speedup_ratio'] > prev['speedup_ratio']


def test_amortized_invalid_when_rl_found_but_bfs_inconclusive():
    result = validity_gated_amortized(
        0.5, 0.001, 2.0, 2.0, [1, 10],
        rl_valid=True, bfs_valid=False, limit_reason='max_states',
    )
    assert result['comparison_valid'] is False
    assert result['comparison_status'] == 'unavailable_incomparable_outcomes'
    assert result['limit_reason'] == 'max_states'
    assert result['break_even']['n_star_cold_bfs'] is None
    assert result['break_even']['n_star_warm_bfs'] is None
    assert all(row['speedup_ratio'] is None for row in result['cold']+result['warm'])
    assert all(row['rl_faster'] is None for row in result['cold']+result['warm'])


def test_fallback_selection_does_not_mutate_qtable():
    """Verify that fallback action selection does not mutate the original Q-table."""
    state = "mock_state_s2"
    q_table = {
        (state, "act_top"): 100.0,
        (state, "act_fallback"): 62.5,
        (state, "act_tertiary"): 5.0,
        ("other_state", "act_other"): 10.0
    }
    q_table_clone = copy.deepcopy(q_table)
    available = ["act_top", "act_fallback", "act_tertiary"]

    # Select fallback when act_top is blocked
    chosen, q_val = select_fallback_action(state, "act_top", available, q_table)
    assert chosen == "act_fallback"
    assert q_val == 62.5

    # Check Q-table is strictly unchanged
    assert q_table == q_table_clone
    assert len(q_table) == len(q_table_clone)
    for k, v in q_table_clone.items():
        assert q_table[k] == v


def test_fallback_ranking_and_tie_breaking():
    """Verify that fallback correctly picks the second-best action and handles ties."""
    state = "mock_state"
    q_table = {
        (state, "act_1"): 100.0,
        (state, "act_2"): 50.0,
        (state, "act_3"): 50.0,
        (state, "act_4"): 10.0
    }
    # Blocking act_1 should pick between act_2 and act_3 deterministically (sorted order act_2)
    chosen, q_val = select_fallback_action(state, "act_1", ["act_1", "act_2", "act_3", "act_4"], q_table)
    assert chosen == "act_2"
    assert q_val == 50.0

    # Blocking both act_1 and act_2
    chosen_2, q_val_2 = select_fallback_action(state, "act_1", ["act_1", "act_3", "act_4"], q_table)
    assert chosen_2 == "act_3"
    assert q_val_2 == 50.0

    # If no alternatives exist
    with pytest.raises(ValueError, match="No alternative actions"):
        select_fallback_action(state, "act_1", ["act_1"], q_table)


def test_second_highest_q_is_not_a_success_without_goal_and_replay():
    import networkx as nx
    from rladpath.actions.action_model import build_action_candidates
    from rladpath.env.attack_path_env import AttackPathEnv

    graph = nx.MultiDiGraph(action_model_version='a3-capabilities-v2')
    for node in ('S', 'A', 'D', 'T'):
        graph.add_node(node, type='User', enabled=True)
    graph.add_edge('S', 'A', relation='ACLCapability', rights='GenericAll')
    graph.add_edge('A', 'T', relation='ACLCapability', rights='GenericAll')
    graph.add_edge('A', 'D', relation='ACLCapability', rights='GenericAll')
    actions = build_action_candidates(graph)
    env = AttackPathEnv(graph, actions, 'S', 'T', 2, 'OBJECT_CONTROL',
                        {'goal_mode': 'OBJECT_CONTROL', 'target': 'T'},
                        'a3-capabilities-v2')
    first = next(aid for aid, action in actions.items() if action['source'] == 'S' and action['target'] == 'A')
    blocked = next(aid for aid, action in actions.items() if action['source'] == 'A' and action['target'] == 'T')
    fallback = next(aid for aid, action in actions.items() if action['source'] == 'A' and action['target'] == 'D')
    state = env.initial_state()
    next_state, *_ = env.transition(state, first, 0)
    q_table = {(next_state, blocked): 100.0, (next_state, fallback): 99.0}

    result = measure_fallback_latency(
        env, q_table, [first, blocked], intervention_step=1,
        n_samples=2, max_states=50, max_seconds=0.1,
    )
    assert result['fallback_action'] == fallback
    assert result['fallback_q'] == 99.0
    assert result['fallback_status'] == 'inconclusive'
    assert result['goal_reached'] is False
    assert result['replay_passed'] is False
    assert result['fallback_speedup_ratio'] is None
    assert result['latency_comparison_valid'] is False


def test_cohort_b_checkpoint_fallback_resilience():
    """Integration test: verify fallback on real trained Cohort B checkpoint."""
    from rladpath.data.dataset_loader import load_dataset
    from rladpath.graph.capability_graph import build_multigraph
    from rladpath.actions.action_model import build_action_candidates
    from rladpath.env.attack_path_env import AttackPathEnv
    from rladpath.scenarios import validate_scenario, resolve_and_validate_goal_spec
    from rladpath.pipeline import load_q_table_model
    from rladpath.model_context import environment_context
    from rladpath.rewards import reward_contract
    import hashlib

    ckpt_path = REPO_ROOT / 'outputs/a3_seed_stability_20261020/20261020T163707Z_d8e17a92/checkpoints/B_seed_120.json'
    if not ckpt_path.exists():
        pytest.skip("Checkpoint B_seed_120.json not present in workspace")

    ds_path = REPO_ROOT / 'configs/datasets/UP_43e41dd21ecb4860.yaml'
    config = yaml.safe_load(ds_path.read_text(encoding='utf-8'))
    dataset_dir = REPO_ROOT / config['dataset_dir']
    manifest_path = REPO_ROOT / config['manifest']

    data = load_dataset(dataset_dir, manifest_path)
    G = build_multigraph(data, action_model_version='a3-capabilities-v2')
    actions = build_action_candidates(G)

    scen_path = REPO_ROOT / 'configs/scenarios/adsynth_multihop_dc.yaml'
    scenario = yaml.safe_load(scen_path.read_text(encoding='utf-8-sig'))
    entry, target = validate_scenario(scenario, config['dataset_id'], G, actions)
    goal = resolve_and_validate_goal_spec(scenario, G, entry, target)
    env = AttackPathEnv(G, actions, entry, target, 6, scenario.get('goal_mode', 'OBJECT_CONTROL'), goal, 'a3-capabilities-v2')

    checksums = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(dataset_dir.glob('*.json')) if p.name != 'manifest.json'}
    contract = reward_contract(env)
    context = {
        **environment_context(env),
        'dataset_id': config['dataset_id'],
        'scenario_id': scenario['name'],
        'dataset_checksums': checksums,
        'gamma': 0.9,
        'reward_profile': 'R1',
        'reward_configuration_version': contract['version'],
        'reward_contract': contract
    }

    q_table = load_q_table_model(ckpt_path, env, expected_metadata=context)
    assert len(q_table) > 0

    # Step 0 -> Step 1 -> Step 2
    s0 = env.initial_state()
    s1, _, _, _, _ = env.transition(s0, '6efa442d78bb895f6ca8bbc07d4960a6ebf3c2ae', 0)
    s2, _, _, _, _ = env.transition(s1, 'ecb5456ce74b30c0656a5d455a54e4f460da994f', 1)

    # At state s2, verify the top action is Action 3 (AdminTo Domain Controller)
    avail_s2 = env.get_available_actions(s2)
    top_act = max(avail_s2, key=lambda a: q_table.get((s2, a), -float('inf')))
    assert top_act == '5271d9c729659dce11f01679c9f6a654216e0e4c'
    assert q_table.get((s2, top_act)) == pytest.approx(100.0, abs=1e-5)

    # Simulate intervention: block Action 3
    q_table_before = dict(q_table)
    fallback_act, fallback_q = select_fallback_action(s2, top_act, avail_s2, q_table)

    # Fallback action must be DCSync (158ad3c4...) with Q > 60
    assert fallback_act.startswith('158ad3c4')
    assert fallback_q > 60.0
    assert actions[fallback_act]['type'] == 'DIRECTORY_REPLICATION_ACCESS'

    # Verify Q-table was not mutated
    assert q_table == q_table_before

    result = measure_fallback_latency(env, q_table, [
        '6efa442d78bb895f6ca8bbc07d4960a6ebf3c2ae',
        'ecb5456ce74b30c0656a5d455a54e4f460da994f',
        top_act,
    ], intervention_step=2, n_samples=2, max_states=50, max_seconds=0.01)
    assert result['fallback_status'] in ('found', 'inconclusive')
    assert result['goal_reached'] is result['replay_passed']
    assert result['path_length'] == len(result['path'])
    if result['fallback_status'] == 'found':
        assert result['goal_reached'] is True
        assert result['replay_passed'] is True
    else:
        assert result['fallback_speedup_ratio'] is None
        assert result['latency_comparison_valid'] is False
    assert result['bfs_fallback_timings']['status'] in ('found', 'unreachable', 'inconclusive')
    assert result['blocked_action'] not in result['path']
