"""Test AttackPathEnv execution on KFURLER00151 attack path."""
from pathlib import Path
import sys
import yaml
import networkx as nx

repo_root = Path('c:/Users/NguyenNhan/Desktop/A1')
sys.path.insert(0, str(repo_root / 'src'))

from rladpath.api.intake import graph_artifact
from rladpath.env.attack_path_env import AttackPathEnv

config = yaml.safe_load((repo_root / 'configs/datasets/UP_43e41dd21ecb4860.yaml').read_text(encoding='utf-8-sig'))
nodes = graph_artifact(config, 'nodes.json', root=repo_root)['items']
edges = graph_artifact(config, 'edges.json', root=repo_root)['items']
actions = graph_artifact(config, 'action_catalog.json', root=repo_root)['items']

G = nx.MultiDiGraph()
for n in nodes: G.add_node(n['id'], **n)
for e in edges: G.add_edge(e['source'], e['target'], **e)

act_map = {a['id']: a for a in actions}

u = [n for n in G.nodes() if 'KFURLER00151' in G.nodes[n].get('name', '')][0]
dc = [n for n in G.nodes() if 'MAINDC' in G.nodes[n].get('name', '')][0]
da = [n for n in G.nodes() if 'DOMAIN ADMINS@' in G.nodes[n].get('name', '')][0]

print(f"User: {u} ({G.nodes[u].get('name')})")
print(f"DA  : {da} ({G.nodes[da].get('name')})")
print(f"DC  : {dc} ({G.nodes[dc].get('name')})")

# Test 1: Goal = OBJECT_CONTROL on DC
env_dc = AttackPathEnv(G, act_map, entry_node=u, target_node=dc, goal_mode='OBJECT_CONTROL', max_steps=6)
state, info = env_dc.reset()
print(f"\nInitial state: is_goal={env_dc.is_goal(state)}")

# Find action 1: AdminTo on PAW-00010
paw = [n for n in G.nodes() if 'PAW-00010' in G.nodes[n].get('name', '')][0]
kstech = [n for n in G.nodes() if 'KSTECHUCHAK00027' in G.nodes[n].get('name', '')][0]

act1 = [aid for aid, a in act_map.items() if a['type'] == 'ADMIN_ACCESS' and a['source'] == u and a['target'] == paw][0]
act2 = [aid for aid, a in act_map.items() if a['type'] == 'SESSION_CREDENTIAL_ACCESS' and a['source'] == paw and a['target'] == kstech][0]
act3 = [aid for aid, a in act_map.items() if a['type'] == 'ADMIN_ACCESS' and a['target'] == dc][0]

print("Found actions:")
print(f"  Act 1: {act_map[act1]}")
print(f"  Act 2: {act_map[act2]}")
print(f"  Act 3: {act_map[act3]}")

# Execute Step 1
state, r1, term1, trunc1, info1 = env_dc.step(act1)
print(f"Step 1 -> valid={info1['valid_action']}, is_goal={env_dc.is_goal(state)}, reward={r1}")

# Execute Step 2
state, r2, term2, trunc2, info2 = env_dc.step(act2)
print(f"Step 2 -> valid={info2['valid_action']}, is_goal={env_dc.is_goal(state)}, reward={r2}")

# Execute Step 3
state, r3, term3, trunc3, info3 = env_dc.step(act3)
print(f"Step 3 -> valid={info3['valid_action']}, is_goal={env_dc.is_goal(state)}, reward={r3}, terminated={term3}")
