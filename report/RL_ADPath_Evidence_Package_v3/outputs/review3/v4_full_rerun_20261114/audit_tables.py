"""Recompute the registered-study tables of Chapter 5 (Tables 37, 38, 39, 59) from result rows and compare them with
the numbers printed in report/output/CHAPTER_5_DRAFT.md. Usage: audit_tables.py [locked|rerun]
  locked: rows in outputs/review3/rl_goal_a_v4_completion_v1/full_runs_v4/rows (the registered rows)
  rerun : the same rows, but only counted if the 2026-11-14 re-run reproduced them byte for byte
Read-only; prints the comparison and writes AUDIT_<mode>.json in this folder."""
import glob
import itertools
import json
import math
import os
import re
import statistics
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
ROWS = os.path.join(ROOT, 'outputs/review3/rl_goal_a_v4_completion_v1/full_runs_v4/rows')
MD = os.path.join(ROOT, 'report/output/CHAPTER_5_DRAFT.md')
TOL = 1e-9
ORDER = ['ACL_PROFILE', 'KERBEROS_PROFILE', 'GPO_PROFILE', 'MIXED_PROFILE', 'FULL_PROFILE']
SHORT = {'ACL_PROFILE': 'ACL', 'KERBEROS_PROFILE': 'KERBEROS', 'GPO_PROFILE': 'GPO', 'MIXED_PROFILE': 'MIXED', 'FULL_PROFILE': 'FULL'}

mode = sys.argv[1] if len(sys.argv) > 1 else 'locked'
rows = []
for f in sorted(glob.glob(os.path.join(ROWS, 'task_*_m*_q*.json'))):
    if f.endswith('.sha256.json'):
        continue
    rows.append(json.load(open(f, encoding='utf8')))
assert len(rows) == 615, len(rows)
if mode == 'rerun':
    ok = set()
    for f in glob.glob(os.path.join(HERE, 'logs/runs/repro_shard*.jsonl')):
        for line in open(f, encoding='utf8'):
            r = json.loads(line)
            if r['row_identical'] and r['q_sha_match']:
                ok.add(r['run_id'])
    rows = [r for r in rows if f"task_{r['task_index']}_m{r['manifest_seed']}_q{r['q_seed']}" in ok]
    print('rows reproduced byte for byte by the re-run:', len(rows))

M = lambda r, m, k: r['metrics'][m][k]
by_task = defaultdict(list)
for r in rows:
    by_task[(r['task_index'], r['profile'])].append(r)

# ---- run-level profile means (Tables 37, 38): balanced design, so equal to task-level means
t37, t38 = {}, {}
for p in ORDER + ['ALL']:
    sel = [r for r in rows if p == 'ALL' or r['profile'] == p]
    mean = lambda f: statistics.fmean(f(r) for r in sel)
    q, dp, dij, tg = (mean(lambda r, m=m: M(r, m, 'return')) for m in ('q', 'dp', 'dijkstra', 'greedy'))
    best = mean(lambda r: M(r, 'q', 'return') - max(M(r, 'dijkstra', 'return'), M(r, 'greedy', 'return')))
    t37[p] = [q, dp, dij, tg, q - dij, best, dp - q]
    t38[p] = [mean(lambda r, m=m, k=k: M(r, m, k)) for m in ('q', 'dp', 'dijkstra', 'greedy') for k in ('p_goal', 'p_detected')]

# ---- task level (Table 39 and Table 59)
task = {}
for (i, p), rs in by_task.items():
    tm = lambda f: statistics.fmean(f(r) for r in rs)
    task[i] = {'profile': p, 'q': tm(lambda r: M(r, 'q', 'return')), 'dp': tm(lambda r: M(r, 'dp', 'return')),
               'dij': tm(lambda r: M(r, 'dijkstra', 'return')), 'tg': tm(lambda r: M(r, 'greedy', 'return')),
               'qbest': tm(lambda r: M(r, 'q', 'return') - max(M(r, 'dijkstra', 'return'), M(r, 'greedy', 'return')))}
wdl = lambda d: [sum(x > TOL for x in d), sum(abs(x) <= TOL for x in d), sum(x < -TOL for x in d)]
t39 = {}
for p in ORDER + ['ALL']:
    sel = [t for t in task.values() if p == 'ALL' or t['profile'] == p]
    t39[p] = [wdl([t['q'] - t['dij'] for t in sel]), wdl([t['q'] - t['tg'] for t in sel]), sum(abs(t['q'] - t['dp']) <= TOL for t in sel)]


def perm_p(d):
    """Exact two-sided sign-flip permutation p of the mean, by full enumeration."""
    obs = abs(statistics.fmean(d))
    n = len(d)
    hits = sum(abs(statistics.fmean([s * x for s, x in zip(signs, d)])) >= obs - 1e-12 for signs in itertools.product((1, -1), repeat=n))
    return hits / 2 ** n


T975 = {9: 2.2621571627409915}


def wilcoxon_exact(d):
    """Exact two-sided Wilcoxon signed-rank p (zeros dropped; average ranks for ties; full enumeration)."""
    nz = [x for x in d if abs(x) > TOL]
    if not nz:
        return 1.0
    a = sorted(nz, key=abs)
    ranks, i = [0.0] * len(a), 0
    while i < len(a):
        j = i
        while j + 1 < len(a) and abs(abs(a[j + 1]) - abs(a[i])) <= 1e-12:
            j += 1
        for k in range(i, j + 1):
            ranks[k] = (i + j) / 2 + 1
        i = j + 1
    wplus = sum(r for r, x in zip(ranks, a) if x > 0)
    total = sum(ranks)
    dist = [sum(r for r, s in zip(ranks, signs) if s) for signs in itertools.product((0, 1), repeat=len(a))]
    centre = total / 2
    return sum(abs(w - centre) >= abs(wplus - centre) - 1e-12 for w in dist) / len(dist)


t59 = {}
for p in ORDER[:4]:
    d = [t['qbest'] for t in task.values() if t['profile'] == p]
    m, sd = statistics.fmean(d), statistics.stdev(d)
    h = T975[len(d) - 1] * sd / math.sqrt(len(d))
    t59[p] = {'n': len(d), 'nonzero': sum(abs(x) > TOL for x in d), 'mean': m, 'median': statistics.median(d),
              'ci': [m - h, m + h], 'perm_p': perm_p(d), 'wilcoxon_p': wilcoxon_exact(d)}
ps = sorted((v['perm_p'], k) for k, v in t59.items())
running = 0.0
for rank, (pv, k) in enumerate(ps):
    running = max(running, min(1.0, (len(ps) - rank) * pv))
    t59[k]['holm_p'] = running

# ---- compare with the Markdown
md = open(MD, encoding='utf8').read()


def table_rows(caption_start):
    i = md.index(caption_start)
    block = md[i:].split('\n\n', 2)[1]
    out = {}
    for line in block.splitlines()[2:]:
        cells = [c.strip() for c in line.strip('|').split('|')]
        out[cells[0]] = cells[1:]
    return out


def num(s):
    s = s.replace('−', '-').replace(',', '')
    return float(re.findall(r'-?\d+(?:\.\d+)?', s)[0])


issues, checked = [], 0


def cmp(label, printed, value, decimals):
    global checked
    checked += 1
    if abs(num(printed) - round(value, decimals)) > 0.6 * 10 ** -decimals:
        issues.append(f'{label}: printed {printed}, computed {value:.{decimals + 2}f}')


T37 = table_rows('Table 37:')
for p in ORDER + ['ALL']:
    key = 'All (secondary)' if p == 'ALL' else SHORT[p]
    cells = T37[key][1:]
    for name, pr, v in zip(['Q', 'DP', 'Dijkstra', 'TopoGreedy', 'Q-Dij', 'Q-best', 'DP-Q'], cells, t37[p]):
        cmp(f'T37 {key} {name}', pr, v, 4)
T38 = table_rows('Table 38:')
for p in ORDER + ['ALL']:
    key = 'All' if p == 'ALL' else SHORT[p]
    for j, (pr, v) in enumerate(zip(T38[key], t38[p])):
        cmp(f'T38 {key} col{j}', pr, v, 4)
T39 = table_rows('Table 39:')
for p in ORDER + ['ALL']:
    key = 'All 41 tasks' if p == 'ALL' else SHORT[p]
    got = [T39[key][0], T39[key][1], T39[key][2]]
    want = ['/'.join(map(str, t39[p][0])), '/'.join(map(str, t39[p][1])), str(t39[p][2])]
    checked += 3
    for g, w, n in zip(got, want, ('vs Dij', 'vs TG', 'Q=DP')):
        if g != w:
            issues.append(f'T39 {key} {n}: printed {g}, computed {w}')
T59 = table_rows('Table 59:')
for p in ORDER[:4]:
    c, v = T59[SHORT[p]], t59[p]
    cmp(f'T59 {SHORT[p]} mean', c[1], v['mean'], 3)
    cmp(f'T59 {SHORT[p]} median', c[2], v['median'], 3)
    lo, hi = [x.strip() for x in c[3].strip('[]').split(',')]
    cmp(f'T59 {SHORT[p]} ci_lo', lo, v['ci'][0], 3)
    cmp(f'T59 {SHORT[p]} ci_hi', hi, v['ci'][1], 3)
    for name, idx, dec in (('perm', 4, 3), ('holm', 5, 3), ('wilcoxon', 6, 3)):
        val = v[{'perm': 'perm_p', 'holm': 'holm_p', 'wilcoxon': 'wilcoxon_p'}[name]]
        pr = num(c[idx])
        checked += 1
        if abs(pr - val) > max(5e-4, 0.006 * val):
            issues.append(f'T59 {SHORT[p]} {name}: printed {c[idx]}, computed {val:.5f}')

out = {'mode': mode, 'rows': len(rows), 'cells_checked': checked, 'issues': issues, 't37': t37, 't38': t38, 't39': t39, 't59': t59}
json.dump(out, open(os.path.join(HERE, f'AUDIT_{mode}.json'), 'w', encoding='utf8'), indent=1)
print('cells checked', checked, 'issues', len(issues))
for x in issues:
    print('  ', x)
