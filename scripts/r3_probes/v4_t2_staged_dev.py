"""T2 Staged C5 -> K1 development experiment (outputs/review3/rl_goal_a_v4_t2_staged_v1/PREREGISTERED_PLAN.json, locked
before any T2 run).

  python scripts/r3_probes/v4_t2_staged_dev.py spot SHARD 4          # the 4 locked control reproductions (one per shard)
  python scripts/r3_probes/v4_t2_staged_dev.py spot_check            # writes logs/SPOT_REPRODUCTION.json; T2 runs need it green
  python scripts/r3_probes/v4_t2_staged_dev.py run SHARD NSHARDS     # 105 T2 runs: own logs/runs/dev_shard<k>.jsonl
  python scripts/r3_probes/v4_t2_staged_dev.py finalize              # duplicates/missing, task level, gates G1-G19, decision
  python scripts/r3_probes/v4_t2_staged_dev.py retime                # the slowest T2 run again, alone (single-worker runtime)
  python scripts/r3_probes/v4_t2_staged_dev.py oos SHARD NSHARDS     # only if the development decision is DEV_PASSED
  python scripts/r3_probes/v4_t2_staged_dev.py oos_finalize

Before every run: plan SHA, task lock, control lock, locked sources, reward/trainer digests, model digest and dataset SHA are
checked; any mismatch stops the process. One process per shard (lock file with PID + create time); each process appends only
to its own JSONL (one fsync'd line per run); summary files are written atomically (tmp + os.replace). A run longer than the
production guard (1,800 s) is recorded as 'timeout' by a watchdog that then ends only its own process. Exact evaluation under
the C5 inference contract. Nothing is written outside the T2 evidence folder."""
import csv
import hashlib
import json
import os
import statistics as st
import sys
import threading
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'scripts/r3_probes'))
OUT = ROOT / 'outputs/review3/rl_goal_a_v4_t2_staged_v1'
RUNS = OUT / 'logs/runs'
PLAN = OUT / 'PREREGISTERED_PLAN.json'
PLAN_SHA_FILE = OUT / 'PREREGISTERED_PLAN.sha256'
TASK_LOCK = OUT / 'DEVELOPMENT_TASK_LOCK.csv'
CONTROL_LOCK = OUT / 'CONTROL_EVIDENCE_LOCK.json'
CLOSURE = ROOT / 'outputs/review3/rl_goal_a_v4_final_technical_closure_v1'
DATASET = ROOT / 'datasets/ad_final_adsynth_v2.jsonl'
DATASET_SHA = '5859eabef9403d5a201e91fcb2fadd5a06e70e4170daf357fc470aac076898b7'
T2 = 'goal-a-v4-demo-q-policy-exp-t2-staged'
SEEDS = (1, 2, 3, 4, 5)
OOS_SEEDS = (1, 2, 3)
EPISODES = 200000
CHECKPOINTS = (0, 1000, 5000, 10000, 25000, 50000, 75000, 100000, 150000, 200000)
EQ = 1e-9
TIMEOUT_S = 1800
RSS_GATE = 3 * 1024 ** 3


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _locked():
    """PREREGISTERED_PLAN.sha256 lists the plan and every file the plan locks; all must match."""
    lines = [ln.split(' *', 1) for ln in PLAN_SHA_FILE.read_text(encoding='utf8').splitlines() if ln.strip()]
    return {name: digest for digest, name in lines}


def check_plan_and_integrity():
    locked = _locked()
    for name, digest in locked.items():
        path = OUT / name if (OUT / name).exists() else ROOT / name
        if sha(path) != digest:
            raise SystemExit(f'locked file changed after locking: {name}')
    before = json.loads((OUT / 'INTEGRITY_BEFORE.json').read_text(encoding='utf8'))
    for rel, digest in before['reward_c5_files'].items():
        if sha(ROOT / rel) != digest:
            raise SystemExit(f'integrity: reward/trainer file changed: {rel}')
    from rladpath.env.goal_a_v4.analysis import model_source_digest
    if model_source_digest() != before['model_source_digest']:
        raise SystemExit('integrity: model source digest changed')
    if sha(DATASET) != DATASET_SHA:
        raise SystemExit('integrity: dataset changed')


def tasks(kind):
    rows = list(csv.DictReader(TASK_LOCK.open(encoding='utf8')))
    return [{'id': r['id'], 'entry': r['entry'], 'target': r['target'], 'stratum': r['stratum']}
            for r in rows if r['set'] == ('development' if kind == 'dev' else 'oos_descriptive')]


def records(prefix):
    out, corrupt = {}, []
    for f in sorted(RUNS.glob(f'{prefix}_shard*.jsonl')):
        for i, line in enumerate(f.read_text(encoding='utf8').splitlines()):
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except ValueError:
                corrupt.append(f'{f.name}:{i + 1}')
                continue
            out.setdefault((r['task'], r['policy'], r['seed']), []).append(r)
    return out, corrupt


def _done(recs):
    return any(r['status'] in ('complete', 'timeout') for r in recs) or sum(r['status'] == 'crash' for r in recs) >= 2


def _plain(m):
    return {k: m[k] for k in ('return', 'p_goal', 'p_detected', 'expected_real_actions')}


def _write_atomic(path, text):
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(text, encoding='utf8')
    os.replace(tmp, path)


def _append(path, rec):
    with path.open('a', encoding='utf8') as f:
        f.write(json.dumps(rec) + '\n')
        f.flush()
        os.fsync(f.fileno())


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
    lock.write_text(json.dumps({'pid': me.pid, 'created': me.create_time(), 'cmdline': me.cmdline()}), encoding='utf8')
    return lock


def _context():
    import psutil
    from rladpath.api import grounded_v4_q_policy as qp
    from rladpath.env.goal_a_v4.facts import facts_from_adsynth
    facts, _ = facts_from_adsynth(DATASET)
    return psutil, qp, facts


def _evaluate(env, table, qp, exact, STOP, q_sha256, dp_value):
    choose = qp.make_policy(env, table, qp.C5_CONTRACT)             # the C5 inference for every policy
    m = _plain(exact.evaluate(env, choose))
    s0 = env.initial_state()
    initial = qp.make_policy(env, table, qp.C5_CONTRACT)(s0)
    row0 = table.get(env.decision_key(s0)) or {}
    return {'q_sha256': q_sha256(table), 'q': m, 'dp_minus_q': dp_value - m['return'], 'q_above_dp': m['return'] > dp_value + EQ,
            'initial_action': 'STOP' if initial == STOP else ('none' if initial is None else 'real'),
            'initial_stop': initial == STOP,
            'initial_q': sorted((['STOP' if a == STOP else 'real', v] for a, v in row0.items()), key=lambda x: -x[1]),
            'decisions': choose.stats['decisions'], 'unseen_fallbacks': choose.stats['fallback_unseen_state'],
            'fallback_rate': (choose.stats['fallback_unseen_state'] / choose.stats['decisions']) if choose.stats['decisions'] else 0.0}


def _watchdog(out, rec):
    def fire():
        _append(out, {**rec, 'status': 'timeout', 'timeout_seconds': TIMEOUT_S, 'utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())})
        print('TIMEOUT', rec['task'], rec['policy'], rec['seed'], flush=True)
        os._exit(4)                                                   # ends this shard process only
    t = threading.Timer(TIMEOUT_S, fire)
    t.daemon = True
    t.start()
    return t


def run(prefix, task_list, seeds, shard, nshards):
    psutil, qp, facts = _context()
    from rladpath.env.goal_a_v3 import exact
    from rladpath.env.goal_a_v3.model import STOP_ACTION_ID
    from rladpath.training.grounded_telemetry_v2 import q_sha256
    import v4_qpolicy_v2_experiment as xp
    check_plan_and_integrity()
    if prefix == 'dev':
        spot = json.loads((OUT / 'logs/SPOT_REPRODUCTION.json').read_text(encoding='utf8'))
        if not spot['all_match']:
            raise SystemExit('the locked control reproduction did not match; no T2 run is started')
    RUNS.mkdir(parents=True, exist_ok=True)
    lock = _lock(shard, prefix)
    out = RUNS / f'{prefix}_shard{shard}.jsonl'
    have, _ = records(prefix)
    todo = [(t, s) for i, (t, s) in enumerate([(t, s) for t in task_list for s in seeds]) if i % nshards == shard]
    todo = [(t, s) for t, s in todo if not _done(have.get((t['id'], 'T2', s), []))]
    print(f'{prefix} shard {shard}/{nshards}: {len(todo)} runs to do, pid {os.getpid()}', flush=True)
    frozen_hp = qp.C5_FROZEN_HYPERPARAMETERS
    hp = qp.resolve_hyperparameters(T2, frozen_hp)
    envs = {}
    proc = psutil.Process()
    try:
        for t, seed in todo:
            check_plan_and_integrity()
            rec = {'prefix': prefix, 'task': t['id'], 'stratum': t['stratum'], 'policy': 'T2', 'contract': T2, 'seed': seed,
                   'episodes': EPISODES, 'plan_sha256': _locked()['PREREGISTERED_PLAN.json'], 'pid': os.getpid(),
                   'pid_created': proc.create_time(), 'workers': nshards}
            dog = _watchdog(out, rec)
            psutil.cpu_percent(None)
            t_run = time.perf_counter()
            try:
                if t['id'] not in envs:
                    task, env = xp._env(facts, t['entry'], t['target'], DATASET_SHA)
                    t0 = time.perf_counter()
                    dp, base = xp.baselines(env, task)
                    envs[t['id']] = (env, dp, base, time.perf_counter() - t0)
                env, dp, base, base_s = envs[t['id']]
                t0 = time.perf_counter()
                table, tel = qp.train(env, seed, hp, EPISODES, filter_mode=qp.CONTRACTS[T2]['trainingFilter'], checkpoints=CHECKPOINTS)
                train_s = time.perf_counter() - t0
                t1 = time.perf_counter()
                final = _evaluate(env, table, qp, exact, STOP_ACTION_ID, q_sha256, dp['value'])
                eval_s = time.perf_counter() - t1
                staged = tel['stagedTelemetry']
                cps = []
                for ep in CHECKPOINTS:
                    info = staged['checkpointInfo'][ep]
                    ev = _evaluate(env, tel['checkpoints'][ep], qp, exact, STOP_ACTION_ID, q_sha256, dp['value'])
                    ends = info['episodeEnds']
                    done_eps = sum(ends.values())
                    cps.append({'episode': ep, 'phase': info['phase'], 'alpha_coefficient': info['alphaCoefficient'],
                                'epsilon': info['epsilon'], 'alpha': info['alpha'], 'updates': info['updates'],
                                'visited_states': info['visitedStates'], 'tried_pairs': info['triedPairs'],
                                'stop_share': (ends.get('stop', 0) / done_eps) if done_eps else 0.0,
                                'elapsed_seconds': round(info['elapsedSeconds'], 2), **ev})
                ends = tel['episodeEnds']
                rss = proc.memory_info().peak_wset
                rec.update({'status': 'complete', 'hp': hp, **final,
                            **{k: base[k] for k in ('dijkstra', 'greedy')}, 'dp': base['dp'], 'dp_value': dp['value'],
                            'train_seconds': round(train_s, 2), 'eval_seconds': round(eval_s, 3), 'baseline_seconds': round(base_s, 2),
                            'run_seconds': round(time.perf_counter() - t_run, 2), 'peak_rss_bytes': rss,
                            'system_cpu_percent_during_run': psutil.cpu_percent(None),
                            'episode_ends': ends, 'stop_share': ends['stop'] / EPISODES,
                            'visited_states': len(tel['stateVisits']),
                            'tried_pairs': sum(1 for n in tel['actionTrials'].values() if n > 0),
                            'phases': staged['phases'], 'phase_updates': staged['phase_updates'], 'final_epsilon': staged['final_epsilon'],
                            'alpha_telemetry': staged['alpha'], 'checkpoints': cps})
            except Exception as error:  # noqa: BLE001 - recorded as a crashed run (G14), retried once on resume
                rec.update({'status': 'crash', 'error_type': type(error).__name__, 'error': str(error)[:300],
                            'traceback': traceback.format_exc()[-1500:]})
            dog.cancel()
            rec['utc'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
            _append(out, rec)
            print(t['id'], seed, rec['status'], round(rec.get('q', {}).get('return', float('nan')), 4),
                  'dp', round(rec.get('dp_value', float('nan')), 4), f"{rec.get('train_seconds', 0):.0f}s", flush=True)
    finally:
        lock.unlink(missing_ok=True)


# ------------------------------------------------------------------ control spot reproduction
def spot(shard):
    psutil, qp, facts = _context()
    from rladpath.training.grounded_telemetry_v2 import q_sha256
    import v4_qpolicy_v2_experiment as xp
    check_plan_and_integrity()
    item = json.loads(CONTROL_LOCK.read_text(encoding='utf8'))['spot_reproduction'][shard]
    t = next(x for x in tasks('dev') if x['id'] == item['task'])
    _, env = xp._env(facts, t['entry'], t['target'], DATASET_SHA)
    hp = dict(qp.C5_FROZEN_HYPERPARAMETERS, alpha=item['alpha'])
    t0 = time.perf_counter()
    table, _ = qp.train(env, item['seed'], hp, item['episodes'], filter_mode='c5')          # the locked trainer
    rec = {**item, 'q_sha256': q_sha256(table), 'match': q_sha256(table) == item['expected_q_sha256'],
           'train_seconds': round(time.perf_counter() - t0, 2), 'pid': os.getpid(), 'utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
    RUNS.mkdir(parents=True, exist_ok=True)
    _append(RUNS / f'spot_shard{shard}.jsonl', rec)
    print(json.dumps(rec), flush=True)


def spot_check():
    recs = [json.loads(line) for f in sorted(RUNS.glob('spot_shard*.jsonl')) for line in f.read_text(encoding='utf8').splitlines() if line.strip()]
    expected = json.loads(CONTROL_LOCK.read_text(encoding='utf8'))['spot_reproduction']
    by = {r['control']: r for r in recs}
    res = {'expected': len(expected), 'records': recs, 'all_match': len(by) == len(expected) and all(by[e['control']]['match'] for e in expected)}
    _write_atomic(OUT / 'logs/SPOT_REPRODUCTION.json', json.dumps(res, indent=1))
    print(json.dumps({k: v for k, v in res.items() if k != 'records'}), [(r['control'], r['match'], r['train_seconds']) for r in recs])


# ------------------------------------------------------------------ analysis
def task_level(rows):
    by = {}
    for r in rows:
        by.setdefault(r['task'], []).append(r)
    out = []
    for task, rs in sorted(by.items()):
        q = [r['q']['return'] for r in rs]
        r0 = rs[0]
        out.append({'task': task, 'stratum': r0['stratum'], 'policy': 'T2', 'contract': r0['contract'], 'seeds': len(rs),
                    'q_mean': st.mean(q), 'q_seed_std': st.pstdev(q), 'dijkstra': r0['dijkstra']['return'],
                    'myopic': r0['greedy']['return'], 'dp': r0['dp']['return'],
                    'q_minus_dijkstra': st.mean(q) - r0['dijkstra']['return'], 'q_minus_myopic': st.mean(q) - r0['greedy']['return'],
                    'dp_minus_q': r0['dp']['return'] - st.mean(q), 'p_goal': st.mean(r['q']['p_goal'] for r in rs),
                    'p_detected': st.mean(r['q']['p_detected'] for r in rs),
                    'expected_actions': st.mean(r['q']['expected_real_actions'] for r in rs),
                    'stop_share': st.mean(r['stop_share'] for r in rs), 'initial_stop_runs': sum(r['initial_stop'] for r in rs),
                    'fallback_rate': st.mean(r['fallback_rate'] for r in rs),
                    'q_mean_at_50k': st.mean(next(c for c in r['checkpoints'] if c['episode'] == 50000)['q']['return'] for r in rs),
                    'train_seconds_median': st.median(r['train_seconds'] for r in rs), 'train_seconds_max': max(r['train_seconds'] for r in rs),
                    'run_seconds_max': max(r['run_seconds'] for r in rs), 'peak_rss_max': max(r['peak_rss_bytes'] for r in rs),
                    'q_above_dp_runs': sum(r['q_above_dp'] for r in rs),
                    'initial_stop_with_positive_dp_runs': sum(r['initial_stop'] and r['dp_value'] > 0 for r in rs)})
    return out


def summary(tl, rows):
    rs = rows
    return {'tasks': len(tl), 'runs': len(rs), 'mean_q_minus_dij': st.mean(t['q_minus_dijkstra'] for t in tl),
            'median_q_minus_dij': st.median(t['q_minus_dijkstra'] for t in tl),
            'win_draw_loss_vs_dij': [sum(t['q_minus_dijkstra'] > EQ for t in tl), sum(abs(t['q_minus_dijkstra']) <= EQ for t in tl),
                                     sum(t['q_minus_dijkstra'] < -EQ for t in tl)],
            'mean_q_minus_myopic': st.mean(t['q_minus_myopic'] for t in tl), 'median_q_minus_myopic': st.median(t['q_minus_myopic'] for t in tl),
            'win_draw_loss_vs_myopic': [sum(t['q_minus_myopic'] > EQ for t in tl), sum(abs(t['q_minus_myopic']) <= EQ for t in tl),
                                        sum(t['q_minus_myopic'] < -EQ for t in tl)],
            'mean_dp_minus_q': st.mean(t['dp_minus_q'] for t in tl), 'median_dp_minus_q': st.median(t['dp_minus_q'] for t in tl),
            'median_seed_std': st.median(t['q_seed_std'] for t in tl), 'median_p_goal': st.median(t['p_goal'] for t in tl),
            'median_p_detected': st.median(t['p_detected'] for t in tl), 'median_expected_actions': st.median(t['expected_actions'] for t in tl),
            'median_fallback_rate': st.median(t['fallback_rate'] for t in tl), 'median_stop_share': st.median(t['stop_share'] for t in tl),
            'initial_stop_runs': sum(r['initial_stop'] for r in rs),
            'tasks_all_seeds_initial_stop_with_positive_dp': sum(1 for t in tl if t['initial_stop_with_positive_dp_runs'] == t['seeds']),
            'median_train_seconds': st.median(r['train_seconds'] for r in rs), 'max_train_seconds': max(r['train_seconds'] for r in rs),
            'max_run_seconds': max(r['run_seconds'] for r in rs), 'max_peak_rss': max(r['peak_rss_bytes'] for r in rs),
            'q_above_dp_runs': sum(r['q_above_dp'] for r in rs)}


def _checkpoint_curve(rows):
    """Task-level mean over seeds at each checkpoint, then mean/median over tasks (descriptive)."""
    out = []
    for ep in CHECKPOINTS:
        per_task = {}
        for r in rows:
            c = next(c for c in r['checkpoints'] if c['episode'] == ep)
            per_task.setdefault(r['task'], []).append(c)
        dpq = [st.mean(c['dp_minus_q'] for c in cs) for cs in per_task.values()]
        std = [st.pstdev([c['q']['return'] for c in cs]) for cs in per_task.values()]
        fb = [st.mean(c['fallback_rate'] for c in cs) for cs in per_task.values()]
        out.append({'episode': ep, 'phase': rows[0]['checkpoints'][CHECKPOINTS.index(ep)]['phase'],
                    'alpha_coefficient': rows[0]['checkpoints'][CHECKPOINTS.index(ep)]['alpha_coefficient'],
                    'mean_dp_minus_q': st.mean(dpq), 'median_dp_minus_q': st.median(dpq), 'median_seed_std': st.median(std),
                    'median_fallback_rate': st.median(fb),
                    'initial_stop_runs': sum(c['initial_stop'] for cs in per_task.values() for c in cs)})
    return out


def finalize():
    check_plan_and_integrity()
    lock = json.loads(CONTROL_LOCK.read_text(encoding='utf8'))
    have, corrupt = records('dev')
    expected = {(t['id'], 'T2', s) for t in tasks('dev') for s in SEEDS}
    complete = {k: [r for r in v if r['status'] == 'complete'] for k, v in have.items()}
    dup = sorted(k for k, v in complete.items() if len(v) > 1)
    timeouts = sorted(k for k, v in have.items() if any(r['status'] == 'timeout' for r in v))
    crashed = sorted(k for k, v in have.items() if not complete.get(k) and k not in timeouts and v)
    missing = sorted(k for k in expected if not complete.get(k))
    extra = sorted(set(have) - expected)
    rows = [complete[k][0] for k in sorted(expected) if complete.get(k)]
    tl = task_level(rows)
    _write_atomic(OUT / 'DEVELOPMENT_RESULTS.csv', _csv(tl))
    run_cols = ['task', 'seed', 'q_sha256', 'q_sha256_at_50k', 'c5_50k_q_sha256', 'q_return', 'q_p_goal', 'q_p_detected', 'q_actions',
                'dijkstra', 'myopic', 'dp', 'q_above_dp', 'initial_stop', 'stop_share', 'fallback_rate', 'train_seconds', 'run_seconds',
                'peak_rss_bytes', 'system_cpu_percent_during_run', 'workers', 'alpha_min', 'alpha_median', 'alpha_max']
    c5 = lock['per_run_q_sha256']['C5-50k']
    run_rows = []
    for r in rows:
        a = r['alpha_telemetry']
        run_rows.append(dict(zip(run_cols, [r['task'], r['seed'], r['q_sha256'], next(c for c in r['checkpoints'] if c['episode'] == 50000)['q_sha256'],
                                            c5[f"{r['task']}:{r['seed']}"], r['q']['return'], r['q']['p_goal'], r['q']['p_detected'],
                                            r['q']['expected_real_actions'], r['dijkstra']['return'], r['greedy']['return'], r['dp']['return'],
                                            r['q_above_dp'], r['initial_stop'], r['stop_share'], r['fallback_rate'], r['train_seconds'],
                                            r['run_seconds'], r['peak_rss_bytes'], r['system_cpu_percent_during_run'], r['workers'],
                                            a['min'], a['median'], a['max']])))
    _write_atomic(OUT / 'logs/development_runs.csv', _csv(run_rows))
    cp_rows = [{'task': r['task'], 'seed': r['seed'], **{k: c[k] for k in ('episode', 'phase', 'alpha_coefficient', 'epsilon', 'q_sha256',
                                                                           'dp_minus_q', 'initial_action', 'stop_share', 'visited_states',
                                                                           'tried_pairs', 'fallback_rate', 'elapsed_seconds')},
                'q_return': c['q']['return'], 'p_goal': c['q']['p_goal'], 'p_detected': c['q']['p_detected'],
                'expected_actions': c['q']['expected_real_actions'], 'alpha_min': c['alpha']['min'], 'alpha_median': c['alpha']['median'],
                'alpha_max': c['alpha']['max'], 'lr_count_total': c['alpha']['countTotal'], 'lr_count_max': c['alpha']['countMax'],
                'initial_q': json.dumps(c['initial_q'])} for r in rows for c in r['checkpoints']]
    _write_atomic(OUT / 'logs/development_checkpoints.csv', _csv(cp_rows))

    s = summary(tl, rows)
    k1, k3 = lock['summaries']['K1-50k'], lock['summaries']['K1-200k']
    base = lock['baselines_per_task']
    baseline_bad = [(t['task'], k, t[k], base[t['task']][k]) for t in tl for k in ('dijkstra', 'myopic', 'dp') if abs(t[k] - base[t['task']][k]) > 1e-12]
    baseline_bad += [(r['task'], r['seed'], m) for r in rows for m, k in (('dijkstra', 'dijkstra'), ('greedy', 'myopic'), ('dp', 'dp'))
                     if abs(r[m]['return'] - base[r['task']][k]) > 1e-12]
    c5_bad = [(r['task'], r['seed']) for r in rows if next(c for c in r['checkpoints'] if c['episode'] == 50000)['q_sha256'] != c5[f"{r['task']}:{r['seed']}"]]
    integrity_bad = {'missing': missing, 'duplicates': dup, 'crashed': crashed, 'timeouts': timeouts, 'unexpected': extra, 'corrupt_lines': corrupt}
    gates = {'G1': s['mean_q_minus_dij'] > 0, 'G2': s['median_q_minus_dij'] > 0, 'G3': s['win_draw_loss_vs_dij'][0] >= 20,
             'G4': s['mean_q_minus_dij'] >= k1['mean_q_minus_dij'], 'G5': s['median_q_minus_dij'] >= k1['median_q_minus_dij'],
             'G6': s['mean_dp_minus_q'] <= k1['mean_dp_minus_q'], 'G7': s['median_dp_minus_q'] <= k1['median_dp_minus_q'],
             'G8': s['mean_dp_minus_q'] <= k3['mean_dp_minus_q'] + EQ, 'G9': s['median_seed_std'] <= 1.10 * k1['median_seed_std'],
             'G10': s['median_p_detected'] <= k1['median_p_detected'] + 0.02,
             'G11': s['median_fallback_rate'] <= k1['median_fallback_rate'] + 0.05, 'G12': s['q_above_dp_runs'] == 0,
             'G13': s['tasks_all_seeds_initial_stop_with_positive_dp'] == 0, 'G14': not any(integrity_bad.values()),
             'G15': not timeouts and bool(rows) and s['max_run_seconds'] <= TIMEOUT_S, 'G16': bool(rows) and s['max_peak_rss'] <= RSS_GATE,
             'G17': not baseline_bad, 'G18': not c5_bad and len(rows) == len(expected), 'G19': True}   # G19: check_plan_and_integrity passed
    failed = [g for g, ok in gates.items() if not ok]
    sel = {'plan_sha256': _locked()['PREREGISTERED_PLAN.json'], 'runs_complete': len(rows), 'expected_runs': len(expected),
           **integrity_bad, 'baseline_mismatches': baseline_bad, 'checkpoint_50k_not_c5': c5_bad,
           'references': {'K1-50k': k1, 'K1-200k': k3, 'C5-50k': lock['summaries']['C5-50k'], 'C5-200k': lock['summaries']['C5-200k']},
           'summary_T2': s, 'checkpoint_curve': _checkpoint_curve(rows) if rows else [],
           'gates': gates, 'failed_gates': failed, 'decision': 'DEV_PASSED' if not failed else 'NO_STAGED_PROMOTION'}
    _write_atomic(OUT / 'DEVELOPMENT_SELECTION.json', json.dumps(sel, indent=1))
    print(json.dumps({k: v for k, v in sel.items() if k not in ('summary_T2', 'references', 'checkpoint_curve')}, indent=1))
    print('T2', json.dumps({k: (round(v, 4) if isinstance(v, float) else v) for k, v in s.items()}))


def _csv(rows):
    import io
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator='\n')
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


def retime():
    """The T2 run with the largest parallel training time, trained again alone (single-worker production runtime)."""
    psutil, qp, facts = _context()
    import v4_qpolicy_v2_experiment as xp
    check_plan_and_integrity()
    have, _ = records('dev')
    rows = [r for v in have.values() for r in v if r['status'] == 'complete']
    slow = max(rows, key=lambda r: r['train_seconds'])
    t = next(x for x in tasks('dev') if x['id'] == slow['task'])
    _, env = xp._env(facts, t['entry'], t['target'], DATASET_SHA)
    hp = qp.resolve_hyperparameters(T2, qp.C5_FROZEN_HYPERPARAMETERS)
    from rladpath.training.grounded_telemetry_v2 import q_sha256
    psutil.cpu_percent(None)
    t0 = time.perf_counter()
    table, _ = qp.train(env, slow['seed'], hp, EPISODES, filter_mode='c5')
    res = {'task': slow['task'], 'seed': slow['seed'], 'parallel_train_seconds': slow['train_seconds'], 'parallel_workers': slow['workers'],
           'single_worker_train_seconds': round(time.perf_counter() - t0, 2), 'system_cpu_percent': psutil.cpu_percent(None),
           'peak_rss_bytes': psutil.Process().memory_info().peak_wset, 'q_sha256_equal': q_sha256(table) == slow['q_sha256'],
           'utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
    _write_atomic(OUT / 'logs/SINGLE_WORKER_RETIME.json', json.dumps(res, indent=1))
    print(json.dumps(res))


def oos(shard, nshards):
    sel = json.loads((OUT / 'DEVELOPMENT_SELECTION.json').read_text(encoding='utf8'))
    if sel['decision'] != 'DEV_PASSED':
        raise SystemExit('T2 did not pass development: the OOS check is not run (PREREGISTERED_PLAN.json)')
    run('oos', tasks('oos'), OOS_SEEDS, shard, nshards)


def oos_finalize():
    have, corrupt = records('oos')
    expected = {(t['id'], 'T2', s) for t in tasks('oos') for s in OOS_SEEDS}
    complete = {k: [r for r in v if r['status'] == 'complete'] for k, v in have.items()}
    rows = [complete[k][0] for k in sorted(expected) if complete.get(k)]
    tl = task_level(rows)
    _write_atomic(OUT / 'OOS_RESULTS.csv', _csv(tl))
    res = {'label': 'within-dataset out-of-sample check (same ADSynth graph; descriptive; NOT confirmatory; not used to tune)',
           'runs': len(rows), 'expected': len(expected), 'missing': sorted(k for k in expected if not complete.get(k)),
           'duplicates': sorted(k for k, v in complete.items() if len(v) > 1), 'corrupt_lines': corrupt,
           'timeouts': sorted(k for k, v in have.items() if any(r['status'] == 'timeout' for r in v)),
           'crashed': sorted(k for k, v in have.items() if not complete.get(k) and v), 'summary_T2': summary(tl, rows) if rows else None}
    _write_atomic(OUT / 'logs/OOS_SUMMARY.json', json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'spot':
        spot(int(sys.argv[2]))
    elif cmd == 'spot_check':
        spot_check()
    elif cmd == 'run':
        run('dev', tasks('dev'), SEEDS, int(sys.argv[2]), int(sys.argv[3]))
    elif cmd == 'finalize':
        finalize()
    elif cmd == 'retime':
        retime()
    elif cmd == 'oos':
        oos(int(sys.argv[2]), int(sys.argv[3]))
    elif cmd == 'oos_finalize':
        oos_finalize()
    else:
        raise SystemExit(__doc__)
