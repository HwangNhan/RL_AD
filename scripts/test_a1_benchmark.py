"""Test Q-learning on UP_43e41dd21ecb4860 with a1-capabilities-v2."""
from pathlib import Path
import sys
from time import perf_counter
import yaml
import networkx as nx

repo_root = Path('c:/Users/NguyenNhan/Desktop/A1')
sys.path.insert(0, str(repo_root / 'src'))

from rladpath.data.loader import load_dataset
from rladpath.graph.capability_graph import build_multigraph
from rladpath.actions.action_model import build_action_candidates
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.agents.qlearning import QLearningAgent
from rladpath.planning import plan

config_path = repo_root / 'configs/datasets/UP_43e41dd21ecb4860.yaml'
config = yaml.safe_load(config_path.read_text(encoding='utf-8-sig'))
loaded = load_dataset(repo_root / config['dataset_dir'])
G = build_multigraph(loaded, action_model_version='a1-capabilities-v2')
actions = build_action_candidates(G)

act_map = actions
u = [n for n in G.nodes() if 'KFURLER00151' in G.nodes[n].get('name', '')][0]
dc = [n for n in G.nodes() if 'MAINDC' in G.nodes[n].get('name', '')][0]
horizon = 6

print(f"Graph: {len(G)} nodes, {G.number_of_edges()} edges, {len(actions)} actions")

# 1. Classical Planners
print("\n--- 1. Classical Planners (BFS & Dijkstra) ---")
env_plan = AttackPathEnv(G, act_map, entry_node=u, target_node=dc, goal_mode='OBJECT_CONTROL', max_steps=horizon, action_model_version='a1-capabilities-v2')
t0 = perf_counter()
bfs_res = plan(env_plan, algorithm='bfs', max_states=2000, max_seconds=2.0)
print(f"  BFS: status={bfs_res['status']}, length={bfs_res.get('path_length')}, expanded={bfs_res['expanded_states']}, seconds={perf_counter()-t0:.4f}")

t0 = perf_counter()
dijk_res = plan(env_plan, algorithm='dijkstra', max_states=2000, max_seconds=2.0)
print(f"  Dijkstra: status={dijk_res['status']}, length={dijk_res.get('path_length')}, expanded={dijk_res['expanded_states']}, seconds={perf_counter()-t0:.4f}")

# 2. Q-learning
print("\n--- 2. Q-Learning Training (400 episodes) ---")
env_train = AttackPathEnv(G, act_map, entry_node=u, target_node=dc, goal_mode='OBJECT_CONTROL', max_steps=horizon, action_model_version='a1-capabilities-v2')
agent = QLearningAgent(env_train, alpha=0.1, gamma=0.9, ep_start=1.0, ep_min=0.05, ep_decay=0.99, seed=42)

t0 = perf_counter()
agent.train(400)
print(f"  Training finished in {perf_counter()-t0:.2f}s, Q-table entries: {len(agent.q_table)}")

# 3. Evaluation
print("\n--- 3. Policy Evaluation (Greedy) ---")
state, info = env_train.reset()
path = []
ret = 0.0
for step in range(horizon):
    if env_train.is_goal(state):
        break
    available = env_train.get_available_actions(state)
    action = agent.choose_action(state, available, epsilon=0)
    if not action:
        break
    path.append(action)
    state, r, term, trunc, sinfo = env_train.step(action)
    ret += r
    if term or trunc:
        break

print(f"  Success: {env_train.is_goal(state)}, Return: {ret:.2f}, Length: {len(path)}")
for i, aid in enumerate(path):
    a = act_map[aid]
    print(f"    Step {i+1}: {a['type']:25s} [{a.get('capability')}] : {G.nodes[a['source']].get('name')} -> {G.nodes[a['target']].get('name')}")
