"""Seed variability of T2 and C5 on the 615 identities: population SD of the exact return over the 5 Q seeds, for each of
the 123 task x manifest cells (from T2_ROWS.csv, which carries the locked C5 return of each identity). Writes SEED_VARIANCE.json."""
import csv, json, os, statistics as s
from collections import defaultdict
H = os.path.dirname(os.path.abspath(__file__))
g = defaultdict(lambda: {'t2': [], 'c5': []})
for r in csv.DictReader(open(os.path.join(H, 'T2_ROWS.csv'), encoding='utf8')):
    k = (int(r['task_index']), r['profile'], r['manifest_seed'])
    g[k]['t2'].append(float(r['t2_return'])); g[k]['c5'].append(float(r['c5_return']))
out = {}
for p in ('ACL_PROFILE', 'KERBEROS_PROFILE', 'GPO_PROFILE', 'MIXED_PROFILE', 'FULL_PROFILE', 'ALL'):
    sel = [v for k, v in g.items() if p == 'ALL' or k[1] == p]
    t = [s.pstdev(v['t2']) for v in sel]; c = [s.pstdev(v['c5']) for v in sel]
    out[p] = {'cells': len(sel), 't2_mean_sd': s.fmean(t), 'c5_mean_sd': s.fmean(c), 't2_median_sd': s.median(t), 'c5_median_sd': s.median(c),
              't2_max_sd': max(t), 'c5_max_sd': max(c), 't2_zero_sd_cells': sum(x <= 1e-9 for x in t), 'c5_zero_sd_cells': sum(x <= 1e-9 for x in c)}
d = [(s.pstdev(v['t2']), s.pstdev(v['c5'])) for v in g.values()]
out['cell_comparison'] = {'t2_lower': sum(a < b - 1e-12 for a, b in d), 'equal': sum(abs(a - b) <= 1e-12 for a, b in d), 't2_higher': sum(a > b + 1e-12 for a, b in d)}
json.dump(out, open(os.path.join(H, 'SEED_VARIANCE.json'), 'w', encoding='utf8'), indent=1)
print(json.dumps(out['ALL']), out['cell_comparison'])
