"""K4 Hybrid development experiment (outputs/review3/rl_goal_a_v4_k4_hybrid_v1/PREREGISTERED_PLAN.json, locked before any run).

  python scripts/r3_probes/v4_k4_hybrid_dev.py run SHARD NSHARDS          # development: own logs/runs/dev_shard<k>.jsonl
  python scripts/r3_probes/v4_k4_hybrid_dev.py finalize                   # duplicates/missing, task level, gates G1-G14, selection
  python scripts/r3_probes/v4_k4_hybrid_dev.py oos SHARD NSHARDS          # only if exactly one K4 is frozen
  python scripts/r3_probes/v4_k4_hybrid_dev.py oos_finalize

Every run checks the plan SHA and the reward / trainer / model integrity digests first and stops on a mismatch. One process
per shard (PID lock), each writes only its own JSONL. A crashed run is recorded; on resume it is retried once. C5 and K1 run
through the locked trainer, K4 through rladpath.training.q_trainer_hybrid (both via grounded_v4_q_policy.train). Exact
evaluation under the C5 inference contract. Nothing is written outside the K4 evidence folder."""
import csv
import hashlib
import json
import os
import statistics as st
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'scripts/r3_probes'))
OUT = ROOT / 'outputs/review3/rl_goal_a_v4_k4_hybrid_v1'
RUNS = OUT / 'logs/runs'
PLAN = OUT / 'PREREGISTERED_PLAN.json'
PLAN_SHA = '8a24155a8155e930c9f333f44ba91e6d2626622ef57cfe0ed2c4d76bb7d2863d'
TASK_LOCK = OUT / 'DEVELOPMENT_TASK_LOCK.csv'
TASK_LOCK_SHA = '3daec01b53118b1179286b83348f33b83628330b7b0ce1987f3c89b53631c79c'
CLOSURE = ROOT / 'outputs/review3/rl_goal_a_v4_final_technical_closure_v1'
DATASET = ROOT / 'datasets/ad_final_adsynth_v2.jsonl'
DATASET_SHA = '5859eabef9403d5a201e91fcb2fadd5a06e70e4170daf357fc470aac076898b7'
POLICIES = {'C5': 'goal-a-v4-demo-q-policy-c5-v1', 'K1': 'goal-a-v4-demo-q-policy-k1-v1',
            'K4-A': 'goal-a-v4-demo-q-policy-exp-k4-a', 'K4-B': 'goal-a-v4-demo-q-policy-exp-k4-b',
            'K4-C': 'goal-a-v4-demo-q-policy-exp-k4-c'}
CANDIDATES = ('K4-A', 'K4-B', 'K4-C')
N0 = {'K4-A': 100, 'K4-B': 500, 'K4-C': 2000}
SEEDS = (1, 2, 3, 4, 5)
OOS_SEEDS = (1, 2, 3)
EPISODES = 50000
EQ = 1e-9
RSS_GATE = 1024 ** 3
RSS_HARD_STOP = 3 * 1024 ** 3


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def check_plan_and_integrity():
    if sha(PLAN) != PLAN_SHA:
        raise SystemExit('PREREGISTERED_PLAN.json changed after locking')
    if sha(TASK_LOCK) != TASK_LOCK_SHA:
        raise SystemExit('DEVELOPMENT_TASK_LOCK.csv changed after locking')
    before = json.loads((OUT / 'INTEGRITY_BEFORE.json').read_text(encoding='utf8'))
    for rel, digest in before['reward_c5_files'].items():
        if sha(ROOT / rel) != digest:
            raise SystemExit(f'integrity: reward/trainer file changed: {rel}')
    from rladpath.env.goal_a_v4.analysis import model_source_digest
    if model_source_digest() != before['model_source_digest']:
        raise SystemExit('integrity: model source digest changed')


def tasks(kind):
    rows = list(csv.DictReader(TASK_LOCK.open(encoding='utf8')))
    return [{'id': r['id'], 'entry': r['entry'], 'target': r['target'], 'stratum': r['stratum']}
            for r in rows if r['set'] == ('development' if kind == 'dev' else 'oos_descriptive')]


def items(task_list, policies, seeds):
    return [(t, p, s) for t in task_list for p in policies for s in seeds]


def records(prefix):
    out = {}
    for f in sorted(RUNS.glob(f'{prefix}_shard*.jsonl')):
        for line in f.read_text(encoding='utf8').splitlines():
            if line.strip():
                r = json.loads(line)
                out.setdefault((r['task'], r['policy'], r['seed']), []).append(r)
    return out


def _done(recs):
    return any(r['status'] == 'complete' for r in recs) or sum(r['status'] == 'crash' for r in recs) >= 2


def _plain(m):
    return {k: m[k] for k in ('return', 'p_goal', 'p_detected', 'expected_real_actions')}


def _lock(shard, prefix):
    import psutil
    lock = RUNS / f'{prefix}_shard{shard}.lock'
    if lock.exists():
        try:
            old = json.loads(lock.read_text(encoding='utf8'))
            p = psutil.Process(old['pid'])
            if abs(p.create_time() - old['created']) < 0.5 and p.is_running():
                raise SystemExit(f'shard {shard} already running as PID {old["pid"]}')
        except (psutil.Error, ValueError, KeyError):
            pass
    me = psutil.Process()
    lock.write_text(json.dumps({'pid': me.pid, 'created': me.create_time()}), encoding='utf8')
    return lock


def run(prefix, task_list, policies, seeds, shard, nshards):
    import psutil
    from rladpath.api import grounded_v4_q_policy as qp
    from rladpath.env.goal_a_v3 import exact
    from rladpath.env.goal_a_v3.model import STOP_ACTION_ID
    from rladpath.env.goal_a_v4.facts import facts_from_adsynth
    from rladpath.training.grounded_telemetry_v2 import q_sha256
    import v4_qpolicy_v2_experiment as xp
    check_plan_and_integrity()
    RUNS.mkdir(parents=True, exist_ok=True)
    lock = _lock(shard, prefix)
    out = RUNS / f'{prefix}_shard{shard}.jsonl'
    have = records(prefix)
    todo = [it for i, it in enumerate(items(task_list, policies, seeds)) if i % nshards == shard]
    todo = [it for it in todo if not _done(have.get((it[0]['id'], it[1], it[2]), []))]
    print(f'{prefix} shard {shard}/{nshards}: {len(todo)} runs to do, pid {os.getpid()}', flush=True)
    facts, _ = facts_from_adsynth(DATASET)
    frozen_hp = qp.C5_FROZEN_HYPERPARAMETERS
    envs = {}
    proc = psutil.Process()
    try:
        for t, pol, seed in todo:
            check_plan_and_integrity()
            rec = {'prefix': prefix, 'task': t['id'], 'stratum': t['stratum'], 'policy': pol, 'contract': POLICIES[pol], 'seed': seed,
                   'episodes': EPISODES, 'plan_sha256': PLAN_SHA, 'pid': os.getpid()}
            try:
                if t['id'] not in envs:
                    task, env = xp._env(facts, t['entry'], t['target'], DATASET_SHA)
                    t0 = time.perf_counter()
                    dp, base = xp.baselines(env, task)
                    envs[t['id']] = (env, dp, base, time.perf_counter() - t0)
                env, dp, base, base_s = envs[t['id']]
                hp = qp.resolve_hyperparameters(POLICIES[pol], frozen_hp)
                t0 = time.perf_counter()
                table, tel = qp.train(env, seed, hp, EPISODES, filter_mode=qp.CONTRACTS[POLICIES[pol]]['trainingFilter'])
                train_s = time.perf_counter() - t0
                choose = qp.make_policy(env, table, qp.C5_CONTRACT)          # the C5 inference for every policy
                t1 = time.perf_counter()
                m = _plain(exact.evaluate(env, choose))
                eval_s = time.perf_counter() - t1
                first = qp.make_policy(env, table, qp.C5_CONTRACT)
                s0 = env.initial_state()
                initial_action = first(s0)
                row0 = table.get(env.decision_key(s0)) or {}
                ends = tel['episodeEnds']
                rss = proc.memory_info().peak_wset
                rec.update({'status': 'complete', 'hp': hp, 'q_sha256': q_sha256(table), 'q': m,
                            **{k: base[k] for k in ('dijkstra', 'greedy')}, 'dp': base['dp'], 'dp_value': dp['value'],
                            'q_above_dp': m['return'] > dp['value'] + EQ, 'train_seconds': round(train_s, 2),
                            'eval_seconds': round(eval_s, 3), 'baseline_seconds': round(base_s, 2), 'peak_rss_bytes': rss,
                            'episode_ends': ends, 'stop_share': ends['stop'] / EPISODES,
                            'initial_stop': initial_action == STOP_ACTION_ID,
                            'initial_q': sorted(([('STOP' if a == STOP_ACTION_ID else 'real'), v] for a, v in row0.items()),
                                                key=lambda x: -x[1]),
                            'visited_states': len(tel['stateVisits']),
                            'tried_pairs': sum(1 for n in tel['actionTrials'].values() if n > 0),
                            'decisions': choose.stats['decisions'], 'unseen_fallbacks': choose.stats['fallback_unseen_state'],
                            'alpha_telemetry': tel.get('alphaTelemetry')})
            except Exception as error:  # noqa: BLE001 - recorded as a crashed run (G14), retried once on resume
                rec.update({'status': 'crash', 'error_type': type(error).__name__, 'error': str(error)[:300],
                            'traceback': traceback.format_exc()[-1500:]})
            rec['utc'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
            with out.open('a', encoding='utf8') as f:
                f.write(json.dumps(rec) + '\n')
                f.flush()
                os.fsync(f.fileno())
            print(t['id'], pol, seed, rec['status'], round(rec.get('q', {}).get('return', float('nan')), 3),
                  'dp', round(rec.get('dp_value', float('nan')), 3), f"{rec.get('train_seconds', 0):.0f}s", flush=True)
            if rec.get('peak_rss_bytes', 0) > RSS_HARD_STOP:
                raise SystemExit('peak RSS above the hard stop; shard stopped')
    finally:
        lock.unlink(missing_ok=True)


# ------------------------------------------------------------------ analysis
def task_level(rows):
    by = {}
    for r in rows:
        by.setdefault((r['task'], r['policy']), []).append(r)
    out = []
    for (task, pol), rs in sorted(by.items()):
        q = [r['q']['return'] for r in rs]
        r0 = rs[0]
        out.append({'task': task, 'stratum': r0['stratum'], 'policy': pol, 'contract': r0['contract'], 'seeds': len(rs),
                    'q_mean': st.mean(q), 'q_seed_std': st.pstdev(q), 'dijkstra': r0['dijkstra']['return'],
                    'myopic': r0['greedy']['return'], 'dp': r0['dp']['return'],
                    'q_minus_dijkstra': st.mean(q) - r0['dijkstra']['return'], 'q_minus_myopic': st.mean(q) - r0['greedy']['return'],
                    'dp_minus_q': r0['dp']['return'] - st.mean(q), 'p_goal': st.mean(r['q']['p_goal'] for r in rs),
                    'p_detected': st.mean(r['q']['p_detected'] for r in rs),
                    'expected_actions': st.mean(r['q']['expected_real_actions'] for r in rs),
                    'stop_share': st.mean(r['stop_share'] for r in rs),
                    'initial_stop_runs': sum(r['initial_stop'] for r in rs),
                    'fallback_rate': st.mean(r['unseen_fallbacks'] / r['decisions'] if r['decisions'] else 0.0 for r in rs),
                    'train_seconds_median': st.median(r['train_seconds'] for r in rs),
                    'train_seconds_max': max(r['train_seconds'] for r in rs), 'peak_rss_max': max(r['peak_rss_bytes'] for r in rs),
                    'q_above_dp_runs': sum(r['q_above_dp'] for r in rs),
                    'initial_stop_with_positive_dp_runs': sum(r['initial_stop'] and r['dp_value'] > 0 for r in rs)})
    return out


def summary(tl, rows, pol):
    xs = [t for t in tl if t['policy'] == pol]
    rs = [r for r in rows if r['policy'] == pol]
    return {'tasks': len(xs), 'runs': len(rs), 'mean_q_minus_dij': st.mean(t['q_minus_dijkstra'] for t in xs),
            'median_q_minus_dij': st.median(t['q_minus_dijkstra'] for t in xs),
            'tasks_q_ge_dij': sum(t['q_minus_dijkstra'] >= -EQ for t in xs),
            'win_draw_loss_vs_dij': [sum(t['q_minus_dijkstra'] > EQ for t in xs), sum(abs(t['q_minus_dijkstra']) <= EQ for t in xs),
                                     sum(t['q_minus_dijkstra'] < -EQ for t in xs)],
            'mean_q_minus_myopic': st.mean(t['q_minus_myopic'] for t in xs), 'median_q_minus_myopic': st.median(t['q_minus_myopic'] for t in xs),
            'win_draw_loss_vs_myopic': [sum(t['q_minus_myopic'] > EQ for t in xs), sum(abs(t['q_minus_myopic']) <= EQ for t in xs),
                                        sum(t['q_minus_myopic'] < -EQ for t in xs)],
            'mean_dp_minus_q': st.mean(t['dp_minus_q'] for t in xs), 'median_dp_minus_q': st.median(t['dp_minus_q'] for t in xs),
            'median_seed_std': st.median(t['q_seed_std'] for t in xs), 'median_p_goal': st.median(t['p_goal'] for t in xs),
            'median_p_detected': st.median(t['p_detected'] for t in xs), 'median_expected_actions': st.median(t['expected_actions'] for t in xs),
            'median_fallback_rate': st.median(t['fallback_rate'] for t in xs), 'median_stop_share': st.median(t['stop_share'] for t in xs),
            'initial_stop_runs': sum(r['initial_stop'] for r in rs), 'initial_stop_rate': sum(r['initial_stop'] for r in rs) / len(rs),
            'initial_stop_with_positive_dp_runs': sum(r['initial_stop'] and r['dp_value'] > 0 for r in rs),
            'median_train_seconds': st.median(r['train_seconds'] for r in rs), 'max_train_seconds': max(r['train_seconds'] for r in rs),
            'max_peak_rss': max(r['peak_rss_bytes'] for r in rs), 'q_above_dp_runs': sum(r['q_above_dp'] for r in rs)}


def _baselines_ok(tl, policies):
    ref = {r['task']: r for r in csv.DictReader((CLOSURE / 'DEVELOPMENT_RESULTS.csv').open(encoding='utf8')) if r['candidate'] == 'K0'}
    bad = []
    for t in tl:
        if t['policy'] not in policies:
            continue
        r = ref[t['task']]
        for k in ('dijkstra', 'myopic', 'dp'):
            if abs(t[k] - float(r[k])) > 1e-12:
                bad.append((t['task'], t['policy'], k, t[k], float(r[k])))
    return bad


def gate(s, k1, baseline_bad, integrity_bad):
    return {'G1': s['mean_q_minus_dij'] >= k1['mean_q_minus_dij'], 'G2': s['median_q_minus_dij'] >= k1['median_q_minus_dij'],
            'G3': s['tasks_q_ge_dij'] >= k1['tasks_q_ge_dij'], 'G4': s['mean_dp_minus_q'] <= k1['mean_dp_minus_q'],
            'G5': s['median_dp_minus_q'] <= k1['median_dp_minus_q'], 'G6': s['median_seed_std'] <= 1.10 * k1['median_seed_std'],
            'G7': s['median_p_detected'] <= k1['median_p_detected'] + 0.02,
            'G8': s['median_fallback_rate'] <= k1['median_fallback_rate'] + 0.05,
            'G9': s['initial_stop_rate'] <= k1['initial_stop_rate'], 'G10': s['q_above_dp_runs'] == 0,
            'G11': s['max_train_seconds'] <= 600 and s['max_peak_rss'] <= RSS_GATE,
            'G12': s['initial_stop_with_positive_dp_runs'] == 0, 'G13': not baseline_bad, 'G14': not integrity_bad}


def finalize():
    check_plan_and_integrity()
    have = records('dev')
    expected = {(t['id'], p, s) for t, p, s in items(tasks('dev'), list(POLICIES), SEEDS)}
    complete = {k: [r for r in v if r['status'] == 'complete'] for k, v in have.items()}
    dup = sorted(k for k, v in complete.items() if len(v) > 1)
    crashed = sorted(k for k, v in have.items() if not complete.get(k) and v)
    missing = sorted(k for k in expected if not complete.get(k))
    extra = sorted(set(have) - expected)
    rows = [complete[k][0] for k in sorted(expected) if complete.get(k)]
    tl = task_level(rows)
    with (OUT / 'DEVELOPMENT_RESULTS.csv').open('w', newline='', encoding='utf8') as f:
        w = csv.DictWriter(f, fieldnames=list(tl[0]), lineterminator='\n')
        w.writeheader()
        w.writerows(tl)
    with (OUT / 'logs/development_runs.csv').open('w', newline='', encoding='utf8') as f:
        cols = ['task', 'policy', 'seed', 'q_sha256', 'q_return', 'q_p_goal', 'q_p_detected', 'q_actions', 'dijkstra', 'myopic', 'dp',
                'q_above_dp', 'initial_stop', 'stop_share', 'train_seconds', 'peak_rss_bytes', 'decisions', 'unseen_fallbacks',
                'alpha_min', 'alpha_median', 'alpha_max', 'near_c5_pairs', 'near_k1_pairs']
        w = csv.writer(f, lineterminator='\n')
        w.writerow(cols)
        for r in rows:
            a = r.get('alpha_telemetry') or {}
            w.writerow([r['task'], r['policy'], r['seed'], r['q_sha256'], r['q']['return'], r['q']['p_goal'], r['q']['p_detected'],
                        r['q']['expected_real_actions'], r['dijkstra']['return'], r['greedy']['return'], r['dp']['return'],
                        r['q_above_dp'], r['initial_stop'], r['stop_share'], r['train_seconds'], r['peak_rss_bytes'], r['decisions'],
                        r['unseen_fallbacks'], a.get('min'), a.get('median'), a.get('max'), a.get('nearC5Pairs'), a.get('nearK1Pairs')])
    # controls vs the closure's K0 (= C5) and K1 runs of the same task and seed
    prior = {}
    for f in sorted((CLOSURE / 'logs/runs').glob('dev_shard*.jsonl')):
        for line in f.read_text(encoding='utf8').splitlines():
            if line.strip():
                r = json.loads(line)
                if r.get('candidate') in ('K0', 'K1'):
                    prior[('C5' if r['candidate'] == 'K0' else 'K1', r['task'], r['seed'])] = r['q_sha256']
    repro = {p: [sum(prior.get((p, r['task'], r['seed'])) == r['q_sha256'] for r in rows if r['policy'] == p),
                 sum(1 for r in rows if r['policy'] == p)] for p in ('C5', 'K1')}
    sums = {p: summary(tl, rows, p) for p in POLICIES}
    baseline_bad = _baselines_ok(tl, list(POLICIES))
    integrity_bad = {'missing': missing, 'duplicates': dup, 'crashed': crashed, 'unexpected': extra}
    gates = {}
    for c in CANDIDATES:
        bad_c = {k: [x for x in v if x[1] in (c, 'C5', 'K1')] for k, v in integrity_bad.items()}
        gates[c] = gate(sums[c], sums['K1'], [b for b in baseline_bad if b[1] in (c, 'C5', 'K1')], any(bad_c.values()))
    eligible = [c for c in CANDIDATES if all(gates[c].values())]
    eligible.sort(key=lambda c: (round(sums[c]['mean_dp_minus_q'], 12), round(sums[c]['median_seed_std'], 12),
                                 round(sums[c]['median_train_seconds'], 12), N0[c]))
    frozen = eligible[0] if eligible else None
    sel = {'plan_sha256': PLAN_SHA, 'runs_complete': len(rows), 'expected_runs': len(expected), 'missing': missing, 'duplicates': dup,
           'crashed': crashed, 'unexpected': extra, 'baseline_mismatches': baseline_bad,
           'controls_reproduce_closure_q_sha': repro, 'summaries': sums, 'gates': gates,
           'failed_gates': {c: [g for g, ok in gates[c].items() if not ok] for c in CANDIDATES},
           'eligible': eligible, 'frozen': frozen, 'frozen_n0': N0.get(frozen),
           'decision': f'FROZEN_{frozen}' if frozen else 'NO_HYBRID_PROMOTION'}
    (OUT / 'DEVELOPMENT_SELECTION.json').write_text(json.dumps(sel, indent=1), encoding='utf8')
    print(json.dumps({k: v for k, v in sel.items() if k != 'summaries'}, indent=1))
    for p, s in sums.items():
        print(p, json.dumps({k: (round(v, 4) if isinstance(v, float) else v) for k, v in s.items()}))


def oos(shard, nshards):
    sel = json.loads((OUT / 'DEVELOPMENT_SELECTION.json').read_text(encoding='utf8'))
    if not sel['frozen']:
        raise SystemExit('no frozen K4: the OOS check is not run (PREREGISTERED_PLAN.json)')
    run('oos', tasks('oos'), ['C5', 'K1', sel['frozen']], OOS_SEEDS, shard, nshards)


def oos_finalize():
    sel = json.loads((OUT / 'DEVELOPMENT_SELECTION.json').read_text(encoding='utf8'))
    pols = ['C5', 'K1', sel['frozen']]
    have = records('oos')
    expected = {(t['id'], p, s) for t, p, s in items(tasks('oos'), pols, OOS_SEEDS)}
    complete = {k: [r for r in v if r['status'] == 'complete'] for k, v in have.items()}
    rows = [complete[k][0] for k in sorted(expected) if complete.get(k)]
    tl = task_level(rows)
    with (OUT / 'OOS_RESULTS.csv').open('w', newline='', encoding='utf8') as f:
        w = csv.DictWriter(f, fieldnames=list(tl[0]), lineterminator='\n')
        w.writeheader()
        w.writerows(tl)
    res = {'label': 'within-dataset out-of-sample check (same ADSynth graph; descriptive; NOT confirmatory; not used to choose)',
           'runs': len(rows), 'expected': len(expected), 'missing': sorted(k for k in expected if not complete.get(k)),
           'duplicates': sorted(k for k, v in complete.items() if len(v) > 1),
           'crashed': sorted(k for k, v in have.items() if not complete.get(k) and v),
           'summaries': {p: summary(tl, rows, p) for p in pols}}
    (OUT / 'logs/OOS_SUMMARY.json').write_text(json.dumps(res, indent=1), encoding='utf8')
    print(json.dumps(res, indent=1))


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'run':
        run('dev', tasks('dev'), list(POLICIES), SEEDS, int(sys.argv[2]), int(sys.argv[3]))
    elif cmd == 'finalize':
        finalize()
    elif cmd == 'oos':
        oos(int(sys.argv[2]), int(sys.argv[3]))
    elif cmd == 'oos_finalize':
        oos_finalize()
    else:
        raise SystemExit(__doc__)
