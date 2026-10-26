"""Analyze attack actions and find viable multi-hop attack scenarios in ADSynth UP_9ae74dfe117f4ef2."""
import collections
import json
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
for n in nodes:
    G.add_node(n['id'], **n)
for e in edges:
    G.add_edge(e['source'], e['target'], **e)

actions_dict = {a['id']: a for a in actions}

# Target: Domain Admins
da_nodes = [n for n in G.nodes() if 'DOMAIN ADMINS@' in G.nodes[n].get('name', '').upper()]
da = da_nodes[0]
print(f"Domain Admins SID: {da}")

# What actions target Domain Admins or incoming groups?
print("\n--- Actions where target is Domain Admins ---")
for a in actions:
    if a['target'] == da:
        s_name = G.nodes[a['source']].get('name', a['source'])
        print(f"  {a['type']} [{a.get('capability')}]: {s_name} ({G.nodes[a['source']].get('type')}) -> DA")

# DCSync action
print("\n--- DCSync actions ---")
for a in actions:
    if a['type'] == 'DIRECTORY_REPLICATION_ACCESS':
        s_name = G.nodes[a['source']].get('name', a['source'])
        t_name = G.nodes[a['target']].get('name', a['target'])
        print(f"  DCSync: {s_name} -> {t_name}")

# AdminTo actions
print("\n--- ADMIN_ACCESS actions ---")
for a in actions:
    if a['type'] == 'ADMIN_ACCESS':
        s_name = G.nodes[a['source']].get('name', a['source'])
        t_name = G.nodes[a['target']].get('name', a['target'])
        print(f"  AdminTo: {s_name} -> {t_name}")

# Build capability graph where edges are ACTION candidates (directed attack steps)
# In addition to MemberOf which gives passive privilege expansion.
print(f"\nTotal actions in catalog: {len(actions)}")

# Check incoming actions to Administrators group
admin_group = [n for n in G.nodes() if 'ADMINISTRATORS@' in G.nodes[n].get('name', '').upper()][0]
print(f"\n--- Actions targeting Administrators ({G.nodes[admin_group].get('name')}) ---")
for a in actions:
    if a['target'] == admin_group:
        s_name = G.nodes[a['source']].get('name', a['source'])
        print(f"  {a['type']} [{a.get('capability')}]: {s_name} ({G.nodes[a['source']].get('type')}) -> Administrators")

# Check incoming actions to Enterprise Admins
ea_group = [n for n in G.nodes() if 'ENTERPRISE ADMINS@' in G.nodes[n].get('name', '').upper()][0]
print(f"\n--- Actions targeting Enterprise Admins ({G.nodes[ea_group].get('name')}) ---")
for a in actions:
    if a['target'] == ea_group:
        s_name = G.nodes[a['source']].get('name', a['source'])
        print(f"  {a['type']} [{a.get('capability')}]: {s_name} ({G.nodes[a['source']].get('type')}) -> EA")

# Check all CONTROL_OBJECT targets
co_targets = collections.Counter(G.nodes[a['target']].get('name') for a in actions if a['type'] == 'CONTROL_OBJECT')
print(f"\n--- Top 20 CONTROL_OBJECT targets ---")
for target_name, count in co_targets.most_common(20):
    print(f"  {target_name}: {count} actions")

# Check sources of CONTROL_OBJECT actions
co_sources = collections.Counter((G.nodes[a['source']].get('type'), G.nodes[a['source']].get('name')) for a in actions if a['type'] == 'CONTROL_OBJECT')
print(f"\n--- CONTROL_OBJECT sources ---")
for (stype, sname), count in co_sources.most_common(20):
    print(f"  {stype} {sname}: {count} actions")
