"""Summary of the static-opponent comparison (plan static_opponents). Reads only the out dir and the locked source rows.

    python scripts/benchmark_static_opponents_summarize.py <plan.yaml> <out dir>

Registered rules (conventions, fixed before any result):
* unit: the 8 registered groups. Task value of Q = mean over seeds 1-5 of the r5 C5 exact return / P(goal) / expected actions;
  group value = mean over its tasks (the same units as r4-r7).
* primary opponents, break rule 'stop' (repo StaticPath semantics; it favours the opponent): static_hop = mean over the K seeded
  tie-breaks, static_weighted, greedy. Secondary (reported, not decisive): break rule 'smallest_id', the best / worst tie-break,
  the id-order tie-break. Supplementary rows (r4): maxprob_replan, dp_filtered, dp_full, random_in_filter.
* a group is a win / tie / loss for Q when (Q - X) > tol / |.| <= tol / < -tol (tol 1e-9).
* verdict per opponent: 'Q beats X' iff Q wins in >= 5/8 groups; 'Q not below X' iff wins + ties >= 5/8 (never called a win);
  otherwise 'Q does not beat X'. A verdict for one opponent never extends to another.
"""
from __future__ import annotations

import csv
import json
import statistics
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'src'))

PRIMARY = ('static_hop', 'static_weighted', 'greedy')
SUPPLEMENTARY = ('maxprob_replan', 'dp_filtered', 'dp_full', 'random_in_filter')
FIELDS = ('return', 'goal_probability', 'expected_actions')


def read_lines(path):
    path = Path(path)
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()] if path.exists() else []


def mean(values):
    values = list(values)
    return statistics.fmean(values) if values else None


def verdict(counts, majority):
    if counts['win'] >= majority:
        return 'Q beats X'
    if counts['win'] + counts['tie'] >= majority:
        return 'Q not below X'
    return 'Q does not beat X'


def classify(diff, tol):
    return 'win' if diff > tol else 'tie' if diff >= -tol else 'loss'


def main(plan_path, out):
    plan = yaml.safe_load(open(plan_path, encoding='utf-8'))
    out, tol, seeds = Path(out), plan['tolerance'], plan['q_source']['seeds']
    groups = {str(t): int(g) for g, members in plan['groups']['members'].items() for t in members}
    majority = plan['rules']['majority_groups']
    rows = {r['entry']: r for r in read_lines(out / 'results.jsonl') if r.get('status') == 'complete'}
    not_complete = [r for r in read_lines(out / 'results.jsonl') if r.get('status') != 'complete']
    q = {(r['entry'], r['seed']): r for r in read_lines(ROOT / plan['q_source']['results']) if r.get('stage') == 'q_learning' and r.get('status') == 'complete'}
    base = {(r['entry'], r['stage']): r for r in read_lines(ROOT / plan['baseline']['results']) if r.get('seed') is None}
    entries = sorted(rows)

    def q_value(entry, seed=None):
        rs = [q[(entry, s)] for s in (seeds if seed is None else [seed])]
        return {'return': mean(r['return'] for r in rs), 'goal_probability': mean(r['goal_probability'] for r in rs),
                'expected_actions': mean(r['curve'][-1]['expected_actions'] for r in rs)}

    def opponent_values(entry):
        """{name: {field: value}} for every opponent variant of one task."""
        o, vals = rows[entry]['opponents'], {}
        for rule in ('stop', 'smallest_id'):
            samples = o['static_hop_ties']['samples']
            vals[f'static_hop[{rule}]'] = {f: mean(s[rule][f] for s in samples) for f in FIELDS}
            vals[f'static_hop_best[{rule}]'] = max((s[rule] for s in samples), key=lambda x: x['return'])
            vals[f'static_hop_worst[{rule}]'] = min((s[rule] for s in samples), key=lambda x: x['return'])
            vals[f'static_hop_id_order[{rule}]'] = o['static_hop_id_order'][rule]
            vals[f'static_weighted[{rule}]'] = o['static_weighted'][rule]
        vals['greedy[-]'] = o['greedy']
        for name in SUPPLEMENTARY:
            vals[f'{name}[-]'] = base[(entry, name)]
        return {k: {f: v[f] for f in FIELDS} for k, v in vals.items()}

    values = {e: opponent_values(e) for e in entries}
    names = list(next(iter(values.values()))) if values else []
    task_rows = []
    for e in entries:
        qv = q_value(e)
        task_rows.append({'group': groups[e[-4:]], 'entry': e[-4:], 'policy': 'Q_C5_mean_seeds', **qv})
        for n in names:
            task_rows.append({'group': groups[e[-4:]], 'entry': e[-4:], 'policy': n, **values[e][n],
                              'q_minus_policy_return': qv['return'] - values[e][n]['return'],
                              'q_minus_policy_goal_pp': 100 * (qv['goal_probability'] - values[e][n]['goal_probability'])})
    _write_csv(out / 'STATIC_RESULTS.csv', task_rows)

    ordered_groups = sorted(set(groups.values()))
    group_rows, summary = [], {}
    for n in names:
        per_group = {}
        for g in ordered_groups:
            members = [e for e in entries if groups[e[-4:]] == g]
            if not members:
                continue
            dq = mean(q_value(e)['return'] - values[e][n]['return'] for e in members)
            dg = mean(q_value(e)['goal_probability'] - values[e][n]['goal_probability'] for e in members)
            da = mean(q_value(e)['expected_actions'] - values[e][n]['expected_actions'] for e in members)
            per_seed = [mean(q_value(e, s)['return'] - values[e][n]['return'] for e in members) for s in seeds]
            per_group[g] = {'q_minus_x_return': dq, 'q_minus_x_goal_pp': 100 * dg, 'q_minus_x_actions': da,
                            'result': classify(dq, tol), 'seeds_where_q_wins': sum(1 for d in per_seed if d > tol),
                            'x_return': mean(values[e][n]['return'] for e in members), 'x_goal_probability': mean(values[e][n]['goal_probability'] for e in members),
                            'q_return': mean(q_value(e)['return'] for e in members), 'q_goal_probability': mean(q_value(e)['goal_probability'] for e in members)}
            group_rows.append({'opponent': n, 'group': g, 'tasks': len(members), **per_group[g]})
        counts = {k: sum(1 for v in per_group.values() if v['result'] == k) for k in ('win', 'tie', 'loss')}
        summary[n] = {'counts': counts, 'verdict': verdict(counts, majority), 'groups': len(per_group),
                      'mean_q_minus_x_return': mean(v['q_minus_x_return'] for v in per_group.values()),
                      'mean_q_minus_x_goal_pp': mean(v['q_minus_x_goal_pp'] for v in per_group.values()),
                      'mean_x_return': mean(v['x_return'] for v in per_group.values()),
                      'mean_x_goal_probability': mean(v['x_goal_probability'] for v in per_group.values()),
                      'per_group': {str(g): {k: v[k] for k in ('q_minus_x_return', 'result', 'seeds_where_q_wins')} for g, v in per_group.items()}}
    _write_csv(out / 'STATIC_GROUPS.csv', group_rows)
    q_mean = {'return': mean(v['q_return'] for v in [r for r in group_rows if r['opponent'] == names[0]]) if names else None}
    q_mean['goal_probability'] = mean(r['q_goal_probability'] for r in group_rows if r['opponent'] == names[0]) if names else None

    # paths: lengths, tie-break spread, break-rule effect
    spread = {}
    for e in entries:
        samples = rows[e]['opponents']['static_hop_ties']['samples']
        returns = [s['stop']['return'] for s in samples]
        spread[e[-4:]] = {'distinct_paths': rows[e]['opponents']['static_hop_ties']['distinct_paths'], 'min': min(returns), 'max': max(returns),
                          'id_order': rows[e]['opponents']['static_hop_id_order']['stop']['return'],
                          'weighted': rows[e]['opponents']['static_weighted']['stop']['return'],
                          'hop_len': rows[e]['opponents']['static_hop_id_order']['path_length'],
                          'weighted_len': rows[e]['opponents']['static_weighted']['path_length']}
    problems = [{'entry': e[-4:], 'problems': r['problems']} for e, r in rows.items() if r.get('problems')]
    result = {'plan_sha256': json.loads((out / 'run_manifest.json').read_text(encoding='utf-8'))['plan_sha256'], 'entries_complete': len(entries),
              'entries_not_complete': [{k: r.get(k) for k in ('entry', 'status', 'reason')} for r in not_complete], 'invariant_problems': problems,
              'q_group_mean': q_mean, 'opponents': summary, 'tie_spread_by_task': spread,
              'primary_verdicts': {n: summary[f'{n}[stop]' if n != 'greedy' else 'greedy[-]']['verdict'] for n in PRIMARY if (f'{n}[stop]' in summary or n == 'greedy')}}
    (out / 'STATIC_SUMMARY.json').write_text(json.dumps(result, indent=1, default=str), encoding='utf-8')
    print(json.dumps({'entries': len(entries), 'problems': len(problems), 'primary_verdicts': result['primary_verdicts']}))


def _write_csv(path, rows):
    keys = []
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    with open(path, 'w', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=keys)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: ('' if r.get(k) is None else r.get(k)) for k in keys})


if __name__ == '__main__':
    main(*sys.argv[1:3])
