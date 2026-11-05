"""Probe (full pilot r4, 2026-11-02): at the state where the greedy Q policy loses most (largest reach x regret against
DP_filtered), how many actions does the Q filter offer, how many were never tried in training, and how many tries did the
offered actions get? Read-only: loads the saved artifacts, trains nothing, writes only <out.json>.

    python scripts/r3_probes/rr_r4_pilot_top_state_probe.py <pilot_plan.yaml> <pilot dir> <out.json>

Exploration in the locked q_trainer (count_based): with probability epsilon the LEAST-visited offered action is taken, else
greedy (Q initialised 0, ties -> least visited). So an action is tried at a state only through those epsilon draws (or as a
greedy tie). Expected epsilon draws per episode index t: epsilon_t = max(min, start * decay^(t-1)).
"""
import json
import pickle
import statistics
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
    plan_path, pilot, out = sys.argv[1:4]
    plan = yaml.safe_load(open(plan_path, encoding='utf-8'))
    r3 = yaml.safe_load(open(ROOT / plan['r3_plan'], encoding='utf-8'))
    q = plan['q_learning']
    eps = [max(q['epsilon_min'], q['epsilon_start'] * q['epsilon_decay'] ** t) for t in range(q['episodes'])]
    graph, actions = build(r3)
    cfg = v22.read_config(ROOT / r3['env_config']['path'])
    table, p_max = v22.load_table22(ROOT / r3['risk_table']['path'])
    rows = [json.loads(line) for line in open(Path(pilot) / 'results.jsonl', encoding='utf-8')]
    result = {'epsilon_draws_expected_per_state_visited_every_episode': sum(eps),
              'epsilon_draws_expected_after_floor_per_10000_visits': q['epsilon_min'] * 10000, 'runs': []}
    for entry in r3['split']['tuning_entries']:
        horizon = horizon_of(r3, entry) + plan['horizon_offset']
        dp = pickle.loads((Path(pilot) / 'artifacts' / f'dp_filtered_{entry[-4:]}.pkl').read_bytes())
        with membership_index.fast_membership(), legal_cache.fast_legal_actions():
            env = rr.make_reference_env('base', cfg, table, p_max, graph, actions,
                                        {'entry': entry, 'target': r3['target'], 'horizon': horizon, 'goal_mode': r3['goal_mode']})
            filt = fe.FastGoalFilter(env)
            start = env.initial_state()
            offered_start = filt.legal_actions(start)
            for r in rows:
                if r['entry'] != entry or r.get('seed') is None:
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
                loss, state = top
                if state is None:
                    continue
                key = env.decision_key(state)
                offered = filt.legal_actions(state)
                counts = [tried.get((key, a), 0) for a in offered]
                d = dp[key]
                values = d['values'] or {}
                best_value = values[d['best']]
                optimal = [a for a in offered if a in values and values[a] >= best_value - 1e-9]
                result['runs'].append({
                    'entry': entry[-4:], 'seed': r['seed'], 'reach_x_regret': loss, 'remaining': state.ad_state.remaining_steps,
                    'offered_actions': len(offered), 'legal_actions': len(env.legal_actions(state)),
                    'offered_never_tried': sum(1 for c in counts if c == 0),
                    'tries_total': sum(counts), 'tries_median_offered': statistics.median(counts) if counts else None,
                    'tries_max_offered': max(counts) if counts else None,
                    'dp_optimal_actions_offered': len(optimal),
                    'dp_optimal_actions_never_tried': sum(1 for a in optimal if tried.get((key, a), 0) == 0),
                    'dp_optimal_actions_tries': sorted(tried.get((key, a), 0) for a in optimal),
                    'q_row_size': len(q_table.get(key, {})),
                    'offered_at_start': len(offered_start)})
    Path(out).write_text(json.dumps(result, indent=1), encoding='utf-8')
    print(json.dumps({k: v for k, v in result.items() if k != 'runs'}))
    for x in result['runs']:
        print(json.dumps(x))


if __name__ == '__main__':
    main()
