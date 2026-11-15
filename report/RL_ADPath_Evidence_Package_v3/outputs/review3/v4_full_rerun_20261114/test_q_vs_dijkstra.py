"""Task-level test of Q - Dijkstra (the benchmark of the registered capstone proposal) on the 615 registered rows.
Same procedure as the registered V4 test (exact two-sided sign-flip permutation of the task-level mean, Holm over the four
profiles with 10 tasks, t-interval, exact Wilcoxon), only the comparator differs. Not part of the V4 pre-registration,
whose primary comparator was the best baseline. Read-only; writes Q_VS_DIJKSTRA_TEST.json next to this file."""
import itertools, json, math, os, statistics, glob
from collections import defaultdict
HERE = os.path.dirname(os.path.abspath(__file__))
ROWS = os.path.join(HERE, '..', 'rl_goal_a_v4_completion_v1', 'full_runs_v4', 'rows')
TOL = 1e-9
rows = [json.load(open(f, encoding='utf8')) for f in glob.glob(os.path.join(ROWS, 'task_*_m*_q*.json')) if not f.endswith('.sha256.json')]
assert len(rows) == 615
task = defaultdict(list)
for r in rows:
    task[(r['task_index'], r['profile'])].append(r['metrics']['q']['return'] - r['metrics']['dijkstra']['return'])
def perm(d):
    obs = abs(statistics.fmean(d))
    return sum(abs(statistics.fmean([s * x for s, x in zip(sg, d)])) >= obs - 1e-12 for sg in itertools.product((1, -1), repeat=len(d))) / 2 ** len(d)
def wilcoxon(d):
    a = sorted([x for x in d if abs(x) > TOL], key=abs)
    if not a: return 1.0
    ranks, i = [0.0] * len(a), 0
    while i < len(a):
        j = i
        while j + 1 < len(a) and abs(abs(a[j + 1]) - abs(a[i])) <= 1e-12: j += 1
        for k in range(i, j + 1): ranks[k] = (i + j) / 2 + 1
        i = j + 1
    w = sum(r for r, x in zip(ranks, a) if x > 0); c = sum(ranks) / 2
    dist = [sum(r for r, s in zip(ranks, sg) if s) for sg in itertools.product((0, 1), repeat=len(a))]
    return sum(abs(x - c) >= abs(w - c) - 1e-12 for x in dist) / len(dist)
out = {}
for p in ('ACL_PROFILE', 'KERBEROS_PROFILE', 'GPO_PROFILE', 'MIXED_PROFILE'):
    d = [statistics.fmean(v) for (i, pp), v in sorted(task.items()) if pp == p]
    m, sd = statistics.fmean(d), statistics.stdev(d); h = 2.2621571627409915 * sd / math.sqrt(len(d))
    out[p] = {'tasks': len(d), 'win_draw_loss': [sum(x > TOL for x in d), sum(abs(x) <= TOL for x in d), sum(x < -TOL for x in d)],
              'mean': m, 'median': statistics.median(d), 't95': [m - h, m + h], 'perm_p': perm(d), 'wilcoxon_p': wilcoxon(d)}
run = 0.0
for k, (pv, p) in enumerate(sorted((v['perm_p'], p) for p, v in out.items())):
    run = max(run, min(1.0, (4 - k) * pv)); out[p]['holm_p'] = run
json.dump(out, open(os.path.join(HERE, 'Q_VS_DIJKSTRA_TEST.json'), 'w', encoding='utf8'), indent=1)
for p, v in out.items():
    print(f"{p:17s} W/D/L {v['win_draw_loss']} mean {v['mean']:.3f} median {v['median']:.3f} t95 [{v['t95'][0]:.3f}, {v['t95'][1]:.3f}] perm {v['perm_p']:.5f} Holm {v['holm_p']:.5f} Wilcoxon {v['wilcoxon_p']:.5f}")
