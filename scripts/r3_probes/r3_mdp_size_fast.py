import sys, json, time
sys.path.insert(0, 'src'); sys.path.insert(0, 'scripts')
from r3_build_graph import peak_memory_mib
from rladpath.data import neo4j_jsonl
from rladpath.graph.capability_graph import build_multigraph
from rladpath.actions import scaled_catalog
from rladpath.env import membership_index, legal_cache
from rladpath.experiment_v2 import v22, adaptive_gate as ag
data, rep = neo4j_jsonl.convert('datasets/ad_r3.jsonl', inherit_ou_aces=True)
g = build_multigraph(data, action_model_version='a3-capabilities-v2')
scaled_catalog.add_extended_edges(g, rep['extended_aces'])
acts = scaled_catalog.build(g, extended=True, prune_add_member=True)
cfg = v22.read_config()
table, pmax = v22.load_table22('configs/r3_action_risk.yaml')
D = 'S-1-5-21-883232822-274137685-4173207997'
task = {'entry': D + '-1013', 'target': D + '-512', 'goal_mode': 'OBJECT_CONTROL'}
with membership_index.fast_membership(), legal_cache.fast_legal_actions():
    for H in map(int, sys.argv[1:]):
        env = v22.make_env22(cfg, table, pmax, g, acts, {**task, 'horizon': H})
        t = time.perf_counter()
        try:
            dp = ag.solve_with_action_values(env)
            init = env.decision_key(env.initial_state())
            v = dp.get(init)
            info = {'decision_states': len(dp), 'initial_entry': str(v)[:300]}
        except Exception as e:
            info = {'error': repr(e)[:200]}
        print(json.dumps({'H': H, 'sliced_actions': len(env.actions_dict), 'seconds': round(time.perf_counter() - t, 2), **info,
                          'peak_mib': peak_memory_mib()}, default=str), flush=True)
