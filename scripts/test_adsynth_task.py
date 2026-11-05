"""Test AttackPathEnv and planning on ADSynth task."""
import yaml
from pathlib import Path
import sys

repo_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo_root / 'src'))

from rladpath.api.intake import graph_artifact
from rladpath.graph.capability_graph import build_multigraph
from rladpath.actions.action_model import build_action_candidates
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.planning import plan

def main():
    config_path = repo_root / 'configs/datasets/UP_9ae74dfe117f4ef2.yaml'
    config = yaml.safe_load(config_path.read_text(encoding='utf-8-sig'))

    nodes = graph_artifact(config, 'nodes.json', root=repo_root)['items']
    edges = graph_artifact(config, 'edges.json', root=repo_root)['items']
    actions = graph_artifact(config, 'action_catalog.json', root=repo_root)['items']

    # Build multigraph from edges directly
    import networkx as nx
    G = nx.MultiDiGraph()
    for n in nodes:
        G.add_node(n['id'], **n)
    for e in edges:
        G.add_edge(e['source'], e['target'], **e)

    act_map = {a['id']: a for a in actions}

    u = 'S-1-5-21-883232822-274137685-4173207997-1115'  # PCHERNAY00105
    target = 'S-1-5-21-883232822-274137685-4173207997-512'  # DOMAIN ADMINS

    env = AttackPathEnv(G, act_map, u, target, goal_mode='MEMBERSHIP_REACHED', max_steps=6)
    initial_actions = env.get_available_actions(env.initial_state())
    print(f"Initial legal actions for PCHERNAY: {len(initial_actions)}")

    res = plan(env, algorithm='dijkstra', max_states=2000, max_seconds=2.0)
    print(f"Plan result status: {res.get('status')}")
    if res.get('status') == 'found':
        path = res['path']
        print(f"Path found! Length: {len(path)} steps:")
        for i, aid in enumerate(path):
            act = act_map[aid]
            s_name = G.nodes.get(act['source'], {}).get('name', act['source'][:15])
            d_name = G.nodes.get(act['target'], {}).get('name', act['target'][:15])
            print(f"   Step {i+1}: {act['type']} ({act.get('capability', '')}): {s_name} -> {d_name}")

if __name__ == '__main__':
    main()
