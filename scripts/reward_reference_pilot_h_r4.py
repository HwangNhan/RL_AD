"""Pilot 2 r4 of reward_reference_v1_base at horizon d* + offset: the r3 runner with the fast TRAINING simulator (approved
2026-11-02, "Chọn phương án làm plan r4 để tăng tốc train Q trước").

    python scripts/reward_reference_pilot_h_r4.py <pilot_plan.yaml> <out dir> [--entry 1026] [--seeds 1]     # parent
    python scripts/reward_reference_pilot_h_r4.py --worker <stage> <pilot_plan.yaml> <entry> <out dir> [seed]

Differences from scripts/reward_reference_pilot_h_r3.py (kept unchanged, hash-locked by plan r3), and nothing else:
* stage q trains `v23.train(FastTrainEnv(env), ...)` instead of `v23.train(GoalFilteredEnv(env), ...)`: same offered lists,
  same sampled transitions, same RNG consumption (tests/test_reward_reference_fast_train.py,
  scripts/reward_reference_fast_train_validate.py). Hyper-parameters, episodes, checkpoints, evaluator: unchanged;
* audit artifacts written to <out dir>/artifacts/: the final Q-table, the tried (state, action) counts, the Q-table at every
  checkpoint, the per-episode goal flags (pickles, sha256 in the result row), and the full DP_filtered table
  (dp_filtered solved with keep_values=True: same values and policy, all action values kept) for the diagnosis.

The r3 description follows.

Same problem as r2 (reward_reference_v1_base, ReferenceBaseEnv, horizon d* + 1, gamma 1, same success probabilities, retry rule,
seeds, episodes, checkpoints, hyper-parameters, filter). Differences from r2, all declared in the plan:
* the exact DP is `reward_reference_exact.solve` (bit-identical to the locked solver, faster);
* the baselines are evaluated by `reward_reference_fast_eval` (identical values / choices / offered sets to r2's code);
* a second, ADDITIONAL optimum DP_filtered (best policy among those choosing only what the Q filter offers) next to DP_full;
* every stage runs in its own child process that the parent kills at the stage's declared limit (external timeout); a killed or
  timed-out stage is `inconclusive` and is never re-run with a larger budget.
Q-learning is unchanged: `v23.train(GoalFilteredEnv(env), ...)` with the r2 hyper-parameters; its greedy policy is evaluated
exactly on the unfiltered env (smallest-legal-id fallback, as in pilots 1 and 2).

Resume: results.jsonl holds one row per (entry, stage) and per (entry, seed); a stage with a row (complete OR inconclusive) is
never run again. The out dir is bound to the plan's sha256 (run_manifest.json); another plan is refused (no overwrite).
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'src'))

TOL = 1e-9
BASELINE_STAGES = ('dp_full', 'dp_filtered', 'maxprob_replan', 'random_in_filter', 'random_unfiltered')
FILTER_CLASS = ('dp_filtered', 'random_in_filter')  # policies that only choose what the filter offers


def read_lines(path):
    path = Path(path)
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()] if path.exists() else []


def sha256(path):
    import hashlib
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ---- worker -----------------------------------------------------------------------------------------------------------------
def worker(stage, plan_path, entry, out, seed=None):
    from r3_build_graph import peak_memory_mib
    from r3_tuning import build, horizon_of
    from reward_reference_pilot_h import check_shortest
    from rladpath.env import legal_cache, membership_index
    from rladpath.env import reward_reference as rr
    from rladpath.env import reward_reference_exact as rx
    from rladpath.env import reward_reference_fast_eval as fe
    from rladpath.env import reward_reference_fast_train as ft
    from rladpath.env.goal_filter import GoalFilteredEnv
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
    base = {'entry': entry, 'd_star': d_star, 'horizon': horizon, 'profile': plan['profile'], 'gamma': 1.0,
            'setup_seconds': round(time.perf_counter() - t_setup, 1)}

    def write(row):
        row['peak_working_set_mib'] = peak_memory_mib()
        with open(out / 'results.jsonl', 'a', encoding='utf-8') as handle:
            handle.write(json.dumps(row) + '\n')
        print(json.dumps({k: row.get(k) for k in ('entry', 'stage', 'seed', 'status', 'return', 'goal_probability', 'seconds')}),
              flush=True)

    def evaluated(choose, seen=None, timer=None):
        def wrapped(state):
            t0 = time.perf_counter()
            action = choose(state)
            if timer is not None:
                timer['seconds'] += time.perf_counter() - t0
                timer['calls'] += 1
            if seen is not None:
                seen[env.decision_key(state)] = (state, action)
            return action
        return wrapped

    def values_row(name, value, seconds, extra=None):
        v, g, n = value
        return {**base, 'seed': None, 'stage': name, 'status': 'complete', 'return': v, 'goal_probability': g,
                'expected_actions': n, 'actions_identity_error': abs((100.0 * g - n) - v), 'seconds': round(seconds, 3),
                **(extra or {})}

    def inconclusive(name, kind, started, error, extra=None):
        return {**base, 'seed': None if seed is None else seed, 'stage': name, 'status': 'inconclusive',
                **rr.timeout_result(kind, round(time.perf_counter() - started, 1)), 'error': str(error), **(extra or {})}

    with membership_index.fast_membership(), legal_cache.fast_legal_actions():
        env = rr.make_reference_env('base', cfg, table, p_max, graph, actions, task)
        filt = fe.FastGoalFilter(env)
        key0 = env.decision_key(env.initial_state())
        if stage in ('dp_full', 'dp_filtered'):
            offered = env.legal_actions if stage == 'dp_full' else filt.legal_actions
            stats, started = {}, time.perf_counter()
            extra = {'shortest_check': check_shortest(env, d_star), 'legal_at_start': len(env.legal_actions(env.initial_state())),
                     'offered_at_start': len(offered(env.initial_state())),
                     'action_set': 'all legal actions' if stage == 'dp_full' else 'actions offered by the Q filter (GoalFilteredEnv)'}
            try:
                dp = fe.solve_offered(env, offered, deadline=started + plan['dp_deadline_seconds'], keep_values=(stage == 'dp_filtered'),
                                      stats=stats)
            except (rx.Timeout, rx.TooManyStates) as error:
                write(inconclusive(stage, 'dp', started, error, {**extra, 'stats': stats}))
                return
            solve_seconds = time.perf_counter() - started
            dp_value = dp[key0]['value']
            if stage == 'dp_filtered':
                artifact = save(out, f'dp_filtered_{entry[-4:]}.pkl', dp)
            t0 = time.perf_counter()
            try:
                value = rx.evaluate(env, pilot.dp_chooser(env, dp), deadline=t0 + limit)
            except rx.Timeout as error:
                write(inconclusive(stage, 'exact_evaluation', t0, error, {**extra, 'dp_value': dp_value}))
                return
            write(values_row(stage, value, time.perf_counter() - t0,
                             {**extra, 'dp_value': dp_value, 'dp_solve_seconds': round(solve_seconds, 3), 'states': len(dp),
                              'stats': stats, 'policy_value_equals_dp': abs(value[0] - dp_value) <= TOL,
                              **({'artifact': artifact} if stage == 'dp_filtered' else {})}))
            return
        if stage == 'maxprob_replan':
            weight = lambda a: -math.log(max(1e-12, env.get_action_params(a).success_probability))  # noqa: E731
            fallback, seen, timer = {'fallback_states': set()}, {}, {'seconds': 0.0, 'calls': 0}
            t0 = time.perf_counter()
            try:
                value = rx.evaluate(env, evaluated(fe.replanner(env, weight, fallback), seen, timer), deadline=t0 + limit)
            except rx.Timeout as error:
                write(inconclusive(stage, 'exact_evaluation', t0, error))
                return
            seconds = time.perf_counter() - t0
            in_filter = sum(1 for state, a in seen.values() if a is not None and a in filt.legal_actions(state))
            write(values_row(stage, value, seconds,
                             {'action_set': 'all legal actions (no filter); replans the cheapest successful path',
                              'fallback_states': len(fallback['fallback_states']), 'decision_states_evaluated': len(seen),
                              'chosen_action_offered_by_filter': in_filter, 'policy_seconds': round(timer['seconds'], 3)}))
            return
        if stage in ('random_in_filter', 'random_unfiltered'):
            offered = filt.legal_actions if stage == 'random_in_filter' else env.legal_actions
            t0 = time.perf_counter()
            try:
                (v, g), states, n = fe.uniform_value(env, offered, deadline=t0 + limit)
            except rx.Timeout as error:
                write(inconclusive(stage, 'exact_evaluation', t0, error))
                return
            write(values_row(stage, (v, g, n), time.perf_counter() - t0,
                             {'action_set': 'uniform over the Q filter offer' if stage == 'random_in_filter'
                              else 'uniform over all legal actions (no filter)', 'decision_states_evaluated': states}))
            return
        if stage == 'q':
            rows = {r['stage']: r for r in read_lines(out / 'results.jsonl') if r['entry'] == entry and r.get('seed') is None}
            dp_full = rows['dp_full'].get('dp_value')
            dp_filtered = rows['dp_filtered'].get('dp_value') if 'dp_filtered' in rows else None
            q = plan['q_learning']
            hp = {k: q[k] for k in ('alpha', 'alpha_schedule', 'gamma', 'epsilon_start', 'epsilon_min', 'epsilon_decay',
                                    'reverse_episode_replay', 'reverse_replay_passes', 'exploration')}
            curve, snapshots = [], {}

            def observe(episode, q_table, info):
                snapshots[episode] = q_table
                counter, seen, timer = {'fallback_states': set()}, {}, {'seconds': 0.0, 'calls': 0}
                t0 = time.perf_counter()
                try:
                    value = rx.evaluate(env, evaluated(pilot.q_chooser(env, q_table, counter), seen, timer), deadline=t0 + limit)
                except rx.Timeout as error:
                    curve.append({'episode': episode, **rr.timeout_result('exact_evaluation', round(time.perf_counter() - t0, 1)),
                                  'error': str(error)})
                    return
                v, g, n = value
                curve.append({'episode': episode, 'status': 'complete', 'return': v, 'goal_probability': g, 'expected_actions': n,
                              'actions_identity_error': abs((100.0 * g - n) - v), 'exact_evaluation_seconds': round(time.perf_counter() - t0, 3),
                              'inference_seconds_total': round(timer['seconds'], 4), 'inference_calls': timer['calls'],
                              'inference_microseconds_per_decision': round(1e6 * timer['seconds'] / max(1, timer['calls']), 1),
                              'q_table_states': len(q_table), 'fallback_states': len(counter['fallback_states']),
                              'decision_states_evaluated': len(seen),
                              'exceeds_dp_full': dp_full is not None and v > dp_full + TOL,
                              'exceeds_dp_filtered': dp_filtered is not None and v > dp_filtered + TOL,
                              'q_key_remaining_steps': _remaining_histogram(q_table, horizon)})

            wrapped = ft.FastTrainEnv(env)
            recorder = EpisodeRecorder(wrapped)
            t0 = time.perf_counter()
            q_final, tried, info = v23.train(recorder, seed, hp, q['episodes'], checkpoints=tuple(q['checkpoints']),
                                             on_checkpoint=observe)
            train_wall = time.perf_counter() - t0
            tag = f'{entry[-4:]}_seed{seed}'
            artifacts = {'q_table': save(out, f'q_table_{tag}.pkl', q_final), 'tried': save(out, f'tried_{tag}.pkl', tried),
                         'checkpoint_q_tables': save(out, f'q_checkpoints_{tag}.pkl', snapshots),
                         'episode_goals': save(out, f'episode_goals_{tag}.pkl', recorder.goals)}
            goals = recorder.goals
            windows = [(1, 1000), (1001, 3000), (3001, 10000)]
            write({**base, 'seed': seed, 'stage': 'q_learning', 'status': 'complete', 'episodes': q['episodes'],
                   'seconds_including_evaluation': round(time.perf_counter() - t0, 1),
                   'training_seconds': round(info['training_seconds'], 1), 'first_success_episode': info['first_success_episode'],
                   'training_success_rate': info['training_success_rate'], 'q_table_size': info['q_table_size'],
                   'training_env': 'FastTrainEnv(env) (plan r4; equal to GoalFilteredEnv(env) for the trainer)',
                   'train_wall_seconds_including_checkpoint_evaluations': round(train_wall, 1),
                   'episodes_recorded': len(goals), 'trainer_success_rate_matches_recorder':
                       abs(sum(goals) / max(1, len(goals)) - info['training_success_rate']) <= TOL,
                   'goal_rate_by_window': {f'{a}-{b}': sum(goals[a - 1:b]) / max(1, len(goals[a - 1:b])) for a, b in windows},
                   'artifacts': artifacts,
                   'evaluation_env': 'unfiltered env, greedy Q, smallest-legal-id fallback', 'curve': curve,
                   'filter_stats': wrapped.stats, 'dp_full': dp_full, 'dp_filtered': dp_filtered,
                   'return': curve[-1].get('return') if curve else None,
                   'goal_probability': curve[-1].get('goal_probability') if curve else None})
            return
    raise SystemExit(f'unknown stage {stage}')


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


class EpisodeRecorder:
    """Transparent proxy that records, per episode, whether a sampled transition reached the goal. Changes nothing."""

    def __init__(self, env):
        self._env = env
        self.goals = []

    def __getattr__(self, name):
        return getattr(self._env, name)

    def initial_state(self):
        self.goals.append(False)
        return self._env.initial_state()

    def sampled_transition(self, state, action_id, rng):
        result = self._env.sampled_transition(state, action_id, rng)
        if result[3].get('is_goal'):
            self.goals[-1] = True
        return result


def _remaining_histogram(q_table, horizon):
    """Q keys are env.decision_key = (ADState.canonical_sort_key() -> (remaining_steps, ...), alert, failed)."""
    counts = {}
    for key in q_table:
        remaining = key[0][0]
        counts[remaining] = counts.get(remaining, 0) + 1
    return {'by_remaining_steps': {str(k): v for k, v in sorted(counts.items())},
            'all_within_1_to_horizon': all(isinstance(k, int) and 1 <= k <= horizon for k in counts)}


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
    row = {'args': args[:1] + args[2:], 'exit_code': child.returncode, 'killed_by_parent': killed, 'kill_after_seconds': kill_after,
           'wall_seconds': round(time.perf_counter() - started, 1), 'max_rss_mib_sampled': round(max_rss / 1048576, 1),
           'output_tail': (output or '').splitlines()[-8:]}
    with open(log, 'a', encoding='utf-8') as handle:
        handle.write(json.dumps(row) + '\n')
    print(json.dumps({k: v for k, v in row.items() if k != 'output_tail'}), flush=True)
    return row


def parent(plan_path, out, only_entry=None, seeds=None):
    plan = yaml.safe_load(open(plan_path, encoding='utf-8'))
    for path, digest in plan['locked'].items():
        if sha256(ROOT / path) != digest:
            raise SystemExit(f'changed since the r4 plan was written: {path}')
    from r3_tuning import check_inputs
    r3 = yaml.safe_load(open(ROOT / plan['r3_plan'], encoding='utf-8'))
    check_inputs(r3)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    manifest = out / 'run_manifest.json'
    digest = sha256(plan_path)
    if manifest.exists():
        if json.loads(manifest.read_text(encoding='utf-8'))['plan_sha256'] != digest:
            raise SystemExit('this out dir belongs to another plan: refusing to write into it')
    else:
        manifest.write_text(json.dumps({'plan': str(plan_path), 'plan_sha256': digest, 'created': time.strftime('%Y-%m-%dT%H:%M:%S')},
                                       indent=1), encoding='utf-8')
    entries = r3['split']['tuning_entries']
    if only_entry:
        entries = [e for e in entries if e.endswith('-' + only_entry)]
    seeds = seeds or plan['q_learning']['seeds']
    kill = plan['kill_after_seconds']
    for entry in entries:
        for stage in BASELINE_STAGES:
            if any(r['entry'] == entry and r.get('stage') == stage for r in read_lines(out / 'results.jsonl')):
                continue
            row = run_child([stage, str(plan_path), entry, str(out)], kill[stage], out / 'parent.jsonl')
            if row['killed_by_parent'] or row['exit_code'] != 0:
                with open(out / 'results.jsonl', 'a', encoding='utf-8') as handle:
                    handle.write(json.dumps({'entry': entry, 'seed': None, 'stage': stage, 'status': 'inconclusive',
                                             'reason': 'killed_by_parent' if row['killed_by_parent'] else f"exit_code_{row['exit_code']}",
                                             'seconds': row['wall_seconds'], 'reward': None, 'terminal': None}) + '\n')
        rows = {r['stage']: r for r in read_lines(out / 'results.jsonl') if r['entry'] == entry and r.get('seed') is None}
        if rows.get('dp_full', {}).get('status') != 'complete':
            print(json.dumps({'entry': entry, 'q_skipped': 'dp_full not complete'}), flush=True)
            continue
        for seed in seeds:
            if any(r['entry'] == entry and r.get('seed') == seed for r in read_lines(out / 'results.jsonl')):
                continue
            row = run_child(['q', str(plan_path), entry, str(out), str(seed)], kill['q_learning'], out / 'parent.jsonl')
            if row['killed_by_parent'] or row['exit_code'] != 0:
                with open(out / 'results.jsonl', 'a', encoding='utf-8') as handle:
                    handle.write(json.dumps({'entry': entry, 'seed': seed, 'stage': 'q_learning', 'status': 'inconclusive',
                                             'reason': 'killed_by_parent' if row['killed_by_parent'] else f"exit_code_{row['exit_code']}",
                                             'seconds': row['wall_seconds'], 'reward': None, 'terminal': None}) + '\n')


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--worker':
        stage, plan_path, entry, out = sys.argv[2:6]
        worker(stage, plan_path, entry, out, int(sys.argv[6]) if len(sys.argv) > 6 else None)
    else:
        parser = argparse.ArgumentParser()
        parser.add_argument('plan')
        parser.add_argument('out')
        parser.add_argument('--entry')
        parser.add_argument('--seeds')
        a = parser.parse_args()
        parent(a.plan, a.out, a.entry, [int(s) for s in a.seeds.split(',')] if a.seeds else None)
