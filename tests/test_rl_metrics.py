from synthetic_inputs import make_inputs
"""Exercise production training/evaluation rather than duplicating the Q-update."""
from copy import deepcopy
from pathlib import Path
from rladpath.data.dataset_loader import load_dataset
from rladpath.graph.capability_graph import build_multigraph
from rladpath.actions.action_model import build_action_candidates
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.baselines.bfs import check_reachability_bfs
from rladpath.agents.qlearning import QLearningAgent

ROOT = Path(__file__).resolve().parents[1]


def test_rl_metrics(tmp_path):
    graph = build_multigraph(load_dataset(make_inputs(tmp_path)[2]))
    actions = build_action_candidates(graph)
    env = AttackPathEnv(graph, actions, 'S-1-User1', 'S-1-Domain1', max_steps=20)
    reachable, baseline = check_reachability_bfs(env)
    assert reachable and len(baseline) == 2
    agent = QLearningAgent(env, seed=42)
    history = agent.train(200)
    assert len(history) == 200
    before = deepcopy(agent.q_table)
    env_before = (env.get_tabular_state(), env.step_count, deepcopy(env.history))
    epsilon, rng_state = agent.epsilon, agent.rng.getstate()
    result = agent.evaluate()
    assert result['success'] and result['path_length'] == len(baseline)
    assert result['evaluation_epsilon'] == 0
    assert agent.q_table == before
    assert (env.get_tabular_state(), env.step_count, env.history) == env_before
    assert (agent.epsilon, agent.rng.getstate()) == (epsilon, rng_state)
    replica = QLearningAgent(AttackPathEnv(graph, actions, 'S-1-User1', 'S-1-Domain1', 20), seed=42)
    assert replica.train(200) == history
    assert replica.q_table == before
    assert replica.evaluate() == result
