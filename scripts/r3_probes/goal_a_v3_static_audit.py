"""rl_goal_a_action_model_v3_final, step 7: static audit v2 vs v3. Reads only; trains nothing; runs no episode; reads no probability.

    python scripts/r3_probes/goal_a_v3_static_audit.py

For the 41 registered entries and the 2 development entries used by the v2 audits (1026, 1119):
d*_A v2 (registered) and v3, status, H, universe size (actions, AD states) against the locked limits, initial legal actions,
action types on the v3 fewest-hop path, peak RAM of the task build, the v2 chain-collapse dependency (v2 audit), and, where the
unsliced search is small enough, d* without the relevance slice (SPEC_AMENDMENT_2 check).
Writes outputs/review3/rl_goal_a_action_model_v3_final/static_audit_v2_v3.csv and action_space_v3.json.
"""
from collections import Counter
import csv
import json
from pathlib import Path
import sys
import time
import tracemalloc

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'scripts')]
OUT = ROOT / 'outputs/review3/rl_goal_a_action_model_v3_final'
CAP = 8
DEV_MANIFEST = 20261104


def main():
    import yaml
    from rladpath.env.goal_a_v3 import adapter, facts as F, model as M
    from rladpath.experiment_v2 import traditional_baselines_v1 as tb
    adapter.install()
    t0 = time.time()
    loaded, report = F.research_loaded_data(ROOT / 'datasets/ad_r3.jsonl')
    fx = F.facts_from_loaded_data(loaded)
    plan = yaml.safe_load((ROOT / 'outputs/review3/proposal_alignment_final_v1/plan.yaml').read_text(encoding='utf-8'))
    target = plan['goal_semantics']['target']
    tplan = yaml.safe_load((ROOT / 'outputs/review3/training/tuning_plan_v2.yaml').read_text(encoding='utf-8'))
    pool = [*tplan['split']['report_entries'], *tplan['split']['tuning_entries']]
    group_of = {str(t): str(g) for g, ts in plan['tasks']['groups'].items() for t in ts}
    tails = [str(t) for ts in plan['tasks']['groups'].values() for t in ts] + ['1026', '1119']
    sens = json.loads((ROOT / 'outputs/review3/rl_goal_a_model_completion_v1/goal_a_path_sensitivity.json').read_text(encoding='utf-8'))
    chain_only = {r['entry'] for r in sens['rows'] if r['strict_d_star'] is None}
    NA, NG, NH = M.relevance(fx, target)
    rows = []
    for tail in tails:
        entry = next(x for x in pool if x.endswith('-' + tail))
        tracemalloc.start()
        t = time.time()
        task = M.build_task(fx, entry, target, DEV_MANIFEST, cap=CAP, scope={'audit': 'static'})
        build_s = time.time() - t
        peak = tracemalloc.get_traced_memory()[1] / 1048576
        tracemalloc.stop()
        row = {'entry': tail, 'group': group_of.get(tail, 'dev'), 'v2_d_star_a': plan['tasks']['d_star_a'].get(tail), 'v2_paths_all_chain_collapsed': tail in chain_only,
               'v3_status': task['status'], 'v3_d_star': task.get('d_star'), 'v3_horizon': task.get('horizon'), 'universe_actions': len(task.get('actions') or {}),
               'universe_states': task.get('universe_states'), 'build_seconds': round(build_s, 2), 'build_peak_mib': round(peak, 1), 'reason': task.get('reason', '')}
        base = M.V3Base(fx, entry, target, CAP)
        row['initial_legal'] = len(base.get_available_actions(base.initial_state()))
        unsliced = M.V3Base(fx, entry, target, CAP, sliced=False)
        row['initial_legal_unsliced'] = len(unsliced.get_available_actions(unsliced.initial_state()))
        try:
            d_un, _ = M.d_star(unsliced, min(CAP, (task.get('d_star') or CAP)), max_states=150_000)
            row['unsliced_d_star_check'] = 'equal' if d_un == task.get('d_star') else f'differs:{d_un}'
        except M.SpaceExplosion:
            row['unsliced_d_star_check'] = 'too_large_to_check'
        if task['status'] == 'valid':
            env = M.make_env(fx, entry, target, task)
            path = tb.fewest_hop_path(env)
            row['v3_fewest_hop_path_types'] = ' > '.join(f"{env.actions_dict[a]['type']}:{env.actions_dict[a]['capability']}" for a in path) if path else ''
            row['universe_types'] = json.dumps(dict(Counter(f"{v['type']}|{v['capability']}" for v in task['actions'].values())), sort_keys=True)
        rows.append(row)
        print(json.dumps(row)[:400], flush=True)
    status = Counter(r['v3_status'] for r in rows)
    summary = {'dataset': 'datasets/ad_r3.jsonl', 'model': M.MODEL_VERSION, 'target': target, 'cap_hops': CAP, 'facts': {
                   'nodes': len(fx.types), 'rights': len(fx.rights), 'rights_by_right': dict(Counter(r for _, r, _ in fx.rights)), 'admin_to': len(fx.admin_to),
                   'sessions': len(fx.sessions), 'aces_skipped': fx.notes['aces_skipped']},
               'ou_inheritance_v3': report['v3_ou_inheritance'], 'relevance_slice': {'needed_accounts': len(NA), 'needed_groups': len(NG), 'needed_hosts': len(NH)},
               'status_counts': dict(status), 'd_star_v3_counts': dict(Counter(str(r['v3_d_star']) for r in rows)),
               'entries_v2_chain_only': sorted(chain_only), 'limits': {'max_universe_states': M.MAX_UNIVERSE_STATES, 'max_universe_actions': M.MAX_UNIVERSE_ACTIONS},
               'max_universe_states': max((r['universe_states'] or 0) for r in rows), 'max_universe_actions': max(r['universe_actions'] for r in rows),
               'max_build_peak_mib': max(r['build_peak_mib'] for r in rows), 'seconds': round(time.time() - t0, 1)}
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / 'static_audit_v2_v3.csv', 'w', newline='', encoding='utf-8') as handle:
        keys = sorted({k for r in rows for k in r})
        w = csv.DictWriter(handle, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
    (OUT / 'action_space_v3.json').write_text(json.dumps(summary, indent=1), encoding='utf-8')
    print(json.dumps(summary, indent=1)[:3000])


if __name__ == '__main__':
    main()
