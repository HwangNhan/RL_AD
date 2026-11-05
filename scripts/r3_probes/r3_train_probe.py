import sys, json, time, yaml
sys.path.insert(0, 'src'); sys.path.insert(0, 'scripts')
from r3_build_graph import peak_memory_mib
from rladpath.data import neo4j_jsonl
from rladpath.graph.capability_graph import build_multigraph
from rladpath.actions import scaled_catalog
from rladpath.env import membership_index, legal_cache
from rladpath.experiment_v2 import v22, v23, pilot_v22 as pilot
data, rep = neo4j_jsonl.convert('datasets/ad_r3.jsonl', inherit_ou_aces=True)
g = build_multigraph(data, action_model_version='a3-capabilities-v2')
scaled_catalog.add_extended_edges(g, rep['extended_aces'])
acts = scaled_catalog.build(g, extended=True, prune_add_member=True)
cfg = v22.read_config(); table, pmax = v22.load_table22('configs/r3_action_risk.yaml')
hp = yaml.safe_load(open('configs/v2_2_q_config_frozen_v1.yaml', encoding='utf-8'))['q_learning']
scan = json.load(open('outputs/review3/training/reach_scan_s20261103.json', encoding='utf-8'))
row = next(r for r in scan['candidates'] if r['target'].endswith('-512') and r['shortest_depth'] == 3)
task = {'entry': row['entry'], 'target': row['target'], 'horizon': 3, 'goal_mode': 'OBJECT_CONTROL'}
with membership_index.fast_membership(), legal_cache.fast_legal_actions():
    env = v22.make_env22(cfg, table, pmax, g, acts, task)
    t = time.perf_counter(); dp = v23.solve(env); t_dp = time.perf_counter() - t
    dp_value = dp[env.decision_key(env.initial_state())]['value']
    for spec in sys.argv[1:]:
        episodes, exploration = int(spec.split(':')[0]), spec.split(':')[1]
        t = time.perf_counter(); q, tried, info = v23.train(env, 1, {**hp, 'exploration': exploration}, episodes); t_tr = time.perf_counter() - t
        qv, qg = pilot.exact_policy_value(env, pilot.q_chooser(env, q))
        print(json.dumps({'entry': task['entry'][-4:], 'episodes': episodes, 'exploration': exploration, 'dp_states': len(dp), 'dp_seconds': round(t_dp, 1), 'dp_value': round(dp_value, 3),
                          'train_seconds': round(t_tr, 1), 'q_value': round(qv, 3), 'q_goal_prob': round(qg, 3), 'q_over_dp': round(qv / dp_value, 4),
                          'first_success': info['first_success_episode'], 'train_success_rate': round(info['training_success_rate'], 3),
                          'q_table_states': info['q_table_size'], 'peak_mib': peak_memory_mib()}), flush=True)
