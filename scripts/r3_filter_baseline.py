"""R3 diagnostic: how much of Q/DP does the action filter alone explain?

    python scripts/r3_filter_baseline.py outputs/review3/training/tuning_plan_v2.yaml outputs/review3/training/tuning_v2 out.jsonl [--split tuning|report]

For every task with a complete DP in <tuning dir>/tasks.jsonl (or, with --split report, the plan's report entries), the exact expected
return on the UNFILTERED env of two policies that use no learning:
* `random_in_filter`: uniform over the actions the training filter (GoalFilteredEnv) offers;
* `random_unfiltered`: uniform over all legal actions.
Both are evaluated exactly (expectation over the policy's own choice and over outcomes), divided by the task's DP value. If
random_in_filter is already close to the learned Q/DP, the learner adds little beyond the filter, and the report must say so.
Same inputs and code as the tuning run (hash-checked by r3_tuning.check_inputs).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'src'))

import yaml  # noqa: E402
from r3_tuning import build, check_inputs, horizon_of, read_lines  # noqa: E402
from rladpath.env import legal_cache, membership_index  # noqa: E402
from rladpath.env.goal_filter import GoalFilteredEnv  # noqa: E402
from rladpath.experiment_v2 import v22  # noqa: E402

sys.setrecursionlimit(10_000)


def uniform_value(env, offered):
    """(expected return, goal probability) of choosing uniformly among offered(state) on `env`; empty offer = abandon."""
    memo = {}

    def value(state):
        key = env.decision_key(state)
        if key in memo:
            return memo[key]
        choices = offered(state)
        if not choices:
            memo[key] = (env.abandon(state)[0], 0.0)
            return memo[key]
        total, goal = 0.0, 0.0
        for action_id in choices:
            for probability, success, detected in env.outcome_distribution(state, action_id):
                if probability == 0.0:
                    continue
                nxt, reward, done, info = env.outcome(state, action_id, success, detected)
                if done:
                    total += probability * reward
                    goal += probability * (1.0 if info['is_goal'] else 0.0)
                else:
                    v, g = value(nxt)
                    total += probability * (reward + v)
                    goal += probability * g
        memo[key] = (total / len(choices), goal / len(choices))
        return memo[key]

    return value(env.initial_state()), len(memo)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('plan')
    parser.add_argument('tuning_dir')
    parser.add_argument('out')
    parser.add_argument('--split', choices=('tuning', 'report'), default='tuning')
    a = parser.parse_args()
    plan = yaml.safe_load(open(a.plan, encoding='utf-8'))
    check_inputs(plan)
    if a.split == 'report':
        raise SystemExit('report split: DP values come from the report run; not available yet')
    tasks = [t for t in read_lines(Path(a.tuning_dir) / 'tasks.jsonl') if t['dp_status'] == 'complete']
    done = {r['entry'] for r in read_lines(a.out)}
    graph, actions = build(plan)
    cfg = v22.read_config(ROOT / plan['env_config']['path'])
    table, p_max = v22.load_table22(ROOT / plan['risk_table']['path'])
    with membership_index.fast_membership(), legal_cache.fast_legal_actions():
        for t in tasks:
            if t['entry'] in done:
                continue
            task = {'entry': t['entry'], 'target': plan['target'], 'horizon': horizon_of(plan, t['entry']), 'goal_mode': plan['goal_mode']}
            env = v22.make_env22(cfg, table, p_max, graph, actions, task)
            wrapped = GoalFilteredEnv(env)
            row = {'entry': t['entry'], 'dp_value': t['dp_value']}
            for name, offered in (('random_in_filter', wrapped.legal_actions), ('random_unfiltered', env.legal_actions)):
                started = time.perf_counter()
                (value, goal), states = uniform_value(env, offered)
                row[name] = {'value': value, 'goal_probability': goal, 'over_dp': value / t['dp_value'], 'states': states,
                             'seconds': round(time.perf_counter() - started, 1)}
            with open(a.out, 'a', encoding='utf-8') as handle:
                handle.write(json.dumps(row) + '\n')
            print(json.dumps({'entry': row['entry'][-4:], 'in_filter': round(row['random_in_filter']['over_dp'], 4),
                              'unfiltered': round(row['random_unfiltered']['over_dp'], 4)}), flush=True)


if __name__ == '__main__':
    main()
