"""Search and print multi-hop attack paths in ADSynth dataset."""
import yaml
import networkx as nx
from pathlib import Path

repo_root = Path(__file__).resolve().parents[1]
config_path = repo_root / 'configs/datasets/UP_9ae74dfe117f4ef2.yaml'
config = yaml.safe_load(config_path.read_text(encoding='utf-8-sig'))

import sys
sys.path.insert(0, str(repo_root / 'src'))
from rladpath.api.intake import graph_artifact

nodes = graph_artifact(config, 'nodes.json', root=repo_root)['items']
edges = graph_artifact(config, 'edges.json', root=repo_root)['items']
actions = graph_artifact(config, 'action_catalog.json', root=repo_root)['items']

G = nx.MultiDiGraph()
for n in nodes:
    G.add_node(n['id'], **n)
for e in edges:
    G.add_edge(e['source'], e['target'], **e)

print(f"Graph loaded: {G.number_of_nodes()} nodes, {G.number_of_edges()} edges, {len(actions)} actions")

da_nodes = [n for n in G.nodes() if 'DOMAIN ADMINS' in G.nodes[n].get('name', '').upper()]
target = da_nodes[0]
target_name = G.nodes[target]['name']
print(f"Target: {target_name} ({target})\n")

users = [n for n in G.nodes() if G.nodes[n].get('type') == 'User' and 'ADMIN' not in G.nodes[n].get('name', '').upper()]

candidates = []
for u in users:
    try:
        paths = list(nx.all_shortest_paths(G, u, target))
        if paths and len(paths[0]) > 2:
            candidates.append({
                'source_id': u,
                'source_name': G.nodes[u]['name'],
                'hops': len(paths[0]) - 1,
                'alternative_paths_count': len(paths),
                'sample_path': paths[0]
            })
    except (nx.NetworkXNoPath, nx.NodeNotFound):
        pass

print(f"Found {len(candidates)} regular users with multi-hop paths to {target_name}:")
for c in candidates[:15]:
    names = [G.nodes[p].get('name', p[:10]) for p in c['sample_path']]
    print(f"  * User: {c['source_name']:30s} | {c['hops']} hops | {c['alternative_paths_count']} paths")
    print(f"    Path: {' -> '.join(names)}")

# Also search for paths to Administrators or Computers
admin_group = 'LAB.LOCAL-S-1-5-32-544'
if admin_group in G:
    print(f"\n--- Checking paths to Administrators Group ({G.nodes[admin_group].get('name')}) ---")
    admin_candidates = []
    for u in users:
        try:
            paths = list(nx.all_shortest_paths(G, u, admin_group))
            if paths and len(paths[0]) > 2:
                admin_candidates.append({
                    'source_id': u,
                    'source_name': G.nodes[u]['name'],
                    'hops': len(paths[0]) - 1,
                    'alternative_paths_count': len(paths),
                    'sample_path': paths[0]
                })
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            pass
    print(f"Found {len(admin_candidates)} users with multi-hop paths to Administrators:")
    for c in admin_candidates[:5]:
        names = [G.nodes[p].get('name', p[:10]) for p in c['sample_path']]
        print(f"  * User: {c['source_name']:30s} | {c['hops']} hops | {c['alternative_paths_count']} paths")
        print(f"    Path: {' -> '.join(names)}")
