"""Fast backward reachability analysis on ADSynth graph to discover attack chains."""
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

config = yaml.safe_load((repo_root / 'configs/datasets/UP_9ae74dfe117f4ef2.yaml').read_text(encoding='utf-8-sig'))
loaded = load_dataset(repo_root / config['dataset_dir'])
G = build_multigraph(loaded, action_model_version='a1-capabilities-v2')
actions = build_action_candidates(G)

print(f"Graph loaded: {G.number_of_nodes()} nodes, {G.number_of_edges()} edges, {len(actions)} actions")

# Find target nodes
da_nodes = [n for n in G.nodes() if 'DOMAIN ADMINS@' in G.nodes[n].get('name', '').upper()]
admin_nodes = [n for n in G.nodes() if 'ADMINISTRATORS@' in G.nodes[n].get('name', '').upper()]
dc_nodes = [n for n in G.nodes() if 'DC' in G.nodes[n].get('name', '').upper() and G.nodes[n].get('type') == 'Computer']
domain_nodes = [n for n in G.nodes() if G.nodes[n].get('type') == 'Domain']

targets = {
    'Domain Admins': da_nodes[0] if da_nodes else None,
    'Administrators': admin_nodes[0] if admin_nodes else None,
    'Domain': domain_nodes[0] if domain_nodes else None,
}
for dc in dc_nodes[:3]:
    targets[f"DC ({G.nodes[dc].get('name')})"] = dc

print("\nTargets identified:")
for label, sid in targets.items():
    print(f"  {label}: {sid}")

# Build a unified attack graph where:
# An edge u -> v exists if:
# 1) u has MemberOf edge to v (passive expansion)
# 2) there is an action with source u and target v
# Let's track the action/relation for each edge
AG = nx.MultiDiGraph()
for u, v, k, d in G.edges(keys=True, data=True):
    rel = d.get('relation')
    AG.add_edge(u, v, kind='graph_relation', relation=rel)

for aid, act in actions.items():
    s = act['source']
    t = act['target']
    AG.add_edge(s, t, kind='action', action_id=aid, action_type=act['type'], capability=act.get('capability'))

print(f"\nUnified Attack Graph: {AG.number_of_nodes()} nodes, {AG.number_of_edges()} edges")

# Now check shortest path from any non-admin user to each target
users = [n for n, d in G.nodes(data=True) if d.get('type') == 'User' and 'ADMIN' not in d.get('name', '').upper()]

print("\n--- Searching for attack paths to targets ---")
for t_label, t_sid in targets.items():
    if not t_sid or t_sid not in AG:
        continue
    found = []
    for u in users:
        try:
            # Check if there is a path in AG
            path = nx.shortest_path(AG, u, t_sid)
            # Count how many ACTION edges are in this path
            action_count = 0
            for i in range(len(path) - 1):
                edges_between = AG.get_edge_data(path[i], path[i+1])
                if any(ed.get('kind') == 'action' for ed in edges_between.values()):
                    action_count += 1
            if len(path) >= 3 and action_count >= 1:
                found.append((u, path, action_count))
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            pass
    print(f"Target: {t_label} -> Found {len(found)} users with paths (requiring >= 1 attack action)")
    if found:
        # Show top 3
        found.sort(key=lambda x: (x[2], len(x[1])))
        for u, p, ac in found[:3]:
            u_name = G.nodes[u].get('name')
            print(f"  User: {u_name} ({len(p)-1} hops, {ac} attack actions)")
            for i in range(len(p) - 1):
                n1, n2 = p[i], p[i+1]
                ed = AG.get_edge_data(n1, n2)
                # Pick action edge if available
                action_ed = [e for e in ed.values() if e.get('kind') == 'action']
                if action_ed:
                    act = action_ed[0]
                    print(f"    Step {i+1} [ACTION]: {act['action_type']} [{act.get('capability')}] -> {G.nodes[n2].get('name')}")
                else:
                    rel_ed = [e for e in ed.values() if e.get('kind') == 'graph_relation'][0]
                    print(f"    Step {i+1} [PASSIVE]: {rel_ed.get('relation')} -> {G.nodes[n2].get('name')}")
