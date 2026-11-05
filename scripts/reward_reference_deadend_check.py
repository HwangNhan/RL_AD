"""Structural check for a reward_reference_v1_base pilot: can ANY policy end an episode before the horizon without the goal?

    python scripts/reward_reference_deadend_check.py <pilot_plan.yaml> <out.json> [--horizon-offset K] [--deadline S]

Enumerates every state reachable from the start under every legal action and both outcomes (the space the exact DP covers) and
counts transitions by `terminal_reason` (goal / horizon / dead_end). If no `dead_end` transition exists and goals only occur
with 0 steps left, every trajectory of every policy has exactly H actions, so E[G] = 100 P(goal) - H. Read-only.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'src'))

from r3_tuning import build, horizon_of  # noqa: E402
from rladpath.env import legal_cache, membership_index  # noqa: E402
from rladpath.env import reward_reference as rr  # noqa: E402
from rladpath.experiment_v2 import v22  # noqa: E402


def enumerate_terminals(env, deadline):
    seen, stack, reasons, goal_remaining = set(), [env.initial_state()], Counter(), Counter()
    no_action_states = 0
    while stack:
        if time.perf_counter() > deadline:
            return None
        state = stack.pop()
        key = env.decision_key(state)
        if key in seen:
            continue
        seen.add(key)
        legal = env.legal_actions(state)
        if not legal:
            no_action_states += 1
        for action_id in legal:
            for probability, success, detected in env.outcome_distribution(state, action_id):
                if probability == 0.0:
                    continue
                nxt, _, done, info = env.outcome(state, action_id, success, detected)
                if done:
                    reasons[info['terminal_reason']] += 1
                    if info['is_goal']:
                        goal_remaining[nxt.ad_state.remaining_steps] += 1
                else:
                    stack.append(nxt)
    return {'decision_states': len(seen), 'terminal_transitions_by_reason': dict(reasons),
            'goal_transitions_by_remaining_steps': {str(k): v for k, v in sorted(goal_remaining.items())},
            'reachable_states_without_actions': no_action_states}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('plan')
    parser.add_argument('out')
    parser.add_argument('--horizon-offset', type=int, default=0)
    parser.add_argument('--deadline', type=float, default=900.0)
    a = parser.parse_args()
    plan = yaml.safe_load(open(a.plan, encoding='utf-8'))
    r3 = yaml.safe_load(open(ROOT / plan['r3_plan'], encoding='utf-8'))
    graph, actions = build(r3)
    cfg = v22.read_config(ROOT / r3['env_config']['path'])
    table, p_max = v22.load_table22(ROOT / r3['risk_table']['path'])
    rows = []
    with membership_index.fast_membership(), legal_cache.fast_legal_actions():
        for entry in r3['split']['tuning_entries']:
            horizon = horizon_of(r3, entry) + a.horizon_offset
            env = rr.make_reference_env('base', cfg, table, p_max, graph, actions,
                                        {'entry': entry, 'target': r3['target'], 'horizon': horizon, 'goal_mode': r3['goal_mode']})
            t0 = time.perf_counter()
            result = enumerate_terminals(env, t0 + a.deadline)
            row = {'entry': entry, 'horizon': horizon, 'seconds': round(time.perf_counter() - t0, 1),
                   'status': 'complete' if result is not None else 'inconclusive', **(result or {})}
            rows.append(row)
            print(json.dumps({k: row.get(k) for k in ('entry', 'horizon', 'status', 'terminal_transitions_by_reason',
                                                     'goal_transitions_by_remaining_steps')}), flush=True)
    Path(a.out).write_text(json.dumps(rows, indent=1), encoding='utf-8')


if __name__ == '__main__':
    main()
