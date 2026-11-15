"""Recompute Table 41 (development summary) and Table 42 (T2 per task) from the locked development CSVs and compare
them with report/output/CHAPTER_5_DRAFT.md and APPENDIX_DRAFT.md. Read-only."""
import csv
import os
import re
import statistics

HERE = os.path.dirname(os.path.abspath(__file__))
R3 = os.path.abspath(os.path.join(HERE, '..'))
ROOT = os.path.abspath(os.path.join(R3, '..', '..'))
rd = lambda p: list(csv.DictReader(open(os.path.join(R3, p), encoding='utf8')))
closure = rd('rl_goal_a_v4_final_technical_closure_v1/DEVELOPMENT_RESULTS.csv')
k4 = rd('rl_goal_a_v4_k4_hybrid_v1/DEVELOPMENT_RESULTS.csv')
t2 = rd('rl_goal_a_v4_t2_staged_v1/DEVELOPMENT_RESULTS.csv')
src = {'C5-50k (K0)': [r for r in closure if r['candidate'] == 'K0'], 'K1-50k': [r for r in closure if r['candidate'] == 'K1'],
       'K4-A (N0 = 100)': [r for r in k4 if r['policy'] == 'K4-A'], 'K4-B (N0 = 500)': [r for r in k4 if r['policy'] == 'K4-B'],
       'K4-C (N0 = 2,000)': [r for r in k4 if r['policy'] == 'K4-C'], 'C5-200k (K2)': [r for r in closure if r['candidate'] == 'K2'],
       'K1-200k (K3)': [r for r in closure if r['candidate'] == 'K3'], '**T2 Staged**': t2}
md = open(os.path.join(ROOT, 'report/output/APPENDIX_DRAFT.md'), encoding='utf8').read() + open(os.path.join(ROOT, 'report/output/CHAPTER_5_DRAFT.md'), encoding='utf8').read()


def table(cap):
    i = md.index(cap)
    block = md[i:].split('\n\n', 2)[1]
    return {c[0]: c[1:] for c in ([x.strip() for x in l.strip('|').split('|')] for l in block.splitlines()[2:])}


nums = lambda s: [float(x) for x in re.findall(r'-?\d+(?:\.\d+)?', s.replace('−', '-').replace(',', '').replace('*', ''))]
issues, checked = [], 0
T41 = table('Table 41:')
for name, rows in src.items():
    assert len(rows) == 21, (name, len(rows))
    f = lambda k: [float(r[k]) for r in rows]
    comp = [statistics.fmean(f('q_minus_dijkstra')), statistics.median(f('q_minus_dijkstra')), statistics.fmean(f('dp_minus_q')),
            statistics.median(f('dp_minus_q')), statistics.median(f('q_seed_std')), statistics.median(f('fallback_rate'))]
    printed = sum((nums(c) for c in T41[name]), [])
    for p, c in zip(printed, comp):
        checked += 1
        dec = len(str(p).split('.')[1]) if '.' in str(p) else 0
        if abs(p - c) > 0.6 * 10 ** -max(dec, 3):
            issues.append(f'T41 {name}: printed {p}, computed {c:.5f}')
T42 = table('Table 42:')
for r in t2:
    pr = sum((nums(c) for c in T42[r['task']][1:]), [])
    for p, c in zip(pr, [float(r[k]) for k in ('q_minus_dijkstra', 'dp_minus_q', 'q_seed_std', 'fallback_rate')]):
        checked += 1
        if abs(p - c) > 0.0006:
            issues.append(f"T42 {r['task']}: printed {p}, computed {c:.5f}")
print('cells checked', checked, 'issues', len(issues))
for x in issues:
    print('  ', x)
