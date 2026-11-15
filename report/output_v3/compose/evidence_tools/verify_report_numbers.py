"""Recompute the key numbers of the RL-ADPath report (v3) from the stored result files of this evidence package.

Standard library only; read-only; runs in seconds. Run from the package root (or the repository root after the
package was extracted into it):

    python tools/verify_report_numbers.py

Each check prints OK or MISMATCH with the recomputed and the reported value. Exit code 0 = all checks OK.
"""
import csv
import glob
import itertools
import json
import os
import statistics
import sys

ROOT = os.environ.get('RLAD_EVIDENCE_ROOT') or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
R3 = os.path.join(ROOT, 'outputs', 'review3')
C5_ROWS = os.path.join(R3, 'rl_goal_a_v4_completion_v1', 'full_runs_v4', 'rows')
RERUN = os.path.join(R3, 'v4_full_rerun_20261114')
T2 = os.path.join(R3, 'v4_t2_registered_tasks_20261114')
READY = os.path.join(R3, 'rl_goal_a_v4_t2_demo_readiness_v1', 'DEMO_READINESS.json')
PROFILES = ['ACL_PROFILE', 'KERBEROS_PROFILE', 'GPO_PROFILE', 'MIXED_PROFILE', 'FULL_PROFILE']
EPS = 1e-9
failures = []


def check(name, got, expected, tol):
    ok = abs(got - expected) <= tol
    print(f"{'OK      ' if ok else 'MISMATCH'} {name}: recomputed {got:.6f}, reported {expected} (tolerance {tol})")
    if not ok:
        failures.append(name)


def check_eq(name, got, expected):
    ok = got == expected
    print(f"{'OK      ' if ok else 'MISMATCH'} {name}: recomputed {got}, reported {expected}")
    if not ok:
        failures.append(name)


def load_json(p):
    with open(p, encoding='utf-8') as f:
        return json.load(f)


def mean(xs):
    return sum(xs) / len(xs)


# ---------------- task profile of each task index (from the stored T2 task table) ----------------
with open(os.path.join(T2, 'T2_TASKS.csv'), encoding='utf-8') as f:
    TASKS = list(csv.DictReader(f))
PROFILE_OF = {int(r['task_index']): r['profile'] for r in TASKS}

# ---------------- 1. Original C5 study: Table "Mean expected return per profile, original C5 study" ----------------
print('\n[1] Original C5 study, 615 locked result rows')
rows = [load_json(p) for p in sorted(glob.glob(os.path.join(C5_ROWS, 'task_*_m*_q*.json'))) if not p.endswith('.sha256.json')]
check_eq('C5 locked rows', len(rows), 615)


def task_index(r):
    for k in ('task_index', 'index'):
        if k in r:
            return int(r[k])
    raise KeyError('task index')


per_task = {}
for r in rows:
    per_task.setdefault(task_index(r), []).append(r)
check_eq('C5 runs per task (all 15)', sorted({len(v) for v in per_task.values()}), [15])
REPORTED_37 = {  # profile: (C5, DP, Dijkstra, Topology Greedy), 4 decimals in the report
    'ACL_PROFILE': (73.6742, 74.4321, 63.0490, 69.7480), 'KERBEROS_PROFILE': (35.8343, 36.9104, 36.9104, 36.9104),
    'GPO_PROFILE': (5.7559, 6.7981, 5.0610, 5.0610), 'MIXED_PROFILE': (72.6474, 74.2721, 58.9154, 68.5192),
    'FULL_PROFILE': (70.7493, 72.8454, 55.3341, 66.7093)}
for prof, exp in REPORTED_37.items():
    rs = [r for r in rows if PROFILE_OF[task_index(r)] == prof]
    for m, e in zip(('q', 'dp', 'dijkstra', 'greedy'), exp):
        check(f'{prof} {m} mean return', mean([r['metrics'][m]['return'] for r in rs]), e, 5e-5)
check('All tasks DP - C5', mean([r['metrics']['dp']['return'] - r['metrics']['q']['return'] for r in rows]), 1.1489, 5e-5)
check_eq('C5 above DP (invariant violations)', sum(r['metrics']['q']['return'] > r['metrics']['dp']['return'] + EPS for r in rows), 0)


# exact two-sided sign-flip permutation test on 10 task means, Holm over the 4 profiles with 10 tasks
def perm_p(d):
    obs = abs(sum(d))
    n = 0
    for signs in itertools.product((1, -1), repeat=len(d)):
        if abs(sum(s * x for s, x in zip(signs, d))) >= obs - 1e-12:
            n += 1
    return n / 2 ** len(d)


def holm(ps):
    order = sorted(ps, key=ps.get)
    out, run = {}, 0.0
    for i, k in enumerate(order):
        run = max(run, min(1.0, (len(ps) - i) * ps[k]))
        out[k] = run
    return out


tmean = {t: {m: mean([r['metrics'][m]['return'] for r in v]) for m in ('q', 'dp', 'dijkstra', 'greedy')} for t, v in per_task.items()}
ps = {p: perm_p([tmean[t]['q'] - tmean[t]['dijkstra'] for t in tmean if PROFILE_OF[t] == p]) for p in PROFILES[:4]}
hp = holm(ps)
check('C5 - Dijkstra Holm p, ACL', hp['ACL_PROFILE'], 0.0078, 5e-5)
check('C5 - Dijkstra Holm p, MIXED', hp['MIXED_PROFILE'], 0.0078, 5e-5)
check('C5 - Dijkstra Holm p, GPO', hp['GPO_PROFILE'], 0.260, 5e-4)
check('C5 - Dijkstra Holm p, KERBEROS', hp['KERBEROS_PROFILE'], 0.250, 5e-4)
check_eq('C5 task wins over Dijkstra (of 41)', sum(tmean[t]['q'] > tmean[t]['dijkstra'] + EPS for t in tmean), 28)

# ---------------- 2. Full re-run of 2026-11-14 ----------------
print('\n[2] Full re-run of the 615 C5 runs (2026-11-14)')
s = load_json(os.path.join(RERUN, 'logs', 'REPRODUCTION_SUMMARY.json'))
check_eq('re-run rows identical', s['row_identical'], 615)
check_eq('re-run Q SHA-256 identical', s['q_sha_match'], 615)
with open(os.path.join(RERUN, 'REPRODUCTION_615.csv'), encoding='utf-8') as f:
    rep = list(csv.DictReader(f))
check_eq('REPRODUCTION_615.csv rows with row_identical = True', sum(r['row_identical'] == 'True' for r in rep), 615)

# ---------------- 3. T2 on the same 615 identities ----------------
print('\n[3] T2 on the 615 registered identities')
with open(os.path.join(T2, 'T2_ROWS.csv'), encoding='utf-8') as f:
    t2 = list(csv.DictReader(f))
check_eq('T2 rows', len(t2), 615)
fl = lambda r, k: float(r[k])
REPORTED_T2 = {'ACL_PROFILE': 74.152, 'KERBEROS_PROFILE': 36.817, 'GPO_PROFILE': 6.619, 'MIXED_PROFILE': 74.080, 'FULL_PROFILE': 72.543}
for prof, e in REPORTED_T2.items():
    check(f'{prof} T2 mean return', mean([fl(r, 't2_return') for r in t2 if r['profile'] == prof]), e, 5e-4)
check('All tasks DP - T2', mean([fl(r, 'dp') - fl(r, 't2_return') for r in t2]), 0.189, 5e-4)
check_eq('T2 above DP (invariant violations)', sum(fl(r, 't2_return') > fl(r, 'dp') + EPS for r in t2), 0)
check_eq('C5 return in T2_ROWS equals the locked C5 row', sum(
    abs(fl(r, 'c5_return') - next(x['metrics']['q']['return'] for x in per_task[int(r['task_index'])]
                                   if int(x['manifest_seed']) == int(r['manifest_seed']) and int(x['q_seed']) == int(r['q_seed']))) <= EPS for r in t2), 615)
tt = {}
for r in t2:
    tt.setdefault(int(r['task_index']), []).append(r)
t2m = {t: mean([fl(r, 't2_return') for r in v]) for t, v in tt.items()}
c5m = {t: mean([fl(r, 'c5_return') for r in v]) for t, v in tt.items()}
dpm = {t: mean([fl(r, 'dp') for r in v]) for t, v in tt.items()}
check_eq('tasks with T2 = DP (task mean, 1e-9)', sum(abs(t2m[t] - dpm[t]) <= EPS for t in tt), 19)
check_eq('tasks with C5 = DP (task mean, 1e-9)', sum(abs(c5m[t] - dpm[t]) <= EPS for t in tt), 11)
check_eq('T2 vs C5 task wins / draws / losses', [sum(t2m[t] > c5m[t] + EPS for t in tt), sum(abs(t2m[t] - c5m[t]) <= EPS for t in tt),
                                               sum(t2m[t] < c5m[t] - EPS for t in tt)], [30, 11, 0])
fb = {p: max(fl(r, 'fallback_rate') for r in t2 if r['profile'] == p) for p in PROFILES}
check('T2 max per-run fallback rate, MIXED', fb['MIXED_PROFILE'], 0.381, 5e-4)
check('T2 max per-run fallback rate, FULL', fb['FULL_PROFILE'], 0.433, 5e-4)
stops = [r for r in t2 if r['initial_stop'] in ('True', 'true', '1')]
check_eq('T2 runs with STOP at the initial state', len(stops), 51)
check_eq('  of which GPO', sum(r['profile'] == 'GPO_PROFILE' for r in stops), 51)
check_eq('  of which DP value 0', sum(abs(fl(r, 'dp')) <= EPS for r in stops), 50)
check('  DP value of the remaining run', max(fl(r, 'dp') for r in stops), 4.188, 5e-4)
summ = load_json(os.path.join(T2, 'SUMMARY.json'))
check_eq('T2 reproduction gate (checkpoint 50,000 Q SHA = C5 Q SHA)', summ['gate']['sha50_equal'], 615)
check('T2 - C5 Holm p, GPO (stored test)', summ['tests']['T2_minus_C5']['GPO_PROFILE']['holm_p'], 0.0625, 5e-5)

# seed variability: population SD over the 5 Q seeds of each task-manifest cell
cells = {}
for r in t2:
    cells.setdefault((r['task_index'], r['manifest_seed']), []).append(r)
sd = lambda v, k: statistics.pstdev([fl(r, k) for r in v])
check_eq('task-manifest cells', len(cells), 123)
check('mean seed SD, C5', mean([sd(v, 'c5_return') for v in cells.values()]), 1.040, 5e-4)
check('mean seed SD, T2', mean([sd(v, 't2_return') for v in cells.values()]), 0.187, 5e-4)

# ---------------- 4. Choke-point verification ----------------
print('\n[4] Choke-point verification of the 41 registered tasks')
with open(os.path.join(RERUN, 'choke', 'VERIFIED_CHOKES.csv'), encoding='utf-8') as f:
    vc = [r for r in csv.DictReader(f) if r['scope'].startswith('ADSYNTH')]
check_eq('per-task verified chokes', len(vc), 67)
cu = load_json(os.path.join(RERUN, 'CHOKE_UNIQUE.json'))
check_eq('distinct choke edges (CHOKE_UNIQUE.json)', cu['chokes_unique_edges'], 14)
check_eq('tasks with a single-edge choke', cu['tasks_with_choke'], 27)
check_eq('minimal two-edge cut sets', cu['cut_sets_task_level'], 18)

# ---------------- 5. Demo readiness record ----------------
print('\n[5] Demo jobs of the T2 release (readiness record)')
d = load_json(READY)['demos']
check('Demo1 T2 return', d['Demo1']['q']['return'], 56.4938, 5e-5)
check('Demo1 Dijkstra return', d['Demo1']['dijkstra'], 50.3272, 5e-5)
check('Demo2 T2 return', d['Demo2']['q']['return'], 27.2155, 5e-5)
check('Demo2 DP return', d['Demo2']['dp'], 27.3943, 5e-5)
check_eq('Demo1 / Demo2 unseen-state fallbacks (T2)', [d['Demo1']['fallback']['fallback_unseen_state'], d['Demo2']['fallback']['fallback_unseen_state']], [0, 0])

print('\nRESULT:', 'ALL CHECKS OK' if not failures else f'{len(failures)} MISMATCH(ES): {failures}')
sys.exit(1 if failures else 0)
