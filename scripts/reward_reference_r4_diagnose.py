"""Diagnose the greedy Q policy of a plan r4 smoke run against DP_filtered (read-only; plan r4 part D).

    python scripts/reward_reference_r4_diagnose.py <pilot_plan_r4.yaml> <smoke dir> --entry 1026 --seed 1 <out.json>

Reads the saved artifacts (final Q-table, tried counts, checkpoint Q-tables, episode goal flags, full DP_filtered table) and
walks the decision states the greedy Q policy reaches on the UNFILTERED env, exactly as the evaluator does (q_chooser:
greedy over the actions of the row that are legal, smallest id on ties, smallest legal id when the row is missing or has
no legal action = fallback). For every such state: reach probability, remaining steps, what changed vs the start, failed
actions, the Q choice and the DP_filtered choice, their Q-values and DP_filtered action values, training visits of both
pairs, and the minimal number of successful actions still needed to reach the goal before / after each choice (graph only).
The same walk is done for the DP_filtered policy. Nothing is trained, nothing is changed.
"""
from __future__ import annotations

import argparse
import json
import pickle
import sys
from collections import deque
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'src'))

from r3_tuning import build, horizon_of  # noqa: E402
from rladpath.env import legal_cache, membership_index  # noqa: E402
from rladpath.env import reward_reference as rr  # noqa: E402
from rladpath.env import reward_reference_exact as rx  # noqa: E402
from rladpath.experiment_v2 import v22  # noqa: E402

sys.setrecursionlimit(10_000)


def load(path):
    return pickle.loads(Path(path).read_bytes())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('plan')
    parser.add_argument('smoke')
    parser.add_argument('out')
    parser.add_argument('--entry', default='1026')
    parser.add_argument('--seed', type=int, default=1)
    a = parser.parse_args()
    plan = yaml.safe_load(open(a.plan, encoding='utf-8'))
    r3 = yaml.safe_load(open(ROOT / plan['r3_plan'], encoding='utf-8'))
    graph, actions = build(r3)
    cfg = v22.read_config(ROOT / r3['env_config']['path'])
    table, p_max = v22.load_table22(ROOT / r3['risk_table']['path'])
    entry = next(e for e in r3['split']['tuning_entries'] if e.endswith('-' + a.entry))
    horizon = horizon_of(r3, entry) + plan['horizon_offset']
    art = Path(a.smoke) / 'artifacts'
    tag = f'{a.entry}_seed{a.seed}'
    q_table = load(art / f'q_table_{tag}.pkl')
    tried = load(art / f'tried_{tag}.pkl')
    snaps = load(art / f'q_checkpoints_{tag}.pkl')
    goals = load(art / f'episode_goals_{tag}.pkl')
    dp = load(art / f'dp_filtered_{a.entry}.pkl')
    name = lambda sid: graph.nodes[sid].get('name', sid) if sid in graph.nodes else sid  # noqa: E731

    with membership_index.fast_membership(), legal_cache.fast_legal_actions():
        env = rr.make_reference_env('base', cfg, table, p_max, graph, actions,
                                    {'entry': entry, 'target': r3['target'], 'horizon': horizon, 'goal_mode': r3['goal_mode']})
        base = env.base_env
        start = env.initial_state()
        dist_memo = {}

        def dist(ad):
            """Minimal number of successful actions to the goal from `ad`, within its remaining steps (None = unreachable)."""
            if ad in dist_memo:
                return dist_memo[ad]
            if base.is_goal(ad):
                d = 0
            elif ad.remaining_steps <= 0:
                d = None
            else:
                best = None
                for x in base.get_available_actions(ad):
                    sub = dist(rx.successor_ad(base, ad, x))
                    if sub is not None and (best is None or sub + 1 < best):
                        best = sub + 1
                        if best == 1:
                            break
                d = best
            dist_memo[ad] = d
            return d

        def describe(action_id):
            row = env.actions_dict[action_id]
            return {'id': action_id, 'type': row.get('type'), 'capability': row.get('capability'),
                    'source': name(row.get('source')), 'target': name(row.get('target')),
                    'p_success': env.get_action_params(action_id).success_probability,
                    'retryable': env.get_action_params(action_id).retryable}

        def changed(state):
            s, ad = start.ad_state, state.ad_state
            return {'controlled_added': sorted(name(x) for x in ad.controlled_principals - s.controlled_principals),
                    'memberships_added': sorted(f'{name(m)} -> {name(g)}' for m, g in ad.added_memberships - s.added_memberships),
                    'tickets_added': sorted(name(x) for x in ad.obtained_tickets - s.obtained_tickets),
                    'failed_actions': sorted(state.failed_actions)}

        def q_choice(q, state):
            legal = env.legal_actions(state)
            if not legal:
                return None, 'no_legal_action'
            row = q.get(env.decision_key(state), {})
            known = [x for x in legal if x in row]
            if not known:
                return sorted(legal)[0], 'fallback_missing_row' if not row else 'fallback_no_legal_in_row'
            best = max(row[x] for x in known)
            return sorted(x for x in known if row[x] == best)[0], 'greedy'

        def walk(choose_fn):
            """Layer by layer over the states the policy reaches with their reach probability (same rules as rx.evaluate)."""
            out, prob = [], {env.decision_key(start): 1.0}
            frontier, order = deque([start]), []
            seen = {env.decision_key(start)}
            while frontier:
                state = frontier.popleft()
                order.append(state)
                action, how = choose_fn(state)
                if action is None:
                    continue
                for p, success, _ in env.outcome_distribution(state, action):
                    if p == 0.0:
                        continue
                    nxt, _, done, _ = rx.outcome(env, state, action, success)
                    if done:
                        continue
                    k = env.decision_key(nxt)
                    prob[k] = prob.get(k, 0.0) + prob[env.decision_key(state)] * p
                    if k not in seen:
                        seen.add(k)
                        frontier.append(nxt)
            return order, prob

        order, prob = walk(lambda s: q_choice(q_table, s))
        rows = []
        for state in order:
            key = env.decision_key(state)
            action, how = q_choice(q_table, state)
            dp_row = dp.get(key)
            dp_best = dp_row['best'] if dp_row else None
            q_row = q_table.get(key, {})
            entry_row = {
                'reach_probability': prob[key], 'remaining_steps': state.ad_state.remaining_steps, 'state': changed(state),
                'steps_to_goal_if_all_succeed': dist(state.ad_state), 'q_choice_kind': how,
                'q_action': describe(action) if action else None,
                'q_action_steps_to_goal_after_success': dist(rx.successor_ad(base, state.ad_state, action)) if action else None,
                'dp_filtered_action': describe(dp_best) if dp_best else None,
                'dp_filtered_action_steps_to_goal_after_success':
                    dist(rx.successor_ad(base, state.ad_state, dp_best)) if dp_best else None,
                'same_action': action == dp_best,
                'q_value_of_q_action': q_row.get(action), 'q_value_of_dp_action': q_row.get(dp_best),
                'q_row_size': len(q_row),
                'dp_filtered_state_value': dp_row['value'] if dp_row else None,
                'dp_value_of_q_action': (dp_row['values'] or {}).get(action) if dp_row else None,
                'dp_value_of_dp_action': (dp_row['values'] or {}).get(dp_best) if dp_row else None,
                'visits_q_action': tried.get((key, action), 0), 'visits_dp_action': tried.get((key, dp_best), 0),
                'visits_state_total': sum(n for (k, _), n in tried.items() if k == key)}
            if entry_row['dp_value_of_q_action'] is not None and entry_row['dp_value_of_dp_action'] is not None:
                entry_row['dp_regret_of_q_action'] = entry_row['dp_value_of_dp_action'] - entry_row['dp_value_of_q_action']
            if entry_row['q_value_of_q_action'] is not None and entry_row['q_value_of_dp_action'] is not None:
                entry_row['q_value_gap_q_minus_dp_action'] = entry_row['q_value_of_q_action'] - entry_row['q_value_of_dp_action']
            rows.append(entry_row)
        dp_order, dp_prob = walk(lambda s: (dp[env.decision_key(s)]['best'], 'dp'))
        dp_rows = [{'reach_probability': dp_prob[env.decision_key(s)], 'remaining_steps': s.ad_state.remaining_steps,
                    'state': changed(s), 'action': describe(dp[env.decision_key(s)]['best']) if dp[env.decision_key(s)]['best'] else None,
                    'steps_to_goal_if_all_succeed': dist(s.ad_state)} for s in dp_order]
        first = {str(ep): q_choice(snap, start)[0] for ep, snap in sorted(snaps.items())}
        windows = {}
        for lo, hi in ((1, 100), (101, 1000), (1001, 3000), (3001, 10000)):
            part = goals[lo - 1:hi]
            windows[f'{lo}-{hi}'] = sum(part) / len(part) if part else None
        result = {'entry': entry, 'horizon': horizon, 'seed': a.seed,
                  'start_steps_to_goal_if_all_succeed': dist(start.ad_state),
                  'q_policy_decision_states': len(rows),
                  'q_policy_fallback_states': sum(1 for r in rows if r['q_choice_kind'].startswith('fallback')),
                  'q_policy': rows, 'dp_filtered_policy': dp_rows,
                  'q_first_action_by_checkpoint': {ep: describe(x) if x else None for ep, x in first.items()},
                  'training_goal_rate_by_window': windows}
    Path(a.out).write_text(json.dumps(result, indent=1, default=str), encoding='utf-8')
    for r in rows:
        print(json.dumps({k: r[k] for k in ('reach_probability', 'remaining_steps', 'q_choice_kind', 'same_action',
                                            'steps_to_goal_if_all_succeed', 'q_action_steps_to_goal_after_success',
                                            'dp_filtered_action_steps_to_goal_after_success', 'visits_q_action',
                                            'visits_dp_action')}, default=str))


if __name__ == '__main__':
    main()
