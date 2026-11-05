"""Speed / memory / repeated-use benchmark of the frozen r5 C5 Q policy against maxprob_replan, DP_filtered and
DP_full (plan speed_bench, approved 2026-11-03: "xác định Q-learning có lợi thế thực tế về tốc độ, bộ nhớ hoặc chi phí sử dụng
lặp lại so với baseline hay không"). Trains nothing, tunes nothing, changes no artifact; 15 tuning entries only.

    python scripts/benchmark_q_speed.py check    <benchmark_plan.yaml> <out dir>   # verify locks and sources, run nothing
    python scripts/benchmark_q_speed.py prepare  <benchmark_plan.yaml> <out dir>   # DP_full policy, deploy tables, state pool
    python scripts/benchmark_q_speed.py measure  <benchmark_plan.yaml> <out dir>   # sessions x (A: same states, B: episodes)
    python scripts/benchmark_q_speed.py --worker <kind> <benchmark_plan.yaml> <out dir> <args...>

Every unit runs in its own child process killed at the plan's limit (a killed unit is `inconclusive`, never re-run with a larger
budget). Resume: a unit with a unit row (complete or inconclusive) is skipped; rows of an interrupted attempt are ignored
(attempt id). The out dir is bound to the plan sha256; measurement refuses to start if any prepared file changed.
"""
from __future__ import annotations

import argparse
import gc
import hashlib
import json
import math
import pickle
import random
import subprocess
import sys
import time
import uuid
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'src'))

METHODS_A = ('harness_empty', 'q_orig', 'q_deploy', 'dp_filtered_deploy', 'dp_full_deploy', 'maxprob_replan')
REPLANNERS = ('maxprob_replan',)


def instances_b(seeds):
    return (['env_only'] + [f'q_orig_s{s}' for s in seeds] + [f'q_deploy_s{s}' for s in seeds]
            + ['dp_filtered_table', 'dp_filtered_deploy', 'dp_full_deploy', 'maxprob_replan'])


def read_lines(path):
    path = Path(path)
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()] if path.exists() else []


def append(path, row):
    with open(path, 'a', encoding='utf-8') as handle:
        handle.write(json.dumps(row) + '\n')


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_verified(path, digest):
    data = (ROOT / path).read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise SystemExit(f'artifact hash mismatch: {path}')
    return pickle.loads(data)


def repo_path(path):
    """Path relative to the repository root when it lies inside it (amendment 1: a relative out dir made relative_to fail)."""
    path = (ROOT / path).resolve()
    try:
        return str(path.relative_to(ROOT.resolve())).replace('\\', '/')
    except ValueError:
        return str(path)


def save(out, name, obj):
    import gzip
    folder = (ROOT / out) / 'prep'
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    if path.exists():
        raise SystemExit(f'prepared file exists, refusing to overwrite: {path}')
    data = pickle.dumps(obj, protocol=4)
    path.write_bytes(data)
    return {'path': repo_path(path), 'sha256': hashlib.sha256(data).hexdigest(), 'bytes': len(data),
            'gzip6_bytes': len(gzip.compress(data, 6))}


def tag(entry):
    return entry[-4:]


def rss_mib():
    import psutil
    return round(psutil.Process().memory_info().rss / 1048576, 1)


# ---- sources ----------------------------------------------------------------------------------------------------------------
def q_rows(plan):
    return {(r['entry'], r['seed']): r for r in read_lines(ROOT / plan['q_source']['results'])
            if r.get('stage') == 'q_learning' and r.get('status') == 'complete'}


def baseline_rows(plan):
    return {(r['entry'], r['stage']): r for r in read_lines(ROOT / plan['baseline']['results']) if r.get('seed') is None}


def prep_rows(out):
    return {(r['kind'], r['entry']): r for r in read_lines(Path(out) / 'prep.jsonl') if r.get('status') == 'complete'}


def make_env(plan, entry):
    from r3_tuning import build, horizon_of
    from rladpath.env import reward_reference as rr
    from rladpath.experiment_v2 import v22
    r3 = yaml.safe_load(open(ROOT / plan['r3_plan'], encoding='utf-8'))
    graph, actions = build(r3)
    cfg = v22.read_config(ROOT / r3['env_config']['path'])
    table, p_max = v22.load_table22(ROOT / r3['risk_table']['path'])
    horizon = horizon_of(r3, entry) + plan['horizon_offset']
    task = {'entry': entry, 'target': r3['target'], 'horizon': horizon, 'goal_mode': r3['goal_mode']}
    return rr.make_reference_env('base', cfg, table, p_max, graph, actions, task)


def replanner_for(env, name, counter=None):
    from rladpath.env import reward_reference_fast_eval as fe
    weight = lambda a: -math.log(max(1e-12, env.get_action_params(a).success_probability))  # = r4 worker, unchanged  # noqa: E731
    return fe.replanner(env, weight, counter)


def contexts():
    from contextlib import ExitStack
    from rladpath.env import legal_cache, membership_index
    stack = ExitStack()
    stack.enter_context(membership_index.fast_membership())
    stack.enter_context(legal_cache.fast_legal_actions())
    return stack


# ---- prepare workers --------------------------------------------------------------------------------------------------------
def worker_prep_dp_full(plan, out, entry):
    from rladpath.env import reward_reference_exact as rx
    from rladpath.env import reward_reference_fast_eval as fe
    from rladpath.experiment_v2 import speed_bench as sb
    sys.setrecursionlimit(10_000)
    tol, base = plan['tolerance'], baseline_rows(plan)[(entry, 'dp_full')]
    with contexts():
        t0 = time.perf_counter()
        env = make_env(plan, entry)
        env_s = time.perf_counter() - t0
        key0, stats, started = env.decision_key(env.initial_state()), {}, time.perf_counter()
        try:  # the r4 DP_full call, unchanged (keep_values=False: same policy and values, last-step value dicts dropped)
            dp = fe.solve_offered(env, env.legal_actions, deadline=started + plan['dp_full_prepare']['deadline_seconds'],
                                  keep_values=False, stats=stats)
        except (rx.Timeout, rx.TooManyStates) as error:
            append(Path(out) / 'prep.jsonl', {'kind': 'dp_full', 'entry': entry, 'status': 'inconclusive', 'error': str(error),
                                              'seconds': round(time.perf_counter() - started, 1)})
            return
        solve_s = time.perf_counter() - started
        t1 = time.perf_counter()
        table = sb.dp_deploy_table(dp)
        extract_s = time.perf_counter() - t1
        value = rx.evaluate(env, sb.deploy_chooser(env, table), deadline=time.perf_counter() + plan['evaluation_deadline_seconds'])
        art = save(out, f'dp_full_policy_{tag(entry)}.pkl', table)
        row = {'kind': 'dp_full', 'entry': entry, 'status': 'complete', 'env_build_seconds': round(env_s, 3),
               'dp_solve_seconds': round(solve_s, 3), 'deploy_extract_seconds': round(extract_s, 4), 'states': len(dp), 'stats': stats,
               'dp_value': dp[key0]['value'], 'r4_dp_value': base['dp_value'], 'r4_dp_solve_seconds': base['dp_solve_seconds'],
               'deploy_return': value[0], 'deploy_goal_probability': value[1], 'deploy_expected_actions': value[2],
               'matches_r4': abs(dp[key0]['value'] - base['dp_value']) <= tol and abs(value[0] - base['return']) <= tol
               and abs(value[1] - base['goal_probability']) <= tol, 'artifact': art}
    from r3_build_graph import peak_memory_mib
    row['peak_working_set_mib'] = peak_memory_mib()
    append(Path(out) / 'prep.jsonl', row)
    print(json.dumps({k: row[k] for k in ('entry', 'dp_solve_seconds', 'matches_r4')}), flush=True)


def worker_prep_pool(plan, out, entry):
    from rladpath.experiment_v2.reach_walk import reach
    from rladpath.env import reward_reference_exact as rx
    from rladpath.env import reward_reference_fast_eval as fe
    from rladpath.experiment_v2 import pilot_v22 as pilot
    from rladpath.experiment_v2 import speed_bench as sb
    sys.setrecursionlimit(10_000)
    tol, seeds, limit = plan['tolerance'], plan['q_source']['seeds'], plan['evaluation_deadline_seconds']
    qr, br, pr = q_rows(plan), baseline_rows(plan), prep_rows(out)
    checks, arts, extract = [], {}, {}

    def check(name, ok, **info):
        checks.append({'check': name, 'ok': bool(ok), **info})

    with contexts():
        env = make_env(plan, entry)
        q = {s: load_verified(qr[(entry, s)]['artifacts']['q_table']['path'], qr[(entry, s)]['artifacts']['q_table']['sha256'])
             for s in seeds}
        q_bytes_before = {s: hashlib.sha256(pickle.dumps(q[s], protocol=4)).hexdigest() for s in seeds}
        dpf_art = br[(entry, 'dp_filtered')]['artifact']
        dpf = load_verified(dpf_art['path'], dpf_art['sha256'])
        dfa = pr[('dp_full', entry)]['artifact']
        dp_full = load_verified(dfa['path'], dfa['sha256'])
        qdep = {}
        for s in seeds:
            t0 = time.perf_counter()
            qdep[s] = sb.q_deploy_table(q[s])
            extract[f'q_s{s}'] = round(time.perf_counter() - t0, 4)
            arts[f'q_deploy_s{s}'] = save(out, f'q_policy_{tag(entry)}_seed{s}.pkl', qdep[s])
        t0 = time.perf_counter()
        dpf_dep = sb.dp_deploy_table(dpf)
        extract['dp_filtered'] = round(time.perf_counter() - t0, 4)
        arts['dp_filtered_deploy'] = save(out, f'dp_filtered_policy_{tag(entry)}.pkl', dpf_dep)

        # exact checks: original choosers reproduce the recorded values; deploy choosers give the same values
        for s in seeds:
            v_orig = rx.evaluate(env, pilot.q_chooser(env, q[s]), deadline=time.perf_counter() + limit)
            v_dep = rx.evaluate(env, sb.deploy_chooser(env, qdep[s]), deadline=time.perf_counter() + limit)
            check('q_orig_reproduces_r5', abs(v_orig[0] - qr[(entry, s)]['return']) <= tol, seed=s, value=v_orig[0])
            check('q_deploy_equals_q_orig', v_dep == v_orig, seed=s)
        v_orig = rx.evaluate(env, pilot.dp_chooser(env, dpf), deadline=time.perf_counter() + limit)
        v_dep = rx.evaluate(env, sb.deploy_chooser(env, dpf_dep), deadline=time.perf_counter() + limit)
        check('dp_filtered_reproduces_r4', abs(v_orig[0] - br[(entry, 'dp_filtered')]['return']) <= tol, value=v_orig[0])
        check('dp_filtered_deploy_equals_table', v_dep == v_orig)

        # state pool: every decision state reachable under each deterministic policy (exact walk) ...
        pool = {}

        def add(state, source, probability):
            key = env.decision_key(state)
            item = pool.setdefault(key, {'state': state, 'key': key, 'sources': {}})
            item['sources'][source] = probability

        policies = {**{f'q_s{s}': pilot.q_chooser(env, q[s]) for s in seeds}, 'dp_filtered': pilot.dp_chooser(env, dpf),
                    'dp_full': sb.deploy_chooser(env, dp_full)}
        replan_seconds = {}
        for name in REPLANNERS:
            t0 = time.perf_counter()
            policies[name] = replanner_for(env, name)
            prob, _ = reach(env, policies[name])
            replan_seconds[name] = round(time.perf_counter() - t0, 2)
            value = rx.evaluate(env, policies[name], deadline=time.perf_counter() + limit)  # same closure: cached choices
            check(f'{name}_reproduces_r4', abs(value[0] - br[(entry, name)]['return']) <= tol, value=value[0])
        for name, choose in policies.items():
            prob, decisions = reach(env, choose)
            for state, key, _ in decisions:
                add(state, name, prob.get(key, 0.0))
        # ... plus states of uniform-in-filter episodes (seeded), to cover states no evaluated policy visits
        cfg = plan['pool']
        rng = random.Random(f"{plan['bench_seed']}:pool:{entry}")
        filt = fe.FastGoalFilter(env)
        horizon = env.initial_state().ad_state.remaining_steps
        wanted = {level: cfg['random_in_filter_per_level'] for level in range(1, horizon)}
        episodes = 0
        while any(wanted.values()) and episodes < cfg['random_in_filter_max_episodes']:
            episodes += 1
            state = env.initial_state()
            while True:
                level, key = state.ad_state.remaining_steps, env.decision_key(state)
                if wanted.get(level, 0) > 0 and key not in pool:
                    add(state, 'random_in_filter', None)
                    wanted[level] -= 1
                offered = filt.legal_actions(state)
                if not offered:
                    break
                action = offered[int(rng.random() * len(offered))]
                success = rng.random() < env.get_action_params(action).success_probability
                state, _, done, _ = rx.outcome(env, state, action, success)
                if done:
                    break

        # per pool state: strata and coverage; deploy choice == original choice
        items, mismatches = [], []
        for item in pool.values():
            state, key = item['state'], item['key']
            legal = env.legal_actions(state)
            cover = {f'q_s{s}': key in qdep[s] for s in seeds}
            cover.update(dp_filtered=key in dpf_dep, dp_full=key in dp_full)
            for s in seeds:
                row = q[s].get(key, {})
                if row and not set(row) <= set(legal):
                    mismatches.append({'kind': 'q_row_not_legal', 'seed': s})
                if pilot.q_chooser(env, q[s])(state) != sb.deploy_chooser(env, qdep[s])(state):
                    mismatches.append({'kind': 'q_deploy_choice', 'seed': s})
            if key in dpf and pilot.dp_chooser(env, dpf)(state) != dpf_dep[key]:
                mismatches.append({'kind': 'dp_filtered_deploy_choice'})
            items.append({**item, 'remaining_steps': state.ad_state.remaining_steps, 'legal_count': len(legal), 'coverage': cover})
        items.sort(key=lambda it: (-it['remaining_steps'], repr(it['key'])))
        check('deploy_choices_equal_on_pool', not mismatches, mismatches=mismatches[:10])
        check('q_tables_unchanged_in_memory', all(hashlib.sha256(pickle.dumps(q[s], protocol=4)).hexdigest() == q_bytes_before[s]
                                                  for s in seeds))
        arts['pool'] = save(out, f'pool_{tag(entry)}.pkl', items)
    from r3_build_graph import peak_memory_mib
    row = {'kind': 'pool', 'entry': entry, 'status': 'complete', 'artifacts': arts, 'deploy_extract_seconds': extract,
           'replanner_reach_seconds': replan_seconds, 'pool_states': len(items), 'random_in_filter_episodes': episodes,
           'by_remaining': {str(k): sum(1 for it in items if it['remaining_steps'] == k) for k in range(1, horizon + 1)},
           'by_source': {n: sum(1 for it in items if n in it['sources']) for n in list(policies) + ['random_in_filter']},
           'checks': checks, 'all_checks_ok': all(c['ok'] for c in checks), 'peak_working_set_mib': peak_memory_mib()}
    append(Path(out) / 'prep.jsonl', row)
    print(json.dumps({k: row[k] for k in ('entry', 'pool_states', 'by_remaining', 'all_checks_ok')}), flush=True)


# ---- measurement workers ----------------------------------------------------------------------------------------------------
def prepared(out):
    return json.loads((Path(out) / 'prep_manifest.json').read_text(encoding='utf-8'))


def variants_a(plan, out, env, entry, method, counter):
    """[(seed label, factory)]: a factory returns a FRESH chooser (a replanner's decision cache starts empty)."""
    from rladpath.experiment_v2 import pilot_v22 as pilot
    from rladpath.experiment_v2 import speed_bench as sb
    files, seeds = prepared(out)['tasks'][entry], plan['q_source']['seeds']
    if method == 'harness_empty':
        return [(None, lambda: (lambda _s: None))]
    if method == 'q_orig':
        qr = q_rows(plan)
        tables = {s: load_verified(qr[(entry, s)]['artifacts']['q_table']['path'], qr[(entry, s)]['artifacts']['q_table']['sha256'])
                  for s in seeds}
        return [(s, (lambda t=tables[s]: pilot.q_chooser(env, t, counter))) for s in seeds]
    if method == 'q_deploy':
        tables = {s: load_verified(files[f'q_deploy_s{s}']['path'], files[f'q_deploy_s{s}']['sha256']) for s in seeds}
        return [(s, (lambda t=tables[s]: sb.deploy_chooser(env, t, counter))) for s in seeds]
    if method in ('dp_filtered_deploy', 'dp_full_deploy'):
        t = load_verified(files[method]['path'], files[method]['sha256'])
        return [(None, lambda: sb.deploy_chooser(env, t, counter))]
    if method in REPLANNERS:
        return [(None, lambda: replanner_for(env, method, counter))]
    raise SystemExit(f'unknown method {method}')


def worker_a(plan, out, session, entry, method, attempt):
    from rladpath.experiment_v2 import speed_bench as sb
    sys.setrecursionlimit(10_000)
    out, session = Path(out), int(session)
    files = prepared(out)['tasks'][entry]
    repeats, every = plan['measure_a']['warm_repeats'], plan['measure_a']['gc_collect_every_states']
    with contexts():
        env = make_env(plan, entry)
        pool = load_verified(files['pool']['path'], files['pool']['sha256'])
        counter = {'fallback_states': set()}
        variants = variants_a(plan, out, env, entry, method, counter)
        order = list(range(len(pool)))
        random.Random(f"{plan['bench_seed']}:A:{session}:{entry}:{method}").shuffle(order)
        rows = []
        gc.collect()
        gc.disable()
        try:
            for n, idx in enumerate(order, start=1):
                item = pool[idx]
                state, key = item['state'], item['key']
                for seed, factory in variants:
                    choose = factory()
                    sb.clear_env_caches(env)
                    counter['fallback_states'].clear()
                    cold_ns, a_cold = sb.time_single(choose, state)
                    fallback = key in counter['fallback_states']
                    warm_ns = sb.time_batch(choose, state, repeats)
                    a_warm = choose(state)
                    rows.append({'attempt': attempt, 'session': session, 'entry': entry, 'method': method, 'seed': seed, 'pool_index': idx,
                                 'remaining_steps': item['remaining_steps'], 'legal_count': item['legal_count'],
                                 'covered': item['coverage'].get(f'q_s{seed}' if seed else method.replace('_deploy', ''), None),
                                 'sources': sorted(item['sources']), 'cold_ns': cold_ns, 'warm_batch_mean_ns': warm_ns,
                                 'warm_repeats': repeats, 'action': a_cold, 'warm_action_equal': a_warm == a_cold, 'fallback': fallback})
                if n % every == 0:
                    gc.collect()
                    with open(out / 'A_states.jsonl', 'a', encoding='utf-8') as handle:
                        handle.writelines(json.dumps(r) + '\n' for r in rows)
                    rows = []
        finally:
            gc.enable()
        with open(out / 'A_states.jsonl', 'a', encoding='utf-8') as handle:
            handle.writelines(json.dumps(r) + '\n' for r in rows)
    append(out / 'A_units.jsonl', {'attempt': attempt, 'session': session, 'entry': entry, 'method': method, 'status': 'complete',
                                   'states': len(pool), 'variants': len(variants)})


def worker_b(plan, out, session, entry, instance, attempt):
    from r3_build_graph import peak_memory_mib
    from rladpath.experiment_v2 import pilot_v22 as pilot
    from rladpath.experiment_v2 import speed_bench as sb
    sys.setrecursionlimit(10_000)
    out, session = Path(out), int(session)
    files, cfg = prepared(out)['tasks'][entry], plan['measure_b']
    rss_start = rss_mib()
    with contexts():
        t0 = time.perf_counter()
        env = make_env(plan, entry)
        env_s = time.perf_counter() - t0
        rss_env = rss_mib()
        row = {'attempt': attempt, 'session': session, 'entry': entry, 'instance': instance, 'status': 'complete',
               'rss_start_mib': rss_start, 'env_build_seconds': round(env_s, 4), 'rss_after_env_mib': rss_env}
        if instance == 'env_only':
            row.update(peak_working_set_mib=peak_memory_mib())
            append(out / 'B_runs.jsonl', row)
            return
        counter = {'fallback_states': set()}
        if instance in REPLANNERS:
            path = digest = None
        elif instance.startswith('q_orig_s'):
            art = q_rows(plan)[(entry, int(instance[len('q_orig_s'):]))]['artifacts']['q_table']
            path, digest = art['path'], art['sha256']
        elif instance == 'dp_filtered_table':
            art = baseline_rows(plan)[(entry, 'dp_filtered')]['artifact']
            path, digest = art['path'], art['sha256']
        else:
            path, digest = files[instance]['path'], files[instance]['sha256']
        load_s, nbytes = 0.0, 0
        if path is not None:  # timed: read + unpickle + chooser; the sha256 check runs outside the timed region
            t0 = time.perf_counter()
            data = (ROOT / path).read_bytes()
            t_read = time.perf_counter() - t0
            if hashlib.sha256(data).hexdigest() != digest:
                raise SystemExit(f'artifact hash mismatch: {path}')
            t0 = time.perf_counter()
            obj = pickle.loads(data)
            nbytes = len(data)
            del data
            if instance.startswith('q_orig_s'):
                choose = pilot.q_chooser(env, obj, counter)
            elif instance == 'dp_filtered_table':
                choose = pilot.dp_chooser(env, obj)
            else:
                choose = sb.deploy_chooser(env, obj, counter)
            load_s = t_read + time.perf_counter() - t0
        else:
            t0 = time.perf_counter()
            choose = replanner_for(env, instance, counter)
            load_s = time.perf_counter() - t0
        rss_loaded = rss_mib()
        episodes, digest_actions = [], hashlib.sha256()
        for i in range(cfg['episodes']):
            rng = random.Random(f"{plan['bench_seed']}:episode:{entry}:{i}")
            rec = sb.simulate(env, choose, rng)
            digest_actions.update(('|'.join(rec['actions']) + '\n').encode())
            episodes.append(rec)
        row.update(load_seconds=round(load_s, 4), artifact_bytes=nbytes, rss_after_load_mib=rss_loaded, rss_after_serving_mib=rss_mib(),
                   peak_working_set_mib=peak_memory_mib(), episodes=len(episodes),
                   policy_ns=[e['policy_ns'] for e in episodes], transition_ns=[e['transition_ns'] for e in episodes],
                   decisions=[e['decisions'] for e in episodes], goal_rate=sum(e['goal'] for e in episodes) / len(episodes),
                   mean_return=sum(e['return'] for e in episodes) / len(episodes), actions_sha256=digest_actions.hexdigest(),
                   fallback_states=len(counter['fallback_states']))
    append(out / 'B_runs.jsonl', row)


# ---- parent -----------------------------------------------------------------------------------------------------------------
def run_child(args, kill_after, log):
    import psutil
    started = time.perf_counter()
    child = subprocess.Popen([sys.executable, __file__, '--worker', *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    proc = psutil.Process(child.pid)
    max_rss, killed = 0, False
    while child.poll() is None:
        try:
            max_rss = max(max_rss, proc.memory_info().rss)
        except psutil.Error:
            pass
        if time.perf_counter() - started > kill_after:
            child.kill()
            killed = True
            break
        time.sleep(0.25)
    output = child.communicate()[0] if not killed else ''
    child.wait()
    row = {'time': time.strftime('%Y-%m-%dT%H:%M:%S'), 'args': [args[0]] + args[3:], 'exit_code': child.returncode,
           'killed_by_parent': killed, 'kill_after_seconds': kill_after, 'wall_seconds': round(time.perf_counter() - started, 2),
           'max_rss_mib_sampled': round(max_rss / 1048576, 1), 'output_tail': (output or '').splitlines()[-12:]}
    append(log, row)
    print(json.dumps({k: v for k, v in row.items() if k != 'output_tail'}), flush=True)
    return row


def orphans():
    import psutil
    me = psutil.Process().pid
    return [p.pid for p in psutil.process_iter(['pid', 'cmdline'])
            if p.pid != me and 'benchmark_q_speed.py' in ' '.join(p.info.get('cmdline') or []) and '--worker' in (p.info.get('cmdline') or [])]


def check_plan(plan_path, out):
    plan = yaml.safe_load(open(plan_path, encoding='utf-8'))
    for path, digest in plan['locked'].items():
        if sha256(ROOT / path) != digest:
            raise SystemExit(f'changed since the benchmark plan was locked: {path}')
    from r3_tuning import check_inputs
    r3 = yaml.safe_load(open(ROOT / plan['r3_plan'], encoding='utf-8'))
    check_inputs(r3)
    entries = r3['split']['tuning_entries']
    if sorted(tag(e) for e in entries) != sorted(str(x) for g in plan['groups']['members'].values() for x in g):
        raise SystemExit('tuning entries differ from the registered groups')
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    manifest, digest = out / 'run_manifest.json', sha256(plan_path)
    if manifest.exists():
        if json.loads(manifest.read_text(encoding='utf-8'))['plan_sha256'] != digest:
            raise SystemExit('this out dir belongs to another plan: refusing to write into it')
    else:
        manifest.write_text(json.dumps({'plan': str(plan_path), 'plan_sha256': digest, 'created': time.strftime('%Y-%m-%dT%H:%M:%S')},
                                       indent=1), encoding='utf-8')
    return plan, entries


def verify_sources(plan, entries):
    qr, br = q_rows(plan), baseline_rows(plan)
    n = 0
    for e in entries:
        for s in plan['q_source']['seeds']:
            art = qr[(e, s)]['artifacts']['q_table']
            if sha256(ROOT / art['path']) != art['sha256']:
                raise SystemExit(f"Q artifact hash mismatch: {art['path']}")
            n += 1
        art = br[(e, 'dp_filtered')]['artifact']
        if sha256(ROOT / art['path']) != art['sha256']:
            raise SystemExit(f"DP_filtered artifact hash mismatch: {art['path']}")
        n += 1
        for stage in ('dp_full', 'maxprob_replan'):
            if br.get((e, stage), {}).get('status') != 'complete':
                raise SystemExit(f'baseline row missing: {e} {stage}')
    return n


def prepare(plan_path, out):
    plan, entries = check_plan(plan_path, out)
    verify_sources(plan, entries)
    if orphans():
        raise SystemExit('benchmark workers still alive (possible orphans)')
    out, kill = Path(out), plan['kill_after_seconds']
    for entry in entries:
        for kind in ('dp_full', 'pool'):
            if any(r['kind'] == kind and r['entry'] == entry for r in read_lines(out / 'prep.jsonl')):
                continue
            if kind == 'pool' and ('dp_full', entry) not in prep_rows(out):
                continue
            row = run_child([f'prep_{kind}', str(plan_path), str(out), entry], kill[f'prep_{kind}'], out / 'parent.jsonl')
            if row['killed_by_parent'] or row['exit_code'] != 0:
                append(out / 'prep.jsonl', {'kind': kind, 'entry': entry, 'status': 'inconclusive' if row['killed_by_parent'] else 'failed',
                                            'reason': 'killed_by_parent' if row['killed_by_parent'] else f"exit_code_{row['exit_code']}"})
    rows = prep_rows(out)
    bad = [e for e in entries if ('pool', e) not in rows or not rows[('pool', e)]['all_checks_ok'] or not rows[('dp_full', e)]['matches_r4']]
    tasks = {}
    for e in entries:
        if ('pool', e) in rows:
            tasks[e] = {**rows[('pool', e)]['artifacts'], 'dp_full_deploy': rows[('dp_full', e)]['artifact']}
    (out / 'prep_manifest.json').write_text(json.dumps({'plan_sha256': sha256(plan_path), 'written': time.strftime('%Y-%m-%dT%H:%M:%S'),
                                                        'tasks_failing_checks': bad, 'tasks': tasks}, indent=1), encoding='utf-8')
    print(json.dumps({'prepared': len(tasks), 'failing': bad}))


def measure(plan_path, out):
    plan, entries = check_plan(plan_path, out)
    verify_sources(plan, entries)
    out = Path(out)
    man = prepared(out)
    if man['plan_sha256'] != sha256(plan_path) or man['tasks_failing_checks'] or sorted(man['tasks']) != sorted(entries):
        raise SystemExit('preparation incomplete or failing checks: refusing to measure')
    for e, files in man['tasks'].items():
        for art in files.values():
            if sha256(ROOT / art['path']) != art['sha256']:
                raise SystemExit(f"prepared file changed: {art['path']}")
    if orphans():
        raise SystemExit('benchmark workers still alive (possible orphans)')
    kill, seeds = plan['kill_after_seconds'], plan['q_source']['seeds']
    for session in range(1, plan['sessions'] + 1):
        for mode, units, log, names in (('A', 'A_units.jsonl', 'measure_a', METHODS_A), ('B', 'B_runs.jsonl', 'measure_b', instances_b(seeds))):
            tasks = list(entries)
            random.Random(f"{plan['bench_seed']}:{mode}-tasks:{session}").shuffle(tasks)
            for entry in tasks:
                order = list(names)
                random.Random(f"{plan['bench_seed']}:{mode}-order:{session}:{entry}").shuffle(order)
                for name in order:
                    key = 'method' if mode == 'A' else 'instance'
                    if any(r['session'] == session and r['entry'] == entry and r[key] == name for r in read_lines(out / units)):
                        continue
                    attempt = uuid.uuid4().hex[:12]
                    limit = kill[f'{log}_replanner' if name in REPLANNERS else log]
                    row = run_child([f'measure_{mode.lower()}', str(plan_path), str(out), str(session), entry, name, attempt], limit,
                                    out / 'parent.jsonl')
                    if row['killed_by_parent'] or row['exit_code'] != 0:
                        append(out / units, {'attempt': attempt, 'session': session, 'entry': entry, key: name,
                                             'status': 'inconclusive' if row['killed_by_parent'] else 'failed',
                                             'reason': 'killed_by_parent' if row['killed_by_parent'] else f"exit_code_{row['exit_code']}",
                                             'output_tail': row['output_tail']})
                        if not row['killed_by_parent']:
                            raise SystemExit(f'worker failed: {mode} {session} {entry} {name}; investigate before resuming')
        append(out / 'driver.jsonl', {'time': time.strftime('%Y-%m-%dT%H:%M:%S'), 'session_done': session})


def check(plan_path, out):
    plan, entries = check_plan(plan_path, out)
    n = verify_sources(plan, entries)
    print(json.dumps({'locked_files': len(plan['locked']), 'source_artifacts_verified': n, 'entries': len(entries),
                      'units_a': plan['sessions'] * len(entries) * len(METHODS_A),
                      'units_b': plan['sessions'] * len(entries) * len(instances_b(plan['q_source']['seeds']))}))


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--worker':
        kind, plan_path, out = sys.argv[2:5]
        plan = yaml.safe_load(open(plan_path, encoding='utf-8'))
        rest = sys.argv[5:]
        {'prep_dp_full': lambda: worker_prep_dp_full(plan, out, *rest), 'prep_pool': lambda: worker_prep_pool(plan, out, *rest),
         'measure_a': lambda: worker_a(plan, out, *rest), 'measure_b': lambda: worker_b(plan, out, *rest)}[kind]()
    else:
        parser = argparse.ArgumentParser()
        parser.add_argument('mode', choices=('check', 'prepare', 'measure'))
        parser.add_argument('plan')
        parser.add_argument('out')
        a = parser.parse_args()
        {'check': check, 'prepare': prepare, 'measure': measure}[a.mode](a.plan, a.out)
