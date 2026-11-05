"""Validate reward_reference_fast_eval against the pilot's old code on REAL tasks at H = d*, before any use at H = d* + 1.

    python scripts/reward_reference_fast_eval_validate.py <pilot_plan_r3.yaml> <out.jsonl> --entries 1026,1200,1119,1039,1146
        [--h4-entries 1119,1026 --h4-states 40]

Per entry at H = d* (same env and speed-ups as pilot 1):
* random_unfiltered / random_in_filter: old `r3_filter_baseline.uniform_value` (with env.legal_actions / GoalFilteredEnv) vs
  `fast_eval.uniform_value` (with env.legal_actions / FastGoalFilter): return, P(goal), expected actions (old: from the identity,
  new: counted) and the offered action tuple of every evaluated decision state (same set => same choice probability 1/n);
* maxprob_replan: old `reward_reference_pilot.replanner` + `exact` vs `fast_eval.replanner` + `reward_reference_exact
  .evaluate`: the three values, the action chosen in every decision state the evaluation visits, the fallback states;
* DP_filtered: the locked solver on GoalFilteredEnv(env) vs `fast_eval.solve_offered(env, FastGoalFilter)`: tables ==.
* the values recorded by pilot 1 for these policies (same task, same horizon).
With --h4-entries, at H = d* + 1: FastGoalFilter vs GoalFilteredEnv lists and both replanners' choices on the first N decision
states of a layer-by-layer walk (old code is slow there; N bounds it).
Tolerance 1e-9 on unrounded values (plan r3); anything else stops the r3 smoke.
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

from r3_filter_baseline import uniform_value as old_uniform  # noqa: E402
from r3_tuning import build, horizon_of, read_lines  # noqa: E402
from reward_reference_pilot import exact as old_exact, replanner as old_replanner, sha256  # noqa: E402
from rladpath.env import legal_cache, membership_index  # noqa: E402
from rladpath.env import reward_reference as rr  # noqa: E402
from rladpath.env import reward_reference_exact as rx  # noqa: E402
from rladpath.env import reward_reference_fast_eval as fe  # noqa: E402
from rladpath.env.goal_filter import GoalFilteredEnv  # noqa: E402
from rladpath.experiment_v2 import adaptive_gate as ag  # noqa: E402
from rladpath.experiment_v2 import v22  # noqa: E402

sys.setrecursionlimit(10_000)
TOL = 1e-9


def recording(offered, env, seen):
    def wrapped(state):
        out = offered(state)
        seen[env.decision_key(state)] = tuple(out)
        return out
    return wrapped


def chosen(choose, env, seen):
    def wrapped(state):
        action = choose(state)
        seen[env.decision_key(state)] = action
        return action
    return wrapped


def weights(env):
    return {'maxprob_replan': lambda a: -math.log(max(1e-12, env.get_action_params(a).success_probability))}


def compare_entry(env, pilot1):
    rows, ok = {}, True
    by_policy = {p['policy']: p for p in pilot1['policies']}
    for name, old_offered, new_offered in (('random_unfiltered', env.legal_actions, env.legal_actions),
                                           ('random_in_filter', GoalFilteredEnv(env).legal_actions,
                                            fe.FastGoalFilter(env).legal_actions)):
        old_seen, new_seen = {}, {}
        t0 = time.perf_counter()
        (ov, og), on = old_uniform(env, recording(old_offered, env, old_seen))
        t1 = time.perf_counter()
        (nv, ng), nn, na = fe.uniform_value(env, new_offered, record=new_seen)
        t2 = time.perf_counter()
        old = (ov, og, 100.0 * og - ov)
        new = (nv, ng, na)
        diff = max(abs(a - b) for a, b in zip(old, new))
        row = {'old': old, 'new': new, 'max_abs_diff': diff, 'states_old': on, 'states_new': nn,
               'offered_sets_identical': old_seen == new_seen, 'states_compared': len(old_seen),
               'diff_vs_pilot1_return': abs(nv - by_policy[name]['return']), 'old_seconds': round(t1 - t0, 2),
               'new_seconds': round(t2 - t1, 2)}
        row['pass'] = diff <= TOL and row['offered_sets_identical'] and on == nn and row['diff_vs_pilot1_return'] <= TOL
        rows[name], ok = row, ok and row['pass']
    for name, weight in weights(env).items():
        old_seen, new_seen = {}, {}
        old_fb, new_fb = {'fallback_states': set()}, {'fallback_states': set()}
        t0 = time.perf_counter()
        old = old_exact(env, chosen(old_replanner(env, weight, old_fb), env, old_seen))
        t1 = time.perf_counter()
        new = rx.evaluate(env, chosen(fe.replanner(env, weight, new_fb), env, new_seen))
        t2 = time.perf_counter()
        diff = max(abs(a - b) for a, b in zip(old, new))
        row = {'old': old, 'new': new, 'max_abs_diff': diff, 'choices_identical': old_seen == new_seen,
               'states_compared': len(old_seen), 'fallback_identical': old_fb == new_fb,
               'fallback_states': len(new_fb['fallback_states']),
               'diff_vs_pilot1_return': abs(new[0] - by_policy[name]['return']),
               'old_seconds': round(t1 - t0, 2), 'new_seconds': round(t2 - t1, 2)}
        row['pass'] = diff <= TOL and row['choices_identical'] and row['fallback_identical'] and row['diff_vs_pilot1_return'] <= TOL
        rows[name], ok = row, ok and row['pass']
    t0 = time.perf_counter()
    old = ag.solve_with_action_values(GoalFilteredEnv(env))
    t1 = time.perf_counter()
    new = fe.solve_offered(env, fe.FastGoalFilter(env).legal_actions)
    t2 = time.perf_counter()
    key = env.decision_key(env.initial_state())
    full = rx.solve(env)[key]['value']
    rows['dp_filtered'] = {'tables_identical': new == old, 'value': new[key]['value'], 'dp_full': full,
                           'not_above_dp_full': new[key]['value'] <= full + TOL, 'filter_loss': full - new[key]['value'],
                           'states': len(new), 'old_seconds': round(t1 - t0, 2), 'new_seconds': round(t2 - t1, 2)}
    rows['dp_filtered']['pass'] = rows['dp_filtered']['tables_identical'] and rows['dp_filtered']['not_above_dp_full']
    ok = ok and rows['dp_filtered']['pass']
    return rows, ok


def walk(env, limit):
    layer, seen, out = [env.initial_state()], set(), []
    while layer and len(out) < limit:
        nxt = []
        for state in layer:
            if len(out) >= limit:
                break
            out.append(state)
            for action_id in env.legal_actions(state):
                for _, success, _ in env.outcome_distribution(state, action_id):
                    child, _, done, _ = rx.outcome(env, state, action_id, success)
                    key = env.decision_key(child)
                    if not done and key not in seen:
                        seen.add(key)
                        nxt.append(child)
        layer = nxt
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('plan')
    parser.add_argument('out')
    parser.add_argument('--entries', required=True)
    parser.add_argument('--h4-entries', default='')
    parser.add_argument('--h4-states', type=int, default=40)
    a = parser.parse_args()
    plan = yaml.safe_load(open(a.plan, encoding='utf-8'))
    for path, digest in plan['locked'].items():
        if sha256(ROOT / path) != digest:
            raise SystemExit(f'changed since the r3 plan was written: {path}')
    r3 = yaml.safe_load(open(ROOT / plan['r3_plan'], encoding='utf-8'))
    pilot1 = {r['entry']: r for r in read_lines(ROOT / plan['pilot_1'] / 'pilot/results.jsonl') if r['seed'] is None}
    graph, actions = build(r3)
    cfg = v22.read_config(ROOT / r3['env_config']['path'])
    table, p_max = v22.load_table22(ROOT / r3['risk_table']['path'])
    pick = lambda suffix: next(e for e in r3['split']['tuning_entries'] if e.endswith('-' + suffix))  # noqa: E731
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)

    def write(row):
        with open(out, 'a', encoding='utf-8') as handle:
            handle.write(json.dumps(row) + '\n')

    with membership_index.fast_membership(), legal_cache.fast_legal_actions():
        for suffix in [s for s in a.entries.split(',') if s]:
            entry = pick(suffix)
            task = {'entry': entry, 'target': r3['target'], 'horizon': horizon_of(r3, entry), 'goal_mode': r3['goal_mode']}
            env = rr.make_reference_env('base', cfg, table, p_max, graph, actions, task)
            rows, ok = compare_entry(env, pilot1[entry])
            write({'entry': entry, 'horizon': task['horizon'], 'kind': 'h_dstar', 'pass': ok, 'policies': rows})
            print(json.dumps({'entry': suffix, 'pass': ok, **{k: v['pass'] for k, v in rows.items()}}), flush=True)
        for suffix in [s for s in a.h4_entries.split(',') if s]:
            entry = pick(suffix)
            task = {'entry': entry, 'target': r3['target'], 'horizon': horizon_of(r3, entry) + 1, 'goal_mode': r3['goal_mode']}
            env = rr.make_reference_env('base', cfg, table, p_max, graph, actions, task)
            t0 = time.perf_counter()
            sample = walk(env, a.h4_states)
            old_f, new_f = GoalFilteredEnv(env), fe.FastGoalFilter(env)
            filter_mismatch = sum(old_f.legal_actions(s) != new_f.legal_actions(s) for s in sample)
            choice_mismatch = 0
            for name, weight in weights(env).items():
                old, new = old_replanner(env, weight), fe.replanner(env, weight)
                choice_mismatch += sum(old(s) != new(s) for s in sample)
            row = {'entry': entry, 'horizon': task['horizon'], 'kind': 'h4_sample', 'states': len(sample),
                   'remaining_steps_in_sample': sorted({s.ad_state.remaining_steps for s in sample}),
                   'filter_mismatches': filter_mismatch, 'replanner_choice_mismatches': choice_mismatch,
                   'seconds': round(time.perf_counter() - t0, 1)}
            row['pass'] = filter_mismatch == 0 and choice_mismatch == 0
            write(row)
            print(json.dumps(row), flush=True)


if __name__ == '__main__':
    main()
