"""Overnight benchmark of the frozen C5 Q configuration (reward_reference_v1_base, H = d* + 1) on the 15 development entries.

Writes ONLY into the scratch directory given on the command line (rows, temporary Q-tables); nothing under the project.

    python scripts/overnight_rr_benchmark.py train <entry> <seed> <counter_mode> <scratch>   # train (counted-v1) + exact eval
    python scripts/overnight_rr_benchmark.py opp   <entry> <scratch>                         # static / greedy opponents, exact
    python scripts/overnight_rr_benchmark.py lat   <entry> <session> <scratch>               # latency / RAM (run serially!)
    python scripts/overnight_rr_benchmark.py ucb   <config> <entry> <seed> <scratch>         # UCB pilot run (locked plan)
    python scripts/overnight_rr_benchmark.py c5diag <entry> <seed> <scratch>                 # same diagnostic, stored C5 table
    python scripts/overnight_rr_benchmark.py budget <budget> <entry> <seed> <scratch>        # episode-budget pilot run (locked plan)
    python scripts/overnight_rr_benchmark.py gen   <entry> <seed> <scratch>                  # budget_v1 generalization run (locked plan)
    python scripts/overnight_rr_benchmark.py run   <stage> <scratch> [--jobs N] [--entries 1026,1039] [--seeds 1,2,3] [--mode m]

The 41 report entries and seeds 101-105 are never read. Q never sees DP / Dijkstra / optimal actions during training: DP_filtered is
loaded only after training, to measure coverage / diagnose the bottleneck state. The UCB and budget stages never write a Q-table.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pickle
import random
import statistics
import subprocess
import sys
import time
import tracemalloc
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'src'))

R3_PLAN = ROOT / 'outputs/review3/training/tuning_plan_v2.yaml'
R4_DIR = ROOT / 'outputs/reward_reference_v1/pilot_base_h1_r4full_20261102T081956Z/pilot'
C5_ROWS = ROOT / 'outputs/reward_reference_v1/tuning_r5_20261102T104745Z/runs/C5/results.jsonl'
C5_FREEZE = ROOT / 'outputs/reward_reference_v1/tuning_r5_20261102T104745Z/r5_final_freeze.yaml'
GROUPS = {1: ('1026', '1099', '1238'), 2: ('1039', '1097'), 3: ('1119',), 4: ('1145', '1173'), 5: ('1146', '1183', '1281'),
          6: ('1200',), 7: ('1210', '1279'), 8: ('1226',)}
TOL = 1e-9
EVAL_LIMIT = 900
KILL = {'train': 1800, 'opp': 1200, 'lat': 1800, 'ucb': 1800, 'c5diag': 1200, 'budget': 1800, 'gen': 1800}  # killed -> inconclusive


def read_lines(path):
    return [json.loads(line) for line in Path(path).read_text(encoding='utf-8').splitlines() if line.strip()]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def development_entries():
    r3 = yaml.safe_load(open(R3_PLAN, encoding='utf-8'))
    return r3['split']['tuning_entries']  # the 15 development entries only


def full_entry(tail):
    return next(e for e in development_entries() if e.endswith(tail))


def c5_hp():
    with open(C5_FREEZE, encoding='utf-8') as handle:
        c = yaml.safe_load(handle)['configs_to_evaluate']['C5']
    return {k: c[k] for k in ('alpha', 'alpha_schedule', 'gamma', 'epsilon_start', 'epsilon_min', 'epsilon_decay',
                              'reverse_episode_replay', 'reverse_replay_passes', 'exploration')}, c['episodes']


BUDGET_V1_FREEZE = ROOT / 'configs/reward_reference_v1_budget_v1_freeze.yaml'


def budget_v1_hp():
    """The ADOPTED configuration (configs/reward_reference_v1_budget_v1_freeze.yaml): C5's hyperparameters, 100,000 episodes
    (B1 of the episode-budget pilot). Validated ONLY on entries 1026 and 1039, seeds 1-3 - see that file's scope_validated."""
    with open(BUDGET_V1_FREEZE, encoding='utf-8') as handle:
        c = yaml.safe_load(handle)
    if c['status'] != 'ADOPTED':
        raise SystemExit(f"refused: budget_v1 freeze status is {c['status']!r}, not ADOPTED")
    return c['hyper_parameters'], c['episodes']


def r4_baselines(entry):
    return {r['stage']: r for r in read_lines(R4_DIR / 'results.jsonl') if r['entry'] == entry and r.get('seed') is None}


def make_env(entry):
    from r3_tuning import build, horizon_of
    from rladpath.env import reward_reference as rr
    from rladpath.experiment_v2 import v22
    r3 = yaml.safe_load(open(R3_PLAN, encoding='utf-8'))
    if entry not in r3['split']['tuning_entries']:
        raise SystemExit('refused: not a development entry')
    graph, actions = build(r3)
    cfg = v22.read_config(ROOT / r3['env_config']['path'])
    table, p_max = v22.load_table22(ROOT / r3['risk_table']['path'])
    d_star = horizon_of(r3, entry)
    task = {'entry': entry, 'target': r3['target'], 'horizon': d_star + 1, 'goal_mode': r3['goal_mode']}
    return rr.make_reference_env('base', cfg, table, p_max, graph, actions, task), d_star


def emit(scratch, name, row):
    folder = Path(scratch) / 'rows'
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(json.dumps(row), encoding='utf-8')


# ---- workers --------------------------------------------------------------------------------------------------------------
def train_worker(tail, seed, mode, scratch):
    from r3_build_graph import peak_memory_mib
    from rladpath.env import legal_cache, membership_index
    from rladpath.env import reward_reference_exact as rx
    from rladpath.env import reward_reference_fast_train as ft
    from rladpath.experiment_v2 import pilot_v22 as pilot
    from rladpath.training import q_trainer_counted as qc
    sys.setrecursionlimit(10_000)
    if seed in range(101, 106):
        raise SystemExit('refused: report seeds 101-105')
    entry = full_entry(tail)
    hp, episodes = c5_hp()
    base = r4_baselines(entry)
    dp_full, dp_filtered = base['dp_full']['dp_value'], base['dp_filtered']['dp_value']
    row = {'kind': 'train', 'entry': tail, 'seed': seed, 'counter_mode': mode, 'episodes': episodes, 'hp': hp}
    with membership_index.fast_membership(), legal_cache.fast_legal_actions():
        env, d_star = make_env(entry)
        wrapped = ft.FastTrainEnv(env)
        t0 = time.perf_counter()
        q, tel = qc.train(wrapped, seed, hp, episodes, counter_mode=mode)
        row['train_wall_seconds'] = time.perf_counter() - t0
        data = pickle.dumps(q, protocol=4)
        (Path(scratch) / 'q').mkdir(parents=True, exist_ok=True)
        (Path(scratch) / 'q' / f'{tail}_s{seed}_{mode}.pkl').write_bytes(data)
        stored = next((r for r in read_lines(C5_ROWS) if r['entry'] == entry and r['seed'] == seed), None)
        row.update({'d_star': d_star, 'q_sha256': sha(data), 'q_bytes': len(data),
                    'stored_c5_sha256': stored['artifacts']['q_table']['sha256'] if stored else None,
                    'stored_c5_return': stored['return'] if stored else None,
                    'stored_c5_training_seconds': stored['training_seconds'] if stored else None,
                    'telemetry': {k: v for k, v in tel.items() if not isinstance(v, (dict, list)) or k == 'episode_end_reasons'},
                    'success_rate_last_1000': sum(tel['episode_successes'][-1000:]) / 1000})
        row['reproduces_stored_c5'] = row['q_sha256'] == row['stored_c5_sha256'] if mode == 'c5_shared' and stored else None
        counter = {'fallback_states': set()}
        t0 = time.perf_counter()
        try:
            v, g, n = rx.evaluate(env, pilot.q_chooser(env, q, counter), deadline=t0 + EVAL_LIMIT)
            row.update({'status': 'complete', 'return': v, 'goal_probability': g, 'expected_actions': n,
                        'fallback_states': len(counter['fallback_states'])})
        except rx.Timeout as error:
            row.update({'status': 'inconclusive', 'reason': f'exact evaluation timeout: {error}'})
        row['evaluation_seconds'] = time.perf_counter() - t0
        dp = pickle.loads((R4_DIR / 'artifacts' / f'dp_filtered_{tail}.pkl').read_bytes())  # after training: coverage only
        decision = [k for k, r in dp.items() if r['values']]
        pairs = sum(len(dp[k]['values']) for k in decision)
        trials = tel['action_trials']
        row['state_coverage'] = sum(1 for k in decision if k in q) / len(decision)
        row['state_action_coverage'] = sum(1 for k in decision for a in dp[k]['values'] if (k, a) in trials) / pairs
        row['decision_states_dp_filtered'] = len(decision)
        row.update({'dp_full': dp_full, 'dp_filtered': dp_filtered,
                    'violation_q_above_dp': row.get('return') is not None and row['return'] > dp_full + TOL,
                    'identity_error': abs(100.0 * row['goal_probability'] - row['expected_actions'] - row['return'])
                    if row.get('return') is not None else None,
                    'peak_working_set_mib': peak_memory_mib()})
    emit(scratch, f'train_{tail}_s{seed}_{mode}.json', row)
    print(json.dumps({k: row.get(k) for k in ('entry', 'seed', 'counter_mode', 'status', 'return', 'reproduces_stored_c5')}))


def opp_worker(tail, scratch):
    from rladpath.env import legal_cache, membership_index
    from rladpath.env import reward_reference_exact as rx
    from rladpath.env import reward_reference_fast_eval as fe
    from rladpath.experiment_v2 import static_baselines as sbl
    sys.setrecursionlimit(10_000)
    entry = full_entry(tail)
    base = r4_baselines(entry)
    row = {'kind': 'opp', 'entry': tail, 'status': 'complete', 'dp_full': base['dp_full']['dp_value'],
           'dp_filtered': base['dp_filtered']['dp_value'],
           'random_in_filter': {k: base['random_in_filter'][k] for k in ('return', 'goal_probability', 'expected_actions')},
           'random_unfiltered': {k: base['random_unfiltered'][k] for k in ('return', 'goal_probability', 'expected_actions')}}
    with membership_index.fast_membership(), legal_cache.fast_legal_actions():
        env, _ = make_env(entry)
        deadline = lambda: time.perf_counter() + EVAL_LIMIT  # noqa: E731
        try:
            for name, weight in (('static_hop', sbl.hop_weight), ('static_weighted', sbl.probability_weight(env))):
                t0 = time.perf_counter()
                path = sbl.plan_static_path(env, weight, deadline=deadline())
                plan_s = time.perf_counter() - t0
                row[name] = {'path_length': len(path) if path else None, 'plan_seconds': plan_s}
                for rule in ('stop', 'smallest_id'):
                    v, g, n = sbl.static_path_evaluate(env, path, deadline=deadline(), on_break=rule)
                    row[name][rule] = {'return': v, 'goal_probability': g, 'expected_actions': n}
            v, g, n = rx.evaluate(env, sbl.greedy_chooser(env, fe.FastGoalFilter(env)), deadline=deadline())
            row['greedy'] = {'return': v, 'goal_probability': g, 'expected_actions': n}
        except rx.Timeout as error:
            row.update({'status': 'inconclusive', 'reason': str(error)})
    problems = []
    for name in ('static_hop', 'static_weighted'):
        if name in row and row[name]['smallest_id']['return'] > row['dp_full'] + TOL:
            problems.append(f'{name} smallest_id above DP_full')
    if 'greedy' in row and row['greedy']['return'] > row['dp_full'] + TOL:
        problems.append('greedy above DP_full')
    row['problems'] = problems
    emit(scratch, f'opp_{tail}.json', row)
    print(json.dumps({'entry': tail, 'status': row['status'], 'problems': problems}))


MIN_CORPUS = 3  # fewer common states than this -> the lookup comparison is inconclusive (no ratio is reported)
CORPUS_EPISODES = 1000


def static_corpus(env, path, tail, episodes=CORPUS_EPISODES):
    """Common decision-state corpus along the stored static path, independent of any timing.

    Fixed common-random-number episodes `random.Random(f'corpus:{tail}:{k}')` follow `path` from the initial state with the exact
    outcome function (retry a failed retryable action, stop on a non-retryable failure, an illegal next action, the goal or the
    end of the path). Every visited (canonical decision key, path index) is kept once, in first-visit order, with its state; only
    states where BOTH policies take a valid input are kept: some legal action (Q chooser) and the path action legal there (stored
    path follower). Returns (corpus, break_episodes); corpus items are {'key', 'index', 'state'}.
    """
    from rladpath.env import reward_reference_exact as rx
    seen, corpus, breaks = set(), [], 0
    for k in range(episodes):
        rng = random.Random(f'corpus:{tail}:{k}')
        state, i = env.initial_state(), 0
        while True:
            legal = env.legal_actions(state)
            if env.is_goal(state) or not legal or i >= len(path) or path[i] not in legal:
                breaks += bool(legal) and not env.is_goal(state)
                break
            key = env.decision_key(state)
            if (key, i) not in seen:
                seen.add((key, i))
                corpus.append({'key': key, 'index': i, 'state': state})
            a = path[i]
            success = rng.random() < env.get_action_params(a).success_probability
            nxt, _, done, _ = rx.outcome(env, state, a, success)
            if done:
                break
            if success:
                i += 1
            elif not env.get_action_params(a).retryable:
                breaks += bool(env.legal_actions(nxt))
                break
            state = nxt
    return corpus, breaks


def path_follower(env, path):
    """Stored-path decision on a corpus item input (state, path index): the path action when legal there, else None."""
    def follow(item):
        state, i = item
        return path[i] if i < len(path) and path[i] in env.legal_actions(state) else None
    return follow


def time_same_corpus(env, corpus, choose_q, follow, clear, clock=time.perf_counter_ns, rounds=3, warm_repeats=20):
    """Cold and warm lookup time of the Q chooser and the stored-path follower on the SAME corpus items, in the same order.

    Cold: caches cleared before every single call. Warm: one priming pass, then a batch mean per item. Rounds alternate which policy
    goes first. Medians over every (round, item) sample. Planning time is never inside these numbers.
    """
    from rladpath.experiment_v2 import speed_bench as sb
    policies = {'q': (choose_q, lambda c: c['state']), 'stored_path': (follow, lambda c: (c['state'], c['index']))}
    samples = {f'{p}_{m}': [] for p in policies for m in ('cold', 'warm')}
    for r in range(rounds):
        for name in (('q', 'stored_path') if r % 2 == 0 else ('stored_path', 'q')):
            fn, arg = policies[name]
            for c in corpus:
                clear()
                samples[f'{name}_cold'].append(sb.time_single(fn, arg(c), clock)[0])
            for c in corpus:
                fn(arg(c))
            samples[f'{name}_warm'].extend(sb.time_batch(fn, arg(c), warm_repeats, clock) for c in corpus)
    return {f'{k}_ns': statistics.median(v) for k, v in samples.items()}


def c5_seed1_table(tail):
    """The stored r5 C5 seed-1 Q-table bytes (read-only), checked against the sha256 in the C5 rows."""
    entry = full_entry(tail)
    stored = next(r for r in read_lines(C5_ROWS) if r['entry'] == entry and r['seed'] == 1)['artifacts']['q_table']
    data = (ROOT / stored['path'].replace('\\', '/')).read_bytes()
    if sha(data) != stored['sha256']:
        raise SystemExit(f'refused: C5 table {tail} seed 1 does not match its recorded sha256')
    return data, stored['sha256']


def lat_worker(tail, session, scratch):
    """Serial timing. Q policy = greedy over the stored C5 seed-1 table; static = fewest-steps Dijkstra path, planned once.
    Q lookup and stored-path lookup are timed on one common corpus of states along the static path (static_corpus)."""
    from rladpath.env import legal_cache, membership_index
    from rladpath.env import reward_reference_exact as rx
    from rladpath.experiment_v2 import pilot_v22 as pilot
    from rladpath.experiment_v2 import speed_bench as sb
    from rladpath.experiment_v2 import static_baselines as sbl
    sys.setrecursionlimit(10_000)
    entry = full_entry(tail)
    q_bytes, q_sha = c5_seed1_table(tail)
    q = pickle.loads(q_bytes)
    row = {'kind': 'lat', 'entry': tail, 'session': session, 'q_table_sha256': q_sha}
    clock = time.perf_counter_ns
    with membership_index.fast_membership(), legal_cache.fast_legal_actions():
        env, _ = make_env(entry)
        choose_q = pilot.q_chooser(env, q)
        sb.clear_env_caches(env)
        t0 = clock()
        path = sbl.plan_static_path(env, sbl.hop_weight)
        row['dijkstra_plan_cold_ns'] = clock() - t0
        t0 = clock()
        sbl.plan_static_path(env, sbl.hop_weight)
        row['dijkstra_plan_warm_ns'] = clock() - t0

        corpus, breaks = static_corpus(env, path, tail)
        keys = [repr((c['key'], c['index'])) for c in corpus]
        row.update({'corpus_episodes': CORPUS_EPISODES, 'static_break_episodes': breaks, 'corpus_states': len(corpus),
                    'corpus_sha256': sha('\n'.join(keys).encode('utf-8')), 'path_length': len(path)})
        if len(corpus) < MIN_CORPUS:
            row['lookup_status'] = 'inconclusive'
        else:
            row['lookup_status'] = 'complete'
            timed = time_same_corpus(env, corpus, choose_q, path_follower(env, path), lambda: sb.clear_env_caches(env), clock)
            row.update({'q_decision_cold_ns': timed['q_cold_ns'], 'q_decision_warm_ns': timed['q_warm_ns'],
                        'stored_path_decision_cold_ns': timed['stored_path_cold_ns'],
                        'stored_path_decision_warm_ns': timed['stored_path_warm_ns']})

        # end-to-end first decision, cold caches: Q = unpickle the stored table + decide; Dijkstra = plan + decide
        s0 = env.initial_state()
        e2e_q, e2e_d = [], []
        for _ in range(5):
            sb.clear_env_caches(env)
            t0 = clock()
            table = pickle.loads(q_bytes)
            pilot.q_chooser(env, table)(s0)
            e2e_q.append(clock() - t0)
            del table
            sb.clear_env_caches(env)
            t0 = clock()
            p = sbl.plan_static_path(env, sbl.hop_weight)
            _ = p[0] if p and p[0] in env.legal_actions(s0) else None
            e2e_d.append(clock() - t0)
        row['q_end_to_end_ns'] = statistics.median(e2e_q)
        row['dijkstra_end_to_end_ns'] = statistics.median(e2e_d)

        # incremental peak Python allocation (tracemalloc), cold caches, same 200 episodes
        def peak(fn):
            sb.clear_env_caches(env)
            tracemalloc.start()
            fn()
            _, top = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            return top

        def run_q():
            table = pickle.loads(q_bytes)
            ch = pilot.q_chooser(env, table)
            for k in range(200):
                sb.simulate(env, ch, random.Random(f'mem:{tail}:{k}'))

        def run_d():
            p = sbl.plan_static_path(env, sbl.hop_weight)
            for k in range(200):
                state, i, rng = env.initial_state(), 0, random.Random(f'mem:{tail}:{k}')
                while i < len(p) and p[i] in env.legal_actions(state):
                    success = rng.random() < env.get_action_params(p[i]).success_probability
                    state, _, done, _ = rx.outcome(env, state, p[i], success)
                    if done:
                        break
                    i += success
        row['q_peak_alloc_bytes'] = peak(run_q)
        row['dijkstra_peak_alloc_bytes'] = peak(run_d)
        row['q_artifact_bytes'] = len(q_bytes)
        row['path_artifact_bytes'] = len(pickle.dumps(path, protocol=4))
    emit(scratch, f'lat_{tail}_{session}.json', row)
    print(json.dumps({'entry': tail, 'session': session, 'corpus_states': row['corpus_states'], 'q_cold': row.get('q_decision_cold_ns'),
                      'plan_cold': row['dijkstra_plan_cold_ns']}))


# ---- UCB pilot (plan configs/ucb_pilot_v1.yaml) -----------------------------------------------------------------------------
UCB_PLAN = ROOT / 'configs/ucb_pilot_v1.yaml'


def ucb_plan():
    data = UCB_PLAN.read_bytes()
    return yaml.safe_load(data.decode('utf-8')), sha(data)


def bottleneck_diagnostic(env, q, trials, dp):
    """AFTER training only. The bottleneck = the decision state with the most DP_filtered actions on the DP-optimal nominal path
    (every action succeeds; earliest on ties). Reports whether the final greedy-Q choice there is DP-optimal (DP value within
    TOL of the best), the trials / Q estimate of the DP-best action and the true (DP) value of the chosen action."""
    from rladpath.env import reward_reference_exact as rx
    from rladpath.experiment_v2 import pilot_v22 as pilot
    state, best_state, best_n, step, best_step = env.initial_state(), None, -1, 0, None
    for step in range(env.max_steps):
        key = env.decision_key(state)
        record = dp.get(key)
        if env.is_goal(state) or not record or not record['values']:
            break
        if len(record['values']) > best_n:
            best_state, best_n, best_step = state, len(record['values']), step
        nxt, _, done, _ = rx.outcome(env, state, record['best'], True)
        if done:
            break
        state = nxt
    key = env.decision_key(best_state)
    values = dp[key]['values']
    top = max(values.values())
    optimal = sorted(a for a, v in values.items() if v >= top - TOL)
    choice = pilot.q_chooser(env, q)(best_state)
    row_q = q.get(key, {})
    best = dp[key]['best']
    return {'bottleneck_step': best_step, 'bottleneck_dp_actions': best_n, 'bottleneck_legal_actions': len(env.legal_actions(best_state)),
            'bottleneck_dp_value': top, 'optimal_actions': len(optimal), 'chosen_is_optimal': choice in optimal,
            'chosen_true_value': values.get(choice), 'chosen_q': row_q.get(choice), 'dp_best_q': row_q.get(best),
            'dp_best_trials': trials.get((key, best), 0), 'optimal_trials': sum(trials.get((key, a), 0) for a in optimal),
            'bottleneck_state_trials': sum(trials.get((key, a), 0) for a in values),
            'bottleneck_untried_actions': sum(trials.get((key, a), 0) == 0 for a in values)}


def ucb_worker(config, tail, seed, scratch):
    """Train one UCB run of the locked plan, evaluate it exactly (greedy Q, no bonus), then diagnose against DP (post hoc)."""
    from r3_build_graph import peak_memory_mib
    from rladpath.env import legal_cache, membership_index
    from rladpath.env import reward_reference_exact as rx
    from rladpath.env import reward_reference_fast_train as ft
    from rladpath.experiment_v2 import pilot_v22 as pilot
    from rladpath.training import q_trainer_ucb as qu
    sys.setrecursionlimit(10_000)
    plan, plan_sha = ucb_plan()
    if seed in range(101, 106) or seed not in plan['seeds']:
        raise SystemExit('refused: seed outside the locked plan (or a report seed 101-105)')
    if tail not in plan['entries'] or config not in plan['configs']:
        raise SystemExit('refused: entry / config outside the locked plan')
    trainer_sha = sha(Path(qu.__file__).read_bytes())
    if trainer_sha != plan['locked_files']['src/rladpath/training/q_trainer_ucb.py']:
        raise SystemExit('refused: trainer source differs from the locked plan')
    dataset = ROOT / plan['dataset']['path']
    if sha(dataset.read_bytes()) != plan['dataset']['sha256']:
        raise SystemExit('refused: dataset differs from the locked plan')
    entry = full_entry(tail)
    shared = plan['shared_hyper_parameters']
    hp = {**shared, 'beta': plan['configs'][config]['beta']}
    episodes = plan['configs'][config]['episodes']
    base = r4_baselines(entry)
    dp_full = base['dp_full']['dp_value']
    row = {'kind': 'ucb', 'config': config, 'entry': tail, 'seed': seed, 'episodes': episodes, 'hp': hp, 'plan_sha256': plan_sha,
           'trainer_version': qu.TRAINER_VERSION, 'trainer_sha256': trainer_sha, 'dataset_sha256': plan['dataset']['sha256'],
           'evaluator': 'reward_reference_exact.evaluate + pilot_v22.q_chooser (greedy Q, no bonus), unfiltered env'}
    with membership_index.fast_membership(), legal_cache.fast_legal_actions():
        env, d_star = make_env(entry)
        t0 = time.perf_counter()
        q, tel = qu.train(ft.FastTrainEnv(env), seed, hp, episodes)
        row['train_wall_seconds'] = time.perf_counter() - t0
        data = pickle.dumps(q, protocol=4)  # hashed in memory only, never written
        row.update({'d_star': d_star, 'horizon': d_star + 1, 'q_sha256': sha(data), 'q_bytes': len(data),
                    'telemetry': {k: v for k, v in tel.items() if not isinstance(v, (dict, list)) or k == 'episode_end_reasons'},
                    'success_rate_last_1000': sum(tel['episode_successes'][-1000:]) / 1000})
        counter = {'fallback_states': set()}
        t0 = time.perf_counter()
        try:
            v, g, n = rx.evaluate(env, pilot.q_chooser(env, q, counter), deadline=t0 + plan['evaluation']['timeout_seconds'])
            row.update({'status': 'complete', 'return': v, 'goal_probability': g, 'expected_actions': n,
                        'fallback_states': len(counter['fallback_states'])})
        except rx.Timeout as error:
            row.update({'status': 'inconclusive', 'reason': f'exact evaluation timeout: {error}'})
        row['evaluation_seconds'] = time.perf_counter() - t0
        dp = pickle.loads((R4_DIR / 'artifacts' / f'dp_filtered_{tail}.pkl').read_bytes())  # after training and evaluation only
        row['diagnostic'] = bottleneck_diagnostic(env, q, tel['action_trials'], dp)
        t = row['telemetry']
        row['invariants'] = {
            'q_not_above_dp_full': row.get('return') is None or row['return'] <= dp_full + TOL,
            'identity': row.get('return') is None or abs(100.0 * row['goal_probability'] - row['expected_actions'] - row['return']) < TOL,
            'steps_equal_trials': t['environment_steps'] == t['action_trials_total'] == t['state_visits_total'],
            'updates_add_up': t['total_q_updates'] == t['online_q_updates'] + t['replay_q_updates'],
            'replay_equals_steps': t['replay_q_updates'] == t['environment_steps'],
            'episodes_complete': t['episodes_completed'] == episodes}
        row.update({'dp_full': dp_full, 'dp_filtered': base['dp_filtered']['dp_value'], 'peak_working_set_mib': peak_memory_mib()})
    emit(scratch, f'ucb_{config}_{tail}_s{seed}.json', row)
    print(json.dumps({k: row.get(k) for k in ('config', 'entry', 'seed', 'status', 'return', 'train_wall_seconds')}))


def c5diag_worker(tail, seed, scratch):
    """The same post-hoc bottleneck diagnostic on the STORED C5 table and trial counts (read-only, nothing retrained)."""
    from rladpath.env import legal_cache, membership_index
    sys.setrecursionlimit(10_000)
    entry = full_entry(tail)
    stored = next(r for r in read_lines(C5_ROWS) if r['entry'] == entry and r['seed'] == seed)
    data = (ROOT / stored['artifacts']['q_table']['path'].replace('\\', '/')).read_bytes()
    if sha(data) != stored['artifacts']['q_table']['sha256']:
        raise SystemExit('refused: stored C5 table does not match its sha256')
    q = pickle.loads(data)
    tried = pickle.loads((C5_ROWS.parent / 'artifacts' / f'tried_{tail}_seed{seed}.pkl').read_bytes())
    with membership_index.fast_membership(), legal_cache.fast_legal_actions():
        env, _ = make_env(entry)
        dp = pickle.loads((R4_DIR / 'artifacts' / f'dp_filtered_{tail}.pkl').read_bytes())
        diag = bottleneck_diagnostic(env, q, tried, dp)
    row = {'kind': 'c5diag', 'entry': tail, 'seed': seed, 'q_sha256': stored['artifacts']['q_table']['sha256'],
           'return': stored['return'], 'goal_probability': stored['goal_probability'],
           'expected_actions': 100.0 * stored['goal_probability'] - stored['return'], 'training_seconds': stored['training_seconds'],
           'diagnostic': diag}
    emit(scratch, f'c5diag_{tail}_s{seed}.json', row)
    print(json.dumps({'entry': tail, 'seed': seed, 'chosen_is_optimal': diag['chosen_is_optimal']}))


def ucb_selection(scratch):
    """The locked selection rule of configs/ucb_pilot_v1.yaml applied to the pilot rows (C5 = the stored runs, same task + seed)."""
    plan, plan_sha = ucb_plan()
    rows = [json.loads(p.read_text(encoding='utf-8')) for p in sorted((Path(scratch) / 'rows').glob('*.json'))]
    c5 = {(r['entry'], r['seed']): r for r in rows if r['kind'] == 'c5diag'}
    keys = [(e, s) for e in plan['entries'] for s in plan['seeds']]
    mean = statistics.fmean
    out = {'plan_sha256': plan_sha, 'configs': {}}
    for config in plan['configs']:
        by = {(r['entry'], r['seed']): r for r in rows if r['kind'] == 'ucb' and r['config'] == config}
        done = [k for k in keys if k in by and by[k]['status'] == 'complete']
        c = {'1_all_runs_complete': len(done) == len(keys) and all(k in c5 for k in keys),
             '2_no_run_above_dp_full': all(r['invariants']['q_not_above_dp_full'] for r in by.values()) and len(by) == len(keys)}
        stats = {'runs': len(by), 'complete': len(done)}
        if c['1_all_runs_complete']:
            dp = {k: by[k]['dp_full'] for k in keys}
            u_ret, c_ret = mean(by[k]['return'] for k in keys), mean(c5[k]['return'] for k in keys)
            task_delta = {e: mean(by[(e, s)]['return'] for s in plan['seeds']) - mean(c5[(e, s)]['return'] for s in plan['seeds'])
                          for e in plan['entries']}
            u_gap, c_gap = mean(dp[k] - by[k]['return'] for k in keys), mean(dp[k] - c5[k]['return'] for k in keys)
            u_time, c_time = mean(by[k]['train_wall_seconds'] for k in keys), mean(c5[k]['training_seconds'] for k in keys)
            optimal = sum(by[k]['diagnostic']['chosen_is_optimal'] for k in keys)
            seed_sd = mean(statistics.stdev(by[(e, s)]['return'] for s in plan['seeds']) for e in plan['entries'])
            stats.update({'mean_return': u_ret, 'c5_mean_return': c_ret, 'mean_gain_vs_c5': u_ret - c_ret, 'task_delta_vs_c5': task_delta,
                          'mean_dp_gap': u_gap, 'c5_mean_dp_gap': c_gap, 'mean_train_seconds': u_time, 'c5_mean_train_seconds': c_time,
                          'optimal_at_bottleneck': optimal, 'mean_expected_actions': mean(by[k]['expected_actions'] for k in keys),
                          'mean_goal_probability': mean(by[k]['goal_probability'] for k in keys), 'seed_sd': seed_sd})
            c.update({'3_mean_gain_at_least_1': u_ret - c_ret >= plan['selection']['min_mean_gain'],
                      '4_no_task_worse_than_1': all(d >= -plan['selection']['max_task_loss'] for d in task_delta.values()),
                      '5_optimal_at_bottleneck_4_of_6': optimal >= plan['selection']['min_optimal_runs'],
                      '6_mean_expected_actions_below_4': stats['mean_expected_actions'] < plan['selection']['max_mean_expected_actions'],
                      '7_dp_gap_decreases': u_gap < c_gap,
                      '8_train_time_at_most_3x_c5': u_time <= plan['selection']['max_train_time_ratio'] * c_time})
        else:
            c.update({k: False for k in ('3_mean_gain_at_least_1', '4_no_task_worse_than_1', '5_optimal_at_bottleneck_4_of_6',
                                         '6_mean_expected_actions_below_4', '7_dp_gap_decreases', '8_train_time_at_most_3x_c5')})
        c['9_no_invariant_or_provenance_violation'] = len(by) == len(keys) and all(
            all(r['invariants'].values()) and r['plan_sha256'] == plan_sha
            and r['trainer_sha256'] == plan['locked_files']['src/rladpath/training/q_trainer_ucb.py']
            and r['dataset_sha256'] == plan['dataset']['sha256'] for r in by.values())
        c['10_evaluated_greedy_q_without_bonus'] = len(by) == len(keys) and all('q_chooser' in r['evaluator'] for r in by.values())
        out['configs'][config] = {'criteria': c, 'passed': all(c.values()), 'stats': stats}
    passed = [k for k, v in out['configs'].items() if v['passed']]
    if not passed:
        out['decision'] = 'PILOT_FAIL_BOTH'
    else:
        s = {k: out['configs'][k]['stats'] for k in passed}
        top = max(s[k]['mean_return'] for k in passed)
        pool = [k for k in passed if top - s[k]['mean_return'] <= plan['selection']['return_tie']]
        for key in ('mean_dp_gap', 'seed_sd', 'mean_train_seconds'):  # tie-breaks in the locked order, lower wins
            low = min(s[k][key] for k in pool)
            pool = [k for k in pool if s[k][key] == low]
        out['decision'] = f'PILOT_PASS_{sorted(pool)[0]}'
    return out


# ---- episode-budget pilot (plan configs/episode_budget_pilot_v1.yaml) -------------------------------------------------------
# Question this answers: at the ~2,350-action bottleneck state, DP's best action was sampled only 0-5 times in 50,000 C5
# episodes. Does training the SAME C5 hyperparameters (q_trainer_counted, counter_mode 'c5_shared') for more episodes raise that
# sample count and close the gap to Dijkstra, or is the branching factor itself the obstacle regardless of budget?
BUDGET_PLAN = ROOT / 'configs/episode_budget_pilot_v1.yaml'


def budget_plan():
    data = BUDGET_PLAN.read_bytes()
    return yaml.safe_load(data.decode('utf-8')), sha(data)


def budget_worker(budget, tail, seed, scratch):
    """One run of the locked episode-budget pilot: identical C5 hyperparameters, only the episode count scaled up."""
    from r3_build_graph import peak_memory_mib
    from rladpath.env import legal_cache, membership_index
    from rladpath.env import reward_reference_exact as rx
    from rladpath.env import reward_reference_fast_train as ft
    from rladpath.experiment_v2 import pilot_v22 as pilot
    from rladpath.training import q_trainer_counted as qc
    sys.setrecursionlimit(10_000)
    plan, plan_sha = budget_plan()
    if seed in range(101, 106) or seed not in plan['seeds']:
        raise SystemExit('refused: seed outside the locked plan (or a report seed 101-105)')
    if tail not in plan['entries'] or budget not in plan['budgets']:
        raise SystemExit('refused: entry / budget outside the locked plan')
    trainer_sha = sha(Path(qc.__file__).read_bytes())
    if trainer_sha != plan['locked_files']['src/rladpath/training/q_trainer_counted.py']:
        raise SystemExit('refused: trainer source differs from the locked plan')
    dataset = ROOT / plan['dataset']['path']
    if sha(dataset.read_bytes()) != plan['dataset']['sha256']:
        raise SystemExit('refused: dataset differs from the locked plan')
    hp_live, episodes_c5_live = c5_hp()
    if hp_live != plan['hyper_parameters'] or episodes_c5_live != plan['c5_base_episodes']:
        raise SystemExit('refused: the live C5 config differs from the one locked in the plan')
    entry = full_entry(tail)
    episodes = plan['budgets'][budget]['episodes']
    base = r4_baselines(entry)
    dp_full = base['dp_full']['dp_value']
    row = {'kind': 'budget', 'budget': budget, 'entry': tail, 'seed': seed, 'episodes': episodes, 'hp': hp_live,
           'plan_sha256': plan_sha, 'trainer_version': qc.TRAINER_VERSION, 'trainer_sha256': trainer_sha,
           'dataset_sha256': plan['dataset']['sha256'],
           'evaluator': 'reward_reference_exact.evaluate + pilot_v22.q_chooser (greedy Q), unfiltered env'}
    with membership_index.fast_membership(), legal_cache.fast_legal_actions():
        env, d_star = make_env(entry)
        t0 = time.perf_counter()
        q, tel = qc.train(ft.FastTrainEnv(env), seed, hp_live, episodes, counter_mode='c5_shared')
        row['train_wall_seconds'] = time.perf_counter() - t0
        data = pickle.dumps(q, protocol=4)  # hashed in memory only, never written
        row.update({'d_star': d_star, 'horizon': d_star + 1, 'q_sha256': sha(data), 'q_bytes': len(data),
                    'telemetry': {k: v for k, v in tel.items() if not isinstance(v, (dict, list)) or k == 'episode_end_reasons'},
                    'success_rate_last_1000': sum(tel['episode_successes'][-1000:]) / 1000})
        counter = {'fallback_states': set()}
        t0 = time.perf_counter()
        try:
            v, g, n = rx.evaluate(env, pilot.q_chooser(env, q, counter), deadline=t0 + plan['evaluation']['timeout_seconds'])
            row.update({'status': 'complete', 'return': v, 'goal_probability': g, 'expected_actions': n,
                        'fallback_states': len(counter['fallback_states'])})
        except rx.Timeout as error:
            row.update({'status': 'inconclusive', 'reason': f'exact evaluation timeout: {error}'})
        row['evaluation_seconds'] = time.perf_counter() - t0
        dp = pickle.loads((R4_DIR / 'artifacts' / f'dp_filtered_{tail}.pkl').read_bytes())  # after training and evaluation only
        row['diagnostic'] = bottleneck_diagnostic(env, q, tel['action_trials'], dp)
        t = row['telemetry']
        row['invariants'] = {
            'q_not_above_dp_full': row.get('return') is None or row['return'] <= dp_full + TOL,
            'identity': row.get('return') is None or abs(100.0 * row['goal_probability'] - row['expected_actions'] - row['return']) < TOL,
            'steps_equal_trials': t['environment_steps'] == t['action_trials_total'] == t['state_visits_total'],
            'updates_add_up': t['total_q_updates'] == t['online_q_updates'] + t['replay_q_updates'],
            'replay_equals_steps': t['replay_q_updates'] == t['environment_steps'],
            'episodes_complete': t['episodes_completed'] == episodes}
        row.update({'dp_full': dp_full, 'dp_filtered': base['dp_filtered']['dp_value'], 'peak_working_set_mib': peak_memory_mib()})
    emit(scratch, f'budget_{budget}_{tail}_s{seed}.json', row)
    print(json.dumps({k: row.get(k) for k in ('budget', 'entry', 'seed', 'status', 'return', 'train_wall_seconds')}))


def _budget_stats(by, keys, opp):
    mean = statistics.fmean
    return {'runs': len(by), 'complete': sum(by[k]['status'] == 'complete' for k in keys if k in by),
            'mean_return': mean(by[k]['return'] for k in keys),
            'mean_dp_gap': mean(by[k]['dp_full'] - by[k]['return'] for k in keys),
            'mean_dijkstra_gap': mean(opp[k[0]]['static_hop']['stop']['return'] - by[k]['return'] for k in keys),
            'mean_train_seconds': mean(by[k]['train_wall_seconds'] for k in keys),
            'mean_dp_best_trials': mean(by[k]['diagnostic']['dp_best_trials'] for k in keys),
            'mean_bottleneck_state_trials': mean(by[k]['diagnostic']['bottleneck_state_trials'] for k in keys),
            'optimal_at_bottleneck': sum(by[k]['diagnostic']['chosen_is_optimal'] for k in keys)}


def decide_budget_outcome(plan, c5_gap, budgets):
    """Evaluated in this fixed order (locked before any run). c5_gap = C5's mean_dijkstra_gap (baseline)."""
    order = plan['budget_order']
    if not all(budgets.get(b, {}).get('invariants_ok') for b in order):
        return 'BUDGET_INCONCLUSIVE'
    rets = [budgets[b]['stats']['mean_return'] for b in order]
    monotonic = all(rets[i] <= rets[i + 1] + 1e-9 for i in range(len(rets) - 1))
    last_gap = budgets[order[-1]]['stats']['mean_dijkstra_gap']
    if monotonic and last_gap <= plan['decision']['close_gap_margin']:
        return 'BUDGET_CLOSES_GAP'
    if monotonic and c5_gap > 0 and last_gap <= plan['decision']['partial_fraction'] * c5_gap:
        return 'BUDGET_PARTIAL_IMPROVEMENT'
    return 'BUDGET_INSUFFICIENT'


def budget_selection(scratch):
    """The locked decision rule of configs/episode_budget_pilot_v1.yaml. c5diag and opp rows must already be in `scratch`."""
    plan, plan_sha = budget_plan()
    rows = [json.loads(p.read_text(encoding='utf-8')) for p in sorted((Path(scratch) / 'rows').glob('*.json'))]
    c5 = {(r['entry'], r['seed']): r for r in rows if r['kind'] == 'c5diag'}
    opp = {r['entry']: r for r in rows if r['kind'] == 'opp'}
    keys = [(e, s) for e in plan['entries'] for s in plan['seeds']]
    mean = statistics.fmean
    out = {'plan_sha256': plan_sha, 'budgets': {}}
    present = all(k in c5 for k in keys) and all(e in opp for e in plan['entries'])
    out['reference_present'] = present
    if present:
        out['c5_baseline'] = {
            'mean_return': mean(c5[k]['return'] for k in keys),
            'mean_dp_gap': mean(opp[k[0]]['dp_full'] - c5[k]['return'] for k in keys),
            'mean_dijkstra_gap': mean(opp[k[0]]['static_hop']['stop']['return'] - c5[k]['return'] for k in keys),
            'mean_train_seconds': mean(c5[k]['training_seconds'] for k in keys),
            'mean_dp_best_trials': mean(c5[k]['diagnostic']['dp_best_trials'] for k in keys),
            'mean_bottleneck_state_trials': mean(c5[k]['diagnostic']['bottleneck_state_trials'] for k in keys),
            'optimal_at_bottleneck': sum(c5[k]['diagnostic']['chosen_is_optimal'] for k in keys)}
    for budget in plan['budgets']:
        by = {(r['entry'], r['seed']): r for r in rows if r['kind'] == 'budget' and r['budget'] == budget}
        complete_ok = present and len(by) == len(keys) and all(by.get(k, {}).get('status') == 'complete' for k in keys)
        invariants_ok = complete_ok and all(
            all(r['invariants'].values()) and r['plan_sha256'] == plan_sha
            and r['trainer_sha256'] == plan['locked_files']['src/rladpath/training/q_trainer_counted.py']
            and r['dataset_sha256'] == plan['dataset']['sha256'] for r in by.values())
        entry_out = {'complete_ok': complete_ok, 'invariants_ok': invariants_ok}
        if complete_ok:
            entry_out['stats'] = _budget_stats(by, keys, opp)
        out['budgets'][budget] = entry_out
    out['decision'] = (decide_budget_outcome(plan, out['c5_baseline']['mean_dijkstra_gap'], out['budgets'])
                       if present else 'BUDGET_INCONCLUSIVE')
    return out


# ---- budget_v1 generalization pilot (plan configs/budget_v1_generalization_pilot_v1.yaml) -----------------------------------
# Question: budget_v1 (B1, the config ADOPTED in configs/reward_reference_v1_budget_v1_freeze.yaml) was validated only on
# entries 1026 and 1039. Does the same win over C5 / Dijkstra generalize to the other 13 development entries, using the
# EXACT adopted config (no retuning), or was the earlier result specific to those two tasks?
GEN_PLAN = ROOT / 'configs/budget_v1_generalization_pilot_v1.yaml'


def gen_plan():
    data = GEN_PLAN.read_bytes()
    return yaml.safe_load(data.decode('utf-8')), sha(data)


def gen_worker(tail, seed, scratch):
    """One run of the locked generalization pilot: the ADOPTED budget_v1 config (no retuning), on one of the 13 new entries."""
    from r3_build_graph import peak_memory_mib
    from rladpath.env import legal_cache, membership_index
    from rladpath.env import reward_reference_exact as rx
    from rladpath.env import reward_reference_fast_train as ft
    from rladpath.experiment_v2 import pilot_v22 as pilot
    from rladpath.training import q_trainer_counted as qc
    sys.setrecursionlimit(10_000)
    plan, plan_sha = gen_plan()
    if seed in range(101, 106) or seed not in plan['seeds']:
        raise SystemExit('refused: seed outside the locked plan (or a report seed 101-105)')
    if tail not in plan['entries']:
        raise SystemExit('refused: entry outside the locked plan')
    trainer_sha = sha(Path(qc.__file__).read_bytes())
    if trainer_sha != plan['locked_files']['src/rladpath/training/q_trainer_counted.py']:
        raise SystemExit('refused: trainer source differs from the locked plan')
    dataset = ROOT / plan['dataset']['path']
    if sha(dataset.read_bytes()) != plan['dataset']['sha256']:
        raise SystemExit('refused: dataset differs from the locked plan')
    budget_v1_sha = sha(BUDGET_V1_FREEZE.read_bytes())
    if budget_v1_sha != plan['budget_v1_freeze_sha256']:
        raise SystemExit('refused: the adopted budget_v1 freeze differs from the one locked in this plan')
    hp_live, episodes_live = budget_v1_hp()
    if hp_live != plan['hyper_parameters'] or episodes_live != plan['episodes']:
        raise SystemExit('refused: the live budget_v1 config differs from the one locked in the plan')
    entry = full_entry(tail)
    base = r4_baselines(entry)
    dp_full = base['dp_full']['dp_value']
    row = {'kind': 'gen', 'entry': tail, 'seed': seed, 'episodes': episodes_live, 'hp': hp_live, 'plan_sha256': plan_sha,
           'trainer_version': qc.TRAINER_VERSION, 'trainer_sha256': trainer_sha, 'dataset_sha256': plan['dataset']['sha256'],
           'budget_v1_freeze_sha256': budget_v1_sha,
           'evaluator': 'reward_reference_exact.evaluate + pilot_v22.q_chooser (greedy Q), unfiltered env'}
    with membership_index.fast_membership(), legal_cache.fast_legal_actions():
        env, d_star = make_env(entry)
        t0 = time.perf_counter()
        q, tel = qc.train(ft.FastTrainEnv(env), seed, hp_live, episodes_live, counter_mode='c5_shared')
        row['train_wall_seconds'] = time.perf_counter() - t0
        data = pickle.dumps(q, protocol=4)  # hashed in memory only, never written
        row.update({'d_star': d_star, 'horizon': d_star + 1, 'q_sha256': sha(data), 'q_bytes': len(data),
                    'telemetry': {k: v for k, v in tel.items() if not isinstance(v, (dict, list)) or k == 'episode_end_reasons'},
                    'success_rate_last_1000': sum(tel['episode_successes'][-1000:]) / 1000})
        counter = {'fallback_states': set()}
        t0 = time.perf_counter()
        try:
            v, g, n = rx.evaluate(env, pilot.q_chooser(env, q, counter), deadline=t0 + plan['evaluation']['timeout_seconds'])
            row.update({'status': 'complete', 'return': v, 'goal_probability': g, 'expected_actions': n,
                        'fallback_states': len(counter['fallback_states'])})
        except rx.Timeout as error:
            row.update({'status': 'inconclusive', 'reason': f'exact evaluation timeout: {error}'})
        row['evaluation_seconds'] = time.perf_counter() - t0
        dp = pickle.loads((R4_DIR / 'artifacts' / f'dp_filtered_{tail}.pkl').read_bytes())  # after training and evaluation only
        row['diagnostic'] = bottleneck_diagnostic(env, q, tel['action_trials'], dp)
        t = row['telemetry']
        row['invariants'] = {
            'q_not_above_dp_full': row.get('return') is None or row['return'] <= dp_full + TOL,
            'identity': row.get('return') is None or abs(100.0 * row['goal_probability'] - row['expected_actions'] - row['return']) < TOL,
            'steps_equal_trials': t['environment_steps'] == t['action_trials_total'] == t['state_visits_total'],
            'updates_add_up': t['total_q_updates'] == t['online_q_updates'] + t['replay_q_updates'],
            'replay_equals_steps': t['replay_q_updates'] == t['environment_steps'],
            'episodes_complete': t['episodes_completed'] == episodes_live}
        row.update({'dp_full': dp_full, 'dp_filtered': base['dp_filtered']['dp_value'], 'peak_working_set_mib': peak_memory_mib()})
    emit(scratch, f'gen_{tail}_s{seed}.json', row)
    print(json.dumps({k: row.get(k) for k in ('entry', 'seed', 'status', 'return', 'train_wall_seconds')}))


def gen_selection(scratch):
    """The locked decision rule of configs/budget_v1_generalization_pilot_v1.yaml. c5diag/opp rows must already be in `scratch`."""
    plan, plan_sha = gen_plan()
    rows = [json.loads(p.read_text(encoding='utf-8')) for p in sorted((Path(scratch) / 'rows').glob('*.json'))]
    c5 = {(r['entry'], r['seed']): r for r in rows if r['kind'] == 'c5diag'}
    opp = {r['entry']: r for r in rows if r['kind'] == 'opp'}
    by = {(r['entry'], r['seed']): r for r in rows if r['kind'] == 'gen'}
    keys = [(e, s) for e in plan['entries'] for s in plan['seeds']]
    mean = statistics.fmean
    present = all(k in c5 for k in keys) and all(e in opp for e in plan['entries'])
    out = {'plan_sha256': plan_sha, 'reference_present': present}
    complete_ok = present and len(by) == len(keys) and all(by.get(k, {}).get('status') == 'complete' for k in keys)
    invariants_ok = complete_ok and all(
        all(r['invariants'].values()) and r['plan_sha256'] == plan_sha
        and r['trainer_sha256'] == plan['locked_files']['src/rladpath/training/q_trainer_counted.py']
        and r['dataset_sha256'] == plan['dataset']['sha256']
        and r['budget_v1_freeze_sha256'] == plan['budget_v1_freeze_sha256'] for r in by.values())
    out.update({'complete_ok': complete_ok, 'invariants_ok': invariants_ok})
    if not invariants_ok:
        out['decision'] = 'INCONCLUSIVE'
        return out
    per_entry = {}
    for e in plan['entries']:
        gen_ret = mean(by[(e, s)]['return'] for s in plan['seeds'])
        c5_ret = mean(c5[(e, s)]['return'] for s in plan['seeds'])
        dij_ret = opp[e]['static_hop']['stop']['return']
        dp_full = opp[e]['dp_full']
        per_entry[e] = {'gen_mean_return': gen_ret, 'c5_mean_return': c5_ret, 'gain_vs_c5': gen_ret - c5_ret,
                        'dijkstra_return': dij_ret, 'dijkstra_gap': dij_ret - gen_ret, 'dp_gap': dp_full - gen_ret,
                        'wins_or_ties_dijkstra': dij_ret - gen_ret <= plan['decision']['tie_tolerance']}
    out['per_entry'] = per_entry
    mean_gain = mean(e['gain_vs_c5'] for e in per_entry.values())
    wins = sum(e['wins_or_ties_dijkstra'] for e in per_entry.values())
    out['mean_gain_vs_c5'] = mean_gain
    out['entries_win_or_tie_dijkstra'] = f'{wins}/{len(per_entry)}'
    if mean_gain >= plan['decision']['min_mean_gain'] and wins >= plan['decision']['min_win_tie_entries']:
        out['decision'] = 'GENERALIZES'
    elif mean_gain >= plan['decision']['min_mean_gain']:
        out['decision'] = 'PARTIAL_GENERALIZATION'
    else:
        out['decision'] = 'DOES_NOT_GENERALIZE'
    return out


# ---- parent ---------------------------------------------------------------------------------------------------------------
def run(stage, scratch, jobs, entries, seeds, mode, sessions):
    tails = [e[-4:] for e in development_entries()] if not entries else entries
    if stage == 'train':
        todo = [['train', t, str(s), mode] for t in tails for s in seeds]
    elif stage == 'opp':
        todo = [['opp', t] for t in tails]
    elif stage == 'ucb':  # mode = a config of the locked plan (U1 / U2), or 'all'
        plan, _ = ucb_plan()
        configs = list(plan['configs']) if mode == 'all' else [mode]
        todo = [['ucb', c, t, str(s)] for c in configs for t in tails for s in seeds]
    elif stage == 'c5diag':
        todo = [['c5diag', t, str(s)] for t in tails for s in seeds]
    elif stage == 'budget':  # mode = a budget tag of the locked plan (B1 / B2), or 'all'
        plan, _ = budget_plan()
        budgets = list(plan['budgets']) if mode == 'all' else [mode]
        todo = [['budget', b, t, str(s)] for b in budgets for t in tails for s in seeds]
    elif stage == 'gen':
        todo = [['gen', t, str(s)] for t in tails for s in seeds]
    else:
        todo = [['lat', t, str(s)] for s in sessions for t in tails]
        jobs = 1  # timing is never measured with concurrent workers
    log = Path(scratch) / 'logs'
    log.mkdir(parents=True, exist_ok=True)
    running, failures = [], []
    while todo or running:
        while todo and len(running) < jobs:
            args = todo.pop(0)
            name = {'train': lambda: f'train_{args[1]}_s{args[2]}_{args[3]}', 'opp': lambda: f'opp_{args[1]}',
                    'lat': lambda: f'lat_{args[1]}_{args[2]}', 'ucb': lambda: f'ucb_{args[1]}_{args[2]}_s{args[3]}',
                    'c5diag': lambda: f'c5diag_{args[1]}_s{args[2]}',
                    'budget': lambda: f'budget_{args[1]}_{args[2]}_s{args[3]}',
                    'gen': lambda: f'gen_{args[1]}_s{args[2]}'}[args[0]]()
            if (Path(scratch) / 'rows' / f'{name}.json').exists():
                continue
            handle = open(log / f'{name}.log', 'w', encoding='utf-8')
            proc = subprocess.Popen([sys.executable, __file__, *args, scratch], stdout=handle, stderr=subprocess.STDOUT, cwd=ROOT)
            running.append((proc, time.monotonic(), args, handle))
        time.sleep(0.5)
        for item in list(running):
            proc, started, args, handle = item
            if proc.poll() is None and time.monotonic() - started > KILL[args[0]]:
                proc.kill()
                proc.wait()
            if proc.poll() is not None:
                handle.close()
                running.remove(item)
                if proc.returncode != 0:
                    failures.append({'job': args, 'returncode': proc.returncode})
                print(json.dumps({'done': args, 'rc': proc.returncode}), flush=True)
    (Path(scratch) / f'failures_{stage}.json').write_text(json.dumps(failures), encoding='utf-8')
    print(json.dumps({'stage': stage, 'failures': failures}), flush=True)


def summary(scratch, mode='c5_shared'):
    """Group table (8 registered groups; group value = mean over member entries of the per-entry mean over seeds)."""
    rows = [json.loads(p.read_text(encoding='utf-8')) for p in sorted((Path(scratch) / 'rows').glob('*.json'))]
    train = [r for r in rows if r['kind'] == 'train' and r['counter_mode'] == mode]
    opp = {r['entry']: r for r in rows if r['kind'] == 'opp'}
    lat = [r for r in rows if r['kind'] == 'lat']
    mean = statistics.fmean
    per_entry = {}
    for tail in {r['entry'] for r in train}:
        rs = [r for r in train if r['entry'] == tail and r['status'] == 'complete']
        o = opp.get(tail, {})
        e = {'runs': len(rs), 'runs_total': len([r for r in train if r['entry'] == tail]),
             'q_return': mean(r['return'] for r in rs), 'q_goal': mean(r['goal_probability'] for r in rs),
             'q_actions': mean(r['expected_actions'] for r in rs), 'train_s': mean(r['telemetry']['training_seconds'] for r in rs),
             'state_cov': mean(r['state_coverage'] for r in rs), 'sa_cov': mean(r['state_action_coverage'] for r in rs),
             'fallback': mean(r['fallback_states'] for r in rs), 'env_steps': mean(r['telemetry']['environment_steps'] for r in rs),
             'q_updates': mean(r['telemetry']['total_q_updates'] for r in rs), 'q_bytes': mean(r['q_bytes'] for r in rs),
             'violations': sum(r['violation_q_above_dp'] for r in rs), 'reproduced': sum(bool(r.get('reproduces_stored_c5')) for r in rs),
             'seed_returns': {r['seed']: r['return'] for r in rs}, 'dp_full': o.get('dp_full'), 'dp_filtered': o.get('dp_filtered')}
        for name, src in (('random_in_filter', o.get('random_in_filter')), ('random_unfiltered', o.get('random_unfiltered')),
                          ('greedy', o.get('greedy')), ('hop_stop', o.get('static_hop', {}).get('stop')),
                          ('hop_smallest', o.get('static_hop', {}).get('smallest_id')),
                          ('weighted_stop', o.get('static_weighted', {}).get('stop')),
                          ('weighted_smallest', o.get('static_weighted', {}).get('smallest_id'))):
            if src:
                e[f'{name}_return'], e[f'{name}_goal'], e[f'{name}_actions'] = src['return'], src['goal_probability'], src['expected_actions']
        per_entry[tail] = e
    groups = {}
    for g, members in GROUPS.items():
        es = [per_entry[m] for m in members if m in per_entry]
        if not es:
            continue
        keys = [k for k in es[0] if isinstance(es[0][k], (int, float)) and not isinstance(es[0][k], bool)]
        groups[g] = {k: mean(e[k] for e in es) for k in keys}
        groups[g]['members'] = len(es)
        seeds = sorted(set.intersection(*[set(e['seed_returns']) for e in es]))
        groups[g]['seed_returns'] = {s: mean(e['seed_returns'][s] for e in es) for s in seeds}
    out = {'per_entry': per_entry, 'groups': groups, 'runs': len(train),
           'runs_complete': sum(r['status'] == 'complete' for r in train)}
    if lat:
        metrics = [k for k in lat[0] if k.endswith('_ns') or k.endswith('_bytes') or k.endswith('_episodes')]
        sessions = sorted({r['session'] for r in lat})
        out['latency'] = {}
        for s in sessions:
            by = {r['entry']: r for r in lat if r['session'] == s}
            out['latency'][s] = {g: {m: mean(by[t][m] for t in members if t in by) for m in metrics}
                                 for g, members in GROUPS.items() if any(t in by for t in members)}
    return out


def main():
    if len(sys.argv) > 1 and sys.argv[1] == 'ucb-selection':
        print(json.dumps(ucb_selection(sys.argv[2]), default=str))
        return
    if len(sys.argv) > 1 and sys.argv[1] == 'budget-selection':
        print(json.dumps(budget_selection(sys.argv[2]), default=str))
        return
    if len(sys.argv) > 1 and sys.argv[1] == 'gen-selection':
        print(json.dumps(gen_selection(sys.argv[2]), default=str))
        return
    if len(sys.argv) > 1 and sys.argv[1] == 'summary':
        print(json.dumps(summary(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else 'c5_shared'), default=str))
        return
    if len(sys.argv) > 1 and sys.argv[1] in ('train', 'opp', 'lat', 'ucb', 'c5diag', 'budget', 'gen'):
        kind = sys.argv[1]
        if kind == 'train':
            train_worker(sys.argv[2], int(sys.argv[3]), sys.argv[4], sys.argv[5])
        elif kind == 'opp':
            opp_worker(sys.argv[2], sys.argv[3])
        elif kind == 'ucb':
            ucb_worker(sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5])
        elif kind == 'c5diag':
            c5diag_worker(sys.argv[2], int(sys.argv[3]), sys.argv[4])
        elif kind == 'budget':
            budget_worker(sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5])
        elif kind == 'gen':
            gen_worker(sys.argv[2], int(sys.argv[3]), sys.argv[4])
        else:
            lat_worker(sys.argv[2], int(sys.argv[3]), sys.argv[4])
        return
    p = argparse.ArgumentParser()
    p.add_argument('cmd', choices=['run'])
    p.add_argument('stage', choices=['train', 'opp', 'lat', 'ucb', 'c5diag', 'budget', 'gen'])
    p.add_argument('scratch')
    p.add_argument('--jobs', type=int, default=4)
    p.add_argument('--entries', default='')
    p.add_argument('--seeds', default='1,2,3,4,5')
    p.add_argument('--mode', default='c5_shared')
    p.add_argument('--sessions', default='1,2,3')
    a = p.parse_args()
    run(a.stage, a.scratch, a.jobs, [e for e in a.entries.split(',') if e], [int(s) for s in a.seeds.split(',')], a.mode,
        [int(s) for s in a.sessions.split(',')])


if __name__ == '__main__':
    main()
