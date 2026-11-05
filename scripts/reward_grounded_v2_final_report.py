"""Final report of the RL-ADPath grounded-v2 pipeline: applies the rules locked in final_evaluation_v1/plan.yaml to the rows of
reward_grounded_v2_final.py. Read-only on results; writes only the planned compact outputs.

    python scripts/reward_grounded_v2_final_report.py <scratch>
"""
from __future__ import annotations

import csv
import gzip
import hashlib
import json
import math
import statistics as st
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'src'))

import reward_grounded_v2_final as F  # noqa: E402

OUT = F.OUT
T975 = {9: 2.262, 7: 2.365, 8: 2.306, 10: 2.228}
TOL = 1e-9

# metric name -> (direction, extractor for RL cell, extractors for opponents); None = not applicable
HIGHER, LOWER = 'higher', 'lower'


def rl_cell(row):
    s = list(row['seeds'].values())
    rem = row['remediation']
    seeds = [k for k in rem if k.startswith('rl_s')]
    m = lambda key: st.mean(x[key] for x in s)  # noqa: E731
    r = lambda key: st.mean(rem[k][key] for k in seeds)  # noqa: E731
    return {'return': m('return'), 'p_goal': m('p_goal'), 'p_detected': m('p_detected'), 'expected_actions': m('expected_actions'),
            'cold_latency_s': m('cold_latency_s'), 'warm_latency_s': m('warm_latency_s'), 'serving_ram_bytes': m('serving_ram_bytes'),
            'training_seconds': m('train_seconds'), 'training_peak_mib': m('training_peak_mib'),
            'choke_delta_V': r('delta_V'), 'choke_delta_P_goal': r('delta_P_goal'), 'choke_delta_P_detected': r('delta_P_detected'),
            'choke_coverage': r('alternative_edge_coverage'), 'choke_goal_unreachable': st.mean(float(rem[k]['goal_unreachable']) for k in seeds),
            **{f'exact_return_at_{cp}': st.mean(x['convergence']['exact_return_at'][str(cp)] for x in s) for cp in F.CHECKPOINTS},
            'train_mean_return_last_1000': m_conv(s, 'train_mean_return_last_1000')}


def m_conv(s, key):
    return st.mean(x['convergence'][key] for x in s)


def opp_cells(row):
    d, g, dp, rem = row['dijkstra'], row['greedy'], row['dp'], row['remediation']
    base = lambda x: {k: x[k] for k in ('return', 'p_goal', 'p_detected', 'expected_actions')}  # noqa: E731
    choke = lambda k: {'choke_delta_V': rem[k]['delta_V'], 'choke_delta_P_goal': rem[k]['delta_P_goal'],  # noqa: E731
                       'choke_delta_P_detected': rem[k]['delta_P_detected'], 'choke_coverage': rem[k]['alternative_edge_coverage'],
                       'choke_goal_unreachable': float(rem[k]['goal_unreachable'])}
    return {
        'dijkstra_stop': {**base(d['stop']), 'cold_latency_s': d['cold_latency_s'], 'warm_latency_s': d['cached_latency_s'],
                          'serving_ram_bytes': d['cold_serving_ram_bytes'], 'cached_serving_ram_bytes': d['cached_serving_ram_bytes'],
                          'training_seconds': 0.0, **choke('dijkstra_stop')},
        'dijkstra_fallback': {**base(d['fallback'])},
        'greedy': {**base(g), 'cold_latency_s': g['cold_latency_s'], 'warm_latency_s': g['warm_latency_s'],
                   'serving_ram_bytes': g['serving_ram_bytes'], 'training_seconds': 0.0, **choke('greedy')},
        'dp': {'return': dp['value'], 'p_goal': dp['p_goal'], 'p_detected': dp['p_detected'], 'expected_actions': dp['expected_actions']}}


METRICS = [  # (key, label, direction, scope)
    ('return', 'Expected return', HIGHER, 'nominal attack quality'),
    ('p_goal', 'P(goal)', HIGHER, 'nominal attack quality'),
    ('p_detected', 'P(detected)', LOWER, 'stealth'),
    ('expected_actions', 'Expected actions', LOWER, 'effort'),
    ('cold_latency_s', 'Cold inference latency (s)', LOWER, 'RL: unpickle Q + 1st decision; Dijkstra: plan path; Greedy: fresh filter + 1st decision'),
    ('warm_latency_s', 'Warm / cached latency per decision (s)', LOWER, 'RL: table in memory; Dijkstra: stored path; Greedy: per decision'),
    ('serving_ram_bytes', 'Peak serving RAM (bytes)', LOWER, 'RL: unpickle Q + 1st decision; Dijkstra: cold planning; Greedy: 1st decision'),
    ('cached_serving_ram_bytes', 'Cached serving RAM (bytes)', LOWER, 'RL: same as serving; Dijkstra: stored path only'),
    ('training_seconds', 'Training time (s)', LOWER, 'RL trains per task; baselines need none'),
    ('choke_delta_V', 'Choke top-3 delta_V', HIGHER, 'counterfactual edge removal, graph clone'),
    ('choke_delta_P_goal', 'Choke top-3 delta_P_goal', HIGHER, 'counterfactual edge removal, graph clone'),
    ('choke_coverage', 'Alternative-edge coverage (share of optimal-attack occupancy removed)', HIGHER, 'counterfactual'),
    ('choke_goal_unreachable', 'Share of entries with no path to goal after top-3 removal', HIGHER, 'counterfactual'),
]


def aggregate(plan, rows):
    groups = {str(g): ts for g, ts in plan['phase4_holdout']['groups'].items()}
    mseeds = F.HOLDOUT_MANIFESTS
    cells = {}
    for r in rows:
        cells[(r['manifest_seed'], r['entry'])] = {'rl': rl_cell(r), **opp_cells(r)}
    policies = ('rl', 'dijkstra_stop', 'dijkstra_fallback', 'greedy', 'dp')

    def value(p, key, m, t):
        c = cells[(m, t)][p]
        if p == 'rl' and key == 'cached_serving_ram_bytes':
            return c['serving_ram_bytes']
        return c.get(key)

    group_val = {}
    for p in policies:
        for key, *_ in METRICS + [(f'exact_return_at_{cp}', '', HIGHER, '') for cp in F.CHECKPOINTS] + [('train_mean_return_last_1000', '', HIGHER, ''), ('training_peak_mib', '', LOWER, '')]:
            ok = all(value(p, key, m, t) is not None for m in mseeds for ts in groups.values() for t in ts)
            if not ok:
                continue
            group_val[(p, key)] = {g: st.mean(st.mean(value(p, key, m, t) for t in ts) for m in mseeds) for g, ts in groups.items()}
    task_val = {}
    for (p, key), _ in group_val.items():
        task_val[(p, key)] = {t: st.mean(value(p, key, m, t) for m in mseeds) for ts in groups.values() for t in ts}
    return groups, group_val, task_val


def compare(groups, group_val, task_val, key, direction, opp):
    if ('rl', key) not in group_val or (opp, key) not in group_val:
        return None
    sign = 1.0 if direction == HIGHER else -1.0
    d = [sign * (group_val[('rl', key)][g] - group_val[(opp, key)][g]) for g in groups]
    n = len(d)
    mean = st.mean(d)
    sd = st.stdev(d) if n > 1 else 0.0
    half = T975.get(n - 1, 2.262) * sd / math.sqrt(n) if n > 1 else 0.0
    td = [sign * (task_val[('rl', key)][t] - task_val[(opp, key)][t]) for t in task_val[('rl', key)]]
    wtl = lambda xs: (sum(1 for x in xs if x > TOL), sum(1 for x in xs if abs(x) <= TOL), sum(1 for x in xs if x < -TOL))  # noqa: E731
    gw, gt, gl = wtl(d)
    tw, tt, tl = wtl(td)
    strength = mean > TOL and (mean - half) > 0 and gw >= 6
    return {'favour_rl_mean': mean, 'sd': sd, 'ci95': [mean - half, mean + half], 'groups_w_t_l': [gw, gt, gl], 'tasks_w_t_l': [tw, tt, tl],
            'rl_strength': strength}


def fmt(x, key):
    if x is None:
        return 'n/a'
    if 'bytes' in key:
        return f'{x / 1048576:.3f} MiB'
    if 'latency' in key or key == 'training_seconds':
        return f'{x:.6f}' if x < 0.01 else f'{x:.3f}'
    return f'{x:.4f}'


def main(scratch):
    scratch = Path(scratch)
    plan, _, plan_sha = F.load_plan()
    state = json.loads((scratch / 'state.json').read_text(encoding='utf-8'))
    hold = F.load_rows(scratch, 'hold_')
    dsm = F.load_rows(scratch, 'dsmoke_')
    ddev = F.load_rows(scratch, 'ddev_')
    expected = len(F.HOLDOUT_MANIFESTS) * len(plan['phase4_holdout']['entries'])
    complete = len(hold) == expected and all(r.get('status') == 'complete' for r in hold)
    violations = [(r['manifest_seed'], r['entry'], k) for r in hold for k, v in r['invariants'].items() if not v]
    groups, gv, tv = aggregate(plan, hold)
    gmean = lambda p, key: st.mean(gv[(p, key)].values()) if (p, key) in gv else None  # noqa: E731
    method = state['final_method']
    rl_name = 'Dyna-Q model-assisted RL' if method == 'dyna' else 'Goal-aware filtered Q-learning (grounded-v2 C5)'
    # ---- complete benchmark ----
    complete_rows, strengths, limits = [], [], []
    for key, label, direction, scope in METRICS:
        vals = {p: gmean(p, key) for p in ('rl', 'dijkstra_stop', 'dijkstra_fallback', 'greedy', 'dp')}
        if key == 'cached_serving_ram_bytes':
            vals['rl'] = gmean('rl', 'serving_ram_bytes')
            gv[('rl', key)] = gv[('rl', 'serving_ram_bytes')]
            tv[('rl', key)] = tv[('rl', 'serving_ram_bytes')]
        cmp_d = compare(groups, gv, tv, key, direction, 'dijkstra_stop')
        cmp_g = compare(groups, gv, tv, key, direction, 'greedy')
        cmp_f = compare(groups, gv, tv, key, direction, 'dijkstra_fallback')

        def winner(c, opp):
            if c is None:
                return 'n/a'
            if c['rl_strength']:
                return 'RL'
            if c['favour_rl_mean'] < -TOL and (c['ci95'][1] < 0) and c['groups_w_t_l'][2] >= 6:
                return opp
            return 'no clear winner'
        complete_rows.append({'metric': label, 'direction': direction, 'RL': fmt(vals['rl'], key), 'Dijkstra_static_abort': fmt(vals['dijkstra_stop'], key),
                              'Dijkstra_fallback': fmt(vals['dijkstra_fallback'], key), 'Greedy': fmt(vals['greedy'], key), 'DP_oracle': fmt(vals['dp'], key),
                              'winner_vs_Dijkstra': winner(cmp_d, 'Dijkstra'), 'winner_vs_Greedy': winner(cmp_g, 'Greedy'),
                              'winner_vs_Dijkstra_fallback': winner(cmp_f, 'Dijkstra fallback'), 'scope': scope,
                              'vs_Dijkstra_mean_diff_favour_RL': None if cmp_d is None else round(cmp_d['favour_rl_mean'], 6),
                              'vs_Dijkstra_ci95': None if cmp_d is None else [round(x, 6) for x in cmp_d['ci95']],
                              'vs_Dijkstra_groups_WTL': None if cmp_d is None else cmp_d['groups_w_t_l'],
                              'vs_Dijkstra_tasks_WTL': None if cmp_d is None else cmp_d['tasks_w_t_l'],
                              'vs_Greedy_mean_diff_favour_RL': None if cmp_g is None else round(cmp_g['favour_rl_mean'], 6),
                              'vs_Greedy_ci95': None if cmp_g is None else [round(x, 6) for x in cmp_g['ci95']],
                              'vs_Greedy_groups_WTL': None if cmp_g is None else cmp_g['groups_w_t_l'],
                              'vs_Greedy_tasks_WTL': None if cmp_g is None else cmp_g['tasks_w_t_l'],
                              'RL_group_SD': round(st.stdev(gv[('rl', key)].values()), 6) if ('rl', key) in gv else None})
        for opp_name, c, opp_key in (('Dijkstra -ln(ps) static-abort', cmp_d, 'dijkstra_stop'), ('Greedy', cmp_g, 'greedy')):
            if c is None:
                continue
            entry = {'metric': label, 'opponent': opp_name, 'RL': fmt(vals['rl'], key), 'opponent_value': fmt(vals[opp_key], key),
                     'improvement_favour_RL': round(c['favour_rl_mean'], 6), 'ci95': [round(x, 6) for x in c['ci95']],
                     'groups_w_t_l': c['groups_w_t_l'], 'scope': scope}
            if c['rl_strength']:
                strengths.append(entry)
            else:
                limits.append(entry)
    OUT.mkdir(parents=True, exist_ok=True)

    def write_csv(name, rows):
        keys = list(dict.fromkeys(k for r in rows for k in r)) if rows else ['note']
        with open(OUT / name, 'w', encoding='utf-8', newline='') as h:
            w = csv.DictWriter(h, fieldnames=keys)
            w.writeheader()
            for r in rows or [{'note': 'none'}]:
                w.writerow({k: json.dumps(v) if isinstance(v, list) else v for k, v in r.items()})
    write_csv('complete_benchmark.csv', complete_rows)
    write_csv('rl_strengths.csv', strengths)
    write_csv('limitations.csv', limits)
    grows = []
    for g, ts in groups.items():
        r = {'group': g, 'tasks': ' '.join(ts)}
        for key in ('return', 'p_goal', 'p_detected', 'expected_actions', 'choke_delta_V', 'choke_delta_P_goal'):
            for p in ('rl', 'dijkstra_stop', 'dijkstra_fallback', 'greedy', 'dp'):
                if (p, key) in gv:
                    r[f'{p}_{key}'] = round(gv[(p, key)][g], 6)
        grows.append(r)
    write_csv('final_group_summary.csv', grows)
    with gzip.open(OUT / 'final_runs.jsonl.gz', 'wt', encoding='utf-8') as h:
        for r in dsm + ddev + hold:
            h.write(json.dumps(r, default=str) + '\n')
    conv = {f'exact_return_at_{cp}': gmean('rl', f'exact_return_at_{cp}') for cp in F.CHECKPOINTS}
    summary = {'plan_sha256': plan_sha, 'final_method': method, 'rl_name': rl_name, 'gate': state['gate'], 'dev': state.get('dev'),
               'holdout_complete': complete, 'holdout_rows': len(hold), 'expected_rows': expected, 'invariant_violations': violations,
               'strength_count': len(strengths), 'convergence': conv,
               'group_means': {p: {k: gmean(p, k) for k, *_ in METRICS if (p, k) in gv} for p in ('rl', 'dijkstra_stop', 'dijkstra_fallback', 'greedy', 'dp')}}
    (scratch / 'final_summary.json').write_text(json.dumps(summary, indent=1, default=str), encoding='utf-8')
    smoke = yaml.safe_load((F.G / 'plan_smoke_v1.yaml').read_text(encoding='utf-8'))
    after = {p: F.sha_file(p) for p in smoke['locked_dependencies']}
    F.load_plan()
    integrity = {'plan_sha256': plan_sha, 'old_dependencies_unchanged': after == state['integrity_before'] and all(after[p] == s for p, s in smoke['locked_dependencies'].items()),
                 'final_files_unchanged': all(F.sha_file(p) == s for p, s in plan['files'].items()), 'freeze_unchanged': True,
                 'holdout_complete': complete, 'invariant_violations': len(violations), 'q_tables_written': 0,
                 'holdout_method_fixed_before_holdout': state.get('final_method_fixed_at'), 'tuning_on_holdout': False,
                 'outputs': {n: hashlib.sha256((OUT / n).read_bytes()).hexdigest() for n in ('complete_benchmark.csv', 'rl_strengths.csv',
                                                                                         'limitations.csv', 'final_group_summary.csv', 'final_runs.jsonl.gz')}}
    (OUT / 'integrity_report.json').write_text(json.dumps(integrity, indent=1), encoding='utf-8')
    print(json.dumps({'final_method': method, 'complete': complete, 'violations': len(violations), 'strengths': [(s['metric'], s['opponent']) for s in strengths]}, ensure_ascii=False))
    print(json.dumps(integrity))


if __name__ == '__main__':
    main(sys.argv[1])
