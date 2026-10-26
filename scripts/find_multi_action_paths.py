import networkx as nx
import yaml
from pathlib import Path
import sys

repo_root = Path('c:/Users/NguyenNhan/Desktop/A1')
sys.path.insert(0, str(repo_root / 'src'))
from rladpath.data.loader import load_dataset
from rladpath.graph.capability_graph import build_multigraph
from rladpath.actions.action_model import build_action_candidates

config = yaml.safe_load((repo_root / 'configs/datasets/UP_9ae74dfe117f4ef2.yaml').read_text(encoding='utf-8-sig'))
loaded = load_dataset(repo_root / config['dataset_dir'])
G = build_multigraph(loaded, action_model_version='a1-capabilities-v2')
actions = build_action_candidates(G)

AG = nx.MultiDiGraph()
for u, v, k, d in G.edges(keys=True, data=True):
    rel = d.get('relation')
    AG.add_edge(u, v, kind='graph_relation', relation=rel)

for aid, act in actions.items():
    s = act['source']
    t = act['target']
    AG.add_edge(s, t, kind='action', action_id=aid, action_type=act['type'], capability=act.get('capability'))

# Check all shortest paths between all pairs of (user, high-value node)
users = [n for n, d in G.nodes(data=True) if d.get('type') == 'User' and 'ADMIN' not in d.get('name', '').upper()]
targets = [n for n, d in G.nodes(data=True) if d.get('type') in ('Domain', 'Computer') and ('DC' in d.get('name', '').upper() or d.get('type') == 'Domain')]

multi_action_paths = []
for u in users:
    for t in targets:
        try:
            paths = list(nx.all_shortest_paths(AG, u, t))
            for p in paths[:3]:
                actions_in_p = []
                for i in range(len(p)-1):
                    ed = AG.get_edge_data(p[i], p[i+1])
                    acts = [e for e in ed.values() if e.get('kind') == 'action']
                    if acts:
                        actions_in_p.append(acts[0])
                if len(actions_in_p) >= 2:
                    multi_action_paths.append((u, t, p, actions_in_p))
                    break
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            pass
    if len(multi_action_paths) >= 10:
        break

print(f"Found {len(multi_action_paths)} multi-action attack paths!")
for u, t, p, acts in multi_action_paths[:5]:
    u_name = G.nodes[u].get('name')
    t_name = G.nodes[t].get('name')
    print(f"\nUser {u_name} -> Target {t_name} ({len(p)-1} total hops, {len(acts)} actions):")
    for a in acts:
        print(f"   Action: {a['action_type']} [{a.get('capability')}]")
