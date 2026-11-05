"""Acceptance + summary of a reward_reference_v1_base pilot (read-only; computes nothing new about the MDP).

    python scripts/reward_reference_pilot_report.py <pilot dir>

Reads <pilot dir>/pilot_plan.yaml and <pilot dir>/pilot/results.jsonl. Writes <pilot dir>/PILOT_SUMMARY.csv and
<pilot dir>/pilot_acceptance.json (the numbers PILOT_REPORT.md quotes). Tolerance for every float comparison: TOL.
"""
from __future__ import annotations

import csv
import hashlib
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
TOL = 1e-9  # absolute, on unrounded values; returns are O(100), so this is ~1e-11 relative
BASELINES = ('dp', 'maxprob_replan', 'random_in_filter', 'random_unfiltered')


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def stats(values):
    return {'n': len(values), 'mean': statistics.fmean(values), 'min': min(values), 'max': max(values),
            'stdev': statistics.stdev(values) if len(values) > 1 else 0.0}


def main(pilot_dir):
    pilot_dir = Path(pilot_dir)
    plan = yaml.safe_load(open(pilot_dir / 'pilot_plan.yaml', encoding='utf-8'))
    r3 = yaml.safe_load(open(ROOT / plan['r3_plan'], encoding='utf-8'))
    entries = r3['split']['tuning_entries']
    seeds, checkpoints = plan['q_learning']['seeds'], plan['q_learning']['checkpoints']
    results_path = pilot_dir / 'pilot' / 'results.jsonl'
    rows = [json.loads(line) for line in open(results_path, encoding='utf-8')] if results_path.exists() else []
    acceptance = {'tolerance_abs': TOL}

    # ---- hashes (same mechanism as the run: plan locks + R3 input/code locks) ----------------------------------------
    acceptance['hash_mismatches'] = [p for p, d in plan['locked'].items() if sha256(ROOT / p) != d]
    for key in ('dataset', 'risk_table', 'env_config', 'task_source'):
        if sha256(ROOT / r3[key]['path']) != r3[key]['sha256']:
            acceptance['hash_mismatches'].append(r3[key]['path'])
    acceptance['hash_mismatches'] += [p for p, d in (r3.get('code') or {}).items() if sha256(ROOT / p) != d]

    # ---- completeness ---------------------------------------------------------------------------------------------
    task_rows, seed_rows = {}, {}
    duplicates = []
    for r in rows:
        key = (r['entry'], r['seed'])
        target = task_rows if r['seed'] is None else seed_rows
        if key in target:
            duplicates.append(key)
        target[key] = r
    expected_tasks = len(entries)
    expected_seed_runs = len(entries) * len(seeds)
    status = defaultdict(int)
    for entry in entries:
        r = task_rows.get((entry, None))
        status['task_' + ('missing' if r is None else r['status'])] += 1
        for seed in seeds:
            s = seed_rows.get((entry, seed))
            if s is None:
                status['seed_' + ('not_run_dp_inconclusive' if r is not None and r['status'] != 'complete' else 'missing')] += 1
            else:
                complete = s['status'] == 'complete' and [c['episode'] for c in s['curve']] == checkpoints
                status['seed_' + ('complete' if complete else 'failed_or_incomplete_curve')] += 1
    acceptance.update({'expected_task_rows': expected_tasks, 'expected_seed_runs': expected_seed_runs, 'status_counts': dict(status),
                       'duplicate_rows': [list(k) for k in duplicates]})

    # ---- consistency checks on unrounded values ---------------------------------------------------------------------
    checks = defaultdict(list)
    complete_tasks = [e for e in entries if task_rows.get((e, None), {}).get('status') == 'complete']
    for entry in complete_tasks:  # pilot 2 marks single policy evaluations or Q checkpoints `inconclusive` (evaluation deadline)
        t = task_rows[(entry, None)]
        for p in t['policies']:
            if p.get('status', 'complete') != 'complete':
                checks['inconclusive_evaluations'].append({'entry': entry, 'policy': p['policy']})
        for seed in seeds:
            for c in (seed_rows.get((entry, seed)) or {}).get('curve', []):
                if c.get('status', 'complete') != 'complete':
                    checks['inconclusive_evaluations'].append({'entry': entry, 'policy': f'q@{c["episode"]}/s{seed}'})
        t['policies'] = [p for p in t['policies'] if p.get('status', 'complete') == 'complete']
        for seed in seeds:
            if (entry, seed) in seed_rows:
                seed_rows[(entry, seed)]['curve'] = [c for c in seed_rows[(entry, seed)]['curve'] if c.get('status', 'complete') == 'complete']
    for entry in complete_tasks:
        t = task_rows[(entry, None)]
        dp_value, horizon = t['dp_value'], t['horizon']
        for p in t['policies']:
            excess = p['return'] - dp_value
            if excess > TOL:
                checks['exceeds_dp'].append({'entry': entry, 'policy': p['policy'], 'excess': excess})
            if p['actions_identity_error'] > TOL:
                checks['identity'].append({'entry': entry, 'policy': p['policy'], 'error': p['actions_identity_error']})
            if not p.get('expected_actions_from_identity') and abs(p['expected_actions'] - horizon) > TOL:
                checks['actions_not_equal_horizon'].append({'entry': entry, 'policy': p['policy'], 'expected_actions': p['expected_actions']})
        for seed in seeds:
            s = seed_rows.get((entry, seed))
            for c in (s or {}).get('curve', []):
                if c['return'] - dp_value > TOL:
                    checks['exceeds_dp'].append({'entry': entry, 'policy': f'q_learning@{c["episode"]}/seed{seed}', 'excess': c['return'] - dp_value})
                if c['actions_identity_error'] > TOL:
                    checks['identity'].append({'entry': entry, 'policy': f'q@{c["episode"]}/s{seed}', 'error': c['actions_identity_error']})
                if abs(c['expected_actions'] - horizon) > TOL:
                    checks['actions_not_equal_horizon'].append({'entry': entry, 'policy': f'q@{c["episode"]}/s{seed}',
                                                                'expected_actions': c['expected_actions']})
    acceptance['checks'] = {k: checks.get(k, []) for k in ('exceeds_dp', 'identity', 'actions_not_equal_horizon', 'inconclusive_evaluations')}
    acceptance['horizons'] = sorted({task_rows[(e, None)]['horizon'] for e in complete_tasks})

    # ---- per task summary + groups ---------------------------------------------------------------------------------
    csv_rows, signature = [], defaultdict(list)
    for entry in complete_tasks:
        t = task_rows[(entry, None)]
        by = {p['policy']: p for p in t['policies']}
        q = {cp: [c for seed in seeds for c in (seed_rows.get((entry, seed)) or {}).get('curve', []) if c['episode'] == cp]
             for cp in checkpoints}
        seeds_done = [s for s in seeds if (entry, s) in seed_rows]
        for name in BASELINES:
            if name not in by:  # inconclusive evaluation, counted in checks
                csv_rows.append({'entry': entry, 'horizon': t['horizon'], 'policy': name, 'status': 'inconclusive'})
                continue
            p = by[name]
            csv_rows.append({'entry': entry, 'horizon': t['horizon'], 'status': 'complete', 'policy': name, 'episodes': '', 'seeds': '', 'goal_probability_mean': p['goal_probability'],
                             'goal_probability_min': p['goal_probability'], 'goal_probability_max': p['goal_probability'],
                             'return_mean': p['return'], 'expected_actions': p['expected_actions'],
                             'expected_actions_source': 'identity' if p.get('expected_actions_from_identity') else 'direct',
                             'gap_to_dp_return': p['return'] - t['dp_value'], 'fallback_states': p.get('fallback_states', ''),
                             'train_seconds': '', 'dp_solve_seconds': p.get('dp_solve_seconds', ''),
                             'exact_evaluation_seconds': p['seconds']})
        for cp, curve in q.items():
            if not curve:
                continue
            train = [s['training_seconds'] - sum(c['seconds'] for c in s['curve']) for s in (seed_rows[(entry, sd)] for sd in seeds_done)]
            csv_rows.append({'entry': entry, 'horizon': t['horizon'], 'status': 'complete', 'policy': 'q_learning', 'episodes': cp,
                             'seeds': len(curve),
                             'goal_probability_mean': statistics.fmean(c['goal_probability'] for c in curve),
                             'goal_probability_min': min(c['goal_probability'] for c in curve),
                             'goal_probability_max': max(c['goal_probability'] for c in curve),
                             'return_mean': statistics.fmean(c['return'] for c in curve),
                             'expected_actions': statistics.fmean(c['expected_actions'] for c in curve), 'expected_actions_source': 'direct',
                             'gap_to_dp_return': statistics.fmean(c['return'] for c in curve) - t['dp_value'],
                             'fallback_states': f"{sum(c['fallback_states'] for c in curve)} over {len(curve)} seeds",
                             'train_seconds': (f'{statistics.fmean(train):.1f} (full {plan["q_learning"]["episodes"]} episodes, mean)'
                                               if cp == checkpoints[-1] else ''),
                             'dp_solve_seconds': '', 'exact_evaluation_seconds': statistics.fmean(c['seconds'] for c in curve)})
        sig = (tuple(round(by[n]['return'], 9) if n in by else None for n in BASELINES),
               tuple(round(c['return'], 9) for cp in checkpoints for c in q[cp]))
        signature[sig].append(entry)
    groups = sorted(signature.values())
    acceptance['groups'] = {'criterion': 'identical unrounded-to-1e-9 returns of all 5 baselines and of every Q checkpoint of every seed',
                            'count': len(groups), 'members': [[e[-4:] for e in g] for g in groups]}

    # ---- Q vs baselines (per task, then over groups: one representative per group) ----------------------------------
    comparisons = {}
    for cp in checkpoints:
        per_task = {}
        for entry in complete_tasks:
            t = task_rows[(entry, None)]
            by = {p['policy']: p['goal_probability'] for p in t['policies']}
            curve = [c['goal_probability'] for sd in seeds for c in (seed_rows.get((entry, sd)) or {}).get('curve', []) if c['episode'] == cp]
            if len(curve) != len(seeds) or any(n not in by for n in BASELINES):  # denominators stated in the output
                continue
            q = statistics.fmean(curve)
            r, dp = by['random_in_filter'], by['dp']
            per_task[entry] = {'q': q, 'q_seed_min': min(curve), 'q_seed_max': max(curve),
                               **{f'q_minus_{n}': q - by[n] for n in BASELINES},
                               'filter_effect': by['random_in_filter'] - by['random_unfiltered'],
                               'normalised_vs_random_in_filter': (q - r) / (dp - r) if dp - r > TOL else None,
                               'seeds_below_random_in_filter': sum(v < r - TOL for v in curve),
                               'seeds_equal_dp': sum(abs(v - dp) <= TOL for v in curve)}
        reps = [g[0] for g in groups if g[0] in per_task]
        comparisons[cp] = {'tasks': len(per_task), 'groups': len(reps), 'per_task': {e[-4:]: v for e, v in per_task.items()},
                           'over_groups': {k: stats([per_task[e][k] for e in reps]) for k in
                                           ['q'] + [f'q_minus_{n}' for n in BASELINES] + ['filter_effect']} if reps else {}}
    acceptance['comparisons_goal_probability'] = comparisons
    with open(pilot_dir / 'PILOT_SUMMARY.csv', 'w', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(csv_rows[0]) if csv_rows else ['entry'])
        writer.writeheader()
        writer.writerows(csv_rows)
    (pilot_dir / 'pilot_acceptance.json').write_text(json.dumps(acceptance, indent=1), encoding='utf-8')
    print(json.dumps({k: acceptance[k] for k in ('status_counts', 'hash_mismatches', 'horizons')} |
                     {'checks': {k: len(v) for k, v in acceptance['checks'].items()}, 'groups': acceptance['groups']['count']}, indent=1))


if __name__ == '__main__':
    main(sys.argv[1])
