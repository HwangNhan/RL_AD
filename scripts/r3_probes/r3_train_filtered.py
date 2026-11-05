"""R3 probe: Q-learning on one ad_r3 task with the training-only goal filter; the policy is evaluated on the UNFILTERED env against
its exact DP.  python scripts/r3_probes/r3_train_filtered.py <episodes>:<exploration>:<seed> ...  (prints one JSON line per run)"""
import json
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src')); sys.path.insert(0, str(ROOT / 'scripts'))
from r3_build_graph import peak_memory_mib  # noqa: E402
from rladpath.actions import scaled_catalog  # noqa: E402
from rladpath.data import neo4j_jsonl  # noqa: E402
from rladpath.env import legal_cache, membership_index  # noqa: E402
from rladpath.env.goal_filter import GoalFilteredEnv  # noqa: E402
from rladpath.experiment_v2 import pilot_v22 as pilot, v22, v23  # noqa: E402
from rladpath.graph.capability_graph import build_multigraph  # noqa: E402

ENTRY_SUFFIX = '-1026'
data, rep = neo4j_jsonl.convert(ROOT / 'datasets/ad_r3.jsonl', inherit_ou_aces=True)
g = build_multigraph(data, action_model_version='a3-capabilities-v2')
scaled_catalog.add_extended_edges(g, rep['extended_aces'])
acts = scaled_catalog.build(g, extended=True, prune_add_member=True)
cfg = v22.read_config(); table, pmax = v22.load_table22(ROOT / 'configs/r3_action_risk.yaml')
hp = yaml.safe_load(open(ROOT / 'configs/v2_2_q_config_frozen_v1.yaml', encoding='utf-8'))['q_learning']
scan = json.load(open(ROOT / 'outputs/review3/training/reach_scan_s20261103.json', encoding='utf-8'))
row = next(r for r in scan['candidates'] if r['target'].endswith('-512') and r['entry'].endswith(ENTRY_SUFFIX))
task = {'entry': row['entry'], 'target': row['target'], 'horizon': row['shortest_depth'], 'goal_mode': 'OBJECT_CONTROL'}
with membership_index.fast_membership(), legal_cache.fast_legal_actions():
    env = v22.make_env22(cfg, table, pmax, g, acts, task)
    t = time.perf_counter(); dp = v23.solve(env); t_dp = time.perf_counter() - t
    dp_value = dp[env.decision_key(env.initial_state())]['value']
    for spec in sys.argv[1:]:
        episodes, exploration, seed = spec.split(':')
        wrapped = GoalFilteredEnv(env)
        t = time.perf_counter()
        q, tried, info = v23.train(wrapped, int(seed), {**hp, 'exploration': exploration}, int(episodes))
        t_tr = time.perf_counter() - t
        counter = {'fallback_states': set()}
        qv, qg = pilot.exact_policy_value(env, pilot.q_chooser(env, q, counter))
        s0 = env.initial_state()
        print(json.dumps({'entry': task['entry'][-4:], 'horizon': task['horizon'], 'episodes': int(episodes), 'exploration': exploration, 'seed': int(seed),
                          'dp_states': len(dp), 'dp_seconds': round(t_dp, 1), 'dp_value': round(dp_value, 3),
                          'legal_at_start': len(env.legal_actions(s0)), 'offered_at_start': len(wrapped.legal_actions(s0)),
                          'train_seconds': round(t_tr, 1), 'first_success': info['first_success_episode'],
                          'train_success_rate': round(info['training_success_rate'], 4), 'q_table_states': info['q_table_size'],
                          'q_value_on_unfiltered_env': round(qv, 3), 'q_goal_probability': round(qg, 4), 'q_over_dp': round(qv / dp_value, 4),
                          'fallback_states_on_eval': len(counter['fallback_states']), 'filter_stats': wrapped.stats,
                          'peak_mib': peak_memory_mib()}), flush=True)
