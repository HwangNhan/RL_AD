"""Find clean multi-hop attack paths in ADSynth using a1-capabilities-v2 action model."""
from collections import deque, defaultdict
from pathlib import Path
import sys
import yaml
import networkx as nx

repo_root = Path('c:/Users/NguyenNhan/Desktop/A1')
sys.path.insert(0, str(repo_root / 'src'))

from rladpath.data.loader import load_dataset
from rladpath.graph.capability_graph import build_multigraph
from rladpath.actions.action_model import build_action_candidates
from rladpath.env.attack_path_env import AttackPathEnv

config = yaml.safe_load((repo_root / 'configs/datasets/UP_9ae74dfe117f4ef2.yaml').read_text(encoding='utf-8-sig'))
loaded = load_dataset(repo_root / config['dataset_dir'])
G = build_multigraph(loaded, action_model_version='a1-capabilities-v2')
actions = build_action_candidates(G)

print(f"Graph loaded: {G.number_of_nodes()} nodes, {G.number_of_edges()} edges, {len(actions)} actions")

# Let's inspect the target candidates
targets = []
for n, d in G.nodes(data=True):
    name = d.get('name', '')
    ntype = d.get('type')
    if ntype == 'Domain':
        targets.append((n, name, 'REPLICATION_REACHED'))
        targets.append((n, name, 'OBJECT_CONTROL'))
    elif 'ADMIN' in name.upper() and ntype == 'Group':
        targets.append((n, name, 'OBJECT_CONTROL'))
    elif ntype == 'Computer' and ('DC' in name.upper() or d.get('admincount')):
        targets.append((n, name, 'OBJECT_CONTROL'))

# Let's test from regular users
users = [n for n, d in G.nodes(data=True) if d.get('type') == 'User' and 'ADMIN' not in d.get('name', '').upper()]

print(f"Searching attack paths from {len(users)} users to {len(targets)} targets...")

results = []
for u in users:
    u_name = G.nodes[u].get('name')
    for t_sid, t_name, goal_mode in targets:
        env = AttackPathEnv(G, actions, entry_node=u, target_node=t_sid, goal_mode=goal_mode, max_steps=8, action_model_version='a1-capabilities-v2')
        s0 = env.initial_state()
        if env.is_goal(s0):
            continue
        
        # Simple layer-by-layer search
        queue = deque([(s0, [])])
        visited = {s0}
        found_path = None
        while queue:
            state, path = queue.popleft()
            if len(path) >= 6:
                continue
            available = env.get_available_actions(state)
            for aid in available:
                nxt, _, term, trunc, info = env.transition(state, aid, len(path))
                if env.is_goal(nxt):
                    found_path = path + [aid]
                    break
                if nxt not in visited and len(visited) < 5000:
                    visited.add(nxt)
                    queue.append((nxt, path + [aid]))
            if found_path:
                break
        
        if found_path and len(found_path) >= 2:
            results.append({
                'user_sid': u,
                'user_name': u_name,
                'target_sid': t_sid,
                'target_name': t_name,
                'goal_mode': goal_mode,
                'path': found_path,
                'path_length': len(found_path)
            })
            print(f"\n[+] Found {len(found_path)}-hop attack path:")
            print(f"    User  : {u_name} ({u})")
            print(f"    Target: {t_name} ({t_sid}) | Goal: {goal_mode}")
            for i, aid in enumerate(found_path):
                act = actions[aid]
                s_name = G.nodes.get(act['source'], {}).get('name', act['source'][:14])
                d_name = G.nodes.get(act['target'], {}).get('name', act['target'][:14])
                print(f"      Step {i+1}: {act['type']:25s} [{act.get('capability', '')}] : {s_name} -> {d_name}")
            if len(results) >= 5:
                break
    if len(results) >= 5:
        break

if not results:
    print("No paths found with depth >= 2. Let's check 1-hop or other targets.")
