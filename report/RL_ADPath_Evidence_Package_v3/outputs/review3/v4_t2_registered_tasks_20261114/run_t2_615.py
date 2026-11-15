"""T2 Staged on the 615 registered identities (see PLAN.md, hashed before the runs).
  python run_t2_615.py run SHARD NSHARDS     # resumable, one JSONL per shard
  python run_t2_615.py finalize              # gate + analysis -> SUMMARY.json, T2_ROWS.csv, T2_TASKS.csv
Read-only on code, data and locked rows; writes only into this folder."""
import csv
import glob
import hashlib
import itertools
import json
import math
import os
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'src'))
DATASET = ROOT / 'datasets/ad_final_adsynth_v2.jsonl'
DATASET_SHA = '5859eabef9403d5a201e91fcb2fadd5a06e70e4170daf357fc470aac076898b7'
PLAN = ROOT / 'outputs/review3/rl_goal_a_v4_completion_v1/codex_patch/TASK_PLAN_V4.json'
PLAN_SHA = 'c6024a4b4a852dab1c13f9786db28aa88a327a3099600f04d7e820b113bf9211'
ROWS = ROOT / 'outputs/review3/rl_goal_a_v4_completion_v1/full_runs_v4/rows'
MANIFESTS = (20261104, 20261105, 20261106)
QSEEDS = (101, 102, 103, 104, 105)
EPISODES = 200000
TOL = 1e-9
RUNS = HERE / 'runs'


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def check_plan():
    if sha(HERE / 'PLAN.md') != (HERE / 'PLAN.sha256').read_text().split()[0]:
        raise SystemExit('PLAN.md changed after hashing')
    if sha(DATASET) != DATASET_SHA or sha(PLAN) != PLAN_SHA:
        raise SystemExit('input digest mismatch')


def grid():
    tasks = json.loads(PLAN.read_text(encoding='utf8'))['tasks']
    return tasks, [(i, m, q) for i in range(len(tasks)) for m in MANIFESTS for q in QSEEDS]


def rid(i, m, q):
    return f'task_{i}_m{m}_q{q}'


def done():
    have = {}
    for f in RUNS.glob('shard*.jsonl'):
        for line in f.read_text(encoding='utf8').splitlines():
            if line.strip():
                r = json.loads(line)
                if r.get('status') == 'complete':
                    have[r['run_id']] = r
    return have


def plain(m):
    return {k: v for k, v in m.items() if k not in ('choose', 'stats')}


def run(shard, nshards):
    import psutil
    from rladpath.api import grounded_v4_q_policy as qp
    from rladpath.env.goal_a_v3 import baselines, exact, training
    from rladpath.env.goal_a_v4.facts import facts_from_adsynth
    from rladpath.env.goal_a_v4.mdp import build_research_task, make_env
    from rladpath.training.grounded_telemetry_v2 import q_sha256
    check_plan()
    tasks, cells = grid()
    RUNS.mkdir(exist_ok=True)
    out = RUNS / f'shard{shard}.jsonl'
    have = done()
    todo = [c for k, c in enumerate(cells) if k % nshards == shard and rid(*c) not in have]
    contract = qp.T2_PRODUCTION_CONTRACT
    hp = qp.resolve_hyperparameters(contract, qp.C5_FROZEN_HYPERPARAMETERS)
    fmode = qp.CONTRACTS[contract]['trainingFilter']
    facts, _ = facts_from_adsynth(DATASET)
    proc = psutil.Process()
    cache = {}
    print(f'shard {shard}/{nshards}: {len(todo)} runs, pid {os.getpid()}', flush=True)
    for i, m, q in todo:
        t = tasks[i]
        locked = json.loads((ROWS / f'{rid(i, m, q)}.json').read_text(encoding='utf8'))
        t0 = time.perf_counter()
        if (i, m) not in cache:
            task = build_research_task(facts, t['entry'], t['target'], dataset_sha256=DATASET_SHA, profile=t['profile'], manifest_seed=m)
            env = make_env(facts, t['entry'], t['target'], task)
            dp = exact.solve(env)
            path = baselines.shortest_path(env)
            horizon = task['horizon']

            def dij(state, path=path, horizon=horizon):
                if state.failed_actions:
                    return None
                k = horizon - state.ad_state.remaining_steps
                return path[k] if k < len(path) else None
            base = {'dp': plain(dp), 'dijkstra': plain(exact.evaluate(env, dij)), 'greedy': plain(exact.evaluate(env, baselines.Greedy(env)))}
            cache = {(i, m): (env, dp, base)}
        env, dp, base = cache[(i, m)]
        table, tel = qp.train(env, q, hp, EPISODES, filter_mode=fmode, checkpoints=(50000,))
        train_s = time.perf_counter() - t0
        sha50 = q_sha256(tel['checkpoints'][50000])
        view = training.TrainView(env)
        stats = {'decisions': 0, 'unseen': 0}

        def q_policy(state):
            legal = view.legal_actions(state)
            if not legal:
                return None
            row = table.get(env.decision_key(state))
            stats['decisions'] += 1
            if not row:
                stats['unseen'] += 1
                row = {}
            return min(legal, key=lambda a: (-row.get(a, 0.0), a))
        t2 = plain(exact.evaluate(env, q_policy))
        counted = dict(stats)
        first = q_policy(env.initial_state())
        stats.update(counted)                      # the initial-action probe is not an evaluated decision
        lm = locked['metrics']
        rec = {'run_id': rid(i, m, q), 'task_index': i, 'profile': t['profile'], 'manifest_seed': m, 'q_seed': q, 'status': 'complete',
               't2': t2, 'c5': lm['q'], 'dp': base['dp']['return'], 'dijkstra': base['dijkstra']['return'], 'greedy': base['greedy']['return'],
               'dp_p_goal': base['dp']['p_goal'], 'dijkstra_p_goal': base['dijkstra']['p_goal'], 'dijkstra_p_detected': base['dijkstra']['p_detected'],
               'gate_sha50_equals_c5': sha50 == locked['q_sha256'], 'q_sha256_50k': sha50, 'q_sha256_t2': q_sha256(table),
               'gate_baselines_equal': all(abs(base[k]['return'] - lm[k]['return']) <= TOL for k in ('dp', 'dijkstra', 'greedy')),
               't2_above_dp': t2['return'] > dp['value'] + TOL,
               'fallback_decisions': stats['decisions'], 'fallback_unseen': stats['unseen'],
               'fallback_rate': stats['unseen'] / stats['decisions'] if stats['decisions'] else 0.0,
               'initial_stop': env.is_stop_action(first) if first is not None else False,
               'seconds': round(time.perf_counter() - t0, 1), 'train_seconds': round(train_s, 1), 'peak_rss': proc.memory_info().peak_wset,
               'utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
        with out.open('a', encoding='utf8') as f:
            f.write(json.dumps(rec) + '\n')
        print(rec['run_id'], f"t2={t2['return']:.4f} c5={lm['q']['return']:.4f} dp={rec['dp']:.4f}", 'gate50', rec['gate_sha50_equals_c5'],
              rec['gate_baselines_equal'], f"{rec['seconds']}s", flush=True)


def perm_p(d):
    obs = abs(statistics.fmean(d))
    return sum(abs(statistics.fmean([s * x for s, x in zip(sg, d)])) >= obs - 1e-12 for sg in itertools.product((1, -1), repeat=len(d))) / 2 ** len(d)


def wilcoxon(d):
    a = sorted([x for x in d if abs(x) > TOL], key=abs)
    if not a:
        return 1.0
    ranks, i = [0.0] * len(a), 0
    while i < len(a):
        j = i
        while j + 1 < len(a) and abs(abs(a[j + 1]) - abs(a[i])) <= 1e-12:
            j += 1
        for k in range(i, j + 1):
            ranks[k] = (i + j) / 2 + 1
        i = j + 1
    w = sum(r for r, x in zip(ranks, a) if x > 0)
    c = sum(ranks) / 2
    dist = [sum(r for r, s in zip(ranks, sg) if s) for sg in itertools.product((0, 1), repeat=len(a))]
    return sum(abs(x - c) >= abs(w - c) - 1e-12 for x in dist) / len(dist)


def finalize():
    tasks, cells = grid()
    have = done()
    rows = [have[rid(*c)] for c in cells if rid(*c) in have]
    gate = {'complete': len(rows), 'expected': 615, 'sha50_equal': sum(r['gate_sha50_equals_c5'] for r in rows),
            'baselines_equal': sum(r['gate_baselines_equal'] for r in rows), 't2_above_dp': sum(r['t2_above_dp'] for r in rows)}
    gate['passed'] = gate['complete'] == 615 and gate['sha50_equal'] == 615 and gate['baselines_equal'] == 615 and gate['t2_above_dp'] == 0
    summary = {'plan_sha256': sha(HERE / 'PLAN.md'), 'gate': gate}
    with open(HERE / 'T2_ROWS.csv', 'w', newline='', encoding='utf8') as fh:
        cols = ['run_id', 'task_index', 'profile', 'manifest_seed', 'q_seed', 'fallback_rate', 'initial_stop', 'seconds']
        w = csv.writer(fh)
        w.writerow(cols + ['t2_return', 't2_p_goal', 't2_p_detected', 't2_p_stop', 'c5_return', 'dp', 'dijkstra', 'greedy'])
        for r in rows:
            w.writerow([r[c] for c in cols] + [r['t2']['return'], r['t2']['p_goal'], r['t2']['p_detected'], r['t2']['p_stop'],
                                                r['c5']['return'], r['dp'], r['dijkstra'], r['greedy']])
    if not gate['passed']:
        summary['note'] = 'gate not passed: no T2 result is reported'
    else:
        by = defaultdict(list)
        for r in rows:
            by[(r['task_index'], r['profile'])].append(r)
        tl = []
        for (i, p), rs in sorted(by.items()):
            f = lambda g: statistics.fmean(g(r) for r in rs)
            tl.append({'task_index': i, 'profile': p, 't2': f(lambda r: r['t2']['return']), 'c5': f(lambda r: r['c5']['return']),
                       'dij': f(lambda r: r['dijkstra']), 'tg': f(lambda r: r['greedy']), 'dp': f(lambda r: r['dp']),
                       'best': f(lambda r: max(r['dijkstra'], r['greedy'])),
                       't2_minus_best': f(lambda r: r['t2']['return'] - max(r['dijkstra'], r['greedy'])),
                       't2_p_goal': f(lambda r: r['t2']['p_goal']), 't2_p_detected': f(lambda r: r['t2']['p_detected']),
                       'fallback_median': statistics.median(r['fallback_rate'] for r in rs), 'fallback_max': max(r['fallback_rate'] for r in rs),
                       'seed_std': statistics.pstdev([statistics.fmean(x['t2']['return'] for x in rs if x['manifest_seed'] == m) for m in MANIFESTS])})
        with open(HERE / 'T2_TASKS.csv', 'w', newline='', encoding='utf8') as fh:
            w = csv.DictWriter(fh, fieldnames=list(tl[0]))
            w.writeheader()
            w.writerows(tl)
        prof = {}
        for p in ['ACL_PROFILE', 'KERBEROS_PROFILE', 'GPO_PROFILE', 'MIXED_PROFILE', 'FULL_PROFILE', 'ALL']:
            sel = [x for x in tl if p == 'ALL' or x['profile'] == p]
            rs = [r for r in rows if p == 'ALL' or r['profile'] == p]
            g = lambda k: statistics.fmean(x[k] for x in sel)
            wdl = lambda d: [sum(v > TOL for v in d), sum(abs(v) <= TOL for v in d), sum(v < -TOL for v in d)]
            prof[p] = {'tasks': len(sel), 'T2': g('t2'), 'C5': g('c5'), 'Dijkstra': g('dij'), 'TopoGreedy': g('tg'), 'DP': g('dp'),
                       'T2_minus_Dijkstra': g('t2') - g('dij'), 'T2_minus_best': g('t2_minus_best'), 'T2_minus_C5': g('t2') - g('c5'),
                       'DP_minus_T2': g('dp') - g('t2'),
                       'T2_p_goal': statistics.fmean(r['t2']['p_goal'] for r in rs), 'T2_p_detected': statistics.fmean(r['t2']['p_detected'] for r in rs),
                       'wdl_vs_Dijkstra': wdl([x['t2'] - x['dij'] for x in sel]), 'wdl_vs_best': wdl([x['t2_minus_best'] for x in sel]),
                       'wdl_vs_C5': wdl([x['t2'] - x['c5'] for x in sel]), 'tasks_T2_equals_DP': sum(abs(x['t2'] - x['dp']) <= TOL for x in sel),
                       'fallback_rate_median': statistics.median(r['fallback_rate'] for r in rs), 'fallback_rate_max': max(r['fallback_rate'] for r in rs),
                       'initial_stop_runs': sum(r['initial_stop'] for r in rs)}
        tests = {}
        for fam, key in (('T2_minus_Dijkstra', lambda x: x['t2'] - x['dij']), ('T2_minus_best', lambda x: x['t2_minus_best']),
                         ('T2_minus_C5', lambda x: x['t2'] - x['c5'])):
            res = {}
            for p in ('ACL_PROFILE', 'KERBEROS_PROFILE', 'GPO_PROFILE', 'MIXED_PROFILE'):
                d = [key(x) for x in tl if x['profile'] == p]
                m, sd = statistics.fmean(d), statistics.stdev(d)
                h = 2.2621571627409915 * sd / math.sqrt(len(d))
                res[p] = {'mean': m, 'median': statistics.median(d), 't95': [m - h, m + h], 'perm_p': perm_p(d), 'wilcoxon_p': wilcoxon(d),
                          'nonzero': sum(abs(v) > TOL for v in d)}
            run_ = 0.0
            for k, (pv, p) in enumerate(sorted((v['perm_p'], p) for p, v in res.items())):
                run_ = max(run_, min(1.0, (4 - k) * pv))
                res[p]['holm_p'] = run_
            tests[fam] = res
        summary.update(per_profile=prof, tests=tests, seconds_total=sum(r['seconds'] for r in rows))
    (HERE / 'SUMMARY.json').write_text(json.dumps(summary, indent=1), encoding='utf8')
    print(json.dumps(summary['gate']))


if __name__ == '__main__':
    if sys.argv[1] == 'run':
        run(int(sys.argv[2]), int(sys.argv[3]))
    else:
        finalize()
