"""Goal A V4 final technical closure: development candidates K0-K3 (DEVELOPMENT_PLAN.json, locked before any run).

  python scripts/r3_probes/v4_closure_dev.py run SHARD NSHARDS     # one worker; its own runs/dev_shard<k>.jsonl; resumable
  python scripts/r3_probes/v4_closure_dev.py finalize               # duplicates/missing check, task-level table, gate
  python scripts/r3_probes/v4_closure_dev.py oos SHARD NSHARDS      # only if a candidate is frozen (OOS_CHECK)
  python scripts/r3_probes/v4_closure_dev.py oos_finalize

Reward, probabilities, H=8, environment, trainer source, policy contract and baselines are the C5/Demo ones; candidates only
pass other trainer arguments (alpha, episodes). Exact evaluation. Nothing here writes outside the closure folder."""
import csv
import hashlib
import json
import os
import statistics as st
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'scripts/r3_probes'))
OUT = ROOT / 'outputs/review3/rl_goal_a_v4_final_technical_closure_v1'
RUNS = OUT / 'logs/runs'
PLAN = OUT / 'DEVELOPMENT_PLAN.json'
PLAN_SHA = '1a57b4cad0cbeb0e676f7ed737beea77ca86baad1c1f8696ddca3d9f88835706'
DEV_SET = ROOT / 'outputs/review3/rl_goal_a_v4_qpolicy_v2_experiment/DEVELOPMENT_SET.csv'
DEV_CANDIDATES = ROOT / 'outputs/review3/rl_goal_a_v4_qpolicy_v2_experiment/logs/dev_candidates.json'
DATASET = ROOT / 'datasets/ad_final_adsynth_v2.jsonl'
DATASET_SHA = '5859eabef9403d5a201e91fcb2fadd5a06e70e4170daf357fc470aac076898b7'
C5 = {'alpha': 0.5, 'gamma': 1.0, 'alpha_schedule': 'visit', 'epsilon_start': 1.0, 'epsilon_min': 0.4,
      'epsilon_decay': 0.9999389158169231, 'exploration': 'count_based', 'reverse_episode_replay': True, 'reverse_replay_passes': 1}
CANDIDATES = {'K0': ({}, 50000), 'K1': ({'alpha': 0.1}, 50000), 'K2': ({}, 200000), 'K3': ({'alpha': 0.1}, 200000)}
SEEDS = (1, 2, 3, 4, 5)
EQ = 1e-9


def check_plan():
    if hashlib.sha256(PLAN.read_bytes()).hexdigest() != PLAN_SHA:
        raise SystemExit('DEVELOPMENT_PLAN.json changed after locking')
    import yaml
    frozen = yaml.safe_load((ROOT / 'configs/grounded_v2_c5_freeze.yaml').read_text(encoding='utf8'))['hyper_parameters']
    if frozen != C5:
        raise SystemExit('C5 hyper-parameters differ from the frozen config')


def dev_tasks():
    return [{'id': r['id'], 'entry': r['entry'], 'target': r['target'], 'stratum': r['stratum']}
            for r in csv.DictReader(DEV_SET.open(encoding='utf8'))]


def oos_tasks():
    dev = {t['entry'] for t in dev_tasks()}
    rows = json.loads(DEV_CANDIDATES.read_text(encoding='utf8'))['rows']
    ok = [r for r in rows if (r.get('gate') or {}).get('status') == 'RESOURCE_OK' and r['entry'] not in dev]
    ok.sort(key=lambda r: r['entry'])
    return [{'id': f'O{i + 1:02d}', 'entry': r['entry'], 'target': r['target'],
             'stratum': '+'.join(r['profile']['techniqueFamilies']) + f"|routes={r['profile']['routeCount']}|d*={r['dStar']}"}
            for i, r in enumerate(ok)]


def items(tasks, cands, seeds):
    return [(t, c, s) for t in tasks for c in cands for s in seeds]


def done_keys(prefix):
    keys = {}
    for f in sorted(RUNS.glob(f'{prefix}_shard*.jsonl')):
        for line in f.read_text(encoding='utf8').splitlines():
            if line.strip():
                r = json.loads(line)
                keys.setdefault((r['task'], r['candidate'], r['seed']), []).append(r)
    return keys


def _plain(m):
    return {k: m[k] for k in ('return', 'p_goal', 'p_detected', 'expected_real_actions')}


def run(prefix, tasks, cands, shard, nshards):
    import psutil
    from rladpath.api import grounded_v4_q_policy as qp
    from rladpath.env.goal_a_v3 import exact
    from rladpath.env.goal_a_v4.facts import facts_from_adsynth
    from rladpath.training.grounded_telemetry_v2 import q_sha256
    import v4_qpolicy_v2_experiment as xp
    check_plan()
    RUNS.mkdir(parents=True, exist_ok=True)
    out = RUNS / f'{prefix}_shard{shard}.jsonl'
    done = done_keys(prefix)
    todo = [it for i, it in enumerate(items(tasks, cands, SEEDS if prefix == 'dev' else (1, 2, 3))) if i % nshards == shard]
    todo = [it for it in todo if (it[0]['id'], it[1], it[2]) not in done]
    print(f'{prefix} shard {shard}/{nshards}: {len(todo)} runs to do, pid {os.getpid()}', flush=True)
    facts, _ = facts_from_adsynth(DATASET)
    envs = {}
    proc = psutil.Process()
    for t, cand, seed in todo:
        if t['id'] not in envs:
            task, env = xp._env(facts, t['entry'], t['target'], DATASET_SHA)
            t0 = time.perf_counter()
            dp, base = xp.baselines(env, task)
            envs[t['id']] = (env, dp, base, time.perf_counter() - t0)
        env, dp, base, base_s = envs[t['id']]
        extra, episodes = CANDIDATES[cand]
        hp = {**C5, **extra}
        t0 = time.perf_counter()
        table, tel = qp.train(env, seed, hp, episodes, filter_mode='c5')
        train_s = time.perf_counter() - t0
        choose = qp.make_policy(env, table, qp.C5_CONTRACT)
        t1 = time.perf_counter()
        m = _plain(exact.evaluate(env, choose))
        eval_s = time.perf_counter() - t1
        ends = tel['episodeEnds']
        rec = {'prefix': prefix, 'task': t['id'], 'stratum': t['stratum'], 'candidate': cand, 'seed': seed, 'episodes': episodes,
               'hp': hp, 'q_sha256': q_sha256(table), 'q': m, **{k: base[k] for k in ('dijkstra', 'greedy')}, 'dp': base['dp'],
               'q_above_dp': m['return'] > dp['value'] + EQ, 'train_seconds': round(train_s, 2), 'eval_seconds': round(eval_s, 3),
               'baseline_seconds': round(base_s, 2), 'peak_rss_bytes': proc.memory_info().peak_wset,
               'episode_ends': ends, 'stop_share': ends['stop'] / episodes,
               'visited_states': len(tel['stateVisits']), 'tried_pairs': sum(1 for n in tel['actionTrials'].values() if n > 0),
               'decisions': choose.stats['decisions'], 'unseen_fallbacks': choose.stats['fallback_unseen_state'],
               'pid': os.getpid(), 'utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
        with out.open('a', encoding='utf8') as f:
            f.write(json.dumps(rec) + '\n')
            f.flush()
            os.fsync(f.fileno())
        print(t['id'], cand, seed, round(m['return'], 3), 'dij', round(base['dijkstra']['return'], 3), 'dp', round(dp['value'], 3),
              f'{train_s:.0f}s', flush=True)


def task_level(rows):
    by = {}
    for r in rows:
        by.setdefault((r['task'], r['candidate']), []).append(r)
    out = []
    for (task, cand), rs in sorted(by.items()):
        q = [r['q']['return'] for r in rs]
        r0 = rs[0]
        out.append({'task': task, 'stratum': r0['stratum'], 'candidate': cand, 'episodes': r0['episodes'], 'alpha': r0['hp']['alpha'],
                    'seeds': len(rs), 'q_mean': st.mean(q), 'q_seed_std': st.pstdev(q), 'dijkstra': r0['dijkstra']['return'],
                    'myopic': r0['greedy']['return'], 'dp': r0['dp']['return'],
                    'q_minus_dijkstra': st.mean(q) - r0['dijkstra']['return'], 'q_minus_myopic': st.mean(q) - r0['greedy']['return'],
                    'dp_minus_q': r0['dp']['return'] - st.mean(q),
                    'p_goal': st.mean(r['q']['p_goal'] for r in rs), 'p_detected': st.mean(r['q']['p_detected'] for r in rs),
                    'expected_actions': st.mean(r['q']['expected_real_actions'] for r in rs),
                    'stop_share': st.mean(r['stop_share'] for r in rs),
                    'fallback_rate': st.mean(r['unseen_fallbacks'] / r['decisions'] if r['decisions'] else 0.0 for r in rs),
                    'visited_states': st.mean(r['visited_states'] for r in rs), 'tried_pairs': st.mean(r['tried_pairs'] for r in rs),
                    'train_seconds_mean': st.mean(r['train_seconds'] for r in rs), 'train_seconds_max': max(r['train_seconds'] for r in rs),
                    'peak_rss_max': max(r['peak_rss_bytes'] for r in rs), 'q_above_dp_runs': sum(r['q_above_dp'] for r in rs)})
    return out


def summary(tl, cand):
    xs = [t for t in tl if t['candidate'] == cand]
    return {'tasks': len(xs), 'mean_q_minus_dij': st.mean(t['q_minus_dijkstra'] for t in xs),
            'median_q_minus_dij': st.median(t['q_minus_dijkstra'] for t in xs),
            'share_q_ge_dij': sum(t['q_minus_dijkstra'] >= -EQ for t in xs) / len(xs),
            'win_draw_loss_vs_dij': [sum(t['q_minus_dijkstra'] > EQ for t in xs), sum(abs(t['q_minus_dijkstra']) <= EQ for t in xs),
                                     sum(t['q_minus_dijkstra'] < -EQ for t in xs)],
            'median_q_minus_myopic': st.median(t['q_minus_myopic'] for t in xs),
            'mean_dp_minus_q': st.mean(t['dp_minus_q'] for t in xs), 'median_dp_minus_q': st.median(t['dp_minus_q'] for t in xs),
            'median_seed_std': st.median(t['q_seed_std'] for t in xs), 'median_p_detected': st.median(t['p_detected'] for t in xs),
            'median_fallback_rate': st.median(t['fallback_rate'] for t in xs), 'median_stop_share': st.median(t['stop_share'] for t in xs),
            'max_train_seconds': max(t['train_seconds_max'] for t in xs), 'max_peak_rss': max(t['peak_rss_max'] for t in xs),
            'q_above_dp_runs': sum(t['q_above_dp_runs'] for t in xs)}


def gate(s, k0):
    return {'G1': s['mean_q_minus_dij'] > k0['mean_q_minus_dij'], 'G2': s['median_q_minus_dij'] > k0['median_q_minus_dij'],
            'G3': s['share_q_ge_dij'] >= k0['share_q_ge_dij'], 'G4': s['median_q_minus_myopic'] >= k0['median_q_minus_myopic'],
            'G5': s['mean_dp_minus_q'] < k0['mean_dp_minus_q'], 'G6': s['q_above_dp_runs'] == 0,
            'G7': s['median_seed_std'] <= 1.10 * k0['median_seed_std'], 'G8': s['median_p_detected'] <= k0['median_p_detected'] + 0.02,
            'G9': s['max_train_seconds'] <= 600 and s['max_peak_rss'] <= 1024 ** 3,
            'G10': s['median_fallback_rate'] <= k0['median_fallback_rate'] + 0.05}


def finalize():
    check_plan()
    keys = done_keys('dev')
    expected = {(t['id'], c, s) for t, c, s in items(dev_tasks(), list(CANDIDATES), SEEDS)}
    dup = sorted(k for k, v in keys.items() if len(v) > 1)
    missing = sorted(expected - set(keys))
    extra = sorted(set(keys) - expected)
    rows = [v[0] for k, v in sorted(keys.items()) if k in expected]
    tl = task_level(rows)
    with (OUT / 'DEVELOPMENT_RESULTS.csv').open('w', newline='', encoding='utf8') as f:
        w = csv.DictWriter(f, fieldnames=list(tl[0]))
        w.writeheader()
        w.writerows(tl)
    with (OUT / 'logs/development_runs.csv').open('w', newline='', encoding='utf8') as f:
        cols = ['task', 'stratum', 'candidate', 'seed', 'episodes', 'q_sha256', 'q_return', 'q_p_goal', 'q_p_detected', 'q_actions',
                'dijkstra', 'myopic', 'dp', 'q_above_dp', 'train_seconds', 'eval_seconds', 'peak_rss_bytes', 'stop_share',
                'visited_states', 'tried_pairs', 'decisions', 'unseen_fallbacks', 'pid', 'utc']
        w = csv.writer(f)
        w.writerow(cols)
        for r in rows:
            w.writerow([r['task'], r['stratum'], r['candidate'], r['seed'], r['episodes'], r['q_sha256'], r['q']['return'],
                        r['q']['p_goal'], r['q']['p_detected'], r['q']['expected_real_actions'], r['dijkstra']['return'],
                        r['greedy']['return'], r['dp']['return'], r['q_above_dp'], r['train_seconds'], r['eval_seconds'],
                        r['peak_rss_bytes'], r['stop_share'], r['visited_states'], r['tried_pairs'], r['decisions'],
                        r['unseen_fallbacks'], r['pid'], r['utc']])
    # K0 must reproduce the earlier C5 runs of the same tasks/seeds (qpolicy_v2 full stage, same code path)
    prior = {}
    for line in (ROOT / 'outputs/review3/rl_goal_a_v4_qpolicy_v2_experiment/runs/full.jsonl').read_text(encoding='utf8').splitlines():
        r = json.loads(line)
        if r['contract'] == 'goal-a-v4-demo-q-policy-c5-v1' and r['episodes'] == 50000:
            prior[(r['task'], r['seed'])] = r['q_sha256']
    k0 = [r for r in rows if r['candidate'] == 'K0']
    k0_match = sum(prior.get((r['task'], r['seed'])) == r['q_sha256'] for r in k0)
    sums = {c: summary(tl, c) for c in CANDIDATES}
    gates = {c: gate(sums[c], sums['K0']) for c in ('K1', 'K2', 'K3')}
    eligible = [c for c in ('K1', 'K2', 'K3') if all(gates[c].values())]
    eligible.sort(key=lambda c: (-(sums['K0']['mean_dp_minus_q'] - sums[c]['mean_dp_minus_q']), CANDIDATES[c][1], c))
    frozen = eligible[0] if eligible else None
    sel = {'plan_sha256': PLAN_SHA, 'runs': len(rows), 'expected_runs': len(expected), 'duplicates': dup, 'missing': missing,
           'unexpected': extra, 'k0_reproduces_prior_c5_q_sha': [k0_match, len(k0)], 'summaries': sums, 'gates': gates,
           'eligible': eligible, 'frozen': frozen,
           'decision': ('FROZEN_' + frozen) if frozen else 'NO_CANDIDATE_PASSES (Q_POLICY_CORRECT_NO_PROMOTION; keep C5)'}
    (OUT / 'logs/DEVELOPMENT_SELECTION.json').write_text(json.dumps(sel, indent=1), encoding='utf8')
    print(json.dumps({k: v for k, v in sel.items() if k != 'summaries'}, indent=1))
    for c, s in sums.items():
        print(c, json.dumps({k: (round(v, 4) if isinstance(v, float) else v) for k, v in s.items()}))


def oos(shard, nshards):
    sel = json.loads((OUT / 'logs/DEVELOPMENT_SELECTION.json').read_text(encoding='utf8'))
    if not sel['frozen']:
        raise SystemExit('no frozen candidate: OOS_CHECK is not run (DEVELOPMENT_PLAN.json)')
    run('oos', oos_tasks(), ['K0', sel['frozen']], shard, nshards)


def oos_finalize():
    sel = json.loads((OUT / 'logs/DEVELOPMENT_SELECTION.json').read_text(encoding='utf8'))
    keys = done_keys('oos')
    expected = {(t['id'], c, s) for t, c, s in items(oos_tasks(), ['K0', sel['frozen']], (1, 2, 3))}
    rows = [v[0] for k, v in sorted(keys.items()) if k in expected]
    tl = task_level(rows)
    with (OUT / 'logs/OOS_CHECK_RESULTS.csv').open('w', newline='', encoding='utf8') as f:
        w = csv.DictWriter(f, fieldnames=list(tl[0]))
        w.writeheader()
        w.writerows(tl)
    res = {'label': 'within-dataset out-of-sample check (same ADSynth graph; descriptive; NOT confirmatory)',
           'runs': len(rows), 'expected': len(expected), 'missing': sorted(expected - set(keys)),
           'duplicates': sorted(k for k, v in keys.items() if len(v) > 1),
           'summaries': {c: summary(tl, c) for c in ('K0', sel['frozen'])}}
    (OUT / 'logs/OOS_CHECK_SUMMARY.json').write_text(json.dumps(res, indent=1), encoding='utf8')
    print(json.dumps(res, indent=1))


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'run':
        run('dev', dev_tasks(), list(CANDIDATES), int(sys.argv[2]), int(sys.argv[3]))
    elif cmd == 'finalize':
        finalize()
    elif cmd == 'oos':
        oos(int(sys.argv[2]), int(sys.argv[3]))
    elif cmd == 'oos_finalize':
        oos_finalize()
