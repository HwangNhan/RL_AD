"""Plan r5: aggregate the exploration grid, apply the PRE-REGISTERED selection rules and the exploration diagnosis
(read-only; trains nothing). Written and hash-locked with the plan, before any r5 result exists.

    python scripts/reward_reference_r5_select.py <r5_tuning_plan.yaml> <runs dir> <report dir>

Data: baseline C0 = the r4 full pilot (plan `baseline`), new configs = <runs dir>/<config>/results.jsonl. Only the 15 tuning
entries (8 registered groups). Writes <report dir>/R5_RESULTS.csv (one row per config x entry x seed), R5_GROUPS.csv (config x
group), R5_SELECTION.json (scores, acceptance, tie-breaks, chosen config or none, stop conclusion) and R5_DIAGNOSIS.json.

Rules (plan `selection`; the numbers come from the plan, nothing is tuned here):
* run gap = DP_filtered - Q return at the config's LAST checkpoint; a run that is not `complete` has no gap (no imputation);
* group gap G_g(c) = mean of run gaps over the group's member entries x seeds; score(c) = mean of G_g(c) over the 8 groups;
  worst(c) = max_g G_g(c); seed spread sd(c) = sample std over seeds of S_s(c) = mean_g (mean of the members' gaps for seed s);
* eligible: all runs complete, no Q > DP_filtered / DP_full beyond tolerance at any checkpoint, recorder checks true;
* accepted: eligible AND score(c) <= score(C0) - improvement_min AND G_g(c) <= G_g(C0) + group_worsening_max for every g;
* choice among accepted: keep those with score <= min score + tau; among them those with worst <= min worst + tau; among them
  those with sd <= min sd + tau; then the smallest total training seconds; then fewer episodes; then smaller epsilon_min;
* none accepted -> chosen = None (final evaluation protocol then runs C0 only);
* stop conclusion: if the best eligible config (lowest score) has score > far_from_dp, record "uniform epsilon-greedy schedule tuning is not effective enough in this action space".
Comparisons with maxprob / random_in_filter are reported and never used for the choice.
"""
from __future__ import annotations

import csv
import json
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
from rladpath.env import reward_reference_fast_eval as fe  # noqa: E402
from rladpath.experiment_v2 import v22  # noqa: E402

sys.setrecursionlimit(10_000)


def read_lines(path):
    path = Path(path)
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()] if path.exists() else []


def load(path):
    return pickle.loads(Path(path).read_bytes())


def diagnose(env, filt, dist, dp, q_table, tried, first_try, first_explore, visits_eps):
    """Exact greedy-Q walk; the state with the largest reach x regret and its exploration record."""
    start = env.initial_state()

    def q_choice(state):
        legal = env.legal_actions(state)
        row = q_table.get(env.decision_key(state), {})
        known = [x for x in legal if x in row]
        if not known:
            return sorted(legal)[0] if legal else None
        best = max(row[x] for x in known)
        return sorted(x for x in known if row[x] == best)[0]

    prob, frontier, seen, top = {env.decision_key(start): 1.0}, [start], {env.decision_key(start)}, (0.0, None, None)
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
                top = (loss, state, action)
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
    loss, state, action = top
    if state is None:
        return {'detour_state': None}
    key = env.decision_key(state)
    d = dp[key]
    values = d['values'] or {}
    offered = filt.legal_actions(state)
    optimal = [a for a in offered if a in values and values[a] >= d['value'] - 1e-9]
    row = q_table.get(key, {})
    n, eps_sum, draws = (visits_eps or {}).get(key, (None, None, None))
    base, ad = env.base_env, state.ad_state
    before, after = dist(ad), dist(rx.successor_ad(base, ad, action))
    return {'detour_state': {
        'reach_x_regret': loss, 'reach': prob[key], 'remaining': ad.remaining_steps, 'offered_actions': len(offered),
        'visits': sum(tried.get((key, a), 0) for a in offered), 'visits_recorder': n,
        'expected_epsilon_draws': eps_sum, 'epsilon_draws': draws, 'distinct_actions_tried': sum(1 for a in offered if tried.get((key, a), 0) > 0),
        'optimal_actions': len(optimal), 'optimal_actions_tries': [tried.get((key, a), 0) for a in sorted(optimal)],
        'optimal_actions_first_try_episode': None if first_try is None else [first_try.get((key, a)) for a in sorted(optimal)],
        'optimal_actions_first_epsilon_try_episode': None if first_explore is None else [first_explore.get((key, a)) for a in sorted(optimal)],
        'q_value_chosen': row.get(action), 'q_value_optimal_max': max((row.get(a, 0.0) for a in optimal), default=None),
        'dp_value_chosen': values.get(action), 'dp_value_optimal': d['value'],
        'chosen_is_non_progress_step': before is not None and after == before}}


def decide(summary, reused, sel):
    """The registered acceptance, tie-break and stop rules on per-config summaries (sets summary[c]['accepted'])."""
    c0 = summary[sel['baseline_config']]
    for c, s in summary.items():
        s['accepted'] = c not in reused and bool(
            s['eligible'] and s['score'] is not None and c0['score'] is not None
            and s['score'] <= c0['score'] - sel['improvement_min']
            and all(s['group_gap'][g] <= c0['group_gap'][g] + sel['group_worsening_max'] for g in s['group_gap']))
    tau = sel['tau']
    steps, pool = [], [c for c, s in summary.items() if s['accepted']]
    if pool:
        for key in ('score', 'worst_group_gap', 'seed_sd'):
            best = min(summary[c][key] for c in pool)
            pool = [c for c in pool if summary[c][key] <= best + tau]
            steps.append({'by': key, 'min': best, 'kept': list(pool)})
        pool.sort(key=lambda c: (summary[c]['training_seconds_total'], summary[c]['episodes'], summary[c]['epsilon_min']))
        steps.append({'by': 'training_seconds_total, then episodes, then epsilon_min', 'order': list(pool)})
    chosen = pool[0] if pool else None
    eligible = [c for c, s in summary.items() if s['eligible'] and s['score'] is not None]
    best_any = min(eligible, key=lambda c: summary[c]['score']) if eligible else None
    stop = None
    if best_any is not None and summary[best_any]['score'] > sel['far_from_dp']:
        stop = ('uniform epsilon schedule tuning is not effective enough in this action space: best eligible config '
                f"{best_any} has score {summary[best_any]['score']:.4f}")
    return steps, chosen, best_any, stop


def main():
    plan_path, runs_dir, report_dir = (Path(p) for p in sys.argv[1:4])
    plan = yaml.safe_load(open(plan_path, encoding='utf-8'))
    sel, tol = plan['selection'], plan['tolerance']
    r3 = yaml.safe_load(open(ROOT / plan['r3_plan'], encoding='utf-8'))
    group_of = {str(e): str(g) for g, members in plan['groups']['members'].items() for e in members}
    entries = r3['split']['tuning_entries']
    seeds = plan['seeds']['tuning']
    base_rows = read_lines(ROOT / plan['baseline']['results'])
    baseline = {(r['entry'], r['stage']): r for r in base_rows if r.get('seed') is None}
    rows = {}
    for c, spec in plan['grid'].items():
        source = read_lines(ROOT / plan['baseline']['results']) if spec.get('reuse') else read_lines(runs_dir / c / 'results.jsonl')
        for r in source:
            if r.get('seed') is not None and r.get('stage') == 'q_learning':
                rows[(c, r['entry'], r['seed'])] = r
    graph, actions = build(r3)
    cfg = v22.read_config(ROOT / r3['env_config']['path'])
    table, p_max = v22.load_table22(ROOT / r3['risk_table']['path'])
    out_rows, diag = [], {}
    t_start = time.perf_counter()
    for entry in entries:
        short = entry[-4:]
        horizon = horizon_of(r3, entry) + plan['horizon_offset']
        dp = load(ROOT / plan['baseline']['artifacts'] / f'dp_filtered_{short}.pkl')
        b = {s: baseline[(entry, s)]['return'] for s in ('dp_full', 'dp_filtered', 'maxprob_replan', 'random_in_filter')}
        dp_ea = baseline[(entry, 'dp_filtered')]['expected_actions']
        with membership_index.fast_membership(), legal_cache.fast_legal_actions():
            env = rr.make_reference_env('base', cfg, table, p_max, graph, actions,
                                        {'entry': entry, 'target': r3['target'], 'horizon': horizon, 'goal_mode': r3['goal_mode']})
            filt = fe.FastGoalFilter(env)
            memo = {}

            def dist(ad):
                if ad in memo:
                    return memo[ad]
                bb = env.base_env
                if bb.is_goal(ad):
                    d = 0
                elif ad.remaining_steps <= 0:
                    d = None
                else:
                    d = None
                    for x in bb.get_available_actions(ad):
                        sub = dist(rx.successor_ad(bb, ad, x))
                        if sub is not None and (d is None or sub + 1 < d):
                            d = sub + 1
                            if d == 1:
                                break
                memo[ad] = d
                return d

            for c in plan['grid']:
                for seed in seeds:
                    r = rows.get((c, entry, seed))
                    o = {'config': c, 'entry': short, 'group': group_of[short], 'seed': seed,
                         'status': r['status'] if r else 'missing', **{f'baseline_{k}': v for k, v in b.items()}}
                    if r and r['status'] == 'complete':
                        last = r['curve'][-1]
                        o.update({'q_return': last['return'], 'q_goal_probability': last['goal_probability'],
                                  'q_expected_actions': last['expected_actions'], 'gap': b['dp_filtered'] - last['return'],
                                  'q_minus_maxprob': last['return'] - b['maxprob_replan'],
                                  'q_minus_random_in_filter': last['return'] - b['random_in_filter'],
                                  'uses_whole_horizon': last['expected_actions'] >= horizon - 1e-9 and dp_ea < horizon - 1e-9,
                                  'fallback': f"{last['fallback_states']}/{last['decision_states_evaluated']}",
                                  'training_seconds': r['training_seconds'], 'peak_working_set_mib': r.get('peak_working_set_mib'),
                                  'violation': any(x.get('exceeds_dp_full') or x.get('exceeds_dp_filtered') or
                                                   (x.get('return') is not None and x['return'] > b['dp_filtered'] + tol) for x in r['curve']),
                                  'recorder_ok': r.get('trainer_success_rate_matches_recorder', True) is not False and
                                                 r.get('recorder_visits_match_tried', True) is not False,
                                  **{f"return_at_{x['episode']}": x.get('return') for x in r['curve']},
                                  **{f"goal_probability_at_{x['episode']}": x.get('goal_probability') for x in r['curve']},
                                  **{f'goal_rate_train_{k}': v for k, v in (r.get('goal_rate_by_window') or {}).items()}})
                        art = r['artifacts']
                        first = load(art['first_try']['path']) if 'first_try' in art else None
                        explore = load(art['first_explore']['path']) if 'first_explore' in art else None
                        visits = load(art['state_visits_eps']['path']) if 'state_visits_eps' in art else None
                        d = diagnose(env, filt, dist, dp, load(art['q_table']['path']), load(art['tried']['path']), first, explore, visits)
                        diag[f'{c}/{short}/{seed}'] = d
                        ds = d['detour_state'] or {}
                        o.update({f'detour_{k}': (json.dumps(v) if isinstance(v, list) else v) for k, v in ds.items()})
                    out_rows.append(o)
    # scores
    groups = sorted(plan['groups']['members'], key=str)
    summary = {}
    for c, spec in plan['grid'].items():
        rs = [o for o in out_rows if o['config'] == c]
        complete = [o for o in rs if o['status'] == 'complete']
        G = {}
        for g in groups:
            vals = [o['gap'] for o in complete if o['group'] == str(g)]
            G[str(g)] = statistics.fmean(vals) if vals else None
        per_seed = []
        for s in seeds:
            gm = []
            for g in groups:
                vals = [o['gap'] for o in complete if o['group'] == str(g) and o['seed'] == s]
                if vals:
                    gm.append(statistics.fmean(vals))
            per_seed.append(statistics.fmean(gm) if len(gm) == len(groups) else None)
        ok = len(complete) == len(rs) == len(entries) * len(seeds)
        summary[c] = {'episodes': spec['episodes'], 'epsilon_min': spec['epsilon_min'], 'epsilon_decay': spec['epsilon_decay'],
                      'runs': len(rs), 'runs_complete': len(complete),
                      'runs_not_complete': {k: sum(1 for o in rs if o['status'] == k) for k in ('inconclusive', 'failed', 'missing')},
                      'score': statistics.fmean(G.values()) if ok else None, 'group_gap': G,
                      'worst_group_gap': max(G.values()) if ok else None,
                      'seed_score': per_seed, 'seed_sd': statistics.stdev(per_seed) if ok else None,
                      'training_seconds_total': sum(o['training_seconds'] for o in complete),
                      'violations': sum(1 for o in complete if o['violation']),
                      'recorder_failures': sum(1 for o in complete if not o['recorder_ok']),
                      'eligible': ok and not any(o['violation'] or not o['recorder_ok'] for o in complete),
                      'groups_q_above_random_in_filter': sum(1 for g in groups if (lambda v: v and statistics.fmean(v) > tol)(
                          [o['q_minus_random_in_filter'] for o in complete if o['group'] == str(g)])),
                      'groups_q_at_most_maxprob': sum(1 for g in groups if all(o['q_minus_maxprob'] <= tol for o in complete if o['group'] == str(g))),
                      'runs_below_random_in_filter': sum(1 for o in complete if o['q_minus_random_in_filter'] < -tol),
                      'runs_reaching_dp_filtered': sum(1 for o in complete if o['gap'] <= tol),
                      'runs_using_whole_horizon': sum(1 for o in complete if o['uses_whole_horizon'])}
    c0 = summary[sel['baseline_config']]
    steps, chosen, best_any, stop = decide(summary, {c for c, spec in plan['grid'].items() if spec.get('reuse')}, sel)
    result = {'plan_sha256': __import__('hashlib').sha256(plan_path.read_bytes()).hexdigest(), 'rules': sel,
              'baseline_score': c0['score'], 'summary': summary, 'tie_break_steps': steps, 'chosen': chosen,
              'best_eligible_by_score': best_any, 'stop_conclusion': stop,
              'final_evaluation_configs': [chosen, sel['baseline_config']] if chosen else [sel['baseline_config']],
              'seconds': round(time.perf_counter() - t_start, 1)}
    report_dir.mkdir(parents=True, exist_ok=True)
    cols = []
    for o in out_rows:
        cols += [k for k in o if k not in cols]
    with open(report_dir / 'R5_RESULTS.csv', 'w', newline='', encoding='utf-8') as handle:
        w = csv.DictWriter(handle, fieldnames=cols)
        w.writeheader()
        w.writerows(out_rows)
    with open(report_dir / 'R5_GROUPS.csv', 'w', newline='', encoding='utf-8') as handle:
        w = csv.writer(handle)
        w.writerow(['config', 'group', 'members', 'group_gap', 'baseline_group_gap', 'q_minus_maxprob_mean',
                    'q_minus_random_in_filter_mean'])
        for c, s in summary.items():
            for g in groups:
                rs = [o for o in out_rows if o['config'] == c and o['group'] == str(g) and o['status'] == 'complete']
                m = lambda k: statistics.fmean([o[k] for o in rs]) if rs else None  # noqa: E731
                w.writerow([c, g, ' '.join(str(x) for x in plan['groups']['members'][g]), s['group_gap'][str(g)],
                            c0['group_gap'][str(g)], m('q_minus_maxprob'), m('q_minus_random_in_filter')])
    (report_dir / 'R5_SELECTION.json').write_text(json.dumps(result, indent=1, default=str), encoding='utf-8')
    (report_dir / 'R5_DIAGNOSIS.json').write_text(json.dumps(diag, indent=1, default=str), encoding='utf-8')
    print(json.dumps({k: result[k] for k in ('baseline_score', 'chosen', 'best_eligible_by_score', 'stop_conclusion', 'seconds')}))
    print(json.dumps({c: {k: s[k] for k in ('runs_complete', 'score', 'worst_group_gap', 'seed_sd', 'eligible', 'accepted')}
                      for c, s in summary.items()}))


if __name__ == '__main__':
    main()
