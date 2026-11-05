"""Pilot 2 of reward_reference_v1_base: the same runs as scripts/reward_reference_pilot.py with horizon = d* + offset per task.

    python scripts/reward_reference_pilot_h.py <pilot_plan.yaml> <out dir> [--entries N] [--seeds 1,2] [--episodes N]

Everything is imported unchanged from reward_reference_pilot (policies, exact evaluation, row format). Differences, all declared
in the plan:
* `inconclusive` rows keep the solver's own message in `error` (r2; r1 lost it to timeout_result's `reason`).
* horizon = d* + plan['horizon_offset'] (d* = the R3 scan's shortest_depth); before anything else the script re-checks d*
  on this environment: the goal is reachable by successful actions within d* steps and not within d* - 1.
* every exact evaluation (baselines and Q checkpoints), not only the DP, gets plan['evaluation_deadline_seconds']; running
  out is recorded as `inconclusive` for that policy (pilot 1 had no evaluation deadline and needed none at H = d*).
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'src'))

from r3_build_graph import peak_memory_mib  # noqa: E402
from r3_filter_baseline import uniform_value  # noqa: E402
from r3_tuning import build, check_inputs, horizon_of, read_lines  # noqa: E402
from reward_reference_pilot import exact, replanner, row_of, sha256  # noqa: E402
from rladpath.env import legal_cache, membership_index  # noqa: E402
from rladpath.env import reward_reference as rr  # noqa: E402
from rladpath.env.goal_filter import GoalFilteredEnv  # noqa: E402
from rladpath.experiment_v2 import adaptive_gate as ag  # noqa: E402
from rladpath.experiment_v2 import pilot_v22 as pilot  # noqa: E402
from rladpath.experiment_v2 import v22, v23  # noqa: E402

sys.setrecursionlimit(10_000)


class EvaluationTimeout(RuntimeError):
    pass


class Deadline:
    """Proxy that raises EvaluationTimeout once the deadline passes; transitions and rewards are the wrapped env's."""

    def __init__(self, env, seconds):
        self._env, self._deadline = env, time.perf_counter() + seconds

    def __getattr__(self, name):
        return getattr(self._env, name)

    def outcome_distribution(self, state, action_id):
        if time.perf_counter() > self._deadline:
            raise EvaluationTimeout('evaluation deadline reached')
        return self._env.outcome_distribution(state, action_id)


def counted(choose, seen, key):
    """Same policy; records every decision state the exact evaluation asks it about (the fallback denominator)."""
    def wrapped(state):
        seen.add(key(state))
        return choose(state)
    return wrapped


def guarded(name, run, seconds, extra=None):
    t0 = time.perf_counter()
    try:
        result = run()
    except EvaluationTimeout:
        return {'policy': name, 'status': 'inconclusive', **rr.timeout_result('exact_evaluation', round(time.perf_counter() - t0, 1)),
                **(extra or {})}
    return {**row_of(name, result, time.perf_counter() - t0, extra), 'status': 'complete'}


def check_shortest(env, d_star):
    """(reachable within d*, reachable within d* - 1) by successful actions only, on this environment's dynamics."""
    start = env.initial_state().ad_state
    within = GoalFilteredEnv(env).can_reach(start)
    shorter = GoalFilteredEnv(env).can_reach(start.__class__(controlled_principals=start.controlled_principals,
                                                             added_memberships=start.added_memberships,
                                                             obtained_tickets=start.obtained_tickets,
                                                             remaining_steps=d_star - 1)) if d_star > 1 else False
    exact_d = None
    for h in range(1, start.remaining_steps + 1):
        probe = start.__class__(controlled_principals=start.controlled_principals, added_memberships=start.added_memberships,
                                obtained_tickets=start.obtained_tickets, remaining_steps=h)
        if GoalFilteredEnv(env).can_reach(probe):
            exact_d = h
            break
    return {'reachable_within_horizon': within, 'reachable_within_d_star_minus_1': shorter, 'shortest_depth_recomputed': exact_d}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('plan')
    parser.add_argument('out')
    parser.add_argument('--entries', type=int)
    parser.add_argument('--seeds')
    parser.add_argument('--episodes', type=int)
    parser.add_argument('--entry', help='smoke only: run this one tuning entry')
    a = parser.parse_args()
    plan = yaml.safe_load(open(a.plan, encoding='utf-8'))
    for path, digest in plan['locked'].items():
        if sha256(ROOT / path) != digest:
            raise SystemExit(f'changed since the pilot plan was written: {path}')
    r3 = yaml.safe_load(open(ROOT / plan['r3_plan'], encoding='utf-8'))
    check_inputs(r3)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    seeds = [int(s) for s in a.seeds.split(',')] if a.seeds else plan['q_learning']['seeds']
    episodes = a.episodes or plan['q_learning']['episodes']
    checkpoints = [c for c in plan['q_learning']['checkpoints'] if c <= episodes]
    hp = {k: plan['q_learning'][k] for k in ('alpha', 'alpha_schedule', 'gamma', 'epsilon_start', 'epsilon_min', 'epsilon_decay',
                                             'reverse_episode_replay', 'reverse_replay_passes', 'exploration')}
    limit = plan['evaluation_deadline_seconds']
    done = {(r['entry'], r.get('seed')) for r in read_lines(out / 'results.jsonl')}
    graph, actions = build(r3)
    cfg = v22.read_config(ROOT / r3['env_config']['path'])
    table, p_max = v22.load_table22(ROOT / r3['risk_table']['path'])
    entries = r3['split']['tuning_entries'][:a.entries]
    if a.entry:
        if a.entry not in entries:
            raise SystemExit("--entry must be one of the plan's tuning entries")
        entries = [a.entry]

    def write(row):
        with open(out / 'results.jsonl', 'a', encoding='utf-8') as handle:
            handle.write(json.dumps(row) + '\n')

    with membership_index.fast_membership(), legal_cache.fast_legal_actions():
        for entry in entries:
            d_star = horizon_of(r3, entry)
            horizon = d_star + plan['horizon_offset']
            task = {'entry': entry, 'target': r3['target'], 'horizon': horizon, 'goal_mode': r3['goal_mode']}
            env = rr.make_reference_env('base', cfg, table, p_max, graph, actions, task)
            dp_row = next((r for r in read_lines(out / 'results.jsonl') if r['entry'] == entry and r['seed'] is None), None)
            if dp_row is None:
                shortest = check_shortest(env, d_star)
                started = time.perf_counter()
                try:
                    dp = ag.solve_with_action_values(env, deadline=started + plan['dp_deadline_seconds'])
                except ag.TooLarge as error:
                    dp_row = {'entry': entry, 'seed': None, **rr.timeout_result('dp', round(time.perf_counter() - started, 1)),
                              'error': str(error), 'd_star': d_star, 'horizon': horizon, 'shortest_check': shortest,
                              'dp_deadline_seconds': plan['dp_deadline_seconds']}
                    write(dp_row)
                    print(json.dumps({k: dp_row[k] for k in ('entry', 'status', 'error', 'seconds')}), flush=True)
                    continue
                dp_seconds = time.perf_counter() - started
                dp_value = dp[env.decision_key(env.initial_state())]['value']
                rows = [guarded('dp', lambda: exact(Deadline(env, limit), pilot.dp_chooser(env, dp)), limit,
                                {'states': len(dp), 'dp_solve_seconds': round(dp_seconds, 3)})]
                for name, weight in (('maxprob_replan', lambda a_: -math.log(max(1e-12, env.get_action_params(a_).success_probability))),):
                    fallback, asked = {'fallback_states': set()}, set()
                    rows.append(guarded(name, lambda: exact(Deadline(env, limit), counted(replanner(env, weight, fallback), asked, env.decision_key)), limit))
                    rows[-1]['fallback_states'] = len(fallback['fallback_states'])
                    rows[-1]['decision_states_evaluated'] = len(asked)
                wrapped = GoalFilteredEnv(env)
                for name, offered in (('random_in_filter', wrapped.legal_actions), ('random_unfiltered', env.legal_actions)):
                    def run(offered=offered):
                        (value, goal), _ = uniform_value(Deadline(env, limit), offered)
                        return value, goal, 100.0 * goal - value
                    rows.append(guarded(name, run, limit, {'expected_actions_from_identity': True}))
                for r in rows:
                    if r['status'] == 'complete':
                        r['exceeds_dp'] = r['return'] > dp_value + 1e-9
                dp_row = {'entry': entry, 'seed': None, 'status': 'complete', 'd_star': d_star, 'horizon': horizon, 'dp_value': dp_value,
                          'shortest_check': shortest, 'legal_at_start': len(env.legal_actions(env.initial_state())), 'policies': rows}
                write(dp_row)
                print(json.dumps({'entry': entry[-4:], 'h': horizon, **{r['policy']: (round(r['return'], 3) if r['status'] == 'complete'
                                                                                      else r['status']) for r in rows}}), flush=True)
            if dp_row['status'] != 'complete':
                continue
            for seed in seeds:
                if (entry, seed) in done:
                    continue
                curve = []

                def observe(episode, q_table, info, curve=curve):
                    counter, asked = {'fallback_states': set()}, set()
                    row = guarded('q_learning', lambda: exact(Deadline(env, limit), counted(pilot.q_chooser(env, q_table, counter), asked, env.decision_key)),
                                  limit, {'episode': episode, 'q_table_states': len(q_table)})
                    row['fallback_states'] = len(counter['fallback_states'])
                    row['decision_states_evaluated'] = len(asked)
                    if row['status'] == 'complete':
                        row['exceeds_dp'] = row['return'] > dp_row['dp_value'] + 1e-9
                    curve.append(row)

                wrapped = GoalFilteredEnv(env)
                t0 = time.perf_counter()
                _, _, info = v23.train(wrapped, seed, hp, episodes, checkpoints=tuple(checkpoints), on_checkpoint=observe)
                row = {'entry': entry, 'seed': seed, 'status': 'complete', 'horizon': horizon, 'episodes': episodes,
                       'seconds_including_evaluation': round(time.perf_counter() - t0, 1),
                       'training_seconds': round(info['training_seconds'], 1), 'first_success_episode': info['first_success_episode'],
                       'training_success_rate': info['training_success_rate'], 'curve': curve, 'filter_stats': wrapped.stats,
                       'peak_working_set_mib': peak_memory_mib()}
                write(row)
                print(json.dumps({'entry': entry[-4:], 'seed': seed, 'final': curve[-1].get('return') if curve else None,
                                  'seconds': row['seconds_including_evaluation']}), flush=True)


if __name__ == '__main__':
    main()
