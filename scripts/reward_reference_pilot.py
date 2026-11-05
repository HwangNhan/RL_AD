"""Pilot of reward_reference_v1_base (no defender) on the R3 tuning entries. Not a tuning run; nothing here selects anything.

    python scripts/reward_reference_pilot.py <pilot_plan.yaml> <out dir> [--entries N] [--seeds 1,2] [--episodes N]

Per task, everything on the SAME ReferenceBaseEnv (same start, target, horizon d*, success probabilities, retry rule):
* dp            exact optimum (knows the full model: transitions and success probabilities)
* maxprob_replan re-plans the most likely successful path, weight -ln p_success (graph + success probabilities)
* random_in_filter / random_unfiltered   uniform choice, no learning
* q_learning    learns from sampled transitions on GoalFilteredEnv(env) (filter knows the graph); evaluated greedy on env
Every value is EXACT (expectation over outcomes), so there is no evaluation-episode budget to equalise. Reported per policy:
expected return (gamma = 1, so the discounted and undiscounted objectives are the same), goal probability, expected number of
actions (= 100*P(goal) - return under this profile; checked against a direct count), seconds. A DP that runs out of time is
`inconclusive` (counted, never dropped and never a failure).
"""
from __future__ import annotations

import argparse
import hashlib
import heapq
import itertools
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
from rladpath.env import legal_cache, membership_index  # noqa: E402
from rladpath.env import reward_reference as rr  # noqa: E402
from rladpath.env.goal_filter import GoalFilteredEnv  # noqa: E402
from rladpath.experiment_v2 import adaptive_gate as ag  # noqa: E402
from rladpath.experiment_v2 import pilot_v22 as pilot  # noqa: E402
from rladpath.experiment_v2 import v22, v23  # noqa: E402

sys.setrecursionlimit(10_000)


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def exact(env, choose):
    """(return, goal probability, expected actions) of a memoryless deterministic policy; None = stop (abandon)."""
    memo = {}

    def value(state):
        key = env.decision_key(state)
        if key in memo:
            return memo[key]
        action_id = choose(state)
        if action_id is None or action_id not in env.legal_actions(state):
            memo[key] = (env.abandon(state)[0], 0.0, 0.0)
            return memo[key]
        total = goal = actions = 0.0
        for probability, success, detected in env.outcome_distribution(state, action_id):
            if probability == 0.0:
                continue
            nxt, reward, done, info = env.outcome(state, action_id, success, detected)
            v, g, n = (0.0, 1.0 if info['is_goal'] else 0.0, 0.0) if done else value(nxt)
            total += probability * (reward + v)
            goal += probability * g
            actions += probability * (1.0 + n)
        memo[key] = (total, goal, actions)
        return memo[key]

    return value(env.initial_state())


def replanner(env, weight, counter=None):
    """Memoryless re-planning policy: first action of the cheapest successful path from the current AD state.

    With no path left it still acts (smallest legal action id, counted in `counter`), exactly like the Q-table fallback:
    neither the exact DP nor the Q-learner can stop while an action is legal, so a stopping baseline would be judged under
    a different rule (smoke test 2026-11-01: a stopping max-prob planner scored 67.678 > DP 67.380 on entry 1026).
    """
    base, cache = env.base_env, {}

    def choose(state):
        key = env.decision_key(state)
        if key in cache:
            return cache[key]
        cache[key] = plan_first(state)
        if cache[key] is None:
            legal = env.legal_actions(state)
            cache[key] = sorted(legal)[0] if legal else None
            if counter is not None and legal:
                counter['fallback_states'].add(key)
        return cache[key]

    def plan_first(state):
        failed = {a for a in state.failed_actions if not env.get_action_params(a).retryable}
        order = itertools.count()
        heap, best, found = [(0.0, next(order), state.ad_state, None)], {state.ad_state: 0.0}, None
        while heap:
            cost, _, ad, first = heapq.heappop(heap)
            if cost > best.get(ad, math.inf):
                continue
            if base.is_goal(ad) and first is not None:
                found = first
                break
            if ad.remaining_steps <= 0:
                continue
            depth = env.max_steps - ad.remaining_steps
            for action_id in sorted(base.get_available_actions(ad)):
                if action_id in failed:
                    continue
                nxt = base.transition(ad, action_id, depth)[0]
                new = cost + weight(action_id)
                if new < best.get(nxt, math.inf):
                    best[nxt] = new
                    heapq.heappush(heap, (new, next(order), nxt, first if first is not None else action_id))
        return found

    return choose


def row_of(name, result, seconds, extra=None):
    value, goal, actions = result
    return {'policy': name, 'return': value, 'goal_probability': goal, 'expected_actions': actions,
            'actions_identity_error': abs((100.0 * goal - actions) - value), 'seconds': round(seconds, 3), **(extra or {})}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('plan')
    parser.add_argument('out')
    parser.add_argument('--entries', type=int)
    parser.add_argument('--seeds')
    parser.add_argument('--episodes', type=int)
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
    done = {(r['entry'], r.get('seed')) for r in read_lines(out / 'results.jsonl')}
    graph, actions = build(r3)
    cfg = v22.read_config(ROOT / r3['env_config']['path'])
    table, p_max = v22.load_table22(ROOT / r3['risk_table']['path'])
    entries = r3['split']['tuning_entries'][:a.entries]
    with membership_index.fast_membership(), legal_cache.fast_legal_actions():
        for entry in entries:
            task = {'entry': entry, 'target': r3['target'], 'horizon': horizon_of(r3, entry), 'goal_mode': r3['goal_mode']}
            env = rr.make_reference_env('base', cfg, table, p_max, graph, actions, task)
            if (entry, None) not in done:
                started = time.perf_counter()
                try:
                    dp = ag.solve_with_action_values(env, deadline=started + plan['dp_deadline_seconds'])
                except ag.TooLarge as error:
                    row = {'entry': entry, 'seed': None, 'status': 'inconclusive', 'reason': str(error),
                           **rr.timeout_result('dp', round(time.perf_counter() - started, 1))}
                    with open(out / 'results.jsonl', 'a', encoding='utf-8') as handle:
                        handle.write(json.dumps(row) + '\n')
                    print(json.dumps(row), flush=True)
                    continue
                rows = [row_of('dp', exact(env, pilot.dp_chooser(env, dp)), time.perf_counter() - started, {'states': len(dp)})]
                dp_value = dp[env.decision_key(env.initial_state())]['value']
                assert abs(rows[0]['return'] - dp_value) < 1e-9
                for name, weight in (('maxprob_replan', lambda a_: -math.log(max(1e-12, env.get_action_params(a_).success_probability))),):
                    t0, fallback = time.perf_counter(), {'fallback_states': set()}
                    rows.append(row_of(name, exact(env, replanner(env, weight, fallback)), time.perf_counter() - t0,
                                       {'fallback_states': len(fallback['fallback_states'])}))
                wrapped = GoalFilteredEnv(env)
                for name, offered in (('random_in_filter', wrapped.legal_actions), ('random_unfiltered', env.legal_actions)):
                    t0 = time.perf_counter()
                    (value, goal), _ = uniform_value(env, offered)
                    rows.append(row_of(name, (value, goal, 100.0 * goal - value), time.perf_counter() - t0,
                                       {'expected_actions_from_identity': True}))
                for r in rows:  # DP is the optimum among policies that act while an action is legal; anything above it is a bug
                    r['exceeds_dp'] = r['return'] > dp_value + 1e-9
                row = {'entry': entry, 'seed': None, 'status': 'complete', 'horizon': task['horizon'], 'dp_value': dp_value,
                       'legal_at_start': len(env.legal_actions(env.initial_state())), 'policies': rows}
                with open(out / 'results.jsonl', 'a', encoding='utf-8') as handle:
                    handle.write(json.dumps(row) + '\n')
                print(json.dumps({'entry': entry[-4:], **{r['policy']: round(r['return'], 3) for r in rows}}), flush=True)
                done.add((entry, None))
            for seed in seeds:
                if (entry, seed) in done:
                    continue
                curve = []

                def observe(episode, q_table, info, curve=curve):
                    t0 = time.perf_counter()
                    counter = {'fallback_states': set()}
                    result = exact(env, pilot.q_chooser(env, q_table, counter))
                    curve.append(row_of('q_learning', result, time.perf_counter() - t0,
                                        {'episode': episode, 'q_table_states': len(q_table),
                                         'fallback_states': len(counter['fallback_states'])}))
                    dp_row = next((r for r in read_lines(out / 'results.jsonl') if r['entry'] == entry and r['seed'] is None), None)
                    if dp_row and dp_row['status'] == 'complete':
                        curve[-1]['exceeds_dp'] = result[0] > dp_row['dp_value'] + 1e-9

                wrapped = GoalFilteredEnv(env)
                t0 = time.perf_counter()
                _, _, info = v23.train(wrapped, seed, hp, episodes, checkpoints=tuple(checkpoints), on_checkpoint=observe)
                row = {'entry': entry, 'seed': seed, 'status': 'complete', 'episodes': episodes,
                       'seconds_including_evaluation': round(time.perf_counter() - t0, 1),
                       'training_seconds': round(info['training_seconds'], 1), 'first_success_episode': info['first_success_episode'],
                       'training_success_rate': info['training_success_rate'], 'curve': curve, 'filter_stats': wrapped.stats,
                       'peak_working_set_mib': peak_memory_mib()}
                with open(out / 'results.jsonl', 'a', encoding='utf-8') as handle:
                    handle.write(json.dumps(row) + '\n')
                print(json.dumps({'entry': entry[-4:], 'seed': seed, 'final_return': curve[-1]['return'] if curve else None,
                                  'seconds': row['seconds_including_evaluation']}), flush=True)


if __name__ == '__main__':
    main()
