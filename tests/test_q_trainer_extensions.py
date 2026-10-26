"""Unit tests for Tabular Double Q-learning and Boltzmann exploration extensions."""
import pytest
from rladpath.benchmark.benchmark_families import create_benchmark_family
from rladpath.env.security_aware_env import SecurityAwareEnv
from rladpath.training.q_trainer import train_q_learning
from rladpath.policies.baseline_policies import TrainedQLearningPolicy, evaluate_policy_stochastic


@pytest.fixture
def honey_env():
    graph, actions, params, meta = create_benchmark_family('deceptive_honey_branch', seed=42)
    return SecurityAwareEnv(
        graph,
        actions,
        meta['entry_node'],
        meta['target_node'],
        max_steps=4,
        action_security_params=params,
        risk_profile_id='strict_risk_budget',
        semantics_version='security-mdp-v3',
    )


def test_invalid_variant_and_exploration(honey_env):
    with pytest.raises(ValueError, match="Invalid variant"):
        train_q_learning(honey_env, seeds=[42], episodes_per_seed=10, variant='dqn')

    with pytest.raises(ValueError, match="Invalid exploration"):
        train_q_learning(honey_env, seeds=[42], episodes_per_seed=10, exploration='ucb')

    with pytest.raises(ValueError, match="Invalid temperature schedule"):
        train_q_learning(honey_env, seeds=[42], episodes_per_seed=10, exploration='boltzmann', temperature_min=-1.0)


def test_tabular_double_q_learning_learns_stealth_path(honey_env):
    """Verifies that Tabular Double Q-learning learns to avoid the honeypot and select the safe path."""
    q_table, trace = train_q_learning(
        honey_env,
        seeds=[42],
        episodes_per_seed=1000,
        alpha=0.2,
        gamma=0.9,
        variant='double',
        rng_protocol='split-v1',
    )
    assert trace['hyperparameters']['variant'] == 'double'
    assert len(q_table) > 0

    eval_seeds = list(range(501, 521))
    policy = TrainedQLearningPolicy(q_table, fallback='random')
    eval_res = evaluate_policy_stochastic(honey_env, policy, eval_seeds, rng_protocol='split-v1')

    # Double Q-learning must learn the safe stealth path
    assert eval_res['paths'][0] == ['ACT_SAFE_1', 'ACT_SAFE_2']
    assert eval_res['mean_return'] > 90.0


def test_boltzmann_exploration_learns_stealth_path(honey_env):
    """Verifies that Boltzmann/softmax exploration smoothly guides the agent to the safe path."""
    q_table, trace = train_q_learning(
        honey_env,
        seeds=[42],
        episodes_per_seed=1000,
        alpha=0.2,
        gamma=0.9,
        exploration='boltzmann',
        temperature_start=25.0,
        temperature_min=0.5,
        temperature_decay=0.995,
        rng_protocol='split-v1',
    )
    assert trace['hyperparameters']['exploration'] == 'boltzmann'
    assert len(q_table) > 0

    eval_seeds = list(range(501, 521))
    policy = TrainedQLearningPolicy(q_table, fallback='random')
    eval_res = evaluate_policy_stochastic(honey_env, policy, eval_seeds, rng_protocol='split-v1')

    assert eval_res['paths'][0] == ['ACT_SAFE_1', 'ACT_SAFE_2']
    assert eval_res['mean_return'] > 90.0


def test_double_q_with_decision_v2(honey_env):
    """Verifies Double Q-learning combined with decision-v2 state representation."""
    q_table, trace = train_q_learning(
        honey_env,
        seeds=[42],
        episodes_per_seed=1000,
        alpha=0.2,
        gamma=0.9,
        variant='double',
        state_representation='decision-v2',
        rng_protocol='split-v1',
    )
    assert trace['hyperparameters']['variant'] == 'double'
    assert trace['hyperparameters']['state_representation'] == 'decision-v2'

    eval_seeds = list(range(501, 521))
    policy = TrainedQLearningPolicy(q_table, {'state_representation': 'decision-v2'}, fallback='random')
    eval_res = evaluate_policy_stochastic(honey_env, policy, eval_seeds, rng_protocol='split-v1')

    assert eval_res['paths'][0] == ['ACT_SAFE_1', 'ACT_SAFE_2']
    assert eval_res['mean_return'] > 90.0
