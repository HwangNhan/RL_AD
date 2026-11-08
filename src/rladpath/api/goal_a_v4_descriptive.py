"""Descriptive statistics of the served (integrity-verified) V4 run table. Pure function; nothing is hard-coded.

Unit for the distribution summaries and the sign counts is the TASK: each task's value is the mean of its runs
(3 manifests x 5 Q seeds, i.e. 15 runs; the design is balanced). Run, job and task counts are reported alongside.
"""
import csv
import io
import statistics

ZERO_TOLERANCE = 1e-9  # same tolerance as the correction-1 task-level analysis: |difference| <= 1e-9 counts as zero
PROFILES = ('ACL_PROFILE', 'KERBEROS_PROFILE', 'GPO_PROFILE', 'MIXED_PROFILE', 'FULL_PROFILE')
METHODS = {'q': 'Q', 'dijkstra': 'Dijkstra', 'greedy': 'Greedy', 'dp': 'DP'}


def _summary(values):
    return {'mean': statistics.fmean(values), 'median': statistics.median(values), 'min': min(values), 'max': max(values)}


def descriptive_table(run_table_bytes):
    rows = list(csv.DictReader(io.StringIO(run_table_bytes.decode('utf-8'))))
    out = {}
    for profile in PROFILES:
        runs = [r for r in rows if r['profile'] == profile]
        by_task = {}
        for r in runs:
            by_task.setdefault(int(r['task_index']), []).append(r)
        jobs = {(r['task_index'], r['manifest_seed']) for r in runs}
        task_mean = {}
        for t, rs in by_task.items():
            task_mean[t] = {f'{m}_{k}': statistics.fmean(float(r[f'{col}_{k}']) for r in rs)
                            for m, col in METHODS.items() for k in ('return', 'p_goal')}
        values = list(task_mean.values())
        block = {'n_tasks': len(by_task), 'n_jobs': len(jobs), 'n_runs': len(runs), 'unit': 'task (mean of its runs)',
                 'runs_per_task': sorted({len(rs) for rs in by_task.values()}),
                 'return': {m: _summary([v[f'{m}_return'] for v in values]) for m in METHODS},
                 'p_goal': {m: _summary([v[f'{m}_p_goal'] for v in values]) for m in METHODS}, 'differences': {}}
        for other in ('dijkstra', 'greedy'):
            diffs = [v['q_return'] - v[f'{other}_return'] for v in values]
            block['differences'][f'q_minus_{other}'] = {
                **_summary(diffs),
                'tasks_positive': sum(d > ZERO_TOLERANCE for d in diffs),
                'tasks_zero': sum(abs(d) <= ZERO_TOLERANCE for d in diffs),
                'tasks_negative': sum(d < -ZERO_TOLERANCE for d in diffs)}
        out[profile] = block
    return {'unit': 'task', 'zero_tolerance': ZERO_TOLERANCE, 'return_unit': 'reward points (expected return)',
            'probability_unit': 'probability', 'profiles': out, 'source': 'RUN_TABLE.csv of the served release'}
