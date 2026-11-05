"""Aggregate + diagnose the full pilot H = d* + 1 run with the plan-r4 runner (read-only; nothing is trained or changed).

    python scripts/reward_reference_r4_pilot_aggregate.py <pilot_plan.yaml> <pilot dir> <report dir>

Writes to <report dir>:
* H1_R4_PILOT_SUMMARY.csv  one row per (entry, seed) plus one per-entry row (seed = 'all') with mean/median/min/max/std over seeds;
* H1_R4_GROUP_SUMMARY.csv  one row per fixed group (plan `groups`): per seed the group value is the MEAN over its member
                           entries (one observation per group and seed, members are not counted as independent evidence);
* aggregate.json           every number above + the per-run policy walk (regret decomposition, visits, steps-to-goal).

Criteria (fixed in this script BEFORE the pilot results were read; tolerance = plan tolerance, 1e-9):
* filter loss = DP_full - DP_filtered; learning gap = DP_filtered - Q (Q evaluated greedy on the unfiltered env);
* group "Q = DP_filtered":        every run of every member has learning gap <= tol;
* group "Q > random_in_filter":   mean over the group's runs of (Q - random_in_filter) > tol;
* group "Q <= maxprob":           every run has Q <= maxprob + tol;
* group "seed dependent":         max - min over seeds of the group-mean return > 1.0 (one return point = 0.01 P(goal)),
                                  OR the seeds disagree on whether the group reaches DP_filtered;
* "uses the whole horizon":       Q expected actions >= H - 1e-9 while DP_filtered expected actions < H - 1e-9;
* policy walk (as scripts/reward_reference_r4_diagnose.py, exact, reach probability > 0): regret of the Q action at a state
  = DP_filtered value of the DP_filtered best action - DP_filtered value of the Q action (with DP continuation);
  sum(reach x regret) = learning gap when the Q action is in the filter at every reached state (checked, reported).
  At the state with the largest reach x regret: Q-values and visits of both actions, and whether the Q action (if it succeeds)
  leaves the minimal number of successful steps to the goal unchanged ("non-progress step", a wasted retry step).
* epsilon floor: epsilon_start * decay^n <= epsilon_min from n = ln(min/start)/ln(decay) (2 994 for the plan values).
"""
from __future__ import annotations

import csv
import json
import math
import pickle
import statistics
import sys
import time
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
SEED_RANGE_THRESHOLD = 1.0
BASELINES = ('dp_full', 'dp_filtered', 'maxprob_replan', 'random_in_filter', 'random_unfiltered')


def read_lines(path):
    path = Path(path)
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()] if path.exists() else []


def stats(values):
    values = [v for v in values if v is not None]
    if not values:
        return {'n': 0, 'mean': None, 'median': None, 'min': None, 'max': None, 'std': None}
    return {'n': len(values), 'mean': statistics.fmean(values), 'median': statistics.median(values), 'min': min(values),
            'max': max(values), 'std': statistics.stdev(values) if len(values) > 1 else 0.0}


def walk_run(env, q_table, tried, dp, dist):
    """Exact walk of the greedy Q policy (evaluator rules); per-state regret against DP_filtered."""
    start = env.initial_state()

    def q_choice(state):
        legal = env.legal_actions(state)
        if not legal:
            return None, 'no_legal_action'
        row = q_table.get(env.decision_key(state), {})
        known = [x for x in legal if x in row]
        if not known:
            return sorted(legal)[0], 'fallback_missing_row' if not row else 'fallback_no_legal_in_row'
        best = max(row[x] for x in known)
        return sorted(x for x in known if row[x] == best)[0], 'greedy'

    visits = {}
    for (k, _), n in tried.items():
        visits[k] = visits.get(k, 0) + n
    prob, order, frontier, seen = {env.decision_key(start): 1.0}, [], [start], {env.decision_key(start)}
    while frontier:
        state = frontier.pop(0)
        order.append(state)
        action, _ = q_choice(state)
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
    rows, unknown = [], 0
    for state in order:
        key = env.decision_key(state)
        action, how = q_choice(state)
        d = dp.get(key)
        values = (d or {}).get('values') or {}
        best = d['best'] if d else None
        regret = None
        if action is not None and best is not None and action in values and best in values:
            regret = values[best] - values[action]
        elif action is not None and best is not None:
            unknown += 1
        rows.append({'state': state, 'key': key, 'reach': prob[key], 'remaining': state.ad_state.remaining_steps, 'kind': how,
                     'q_action': action, 'dp_action': best, 'regret': regret,
                     'q_value_q_action': q_table.get(key, {}).get(action), 'q_value_dp_action': q_table.get(key, {}).get(best),
                     'dp_value_q_action': values.get(action), 'dp_value_dp_action': values.get(best),
                     'visits_q_action': tried.get((key, action), 0), 'visits_dp_action': tried.get((key, best), 0),
                     'visits_state': visits.get(key, 0)})
    contrib = sum(r['reach'] * r['regret'] for r in rows if r['regret'] is not None)
    top = max((r for r in rows if r['regret'] is not None), key=lambda r: r['reach'] * r['regret'], default=None)
    top_out = None
    if top is not None and top['reach'] * top['regret'] > 1e-9:
        base, ad = env.base_env, top['state'].ad_state
        top_out = {k: top[k] for k in ('reach', 'remaining', 'kind', 'regret', 'q_value_q_action', 'q_value_dp_action',
                                        'dp_value_q_action', 'dp_value_dp_action', 'visits_q_action', 'visits_dp_action',
                                        'visits_state')}
        top_out['reach_x_regret'] = top['reach'] * top['regret']
        top_out['q_action'] = describe(env, top['q_action'])
        top_out['dp_action'] = describe(env, top['dp_action'])
        top_out['steps_to_goal_before'] = dist(ad)
        top_out['steps_to_goal_after_q_success'] = dist(rx.successor_ad(base, ad, top['q_action']))
        top_out['steps_to_goal_after_dp_success'] = dist(rx.successor_ad(base, ad, top['dp_action']))
        top_out['q_action_is_non_progress_step'] = (top_out['steps_to_goal_before'] is not None and
                                                   top_out['steps_to_goal_after_q_success'] == top_out['steps_to_goal_before'])
        top_out['dp_action_visit_share'] = top['visits_dp_action'] / max(1, top['visits_state'])
    return {'decision_states': len(rows), 'fallback_states': sum(1 for r in rows if r['kind'].startswith('fallback')),
            'fallback_reach': sum(r['reach'] for r in rows if r['kind'].startswith('fallback')),
            'states_with_regret': sum(1 for r in rows if r['regret'] is not None and r['regret'] > 1e-9),
            'states_regret_unknown_q_action_outside_filter_or_dp': unknown, 'sum_reach_x_regret': contrib, 'top_state': top_out}


def describe(env, action_id):
    if action_id is None:
        return None
    row = env.actions_dict[action_id]
    graph = env.base_env.graph if hasattr(env.base_env, 'graph') else None
    name = (lambda sid: graph.nodes[sid].get('name', sid) if graph is not None and sid in graph.nodes else sid)
    params = env.get_action_params(action_id)
    return {'id': action_id, 'capability': row.get('capability') or row.get('type'), 'source': name(row.get('source')),
            'target': name(row.get('target')), 'p_success': params.success_probability, 'retryable': params.retryable}


def main():
    plan_path, pilot_dir, report_dir = (Path(p) for p in sys.argv[1:4])
    plan = yaml.safe_load(open(plan_path, encoding='utf-8'))
    tol = plan['tolerance']
    r3 = yaml.safe_load(open(ROOT / plan['r3_plan'], encoding='utf-8'))
    q = plan['q_learning']
    eps_floor = math.log(q['epsilon_min'] / q['epsilon_start']) / math.log(q['epsilon_decay'])
    group_of = {str(e): str(g) for g, members in plan['groups']['members'].items() for e in members}
    rows = read_lines(pilot_dir / 'results.jsonl')
    parent = read_lines(pilot_dir / 'parent.jsonl')
    graph, actions = build(r3)
    cfg = v22.read_config(ROOT / r3['env_config']['path'])
    table, p_max = v22.load_table22(ROOT / r3['risk_table']['path'])
    runs, per_entry, t_start = [], {}, time.perf_counter()
    for entry in r3['split']['tuning_entries']:
        short = entry[-4:]
        base = {r['stage']: r for r in rows if r['entry'] == entry and r.get('seed') is None}
        val = {s: base.get(s, {}).get('return') if base.get(s, {}).get('status') == 'complete' else None for s in BASELINES}
        status = {s: base.get(s, {}).get('status', 'missing') for s in BASELINES}
        rss = {}
        for p in parent:  # parent args = [stage, entry, out dir, (seed)]
            if p['args'][1] == entry:
                rss[p['args'][0] if p['args'][0] != 'q' else f"q_seed{p['args'][3]}"] = p
        horizon = horizon_of(r3, entry) + plan['horizon_offset']
        dp_rows = None
        dp_path = pilot_dir / 'artifacts' / f'dp_filtered_{short}.pkl'
        with membership_index.fast_membership(), legal_cache.fast_legal_actions():
            env = rr.make_reference_env('base', cfg, table, p_max, graph, actions,
                                        {'entry': entry, 'target': r3['target'], 'horizon': horizon, 'goal_mode': r3['goal_mode']})
            memo = {}

            def dist(ad):
                if ad in memo:
                    return memo[ad]
                b = env.base_env
                if b.is_goal(ad):
                    d = 0
                elif ad.remaining_steps <= 0:
                    d = None
                else:
                    d = None
                    for x in b.get_available_actions(ad):
                        sub = dist(rx.successor_ad(b, ad, x))
                        if sub is not None and (d is None or sub + 1 < d):
                            d = sub + 1
                            if d == 1:
                                break
                memo[ad] = d
                return d

            if dp_path.exists():
                dp_rows = pickle.loads(dp_path.read_bytes())
            for seed in q['seeds']:
                r = next((x for x in rows if x['entry'] == entry and x.get('seed') == seed), None)
                out = {'entry': short, 'group': group_of.get(short), 'd_star': horizon - plan['horizon_offset'], 'horizon': horizon,
                       'seed': seed, 'status': r['status'] if r else 'missing', **{f'{s}_status': status[s] for s in BASELINES},
                       **{s: val[s] for s in BASELINES},
                       'dp_filtered_expected_actions': base.get('dp_filtered', {}).get('expected_actions'),
                       'filter_loss': None if None in (val['dp_full'], val['dp_filtered']) else val['dp_full'] - val['dp_filtered']}
                if r and r['status'] == 'complete':
                    last = r['curve'][-1] if r.get('curve') else {}
                    qv = r['return']
                    out.update({
                        'q_return': qv, 'q_goal_probability': r['goal_probability'], 'q_expected_actions': last.get('expected_actions'),
                        'learning_gap': None if val['dp_filtered'] is None else val['dp_filtered'] - qv,
                        'q_minus_maxprob': None if val['maxprob_replan'] is None else qv - val['maxprob_replan'],
                        'q_minus_random_in_filter': None if val['random_in_filter'] is None else qv - val['random_in_filter'],
                        'q_fallback_states': last.get('fallback_states'), 'q_fallback_denominator': last.get('decision_states_evaluated'),
                        'training_seconds': r.get('training_seconds'), 'q_stage_seconds_including_evaluation': r.get('seconds_including_evaluation'),
                        'final_exact_evaluation_seconds': last.get('exact_evaluation_seconds'),
                        'inference_microseconds_per_decision': last.get('inference_microseconds_per_decision'),
                        'q_worker_peak_working_set_mib': r.get('peak_working_set_mib'),
                        'q_parent_max_rss_mib': rss.get(f'q_seed{seed}', {}).get('max_rss_mib_sampled'),
                        'q_table_size': r.get('q_table_size'), 'training_success_rate': r.get('training_success_rate'),
                        'first_success_episode': r.get('first_success_episode'),
                        **{f"return_at_{c['episode']}": c.get('return') for c in r.get('curve', [])},
                        **{f"goal_rate_train_{k}": v for k, v in (r.get('goal_rate_by_window') or {}).items()},
                        'q_table_sha256': (r.get('artifacts') or {}).get('q_table', {}).get('sha256')})
                    out['uses_whole_horizon'] = (out['q_expected_actions'] is not None and out['q_expected_actions'] >= horizon - 1e-9
                                                 and (out['dp_filtered_expected_actions'] or horizon) < horizon - 1e-9)
                    out['return_change_3000_to_10000'] = (out.get('return_at_10000') or 0) - (out.get('return_at_3000') or 0)
                    art = r.get('artifacts') or {}
                    if dp_rows is not None and art:
                        q_table = pickle.loads(Path(art['q_table']['path']).read_bytes())
                        tried = pickle.loads(Path(art['tried']['path']).read_bytes())
                        walk = walk_run(env, q_table, tried, dp_rows, dist)
                        out['walk'] = walk
                        out['walk_sum_reach_x_regret'] = walk['sum_reach_x_regret']
                        out['walk_decomposition_error'] = None if out['learning_gap'] is None else abs(walk['sum_reach_x_regret'] - out['learning_gap'])
                        top = walk['top_state'] or {}
                        out.update({'top_state_reach_x_regret': top.get('reach_x_regret'), 'top_state_remaining': top.get('remaining'),
                                    'top_state_non_progress_step': top.get('q_action_is_non_progress_step'),
                                    'top_state_visits_dp_action': top.get('visits_dp_action'),
                                    'top_state_visits_state': top.get('visits_state'),
                                    'top_state_dp_action_visit_share': top.get('dp_action_visit_share'),
                                    'top_state_q_value_q_action': top.get('q_value_q_action'),
                                    'top_state_q_value_dp_action': top.get('q_value_dp_action'),
                                    'top_state_dp_value_q_action': top.get('dp_value_q_action'),
                                    'top_state_dp_value_dp_action': top.get('dp_value_dp_action')})
                runs.append(out)
        per_entry[short] = [x for x in runs if x['entry'] == short]
    # per-entry statistics over seeds
    fields = ('q_return', 'q_goal_probability', 'q_expected_actions', 'learning_gap', 'q_minus_maxprob',
              'q_minus_random_in_filter', 'training_seconds', 'inference_microseconds_per_decision', 'q_worker_peak_working_set_mib')
    entry_stats = {e: {f: stats([x.get(f) for x in xs]) for f in fields} for e, xs in per_entry.items()}
    # groups: one observation per (group, seed) = mean over member entries
    groups = {}
    for g, members in plan['groups']['members'].items():
        g = str(g)
        members = [str(m) for m in members]
        member_runs = [x for x in runs if x['entry'] in members]
        per_seed = {}
        for seed in q['seeds']:
            xs = [x for x in member_runs if x['seed'] == seed and x['status'] == 'complete']
            per_seed[seed] = {f: (statistics.fmean([x[f] for x in xs if x.get(f) is not None])
                                  if xs and all(x.get(f) is not None for x in xs) else None) for f in fields}
            per_seed[seed]['reaches_dp'] = bool(xs) and len(xs) == len(members) and all((x.get('learning_gap') or 0) <= tol for x in xs)
        complete = [x for x in member_runs if x['status'] == 'complete']
        seed_returns = [per_seed[s]['q_return'] for s in q['seeds'] if per_seed[s]['q_return'] is not None]

        def spread(stage):
            vals = [x[stage] for x in member_runs if x.get(stage) is not None]
            return (max(vals) - min(vals)) if vals else None
        gap_vals = [x['learning_gap'] for x in complete if x.get('learning_gap') is not None]
        groups[g] = {
            'group': g, 'members': ' '.join(members), 'runs_complete': len(complete), 'runs_expected': len(members) * len(q['seeds']),
            'members_baseline_spread_max': max((spread(s) or 0.0) for s in BASELINES),
            'dp_full_mean': statistics.fmean([x['dp_full'] for x in member_runs if x.get('dp_full') is not None]) if any(x.get('dp_full') is not None for x in member_runs) else None,
            'dp_filtered_mean': statistics.fmean([x['dp_filtered'] for x in member_runs if x.get('dp_filtered') is not None]) if any(x.get('dp_filtered') is not None for x in member_runs) else None,
            'filter_loss_max': max((x['filter_loss'] for x in member_runs if x.get('filter_loss') is not None), default=None),
            **{f'{f}_{k}': v for f in fields for k, v in stats([per_seed[s][f] for s in q['seeds']]).items() if k != 'n'},
            'seeds_reaching_dp_filtered': sum(1 for s in q['seeds'] if per_seed[s]['reaches_dp']),
            'q_equals_dp_filtered': bool(gap_vals) and len(complete) == len(members) * len(q['seeds']) and all(v <= tol for v in gap_vals),
            'q_beats_random_in_filter': bool(complete) and statistics.fmean([x['q_minus_random_in_filter'] for x in complete if x.get('q_minus_random_in_filter') is not None] or [0]) > tol,
            'q_at_most_maxprob': bool(complete) and all((x.get('q_minus_maxprob') or 0) <= tol for x in complete),
            'seed_dependent': (bool(seed_returns) and max(seed_returns) - min(seed_returns) > SEED_RANGE_THRESHOLD) or
                              len({per_seed[s]['reaches_dp'] for s in q['seeds']}) > 1,
            'seed_range_of_group_mean_return': (max(seed_returns) - min(seed_returns)) if seed_returns else None,
            'runs_using_whole_horizon': sum(1 for x in complete if x.get('uses_whole_horizon')),
            'runs_with_gap': sum(1 for x in complete if (x.get('learning_gap') or 0) > tol),
            'runs_top_state_non_progress': sum(1 for x in complete if x.get('top_state_non_progress_step')),
        }
    report_dir.mkdir(parents=True, exist_ok=True)
    cols = []
    for x in runs:
        for k in x:
            if k != 'walk' and k not in cols:
                cols.append(k)
    with open(report_dir / 'H1_R4_PILOT_SUMMARY.csv', 'w', newline='', encoding='utf-8') as handle:
        w = csv.DictWriter(handle, fieldnames=cols + [f'{f}_{k}' for f in fields for k in ('mean', 'median', 'min', 'max', 'std')],
                           extrasaction='ignore')
        w.writeheader()
        for e, xs in per_entry.items():
            for x in xs:
                w.writerow({k: v for k, v in x.items() if k != 'walk'})
            w.writerow({'entry': e, 'group': group_of.get(e), 'seed': 'all',
                        **{f'{f}_{k}': v for f, st in entry_stats[e].items() for k, v in st.items() if k != 'n'}})
    with open(report_dir / 'H1_R4_GROUP_SUMMARY.csv', 'w', newline='', encoding='utf-8') as handle:
        w = csv.DictWriter(handle, fieldnames=list(next(iter(groups.values())).keys()))
        w.writeheader()
        for g in groups.values():
            w.writerow(g)
    counts = {k: sum(1 for g in groups.values() if g[k]) for k in
              ('q_equals_dp_filtered', 'q_beats_random_in_filter', 'q_at_most_maxprob', 'seed_dependent')}
    status_counts = {}
    for r in rows:
        status_counts[r['status']] = status_counts.get(r['status'], 0) + 1
    expected = len(r3['split']['tuning_entries']) * (len(BASELINES) + len(q['seeds']))
    result = {'plan_sha256': __import__('hashlib').sha256(plan_path.read_bytes()).hexdigest(), 'epsilon_floor_episode': eps_floor,
              'rows': len(rows), 'rows_expected': expected, 'status_counts': status_counts, 'missing': expected - len(rows),
              'group_counts': counts, 'groups': groups, 'entry_stats': entry_stats,
              'runs': [{k: v for k, v in x.items()} for x in runs], 'aggregate_seconds': round(time.perf_counter() - t_start, 1)}
    (report_dir / 'aggregate.json').write_text(json.dumps(result, indent=1, default=str), encoding='utf-8')
    print(json.dumps({k: result[k] for k in ('rows', 'rows_expected', 'status_counts', 'missing', 'group_counts', 'aggregate_seconds')}))


if __name__ == '__main__':
    main()
