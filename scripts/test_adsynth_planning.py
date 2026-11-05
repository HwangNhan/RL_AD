"""Search for reachable attack paths in ADSynth graph across different goal modes and targets."""
import tempfile
import zipfile
from pathlib import Path
import sys

repo_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo_root / 'src'))

from rladpath.data.manifest import generate_manifest
from rladpath.data.loader import load_dataset
from rladpath.graph.capability_graph import build_multigraph
from rladpath.actions.action_model import build_action_candidates
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.planning import plan

def main():
    zip_path = repo_root / 'datasets' / 'adsynth_vul_1k.zip'
    with tempfile.TemporaryDirectory() as tmpdir:
        with zipfile.ZipFile(zip_path, 'r') as zf:
            zf.extractall(tmpdir)
        generate_manifest(tmpdir)
        loaded = load_dataset(tmpdir)
        G = build_multigraph(loaded, action_model_version='a3-capabilities-v2')
        actions = build_action_candidates(G)

    print(f"Graph loaded: {G.number_of_nodes()} nodes, {G.number_of_edges()} edges, {len(actions)} actions")

    targets = [
        ('DOMAIN ADMINS', 'S-1-5-21-883232822-274137685-4173207997-512', 'MEMBERSHIP_REACHED'),
        ('DOMAIN ADMINS', 'S-1-5-21-883232822-274137685-4173207997-512', 'OBJECT_CONTROL'),
        ('ADMINISTRATORS', 'S-1-5-32-544', 'MEMBERSHIP_REACHED'),
        ('ENTERPRISE ADMINS', 'S-1-5-21-883232822-274137685-4173207997-519', 'OBJECT_CONTROL'),
    ]

    all_users = [n for n, d in G.nodes(data=True) if d.get('type') == 'User']
    print(f"Testing paths from {len(all_users)} users...")

    for t_label, t_sid, goal in targets:
        if t_sid not in G:
            continue
        print(f"\n--- Target: {t_label} | Goal: {goal} ---")
        found = 0
        for u in all_users[:100]:
            env = AttackPathEnv(G, actions, u, t_sid, goal_mode=goal, max_steps=8)
            res = plan(env, algorithm='dijkstra', max_states=1000, max_seconds=0.3)
            if res.get('status') == 'found':
                found += 1
                path = res['path']
                u_name = G.nodes[u].get('name')
                print(f"  [+] Path #{found} ({len(path)} steps): {u_name} -> {t_label}")
                for i, aid in enumerate(path):
                    a = actions[aid]
                    s_name = G.nodes.get(a['source'], {}).get('name', a['source'][:14])
                    d_name = G.nodes.get(a['target'], {}).get('name', a['target'][:14])
                    print(f"      Step {i+1}: {a['type']} [{a.get('capability', '')}] : {s_name} -> {d_name}")
                if found >= 3:
                    break
        if found == 0:
            print("  No paths found within budget.")

if __name__ == '__main__':
    main()
