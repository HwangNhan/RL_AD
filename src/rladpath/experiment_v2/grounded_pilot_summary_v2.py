"""Aggregation and locked decision rule of the grounded-v2 pilot (outputs/reward_reference_v2_grounded/plan_pilot_v1.yaml).

Unit order (never a plain mean of the 225 runs):
  1. mean over the training seeds of one (manifest, task);
  2. mean over the equivalent tasks of one group, per manifest;
  3. mean over the manifests, per group;
  4. overall = unweighted mean of the groups.
Baselines (DP, Dijkstra static-abort, Dijkstra static-fallback, Greedy) are exact and seedless: one value per (manifest, task),
aggregated the same way from step 2.

Decision (primary metric: expected return; primary comparison q_goal_aware_filtered - dijkstra_stop):
  STOPPED_INVARIANT_VIOLATION  any invariant violation in any row;
  INCONCLUSIVE                 fewer valid primary runs than planned (failed / timeout / missing / DP inconclusive);
  Q_WINS_OVERALL_RETURN        overall difference > tol AND Q wins (difference > tol) in >= min_group_wins groups;
  NO_OVERALL_RETURN_WIN        otherwise.
Secondary metrics are reported with the fixed sentence "Q thắng ở metric X nhưng không thắng expected return." when Q is better
on X without the primary win.
"""
from __future__ import annotations

from statistics import mean

METRICS = ('return', 'p_goal', 'p_detected', 'expected_actions')
BASELINES = ('dp', 'dijkstra_stop', 'dijkstra_fallback', 'greedy')


def _mean_dicts(items, keys):
    return {k: mean(i[k] for i in items) for k in keys}


def valid_q(row):
    return row.get('status') == 'complete' and bool(row.get('invariants')) and all(row['invariants'].values())


def aggregate(q_rows, base_rows, plan, variant='q_goal_aware_filtered'):
    groups = {str(g): list(t) for g, t in plan['groups'].items()}
    manifests = [int(m) for m in plan['manifest_seeds']]
    seeds = list(plan['training_seeds'])
    entries = [t for ts in groups.values() for t in ts]
    rows = [r for r in q_rows if r.get('variant') == variant]
    bases = {(int(b['manifest_seed']), b['entry']): b for b in base_rows}
    per_task = {}
    missing = []
    for m in manifests:
        for t in entries:
            runs = [r for r in rows if int(r['manifest_seed']) == m and r['entry'] == t and r['seed'] in seeds and valid_q(r)]
            base = bases.get((m, t))
            base_ok = base is not None and base.get('status') == 'complete'
            if len(runs) != len(seeds) or not base_ok:
                missing.append((m, t, len(runs), base_ok))
                continue
            cell = {'q': _mean_dicts(runs, METRICS + ('train_seconds', 'cold_latency_seconds', 'serving_peak_bytes'))}
            for b in BASELINES:
                cell[b] = {k: base[b][k] for k in METRICS}
            for b in ('dijkstra_stop', 'greedy'):
                cell[b]['cold_latency_seconds'] = base[b]['cold_latency_seconds']
                cell[b]['serving_peak_bytes'] = base[b]['serving_peak_bytes']
            per_task[(m, t)] = cell
    if missing:
        return {'complete': False, 'missing': missing}
    policies = ('q',) + BASELINES

    def avg(cells, policy, keys):
        return {k: mean(c[policy][k] for c in cells) for k in keys}

    group_manifest, group = {}, {}
    for g, tasks in groups.items():
        for m in manifests:
            cells = [per_task[(m, t)] for t in tasks]
            group_manifest[(g, m)] = {p: avg(cells, p, METRICS) for p in policies}
            for p in ('q', 'dijkstra_stop', 'greedy'):
                extra = ('cold_latency_seconds', 'serving_peak_bytes') + (('train_seconds',) if p == 'q' else ())
                group_manifest[(g, m)][p].update(avg(cells, p, extra))
        group[g] = {p: {k: mean(group_manifest[(g, m)][p][k] for m in manifests) for k in group_manifest[(g, manifests[0])][p]}
                    for p in policies}
    overall = {p: {k: mean(group[g][p][k] for g in groups) for k in group[next(iter(groups))][p]} for p in policies}
    task_over_manifests = {t: {p: {k: mean(per_task[(m, t)][p][k] for m in manifests) for k in METRICS} for p in policies}
                           for t in entries}
    return {'complete': True, 'per_task': {f'{m}:{t}': v for (m, t), v in per_task.items()},
            'group_manifest': {f'{g}:{m}': v for (g, m), v in group_manifest.items()}, 'group': group, 'overall': overall,
            'task_over_manifests': task_over_manifests}


def decide(q_rows, base_rows, plan):
    rule = plan['decision']
    tol = float(rule['tolerance'])
    violations = [r for r in list(q_rows) + list(base_rows) if r.get('invariants') and not all(r['invariants'].values())]
    primary = [r for r in q_rows if r.get('variant') == 'q_goal_aware_filtered']
    valid = [r for r in primary if valid_q(r)]
    out = {'planned_primary_runs': rule['planned_primary_runs'], 'valid_primary_runs': len(valid),
           'invariant_violations': len(violations)}
    if violations:
        return {**out, 'decision': 'STOPPED_INVARIANT_VIOLATION'}
    summary = aggregate(q_rows, base_rows, plan)
    if len(valid) != rule['planned_primary_runs'] or not summary['complete']:
        return {**out, 'decision': 'INCONCLUSIVE', 'missing': summary.get('missing')}
    group = summary['group']
    diffs = {g: v['q']['return'] - v['dijkstra_stop']['return'] for g, v in group.items()}
    wins = sum(1 for d in diffs.values() if d > tol)
    ties = sum(1 for d in diffs.values() if abs(d) <= tol)
    overall_diff = summary['overall']['q']['return'] - summary['overall']['dijkstra_stop']['return']
    won = overall_diff > tol and wins >= rule['min_group_wins']
    o = summary['overall']
    secondary = {
        'p_goal': o['q']['p_goal'] > o['dijkstra_stop']['p_goal'] + tol,
        'p_detected': o['q']['p_detected'] < o['dijkstra_stop']['p_detected'] - tol,
        'expected_actions': (o['q']['expected_actions'] < o['dijkstra_stop']['expected_actions'] - tol
                             and o['q']['return'] >= o['dijkstra_stop']['return'] - tol),
        'inference_latency': o['q']['cold_latency_seconds'] < o['dijkstra_stop']['cold_latency_seconds'],
        'peak_serving_ram': o['q']['serving_peak_bytes'] < o['dijkstra_stop']['serving_peak_bytes'],
    }
    task_vs = {b: sum(1 for v in summary['task_over_manifests'].values() if v['q']['return'] - v[b]['return'] > tol)
               for b in ('greedy', 'dijkstra_fallback', 'dijkstra_stop')}
    group_vs = {b: sum(1 for v in group.values() if v['q']['return'] - v[b]['return'] > tol)
                for b in ('greedy', 'dijkstra_fallback', 'dijkstra_stop')}
    sentences = [] if won else [f'Q thắng ở metric {name} nhưng không thắng expected return.'
                                for name, better in secondary.items() if better]
    return {**out, 'decision': 'Q_WINS_OVERALL_RETURN' if won else 'NO_OVERALL_RETURN_WIN',
            'overall_return_difference': overall_diff, 'group_differences': diffs, 'group_wins': wins, 'group_ties': ties,
            'secondary_q_better_than_dijkstra_stop': secondary, 'tasks_q_wins_return': task_vs,
            'groups_q_wins_return': group_vs, 'secondary_sentences': sentences, 'summary': summary}
