"""Goal A V4 correction-1 aggregation: verified, read-only over the 615 locked rows.

Supersedes nothing on disk: the historical scripts/r3_probes/v4_aggregate.py and results_v4/ are left untouched.
This script never writes into results_v4/ and refuses an --out inside it.

What it does (every flag is computed, never assigned as a constant):
  * verifies every row's .sha256.json marker against the row bytes;
  * verifies every row's identity (dataset/model/plan/config SHA, profile, entry/target via plan, horizon, episodes,
    profile SHA per manifest) against the SHA-pinned SOURCE_LOCK_V4 / FULL_PLAN_V4 / TASK_PLAN_V4;
  * checks the exact task x manifest x Q-seed grid (no duplicates, nothing missing, nothing extra);
  * counts NaN/Inf, Q>DP, STOP among stored edge lists, unknown edge ids;
  * re-replays each distinct stored witness on the full V4 model (no training, no RL);
  * reads repeat receipts and compares Q SHA-256 instead of asserting reproducibility;
  * computes descriptive tables (run/job/task/profile) and the post-hoc corrected statistics (scipy).
Output is written to a staging directory and published by a single rename only after everything succeeded.

usage: python scripts/r3_probes/v4_aggregate_correction_v1.py --out <dir> [--replace]
requires: scipy (recorded in the manifest), numpy.
"""
import argparse
import csv
import hashlib
import io
import json
import math
import os
import shutil
import sys
from collections import defaultdict
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
V4 = ROOT / 'outputs/review3/rl_goal_a_v4_completion_v1'
ROWS = V4 / 'full_runs_v4/rows'
SOURCE_LOCK = V4 / 'SOURCE_LOCK_V4.json'
FULL_PLAN = V4 / 'FULL_PLAN_V4.json'
# Pinned outside the documents they verify (also pinned in the API's release anchor).
SOURCE_LOCK_SHA256 = 'faa1940a15f4d72c140cdc10e81340f2affdf2d13f214bd5156468858d6cfc14'
FULL_PLAN_SHA256 = '9ce534c8468e82eefbfd5b2b324a8348bc4b2b9455a0648506607aa6f572f3ae'
STOP_ACTION_ID = '__GOAL_A_V3_VOLUNTARY_STOP__'
METHODS = ('q', 'dp', 'dijkstra', 'greedy')
PROFILES = ('ACL_PROFILE', 'KERBEROS_PROFILE', 'GPO_PROFILE', 'MIXED_PROFILE', 'FULL_PROFILE')
SCHEMA = 'goal-a-v4-corrected-results-v1'
RESULT_VERSION = 'goal-a-v4-correction-1'
ALPHA = 0.05
ZERO_TOL = 1e-9


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha_file(p):
    return sha_bytes(Path(p).read_bytes())


class Fail(Exception):
    pass


def finite(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def fmt(x):
    """Stable text form for CSV: repr of float (round-trippable), ints as is, None as empty."""
    if x is None:
        return ''
    if isinstance(x, bool):
        return 'true' if x else 'false'
    if isinstance(x, float):
        return repr(x)
    return str(x)


def write_csv(path, header, rows):
    buf = io.StringIO(newline='')
    w = csv.writer(buf, lineterminator='\n')
    w.writerow(header)
    for r in rows:
        w.writerow([fmt(v) for v in r])
    Path(path).write_text(buf.getvalue(), encoding='utf-8', newline='')


def load_anchors():
    if sha_file(SOURCE_LOCK) != SOURCE_LOCK_SHA256:
        raise Fail('source_lock_sha_mismatch')
    if sha_file(FULL_PLAN) != FULL_PLAN_SHA256:
        raise Fail('full_plan_sha_mismatch')
    lock = json.loads(SOURCE_LOCK.read_text(encoding='utf-8'))
    full = json.loads(FULL_PLAN.read_text(encoding='utf-8'))
    if full['source_lock_sha256'] != SOURCE_LOCK_SHA256 or full['task_plan_sha256'] != lock['plan_sha256']:
        raise Fail('full_plan_lock_link_mismatch')
    for key in ('dataset_sha256', 'config_sha256'):
        if full[key] != lock[key]:
            raise Fail(f'full_plan_lock_{key}_mismatch')
    if full['model_source_digest'] != lock['model_source_digest']:
        raise Fail('full_plan_lock_model_mismatch')
    plan_path = ROOT / full['task_plan']
    if sha_file(plan_path) != lock['plan_sha256']:
        raise Fail('task_plan_sha_mismatch')
    dataset = ROOT / full['dataset']
    if sha_file(dataset) != lock['dataset_sha256']:
        raise Fail('dataset_sha_mismatch')
    if sha_file(ROOT / 'configs/grounded_v2_c5_freeze.yaml') != lock['config_sha256']:
        raise Fail('config_sha_mismatch')
    plan = json.loads(plan_path.read_text(encoding='utf-8'))
    return lock, full, plan, dataset


def load_rows(lock, full, plan):
    tasks = plan['tasks']
    expected = set(product(range(len(tasks)), full['manifest_seeds'], full['q_seeds']))
    if len(tasks) != full['task_count'] or len(expected) != full['q_runs']:
        raise Fail('plan_grid_size_mismatch')
    rows, index, seen, problems = [], [], set(), defaultdict(int)
    files = sorted(p for p in ROWS.glob('task_*.json') if not p.name.endswith('.sha256.json'))
    for p in files:
        raw = p.read_bytes()
        marker_path = p.with_name(p.name[:-5] + '.sha256.json')
        try:
            marker = json.loads(marker_path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            raise Fail(f'marker_missing:{p.name}')
        if marker.get('sha256') != sha_bytes(raw):
            raise Fail(f'marker_mismatch:{p.name}')
        r = json.loads(raw, parse_constant=lambda c: (_ for _ in ()).throw(Fail(f'non_finite_literal:{p.name}')))
        key = (r.get('task_index'), r.get('manifest_seed'), r.get('q_seed'))
        if key in seen:
            problems['duplicates'] += 1
        seen.add(key)
        if key not in expected:
            raise Fail(f'unexpected_identity:{p.name}')
        if p.name != f'task_{key[0]}_m{key[1]}_q{key[2]}.json':
            raise Fail(f'filename_identity_mismatch:{p.name}')
        t = tasks[key[0]]
        checks = {
            'status': r.get('status') == 'complete', 'a3_used': r.get('a3_used') is False,
            'diagnostic': r.get('diagnostic') is False,
            'dataset': r.get('dataset_sha256') == lock['dataset_sha256'] == t['dataset_sha256'],
            'model': r.get('model_sha256') == lock['model_source_digest'],
            'model_version': r.get('model_version') == lock['model_version'],
            'plan': r.get('plan_sha256') == lock['plan_sha256'],
            'config': r.get('config_sha256') == lock['config_sha256'],
            'profile': r.get('profile') == t['profile'],
            'profile_sha': r.get('profile_sha256') == t['profile_sha256_by_manifest'][str(key[1])],
            'horizon': r.get('horizon') == full['horizon'] == 8,
            'episodes': r.get('episodes') == full['episodes'],
            'd_star': r.get('d_star') == t['d_star'],
        }
        bad = [k for k, ok in checks.items() if not ok]
        if bad:
            raise Fail(f'row_identity_mismatch:{p.name}:{",".join(bad)}')
        rows.append(r)
        index.append((p.name, sha_bytes(raw), marker_path.name))
    missing = expected - seen
    if missing:
        raise Fail(f'missing_rows:{len(missing)}')
    if len(rows) != full['q_runs']:
        raise Fail('row_count_mismatch')
    return rows, index, dict(problems)


def invariants(rows, plan, dataset):
    nan_inf = q_over_dp = stop_edges = unknown_edges = 0
    for r in rows:
        for m in METHODS:
            for k, v in r['metrics'][m].items():
                if not finite(v):
                    nan_inf += 1
            for k in ('delta_V', 'delta_P_goal', 'delta_P_detected', 'alternative_edge_coverage'):
                if not finite(r['remediation'][m][k]):
                    nan_inf += 1
        if r['metrics']['q']['return'] > r['metrics']['dp']['return'] + 1e-9:
            q_over_dp += 1
        actions = r['actions']
        lists = [r['witness'], r['dijkstra_path']] + [r['remediation'][m]['removed'] for m in METHODS]
        stop_edges += sum(1 for a in actions if a == STOP_ACTION_ID or str(actions[a].get('type', '')).upper() == 'STOP')
        for lst in lists:
            for a in lst:
                if a == STOP_ACTION_ID:
                    stop_edges += 1
                elif a not in actions:
                    unknown_edges += 1
    # Independent witness replay on the full (unsliced) V4 model: topology only, no training.
    sys.path.insert(0, str(ROOT / 'src'))
    from rladpath.env.goal_a_v4.facts import facts_from_adsynth
    from rladpath.env.goal_a_v4.slice import replay_full_witness
    facts, _ = facts_from_adsynth(dataset)
    distinct = sorted({(r['task_index'], tuple(r['witness'])) for r in rows})
    replay_ok, replay_fail, plan_mismatch = 0, [], 0
    for ti, witness in distinct:
        t = plan['tasks'][ti]
        if list(witness) != list(t['witness']):
            plan_mismatch += 1
        try:
            replay_full_witness(facts, t['entry'], t['target'], 8, list(witness))
            replay_ok += 1
        except (ValueError, KeyError) as error:
            replay_fail.append({'task_index': ti, 'error': str(error)})
    return {
        'nan_inf': {'count': nan_inf, 'status': 'VERIFIED', 'scope': 'all metric and remediation numeric fields in 615 rows'},
        'q_over_dp': {'count': q_over_dp, 'tolerance': 1e-9, 'status': 'VERIFIED', 'scope': '615 rows, expected return'},
        'stop_as_edge': {'count': stop_edges, 'unknown_edge_ids': unknown_edges, 'status': 'VERIFIED',
                         'scope': 'stored action dict, witness, Dijkstra path and every method\'s removed edges in 615 rows',
                         'not_covered': 'Q/DP/Greedy step-by-step policy trajectories are not stored in rows; their STOP choices are '
                                        'not edges by construction of the model but are NOT_VERIFIED from stored data'},
        'witness_replay': {'distinct_witnesses': len(distinct), 'replayed_ok': replay_ok, 'failed': replay_fail,
                           'witness_differs_from_plan': plan_mismatch,
                           'status': 'VERIFIED' if not replay_fail and replay_ok == len(distinct) else 'FAILED',
                           'note': 'row field full_witness_replay is written as a constant True by analysis._analyze_task; '
                                   'this replay is the independent check'},
    }


def reproducibility(rows):
    pairs = [
        ('claude_smoke_v4/task_0_20261104.json', 'claude_smoke_v4/repeat_0_20261104.json'),
        ('single_case_results/single_case_0_20261104.json', 'single_case_results/single_repeat_0_20261104.json'),
        ('claude_smoke_v4/task_0_20261104.json', 'single_case_results/single_case_0_20261104.json'),
    ]
    run_keys = {(r['task_index'], r['manifest_seed'], r['q_seed']) for r in rows}
    checks = []
    for a, b in pairs:
        ra = json.loads((V4 / a).read_text(encoding='utf-8'))
        rb = json.loads((V4 / b).read_text(encoding='utf-8'))
        ident = lambda r: (r.get('task_index'), r.get('manifest_seed'), r.get('q_seed'), r.get('episodes'), r.get('plan_sha256'),
                           r.get('dataset_sha256'), r.get('model_sha256'), r.get('config_sha256'))
        same_identity = ident(ra) == ident(rb)
        checks.append({'first': a, 'second': b, 'identity': list(ident(ra)[:4]), 'same_identity': same_identity,
                       'q_sha256_first': ra.get('q_sha256'), 'q_sha256_second': rb.get('q_sha256'),
                       'q_sha256_match': same_identity and ra.get('q_sha256') == rb.get('q_sha256'),
                       'metrics_match': same_identity and ra.get('metrics') == rb.get('metrics'),
                       'identity_in_615_grid': (ra.get('task_index'), ra.get('manifest_seed'), ra.get('q_seed')) in run_keys})
    return {
        'runs': len(rows),
        'runs_with_q_sha256': sum(1 for r in rows if isinstance(r.get('q_sha256'), str) and len(r['q_sha256']) == 64),
        'distinct_q_sha256': len({r['q_sha256'] for r in rows}),
        'repeat_checks': checks,
        'repeat_identities_matched': len({tuple(c['identity']) for c in checks if c['q_sha256_match']}),
        'runs_of_615_independently_repeated': sum(1 for c in checks if c['q_sha256_match'] and c['identity_in_615_grid']),
        'statement': 'Q SHA-256 present for every run is NOT a reproducibility check. The only executed repeats are for identity '
                     '(task 0, manifest 20261104, q_seed 1, 50000 episodes), which is outside the 615-run grid (q_seeds 101-105); '
                     'it matched. None of the 615 registered runs has been re-executed.',
    }


def mean(xs):
    return sum(xs) / len(xs) if xs else None


def sd(xs):
    if len(xs) < 2:
        return None
    m = mean(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1))


def tables(rows, plan):
    run_rows, by_job = [], defaultdict(list)
    for r in sorted(rows, key=lambda r: (r['task_index'], r['manifest_seed'], r['q_seed'])):
        m = r['metrics']
        bb = max(m['dijkstra']['return'], m['greedy']['return'])
        t = plan['tasks'][r['task_index']]
        run_rows.append([r['task_index'], r['profile'], t['entry'], t['target'], r['manifest_seed'], r['q_seed'], r['d_star'],
                         m['q']['return'], m['dp']['return'], m['dijkstra']['return'], m['greedy']['return'], bb,
                         m['q']['return'] - bb, m['dp']['return'] - m['q']['return'],
                         m['q']['p_goal'], m['dp']['p_goal'], m['dijkstra']['p_goal'], m['greedy']['p_goal'],
                         m['q']['p_detected'], m['dp']['p_detected'], m['dijkstra']['p_detected'], m['greedy']['p_detected'],
                         r['q_sha256']])
        by_job[(r['task_index'], r['manifest_seed'])].append(r)
    job_rows, jobs = [], {}
    for (ti, ms), g in sorted(by_job.items()):
        m0 = g[0]['metrics']
        q = [x['metrics']['q']['return'] for x in g]
        bb = max(m0['dijkstra']['return'], m0['greedy']['return'])
        rec = {'task_index': ti, 'profile': g[0]['profile'], 'manifest_seed': ms, 'n_seeds': len(g), 'q': mean(q), 'q_sd': sd(q),
               'dp': m0['dp']['return'], 'dijkstra': m0['dijkstra']['return'], 'greedy': m0['greedy']['return'], 'bb': bb,
               'q_p_goal': mean([x['metrics']['q']['p_goal'] for x in g]), 'dp_p_goal': m0['dp']['p_goal'],
               'dijkstra_p_goal': m0['dijkstra']['p_goal'], 'greedy_p_goal': m0['greedy']['p_goal']}
        rec['diff'] = rec['q'] - bb
        jobs[(ti, ms)] = rec
        job_rows.append([ti, rec['profile'], ms, rec['n_seeds'], rec['q'], rec['q_sd'], rec['dp'], rec['dijkstra'], rec['greedy'],
                         bb, rec['diff'], rec['dp'] - rec['q'], rec['q_p_goal'], rec['dp_p_goal'], rec['dijkstra_p_goal'],
                         rec['greedy_p_goal']])
    by_task = defaultdict(list)
    for rec in jobs.values():
        by_task[rec['task_index']].append(rec)
    task_rows, tasks = [], {}
    for ti, g in sorted(by_task.items()):
        rec = {k: mean([x[k] for x in g]) for k in ('q', 'dp', 'dijkstra', 'greedy', 'bb', 'diff', 'q_p_goal', 'dp_p_goal',
                                                     'dijkstra_p_goal', 'greedy_p_goal')}
        rec.update(task_index=ti, profile=g[0]['profile'], n_manifests=len(g),
                   diff_sd_across_manifests=sd([x['diff'] for x in g]))
        tasks[ti] = rec
        task_rows.append([ti, rec['profile'], plan['tasks'][ti]['entry'], rec['n_manifests'], rec['q'], rec['dp'], rec['dijkstra'],
                          rec['greedy'], rec['bb'], rec['diff'], rec['diff_sd_across_manifests'], rec['dp'] - rec['q']])
    return run_rows, job_rows, jobs, task_rows, tasks


def statistics(rows, jobs, tasks):
    import numpy as np
    import scipy
    from scipy import stats as st

    def signflip_exact(d):
        """Exact two-sided sign-flip permutation test of mean(d)=0 (scipy permutation_test, full enumeration)."""
        d = np.asarray(d, dtype=float)
        if len(d) < 2 or np.all(d == 0):
            return None
        res = st.permutation_test((d,), lambda x, axis: np.mean(x, axis=axis), permutation_type='samples',
                                  n_resamples=np.inf, alternative='two-sided')
        # Cross-check against a manual full enumeration (2^n sign vectors).
        obs = abs(d.mean())
        n = len(d)
        signs = ((np.arange(2 ** n)[:, None] >> np.arange(n)) & 1) * 2 - 1
        null = np.abs((signs * d).mean(axis=1))
        manual = float(np.mean(null >= obs - 1e-12 * max(1.0, obs)))
        return {'p': float(res.pvalue), 'p_manual_enumeration': manual, 'n_sign_vectors': int(2 ** n),
                # zeros flip to themselves, so only nonzero differences create distinct sign vectors
                'min_attainable_p': float(min(1.0, 2 / 2 ** int(np.count_nonzero(d))))}

    def wilcoxon(d, zero_method, method, correction=False):
        d = np.asarray(d, dtype=float)
        if len(d) < 2 or np.all(d == 0):
            return None
        res = st.wilcoxon(d, zero_method=zero_method, correction=correction, method=method, alternative='two-sided')
        return {'W': float(res.statistic), 'p': float(res.pvalue)}

    def snap(x):
        # Averaging five identical floats can leave ~1e-15 round-off; such a difference is a tie (every underlying
        # run-level difference is exactly 0). Pre-specified tolerance: |d| <= ZERO_TOL counts as zero.
        return 0.0 if abs(x) <= ZERO_TOL else x

    out, primary_p = [], {}
    for prof in PROFILES:
        tl = [snap(tasks[t]['diff']) for t in sorted(tasks) if tasks[t]['profile'] == prof]
        jl = [snap(jobs[k]['diff']) for k in sorted(jobs) if jobs[k]['profile'] == prof]
        sl = [r['metrics']['q']['return'] - max(r['metrics']['dijkstra']['return'], r['metrics']['greedy']['return'])
              for r in sorted(rows, key=lambda r: (r['task_index'], r['manifest_seed'], r['q_seed'])) if r['profile'] == prof]
        n = len(tl)
        rec = {'profile': prof, 'unit': 'task', 'n_tasks': n, 'n_jobs': len(jl), 'n_runs': len(sl),
               'mean_diff_task_level': mean(tl), 'median_diff_task_level': float(np.median(tl)),
               'sd_diff_task_level': sd(tl), 'n_tasks_nonzero': sum(1 for x in tl if x != 0),
               'n_tasks_diff_positive': sum(1 for x in tl if x > 0), 'n_tasks_diff_negative': sum(1 for x in tl if x < 0)}
        if n >= 2:
            sf = signflip_exact(tl)
            rec['primary_method'] = 'exact two-sided sign-flip permutation test of mean task-level difference (scipy.stats.permutation_test, full enumeration)'
            rec['primary_p'] = sf['p'] if sf else None
            rec['primary_p_manual_enumeration'] = sf['p_manual_enumeration'] if sf else None
            rec['min_attainable_p'] = sf['min_attainable_p'] if sf else None
            tcrit = float(st.t.ppf(0.975, n - 1))
            half = tcrit * sd(tl) / math.sqrt(n)
            rec['ci95_low_t'], rec['ci95_high_t'] = mean(tl) - half, mean(tl) + half
            rec['ci_method'] = f't-interval on {n} task-level differences (df={n - 1}); approximate, assumes near-normal task differences'
            wt = wilcoxon(tl, 'pratt', 'auto')
            rec['secondary_wilcoxon_task_W'], rec['secondary_wilcoxon_task_p'] = (wt['W'], wt['p']) if wt else (None, None)
            rec['secondary_wilcoxon_task_method'] = "scipy.stats.wilcoxon(zero_method='pratt', method='auto')"
            wj = wilcoxon(jl, 'pratt', 'auto')
            rec['sensitivity_job_level_wilcoxon_p'] = wj['p'] if wj else None
            rec['sensitivity_job_level_note'] = 'treats 3 manifests of the same task as independent: anti-conservative'
            if sf:
                primary_p[prof] = sf['p']
            rec['p_null_reason'] = '' if sf else 'all task-level differences are exactly zero'
        else:
            rec.update(primary_method='none', primary_p=None, primary_p_manual_enumeration=None, min_attainable_p=None,
                       ci95_low_t=None, ci95_high_t=None, ci_method='',
                       secondary_wilcoxon_task_W=None, secondary_wilcoxon_task_p=None, secondary_wilcoxon_task_method='',
                       sensitivity_job_level_wilcoxon_p=None, sensitivity_job_level_note='',
                       p_null_reason=f'only {n} task: no between-task replication; descriptive only, no inference to a task population')
        legacy = wilcoxon(sl, 'wilcox', 'approx', correction=True)
        rec['legacy_seed_level_scipy_p'] = legacy['p'] if legacy else None
        rec['legacy_seed_level_note'] = ('reproduces the historical analysis (each seed paired with a repeated baseline, n=runs); '
                                         'kept for comparison only, not valid as independent pairs')
        out.append(rec)
    # Holm-Bonferroni over the primary tests that exist.
    order = sorted(primary_p, key=lambda k: primary_p[k])
    m = len(order)
    adjusted, running = {}, 0.0
    for i, k in enumerate(order):
        running = max(running, min(1.0, (m - i) * primary_p[k]))
        adjusted[k] = running
    for rec in out:
        rec['primary_p_holm'] = adjusted.get(rec['profile'])
        rec['holm_family_size'] = m if rec['profile'] in adjusted else None
    env = {'scipy': scipy.__version__, 'numpy': np.__version__, 'python': sys.version.split()[0], 'alpha': ALPHA,
           'zero_tolerance': ZERO_TOL}
    return out, env


def descriptive(rows, tasks):
    out = []
    groups = [(p, [r for r in rows if r['profile'] == p]) for p in PROFILES] + [('ALL_PROFILES_SECONDARY', rows)]
    for name, g in groups:
        rec = {'profile': name, 'n_tasks': len({r['task_index'] for r in g}),
               'n_jobs': len({(r['task_index'], r['manifest_seed']) for r in g}), 'n_runs': len(g)}
        for m in METHODS:
            rec[f'{m}_return_mean'] = mean([r['metrics'][m]['return'] for r in g])
            rec[f'{m}_p_goal_mean'] = mean([r['metrics'][m]['p_goal'] for r in g])
            rec[f'{m}_p_detected_mean'] = mean([r['metrics'][m]['p_detected'] for r in g])
        rec['best_baseline_return_mean'] = mean([max(r['metrics']['dijkstra']['return'], r['metrics']['greedy']['return']) for r in g])
        rec['q_minus_best_baseline_mean'] = rec['q_return_mean'] - rec['best_baseline_return_mean']
        rec['q_minus_dijkstra_mean'] = rec['q_return_mean'] - rec['dijkstra_return_mean']
        rec['q_minus_greedy_mean'] = rec['q_return_mean'] - rec['greedy_return_mean']
        rec['dp_minus_q_mean'] = rec['dp_return_mean'] - rec['q_return_mean']
        tl = [tasks[t]['q'] for t in sorted(tasks) if name == 'ALL_PROFILES_SECONDARY' or tasks[t]['profile'] == name]
        rec['q_return_mean_task_weighted'] = mean(tl)
        rec['weighting'] = ('equal weight per run; design is balanced (3 manifests x 5 Q seeds per task), so run-, job- and '
                            'task-weighted means coincide' if abs(rec['q_return_mean'] - rec['q_return_mean_task_weighted']) < 1e-9
                            else 'equal weight per run (unbalanced)')
        out.append(rec)
    return out


def remediation_and_diagnostics(rows):
    rem = []
    for m in METHODS:
        rr = [r['remediation'][m] for r in rows]
        rem.append({'method': m, 'n_runs': len(rr), 'delta_V_mean': mean([x['delta_V'] for x in rr]),
                    'delta_P_goal_mean': mean([x['delta_P_goal'] for x in rr]),
                    'delta_P_detected_mean': mean([x['delta_P_detected'] for x in rr]),
                    'bounded_reachable_rate': mean([1.0 if x['bounded_reachable'] else 0.0 for x in rr]),
                    'alternative_edge_coverage_mean': mean([x['alternative_edge_coverage'] for x in rr]),
                    'removed_edges_mean': mean([len(x['removed']) for x in rr])})
    tc = defaultdict(int)
    for r in rows:
        for k, v in r['termination_counts'].items():
            tc[k] += v
    diag = {'runs_complete': len(rows), 'episodes_per_run': rows[0]['episodes'],
            'episodes_total': sum(sum(r['termination_counts'].values()) for r in rows),
            'termination_totals': dict(sorted(tc.items())), 'learning_curve_available': False,
            'learning_curve_note': 'rows store only final Q SHA and termination totals; no per-episode checkpoints were saved'}
    return rem, diag


def build(out_dir):
    lock, full, plan, dataset = load_anchors()
    rows, index, problems = load_rows(lock, full, plan)
    inv = invariants(rows, plan, dataset)
    inv['duplicates'] = {'count': problems.get('duplicates', 0), 'status': 'VERIFIED',
                         'scope': 'unique (task_index, manifest_seed, q_seed) over 615 rows and exact plan grid'}
    rep = reproducibility(rows)
    run_rows, job_rows, jobs, task_rows, tasks = tables(rows, plan)
    stats, env = statistics(rows, jobs, tasks)
    desc = descriptive(rows, tasks)
    rem, diag = remediation_and_diagnostics(rows)

    out_dir.mkdir(parents=True)
    write_csv(out_dir / 'ROW_INDEX.csv', ['row_file', 'row_sha256', 'marker_file'], index)
    write_csv(out_dir / 'RUN_TABLE.csv',
              ['task_index', 'profile', 'entry', 'target', 'manifest_seed', 'q_seed', 'd_star', 'Q_return', 'DP_return',
               'Dijkstra_return', 'Greedy_return', 'best_baseline_return', 'Q_minus_best_baseline', 'DP_minus_Q',
               'Q_p_goal', 'DP_p_goal', 'Dijkstra_p_goal', 'Greedy_p_goal', 'Q_p_detected', 'DP_p_detected',
               'Dijkstra_p_detected', 'Greedy_p_detected', 'q_sha256'], run_rows)
    write_csv(out_dir / 'JOB_TABLE.csv',
              ['task_index', 'profile', 'manifest_seed', 'n_q_seeds', 'Q_return_mean_over_seeds', 'Q_return_sd_over_seeds',
               'DP_return', 'Dijkstra_return', 'Greedy_return', 'best_baseline_return', 'Q_minus_best_baseline', 'DP_minus_Q',
               'Q_p_goal_mean_over_seeds', 'DP_p_goal', 'Dijkstra_p_goal', 'Greedy_p_goal'], job_rows)
    write_csv(out_dir / 'TASK_TABLE.csv',
              ['task_index', 'profile', 'entry', 'n_manifests', 'Q_return', 'DP_return', 'Dijkstra_return', 'Greedy_return',
               'best_baseline_return', 'Q_minus_best_baseline', 'Q_minus_best_baseline_sd_across_manifests', 'DP_minus_Q'], task_rows)
    dk = list(desc[0].keys())
    write_csv(out_dir / 'PROFILE_DESCRIPTIVE.csv', dk, [[d[k] for k in dk] for d in desc])
    sk = list(stats[0].keys())
    write_csv(out_dir / 'STATISTICAL_TESTS_CORRECTED.csv', sk, [[s[k] for k in sk] for s in stats])
    rk = list(rem[0].keys())
    write_csv(out_dir / 'REMEDIATION_SUMMARY.csv', rk, [[x[k] for k in rk] for x in rem])
    (out_dir / 'DIAGNOSTICS.json').write_text(json.dumps(diag, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    (out_dir / 'INVARIANTS.json').write_text(json.dumps(inv, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    (out_dir / 'REPRODUCIBILITY.json').write_text(json.dumps(rep, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    produced = sorted(p.name for p in out_dir.iterdir())
    manifest = {
        'schema': SCHEMA, 'result_version': RESULT_VERSION, 'a3_used': False,
        'analysis_status': 'POST_HOC_CORRECTION (results were viewed before this analysis; not pre-registered)',
        'source_lock_sha256': SOURCE_LOCK_SHA256, 'full_plan_sha256': FULL_PLAN_SHA256,
        'dataset_sha256': lock['dataset_sha256'], 'task_plan_sha256': lock['plan_sha256'],
        'config_sha256': lock['config_sha256'], 'model_source_digest': lock['model_source_digest'],
        'model_version': lock['model_version'], 'horizon': full['horizon'], 'episodes': full['episodes'],
        'runs': len(rows), 'jobs': len(jobs), 'tasks': len(tasks),
        'manifest_seeds': full['manifest_seeds'], 'q_seeds': full['q_seeds'],
        'generator': 'scripts/r3_probes/v4_aggregate_correction_v1.py',
        'generator_sha256': sha_file(Path(__file__)), 'stat_environment': env,
        'verification_scope': {
            'row_markers': f'{len(index)}/{len(index)} row .sha256.json markers recomputed and matched',
            'row_identity': 'dataset/model/plan/config SHA, profile, profile SHA per manifest, d*, horizon, episodes vs SHA-pinned plan',
            'grid': 'exact task x manifest_seed x q_seed grid, no duplicate, none missing',
            'invariants': {k: v['status'] for k, v in inv.items()},
            'reproducibility': f"{rep['repeat_identities_matched']} repeated identity matched; "
                               f"{rep['runs_of_615_independently_repeated']} of 615 registered runs re-executed",
        },
        'files': {name: sha_file(out_dir / name) for name in produced},
    }
    (out_dir / 'CORRECTED_RESULTS_MANIFEST.json').write_text(json.dumps(manifest, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    return manifest


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    ap.add_argument('--replace', action='store_true')
    a = ap.parse_args()
    target = Path(a.out).resolve()
    if (V4 / 'results_v4').resolve() in (target, *target.parents):
        raise SystemExit('refusing to write inside the locked results_v4/')
    if target.exists() and not a.replace:
        raise SystemExit(f'{target} exists; pass --replace to republish')
    staging = target.with_name(target.name + f'.staging-{os.getpid()}')
    if staging.exists():
        shutil.rmtree(staging)
    try:
        manifest = build(staging)
    except Fail as error:
        shutil.rmtree(staging, ignore_errors=True)
        raise SystemExit(f'VERIFICATION_FAILED: {error}')
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    if target.exists():
        old = target.with_name(target.name + f'.old-{os.getpid()}')
        os.replace(target, old)
        os.replace(staging, target)
        shutil.rmtree(old)
    else:
        os.replace(staging, target)
    print(json.dumps({'published': str(target), 'files': len(manifest['files']),
                      'verification_scope': manifest['verification_scope']}, indent=1))


if __name__ == '__main__':
    main()
