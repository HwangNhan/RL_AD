"""Checkpoint C red-first tests — written before the orchestration script.

Covers:
  1. Shared evaluation seeds
  2. Return-mode mismatch guard
  3. Comparison gate (4-field contract)
  4. Oracle agreement
  5. Checkpoint reload
  6. Replay validity
  7. Failed superiority gate
  8. Multi-path benchmark structural validity
"""
import copy
import json
import math
import random
import statistics

import pytest

from rladpath.benchmark.multi_path_benchmark import create_multi_path_benchmark, create_multi_path_env
from rladpath.env.security_aware_env import SecurityAwareEnv
from rladpath.evaluation.comparison_protocol import ComparisonContract
from rladpath.evaluation.evaluation_seeds import (
    generate_evaluation_seeds,
    seed_set_fingerprint,
    validate_no_training_overlap,
)
from rladpath.evaluation.fair_evaluator import evaluate_policy_fair, evaluate_all_policies
from rladpath.evaluation.oracle import exhaustive_value_iteration, verify_branch_optimality
from rladpath.evaluation.statistical_tests import (
    bootstrap_ci95,
    paired_differences,
    superiority_test,
    win_tie_loss,
)
from rladpath.policies.baseline_policies import (
    BFSHopPolicy,
    DijkstraEffortPolicy,
    DijkstraRiskStaticPolicy,
    RandomLegalPolicy,
    TrainedQLearningPolicy,
    UntrainedQLearningPolicy,
    evaluate_policy_stochastic,
    replay_stochastic_trace,
)
from rladpath.training.q_trainer import train_q_learning
from rladpath.training.security_model import encode_model, decode_model, digest


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def mp_env():
    env, meta = create_multi_path_env(max_steps=8)
    return env, meta


@pytest.fixture
def eval_seeds():
    return generate_evaluation_seeds(30)


# ---------------------------------------------------------------------------
# 1. Shared evaluation seeds
# ---------------------------------------------------------------------------

class TestSharedEvaluationSeeds:
    def test_seeds_are_deterministic(self):
        a = generate_evaluation_seeds(30)
        b = generate_evaluation_seeds(30)
        assert a == b, 'Evaluation seeds must be deterministic across calls'

    def test_seeds_have_no_duplicates(self):
        seeds = generate_evaluation_seeds(30)
        assert len(set(seeds)) == 30

    def test_fingerprint_is_stable(self):
        seeds = generate_evaluation_seeds(30)
        fp1 = seed_set_fingerprint(seeds)
        fp2 = seed_set_fingerprint(seeds)
        assert fp1 == fp2

    def test_no_overlap_with_training_seeds(self):
        eval_seeds = generate_evaluation_seeds(30)
        training_seeds = [3101, 3102, 3103]
        validate_no_training_overlap(eval_seeds, training_seeds)  # must not raise

    def test_overlap_raises(self):
        eval_seeds = generate_evaluation_seeds(30)
        with pytest.raises(ValueError, match='overlap'):
            validate_no_training_overlap(eval_seeds, eval_seeds[:1])


# ---------------------------------------------------------------------------
# 2. Return-mode mismatch guard
# ---------------------------------------------------------------------------

class TestReturnModeMismatch:
    """Ensure expected_path_score is NOT compared with sampled_mean_return."""

    def test_fair_evaluator_separates_metrics(self, mp_env, eval_seeds):
        env, _ = mp_env
        policy = BFSHopPolicy()
        result = evaluate_policy_fair(
            env, policy, eval_seeds[:5],
            rng_protocol='split-v1', gamma=1.0,
        )
        # expected_path_score and sampled_mean_return must be separate keys
        assert 'expected_path_score' in result
        assert 'sampled_mean_return' in result
        # They must not be conflated
        assert result['expected_path_score'] is None or isinstance(result['expected_path_score'], float)

    def test_planner_gets_expected_score_separately(self, mp_env, eval_seeds):
        env, _ = mp_env
        from rladpath.evaluation.fair_evaluator import _planner_expected_score
        score = _planner_expected_score(env, 'bfs', 5000, 2.0, 1.0)
        if score is not None:
            assert 'discounted_return' in score
            assert 'reward_semantics' in score
            assert score['reward_semantics'] == 'expected_transition_R3_SECURITY_AWARE_V1'


# ---------------------------------------------------------------------------
# 3. Comparison gate (4-field contract)
# ---------------------------------------------------------------------------

class TestComparisonGate:
    def test_contract_has_four_fields(self):
        contract = ComparisonContract.build(
            dataset_id='test', entry='E', target='T',
            goal_mode='OBJECT_CONTROL', goal_spec=None,
            horizon=8, reward_profile='R3_SECURITY_AWARE_V1',
            reward_fingerprint='abc', transition_semantics='security-mdp-v3',
            action_model_version='a3-capabilities-v2',
            gamma=1.0, evaluation_seed_fingerprint='xyz',
            evaluation_seed_count=30, rng_protocol='split-v1',
            all_methods_ran=True, all_replay_valid=True,
            all_same_seeds=True, all_same_reward=True, all_same_env=True,
            ql_success_rate=1.0, ql_replay_validity=1.0,
            ql_beats_all_baselines=True, ci95_lower_bound_positive=True,
            win_gt_loss=True, fallback_rate=0.1,
        )
        d = contract.to_dict()
        assert 'contract_valid' in d
        assert 'outcomes_comparable' in d
        assert 'objectives_aligned' in d
        assert 'superiority_claim_allowed' in d
        assert 'reason_codes' in d

    def test_objectives_never_aligned(self):
        contract = ComparisonContract.build(
            dataset_id='test', entry='E', target='T',
            goal_mode='OBJECT_CONTROL', goal_spec=None,
            horizon=8, reward_profile='R3_SECURITY_AWARE_V1',
            reward_fingerprint='abc', transition_semantics='security-mdp-v3',
            action_model_version='a3-capabilities-v2',
            gamma=1.0, evaluation_seed_fingerprint='xyz',
            evaluation_seed_count=30, rng_protocol='split-v1',
            all_methods_ran=True, all_replay_valid=True,
            all_same_seeds=True, all_same_reward=True, all_same_env=True,
            ql_success_rate=1.0, ql_replay_validity=1.0,
            ql_beats_all_baselines=True, ci95_lower_bound_positive=True,
            win_gt_loss=True, fallback_rate=0.1,
        )
        # BFS/Dijkstra vs QL always have different objectives
        assert contract.objectives_aligned is False

    def test_superiority_requires_all_gates(self):
        # Missing CI95
        contract = ComparisonContract.build(
            dataset_id='test', entry='E', target='T',
            goal_mode='OBJECT_CONTROL', goal_spec=None,
            horizon=8, reward_profile='R3_SECURITY_AWARE_V1',
            reward_fingerprint='abc', transition_semantics='security-mdp-v3',
            action_model_version='a3-capabilities-v2',
            gamma=1.0, evaluation_seed_fingerprint='xyz',
            evaluation_seed_count=30, rng_protocol='split-v1',
            all_methods_ran=True, all_replay_valid=True,
            all_same_seeds=True, all_same_reward=True, all_same_env=True,
            ql_success_rate=1.0, ql_replay_validity=1.0,
            ql_beats_all_baselines=True,
            ci95_lower_bound_positive=False,  # FAIL
            win_gt_loss=True, fallback_rate=0.1,
        )
        assert contract.superiority_claim_allowed is False
        assert any('CI_GATE_FAIL' in r for r in contract.reason_codes)

    def test_contract_valid_requires_same_seeds(self):
        contract = ComparisonContract.build(
            dataset_id='test', entry='E', target='T',
            goal_mode='OBJECT_CONTROL', goal_spec=None,
            horizon=8, reward_profile='R3_SECURITY_AWARE_V1',
            reward_fingerprint='abc', transition_semantics='security-mdp-v3',
            action_model_version='a3-capabilities-v2',
            gamma=1.0, evaluation_seed_fingerprint='xyz',
            evaluation_seed_count=30, rng_protocol='split-v1',
            all_methods_ran=True, all_replay_valid=True,
            all_same_seeds=False,  # FAIL
            all_same_reward=True, all_same_env=True,
            ql_success_rate=1.0, ql_replay_validity=1.0,
            ql_beats_all_baselines=True, ci95_lower_bound_positive=True,
            win_gt_loss=True, fallback_rate=0.1,
        )
        assert contract.contract_valid is False
        assert any('EVAL_SEED_MISMATCH' in r for r in contract.reason_codes)


# ---------------------------------------------------------------------------
# 4. Oracle agreement
# ---------------------------------------------------------------------------

class TestOracleAgreement:
    def test_oracle_converges_on_multi_path(self, mp_env):
        env, meta = mp_env
        result = exhaustive_value_iteration(env, gamma=1.0)
        assert result['converged'], 'Oracle must converge on bounded MDP'
        assert result['reachable_states'] > 0

    def test_oracle_confirms_branch_b(self, mp_env):
        env, meta = mp_env
        result = verify_branch_optimality(
            env, meta['expected_optimal_first_action'], gamma=1.0,
        )
        assert result['branch_confirmed'], (
            f'Oracle says optimal first action is {result["actual_optimal_first_action"]}, '
            f'expected {meta["expected_optimal_first_action"]}'
        )

    def test_oracle_initial_value_positive(self, mp_env):
        env, _ = mp_env
        result = exhaustive_value_iteration(env, gamma=1.0)
        assert result['initial_value'] > 0, 'Optimal policy should have positive expected value'


# ---------------------------------------------------------------------------
# 5. Checkpoint reload
# ---------------------------------------------------------------------------

class TestCheckpointReload:
    def test_q_table_survives_roundtrip(self, mp_env):
        env, _ = mp_env
        q_table, training = train_q_learning(
            env, [42], episodes_per_seed=50,
            rng_protocol='split-v1', exploration='type_balanced',
            reverse_episode_replay=True,
        )
        context = {
            'task_spec': {'entry': env.entry_node, 'target': env.target_node,
                          'goal': env.goal_mode, 'horizon': env.max_steps},
            'dataset_or_benchmark_hash': 'test',
            'reward_hash': env.reward_contract_metadata['fingerprint'],
            'risk_profile_hash': 'test',
            'action_model_version': 'a3-capabilities-v2',
            'environment_semantics_version': env.semantics_version,
            'hyperparameters': {'alpha': 0.1},
            'training_seed': 42,
            'training_budget': 50,
            'rng_protocol': 'split-v1',
        }
        record = encode_model(q_table, context)
        loaded = decode_model(record, context)
        assert loaded == q_table

    def test_tampered_checksum_is_rejected(self, mp_env):
        env, _ = mp_env
        q_table, _ = train_q_learning(
            env, [42], episodes_per_seed=10,
            rng_protocol='split-v1', exploration='type_balanced',
        )
        context = {
            'task_spec': {'entry': env.entry_node, 'target': env.target_node,
                          'goal': env.goal_mode, 'horizon': env.max_steps},
            'dataset_or_benchmark_hash': 'test',
            'reward_hash': env.reward_contract_metadata['fingerprint'],
            'risk_profile_hash': 'test',
            'action_model_version': 'a3-capabilities-v2',
            'environment_semantics_version': env.semantics_version,
            'hyperparameters': {},
            'training_seed': 42,
            'training_budget': 10,
            'rng_protocol': 'split-v1',
        }
        record = encode_model(q_table, context)
        record['checksum'] = 'tampered'
        with pytest.raises(ValueError, match='checksum'):
            decode_model(record, context)


# ---------------------------------------------------------------------------
# 6. Replay validity
# ---------------------------------------------------------------------------

class TestReplayValidity:
    def test_all_policies_replay_valid(self, mp_env, eval_seeds):
        env, _ = mp_env
        seeds = eval_seeds[:5]  # small for speed

        policies = {
            'random': RandomLegalPolicy(),
            'bfs': BFSHopPolicy(),
            'dijkstra_effort': DijkstraEffortPolicy(),
        }

        for name, policy in policies.items():
            result = evaluate_policy_stochastic(
                env, policy, seeds,
                rng_protocol='split-v1', gamma=1.0,
            )
            for trace in result['traces']:
                replay_result = replay_stochastic_trace(env, trace)
                assert replay_result['trace_valid'], f'{name} replay failed: {replay_result.get("error")}'


# ---------------------------------------------------------------------------
# 7. Failed superiority gate
# ---------------------------------------------------------------------------

class TestFailedSuperiorityGate:
    def test_untrained_does_not_claim_superiority(self):
        """An empty Q-table should NOT pass the superiority gate."""
        # Synthetic returns: untrained is worse
        ql_returns = [10.0, 12.0, 8.0, 11.0, 9.0]
        baseline_returns = {'bfs': [15.0, 14.0, 16.0, 13.0, 15.0]}
        result = superiority_test(ql_returns, baseline_returns)
        assert not result['all_baselines_beaten']

    def test_tie_does_not_pass(self):
        ql_returns = [10.0] * 10
        baseline_returns = {'bfs': [10.0] * 10}
        result = superiority_test(ql_returns, baseline_returns)
        assert not result['all_baselines_beaten']

    def test_genuine_win_passes(self):
        ql_returns = [50.0] * 30
        baseline_returns = {'bfs': [10.0] * 30, 'random': [5.0] * 30}
        result = superiority_test(ql_returns, baseline_returns)
        assert result['all_baselines_beaten']
        assert result['ci95_lower_bound_positive']
        assert result['win_gt_loss']


# ---------------------------------------------------------------------------
# 8. Multi-path benchmark structural validity
# ---------------------------------------------------------------------------

class TestMultiPathBenchmark:
    def test_at_least_two_replayable_paths(self, mp_env):
        env, meta = mp_env
        from rladpath.planning import plan, replay
        # BFS should find path A (shortest)
        result_bfs = plan(env.base_env, algorithm='bfs', max_states=5000, max_seconds=2)
        assert result_bfs['status'] == 'found'
        replay_bfs = replay(env.base_env, result_bfs['path'])
        assert replay_bfs['success']

        # Branch B should also be replayable
        branch_b = meta['designed_paths']['branch_B_safe_long']
        replay_b = replay(env.base_env, branch_b)
        assert replay_b['success']

    def test_branch_c_is_dead_end(self, mp_env):
        env, meta = mp_env
        from rladpath.planning import replay
        branch_c = meta['designed_paths']['branch_C_dead_end']
        replay_c = replay(env.base_env, branch_c)
        assert not replay_c['success'], 'Branch C must NOT reach the target'

    def test_bfs_finds_branch_a_not_b(self, mp_env):
        """BFS optimizes for min hops and should prefer Branch A (2 hops) over B (3 hops)."""
        env, meta = mp_env
        from rladpath.planning import plan
        result = plan(env.base_env, algorithm='bfs', max_states=5000, max_seconds=2)
        assert result['status'] == 'found'
        assert len(result['path']) <= 2, 'BFS should find the 2-hop path A'

    def test_reward_not_changed_after_creation(self, mp_env):
        """Ensure reward config is the default R3; no post-hoc tuning."""
        env, _ = mp_env
        assert env.reward_config['profile'] == 'R3_SECURITY_AWARE_V1'
        assert env.reward_config['goal'] == 100.0


# ---------------------------------------------------------------------------
# Integration: small end-to-end fair evaluation
# ---------------------------------------------------------------------------

class TestFairEvaluationIntegration:
    def test_all_policies_use_same_seeds(self, mp_env, eval_seeds):
        env, _ = mp_env
        seeds = eval_seeds[:5]

        policies = {
            'random': RandomLegalPolicy(),
            'bfs': BFSHopPolicy(),
        }

        results = evaluate_all_policies(
            env, policies, seeds,
            rng_protocol='split-v1', gamma=1.0,
        )

        for name, metrics in results.items():
            assert metrics['evaluation_seed_count'] == len(seeds)

    def test_sampled_mean_return_is_primary_comparison(self, mp_env, eval_seeds):
        env, _ = mp_env
        seeds = eval_seeds[:5]

        policies = {
            'random': RandomLegalPolicy(),
            'bfs': BFSHopPolicy(),
        }

        results = evaluate_all_policies(
            env, policies, seeds,
            rng_protocol='split-v1', gamma=1.0,
        )

        # Both must have sampled_mean_return, which is the primary metric
        for name, metrics in results.items():
            assert 'sampled_mean_return' in metrics
            assert isinstance(metrics['sampled_mean_return'], float)


# ---------------------------------------------------------------------------
# 9. Multi-seed stability & hierarchical tests (Requirement 8)
# ---------------------------------------------------------------------------

class TestCheckpointCHierarchicalEvaluation:
    def test_reporter_uses_all_training_seeds(self, tmp_path):
        """Reporter must account for all trained seeds, never dropping or reporting only seed 0."""
        from rladpath.evaluation.statistical_tests import compute_training_seed_stability
        from rladpath.evaluation.evaluation_seeds import LOCKED_TRAINING_SEEDS_20

        # Simulate 20 models across 5 eval seeds
        matrix = {seed: [85.0 + (i % 5)] * 5 for i, seed in enumerate(LOCKED_TRAINING_SEEDS_20)}
        baselines = {'bfs': [77.0] * 5}

        stats = compute_training_seed_stability(matrix, baselines)
        assert stats['count'] == len(LOCKED_TRAINING_SEEDS_20), 'Must evaluate all 20 training seeds'
        assert len(stats['per_model_means']) == 20
        assert stats['count'] >= 20

    def test_gate_rejects_when_majority_training_seeds_fail(self):
        """A single high seed cannot mask majority training seed failures; win_rate < 80% must FAIL."""
        # 4 wins out of 20 (20% win rate)
        contract = ComparisonContract.build(
            dataset_id='test', entry='E', target='T',
            goal_mode='OBJECT_CONTROL', goal_spec=None,
            horizon=8, reward_profile='R3_SECURITY_AWARE_V1',
            reward_fingerprint='abc', transition_semantics='security-mdp-v3',
            action_model_version='a3-capabilities-v2',
            gamma=1.0, evaluation_seed_fingerprint='xyz',
            evaluation_seed_count=30, rng_protocol='action-indexed-v1',
            all_methods_ran=True, all_replay_valid=True,
            all_same_seeds=True, all_same_reward=True, all_same_env=True,
            ql_success_rate=1.0, ql_replay_validity=1.0,
            ql_beats_all_baselines=True,
            ci95_lower_bound_positive=True,
            win_gt_loss=True,
            fallback_rate=0.01,
            training_seed_win_rate=0.20,  # 4/20 wins -> FAIL
            hierarchical_ci95_lower_bound_positive=True,
        )
        assert contract.superiority_claim_allowed is False
        assert any('TRAINING_SEED_WIN_RATE_FAIL' in r for r in contract.reason_codes)

    def test_hierarchical_bootstrap_deterministic(self):
        """Hierarchical bootstrap with fixed seed must be strictly deterministic."""
        from rladpath.evaluation.statistical_tests import hierarchical_bootstrap_ci95

        matrix = {
            1001: [80.0, 85.0, 90.0, 92.0],
            1002: [82.0, 86.0, 89.0, 91.0],
            1003: [81.0, 84.0, 88.0, 90.0],
        }
        baseline = [77.0, 77.0, 77.0, 77.0]

        res1 = hierarchical_bootstrap_ci95(matrix, baseline, n_bootstrap=1000, seed=42)
        res2 = hierarchical_bootstrap_ci95(matrix, baseline, n_bootstrap=1000, seed=42)

        assert res1['ci95_lower'] == res2['ci95_lower']
        assert res1['ci95_upper'] == res2['ci95_upper']
        assert res1['observed_mean_diff'] == res2['observed_mean_diff']

    def test_crn_claim_requires_action_indexed_rng(self, mp_env, eval_seeds):
        """crn_claim must be False under split-v1, and True only under action-indexed-v1."""
        env, _ = mp_env
        policy = RandomLegalPolicy()
        seeds = eval_seeds[:3]

        res_split = evaluate_policy_stochastic(env, policy, seeds, rng_protocol='split-v1')
        assert res_split['crn_claim'] is False, 'split-v1 must not claim genuine CRN'

        res_indexed = evaluate_policy_stochastic(env, policy, seeds, rng_protocol='action-indexed-v1')
        assert res_indexed['crn_claim'] is True, 'action-indexed-v1 establishes genuine CRN coupling'

    def test_action_indexed_rng_draws_identically_across_policies(self, mp_env, eval_seeds):
        """Under action-indexed-v1, two different policies executing the same action at step 0 receive exact same outcome."""
        env, _ = mp_env
        from rladpath.evaluation.action_indexed_rng import ActionIndexedRNG

        rng1 = ActionIndexedRNG(eval_seeds[0])
        rng2 = ActionIndexedRNG(eval_seeds[0])

        s0 = env.initial_state()
        next_s1, r1, done1, info1 = env.sampled_transition(s0, 'MP_ACT_A1', rng1)
        next_s2, r2, done2, info2 = env.sampled_transition(s0, 'MP_ACT_A1', rng2)

        assert info1['success'] == info2['success']
        assert info1['detected'] == info2['detected']
        assert r1 == r2

    def test_oracle_policy_and_replanning_comparator(self, mp_env, eval_seeds):
        """Verify OraclePolicy acts optimally and EstimatingReplanningDijkstra trains and selects legal actions."""
        env, meta = mp_env
        from rladpath.policies.baseline_policies import OraclePolicy, EstimatingReplanningDijkstra

        # Oracle
        oracle = verify_branch_optimality(env, meta['expected_optimal_first_action'])
        assert oracle['branch_confirmed']
        oracle_pol = OraclePolicy(oracle['pi_star'])
        s0 = env.initial_state()
        chosen = oracle_pol.select_action(s0, env)
        assert chosen == meta['expected_optimal_first_action']

        # Estimating replanner
        replanner = EstimatingReplanningDijkstra(training_episodes=50, seed=42)
        replanner.train(env)
        assert replanner.is_trained
        act = replanner.select_action(s0, env)
        assert act in env.legal_actions(s0)


# ---------------------------------------------------------------------------
# 10. Project Scope Streamlining: Strictly 3 Primary Algorithms (Q-learning, BFS, Dijkstra)
# ---------------------------------------------------------------------------

class TestPrimaryScopeStreamlining:
    def test_primary_comparison_scope_only_three_algorithms(self):
        """Claims scope specifies exactly Q-learning, BFS, and Dijkstra in primary comparison."""
        contract = ComparisonContract.build(
            dataset_id='test', entry='E', target='T',
            goal_mode='OBJECT_CONTROL', goal_spec=None,
            horizon=8, reward_profile='R3_SECURITY_AWARE_V1',
            reward_fingerprint='abc', transition_semantics='security-mdp-v3',
            action_model_version='a3-capabilities-v2',
            gamma=1.0, evaluation_seed_fingerprint='xyz',
            evaluation_seed_count=30, rng_protocol='action-indexed-v1',
            all_methods_ran=True, all_replay_valid=True,
            all_same_seeds=True, all_same_reward=True, all_same_env=True,
            ql_success_rate=1.0, ql_replay_validity=1.0,
            ql_beats_bfs=True, ql_beats_dijkstra=True,
            ci95_vs_bfs_positive=True, ci95_vs_dijkstra_positive=True,
            training_seed_win_rate_vs_bfs=1.0, training_seed_win_rate_vs_dijkstra=1.0,
            win_gt_loss=True, fallback_rate=0.01,
        )
        scope = contract.claims_scope
        assert scope['primary_comparison'] == ['q_learning', 'bfs', 'dijkstra']
        assert 'oracle' in scope['internal_validation']
        assert 'estimating_replanning_dijkstra' in scope['internal_validation']
        assert 'random' in scope['internal_validation']
        assert 'untrained_q_learning' in scope['internal_validation']
        assert contract.superiority_claim_allowed is True
        assert any('PRIMARY_COMPARISON_OK' in r for r in contract.reason_codes)

    def test_internal_validation_cannot_fail_primary_verdict(self):
        """Oracle and Replanning trailing never fails the primary comparison verdict."""
        contract = ComparisonContract.build(
            dataset_id='test', entry='E', target='T',
            goal_mode='OBJECT_CONTROL', goal_spec=None,
            horizon=8, reward_profile='R3_SECURITY_AWARE_V1',
            reward_fingerprint='abc', transition_semantics='security-mdp-v3',
            action_model_version='a3-capabilities-v2',
            gamma=1.0, evaluation_seed_fingerprint='xyz',
            evaluation_seed_count=30, rng_protocol='action-indexed-v1',
            all_methods_ran=True, all_replay_valid=True,
            all_same_seeds=True, all_same_reward=True, all_same_env=True,
            ql_success_rate=1.0, ql_replay_validity=1.0,
            # QL beats BFS and Dijkstra (primary baselines)
            ql_beats_bfs=True, ql_beats_dijkstra=True,
            ci95_vs_bfs_positive=True, ci95_vs_dijkstra_positive=True,
            training_seed_win_rate_vs_bfs=1.0, training_seed_win_rate_vs_dijkstra=1.0,
            win_gt_loss=True, fallback_rate=0.01,
        )
        assert contract.superiority_claim_allowed is True, 'Primary comparison must pass when beating BFS and Dijkstra'

    def test_dijkstra_static_composite_cost_selects_branch_a(self, mp_env):
        """Canonical Dijkstra evaluates static composite cost (effort + risk) and chooses Branch A (2 hops, lower static cost)."""
        env, _ = mp_env
        dijkstra = DijkstraRiskStaticPolicy()
        s0 = env.initial_state()
        act = dijkstra.select_action(s0, env)
        assert act == 'MP_ACT_A1', 'Canonical static Dijkstra must select MP_ACT_A1 (Branch A)'


class TestLearningCheckpointObserver:
    def test_observation_isolated_from_training_trajectory(self):
        env, _ = create_multi_path_env(max_steps=8)
        common = dict(
            seeds=[5001], episodes_per_seed=25, alpha=0.2, gamma=1.0,
            epsilon_start=1.0, epsilon_min=0.05, epsilon_decay=0.985,
            rng_protocol='split-v1', exploration='type_balanced',
            reverse_episode_replay=True, reverse_replay_passes=2,
        )
        expected_q, expected_trace = train_q_learning(env, **common)
        observed = []

        def observer(episode, q_snapshot, metadata):
            observed.append((episode, copy.deepcopy(q_snapshot), dict(metadata)))
            q_snapshot.clear()  # proves the observer receives an isolated copy

        actual_q, actual_trace = train_q_learning(
            env, **common, checkpoint_episodes=[0, 5, 25], checkpoint_observer=observer,
        )
        assert actual_q == expected_q
        assert actual_trace['episode_returns'] == expected_trace['episode_returns']
        assert actual_trace['episode_successes'] == expected_trace['episode_successes']
        assert actual_trace['training_interactions'] == expected_trace['training_interactions']
        assert [row[0] for row in observed] == [0, 5, 25]
        assert [row[2]['recorded_episodes'] for row in observed] == [0, 5, 25]

