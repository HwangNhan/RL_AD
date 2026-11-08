"""Goal-A v3 batch runner. Jobs fail closed; Q tables remain in memory."""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone

import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'scripts'))
from rl_goal_a_v3_lock import DATASET, OUT, sha  # noqa: E402

PLAN = OUT / 'CODE_COMPLETION_PLAN.json'
LOCKED = OUT / 'integrity_before_phase_b.json'
RUNTIME_LOCK = OUT / 'PHASE_B_SOURCE_LOCK.json'
RUNS = ROOT / 'outputs/review3/rl_goal_a_v3_memory_v2/runs'
LOCK = RUNS / 'runner.lock'
TIMEOUT_SECONDS = 4 * 3600
_PROCESSES = set()
_PROCESS_LOCK = threading.Lock()


def phase(name, **counts):
    if os.environ.get('GOAL_A_V3_PROFILE_MEMORY') != '1':
        return
    directory = Path(os.environ.get('GOAL_A_V3_DIAGNOSIS_DIR', ROOT / 'outputs/review3/rl_goal_a_v3_memory_v2'))
    directory.mkdir(parents=True, exist_ok=True)
    process = psutil.Process()
    memory = process.memory_info()
    event = {'pid': process.pid, 'phase': name, 'time_utc': datetime.now(timezone.utc).isoformat(),
             'monotonic': time.monotonic(), 'rss_bytes': memory.rss,
             'peak_rss_bytes': getattr(memory, 'peak_wset', memory.rss),
             'available_bytes': psutil.virtual_memory().available, **counts}
    with (directory / f'phase_events_{process.pid}.jsonl').open('a', encoding='utf-8') as stream:
        stream.write(json.dumps(event, sort_keys=True) + '\n')
    target = directory / f'phase_current_{process.pid}.json'
    temporary = target.with_suffix('.tmp')
    temporary.write_text(json.dumps(event, sort_keys=True), encoding='utf-8')
    os.replace(temporary, target)


def load_plan():
    frozen = json.loads(LOCKED.read_text(encoding='utf-8'))
    if sha(PLAN) != frozen['plan_sha256']:
        raise RuntimeError('locked plan SHA mismatch')
    plan = json.loads(PLAN.read_text(encoding='utf-8'))
    for name, expected in frozen['phase_a_source_sha256'].items():
        if sha(ROOT / name) != expected:
            raise RuntimeError('locked Phase-A source mismatch: ' + name)
    runtime = json.loads(RUNTIME_LOCK.read_text(encoding='utf-8'))
    if runtime['plan_sha256'] != frozen['plan_sha256']:
        raise RuntimeError('runtime lock does not match plan')
    for name, expected in runtime['files'].items():
        if sha(ROOT / name) != expected:
            raise RuntimeError('locked Phase-B source mismatch: ' + name)
    return plan


def jobs(plan, kind):
    entries = plan['smoke_entries'] if kind == 'smoke' else plan['entries']
    seeds = plan['smoke_manifest_seeds'] if kind == 'smoke' else plan['full_manifest_seeds']
    return [(kind, int(seed), str(entry)) for seed in seeds for entry in entries]


def row_path(kind, manifest, entry):
    return RUNS / 'rows' / f'{kind}_{int(manifest)}_{entry}.json'


def valid_row(path):
    marker = path.with_suffix('.sha256')
    if not path.is_file() or not marker.is_file():
        return False
    try:
        row = json.loads(path.read_text(encoding='utf-8'))
        return marker.read_text(encoding='ascii').strip() == sha(path) and row['status'] == 'complete'
    except (OSError, ValueError, KeyError):
        return False


def job_valid(path, job, plan):
    if not valid_row(path):
        return False
    try:
        row = json.loads(path.read_text(encoding='utf-8'))
        if ((row.get('kind'), row.get('manifest_seed'), str(row.get('entry'))) != job
                or row.get('plan_sha256') != sha(PLAN) or row.get('dataset_sha256') != plan['dataset_sha256']
                or row.get('runtime_lock_sha256') != sha(RUNTIME_LOCK)
                or not row.get('invariants') or not all(row['invariants'].values())):
            return False
        if row.get('task_status') in ('goal_at_start', 'structurally_unreachable', 'no_path_within_8'):
            return not row.get('q_runs')
        seeds = [plan['smoke_q_seed']] if job[0] == 'smoke' else plan['q_seeds']
        return (row.get('task_status') == 'valid'
                and sorted(q['seed'] for q in row['q_runs']) == sorted(seeds)
                and all(len(q['q_sha256']) == 64 for q in row['q_runs'])
                and all('__GOAL_A_V3_VOLUNTARY_STOP__' not in item['removed']
                        for item in row['remediation'].values()))
    except (KeyError, ValueError, TypeError, OSError):
        return False


def atomic_write(path, row):
    path.parent.mkdir(parents=True, exist_ok=True)
    if valid_row(path):
        raise FileExistsError('completed job is immutable: ' + str(path))
    if path.exists() or path.with_suffix('.sha256').exists():
        raise FileExistsError('corrupt/incomplete job must be quarantined first: ' + str(path))
    data = (json.dumps(row, sort_keys=True, ensure_ascii=False, allow_nan=False) + '\n').encode('utf-8')
    tmp = path.with_name(path.name + f'.{os.getpid()}.tmp')
    marker = path.with_suffix('.sha256')
    marker_tmp = marker.with_name(marker.name + f'.{os.getpid()}.tmp')
    with tmp.open('xb') as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(tmp, path)
    with marker_tmp.open('x', encoding='ascii') as stream:
        stream.write(hashlib.sha256(data).hexdigest() + '\n')
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(marker_tmp, marker)


def quarantine_invalid(path, *, force=False):
    if valid_row(path) and not force:
        return
    directory = RUNS / 'quarantine'
    directory.mkdir(parents=True, exist_ok=True)
    for item in (path, path.with_suffix('.sha256')):
        if item.exists():
            item.rename(directory / f'{time.time_ns()}_{item.name}')


def process_alive(pid, created):
    try:
        return psutil.pid_exists(pid) and abs(psutil.Process(pid).create_time() - created) < 0.1
    except psutil.NoSuchProcess:
        return False
    except psutil.AccessDenied:
        return True


def acquire_lock():
    RUNS.mkdir(parents=True, exist_ok=True)
    if LOCK.exists():
        held = json.loads(LOCK.read_text(encoding='utf-8'))
        if process_alive(held['pid'], held['created']):
            raise RuntimeError('another runner holds lock')
        archive = RUNS / 'quarantine'
        archive.mkdir(parents=True, exist_ok=True)
        LOCK.rename(archive / f'{time.time_ns()}_stale_runner.lock')
    body = {'pid': os.getpid(), 'created': psutil.Process().create_time(), 'started': time.time()}
    with LOCK.open('x', encoding='utf-8') as stream:
        json.dump(body, stream)
    return body


def release_lock(body):
    if LOCK.exists() and json.loads(LOCK.read_text(encoding='utf-8')) == body:
        LOCK.unlink()


def policy_for_q(env, table):
    from rladpath.env.goal_a_v3.training import TrainView
    view = TrainView(env)
    def choose(state):
        legal = view.legal_actions(state)
        if not legal:
            return None
        row = table.get(env.decision_key(state), {})
        return min(legal, key=lambda a: (-row.get(a, 0.0), a))
    return choose


def plain(metrics):
    return {k: v for k, v in metrics.items() if k not in ('choose', 'stats')}


def run_job(plan, kind, manifest_seed, tail):
    from rladpath.env.goal_a_v3 import baselines, choke, exact, training
    from rladpath.env.goal_a_v3.facts import facts_from_loaded_data, research_loaded_data
    from rladpath.env.goal_a_v3.model import V3Base, V3GroundedEnv, remove_edges, universe
    from rladpath.env.goal_a_v3.reachability import bounded_shortest_distance
    from rl_goal_a_v3_topology import cached_topology, compute_topology
    from rladpath.training.grounded_telemetry_v2 import q_sha256
    started = time.monotonic()
    phase('process_start', entry=tail, manifest_seed=manifest_seed)
    phase('dataset_load')
    loaded, _ = research_loaded_data(ROOT / DATASET)
    phase('facts_index_construction')
    facts = facts_from_loaded_data(loaded)
    candidates = [p for p in facts.types if isinstance(p, str) and p.endswith('-' + tail) and facts.types[p] == 'User']
    if len(candidates) != 1:
        raise ValueError(f'entry {tail} matched {len(candidates)} users')
    entry, target = candidates[0], plan['target']
    fingerprint = {'entry': entry, 'target': target, 'dataset_sha256': plan['dataset_sha256'],
                   'plan_sha256': sha(PLAN), 'runtime_lock_sha256': sha(RUNTIME_LOCK),
                   'cap': plan['max_horizon_search']}
    phase('topology_cache')
    topology, cache_hit = cached_topology(RUNS / 'topology_cache', tail, fingerprint,
        lambda: compute_topology(facts, entry, target, plan['max_horizon_search'], phase=phase))
    d_full = topology['d_star']
    row = {'schema': 'goal-a-v3-job-v1', 'model_version': 'a3-capabilities-v3-goal-a', 'kind': kind,
           'entry': tail, 'entry_sid': entry, 'target': target, 'manifest_seed': manifest_seed,
           'dataset_sha256': plan['dataset_sha256'], 'plan_sha256': sha(PLAN),
           'runtime_lock_sha256': sha(RUNTIME_LOCK),
           'group': next((str(g) for g, members in plan['groups'].items() if tail in map(str, members)), None),
           'structurally_reachable': topology['structurally_reachable'], 'd_star': d_full,
           'topology_proof': topology['proof'], 'topology_cache_hit': cache_hit}
    if d_full is None:
        row.update(status='complete', task_status='structurally_unreachable' if not topology['structurally_reachable'] else 'no_path_within_8',
                   horizon=None, q_runs=[], invariants={'topology_equivalent': True})
        row['runtime_seconds'] = time.monotonic() - started
        row['completed_at'] = datetime.now(timezone.utc).isoformat()
        return row
    if d_full == 0:
        row.update(status='complete', task_status='goal_at_start', horizon=None, q_runs=[], invariants={'topology_equivalent': True},
                   completed_at=datetime.now(timezone.utc).isoformat())
        return row
    horizon = d_full + 1
    phase('action_universe_sliced', d_star=d_full, horizon=horizon)
    slice_h = V3Base(facts, entry, target, horizon, sliced=True)
    slice_actions, slice_states = universe(slice_h, horizon)
    phase('action_universe_full', sliced_actions=len(slice_actions), sliced_states=slice_states)
    full_h = V3Base(facts, entry, target, horizon, sliced=False)
    all_actions, full_states = universe(full_h, horizon)
    from rladpath.env.goal_a_v3.adapter import build_v3_manifest
    phase('manifest_construction', full_actions=len(all_actions), full_states=full_states)
    common_manifest = build_v3_manifest(all_actions, manifest_seed, scope={'model': 'a3-capabilities-v3-goal-a'})
    phase('environment_construction')
    env = V3GroundedEnv(facts, entry, target, horizon, common_manifest, slice_actions, sliced=True)
    full_env = V3GroundedEnv(facts, entry, target, horizon, common_manifest, all_actions, sliced=False)
    phase('exact_dp_sliced')
    dp = exact.solve(env)
    phase('exact_dp_full', dp_states=dp['stats'].get('decision_states'))
    full_dp = exact.solve(full_env)
    if abs(dp['value'] - full_dp['value']) > 1e-12:
        raise RuntimeError('full/sliced exact value differs')
    if abs(exact.evaluate(env, dp['choose'])['return'] - dp['value']) > 1e-9:
        raise RuntimeError('DP policy and exact evaluator disagree')
    del full_dp, full_env, all_actions, full_h
    phase('dijkstra')
    path = baselines.shortest_path(env)
    def dijkstra(state):
        if state.failed_actions or path is None:
            return None
        index = horizon - state.ad_state.remaining_steps
        return path[index] if index < len(path) else None
    phase('greedy_and_baseline_evaluation')
    greedy = baselines.Greedy(env)
    base_policies = {'dp': dp['choose'], 'dijkstra': dijkstra, 'greedy': greedy}
    metrics = {name: plain(exact.evaluate(env, policy)) for name, policy in base_policies.items()}
    phase('choke_occupancy')
    dp_occ = choke.exact_policy_occupancy(env, dp['choose'])['edge_attempt_occupancy']

    def measure_remediation(chooser):
        phase('remediation')
        occupancy = choke.exact_policy_occupancy(env, chooser)['edge_attempt_occupancy']
        chosen, padding = choke.rank_edges(env, occupancy, plan['choke_budget'])
        after_env = remove_edges(env, chosen)
        after = plain(exact.solve(after_env))
        reach, _ = bounded_shortest_distance(after_env.base_env, horizon)
        return {'removed': chosen, 'blocked_edge_count': len(chosen), 'padding': padding,
                'delta_V': dp['value'] - after['value'],
                'delta_P_goal': metrics['dp']['p_goal'] - after['p_goal'],
                'delta_P_detected': after['p_detected'] - metrics['dp']['p_detected'],
                'bounded_reachable': reach is not None,
                'alternative_edge_coverage': choke.alternative_edge_coverage(env, dp_occ, chosen)}

    remediation = {name: measure_remediation(chooser) for name, chooser in base_policies.items()}
    q_runs = []
    seeds = [plan['smoke_q_seed']] if kind == 'smoke' else plan['q_seeds']
    for seed in seeds:
        begin = time.monotonic()
        phase('q_training', seed=seed)
        table, telemetry = training.train(env, seed, plan['hp'], plan['episodes'])
        choose = policy_for_q(env, table)
        phase('exact_q_policy_evaluation', q_states=len(table), q_pairs=sum(len(r) for r in table.values()))
        evaluation = plain(exact.evaluate(env, choose))
        if evaluation['return'] > dp['value'] + 1e-9:
            raise RuntimeError('Q exceeds DP')
        digest = q_sha256(table)
        if kind == 'smoke':
            repeated, _ = training.train(env, seed, plan['hp'], plan['episodes'])
            if q_sha256(repeated) != digest:
                raise RuntimeError('smoke Q SHA not reproducible')
            del repeated
        window = 1000
        returns = telemetry['episode_returns']
        successes = telemetry['episode_successes']
        curves = [{'episode': min(i + window, len(returns)),
                   'mean_training_return': sum(returns[i:i + window]) / len(returns[i:i + window]),
                   'success_rate': sum(successes[i:i + window]) / len(successes[i:i + window])}
                  for i in range(0, len(returns), window)]
        q_runs.append({'seed': seed, 'q_sha256': digest, **evaluation, 'learning_curve': curves,
                       'training_seconds': time.monotonic() - begin,
                       'episode_end_reasons': telemetry['episode_end_reasons']})
        remediation['q_' + str(seed)] = measure_remediation(choose)
        del choose, table, telemetry
    row.update(status='complete', task_status='valid', horizon=horizon, edge_count=len(slice_actions),
               state_count=slice_states, full_state_count=full_states, manifest_sha256=common_manifest['sha256'],
               metrics=metrics, q_runs=q_runs, remediation=remediation,
               invariants={'topology_equivalent': True, 'full_sliced_exact': True, 'q_below_dp': True,
                           'dp_policy_identity': True},
               runtime_seconds=time.monotonic() - started)
    if kind == 'smoke':
        row['invariants']['smoke_reproducible'] = True
    row['completed_at'] = datetime.now(timezone.utc).isoformat()
    phase('cleanup_end', runtime_seconds=row['runtime_seconds'])
    memory = psutil.Process().memory_info()
    row['peak_ram_bytes'] = getattr(memory, 'peak_wset', None)
    return row


def smoke_ready(plan):
    for job in jobs(plan, 'smoke'):
        path = row_path(*job)
        if not job_valid(path, job, plan):
            return False
        row = json.loads(path.read_text(encoding='utf-8'))
        if ((row.get('kind'), row.get('manifest_seed'), str(row.get('entry'))) != job
                or row.get('plan_sha256') != sha(PLAN) or row.get('dataset_sha256') != plan['dataset_sha256']
                or row.get('task_status') != 'valid' or len(row.get('q_runs', [])) != 1
                or row['q_runs'][0].get('seed') != plan['smoke_q_seed']
                or not row.get('invariants') or not all(row['invariants'].values())):
            return False
    return True


def status(plan):
    out = {}
    for kind in ('smoke', 'full'):
        planned = jobs(plan, kind)
        paths = [row_path(*job) for job in planned]
        good = [p for job, p in zip(planned, paths) if job_valid(p, job, plan)]
        out[kind] = {'completed_jobs': len(good), 'total_jobs': len(paths),
                     'completed_q_runs': sum(len(json.loads(p.read_text(encoding='utf-8')).get('q_runs', [])) for p in good),
                     'corrupt_or_incomplete': sum((p.exists() or p.with_suffix('.sha256').exists()) and not job_valid(p, job, plan) for job, p in zip(planned, paths))}
    out['lock'] = json.loads(LOCK.read_text(encoding='utf-8')) if LOCK.exists() else None
    progress = RUNS / 'progress.json'
    out['progress'] = json.loads(progress.read_text(encoding='utf-8')) if progress.exists() else None
    out['plan_sha256'] = sha(PLAN)
    out['runtime_lock_sha256'] = sha(RUNTIME_LOCK)
    return out


def orchestrate(plan, kind, workers, selected=None):
    if kind == 'full' and not smoke_ready(plan):
        raise RuntimeError('smoke gate not complete')
    held = acquire_lock()
    start = time.monotonic()
    failures = []
    stopping = threading.Event()
    progress_lock = threading.Lock()
    progress_path = RUNS / 'progress.json'

    def publish():
        with progress_lock:
            with _PROCESS_LOCK:
                pids = sorted(p.pid for p in _PROCESSES if p.poll() is None)
            planned = jobs(plan, kind)
            paths = [row_path(*job) for job in planned]
            done = [p for job, p in zip(planned, paths) if job_valid(p, job, plan)]
            elapsed = time.monotonic() - start
            pending_count = len(paths) - len(done)
            estimate = elapsed / len(done) * pending_count if done else None
            payload = {'kind': kind, 'completed_jobs': len(done), 'total_jobs': len(paths),
                       'completed_q_runs': sum(len(json.loads(p.read_text(encoding='utf-8')).get('q_runs', [])) for p in done),
                       'failed': failures, 'running_worker_pids': pids, 'orchestrator_pid': held['pid'],
                       'elapsed_seconds': elapsed, 'estimated_remaining_seconds': estimate,
                       'estimate_note': 'estimate, not a guarantee', 'last_update': datetime.now(timezone.utc).isoformat()}
            temp = progress_path.with_suffix('.tmp')
            temp.write_text(json.dumps(payload, sort_keys=True), encoding='utf-8')
            os.replace(temp, progress_path)
    try:
        pending = []
        for job in (selected if selected is not None else jobs(plan, kind)):
            path = row_path(*job)
            if not job_valid(path, job, plan):
                quarantine_invalid(path, force=True)
                pending.append(job)
        def execute(job):
            if stopping.is_set():
                return {'exit_code': None, 'termination_source': 'external_termination'}
            from rl_goal_a_v3_worker import run_observed
            def on_start(process):
                with _PROCESS_LOCK:
                    _PROCESSES.add(process)
                publish()
            def on_finish(process):
                with _PROCESS_LOCK:
                    _PROCESSES.discard(process)
            attempt = RUNS / 'worker_logs' / ('_'.join(map(str, job)) + '_' + str(time.time_ns()))
            try:
                staged = attempt / 'candidate.json'
                result = run_observed([sys.executable, '-u', '-X', 'faulthandler', str(Path(__file__).resolve()),
                                       '_job', *map(str, job)], attempt, timeout_seconds=TIMEOUT_SECONDS,
                                      memory_limit_bytes=3 * 1024 ** 3, phase_dir=RUNS.parent,
                                      extra_env={'GOAL_A_V3_PROFILE_MEMORY': '1', 'GOAL_A_V3_STAGED_ROW': str(staged)},
                                      cancel_event=stopping, on_start=on_start, on_finish=on_finish)
                if result['termination_source'] == 'completed' and result['exit_code'] == 0:
                    if not job_valid(staged, job, plan):
                        result.update(exit_code=None, termination_source='unknown', error='worker candidate invalid')
                    else:
                        atomic_write(row_path(*job), json.loads(staged.read_text(encoding='utf-8')))
                return result
            finally:
                publish()
        pool = concurrent.futures.ThreadPoolExecutor(max_workers=workers)
        futures = {pool.submit(execute, job): job for job in pending}
        try:
            for future in concurrent.futures.as_completed(futures):
                result = future.result()
                if result['termination_source'] != 'completed' or result['exit_code'] != 0:
                    failures.append({'job': futures[future], 'exit_code': result['exit_code'],
                                     'termination_source': result['termination_source'],
                                     'stdout': result.get('stdout'), 'stderr': result.get('stderr')})
                    publish()
                    raise RuntimeError(f"job failed: {futures[future]} exit={result['exit_code']} "
                                       f"source={result['termination_source']} logs={result.get('stderr')}")
                publish()
                print(json.dumps(status(plan)), flush=True)
        except BaseException:
            stopping.set()
            for future in futures:
                future.cancel()
            raise
        finally:
            pool.shutdown(wait=True, cancel_futures=True)
            publish()
    finally:
        release_lock(held)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['smoke', 'full', 'status', 'resume', '_job'])
    parser.add_argument('job', nargs='*')
    parser.add_argument('--workers', type=int, default=8)
    parser.add_argument('--only-entry')
    parser.add_argument('--only-manifest', type=int)
    parser.add_argument('--profile-memory', action='store_true')
    args = parser.parse_args(argv)
    plan = load_plan()
    if args.command == 'status':
        print(json.dumps(status(plan), indent=2))
    elif args.command == '_job':
        kind, seed, entry = args.job
        if not LOCK.exists():
            raise RuntimeError('internal job requires an active orchestrator lock')
        owner = json.loads(LOCK.read_text(encoding='utf-8'))
        if not process_alive(owner['pid'], owner['created']) or psutil.Process().ppid() != owner['pid']:
            raise RuntimeError('internal job must be launched by the locked orchestrator')
        if (kind, int(seed), entry) not in jobs(plan, kind):
            raise ValueError('job is not in locked plan')
        staged = os.environ.get('GOAL_A_V3_STAGED_ROW')
        if not staged:
            raise RuntimeError('internal job requires a staged output destination')
        atomic_write(Path(staged), run_job(plan, kind, int(seed), entry))
    else:
        if args.workers < 1:
            raise ValueError('workers must be positive')
        if args.command in ('full', 'resume'):
            subprocess.run([sys.executable, '-B', str(ROOT / 'scripts/run_rl_goal_a_v3_pipeline_tests.py')], cwd=ROOT, check=True)
        kind = 'full' if args.command == 'full' or (args.command == 'resume' and smoke_ready(plan)) else 'smoke'
        selected = None
        if args.only_entry is not None or args.only_manifest is not None:
            if kind != 'smoke' or args.only_entry is None or args.only_manifest is None:
                raise ValueError('single-case selection requires smoke, entry and manifest')
            selected = [job for job in jobs(plan, kind) if job[1] == args.only_manifest and job[2] == args.only_entry]
            if len(selected) != 1:
                raise ValueError('selected case is not in the locked smoke plan')
        if args.profile_memory:
            if args.workers != 1:
                raise ValueError('memory profiling requires one worker')
            os.environ['GOAL_A_V3_PROFILE_MEMORY'] = '1'
        orchestrate(plan, kind, args.workers, selected=selected)


if __name__ == '__main__':
    main()
