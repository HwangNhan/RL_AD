"""Smoke test of the experimental exact DP (reward_reference_exact) at H = d* + 1. Not a pilot: no Q-learning, no baselines.

    python scripts/reward_reference_h1_smoke.py <smoke_plan.yaml> <out dir>            # parent: runs the plan's entries in order
    python scripts/reward_reference_h1_smoke.py --worker <smoke_plan.yaml> <entry> <result.json>

The parent starts one child process per entry and polls it every second. The child prints `DP_STARTED` right before the
solve; the parent kills it once the solve has run plan['dp_deadline_seconds'] + plan['kill_grace_seconds'] (the child also
stops itself at the deadline, checked at every new decision state). Each exact evaluation in the child has its own
plan['evaluation_deadline_seconds']. A killed or timed-out stage is `inconclusive`; the budget is never raised.
Peak memory: the child's own PeakWorkingSetSize, and the parent's sampled max RSS of the child (psutil) when it is killed.

Child stages, in order, each recorded as soon as it ends:
1. d* re-check on this environment (same function as the pilot-2 runner);
2. exact DP (`reward_reference_exact.solve`, keep_values=False);
3. exact evaluation of the DP policy with `reward_reference_exact.evaluate` (must equal the DP value within 1e-9);
4. the same DP policy with the pilot evaluator `reward_reference_pilot.exact` (unchanged code; independent cross-check);
5. the fixed policy "smallest legal id" with both evaluators.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'src'))

TOL = 1e-9


def worker(plan_path, entry, result_path):
    from r3_build_graph import peak_memory_mib
    from r3_tuning import build, horizon_of
    from reward_reference_pilot import exact
    from reward_reference_pilot_h import Deadline, EvaluationTimeout, check_shortest
    from rladpath.env import legal_cache, membership_index
    from rladpath.env import reward_reference as rr
    from rladpath.env import reward_reference_exact as rx
    from rladpath.experiment_v2 import pilot_v22 as pilot
    from rladpath.experiment_v2 import v22
    sys.setrecursionlimit(10_000)

    plan = yaml.safe_load(open(plan_path, encoding='utf-8'))
    r3 = yaml.safe_load(open(ROOT / plan['r3_plan'], encoding='utf-8'))
    result = {'entry': entry, 'stages': {}}

    def save():
        result['peak_working_set_mib'] = peak_memory_mib()
        Path(result_path).write_text(json.dumps(result, indent=1), encoding='utf-8')

    t0 = time.perf_counter()
    graph, actions = build(r3)
    cfg = v22.read_config(ROOT / r3['env_config']['path'])
    table, p_max = v22.load_table22(ROOT / r3['risk_table']['path'])
    d_star = horizon_of(r3, entry)
    horizon = d_star + plan['horizon_offset']
    task = {'entry': entry, 'target': r3['target'], 'horizon': horizon, 'goal_mode': r3['goal_mode']}
    result.update(d_star=d_star, horizon=horizon, setup_seconds=round(time.perf_counter() - t0, 1))
    limit = plan['evaluation_deadline_seconds']
    with membership_index.fast_membership(), legal_cache.fast_legal_actions():
        env = rr.make_reference_env('base', cfg, table, p_max, graph, actions, task)
        result['stages']['shortest_check'] = check_shortest(env, d_star)
        result['legal_at_start'] = len(env.legal_actions(env.initial_state()))
        save()
        print('DP_STARTED', flush=True)
        stats, started = {}, time.perf_counter()
        try:
            dp = rx.solve(env, deadline=started + plan['dp_deadline_seconds'], keep_values=False, stats=stats)
        except (rx.Timeout, rx.TooManyStates) as error:
            result['stages']['dp'] = {**rr.timeout_result('dp', round(time.perf_counter() - started, 1)), 'error': str(error),
                                      'stats': stats}
            save()
            return
        key = env.decision_key(env.initial_state())
        dp_value = dp[key]['value']
        result['stages']['dp'] = {'status': 'complete', 'seconds': round(time.perf_counter() - started, 1), 'value': dp_value,
                                  'states': len(dp), 'stats': stats}
        save()
        print('DP_DONE', flush=True)
        policies = {'dp': pilot.dp_chooser(env, dp),
                    'smallest_id': lambda s: (sorted(env.legal_actions(s)) or [None])[0]}
        for name, choose in policies.items():
            for evaluator in ('new_evaluate', 'pilot_exact'):
                t1 = time.perf_counter()
                try:
                    if evaluator == 'new_evaluate':
                        value = rx.evaluate(env, choose, deadline=t1 + limit)
                    else:
                        value = exact(Deadline(env, limit), choose)
                    row = {'status': 'complete', 'return': value[0], 'goal_probability': value[1], 'expected_actions': value[2],
                           'identity_error': abs(value[0] - (100.0 * value[1] - value[2]))}
                except (rx.Timeout, EvaluationTimeout) as error:
                    row = {**rr.timeout_result('exact_evaluation', round(time.perf_counter() - t1, 1)), 'error': str(error)}
                row['seconds'] = round(time.perf_counter() - t1, 2)
                result['stages'][f'{name}/{evaluator}'] = row
                save()
        checks = {}
        dp_eval = [result['stages'][f'dp/{e}'] for e in ('new_evaluate', 'pilot_exact')]
        if all(r['status'] == 'complete' for r in dp_eval):
            checks['dp_policy_value_equals_dp'] = all(abs(r['return'] - dp_value) <= TOL for r in dp_eval)
        fixed = [result['stages'][f'smallest_id/{e}'] for e in ('new_evaluate', 'pilot_exact')]
        if all(r['status'] == 'complete' for r in fixed):
            checks['fixed_policy_evaluators_agree'] = abs(fixed[0]['return'] - fixed[1]['return']) <= TOL
            checks['fixed_policy_not_above_dp'] = fixed[0]['return'] <= dp_value + TOL
        checks['identity_E_G_equals_100P_minus_actions'] = all(r['identity_error'] <= 1e-6 for r in dp_eval + fixed
                                                               if r['status'] == 'complete')
        result['checks'] = checks
        save()


def parent(plan_path, out):
    import psutil
    plan = yaml.safe_load(open(plan_path, encoding='utf-8'))
    from reward_reference_pilot import sha256
    for path, digest in plan['locked'].items():
        if sha256(ROOT / path) != digest:
            raise SystemExit(f'changed since the smoke plan was written: {path}')
    r3 = yaml.safe_load(open(ROOT / plan['r3_plan'], encoding='utf-8'))
    from r3_tuning import check_inputs
    check_inputs(r3)  # dataset, risk table, env config, task source and the R3 code, as locked by the R3 plan
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    kill_after = plan['dp_deadline_seconds'] + plan['kill_grace_seconds']
    for suffix in plan['entries']:
        entry = next(e for e in r3['split']['tuning_entries'] if e.endswith('-' + str(suffix)))
        result_path = out / f'smoke_{suffix}.json'
        if result_path.exists():
            continue
        child = subprocess.Popen([sys.executable, __file__, '--worker', str(plan_path), entry, str(result_path)],
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        proc = psutil.Process(child.pid)
        os_blocking = _reader(child)
        dp_started = dp_done = None
        max_rss, killed, log = 0, False, []
        t0 = time.perf_counter()
        while child.poll() is None:
            for line in os_blocking():
                log.append(line)
                if line.startswith('DP_STARTED'):
                    dp_started = time.perf_counter()
                if line.startswith('DP_DONE'):
                    dp_done = time.perf_counter()
            try:
                max_rss = max(max_rss, proc.memory_info().rss)
            except psutil.Error:
                pass
            if dp_started is not None and dp_done is None and time.perf_counter() - dp_started > kill_after:
                child.kill()
                killed = True
                break
            time.sleep(1.0)
        child.wait()
        log.extend(os_blocking())
        summary = {'entry': entry, 'exit_code': child.returncode, 'killed_by_parent': killed,
                   'wall_seconds': round(time.perf_counter() - t0, 1),
                   'dp_seconds_seen_by_parent': round((dp_done or time.perf_counter()) - dp_started, 1) if dp_started else None,
                   'max_rss_mib_sampled': round(max_rss / 1048576, 1), 'child_output_tail': log[-20:]}
        if killed:
            partial = json.loads(result_path.read_text(encoding='utf-8')) if result_path.exists() else {'entry': entry, 'stages': {}}
            partial['stages']['dp'] = {'status': 'inconclusive', 'reason': 'computation_timeout', 'stage': 'dp',
                                       'error': f'killed by the parent after {kill_after} s', 'reward': None, 'terminal': None}
            result_path.write_text(json.dumps(partial, indent=1), encoding='utf-8')
        with open(out / 'smoke_parent.jsonl', 'a', encoding='utf-8') as handle:
            handle.write(json.dumps(summary) + '\n')
        print(json.dumps({k: v for k, v in summary.items() if k != 'child_output_tail'}), flush=True)


def _reader(child):
    """Non-blocking line reader for the child's stdout (a thread fills a queue)."""
    import queue
    import threading
    lines = queue.Queue()

    def pump():
        for line in child.stdout:
            lines.put(line.rstrip('\n'))

    threading.Thread(target=pump, daemon=True).start()

    def drain():
        out = []
        while True:
            try:
                out.append(lines.get_nowait())
            except queue.Empty:
                return out
    return drain


if __name__ == '__main__':
    if sys.argv[1] == '--worker':
        worker(sys.argv[2], sys.argv[3], sys.argv[4])
    else:
        parent(sys.argv[1], sys.argv[2])
