"""Report only complete, verified Goal-A v3 batches; never infer missing runs."""
from __future__ import annotations

import csv
import gzip
import json
import os
from pathlib import Path
import statistics
import tempfile

import rl_goal_a_v3_runner as runner

FINAL = runner.ROOT / 'outputs/review3/rl_goal_a_v3_final'
CONTROL_FILES = frozenset({'RESOURCE_AMENDMENT_1.md', 'RESOURCE_AMENDMENT_1.sha256', 'RESOURCE_PREFLIGHT_1.md'})


def collect(plan):
    items = runner.jobs(plan, 'full')
    paths = [runner.row_path(*item) for item in items]
    missing = [str(p) for item, p in zip(items, paths) if not runner.job_valid(p, item, plan)]
    if missing:
        return None, {'status': 'incomplete', 'valid_jobs': len(paths) - len(missing), 'total_jobs': len(paths)}
    rows = [json.loads(p.read_text(encoding='utf-8')) for p in paths]
    for item, row in zip(items, rows):
        if (row.get('kind'), row.get('manifest_seed'), str(row.get('entry'))) != item:
            raise ValueError('job identity mismatch')
        if (row.get('plan_sha256') != runner.sha(runner.PLAN) or row.get('dataset_sha256') != plan['dataset_sha256']
                or row.get('runtime_lock_sha256') != runner.sha(runner.RUNTIME_LOCK)):
            raise ValueError('job source or plan hash mismatch')
        if row.get('task_status') != 'valid' or sorted(q['seed'] for q in row.get('q_runs', [])) != sorted(plan['q_seeds']):
            return None, {'status': 'incomplete', 'reason': 'job lacks five valid Q seeds', 'entry': row.get('entry')}
        if not all(row.get('invariants', {}).values()) or not row.get('invariants'):
            raise ValueError('job invariant failure')
    return rows, {'status': 'complete', 'valid_jobs': len(rows), 'q_runs': sum(len(r['q_runs']) for r in rows)}


def paired_ci(values):
    """Registered two-sided t interval across the ten paired group differences."""
    if len(values) != 10:
        raise ValueError('registered interval requires ten groups')
    mean = statistics.mean(values)
    margin = 2.262 * statistics.stdev(values) / (len(values) ** 0.5)
    return mean - margin, mean + margin


def write_csv(path, rows):
    if not rows:
        raise ValueError('refusing empty final table')
    with path.open('x', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _validate_final_directory():
    if not FINAL.exists():
        return
    entries = list(FINAL.iterdir())
    unexpected = [item.name for item in entries if not item.is_file() or item.name not in CONTROL_FILES]
    if unexpected:
        raise FileExistsError('final directory has unrecognized or existing result files: ' + ', '.join(unexpected))
    amendment = FINAL / 'RESOURCE_AMENDMENT_1.md'
    sidecar = FINAL / 'RESOURCE_AMENDMENT_1.sha256'
    if amendment.exists() != sidecar.exists():
        raise ValueError('resource amendment and SHA must both exist')
    if amendment.exists():
        tokens = sidecar.read_text(encoding='ascii').split()
        if len(tokens) != 2 or tokens[1] != amendment.name or tokens[0].lower() != runner.sha(amendment):
            raise ValueError('resource amendment SHA mismatch')


def _generate_into(plan, rows, directory):
    comparison, choke = [], []
    grouped, grouped_q, grouped_baseline, grouped_dp, task_diffs = {}, {}, {}, {}, {}
    for row in rows:
        group = str(row['group'])
        if group == 'None':
            raise ValueError('missing structural group')
        for q in row['q_runs']:
            for baseline in ('dijkstra', 'greedy'):
                for metric in ('return', 'p_goal', 'p_detected', 'expected_real_actions', 'p_stop'):
                    other = row['metrics'][baseline][metric]
                    comparison.append({'manifest': row['manifest_seed'], 'entry': row['entry'], 'group': group,
                                       'seed': q['seed'], 'baseline': baseline, 'metric': metric, 'q_value': q[metric],
                                       'baseline_value': other, 'difference': q[metric] - other,
                                       'dp_value': row['metrics']['dp'][metric],
                                       'dp_minus_q_return': row['metrics']['dp']['return'] - q['return']})
        for method, result in row['remediation'].items():
            choke.append({'manifest': row['manifest_seed'], 'entry': row['entry'], 'group': group,
                          'method': method, **{k: json.dumps(v) if isinstance(v, list) else v for k, v in result.items()}})
    for row in comparison:
        key = (row['baseline'], row['metric'], row['group'])
        grouped.setdefault(key, []).append(row['difference'])
        grouped_q.setdefault(key, []).append(row['q_value'])
        grouped_baseline.setdefault(key, []).append(row['baseline_value'])
        grouped_dp.setdefault(key, []).append(row['dp_value'])
        task_diffs.setdefault((row['baseline'], row['metric'], row['manifest'], row['entry']), []).append(row['difference'])
    summary = []
    for baseline in ('dijkstra', 'greedy'):
        for metric in ('return', 'p_goal', 'p_detected', 'expected_real_actions', 'p_stop'):
            group_diffs = [statistics.mean(values) for (method, field, _), values in sorted(grouped.items())
                           if method == baseline and field == metric]
            if len(group_diffs) != 10:
                raise ValueError('expected ten structural groups')
            low, high = paired_ci(group_diffs)
            direction = -1 if metric in ('p_detected', 'expected_real_actions') else 1
            wins = sum(direction * x > 1e-9 for x in group_diffs)
            keys = [key for key in sorted(grouped) if key[0] == baseline and key[1] == metric]
            tasks = [statistics.mean(values) for (method, field, _, _), values in task_diffs.items()
                     if method == baseline and field == metric]
            summary.append({'method': baseline, 'metric': metric,
                            'q_unweighted_group_mean': statistics.mean(statistics.mean(grouped_q[k]) for k in keys),
                            'baseline_unweighted_group_mean': statistics.mean(statistics.mean(grouped_baseline[k]) for k in keys),
                            'dp_unweighted_group_mean': statistics.mean(statistics.mean(grouped_dp[k]) for k in keys),
                            'unweighted_group_mean_difference': statistics.mean(group_diffs),
                            'paired_t_ci_low': low, 'paired_t_ci_high': high,
                            'group_wins': wins if metric != 'p_stop' else '',
                            'group_draws': sum(abs(x) <= 1e-9 for x in group_diffs) if metric != 'p_stop' else '',
                            'group_losses': sum(direction * x < -1e-9 for x in group_diffs) if metric != 'p_stop' else '',
                            'task_manifest_wins': sum(direction * x > 1e-9 for x in tasks) if metric != 'p_stop' else '',
                            'task_manifest_draws': sum(abs(x) <= 1e-9 for x in tasks),
                            'task_manifest_losses': sum(direction * x < -1e-9 for x in tasks) if metric != 'p_stop' else '',
                            'registered_win_rule_met': (statistics.mean(group_diffs) > 0 and low > 0 and wins >= 6)
                            if metric == 'return' else ''})
    (directory / 'FINAL_PLAN.json').write_text(json.dumps(plan, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    with gzip.open(directory / 'FULL_RESULTS.jsonl.gz', 'wt', encoding='utf-8') as stream:
        for row in rows:
            stream.write(json.dumps(row, sort_keys=True) + '\n')
    write_csv(directory / 'BASELINE_COMPARISON.csv', comparison)
    write_csv(directory / 'CHOKE_RESULTS.csv', choke)
    write_csv(directory / 'FINAL_METRICS.csv', summary)
    integrity = {'plan_sha256': runner.sha(runner.PLAN), 'runtime_lock_sha256': runner.sha(runner.RUNTIME_LOCK),
                 'dataset_sha256': plan['dataset_sha256'],
                 'jobs': len(rows), 'q_runs': sum(len(r['q_runs']) for r in rows)}
    (directory / 'INTEGRITY_REPORT.json').write_text(json.dumps(integrity, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    reproduction = {'status': 'smoke_same_seed_checked', 'full_seed_reproduction': 'not repeated',
                    'q_sha_recorded_count': sum(bool(q.get('q_sha256')) for row in rows for q in row['q_runs'])}
    (directory / 'REPRODUCIBILITY.json').write_text(json.dumps(reproduction, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    (directory / 'FINAL_REPORT.md').write_text('# Goal-A v3 final report\n\nSee FINAL_METRICS.csv and the full per-run evidence.\n', encoding='utf-8')
    (directory / 'FINAL_HANDOFF.md').write_text('# Goal-A v3 handoff\n\nInspect RESULTS_MANIFEST.json and the per-run data before use.\n', encoding='utf-8')
    manifest = {p.name: runner.sha(p) for p in sorted(directory.iterdir()) if p.is_file()}
    if FINAL.exists():
        manifest.update({p.name: runner.sha(p) for p in FINAL.iterdir() if p.is_file() and p.name in CONTROL_FILES})
    (directory / 'RESULTS_MANIFEST.json').write_text(json.dumps(manifest, indent=2, sort_keys=True) + '\n', encoding='utf-8')


def generate(plan, rows):
    _validate_final_directory()
    FINAL.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='goal_a_v3_report_', dir=FINAL.parent) as tmp:
        stage = Path(tmp)
        _generate_into(plan, rows, stage)
        _validate_final_directory()
        FINAL.mkdir(parents=True, exist_ok=True)
        # Hard-link each fully written file, never overwriting an existing file.
        # The manifest is published last; a partial publication is fail-closed.
        outputs = sorted(stage.iterdir(), key=lambda p: (p.name == 'RESULTS_MANIFEST.json', p.name))
        for path in outputs:
            os.link(path, FINAL / path.name)


def main():
    plan = runner.load_plan()
    rows, state = collect(plan)
    if rows is None:
        print(json.dumps(state, sort_keys=True))
        raise SystemExit(2)
    generate(plan, rows)
    print(json.dumps(state, sort_keys=True))


if __name__ == '__main__':
    main()
