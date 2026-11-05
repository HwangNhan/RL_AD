"""Find scenarios in ADSynth where a user starts WITHOUT control of target,
and can reach the target via a multi-step sequence of valid actions in AttackPathEnv.
"""
from collections import deque, defaultdict
import collections
import itertools
from pathlib import Path
import sys
import yaml
import networkx as nx

repo_root = Path('c:/Users/NguyenNhan/Desktop/A1')
sys.path.insert(0, str(repo_root / 'src'))

from rladpath.api.intake import graph_artifact
from rladpath.env.attack_path_env import AttackPathEnv

config = yaml.safe_load((repo_root / 'configs/datasets/UP_9ae74dfe117f4ef2.yaml').read_text(encoding='utf-8-sig'))
nodes = graph_artifact(config, 'nodes.json', root=repo_root)['items']
edges = graph_artifact(config, 'edges.json', root=repo_root)['items']
actions = graph_artifact(config, 'action_catalog.json', root=repo_root)['items']

G = nx.MultiDiGraph()
for n in nodes: G.add_node(n['id'], **n)
for e in edges: G.add_edge(e['source'], e['target'], **e)

act_dict = {a['id']: a for a in actions}

# Pre-index actions by source
actions_by_source = collections.defaultdict(list)
for aid, act in act_dict.items():
    actions_by_source[act['source']].append(aid)

print(f"Graph loaded: {len(G)} nodes, {G.number_of_edges()} edges, {len(actions)} actions")

# Let's see what goal modes and targets are interesting:
# 1. OBJECT_CONTROL on high-value targets (Domain Controller, Domain Admins, etc.)
# 2. PRIVILEGE_REACHED (reaching Domain Admins or Administrators in effective privileges)
# 3. REPLICATION_REACHED (DCSync on Domain)

# High value targets
high_values = []
for n, d in G.nodes(data=True):
    name = d.get('name', '')
    ntype = d.get('type')
    if ntype == 'Domain':
        high_values.append((n, name, 'REPLICATION_REACHED'))
        high_values.append((n, name, 'OBJECT_CONTROL'))
    elif 'ADMIN' in name.upper() and ntype == 'Group':
        high_values.append((n, name, 'OBJECT_CONTROL'))
        high_values.append((n, name, 'PRIVILEGE_REACHED'))
    elif ntype == 'Computer' and ('DC' in name.upper() or d.get('admincount')):
        high_values.append((n, name, 'OBJECT_CONTROL'))

print(f"Checking {len(high_values)} target goals across regular users...")

# Find users who are NOT domain admins and do NOT initially have the goal
all_users = [n for n, d in G.nodes(data=True) if d.get('type') == 'User']
print(f"Total users: {len(all_users)}")

viable_scenarios = []

# Test forward search from user using only non-kerberoast actions or limited kerberoast
# To avoid the 31,000 Kerberoast fan-out explosion during search!
def find_path_layered(u, target, goal_mode, max_depth=5):
    env = AttackPathEnv(G, act_dict, u, target, goal_mode=goal_mode, max_steps=max_depth)
    s0 = env.initial_state()
    if env.is_goal(s0):
        return None  # Trivial: already satisfied in initial state
    
    # Fast forward search
    queue = deque([(s0, [])])
    visited = {s0}
    
    while queue:
        state, path = queue.popleft()
        if len(path) >= max_depth:
            continue
        
        # Get effective privileges to know which nodes can act
        effective = env.get_effective_privileges(state)
        controlled = state.controlled_principals if hasattr(state, 'controlled_principals') else state
        
        # Gather available actions from effective nodes
        # Filter: only look at non-kerberoast OR specific kerberoast if relevant
        cand_actions = []
        for src in effective:
            for aid in actions_by_source.get(src, []):
                act = act_dict[aid]
                if act['type'] == 'KERBEROAST':
                    # Only take a few or if target leads to an admin
                    continue
                cand_actions.append(aid)
                
        for aid in cand_actions:
            try:
                nxt, _, term, trunc, info = env.transition(state, aid, len(path))
            except Exception:
                continue
            if not info.get('valid_action', True):
                continue
            new_path = path + [aid]
            if env.is_goal(nxt):
                return new_path
            if nxt not in visited and len(visited) < 10000:
                visited.add(nxt)
                queue.append((nxt, new_path))
    return None

found_count = 0
for u in all_users:
    u_name = G.nodes[u].get('name')
    for target, target_name, goal_mode in high_values:
        path = find_path_layered(u, target, goal_mode, max_depth=5)
        if path and len(path) >= 2:
            found_count += 1
            print(f"\n[+] SCENARIO FOUND #{found_count}:")
            print(f"    User       : {u_name} ({u})")
            print(f"    Target     : {target_name} ({target})")
            print(f"    Goal Mode  : {goal_mode}")
            print(f"    Hops       : {len(path)} actions")
            for i, aid in enumerate(path):
                act = act_dict[aid]
                s_name = G.nodes.get(act['source'], {}).get('name', act['source'][:14])
                d_name = G.nodes.get(act['target'], {}).get('name', act['target'][:14])
                print(f"      Step {i+1}: {act['type']:25s} [{act.get('capability', '')}] : {s_name} -> {d_name}")
            viable_scenarios.append({
                'user': u, 'user_name': u_name,
                'target': target, 'target_name': target_name,
                'goal_mode': goal_mode,
                'path': path
            })
            if found_count >= 10:
                break
    if found_count >= 10:
        break

if not viable_scenarios:
    print("\nNo multi-step non-kerberoast scenarios found. Checking with Kerberoast enabled...")
