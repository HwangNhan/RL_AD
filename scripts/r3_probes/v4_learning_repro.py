"""Supplementary learning-curve + reproduction check for Goal A V4 (15 runs; NOT part of the registered 615).

usage:
  python scripts/r3_probes/v4_learning_repro.py plan          # write PLAN.json (+ .sha256); refuses to change an existing plan
  python scripts/r3_probes/v4_learning_repro.py gate          # checkpoint-hook determinism gate (fixture, 3,000 episodes)
  python scripts/r3_probes/v4_learning_repro.py run [--max N] # sequential runner, 1 worker, resumable; one runner at a time
  python scripts/r3_probes/v4_learning_repro.py finalize      # build CSVs + MANIFEST.json from complete runs only

Training path is the one of the registered runs, imported (never copied):
  research_runner.validate_task -> C5 hyper-parameters (config SHA checked) -> facts_from_adsynth -> analysis.analyze_research
  -> goal_a_v3.training.train -> q_trainer_counted.train_counted (counter_mode c5_shared).
Observation only, inside the job process:
  * goal_a_v3.training.TrainView is replaced by CheckpointView, whose initial_state() returns the parent's initial_state()
    unchanged and, when called by train_counted at an episode boundary that is a checkpoint, READS the trainer frame
    (q_table, epsilon, totals, episode_returns/successes, RNG states via getstate()) and writes a snapshot.
    No RNG draw, no Q update, no action, no change of call order.
  * goal_a_v3.training.train is wrapped to arm the observer and to keep the final table + telemetry it already returns.
  Snapshot = gzip(pickle.dumps(q_table, protocol=4)); sha256 of the pickle bytes IS the project's q_sha256.
Checkpoint evaluation runs after training, in the same process, on the unpatched TrainView with exact.evaluate (no sampling,
no trainer RNG, no learning): greedy policy min(legal, key=(-Q, action_id)) exactly as analysis._analyze_task.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import os
import pickle
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
OUT = ROOT / 'outputs/review3/rl_goal_a_v4_learning_repro_v1'
RUNS = OUT / 'runs'
V4 = ROOT / 'outputs/review3/rl_goal_a_v4_completion_v1'
FULL_PLAN = V4 / 'FULL_PLAN_V4.json'
ROWS = V4 / 'full_runs_v4/rows'
CONFIG = ROOT / 'configs/grounded_v2_c5_freeze.yaml'
EVERY = 1000
TOLERANCE = 1e-9  # declared before running: the evaluator's own Q <= DP invariant tolerance (analysis._analyze_task)
METRIC_KEYS = ('return', 'value', 'p_goal', 'p_detected', 'p_stop', 'expected_real_actions')
METHODS = ('q', 'dp', 'dijkstra', 'greedy')
SOURCES = ('src/rladpath/training/q_trainer_counted.py', 'src/rladpath/env/goal_a_v3/training.py',
           'src/rladpath/env/goal_a_v4/analysis.py', 'src/rladpath/env/goal_a_v4/research_runner.py',
           'src/rladpath/training/grounded_telemetry_v2.py', 'src/rladpath/runtime/supervisor.py',
           'src/rladpath/runtime/process_tree.py', 'src/rladpath/runtime/event_wrapper.py',
           'scripts/r3_probes/v4_learning_repro.py', 'configs/grounded_v2_c5_freeze.yaml')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat()


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f'.{os.getpid()}.tmp')
    with tmp.open('w', encoding='utf-8', newline='\n') as f:
        json.dump(value, f, indent=1, sort_keys=True, allow_nan=False)
        f.write('\n')
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def load_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


# ---------------------------------------------------------------- plan
def build_plan():
    full = load_json(FULL_PLAN)
    tasks = load_json(ROOT / full['task_plan'])['tasks']
    profiles = ('ACL_PROFILE', 'KERBEROS_PROFILE', 'GPO_PROFILE', 'MIXED_PROFILE', 'FULL_PROFILE')
    from rladpath.env.goal_a_v4.analysis import model_source_digest
    runs = []
    for profile in profiles:
        index = min(i for i, t in enumerate(tasks) if t['profile'] == profile)
        for ms in full['manifest_seeds']:
            qs = min(full['q_seeds'])
            row = ROWS / f'task_{index}_m{ms}_q{qs}.json'
            original = load_json(row)
            runs.append({'run_id': f'task{index}_m{ms}_q{qs}', 'profile': profile, 'task_index': index, 'manifest_seed': ms,
                         'q_seed': qs, 'entry': tasks[index]['entry'], 'target': tasks[index]['target'],
                         'original_row': str(row.relative_to(ROOT)).replace('\\', '/'), 'original_row_sha256': sha(row),
                         'original_q_sha256': original['q_sha256'],
                         'original_metrics': {m: {k: original['metrics'][m][k] for k in METRIC_KEYS} for m in METHODS}})
    return {
        'schema': 'goal-a-v4-learning-repro-plan-v1', 'created_utc': now(),
        'status_statement': 'Supplementary check planned AFTER the 615 registered results existed. Not a pre-registration; '
                            'its 15 runs are not added to the 615.',
        'label': 'Chẩn đoán học bổ sung — 15 lượt, không thuộc bộ 615 lượt gốc.',
        'sample_rule': 'per profile (ACL, KERBEROS, GPO, MIXED, FULL): smallest task_index of that profile in TASK_PLAN_V4; '
                       'all 3 registered manifest seeds; the smallest official Q seed. Not chosen by any result.',
        'sample_check': {'profiles': len(profiles), 'manifests_per_task': len(full['manifest_seeds']), 'q_seeds': 1,
                         'runs': len(runs)},
        'identity': {'dataset': full['dataset'], 'dataset_sha256': full['dataset_sha256'], 'task_plan': full['task_plan'],
                     'task_plan_sha256': full['task_plan_sha256'], 'full_plan_sha256': sha(FULL_PLAN),
                     'config': 'configs/grounded_v2_c5_freeze.yaml', 'config_sha256': full['config_sha256'],
                     'model_version': full['model_version'], 'model_source_digest': model_source_digest(),
                     'registered_model_source_digest': full['model_source_digest'],
                     'sources_sha256': {p: sha(ROOT / p) for p in SOURCES}},
        'training': {'episodes': full['episodes'], 'horizon': full['horizon'], 'trainer': 'q_trainer_counted.train_counted c5_shared',
                     'hyper_parameters': 'configs/grounded_v2_c5_freeze.yaml hyper_parameters (unchanged)'},
        'checkpoints': {'episodes': list(range(0, full['episodes'] + 1, EVERY)), 'count': full['episodes'] // EVERY + 1,
                        'meaning': 'state after N completed episodes (incl. reverse replay and epsilon decay of episode N); '
                                   '0 = empty table before training; 50000 = the table returned by the trainer',
                        'format': 'gzip(pickle protocol 4 of the Q-table); sha256(pickle bytes) == q_sha256',
                        'train_blocks': 'reward sum / count / successes per block of 1,000 consecutive training episodes'},
        'checkpoint_evaluation': 'after training; exact.evaluate on the same task/manifest env; greedy policy '
                                 'min(legal, key=(-Q[a] default 0.0, action_id)) as analysis._analyze_task; checkpoint 0 '
                                 'uses that same tie-break on an empty table; no learning, no trainer RNG',
        'comparison_rule': {'q_sha256': 'exact string equality with the original row',
                            'metrics': f'abs(new - original) <= {TOLERANCE} for every metric of q, dp, dijkstra, greedy',
                            'row': 'canonical JSON equality of the whole result row (reported separately)',
                            'tolerance_source': 'analysis._analyze_task: Q return must not exceed DP by more than 1e-9',
                            'states_reported_separately': ['q_sha_match', 'metrics_within_tolerance', 'row_identical']},
        'resources': {'workers': 1, 'timeout_seconds': 1800, 'ram_guard_bytes': 3221225472,
                      'source': 'FULL_PLAN_V4 resources (unchanged); supervisor rladpath.runtime.supervisor.run_supervised'},
        'resume_rule': 'a run is skipped only if runs/<id>/RUN_DONE.json lists sha256 of every file in runs/<id>/ and they '
                       'match, with the same plan sha256 and source digests; partial staging folders are moved to quarantine',
        'stop_rule': 'if the FIRST run does not match the original Q SHA, stop all runs and investigate; no seed/task change',
        'runs': runs,
    }


def cmd_plan():
    path = OUT / 'PLAN.json'
    plan = build_plan()
    if path.exists():
        old = load_json(path)
        if {k: v for k, v in old.items() if k != 'created_utc'} != {k: v for k, v in plan.items() if k != 'created_utc'}:
            raise SystemExit('PLAN.json exists and differs; refusing to change a plan')
        print('PLAN.json unchanged', sha(path))
        return
    write_json(path, plan)
    (OUT / 'PLAN.sha256').write_text(sha(path) + '\n', encoding='utf-8')
    print('PLAN.json written', sha(path), len(plan['runs']), 'runs')


def plan_checked():
    path = OUT / 'PLAN.json'
    if sha(path) != (OUT / 'PLAN.sha256').read_text().strip():
        raise SystemExit('PLAN.json sha256 mismatch')
    plan = load_json(path)
    for p, digest in plan['identity']['sources_sha256'].items():
        if sha(ROOT / p) != digest:
            raise SystemExit(f'source changed since PLAN: {p}')
    return plan, sha(path)


# ---------------------------------------------------------------- observation hooks (job process only)
class Observer:
    def __init__(self, folder, every):
        self.folder, self.every, self.armed = Path(folder), every, False
        self.records, self.final = [], None
        self.folder.mkdir(parents=True, exist_ok=True)

    def _snapshot(self, episode, table):
        data = pickle.dumps(table, protocol=4)
        digest = hashlib.sha256(data).hexdigest()
        name = f'ep_{episode:05d}.pkl.gz'
        with open(self.folder / name, 'wb') as raw, gzip.GzipFile(fileobj=raw, mode='wb', compresslevel=6, mtime=0) as f:
            f.write(data)
        return name, digest, len(data)

    def capture(self, frame_locals):
        totals = frame_locals['totals']
        done = totals['episodes_completed']
        if done % self.every:
            return
        returns, successes = frame_locals['episode_returns'], frame_locals['episode_successes']
        name, digest, size = self._snapshot(done, frame_locals['q_table'])
        block = returns[done - self.every:done] if done else []
        rngs = {k: hashlib.sha256(repr(frame_locals[k].getstate()).encode()).hexdigest()
                for k in ('rng', 'choice_rng', 'outcome_rng')}
        self.records.append({'episode': done, 'file': name, 'q_sha256': digest, 'pickle_bytes': size,
                             'q_states': len(frame_locals['q_table']), 'epsilon_next_episode': frame_locals['epsilon'],
                             'totals': dict(totals), 'block_reward_sum': sum(block), 'block_episodes': len(block),
                             'block_successes': sum(successes[done - self.every:done]) if done else 0,
                             'rng_state_sha256': rngs, 'source': 'trainer frame at the start of the next episode'})

    def finish(self, table, telemetry):
        episodes = telemetry['episodes_completed']
        name, digest, size = self._snapshot(episodes, table)
        returns, successes = telemetry['episode_returns'], telemetry['episode_successes']
        block = returns[episodes - self.every:episodes]
        self.records.append({'episode': episodes, 'file': name, 'q_sha256': digest, 'pickle_bytes': size,
                             'q_states': len(table), 'epsilon_next_episode': None,
                             'totals': {k: telemetry[k] for k in ('environment_steps', 'online_q_updates', 'replay_q_updates',
                                                                   'episodes_started', 'episodes_completed', 'successful_episodes')},
                             'block_reward_sum': sum(block), 'block_episodes': len(block),
                             'block_successes': sum(successes[episodes - self.every:episodes]),
                             'rng_state_sha256': None, 'source': 'table returned by the trainer'})
        self.final = {'episode_returns_sha256': hashlib.sha256(json.dumps(returns).encode()).hexdigest(),
                      'episode_returns_sum': sum(returns), 'episodes': episodes,
                      'environment_steps': telemetry['environment_steps'], 'total_q_updates': telemetry['total_q_updates'],
                      'blocks': [{'start': s, 'end': s + self.every, 'reward_sum': sum(returns[s:s + self.every]),
                                  'episodes': len(returns[s:s + self.every]), 'successes': sum(successes[s:s + self.every])}
                                 for s in range(0, episodes, self.every)]}


def install_hooks(observer):
    """Patch only module attributes looked up at call time inside THIS process. Returns an undo function."""
    from rladpath.env.goal_a_v3 import training
    from rladpath.training import q_trainer_counted
    original_view, original_train = training.TrainView, training.train
    trainer_code = q_trainer_counted.train_counted.__code__

    class CheckpointView(original_view):
        def initial_state(self):
            if observer.armed:
                caller = sys._getframe(1)
                if caller.f_code is trainer_code:
                    observer.capture(caller.f_locals)
            return self._env.initial_state()

    def train(env, seed, hp, episodes, filtered=True):
        observer.armed = True
        try:
            table, telemetry = original_train(env, seed, hp, episodes, filtered)
        finally:
            observer.armed = False
        observer.finish(table, telemetry)
        return table, telemetry

    training.TrainView, training.train = CheckpointView, train

    def undo():
        training.TrainView, training.train = original_view, original_train
    return undo


# ---------------------------------------------------------------- one job
def load_inputs(plan, run):
    import yaml
    from rladpath.env.goal_a_v4.facts import facts_from_adsynth
    from rladpath.env.goal_a_v4.research_runner import CONFIG_SHA, validate_task
    ident = plan['identity']
    task = validate_task(ROOT / ident['dataset'], ROOT / ident['task_plan'], run['task_index'], run['manifest_seed'],
                         ident['task_plan_sha256'])
    if sha(CONFIG) != CONFIG_SHA or CONFIG_SHA != ident['config_sha256']:
        raise SystemExit('frozen config mismatch')
    hp = yaml.safe_load(CONFIG.read_text(encoding='utf8'))['hyper_parameters']
    facts, _ = facts_from_adsynth(ROOT / ident['dataset'])
    return task, hp, facts


def research_result(facts, task, hp, run, episodes, plan):
    """Exactly research_runner.main's computation and row fields."""
    from rladpath.env.goal_a_v4.analysis import analyze_research
    from rladpath.env.goal_a_v4.research_runner import CONFIG_SHA
    result = analyze_research(facts, task['entry'], task['target'], dataset_sha256=task['dataset_sha256'], profile=task['profile'],
                              manifest_seed=run['manifest_seed'], q_seed=run['q_seed'], hp=hp, episodes=episodes)
    result.update(plan_sha256=plan['identity']['task_plan_sha256'], config_sha256=CONFIG_SHA, task_index=run['task_index'],
                  diagnostic=episodes != 50000, dataset_source='ADSynth-derived synthetic V2', a3_used=False)
    return result


def evaluate_checkpoints(facts, task, run, folder, records):
    from rladpath.env.goal_a_v3 import exact, training
    from rladpath.env.goal_a_v4.analysis import _plain
    from rladpath.env.goal_a_v4.mdp import build_research_task, make_env
    from rladpath.training.grounded_telemetry_v2 import q_sha256
    built = build_research_task(facts, task['entry'], task['target'], dataset_sha256=task['dataset_sha256'],
                                profile=task['profile'], manifest_seed=run['manifest_seed'])
    env = make_env(facts, task['entry'], task['target'], built)
    dp = exact.solve(env)
    dp_eval = _plain(exact.evaluate(env, dp['choose']))
    view = training.TrainView(env)  # unpatched by now
    out = []
    for rec in records:
        with gzip.open(Path(folder) / rec['file'], 'rb') as f:
            data = f.read()
        if hashlib.sha256(data).hexdigest() != rec['q_sha256']:
            raise RuntimeError(f'snapshot sha mismatch {rec["file"]}')
        table = pickle.loads(data)
        if q_sha256(table) != rec['q_sha256']:
            raise RuntimeError(f'reloaded table does not re-serialize identically {rec["file"]}')

        def q_policy(state, table=table):
            legal = view.legal_actions(state)
            if not legal:
                return None
            row = table.get(env.decision_key(state), {})
            return min(legal, key=lambda a: (-row.get(a, 0.0), a))
        m = _plain(exact.evaluate(env, q_policy))
        out.append({'episode': rec['episode'], 'q_sha256': rec['q_sha256'], **{k: m[k] for k in METRIC_KEYS},
                    'dp_return': dp_eval['return'], 'dp_minus_q': dp_eval['return'] - m['return']})
    return out


def cmd_job(run_id):
    plan, plan_sha = plan_checked()
    run = next(r for r in plan['runs'] if r['run_id'] == run_id)
    staging = RUNS / f'.staging_{run_id}_{os.getpid()}'
    if staging.exists():
        raise SystemExit('staging exists')
    task, hp, facts = load_inputs(plan, run)
    observer = Observer(staging / 'checkpoints', EVERY)
    undo = install_hooks(observer)
    t0 = time.perf_counter()
    try:
        result = research_result(facts, task, hp, run, plan['training']['episodes'], plan)
    finally:
        undo()
    train_seconds = time.perf_counter() - t0
    if observer.records[-1]['q_sha256'] != result['q_sha256']:
        raise SystemExit('final snapshot sha != result q_sha256')
    t1 = time.perf_counter()
    evals = evaluate_checkpoints(facts, task, run, staging / 'checkpoints', observer.records)
    final_eval = evals[-1]
    for k in METRIC_KEYS:
        if final_eval[k] != result['metrics']['q'][k]:
            raise SystemExit(f'final checkpoint evaluation differs from result metric {k}')
    write_json(staging / 'result.json', result)
    write_json(staging / 'checkpoint_index.json', {'run_id': run_id, 'plan_sha256': plan_sha, 'every': EVERY,
                                                   'records': observer.records, 'training': observer.final})
    write_json(staging / 'checkpoint_eval.json', {'run_id': run_id, 'evaluations': evals,
                                                  'evaluation_seconds': time.perf_counter() - t1})
    write_json(staging / 'job_receipt.json', {'run_id': run_id, 'plan_sha256': plan_sha, 'python': sys.version,
                                              'executable': sys.executable, 'train_and_analyze_seconds': train_seconds,
                                              'finished_utc': now()})
    files = {p.relative_to(staging).as_posix(): sha(p) for p in sorted(staging.rglob('*')) if p.is_file()}
    write_json(staging / 'RUN_DONE.json', {'run_id': run_id, 'plan_sha256': plan_sha, 'files': files,
                                           'sources_sha256': plan['identity']['sources_sha256']})
    final = RUNS / run_id
    os.rename(staging, final)  # atomic publish of the complete run folder
    print('job complete', run_id, result['q_sha256'])


# ---------------------------------------------------------------- runner
def run_valid(plan, plan_sha, run_id):
    folder = RUNS / run_id
    done = folder / 'RUN_DONE.json'
    if not done.is_file():
        return False
    try:
        d = load_json(done)
    except ValueError:
        return False
    if d.get('plan_sha256') != plan_sha or d.get('sources_sha256') != plan['identity']['sources_sha256']:
        return False
    on_disk = {p.relative_to(folder).as_posix() for p in folder.rglob('*') if p.is_file()} - {'RUN_DONE.json'}
    if on_disk != set(d['files']):
        return False
    return all(sha(folder / name) == digest for name, digest in d['files'].items())


def compare(run, result):
    row = load_json(ROOT / run['original_row'])
    out = {'run_id': run['run_id'], 'profile': run['profile'], 'task_index': run['task_index'],
           'manifest_seed': run['manifest_seed'], 'q_seed': run['q_seed'],
           'q_sha256_original': row['q_sha256'], 'q_sha256_new': result['q_sha256'],
           'q_sha_match': row['q_sha256'] == result['q_sha256']}
    within = True
    for m in METHODS:
        for k in METRIC_KEYS:
            a, b = row['metrics'][m][k], result['metrics'][m][k]
            d = abs(a - b)
            out[f'{m}_{k}_original'], out[f'{m}_{k}_new'], out[f'{m}_{k}_absdiff'] = a, b, d
            within = within and d <= TOLERANCE
    out['metrics_within_tolerance'] = within
    out['row_identical'] = json.dumps(row, sort_keys=True) == json.dumps(result, sort_keys=True)
    out['tolerance'] = TOLERANCE
    return out


class RunnerLock:
    def __init__(self, path):
        self.path = Path(path)

    def __enter__(self):
        import psutil
        me = psutil.Process()
        payload = json.dumps({'pid': me.pid, 'create_time': me.create_time(), 'started': now()})
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, payload.encode())
                os.close(fd)
                return self
            except FileExistsError:
                held = load_json(self.path)
                try:
                    alive = abs(psutil.Process(held['pid']).create_time() - held['create_time']) < 0.05
                except psutil.Error:
                    alive = False
                if alive:
                    raise SystemExit(f'another runner holds the lock: {held}')
                stale = self.path.with_name(f'runner.lock.stale.{int(time.time())}')
                os.replace(self.path, stale)
        raise SystemExit('could not take runner lock')

    def __exit__(self, *exc):
        self.path.unlink(missing_ok=True)


def cmd_run(max_runs):
    from rladpath.runtime.supervisor import run_supervised
    plan, plan_sha = plan_checked()
    RUNS.mkdir(parents=True, exist_ok=True)
    state_path = OUT / 'RUN_STATE.json'
    with RunnerLock(RUNS / 'runner.lock'):
        for p in RUNS.glob('.staging_*'):  # partial job output is never treated as complete
            quarantine = OUT / 'quarantine' / f'{p.name}_{int(time.time())}'
            quarantine.parent.mkdir(parents=True, exist_ok=True)
            os.replace(p, quarantine)
        state = load_json(state_path) if state_path.exists() else {'runs': {}}
        started_now = 0
        for index, run in enumerate(plan['runs']):
            rid = run['run_id']
            if run_valid(plan, plan_sha, rid):
                state['runs'].setdefault(rid, {})['status'] = 'complete'
                continue
            if (RUNS / rid).exists():
                os.replace(RUNS / rid, OUT / 'quarantine' / f'{rid}_invalid_{int(time.time())}')
            if max_runs is not None and started_now >= max_runs:
                break
            started_now += 1
            attempt = OUT / 'attempts' / f'{rid}_{time.time_ns()}'
            state['runs'][rid] = {'status': 'running', 'attempt': str(attempt.relative_to(OUT)), 'started_utc': now()}
            state.update(plan_sha256=plan_sha, updated_utc=now())
            write_json(state_path, state)
            obs = run_supervised([sys.executable, str(Path(__file__).resolve()), '_job', rid], attempt,
                                 timeout_seconds=plan['resources']['timeout_seconds'],
                                 memory_limit_bytes=plan['resources']['ram_guard_bytes'], heartbeat_interval=5,
                                 extra_env={'PYTHONPATH': str(ROOT / 'src'), 'PYTHONDONTWRITEBYTECODE': '1'})
            ok = obs['termination_source'] == 'completed' and run_valid(plan, plan_sha, rid)
            entry = {'status': 'complete' if ok else 'failed', 'attempt': str(attempt.relative_to(OUT)),
                     'termination_source': obs['termination_source'], 'exit_code': obs['exit_code'],
                     'elapsed_seconds': obs['elapsed_seconds'], 'peak_tree_bytes': obs['peak_rss_bytes'], 'ended_utc': now()}
            if ok:
                cmp = compare(run, load_json(RUNS / rid / 'result.json'))
                entry.update({k: cmp[k] for k in ('q_sha_match', 'metrics_within_tolerance', 'row_identical')})
            state['runs'][rid] = entry
            state.update(updated_utc=now())
            write_json(state_path, state)
            print(rid, entry['status'], entry.get('q_sha_match'), entry.get('metrics_within_tolerance'),
                  round(entry['elapsed_seconds'], 1), flush=True)
            if not ok or (index == 0 and not entry.get('q_sha_match')):
                state['stopped'] = {'run_id': rid, 'reason': 'job failed' if not ok else 'first run Q SHA mismatch',
                                    'utc': now()}
                write_json(state_path, state)
                raise SystemExit(f'stopped at {rid}: {state["stopped"]["reason"]}')
        complete = sum(1 for r in plan['runs'] if run_valid(plan, plan_sha, r['run_id']))
        state.update(complete=complete, total=len(plan['runs']), all_complete=complete == len(plan['runs']), updated_utc=now())
        write_json(state_path, state)
        print('complete', complete, '/', len(plan['runs']))


# ---------------------------------------------------------------- finalize
def cmd_finalize():
    plan, plan_sha = plan_checked()
    bad = [r['run_id'] for r in plan['runs'] if not run_valid(plan, plan_sha, r['run_id'])]
    if bad:
        raise SystemExit(f'incomplete or invalid runs: {bad}')
    comparisons, points = [], []
    for run in plan['runs']:
        folder = RUNS / run['run_id']
        result = load_json(folder / 'result.json')
        comparisons.append(compare(run, result))
        index = load_json(folder / 'checkpoint_index.json')
        evals = {e['episode']: e for e in load_json(folder / 'checkpoint_eval.json')['evaluations']}
        blocks = {b['end']: b for b in index['training']['blocks']}
        for rec in index['records']:
            e, b = evals[rec['episode']], blocks.get(rec['episode'])
            points.append({'run_id': run['run_id'], 'profile': run['profile'], 'task_index': run['task_index'],
                           'manifest_seed': run['manifest_seed'], 'q_seed': run['q_seed'], 'episode': rec['episode'],
                           'q_sha256': rec['q_sha256'], 'expected_return': e['return'], 'p_goal': e['p_goal'],
                           'p_detected': e['p_detected'], 'expected_real_actions': e['expected_real_actions'],
                           'dp_return': e['dp_return'], 'dp_minus_q': e['dp_minus_q'],
                           'train_block_reward_sum': b['reward_sum'] if b else '', 'train_block_episodes': b['episodes'] if b else 0,
                           'train_block_reward_mean': (b['reward_sum'] / b['episodes']) if b else '',
                           'train_block_successes': b['successes'] if b else '', 'epsilon_next_episode': rec['epsilon_next_episode'],
                           'checkpoint_file': f'runs/{run["run_id"]}/checkpoints/{rec["file"]}'})
    for name, rows in (('reproduction_comparison.csv', comparisons), ('checkpoint_metrics.csv', points)):
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()), lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
        (OUT / name).write_text(buf.getvalue(), encoding='utf-8')
    files = {}
    for p in sorted(OUT.rglob('*')):
        rel = p.relative_to(OUT).as_posix()
        if p.is_file() and (rel.startswith('runs/') and not rel.startswith('runs/runner.lock')
                            or rel in ('PLAN.json', 'PLAN.sha256', 'reproduction_comparison.csv', 'checkpoint_metrics.csv')):
            files[rel] = sha(p)
    summary = {'runs': len(comparisons), 'q_sha_match': sum(c['q_sha_match'] for c in comparisons),
               'metrics_within_tolerance': sum(c['metrics_within_tolerance'] for c in comparisons),
               'row_identical': sum(c['row_identical'] for c in comparisons), 'checkpoints_per_run': plan['checkpoints']['count'],
               'checkpoint_points': len(points), 'tolerance': TOLERANCE}
    write_json(OUT / 'MANIFEST.json', {'schema': 'goal-a-v4-learning-repro-manifest-v1', 'plan_sha256': plan_sha,
                                       'label': plan['label'], 'summary': summary, 'files': files, 'created_utc': now()})
    print(json.dumps(summary), sha(OUT / 'MANIFEST.json'))


# ---------------------------------------------------------------- gate
def cmd_gate():
    """Hooks on vs off on one real task (plan run 1) with 3,000 episodes: identical result row, readable snapshots that
    re-serialize to the recorded SHA, and the final snapshot's greedy policy evaluates to the result's Q metrics."""
    plan, plan_sha = plan_checked()
    run = plan['runs'][0]
    task, hp, facts = load_inputs(plan, run)
    episodes = 3000
    plain = research_result(facts, task, hp, run, episodes, plan)
    folder = OUT / 'gate' / 'checkpoints'
    if folder.parent.exists():
        shutil.rmtree(folder.parent)
    observer = Observer(folder, EVERY)
    undo = install_hooks(observer)
    try:
        hooked = research_result(facts, task, hp, run, episodes, plan)
    finally:
        undo()
    from rladpath.env.goal_a_v3 import training
    assert training.TrainView.__name__ == 'TrainView', 'hooks not removed'
    plain_again = research_result(facts, task, hp, run, episodes, plan)  # after undo: unpatched path, same answer
    evals = evaluate_checkpoints(facts, task, run, folder, observer.records)
    report = {
        'fixture': {'run_id': run['run_id'], 'episodes': episodes, 'checkpoints': [r['episode'] for r in observer.records]},
        'result_identical_hooks_on_vs_off': json.dumps(plain, sort_keys=True) == json.dumps(hooked, sort_keys=True),
        'result_identical_off_after_undo': json.dumps(plain, sort_keys=True) == json.dumps(plain_again, sort_keys=True),
        'q_sha256_off': plain['q_sha256'], 'q_sha256_on': hooked['q_sha256'],
        'final_snapshot_sha_equals_result': observer.records[-1]['q_sha256'] == hooked['q_sha256'],
        'final_checkpoint_eval_equals_result_q_metrics': all(evals[-1][k] == hooked['metrics']['q'][k] for k in METRIC_KEYS),
        'snapshots_reloaded_and_reserialized': len(evals),
        'block_sums_frame_vs_telemetry_equal': all(
            r['block_reward_sum'] == b['reward_sum'] and r['block_episodes'] == b['episodes']
            for r, b in zip([r for r in observer.records if r['episode']], observer.final['blocks'])),
        'rng_note': 'trainer RNG objects are locals of train_counted; their states are recorded (sha of getstate()) at each '
                    'checkpoint of the hooked run only. An unhooked run exposes no RNG state, so on/off RNG equality is shown '
                    'through identical results (Q SHA covers the whole table, termination counts, all metrics).',
        'rng_state_sha256_at_checkpoints': {r['episode']: r['rng_state_sha256'] for r in observer.records},
    }
    report['passed'] = all(report[k] for k in ('result_identical_hooks_on_vs_off', 'result_identical_off_after_undo',
                                                'final_snapshot_sha_equals_result', 'final_checkpoint_eval_equals_result_q_metrics',
                                                'block_sums_frame_vs_telemetry_equal'))
    write_json(OUT / 'GATE_REPORT.json', report)
    print(json.dumps({k: v for k, v in report.items() if k != 'rng_state_sha256_at_checkpoints'}, indent=1))
    if not report['passed']:
        raise SystemExit(1)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('command', choices=('plan', 'gate', 'run', 'finalize', '_job'))
    ap.add_argument('run_id', nargs='?')
    ap.add_argument('--max', type=int)
    a = ap.parse_args()
    {'plan': cmd_plan, 'gate': cmd_gate, 'finalize': cmd_finalize}.get(a.command, lambda: None)()
    if a.command == 'run':
        cmd_run(a.max)
    elif a.command == '_job':
        cmd_job(a.run_id)
