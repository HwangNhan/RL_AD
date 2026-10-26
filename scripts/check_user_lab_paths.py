import networkx as nx
from pathlib import Path
import sys

repo_root = Path('c:/Users/NguyenNhan/Desktop/A1')
sys.path.insert(0, str(repo_root / 'src'))
from rladpath.readiness import load_snapshot

config_path = repo_root / 'configs/datasets/UP_f32c7a86a205438c.yaml'
config, manifest, data, graph, actions = load_snapshot(config_path, repo_root)

AG = nx.MultiDiGraph()
for u, v, k, d in graph.edges(keys=True, data=True):
    AG.add_edge(u, v, kind='graph_relation', relation=d.get('relation'))

for a in actions.values():
    AG.add_edge(a['source'], a['target'], kind='action', action_type=a['type'], capability=a.get('capability'))

# Check high value targets in this lab
targets = [n for n, d in graph.nodes(data=True) if 'ADMIN' in d.get('name', '').upper() or 'TARGET' in d.get('name', '').upper()]
users = [n for n, d in graph.nodes(data=True) if d.get('type') == 'User' and 'ADMIN' not in d.get('name', '').upper()]

print(f"AD Lab ({config['dataset_id']}): {graph.number_of_nodes()} nodes, {graph.number_of_edges()} edges, {len(actions)} actions")
print(f"Checking {len(users)} users against {len(targets)} targets in AD Lab...")

found = []
for u in users:
    for t in targets:
        if u == t: continue
        try:
            paths = list(nx.all_shortest_paths(AG, u, t))
            for p in paths[:2]:
                if len(p) >= 2:
                    found.append((u, t, p))
                    break
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            pass

print(f"Found {len(found)} viable paths!")
for u, t, p in found[:15]:
    u_name = graph.nodes[u].get('name')
    t_name = graph.nodes[t].get('name')
    path_names = [graph.nodes[n].get('name', n[:8]) for n in p]
    print(f"  {u_name} -> {t_name} ({len(p)-1} hops):")
    print(f"    {' -> '.join(path_names)}")
