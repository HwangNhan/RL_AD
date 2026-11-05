"""Summary of the speed benchmark (plan speed_bench). Reads only the benchmark out dir and the locked source rows.

    python scripts/benchmark_q_speed_summarize.py <benchmark_plan.yaml> <out dir>

Writes BENCHMARK_RESULTS.csv (one row per task x policy x seed), BENCHMARK_GROUP_SUMMARY.csv (one row per group x policy, plus
Q-vs-baseline rows) and BENCHMARK_SUMMARY.json (classifications, break-even, consistency checks). Every rule below is the one
registered in the plan (section `rules`); nothing is chosen after the measurements.

Units: A = the same fixed state pool for every policy (cold = single call after clearing the application caches; warm = mean of
a batch of back-to-back calls on the same state: its p95 is a p95 OF BATCH AVERAGES, never of single decisions). B = episodes
of each policy from the start state with common random numbers; policy time and simulator time separated.
Aggregation: state -> task (median / p95 over the pool) -> Q: median over the 5 seeds -> group: mean over its tasks; sessions
are kept apart for the stability rule and summarised by their median.
"""
from __future__ import annotations

import csv
import gzip
import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'src'))

from benchmark_q_speed import baseline_rows, q_rows, read_lines, tag  # noqa: E402
from rladpath.experiment_v2.speed_bench import percentile  # noqa: E402

POLICIES = ('q_orig', 'q_deploy', 'dp_filtered_table', 'dp_filtered_deploy', 'dp_full_deploy', 'maxprob_replan')
Q_POLICIES = ('q_orig', 'q_deploy')
BASELINES = ('maxprob_replan', 'dp_filtered_table', 'dp_filtered_deploy', 'dp_full_deploy')
QUALITY_STAGE = {'dp_filtered_table': 'dp_filtered', 'dp_filtered_deploy': 'dp_filtered', 'dp_full_deploy': 'dp_full',
                 'maxprob_replan': 'maxprob_replan'}


def med(values):
    values = [v for v in values if v is not None]
    return statistics.median(values) if values else None


def mean(values):
    values = [v for v in values if v is not None]
    return statistics.fmean(values) if values else None


def classify(ratio, diff, noise, factor, min_groups):
    """ratio[s][g] = baseline / Q time; diff[s][g] = baseline - Q time; noise[s][g] = measurement floor.

    'Q faster (stable)' iff in >= min_groups groups EVERY session has ratio >= factor and diff > noise; 'Q slower (stable)'
    iff the mirror holds (ratio <= 1/factor and -diff > noise); otherwise 'not separable'. A group missing in a session counts
    against stability."""
    sessions = sorted(ratio)
    groups = sorted({g for s in sessions for g in ratio[s]})

    def holds(g, faster):
        for s in sessions:
            r, d, n = ratio[s].get(g), diff[s].get(g), noise[s].get(g, 0.0)
            if r is None or d is None:
                return False
            if faster and not (r >= factor and d > n):
                return False
            if not faster and not (r <= 1.0 / factor and -d > n):
                return False
        return True

    faster = [g for g in groups if holds(g, True)]
    slower = [g for g in groups if holds(g, False)]
    verdict = 'Q faster (stable)' if len(faster) >= min_groups else 'Q slower (stable)' if len(slower) >= min_groups else 'not separable'
    return {'verdict': verdict, 'groups_q_faster_every_session': faster, 'groups_q_slower_every_session': slower,
            'groups': len(groups), 'sessions': len(sessions)}


def break_even(cost_q, cost_x, levels):
    """{N: True if Q's total cost <= the baseline's} for the registered N levels; None when either is missing."""
    return {n: (None if cost_q.get(n) is None or cost_x.get(n) is None else cost_q[n] <= cost_x[n]) for n in levels}


def total_cost(prepare_s, load_s, cumulative, steady_per_episode, levels, measured_episodes):
    """T(N) = prepare + load + policy decision time of the first N episodes (measured up to the run length, then the
    steady per-episode mean of the second half times the extra episodes: an EXTRAPOLATION, flagged)."""
    out, extrapolated = {}, {}
    for n in levels:
        if prepare_s is None or load_s is None:
            out[n] = None
            continue
        if n <= measured_episodes:
            out[n] = prepare_s + load_s + cumulative[n]
            extrapolated[n] = False
        else:
            out[n] = prepare_s + load_s + cumulative[measured_episodes] + (n - measured_episodes) * steady_per_episode
            extrapolated[n] = True
    return out, extrapolated


def main(plan_path, out):
    plan = yaml.safe_load(open(plan_path, encoding='utf-8'))
    out = Path(out)
    rules, seeds = plan['rules'], plan['q_source']['seeds']
    groups = {str(t): int(g) for g, members in plan['groups']['members'].items() for t in members}
    qr, br = q_rows(plan), baseline_rows(plan)
    prep = {(r['kind'], r['entry']): r for r in read_lines(out / 'prep.jsonl') if r.get('status') == 'complete'}
    entries = sorted({e for _, e in prep})
    levels, episodes_b = plan['break_even']['n_levels'], plan['measure_b']['episodes']

    # ---- A ---------------------------------------------------------------------------------------------------------------
    units_a = {r['attempt']: r for r in read_lines(out / 'A_units.jsonl') if r['status'] == 'complete'}
    a_status = [r for r in read_lines(out / 'A_units.jsonl') if r['status'] != 'complete']
    a_cells = defaultdict(list)  # (session, entry, method, seed) -> rows
    for r in read_lines(out / 'A_states.jsonl'):
        if r['attempt'] in units_a:
            a_cells[(r['session'], r['entry'], r['method'], r['seed'])].append(r)
    a_stat = {}
    for k, rows in a_cells.items():
        cold, warm = [r['cold_ns'] for r in rows], [r['warm_batch_mean_ns'] for r in rows]
        a_stat[k] = {'cold_med': statistics.median(cold), 'cold_p95': percentile(cold, 95), 'warm_med': statistics.median(warm),
                     'warm_p95': percentile(warm, 95), 'states': len(rows), 'fallback': sum(r['fallback'] for r in rows),
                     'warm_equal': all(r['warm_action_equal'] for r in rows)}
    sessions_a = sorted({k[0] for k in a_stat})

    def a_task(session, entry, policy, field, seed=None):
        if policy in Q_POLICIES:
            vals = [a_stat.get((session, entry, policy, s), {}).get(field) for s in (seeds if seed is None else [seed])]
            return med(vals) if all(v is not None for v in vals) else None
        if policy == 'dp_filtered_table':
            policy = 'dp_filtered_deploy'  # same lookup operation (dict lookup + key); memory differs, measured in B
        return a_stat.get((session, entry, policy, None), {}).get(field)

    # A consistency: warm == cold action; q_orig == q_deploy; same action across sessions
    acts = defaultdict(set)
    q_pair = defaultdict(dict)
    for k, rows in a_cells.items():
        for r in rows:
            acts[(r['entry'], r['method'], r['seed'], r['pool_index'])].add(r['action'])
            if r['method'] in Q_POLICIES:
                q_pair[(r['session'], r['entry'], r['seed'], r['pool_index'])][r['method']] = r['action']
    a_checks = {'warm_action_equals_cold_all': all(s['warm_equal'] for s in a_stat.values()),
                'action_identical_across_sessions_all': all(len(v) == 1 for v in acts.values()),
                'q_orig_equals_q_deploy_all': all(len(set(v.values())) == 1 for v in q_pair.values() if len(v) == 2),
                'q_pairs_compared': sum(1 for v in q_pair.values() if len(v) == 2), 'units_not_complete': a_status}

    # ---- B ---------------------------------------------------------------------------------------------------------------
    b_runs = [r for r in read_lines(out / 'B_runs.jsonl')]
    b_status = [{k: r.get(k) for k in ('session', 'entry', 'instance', 'status', 'reason')} for r in b_runs if r['status'] != 'complete']
    b = {(r['session'], r['entry'], r['instance']): r for r in b_runs if r['status'] == 'complete'}
    sessions_b = sorted({k[0] for k in b})
    half = episodes_b // 2

    def b_metrics(r):
        pol, dec = r['policy_ns'], r['decisions']
        cum, run = {}, 0
        for i, v in enumerate(pol, start=1):
            run += v
            if i in levels:
                cum[i] = run / 1e9
        steady = pol[half:]
        return {'first_ms': pol[0] / 1e6, 'steady_us_episode': statistics.fmean(steady) / 1e3,
                'steady_us_decision': sum(steady) / max(1, sum(dec[half:])) / 1e3, 'decisions': statistics.fmean(dec),
                'transition_us_episode': statistics.fmean(r['transition_ns']) / 1e3, 'cum_s': cum, 'load_s': r['load_seconds'],
                'rss_load_inc': r['rss_after_load_mib'] - r['rss_after_env_mib'], 'rss_serving_inc': r['rss_after_serving_mib'] - r['rss_after_env_mib'],
                'peak': r['peak_working_set_mib'], 'rss_env': r['rss_after_env_mib'], 'env_build_s': r['env_build_seconds'],
                'goal_rate': r['goal_rate'], 'mean_return': r['mean_return'], 'bytes': r['artifact_bytes'], 'fallback': r['fallback_states'],
                'actions': r['actions_sha256']}

    bm = {k: b_metrics(r) for k, r in b.items() if k[2] != 'env_only'}
    env_only = {k: r for k, r in b.items() if k[2] == 'env_only'}

    def inst(policy, seed):
        return f'{policy}_s{seed}' if policy in Q_POLICIES else policy

    def b_task(session, entry, policy, field, seed=None, sub=None):
        def get(i):
            m = bm.get((session, entry, i))
            if m is None:
                return None
            return m[field][sub] if sub is not None else m[field]
        if policy in Q_POLICIES:
            vals = [get(inst(policy, s)) for s in (seeds if seed is None else [seed])]
            return med(vals) if all(v is not None for v in vals) else None
        return get(policy)

    b_actions = defaultdict(set)
    for (s, e, i), m in bm.items():
        b_actions[(e, i)].add(m['actions'])
    pairs_equal = []
    for e in entries:
        for s in seeds:
            pairs_equal.append(b_actions.get((e, f'q_orig_s{s}')) == b_actions.get((e, f'q_deploy_s{s}')))
        pairs_equal.append(b_actions.get((e, 'dp_filtered_table')) == b_actions.get((e, 'dp_filtered_deploy')))
    b_checks = {'actions_identical_across_sessions_all': all(len(v) == 1 for v in b_actions.values()),
                'q_orig_equals_q_deploy_and_dp_table_equals_deploy_all': all(pairs_equal), 'units_not_complete': b_status}

    # ---- quality (existing exact evaluations; r5 C5 rows and r4 baseline rows) -----------------------------------------------
    def quality(entry, policy, seed=None):
        if policy in Q_POLICIES:
            rows = [qr[(entry, s)] for s in (seeds if seed is None else [seed])]
            last = [r['curve'][-1] for r in rows]
            return {'return': mean(r['return'] for r in rows), 'goal_probability': mean(r['goal_probability'] for r in rows),
                    'expected_actions': mean(c['expected_actions'] for c in last),
                    'fallback': mean(c['fallback_states'] / max(1, c['decision_states_evaluated']) for c in last)}
        r = br[(entry, QUALITY_STAGE[policy])]
        fb = r.get('fallback_states')
        return {'return': r['return'], 'goal_probability': r['goal_probability'], 'expected_actions': r['expected_actions'],
                'fallback': None if fb is None else fb / max(1, r.get('decision_states_evaluated') or 1)}

    # simulator sanity: empirical goal rate of the B episodes vs the exact P(goal) (common random numbers: sessions repeat the
    # same episodes, so one session is used)
    sanity = []
    for (s, e, i), m in bm.items():
        if s != sessions_b[0]:
            continue
        pol = next(p for p in POLICIES if i == p or i.startswith(p + '_s'))
        seed = int(i.rsplit('_s', 1)[1]) if pol in Q_POLICIES else None
        p = quality(e, pol, seed)['goal_probability']
        se = math.sqrt(max(p * (1 - p), 1e-12) / episodes_b)
        sanity.append({'entry': e, 'instance': i, 'exact': p, 'empirical': m['goal_rate'], 'z': (m['goal_rate'] - p) / se})
    sim_check = {'max_abs_z': max(abs(x['z']) for x in sanity) if sanity else None,
                 'beyond_4_se': [x for x in sanity if abs(x['z']) > 4]}

    # ---- prepare costs ---------------------------------------------------------------------------------------------------
    def prepare_cost(entry, policy, seed=None):
        """(seconds, source). Historic numbers were measured under other conditions (flagged)."""
        pool = prep.get(('pool', entry), {})
        if policy in Q_POLICIES:
            vals = [qr[(entry, s)]['training_seconds'] for s in (seeds if seed is None else [seed])]
            extra = 0.0
            if policy == 'q_deploy':
                extra = mean(pool.get('deploy_extract_seconds', {}).get(f'q_s{s}', 0.0) for s in (seeds if seed is None else [seed]))
            return mean(vals) + extra, 'r5 C5 training_seconds (historic, ExplorationRecorder on) + deploy extraction (measured)'
        if policy == 'dp_filtered_table':
            return br[(entry, 'dp_filtered')]['dp_solve_seconds'], 'r4 dp_solve_seconds (historic)'
        if policy == 'dp_filtered_deploy':
            return (br[(entry, 'dp_filtered')]['dp_solve_seconds'] + pool.get('deploy_extract_seconds', {}).get('dp_filtered', 0.0),
                    'r4 dp_solve_seconds (historic) + deploy extraction (measured)')
        if policy == 'dp_full_deploy':
            d = prep[('dp_full', entry)]
            return d['dp_solve_seconds'] + d['deploy_extract_seconds'], 'DP_full solved once in this benchmark (measured) + extraction'
        return 0.0, 'none (replans online; its cache fills while serving)'

    def disk(entry, policy, seed=None):
        man = json.loads((out / 'prep_manifest.json').read_text(encoding='utf-8'))['tasks'][entry]
        if policy == 'q_orig':
            arts = [qr[(entry, s)]['artifacts']['q_table'] for s in (seeds if seed is None else [seed])]
        elif policy == 'q_deploy':
            arts = [man[f'q_deploy_s{s}'] for s in (seeds if seed is None else [seed])]
        elif policy == 'dp_filtered_table':
            arts = [br[(entry, 'dp_filtered')]['artifact']]
        elif policy in man:
            arts = [man[policy]]
        else:
            return 0, 0
        sizes, gz = [], []
        for a in arts:
            sizes.append(a['bytes'])
            if 'gzip6_bytes' in a:
                gz.append(a['gzip6_bytes'])
            else:
                key = a['path']
                if key not in GZIP_CACHE:
                    GZIP_CACHE[key] = len(gzip.compress((ROOT / key).read_bytes(), 6))
                gz.append(GZIP_CACHE[key])
        return mean(sizes), mean(gz)

    # ---- per task rows ---------------------------------------------------------------------------------------------------
    results = []

    def sess_stats(fn):
        vals = [fn(s) for s in SESSIONS]
        vals = [v for v in vals if v is not None]
        return (med(vals), min(vals) if vals else None, max(vals) if vals else None)

    SESSIONS = sorted(set(sessions_a) | set(sessions_b))
    for e in entries:
        for policy in POLICIES:
            for seed in (seeds if policy in Q_POLICIES else [None]):
                q = quality(e, policy, seed)
                prep_s, prep_src = prepare_cost(e, policy, seed)
                size, gz = disk(e, policy, seed)
                cold = sess_stats(lambda s: a_task(s, e, policy, 'cold_med', seed))
                row = {'group': groups[tag(e)], 'entry': tag(e), 'policy': policy, 'seed': seed if seed is not None else '',
                       'A_cold_median_us': _us(cold[0]), 'A_cold_median_us_session_min': _us(cold[1]), 'A_cold_median_us_session_max': _us(cold[2]),
                       'A_cold_p95_us': _us(sess_stats(lambda s: a_task(s, e, policy, 'cold_p95', seed))[0]),
                       'A_warm_median_us': _us(sess_stats(lambda s: a_task(s, e, policy, 'warm_med', seed))[0]),
                       'A_warm_p95_of_batch_avg_us': _us(sess_stats(lambda s: a_task(s, e, policy, 'warm_p95', seed))[0]),
                       'A_states': sess_stats(lambda s: a_task(s, e, policy, 'states', seed))[0],
                       'A_fallback_states': sess_stats(lambda s: a_task(s, e, policy, 'fallback', seed))[0],
                       'B_first_episode_policy_ms': sess_stats(lambda s: b_task(s, e, policy, 'first_ms', seed))[0],
                       'B_steady_policy_us_per_episode': sess_stats(lambda s: b_task(s, e, policy, 'steady_us_episode', seed))[0],
                       'B_steady_policy_us_per_decision': sess_stats(lambda s: b_task(s, e, policy, 'steady_us_decision', seed))[0],
                       'B_decisions_per_episode': sess_stats(lambda s: b_task(s, e, policy, 'decisions', seed))[0],
                       'B_transition_us_per_episode': sess_stats(lambda s: b_task(s, e, policy, 'transition_us_episode', seed))[0],
                       **{f'B_cum_policy_s_N{n}': sess_stats(lambda s, n=n: b_task(s, e, policy, 'cum_s', seed, n))[0]
                          for n in levels if n <= episodes_b},
                       'load_s': sess_stats(lambda s: b_task(s, e, policy, 'load_s', seed))[0],
                       'rss_load_increment_mib': sess_stats(lambda s: b_task(s, e, policy, 'rss_load_inc', seed))[0],
                       'rss_serving_increment_mib': sess_stats(lambda s: b_task(s, e, policy, 'rss_serving_inc', seed))[0],
                       'peak_working_set_mib': sess_stats(lambda s: b_task(s, e, policy, 'peak', seed))[0],
                       'env_only_rss_mib': med([env_only[(s, e, 'env_only')]['rss_after_env_mib'] for s in SESSIONS if (s, e, 'env_only') in env_only]),
                       'artifact_bytes': size, 'artifact_gzip6_bytes': gz, 'T_prepare_s': prep_s, 'T_prepare_source': prep_src,
                       'return': q['return'], 'goal_probability': q['goal_probability'], 'expected_actions': q['expected_actions'],
                       'exact_fallback_fraction': q['fallback'],
                       'B_goal_rate_empirical': sess_stats(lambda s: b_task(s, e, policy, 'goal_rate', seed))[0]}
                results.append(row)
    _write_csv(out / 'BENCHMARK_RESULTS.csv', results)

    # ---- group summaries and Q-vs-baseline classification ------------------------------------------------------------------
    def group_mean(rows, field):
        by = defaultdict(list)
        for r in rows:
            if r[field] is not None and r[field] != '':
                by[r['entry']].append(r[field])
        return mean(mean(v) for v in by.values()) if by else None

    task_rows = [r for r in results if r['seed'] == '' or r['policy'] in Q_POLICIES]
    group_rows = []
    numeric = [k for k in results[0] if k not in ('group', 'entry', 'policy', 'seed', 'T_prepare_source')]
    for g in sorted(set(groups.values())):
        for policy in POLICIES:
            rows = [r for r in task_rows if r['group'] == g and r['policy'] == policy]
            group_rows.append({'group': g, 'policy': policy, 'tasks': len({r['entry'] for r in rows}),
                               **{k: group_mean(rows, k) for k in numeric}})

    metrics = {  # name -> (per session task value fn, noise multiplier: per decision or per episode)
        'A_cold_median': lambda s, e, p: a_task(s, e, p, 'cold_med'),
        'A_cold_p95': lambda s, e, p: a_task(s, e, p, 'cold_p95'),
        'A_warm_median_of_batch_avg': lambda s, e, p: a_task(s, e, p, 'warm_med'),
        'B_first_episode_policy': lambda s, e, p: b_task(s, e, p, 'first_ms'),
        'B_steady_policy_per_episode': lambda s, e, p: b_task(s, e, p, 'steady_us_episode'),
        'B_cumulative_policy_N1000_plus_load': lambda s, e, p: _plus(b_task(s, e, p, 'cum_s', None, episodes_b), b_task(s, e, p, 'load_s')),
    }
    unit_ns = {'A_cold_median': 1.0, 'A_cold_p95': 1.0, 'A_warm_median_of_batch_avg': 1.0, 'B_first_episode_policy': 1e6,
               'B_steady_policy_per_episode': 1e3, 'B_cumulative_policy_N1000_plus_load': 1e9}
    harness = {s: med([a_stat.get((s, e, 'harness_empty', None), {}).get('cold_med') for e in entries]) for s in sessions_a}
    q_decisions = {e: b_task(SESSIONS[0], e, 'q_orig', 'decisions') if SESSIONS else None for e in entries}
    comparisons = []
    for qp in Q_POLICIES:
        for x in BASELINES:
            for name, fn in metrics.items():
                ratio, diff, noise = defaultdict(dict), defaultdict(dict), defaultdict(dict)
                for s in SESSIONS:
                    for g in sorted(set(groups.values())):
                        members = [e for e in entries if groups[tag(e)] == g]
                        qv = [fn(s, e, qp) for e in members]
                        xv = [fn(s, e, x) for e in members]
                        if any(v is None for v in qv + xv) or not members:
                            continue
                        qm, xm = mean(qv), mean(xv)
                        ratio[s][g] = (xm / qm) if qm > 0 else math.inf
                        diff[s][g] = xm - qm
                        per = 1.0 if name.startswith('A_') else mean(q_decisions[e] or 1.0 for e in members)
                        noise[s][g] = rules['noise_multiplier'] * (harness.get(s) or 0.0) * per / unit_ns[name]
                verdict = classify(ratio, diff, noise, rules['speed_factor'], rules['min_groups'])
                all_ratios = [ratio[s][g] for s in ratio for g in ratio[s]]
                comparisons.append({'q_policy': qp, 'baseline': x, 'metric': name, **verdict,
                                    'ratio_baseline_over_q_median': med(all_ratios), 'ratio_min': min(all_ratios) if all_ratios else None,
                                    'ratio_max': max(all_ratios) if all_ratios else None,
                                    'ratio_by_session_group': {str(s): {str(g): ratio[s][g] for g in ratio[s]} for s in ratio}})

    # quality per group: Q (mean over seeds) vs baseline, win / tie / loss at tolerance
    tol = plan['tolerance']
    quality_cmp = []
    for x in ('maxprob_replan', 'dp_filtered_table', 'dp_full_deploy'):
        per_group = {}
        for g in sorted(set(groups.values())):
            members = [e for e in entries if groups[tag(e)] == g]
            if not members:
                continue
            dq = mean(quality(e, 'q_orig')['return'] - quality(e, x)['return'] for e in members)
            dg = mean(quality(e, 'q_orig')['goal_probability'] - quality(e, x)['goal_probability'] for e in members)
            per_group[g] = {'q_minus_baseline_return': dq, 'q_minus_baseline_goal_pp': 100 * dg,
                            'result': 'win' if dq > tol else 'tie' if dq >= -tol else 'loss'}
        counts = {k: sum(1 for v in per_group.values() if v['result'] == k) for k in ('win', 'tie', 'loss')}
        quality_cmp.append({'baseline': x, 'per_group': per_group, 'counts': counts,
                            'equivalent_by_registered_rule': counts['tie'] + counts['win'] == len(per_group),
                            'mean_q_minus_baseline_return': mean(v['q_minus_baseline_return'] for v in per_group.values()),
                            'mean_q_minus_baseline_goal_pp': mean(v['q_minus_baseline_goal_pp'] for v in per_group.values())})

    # break-even per task (Q per seed) at the registered N levels
    be_rows = []
    for e in entries:
        def cost(policy, seed=None):
            prep_s, _ = prepare_cost(e, policy, seed)
            load = med([b_task(s, e, policy, 'load_s', seed) for s in SESSIONS])
            cum = {n: med([b_task(s, e, policy, 'cum_s', seed, n) for s in SESSIONS]) for n in levels if n <= episodes_b}
            steady = med([b_task(s, e, policy, 'steady_us_episode', seed) for s in SESSIONS])
            if any(v is None for v in cum.values()) or steady is None:
                return {n: None for n in levels}, {}
            return total_cost(prep_s, load, cum, steady / 1e6, levels, episodes_b)
        for qp in Q_POLICIES:
            for seed in seeds:
                cq, ext = cost(qp, seed)
                for x in BASELINES:
                    cx, _ = cost(x)
                    be_rows.append({'group': groups[tag(e)], 'entry': tag(e), 'q_policy': qp, 'seed': seed, 'baseline': x,
                                    **{f'Q_total_s_N{n}': cq[n] for n in levels}, **{f'X_total_s_N{n}': cx[n] for n in levels},
                                    **{f'Q_cheaper_N{n}': v for n, v in break_even(cq, cx, levels).items()},
                                    'extrapolated_levels': [n for n, f in ext.items() if f]})
    _write_csv(out / 'BENCHMARK_BREAK_EVEN.csv', be_rows)
    be_summary = []
    for qp in Q_POLICIES:
        for x in BASELINES:
            rows = [r for r in be_rows if r['q_policy'] == qp and r['baseline'] == x]
            be_summary.append({'q_policy': qp, 'baseline': x, 'runs': len(rows),
                               **{f'Q_cheaper_runs_N{n}': sum(1 for r in rows if r[f'Q_cheaper_N{n}']) for n in levels}})

    # Q vs baseline rows appended to the group CSV (ratio = baseline / Q, session median)
    for c in comparisons:
        for g in sorted(set(groups.values())):
            vals = [c['ratio_by_session_group'][s].get(str(g)) for s in c['ratio_by_session_group']]
            vals = [v for v in vals if v is not None]
            group_rows.append({'group': g, 'policy': f"{c['q_policy']} vs {c['baseline']}", 'tasks': '',
                               'comparison_metric': c['metric'], 'speedup_baseline_over_q_session_median': med(vals),
                               'speedup_session_min': min(vals) if vals else None, 'speedup_session_max': max(vals) if vals else None,
                               'verdict_all_groups': c['verdict']})
    _write_csv(out / 'BENCHMARK_GROUP_SUMMARY.csv', group_rows)

    summary = {'plan_sha256': json.loads((out / 'run_manifest.json').read_text(encoding='utf-8'))['plan_sha256'],
               'sessions_a': sessions_a, 'sessions_b': sessions_b, 'harness_empty_cold_median_ns_by_session': harness,
               'consistency': {'A': a_checks, 'B': b_checks, 'simulator_goal_rate_vs_exact': sim_check},
               'speed': comparisons, 'quality': quality_cmp, 'break_even': be_summary}
    (out / 'BENCHMARK_SUMMARY.json').write_text(json.dumps(summary, indent=1, default=str), encoding='utf-8')
    print(json.dumps({'results_rows': len(results), 'comparisons': len(comparisons), 'A_checks': {k: v for k, v in a_checks.items() if k != 'units_not_complete'},
                      'B_checks': {k: v for k, v in b_checks.items() if k != 'units_not_complete'}, 'sim_max_abs_z': sim_check['max_abs_z'],
                      'incomplete_units': len(a_status) + len(b_status)}))


GZIP_CACHE = {}


def _us(ns):
    return None if ns is None else ns / 1e3


def _plus(a, b):
    return None if a is None or b is None else a + b


def _write_csv(path, rows):
    keys = []
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    with open(path, 'w', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=keys)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: ('' if r.get(k) is None else json.dumps(r[k]) if isinstance(r.get(k), (list, dict)) else r.get(k)) for k in keys})


if __name__ == '__main__':
    main(*sys.argv[1:3])
