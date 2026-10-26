"""Unit tests for exploration policies, count-based tie-breaking, and adaptive decay."""
import pytest
import random
from collections import Counter


def test_type_balanced_exploration_uniform_types_and_all_actions_supported():
    from rladpath.policies.epsilon_greedy import TypeBalancedExplorationPolicy
    types = {**{f't{i}':'KERBEROAST' for i in range(20)}, 'admin':'ADMIN_ACCESS'}
    policy = TypeBalancedExplorationPolicy(action_types=types,seed=42)
    counts = Counter(policy.select_action(None,list(types),{},epsilon=1) for _ in range(12000))
    assert set(counts) == set(types)
    assert .47 < counts['admin']/12000 < .53
    assert policy.select_action(None,[],{},epsilon=1) is None
    assert policy.select_action(None,['t0'],{},epsilon=1) == 't0'


def test_type_balanced_changes_only_exploration_not_greedy_or_tie_breaking():
    from rladpath.policies.epsilon_greedy import TypeBalancedExplorationPolicy
    plain = EpsilonGreedyPolicy(seed=42)
    balanced = TypeBalancedExplorationPolicy(action_types={'a':'X','b':'Y','c':'Y'},seed=42)
    for q in ({(None,'a'):2.,(None,'b'):1.}, {}, {(None,'c'):5.}):
        assert plain.select_action(None,['c','a','b'],q,epsilon=0) == balanced.select_action(None,['c','a','b'],q,epsilon=0)
        assert plain._exploit(None,['a','b','c'],q) == balanced._exploit(None,['a','b','c'],q)
from rladpath.policies.epsilon_greedy import (
    EpsilonGreedyPolicy,
    CountBasedExplorationPolicy,
)
from rladpath.agents.qlearning import QLearningAgent
from rladpath.agents.q_learning import QLearningAgent as QLearningAgentAlias
from rladpath.env.attack_path_env import AttackPathEnv
import networkx as nx


def toy_env(edges, target='T', max_steps=6):
    G = nx.DiGraph()
    actions = {}
    for i, (u, v) in enumerate(edges):
        G.add_edge(u, v, relation='AdminTo')
        actions[str(i)] = {'type': 'ADMIN_ACCESS', 'source': u, 'target': v, 'capability': 'AdminTo'}
    return AttackPathEnv(G, actions, entry_node='S', target_node=target, max_steps=max_steps)


def test_canonical_import_alias():
    assert QLearningAgent is QLearningAgentAlias


def test_epsilon_greedy_validation_and_decay():
    with pytest.raises(ValueError, match="Invalid epsilon bounds"):
        EpsilonGreedyPolicy(epsilon_start=1.5)
    with pytest.raises(ValueError, match="epsilon_decay must be in"):
        EpsilonGreedyPolicy(epsilon_decay=0.0)
    with pytest.raises(ValueError, match="Unsupported decay_mode"):
        EpsilonGreedyPolicy(decay_mode='invalid_mode')

    policy = EpsilonGreedyPolicy(epsilon_start=1.0, epsilon_min=0.1, epsilon_decay=0.5, decay_mode='fixed')
    assert policy.epsilon == 1.0
    policy.end_episode()
    assert policy.epsilon == 0.5
    policy.end_episode()
    assert policy.epsilon == 0.25
    policy.end_episode()
    assert policy.epsilon == 0.125
    policy.end_episode()
    assert policy.epsilon == 0.1  # Clamped at epsilon_min


def test_count_based_policy_prioritizes_least_visited():
    rng = random.Random(42)
    policy = CountBasedExplorationPolicy(epsilon_start=1.0, seed=42, rng=rng)
    
    state = 's0'
    available = ['a0', 'a1', 'a2']
    
    # Initially all visit counts are 0
    for a in available:
        assert policy.get_visit_count(state, a) == 0
        
    # Simulate a0 and a1 have been visited
    policy.action_counts[(state, 'a0')] = 5
    policy.action_counts[(state, 'a1')] = 3
    policy.action_counts[(state, 'a2')] = 0
    
    # Exploration with epsilon=1.0 MUST pick a2 because its visit count is 0
    action = policy.select_action(state, available, q_table={}, epsilon=1.0)
    assert action == 'a2'
    
    # If a2 is visited twice, now a2 has 2, a1 has 3, a0 has 5 -> a2 is still minimum
    policy.action_counts[(state, 'a2')] = 2
    action = policy.select_action(state, available, q_table={}, epsilon=1.0)
    assert action == 'a2'
    
    # If a2 becomes 4, then a1 (count 3) is minimum
    policy.action_counts[(state, 'a2')] = 4
    action = policy.select_action(state, available, q_table={}, epsilon=1.0)
    assert action == 'a1'


def test_count_based_tie_breaking_during_exploitation():
    rng = random.Random(42)
    policy = CountBasedExplorationPolicy(epsilon_start=0.0, seed=42, rng=rng)
    
    state = 's0'
    available = ['a0', 'a1', 'a2']
    # All actions have equal Q-value (e.g. unvisited 0.0)
    q_table = {(state, 'a0'): 0.0, (state, 'a1'): 0.0, (state, 'a2'): 0.0}
    
    policy.action_counts[(state, 'a0')] = 10
    policy.action_counts[(state, 'a1')] = 1
    policy.action_counts[(state, 'a2')] = 10
    
    # Exploitation with epsilon=0.01 (training mode tie-breaking) prefers least visited a1
    action = policy.select_action(state, available, q_table=q_table, epsilon=0.01)
    assert action == 'a1'


def test_adaptive_decay_schedule():
    policy = EpsilonGreedyPolicy(
        epsilon_start=1.0, epsilon_min=0.05, epsilon_decay=0.5, decay_mode='adaptive'
    )
    # Before reaching goal, decay is very slow (holds exploration high)
    policy.end_episode()
    assert policy.epsilon > 0.99
    
    # Goal is reached
    policy.record_step('s', 'a', 'g', reached_goal=True)
    policy.end_episode()
    # Now it decays rapidly
    assert policy.epsilon <= 0.5


def test_qlearning_agent_diagnostics_and_history():
    env = toy_env([('S', 'A'), ('A', 'T')])
    agent = QLearningAgent(
        env, alpha=0.5, gamma=0.9, ep_start=1.0, ep_min=0.1, ep_decay=0.9,
        seed=42, exploration_strategy='count_based'
    )
    history = agent.train(10)
    assert len(history) == 10
    assert len(agent.visited_states) >= 2
    assert agent.first_success_episode is not None
    assert 'random_choices' in history[0]
    assert 'exploit_choices' in history[0]
    assert 'unique_states_cumulative' in history[0]
    
    eval_res = agent.evaluate()
    assert eval_res['success'] is True
    assert eval_res['path_length'] == 2


def test_qlearning_agent_rejects_invalid_strategies():
    env = toy_env([('S', 'A'), ('A', 'T')])
    with pytest.raises(ValueError, match="Invalid exploration_strategy: 'unknown_strat'"):
        QLearningAgent(env, exploration_strategy='unknown_strat')
    with pytest.raises(ValueError, match="Invalid decay_mode: 'bad_decay'"):
        QLearningAgent(env, decay_mode='bad_decay')


def test_checkpoint_stores_exploration_metadata_and_evaluates_identically(tmp_path):
    env = toy_env([('S', 'A'), ('A', 'T')])
    agent = QLearningAgent(env, exploration_strategy='count_based', seed=42)
    agent.train(5)
    
    metadata = {
        'model_context_version': 1, 'action_catalog_version': env.action_model_version,
        'state_schema_version': 1, 'entry_node': env.entry_node, 'target_node': env.target_node,
        'goal_mode': env.goal_mode, 'goal_spec': {}, 'max_steps': env.max_steps,
        'rewards': {'goal': env.GOAL_REWARD, 'step': env.STEP_PENALTY,
                    'dead_end': env.DEAD_END_PENALTY, 'invalid_action': env.INVALID_ACTION_PENALTY},
        'dataset_id': 'TOY_DS', 'scenario_id': 'toy_scen', 'dataset_checksums': {'f': 'a'*64},
        'reward_profile': 'R1', 'reward_configuration_version': 'R1-v1', 'gamma': 0.9,
        'exploration_strategy': 'count_based', 'decay_mode': 'fixed',
        'checkpoint_purpose': 'inference_only_policy'
    }
    ckpt_file = tmp_path / 'toy_ckpt.json'
    from rladpath.pipeline import save_q_table_model, load_q_table_model
    save_q_table_model(ckpt_file, agent.q_table, metadata)
    
    loaded_table = load_q_table_model(ckpt_file, env, expected_metadata=metadata)
    assert loaded_table == agent.q_table
    
    agent2 = QLearningAgent(env, seed=42)
    agent2.q_table = loaded_table
    eval1 = agent.evaluate()
    eval2 = agent2.evaluate()
    assert eval1['success'] == eval2['success']
    assert eval1['path_length'] == eval2['path_length']
    assert eval1['actions'] == eval2['actions']
