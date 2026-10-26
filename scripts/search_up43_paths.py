"""Search multi-hop attack paths in UP_43e41dd21ecb4860."""
import collections
from pathlib import Path
import sys
import yaml
import networkx as nx

repo_root = Path('c:/Users/NguyenNhan/Desktop/A1')
sys.path.insert(0, str(repo_root / 'src'))

from rladpath.api.intake import graph_artifact

config = yaml.safe_load((repo_root / 'configs/datasets/UP_43e41dd21ecb4860.yaml').read_text(encoding='utf-8-sig'))
nodes = graph_artifact(config, 'nodes.json', root=repo_root)['items']
edges = graph_artifact(config, 'edges.json', root=repo_root)['items']
actions = graph_artifact(config, 'action_catalog.json', root=repo_root)['items']

G = nx.MultiDiGraph()
for n in nodes: G.add_node(n['id'], **n)
for e in edges: G.add_edge(e['source'], e['target'], **e)

AG = nx.MultiDiGraph()
for u, v, k, d in G.edges(keys=True, data=True):
    rel = d.get('relation')
    AG.add_edge(u, v, kind='graph_relation', relation=rel)

for a in actions:
    # Exclude the bulk 31k kerberoast for clean path tracing
    if a['type'] == 'KERBEROAST':
        continue
    s = a['source']
    t = a['target']
    AG.add_edge(s, t, kind='action', action_id=a['id'], action_type=a['type'], capability=a.get('capability'))

print(f"Graph loaded: {len(G)} nodes, {G.number_of_edges()} edges, {len(actions)} actions")
print(f"Attack Graph (excluding synthetic Kerberoast): {AG.number_of_nodes()} nodes, {AG.number_of_edges()} edges")

# High value targets
da_nodes = [n for n in G.nodes() if 'DOMAIN ADMINS@' in G.nodes[n].get('name', '').upper()]
admin_nodes = [n for n in G.nodes() if 'ADMINISTRATORS@' in G.nodes[n].get('name', '').upper()]
dc_nodes = [n for n in G.nodes() if 'DC' in G.nodes[n].get('name', '').upper() and G.nodes[n].get('type') == 'Computer']
domain_nodes = [n for n in G.nodes() if G.nodes[n].get('type') == 'Domain']

targets = {
    'Domain Admins': da_nodes[0],
    'Administrators': admin_nodes[0],
    'Domain (DCSync)': domain_nodes[0],
}
for dc in dc_nodes[:3]:
    targets[f"DC ({G.nodes[dc].get('name')})"] = dc

# Users
users = [n for n, d in G.nodes(data=True) if d.get('type') == 'User' and 'ADMIN' not in d.get('name', '').upper()]

print("\n--- Searching for attack paths with session credential access & admin access ---")
found_scenarios = []
for t_label, t_sid in targets.items():
    for u in users:
        try:
            paths = list(nx.all_shortest_paths(AG, u, t_sid))
            for p in paths[:3]:
                action_steps = []
                for i in range(len(p) - 1):
                    n1, n2 = p[i], p[i+1]
                    ed = AG.get_edge_data(n1, n2)
                    act_edges = [e for e in ed.values() if e.get('kind') == 'action']
                    if act_edges:
                        action_steps.append((n1, n2, act_edges[0]))
                if len(action_steps) >= 2 and len(p) >= 3:
                    found_scenarios.append({
                        'user_sid': u,
                        'user_name': G.nodes[u].get('name'),
                        'target_sid': t_sid,
                        'target_label': t_label,
                        'target_name': G.nodes[t_sid].get('name'),
                        'path': p,
                        'action_steps': action_steps,
                        'hops': len(p) - 1,
                        'action_count': len(action_steps)
                    })
                    break
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            pass

print(f"Total multi-action attack paths found: {len(found_scenarios)}")
for sc in found_scenarios[:10]:
    print(f"\n[+] User {sc['user_name']} -> {sc['target_label']} ({sc['hops']} hops, {sc['action_count']} attack actions):")
    p = sc['path']
    for i in range(len(p) - 1):
        n1, n2 = p[i], p[i+1]
        ed = AG.get_edge_data(n1, n2)
        act_edges = [e for e in ed.values() if e.get('kind') == 'action']
        if act_edges:
            a = act_edges[0]
            print(f"    Step {i+1} [ACTION ]: {a['action_type']:25s} [{a.get('capability')}] -> {G.nodes[n2].get('name')}")
        else:
            rel = [e for e in ed.values() if e.get('kind') == 'graph_relation'][0]
            print(f"    Step {i+1} [PASSIVE]: {rel.get('relation'):25s} -> {G.nodes[n2].get('name')}")
