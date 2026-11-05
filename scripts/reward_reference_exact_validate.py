"""Validate reward_reference_exact on REAL tasks where the locked solver finishes (H = d*), before any H = d* + 1 run.

    python scripts/reward_reference_exact_validate.py <smoke_plan.yaml> <out.jsonl> [--successor-entry 1119 --successor-states N]

Per R3 tuning entry at H = d* (the pilot-1 setting), inside the same speed-ups as the pilot runners:
* locked `adaptive_gate.solve_with_action_values` vs `reward_reference_exact.solve`: whole tables compared with ==
  (every state, every action value, best action);
* the new DP value vs the dp_value recorded by pilot 1 (unrounded, |diff| <= 1e-9);
* the pilot evaluator `reward_reference_pilot.exact` vs `reward_reference_exact.evaluate` for the DP policy and for the fixed
  policy "smallest legal id" (|diff| <= 1e-9).
Optionally (--successor-entry) at H = d* + 1: `successor_ad` vs `AttackPathEnv.transition(...)[0]` for every legal action of
the first N remaining-1 / remaining-2 decision states reached (the only place the new code builds states differently).
Read-only for every pilot folder.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'src'))

from r3_tuning import build, horizon_of, read_lines  # noqa: E402
from reward_reference_pilot import exact, sha256  # noqa: E402
from rladpath.env import legal_cache, membership_index  # noqa: E402
from rladpath.env import reward_reference as rr  # noqa: E402
from rladpath.env import reward_reference_exact as rx  # noqa: E402
from rladpath.experiment_v2 import adaptive_gate as ag  # noqa: E402
from rladpath.experiment_v2 import pilot_v22 as pilot  # noqa: E402
from rladpath.experiment_v2 import v22  # noqa: E402

sys.setrecursionlimit(10_000)
TOL = 1e-9


def successor_check(env, limit):
    """Walk decision states layer by layer (successful and failed outcomes), check every legal action of the first `limit`."""
    elapsed = lambda s: env.max_steps - s.ad_state.remaining_steps  # noqa: E731
    layer, seen, checked, states, mismatches = [env.initial_state()], set(), 0, 0, 0
    while layer and states < limit:
        nxt = []
        for state in layer:
            if states >= limit:
                break
            legal = env.legal_actions(state)
            states += 1
            for action_id in legal:
                expected = env.base_env.transition(state.ad_state, action_id, elapsed(state))[0]
                mismatches += rx.successor_ad(env.base_env, state.ad_state, action_id) != expected
                checked += 1
                for _, success, detected in env.outcome_distribution(state, action_id):
                    child, reward, done, info = env.outcome(state, action_id, success, detected)
                    mismatches += rx.outcome(env, state, action_id, success) != (child, reward, done, info['is_goal'])
                    key = env.decision_key(child)
                    if not done and key not in seen:
                        seen.add(key)
                        nxt.append(child)
        layer = nxt
    return {'decision_states': states, 'actions_checked': checked, 'mismatches': mismatches}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('plan')
    parser.add_argument('out')
    parser.add_argument('--successor-entry')
    parser.add_argument('--successor-states', type=int, default=40)
    a = parser.parse_args()
    plan = yaml.safe_load(open(a.plan, encoding='utf-8'))
    for path, digest in plan['locked'].items():
        if sha256(ROOT / path) != digest:
            raise SystemExit(f'changed since the smoke plan was written: {path}')
    r3 = yaml.safe_load(open(ROOT / plan['r3_plan'], encoding='utf-8'))
    pilot1 = {r['entry']: r for r in read_lines(ROOT / plan['pilot_1'] / 'pilot/results.jsonl') if r['seed'] is None}
    graph, actions = build(r3)
    cfg = v22.read_config(ROOT / r3['env_config']['path'])
    table, p_max = v22.load_table22(ROOT / r3['risk_table']['path'])
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    done = {r['entry'] for r in read_lines(out)}
    with membership_index.fast_membership(), legal_cache.fast_legal_actions():
        for entry in r3['split']['tuning_entries']:
            if entry in done:
                continue
            task = {'entry': entry, 'target': r3['target'], 'horizon': horizon_of(r3, entry), 'goal_mode': r3['goal_mode']}
            env_old = rr.make_reference_env('base', cfg, table, p_max, graph, actions, task)
            t0 = time.perf_counter()
            old = ag.solve_with_action_values(env_old)
            old_s = time.perf_counter() - t0
            env_new = rr.make_reference_env('base', cfg, table, p_max, graph, actions, task)
            t0 = time.perf_counter()
            new = rx.solve(env_new)
            new_s = time.perf_counter() - t0
            key = env_new.decision_key(env_new.initial_state())
            evaluations = {}
            for name, make in (('dp', lambda e, t: pilot.dp_chooser(e, t)),
                               ('smallest_id', lambda e, t: (lambda s: (sorted(e.legal_actions(s)) or [None])[0]))):
                o = exact(env_old, make(env_old, old))
                n = rx.evaluate(env_new, make(env_new, new))
                evaluations[name] = {'pilot_exact': o, 'new_evaluate': n, 'max_abs_diff': max(abs(x - y) for x, y in zip(o, n))}
            row = {'entry': entry, 'horizon': task['horizon'], 'states': len(old), 'tables_identical': new == old,
                   'value_new': new[key]['value'], 'value_old': old[key]['value'], 'pilot1_dp_value': pilot1[entry]['dp_value'],
                   'diff_vs_pilot1': abs(new[key]['value'] - pilot1[entry]['dp_value']),
                   'old_seconds': round(old_s, 2), 'new_seconds': round(new_s, 2), 'evaluations': evaluations}
            row['pass'] = (row['tables_identical'] and row['diff_vs_pilot1'] <= TOL
                           and all(e['max_abs_diff'] <= TOL for e in evaluations.values()))
            with open(out, 'a', encoding='utf-8') as handle:
                handle.write(json.dumps(row) + '\n')
            print(json.dumps({k: row[k] for k in ('entry', 'states', 'tables_identical', 'diff_vs_pilot1', 'old_seconds',
                                                  'new_seconds', 'pass')}), flush=True)
        if a.successor_entry:
            entry = next(e for e in r3['split']['tuning_entries'] if e.endswith('-' + a.successor_entry))
            task = {'entry': entry, 'target': r3['target'], 'horizon': horizon_of(r3, entry) + 1, 'goal_mode': r3['goal_mode']}
            env = rr.make_reference_env('base', cfg, table, p_max, graph, actions, task)
            t0 = time.perf_counter()
            row = {'entry': entry, 'horizon': task['horizon'], 'kind': 'successor_check', **successor_check(env, a.successor_states)}
            row['seconds'] = round(time.perf_counter() - t0, 1)
            row['pass'] = row['mismatches'] == 0 and row['actions_checked'] > 0
            with open(out, 'a', encoding='utf-8') as handle:
                handle.write(json.dumps(row) + '\n')
            print(json.dumps(row), flush=True)


if __name__ == '__main__':
    main()
