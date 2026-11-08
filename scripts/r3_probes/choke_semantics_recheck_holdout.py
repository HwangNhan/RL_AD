"""Recomputes goal reachability for the recorded holdout removals. No training and no DP: it reads the removed edge lists of the locked
artifacts and writes a NEW file next to them in choke_semantics_alignment_v1. Locked artifacts are not touched.

    PYTHONPATH=src python scripts/r3_probes/choke_semantics_recheck_holdout.py

A row with P(goal) > 0 after removal is reachable by definition, so only rows the old field marked unreachable need a search.
"""
import csv
import gzip
import json
from pathlib import Path
import statistics as st
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'scripts')]
G = ROOT / 'outputs/reward_reference_v2_grounded'
OUT = ROOT / 'outputs/review3/choke_semantics_alignment_v1'
SECONDS_PER_SEARCH = 120.0


def main():
    import yaml
    import reward_grounded_v2_final as final
    from rladpath.env import membership_index
    from rladpath.experiment_v2 import choke_semantics_v1 as cs
    plan, pilot_plan, _ = final.load_plan()
    groups = {int(g): [str(t) for t in tasks] for g, tasks in plan['phase4_holdout']['groups'].items()}
    manifests = list(plan['phase4_holdout']['manifests'])
    with gzip.open(G / 'final_evaluation_v1/final_runs.jsonl.gz', 'rt', encoding='utf-8') as handle:
        hold = [r for r in map(json.loads, handle) if r.get('kind') == 'hold']
    with open(G / 'baseline_alignment_v1/traditional_baseline_results.csv', encoding='utf-8', newline='') as handle:
        traditional = list(csv.DictReader(handle))
    columns = list(traditional[0])
    removed_col = {m: [c for c in columns if c.startswith(m) and ('top3' in c or 'removed' in c) and 'padded' not in c] for m in ('dijkstra_hop', 'greedy_topo')}
    rows = []
    for record in hold:
        for key, value in record['remediation'].items():
            rows.append({'method': 'q_c5' if key.startswith('rl_s') else key, 'seed': key[4:] if key.startswith('rl_s') else '', 'manifest': int(record['manifest_seed']), 'entry': str(record['entry']), 'removed': value['removed'], 'old': bool(value['goal_unreachable'])})
    for row in traditional:
        for method in ('dijkstra_hop', 'greedy_topo'):
            rows.append({'method': method, 'seed': '', 'manifest': int(row['manifest_seed']), 'entry': str(row['entry']), 'removed': row[removed_col[method][0]].split(), 'old': row[f'{method}_goal_unreachable'] == 'True'})
    memo, envs, started = {}, {}, perf_counter()
    with membership_index.fast_membership():
        for row in rows:
            if not row['old']:
                row['reachability'], row['explored'] = 'reachable_by_positive_p_goal', None
                continue
            key = (row['entry'], frozenset(row['removed']))
            if key not in memo:
                env = envs.get(row['entry'])
                if env is None:
                    env, _, _, _ = final.build_env(plan, pilot_plan, row['manifest'], row['entry'], True)
                    envs[row['entry']] = env
                memo[key] = cs.goal_reachability(env, row['removed'], deadline=perf_counter() + SECONDS_PER_SEARCH)
            row['reachability'], row['explored'] = memo[key]['status'], memo[key]['explored_state_count']
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / 'holdout_reachability_recheck.csv', 'w', encoding='utf-8', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(['method', 'seed', 'manifest', 'entry', 'old_goal_unreachable_dp_p_goal_zero', 'reachability_within_H', 'explored_states', 'removed_action_ids'])
        for row in rows:
            writer.writerow([row['method'], row['seed'], row['manifest'], row['entry'], row['old'], row['reachability'], row['explored'], ' '.join(row['removed'])])

    def share(method, field):
        chosen = [r for r in rows if r['method'] == method]
        table = {}
        for r in chosen:
            table.setdefault((r['manifest'], r['entry']), []).append(field(r))
        if any(v is None for values in table.values() for v in values):
            return None
        return st.mean(st.mean(st.mean(float(st.mean(table[(m, t)])) for t in tasks) for m in manifests) for tasks in groups.values())

    def counts(method):
        chosen = [r for r in rows if r['method'] == method]
        return {'rows': len(chosen), 'old_true': sum(r['old'] for r in chosen), 'unreachable': sum(r['reachability'] == 'unreachable' for r in chosen),
                'old_true_but_reachable': sum(r['old'] and r['reachability'] == 'reachable' for r in chosen), 'inconclusive': sum(r['reachability'] == 'inconclusive' for r in chosen)}
    summary = {'plan': 'final_evaluation_v1/plan.yaml, baseline_alignment_v1/traditional_baseline_results.csv', 'horizon': plan['phase4_holdout']['horizon'], 'seconds': round(perf_counter() - started, 1), 'searches': len(memo),
               'methods': {m: {**counts(m), 'old_share_dp_p_goal_zero': share(m, lambda r: 1.0 if r['old'] else 0.0),
                               'new_share_unreachable_within_H': share(m, lambda r: None if r['reachability'] == 'inconclusive' else (1.0 if r['reachability'] == 'unreachable' else 0.0))} for m in ('q_c5', 'dijkstra_stop', 'greedy', 'dijkstra_hop', 'greedy_topo')}}
    (OUT / 'holdout_reachability_recheck.json').write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False))
    del yaml


if __name__ == '__main__':
    main()
