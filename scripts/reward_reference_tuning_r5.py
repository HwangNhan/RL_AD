"""Plan r5: exploration tuning grid for reward_reference_v1_base at H = d* + 1 (approved 2026-11-02: "Tôi duyệt lập plan r5 theo
hướng tuning exploration"). Written with the plan; the grid is only run after a separate go.

    python scripts/reward_reference_tuning_r5.py run   <r5_tuning_plan.yaml> <runs dir> [--configs C1,C2] [--entry 1026] [--seeds 1]
    python scripts/reward_reference_tuning_r5.py plan  <r5_tuning_plan.yaml> <runs dir>          # dry run: list jobs, train nothing
    python scripts/reward_reference_tuning_r5.py --worker <r5_tuning_plan.yaml> <config> <entry> <out dir> <seed>

Same Q stage as scripts/reward_reference_pilot_h_r4.py (locked, unchanged): FastTrainEnv training through the locked
v23.train / q_trainer, exact greedy evaluation on the unfiltered env at every checkpoint (smallest-legal-id fallback), the
same row fields and artifacts. Differences, and nothing else:
* hyper-parameters = plan `q_learning_fixed` + the config's epsilon_min / epsilon_decay / episodes / checkpoints;
* NO baseline stages: DP_full / DP_filtered values (for the exceeds flags) are read from the locked r4 pilot results;
* `ExplorationRecorder` (transparent proxy, never touches the trainer's generators, changes no answer) additionally records
  per episode the goal flag; per (decision key, action) the first episode it was tried and the first episode it was tried
  by an epsilon draw; per decision key the number of training visits, the sum of the scheduled epsilon over them and the
  number of epsilon draws (replayed exactly from the trainer's split-v1 exploration seed, see the class docstring);
* one out dir per config (<runs dir>/<config>/), manifest bound to (plan sha256, config); rows complete OR inconclusive are
  never re-run; artifacts are never overwritten; every child process is killed at the plan's kill_after_seconds.
After every (config, entry) the parent checks: Q > DP_filtered or > DP_full at any checkpoint (beyond tolerance), recorder /
trainer success-rate mismatch, worker failure -> stop (exit 3 / 4). Before starting it refuses if a worker is still alive.
"""
from __future__ import annotations

import argparse
import json
import random
import subprocess
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'src'))

TOL = 1e-9


def read_lines(path):
    path = Path(path)
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()] if path.exists() else []


def sha256(path):
    import hashlib
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def hp_of(plan, config):
    fixed, c = plan['q_learning_fixed'], plan['grid'][config]
    hp = {k: fixed[k] for k in ('alpha', 'alpha_schedule', 'gamma', 'epsilon_start', 'reverse_episode_replay',
                                'reverse_replay_passes', 'exploration')}
    hp.update({'epsilon_min': c['epsilon_min'], 'epsilon_decay': c['epsilon_decay']})
    return hp, c['episodes'], tuple(c['checkpoints'])


def epsilon_schedule(hp, episodes):
    """Epsilon used in episode t (index t-1), exactly as q_trainer updates it (max(min, eps * decay) after each episode)."""
    eps, out = hp['epsilon_start'], []
    for _ in range(episodes):
        out.append(eps)
        eps = max(hp['epsilon_min'], eps * hp['epsilon_decay'])
    return out


class ExplorationRecorder:
    """Transparent proxy over the training env. Records only; never touches the trainer's random generators.

    q_trainer (rng_protocol split-v1, exploration count_based) draws exactly one `rng.random() < epsilon` from its own
    random.Random(f'{seed}:exploration:split-v1') per decision step, i.e. once before every sampled_transition, in order.
    The recorder replays that stream on a SEPARATE generator with the same seed string, so it knows which steps were epsilon
    draws (tested against the trainer's real draws in tests/test_reward_reference_tuning_r5.py)."""

    def __init__(self, env, schedule, seed):
        self._env = env
        self._schedule = schedule
        self._explore = random.Random(f'{seed}:exploration:split-v1')
        self.goals = []
        self.first_try = {}
        self.first_explore = {}
        self.visits = {}

    def __getattr__(self, name):
        return getattr(self._env, name)

    def initial_state(self):
        self.goals.append(False)
        return self._env.initial_state()

    def sampled_transition(self, state, action_id, rng):
        episode = len(self.goals)
        eps = self._schedule[episode - 1]
        explored = self._explore.random() < eps
        result = self._env.sampled_transition(state, action_id, rng)
        key = self._env.decision_key(state)
        self.first_try.setdefault((key, action_id), episode)
        if explored:
            self.first_explore.setdefault((key, action_id), episode)
        n, eps_sum, draws = self.visits.get(key, (0, 0.0, 0))
        self.visits[key] = (n + 1, eps_sum + eps, draws + explored)
        if result[3].get('is_goal'):
            self.goals[-1] = True
        return result


def save(out, name, obj):
    import hashlib
    import pickle
    folder = Path(out) / 'artifacts'
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    if path.exists():
        raise SystemExit(f'artifact exists, refusing to overwrite: {path}')
    data = pickle.dumps(obj, protocol=4)
    path.write_bytes(data)
    return {'path': str(path), 'sha256': hashlib.sha256(data).hexdigest(), 'bytes': len(data)}


def _remaining_histogram(q_table, horizon):
    counts = {}
    for key in q_table:
        counts[key[0][0]] = counts.get(key[0][0], 0) + 1
    return {'by_remaining_steps': {str(k): v for k, v in sorted(counts.items())},
            'all_within_1_to_horizon': all(isinstance(k, int) and 1 <= k <= horizon for k in counts)}


# ---- worker -----------------------------------------------------------------------------------------------------------------
def worker(plan_path, config, entry, out, seed):
    from r3_build_graph import peak_memory_mib
    from r3_tuning import build, horizon_of
    from rladpath.env import legal_cache, membership_index
    from rladpath.env import reward_reference as rr
    from rladpath.env import reward_reference_exact as rx
    from rladpath.env import reward_reference_fast_train as ft
    from rladpath.experiment_v2 import pilot_v22 as pilot
    from rladpath.experiment_v2 import v22, v23
    sys.setrecursionlimit(10_000)

    plan = yaml.safe_load(open(plan_path, encoding='utf-8'))
    r3 = yaml.safe_load(open(ROOT / plan['r3_plan'], encoding='utf-8'))
    out = Path(out)
    t_setup = time.perf_counter()
    graph, actions = build(r3)
    cfg = v22.read_config(ROOT / r3['env_config']['path'])
    table, p_max = v22.load_table22(ROOT / r3['risk_table']['path'])
    d_star = horizon_of(r3, entry)
    horizon = d_star + plan['horizon_offset']
    task = {'entry': entry, 'target': r3['target'], 'horizon': horizon, 'goal_mode': r3['goal_mode']}
    limit = plan['evaluation_deadline_seconds']
    hp, episodes, checkpoints = hp_of(plan, config)
    baseline = {r['stage']: r for r in read_lines(ROOT / plan['baseline']['results'])
                if r['entry'] == entry and r.get('seed') is None}
    dp_full, dp_filtered = baseline['dp_full']['dp_value'], baseline['dp_filtered']['dp_value']
    base = {'config': config, 'entry': entry, 'd_star': d_star, 'horizon': horizon, 'profile': plan['profile'], 'gamma': 1.0,
            'setup_seconds': round(time.perf_counter() - t_setup, 1)}

    with membership_index.fast_membership(), legal_cache.fast_legal_actions():
        env = rr.make_reference_env('base', cfg, table, p_max, graph, actions, task)
        curve, snapshots = [], {}

        def observe(episode, q_table, info):
            snapshots[episode] = q_table
            counter, seen, timer = {'fallback_states': set()}, {}, {'seconds': 0.0, 'calls': 0}
            choose = pilot.q_chooser(env, q_table, counter)

            def timed(state):
                t = time.perf_counter()
                action = choose(state)
                timer['seconds'] += time.perf_counter() - t
                timer['calls'] += 1
                seen[env.decision_key(state)] = action
                return action
            t0 = time.perf_counter()
            try:
                v, g, n = rx.evaluate(env, timed, deadline=t0 + limit)
            except rx.Timeout as error:
                curve.append({'episode': episode, **rr.timeout_result('exact_evaluation', round(time.perf_counter() - t0, 1)),
                              'error': str(error)})
                return
            curve.append({'episode': episode, 'status': 'complete', 'return': v, 'goal_probability': g, 'expected_actions': n,
                          'actions_identity_error': abs((100.0 * g - n) - v), 'exact_evaluation_seconds': round(time.perf_counter() - t0, 3),
                          'inference_seconds_total': round(timer['seconds'], 4), 'inference_calls': timer['calls'],
                          'inference_microseconds_per_decision': round(1e6 * timer['seconds'] / max(1, timer['calls']), 1),
                          'q_table_states': len(q_table), 'fallback_states': len(counter['fallback_states']),
                          'decision_states_evaluated': len(seen),
                          'exceeds_dp_full': v > dp_full + TOL, 'exceeds_dp_filtered': v > dp_filtered + TOL,
                          'q_key_remaining_steps': _remaining_histogram(q_table, horizon)})

        wrapped = ft.FastTrainEnv(env)
        if hp['exploration'] != 'count_based':
            raise SystemExit('the recorder replays the count_based exploration stream only')
        recorder = ExplorationRecorder(wrapped, epsilon_schedule(hp, episodes), seed)
        t0 = time.perf_counter()
        q_final, tried, info = v23.train(recorder, seed, hp, episodes, checkpoints=checkpoints, on_checkpoint=observe)
        train_wall = time.perf_counter() - t0
        tag = f'{entry[-4:]}_seed{seed}'
        artifacts = {'q_table': save(out, f'q_table_{tag}.pkl', q_final), 'tried': save(out, f'tried_{tag}.pkl', tried),
                     'checkpoint_q_tables': save(out, f'q_checkpoints_{tag}.pkl', snapshots),
                     'episode_goals': save(out, f'episode_goals_{tag}.pkl', recorder.goals),
                     'first_try': save(out, f'first_try_{tag}.pkl', recorder.first_try),
                     'first_explore': save(out, f'first_explore_{tag}.pkl', recorder.first_explore),
                     'state_visits_eps': save(out, f'state_visits_eps_{tag}.pkl', recorder.visits)}
        goals = recorder.goals
        windows = [(1, c) if i == 0 else (checkpoints[i - 1] + 1, c) for i, c in enumerate(checkpoints)]
        row = {**base, 'seed': seed, 'stage': 'q_learning', 'status': 'complete', 'episodes': episodes,
               'hyper_parameters': hp, 'seconds_including_evaluation': round(time.perf_counter() - t0, 1),
               'training_seconds': round(info['training_seconds'], 1), 'first_success_episode': info['first_success_episode'],
               'training_success_rate': info['training_success_rate'], 'q_table_size': info['q_table_size'],
               'training_env': 'ExplorationRecorder(FastTrainEnv(env)) (plan r5; records only)',
               'train_wall_seconds_including_checkpoint_evaluations': round(train_wall, 1),
               'episodes_recorded': len(goals), 'trainer_success_rate_matches_recorder':
                   abs(sum(goals) / max(1, len(goals)) - info['training_success_rate']) <= TOL,
               'recorder_visits_match_tried': sum(v[0] for v in recorder.visits.values()) == sum(tried.values()),
               'epsilon_draws_total': sum(v[2] for v in recorder.visits.values()),
               'goal_rate_by_window': {f'{a}-{b}': sum(goals[a - 1:b]) / max(1, len(goals[a - 1:b])) for a, b in windows},
               'artifacts': artifacts, 'evaluation_env': 'unfiltered env, greedy Q, smallest-legal-id fallback', 'curve': curve,
               'filter_stats': wrapped.stats, 'dp_full': dp_full, 'dp_filtered': dp_filtered,
               'return': curve[-1].get('return') if curve else None,
               'goal_probability': curve[-1].get('goal_probability') if curve else None,
               'peak_working_set_mib': peak_memory_mib()}
        with open(out / 'results.jsonl', 'a', encoding='utf-8') as handle:
            handle.write(json.dumps(row) + '\n')
        print(json.dumps({k: row.get(k) for k in ('config', 'entry', 'seed', 'status', 'return', 'training_seconds')}), flush=True)


# ---- parent -----------------------------------------------------------------------------------------------------------------
def run_child(args, kill_after, log):
    import psutil
    started = time.perf_counter()
    child = subprocess.Popen([sys.executable, __file__, '--worker', *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True)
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
        time.sleep(1.0)
    output = child.communicate()[0] if not killed else ''
    child.wait()
    row = {'args': args[1:], 'exit_code': child.returncode, 'killed_by_parent': killed, 'kill_after_seconds': kill_after,
           'wall_seconds': round(time.perf_counter() - started, 1), 'max_rss_mib_sampled': round(max_rss / 1048576, 1),
           'output_tail': (output or '').splitlines()[-8:]}
    with open(log, 'a', encoding='utf-8') as handle:
        handle.write(json.dumps(row) + '\n')
    print(json.dumps({k: v for k, v in row.items() if k != 'output_tail'}), flush=True)
    return row


def orphans():
    import psutil
    me = psutil.Process().pid
    return [{'pid': p.pid, 'cmdline': ' '.join(p.info.get('cmdline') or [])} for p in psutil.process_iter(['pid', 'cmdline'])
            if p.pid != me and 'reward_reference_tuning_r5.py' in ' '.join(p.info.get('cmdline') or []) and '--worker' in (p.info.get('cmdline') or [])]


def violations(rows, tol):
    found = []
    for r in rows:
        if r.get('status') != 'complete':
            continue
        if not r.get('trainer_success_rate_matches_recorder') or not r.get('recorder_visits_match_tried'):
            found.append({'kind': 'recorder_mismatch', 'entry': r['entry'], 'seed': r['seed']})
        for c in r.get('curve', []):
            v = c.get('return')
            if c.get('exceeds_dp_full') or c.get('exceeds_dp_filtered') or (v is not None and v > r['dp_filtered'] + tol):
                found.append({'kind': 'q_above_dp', 'entry': r['entry'], 'seed': r['seed'], 'episode': c['episode'], 'return': v})
    return found


def jobs(plan, configs=None, only_entry=None, seeds=None):
    r3 = yaml.safe_load(open(ROOT / plan['r3_plan'], encoding='utf-8'))
    entries = [e for e in r3['split']['tuning_entries'] if not only_entry or e.endswith('-' + only_entry)]
    if sorted(e[-4:] for e in entries) != sorted(str(x) for g in plan['groups']['members'].values() for x in g) and not only_entry:
        raise SystemExit('tuning entries differ from the registered groups')
    configs = configs or plan['run_order']
    seeds = seeds or plan['seeds']['tuning']
    return [(c, e, s) for c in configs for e in entries for s in seeds]


def check_plan(plan_path):
    plan = yaml.safe_load(open(plan_path, encoding='utf-8'))
    for path, digest in plan['locked'].items():
        if sha256(ROOT / path) != digest:
            raise SystemExit(f'changed since the r5 plan was written: {path}')
    from r3_tuning import check_inputs
    check_inputs(yaml.safe_load(open(ROOT / plan['r3_plan'], encoding='utf-8')))
    for c in plan['run_order']:
        if c not in plan['grid'] or plan['grid'][c].get('reuse'):
            raise SystemExit(f'config {c} is not a config to train')
    return plan


def manifest_for(out, plan_path, config):
    out.mkdir(parents=True, exist_ok=True)
    manifest = out / 'run_manifest.json'
    want = {'plan_sha256': sha256(plan_path), 'config': config}
    if manifest.exists():
        have = json.loads(manifest.read_text(encoding='utf-8'))
        if {k: have.get(k) for k in want} != want:
            raise SystemExit(f'{out} belongs to another plan or config: refusing to write into it')
    else:
        manifest.write_text(json.dumps({**want, 'plan': str(plan_path), 'created': time.strftime('%Y-%m-%dT%H:%M:%S')}, indent=1),
                            encoding='utf-8')


def parent(plan_path, runs_dir, configs=None, only_entry=None, seeds=None, dry=False):
    plan = check_plan(plan_path)
    todo = jobs(plan, configs, only_entry, seeds)
    runs_dir = Path(runs_dir)
    if dry:
        done = {(c, r['entry'], r['seed']) for c in plan['run_order'] for r in read_lines(runs_dir / c / 'results.jsonl')}
        print(json.dumps({'jobs': len(todo), 'already_done': sum(1 for j in todo if j in done),
                          'episodes_total': sum(plan['grid'][c]['episodes'] for c, _, _ in todo),
                          'by_config': {c: sum(1 for j in todo if j[0] == c) for c in plan['run_order']}}))
        return
    alive = orphans()
    if alive:
        print(json.dumps({'refused': 'r5 workers still alive (possible orphans)', 'processes': alive}))
        raise SystemExit(2)
    kill = plan['kill_after_seconds']['q_learning']
    for config in dict.fromkeys(c for c, _, _ in todo):
        out = runs_dir / config
        manifest_for(out, plan_path, config)
        for entry in dict.fromkeys(e for c, e, _ in todo if c == config):
            for _, _, seed in [j for j in todo if j[0] == config and j[1] == entry]:
                if any(r['entry'] == entry and r.get('seed') == seed for r in read_lines(out / 'results.jsonl')):
                    continue
                row = run_child([str(plan_path), config, entry, str(out), str(seed)], kill, out / 'parent.jsonl')
                if row['killed_by_parent'] or row['exit_code'] != 0:
                    with open(out / 'results.jsonl', 'a', encoding='utf-8') as handle:
                        handle.write(json.dumps({'config': config, 'entry': entry, 'seed': seed, 'stage': 'q_learning',
                                                 'status': 'inconclusive' if row['killed_by_parent'] else 'failed',
                                                 'reason': 'killed_by_parent' if row['killed_by_parent'] else f"exit_code_{row['exit_code']}",
                                                 'seconds': row['wall_seconds']}) + '\n')
                    if not row['killed_by_parent']:
                        print(json.dumps({'stopped': 'worker failed', 'config': config, 'entry': entry, 'seed': seed}))
                        raise SystemExit(4)
            found = violations([r for r in read_lines(out / 'results.jsonl') if r['entry'] == entry], plan['tolerance'])
            with open(out / 'driver.jsonl', 'a', encoding='utf-8') as handle:
                handle.write(json.dumps({'time': time.strftime('%Y-%m-%dT%H:%M:%S'), 'config': config, 'entry': entry,
                                         'violations': found}) + '\n')
            if found:
                print(json.dumps({'stopped': 'invariant violation: investigate before resuming', 'violations': found}))
                raise SystemExit(3)


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--worker':
        plan_path, config, entry, out, seed = sys.argv[2:7]
        worker(plan_path, config, entry, out, int(seed))
    else:
        parser = argparse.ArgumentParser()
        parser.add_argument('mode', choices=('run', 'plan'))
        parser.add_argument('plan')
        parser.add_argument('runs')
        parser.add_argument('--configs')
        parser.add_argument('--entry')
        parser.add_argument('--seeds')
        a = parser.parse_args()
        parent(a.plan, a.runs, a.configs.split(',') if a.configs else None, a.entry,
               [int(s) for s in a.seeds.split(',')] if a.seeds else None, dry=(a.mode == 'plan'))
