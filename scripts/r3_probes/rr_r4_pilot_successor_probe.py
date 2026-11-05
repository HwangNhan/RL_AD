"""Probe (full pilot r4, 2026-11-02): for runs whose costliest state has >= 3 steps left (the DP_filtered action there WAS tried
but is under-valued by Q), look at the state the DP_filtered action leads to when it succeeds: how many actions the filter
offers there, how often that successor was visited in training, whether its DP_filtered-optimal actions were ever tried, and
the best Q-value in its row vs its DP_filtered value. Read-only; writes only <out.json>.

    python scripts/r3_probes/rr_r4_pilot_successor_probe.py <pilot_plan.yaml> <pilot dir> <top_state_probe.json> <out.json>
"""
import json
import pickle
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'src'))

from r3_tuning import build, horizon_of  # noqa: E402
from rladpath.env import legal_cache, membership_index  # noqa: E402
from rladpath.env import reward_reference as rr  # noqa: E402
from rladpath.env import reward_reference_exact as rx  # noqa: E402
from rladpath.env import reward_reference_fast_eval as fe  # noqa: E402
from rladpath.experiment_v2 import v22  # noqa: E402

sys.setrecursionlimit(10_000)


def main():
    plan_path, pilot, top_path, out = sys.argv[1:5]
    plan = yaml.safe_load(open(plan_path, encoding='utf-8'))
    r3 = yaml.safe_load(open(ROOT / plan['r3_plan'], encoding='utf-8'))
    wanted = {(x['entry'], x['seed']) for x in json.load(open(top_path, encoding='utf-8'))['runs'] if x['remaining'] >= 3}
    graph, actions = build(r3)
    cfg = v22.read_config(ROOT / r3['env_config']['path'])
    table, p_max = v22.load_table22(ROOT / r3['risk_table']['path'])
    rows = [json.loads(line) for line in open(Path(pilot) / 'results.jsonl', encoding='utf-8')]
    result = []
    for entry in r3['split']['tuning_entries']:
        if not any(e == entry[-4:] for e, _ in wanted):
            continue
        horizon = horizon_of(r3, entry) + plan['horizon_offset']
        dp = pickle.loads((Path(pilot) / 'artifacts' / f'dp_filtered_{entry[-4:]}.pkl').read_bytes())
        with membership_index.fast_membership(), legal_cache.fast_legal_actions():
            env = rr.make_reference_env('base', cfg, table, p_max, graph, actions,
                                        {'entry': entry, 'target': r3['target'], 'horizon': horizon, 'goal_mode': r3['goal_mode']})
            filt = fe.FastGoalFilter(env)
            for r in rows:
                if r['entry'] != entry or (entry[-4:], r.get('seed')) not in wanted:
                    continue
                q_table = pickle.loads(Path(r['artifacts']['q_table']['path']).read_bytes())
                tried = pickle.loads(Path(r['artifacts']['tried']['path']).read_bytes())

                def q_choice(state):
                    legal = env.legal_actions(state)
                    row = q_table.get(env.decision_key(state), {})
                    known = [x for x in legal if x in row]
                    if not known:
                        return sorted(legal)[0] if legal else None
                    best = max(row[x] for x in known)
                    return sorted(x for x in known if row[x] == best)[0]

                start = env.initial_state()
                prob, frontier, seen, top = {env.decision_key(start): 1.0}, [start], {env.decision_key(start)}, (0.0, None)
                while frontier:
                    state = frontier.pop(0)
                    key = env.decision_key(state)
                    action = q_choice(state)
                    if action is None:
                        continue
                    d = dp.get(key)
                    if d and action in (d['values'] or {}) and d['best'] in (d['values'] or {}):
                        loss = prob[key] * (d['values'][d['best']] - d['values'][action])
                        if loss > top[0] + 1e-12:
                            top = (loss, state)
                    for p, success, _ in env.outcome_distribution(state, action):
                        if p == 0.0:
                            continue
                        nxt, _, done, _ = rx.outcome(env, state, action, success)
                        if done:
                            continue
                        k = env.decision_key(nxt)
                        prob[k] = prob.get(k, 0.0) + prob[key] * p
                        if k not in seen:
                            seen.add(k)
                            frontier.append(nxt)
                state = top[1]
                best_here = dp[env.decision_key(state)]['best']
                nxt, _, done, _ = rx.outcome(env, state, best_here, True)
                k = env.decision_key(nxt)
                d = dp.get(k) or {}
                offered = filt.legal_actions(nxt) if not done else []
                values = d.get('values') or {}
                optimal = [a for a in offered if a in values and values[a] >= d['value'] - 1e-9] if d else []
                row = q_table.get(k, {})
                result.append({'entry': entry[-4:], 'seed': r['seed'], 'top_remaining': state.ad_state.remaining_steps,
                               'successor_remaining': nxt.ad_state.remaining_steps, 'successor_done': done,
                               'successor_offered': len(offered), 'successor_visits': sum(tried.get((k, a), 0) for a in offered),
                               'successor_offered_never_tried': sum(1 for a in offered if tried.get((k, a), 0) == 0),
                               'successor_dp_optimal': len(optimal),
                               'successor_dp_optimal_tries': sorted(tried.get((k, a), 0) for a in optimal),
                               'successor_dp_value': d.get('value'), 'successor_q_row_max': max(row.values()) if row else None,
                               'successor_q_row_size': len(row)})
                print(json.dumps(result[-1]), flush=True)
    Path(out).write_text(json.dumps(result, indent=1), encoding='utf-8')


if __name__ == '__main__':
    main()
