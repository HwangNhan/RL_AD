"""Builds the official goal-A files of proposal_alignment_final_v1 from the finished rows. Reads rows and locked artifacts; runs nothing.

    python scripts/proposal_alignment_report.py

Aggregation, confidence interval and win rule are the locked ones (reward_grounded_v2_final_report.compare), the same as for goal B.
A file is written only when its data exists. Goal-B numbers appear only as a labelled reference read from rl_final_completion_v1.
"""
import csv
import gzip
import hashlib
import json
from pathlib import Path
import statistics as st
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'scripts')]
import rl_final_completion_report as B  # noqa: E402  (metric lists and CSV writer only)

OUT = ROOT / 'outputs/review3/proposal_alignment_final_v1'
ROWS = OUT / 'run_rows'
BUDGETS, METHODS, POLICY, REMOVAL, PERFORMANCE = B.BUDGETS, B.METHODS, B.POLICY, B.REMOVAL, B.PERFORMANCE
SCOPE = 'goal A (DOMAIN_ADMIN_PRIVILEGE); fixed evaluation set already used: 41 entries, 3 manifests, seeds 101-105'


def write_csv(name, rows):
    if rows:
        B.OUT = OUT
        B.write_csv(name, rows)


def main():
    import yaml
    import reward_grounded_v2_final_report as R
    plan = yaml.safe_load((OUT / 'plan.yaml').read_text(encoding='utf-8'))
    groups = {str(g): [str(t) for t in tasks] for g, tasks in plan['tasks']['groups'].items()}
    manifests = list(plan['dataset_and_manifests']['manifests'])
    seeds = [str(s) for s in plan['tasks']['seeds']]
    group_of = {t: g for g, tasks in groups.items() for t in tasks}
    rows = {}
    for path in sorted(ROWS.glob('full_*.json')):
        if (ROWS / f'{path.stem}.sha256').read_text(encoding='utf-8') != hashlib.sha256(path.read_bytes()).hexdigest():
            raise SystemExit(f'refused: {path.name} differs from its .sha256 marker')
        row = json.loads(path.read_text(encoding='utf-8'))
        rows[(row['manifest_seed'], row['entry'])] = row
    expected_rows = plan['expected']['baseline_rows']
    valid = {k: r for k, r in rows.items() if r['status'] == 'complete'}
    statuses = {}
    for r in rows.values():
        statuses[r['status']] = statuses.get(r['status'], 0) + 1
    complete = len(rows) == expected_rows and len(valid) == expected_rows

    with gzip.open(OUT / 'RUNS.jsonl.gz', 'wt', encoding='utf-8') as handle:
        for (m, t), row in sorted(rows.items()):
            for seed, r in sorted(row['seeds'].items(), key=lambda kv: int(kv[0])):
                handle.write(json.dumps({'run_id': r['run_id'], 'entry': t, 'group': group_of[t], 'goal_mode': row['goal_mode'], 'goal_version': row['goal_version'], 'horizon': row['horizon'], 'd_star_a': row['d_star_a'],
                                         'dataset': 'registered slice (reward_grounded_v2_pilot.build_slice)', 'slice_actions': row['slice_actions'], 'manifest_seed': m, 'manifest_sha256': row['manifest_sha256'], 'seed': int(seed),
                                         'config_sha256': row['config_sha256'], 'source_digest': row['source_digest'], 'plan_sha256': row['plan_sha256'], 'job_started_at': row['started_at'], 'job_finished_at': row['finished_at'],
                                         'status': r['status'], 'episodes_run': r['training']['episodes_run'], 'environment_interactions': r['training']['environment_interactions'], 'q_updates': r['training']['total_q_updates'],
                                         'states_seen': r['training']['states_seen'], 'q_sha256': r['q_sha256'], 'training_seconds_with_recording': r['training']['seconds'], 'evaluation_seconds': r['evaluation_seconds'],
                                         **{k: r[k] for k in ('return', 'p_goal', 'p_detected', 'expected_actions', 'identity_error')}, 'dp_value': row['dp']['value'], 'dp_gap': row['dp']['value'] - r['return'],
                                         'checkpoint_exact': r['checkpoint_exact'], 'top': r['top'], 'performance': r['performance'], 'errors': None}) + '\n')
    history = []
    for (m, t), row in sorted(valid.items()):
        for seed, r in row['seeds'].items():
            for h in r['history']:
                history.append({'kind': 'exploring_training_window', 'manifest': m, 'entry': t, 'seed': seed, 'episode': h['episode'], 'window_episodes': plan['history_window_episodes'],
                                **{k: h[k] for k in ('mean_training_return', 'goal', 'detection', 'failure_steps', 'horizon', 'dead_end', 'steps', 'epsilon_next_episode', 'alpha_mean', 'alpha_min', 'alpha_max', 'states_seen', 'state_actions_tried', 'environment_steps_total')}})
            for c, values in r['checkpoint_exact'].items():
                history.append({'kind': 'greedy_policy_exact_checkpoint', 'manifest': m, 'entry': t, 'seed': seed, 'episode': int(c), 'exact_return': values['return'], 'exact_p_goal': values['p_goal'], 'exact_p_detected': values['p_detected']})
    write_csv('TRAINING_HISTORY.csv', history)

    def cell(m, t):
        row = valid[(m, t)]
        s, removal = row['seeds'], row['removal']
        out = {'q_learning': {}, 'dijkstra': {}, 'greedy': {}}
        for key, *_ in POLICY:
            out['q_learning'][key] = st.mean(s[x][key] for x in seeds)
            out['dijkstra'][key], out['greedy'][key] = row['dijkstra'][key], row['greedy'][key]
        for key, *_ in PERFORMANCE:
            for method in METHODS:
                vals = [s[x]['performance'][method][key] for x in seeds if s[x]['performance'][method][key] is not None]
                out[method][key] = st.mean(vals) if vals else 0.0
        for k in BUDGETS:
            names = {'q_learning': [f'q_s{x}_k{k}' for x in seeds], 'dijkstra': [f'dijkstra_k{k}'], 'greedy': [f'greedy_k{k}']}
            for method, sets in names.items():
                for short, src in (('delta_V', 'delta_V'), ('delta_P_goal', 'delta_P_goal'), ('delta_P_detected', 'delta_P_detected'), ('coverage', 'alternative_edge_coverage')):
                    out[method][f'k{k}_{short}'] = st.mean(removal[n][src] for n in sets)
                out[method][f'k{k}_unreachable'] = st.mean(1.0 if removal[n]['reachability'] == 'unreachable' else 0.0 for n in sets)
        out['q_learning']['dp_gap'] = row['dp']['value'] - out['q_learning']['return']
        out['q_learning']['training_seconds_with_recording'] = st.mean(s[x]['training']['seconds'] for x in seeds)
        return out

    final, comparison, strengths, group_rows, choke = [], [], [], [], []
    if complete:
        cells = {k: cell(*k) for k in valid}
        keys = list(next(iter(cells.values()))['q_learning'])
        aggregated = lambda method, key: {g: st.mean(st.mean(cells[(m, t)][method][key] for t in tasks) for m in manifests) for g, tasks in groups.items()}  # noqa: E731
        per_task = lambda method, key: {t: st.mean(cells[(m, t)][method][key] for m in manifests) for tasks in groups.values() for t in tasks}  # noqa: E731
        gv, tv = {}, {}
        for method in METHODS:
            for key in keys:
                if key in next(iter(cells.values()))[method]:
                    gv[(method, key)], tv[(method, key)] = aggregated(method, key), per_task(method, key)
        gv2 = {(('rl' if p == 'q_learning' else p), k): v for (p, k), v in gv.items()}
        tv2 = {(('rl' if p == 'q_learning' else p), k): v for (p, k), v in tv.items()}
        spec = [(k, l, d, f'Policy metric. {n}', 'policy') for k, l, d, n in POLICY]
        spec += [(f'k{b}_{k}', f'Top-{b}: {l}', d, n, 'removal_primary' if b == '3' else 'removal') for b in BUDGETS for k, l, d, n in REMOVAL]
        spec += [(k, l, d, 'Measured in the same job under 8 concurrent workers; see MEASUREMENT_PROTOCOL.md of rl_final_completion_v1', 'performance') for k, l, d in PERFORMANCE]
        for key, label, direction, note, family in spec:
            means = {m: st.mean(gv[(m, key)].values()) for m in METHODS}
            final.append({'metric_key': key, 'metric': label, 'family': family, 'direction': direction, **{f'{m}_mean': means[m] for m in METHODS}, 'definition': note, 'goal_mode': plan['goal_semantics']['goal_mode'],
                          'runs_q': plan['expected']['q_runs'], 'rows_baseline': expected_rows, 'source': 'RUNS.jsonl.gz'})
            for opp in ('dijkstra', 'greedy'):
                c = R.compare(groups, gv2, tv2, key, direction, opp)
                entry = {'metric_key': key, 'metric': label, 'family': family, 'direction': direction, 'q_learning': means['q_learning'], 'baseline': METHODS[opp], 'baseline_value': means[opp],
                         'difference_favoring_q': c['favour_rl_mean'], 'ci95_low': c['ci95'][0], 'ci95_high': c['ci95'][1], 'groups_w_t_l': c['groups_w_t_l'], 'tasks_w_t_l': c['tasks_w_t_l'],
                         'decision': 'Q_ADVANTAGE' if c['rl_strength'] else ('BASELINE_ADVANTAGE' if c['favour_rl_mean'] < -1e-9 and c['ci95'][1] < 0 and c['groups_w_t_l'][2] >= 6 else 'RULE_NOT_MET'), 'scope': SCOPE, 'source': 'FULL_COMPARISON_GOAL_A.csv from RUNS.jsonl.gz'}
                comparison.append(entry)
                if c['rl_strength']:
                    strengths.append(entry)
        final.append({'metric_key': 'dp_gap', 'metric': 'DP gap (DP value - Q return)', 'family': 'policy', 'direction': 'lower', 'q_learning_mean': st.mean(aggregated('q_learning', 'dp_gap').values()),
                      'definition': 'Same no-stop action set as Q. Dijkstra stops at a failure (static abort), so it is not compared with DP this way', 'goal_mode': plan['goal_semantics']['goal_mode'], 'source': 'RUNS.jsonl.gz'})
        final.append({'metric_key': 'training_seconds_with_recording', 'metric': 'Training time with history recording, 8 concurrent workers (s)', 'family': 'performance', 'direction': 'lower',
                      'q_learning_mean': st.mean(aggregated('q_learning', 'training_seconds_with_recording').values()), 'definition': 'Wall time of train_q_learning through HistoryView in one worker', 'goal_mode': plan['goal_semantics']['goal_mode'], 'source': 'RUNS.jsonl.gz'})
        for g, tasks in groups.items():
            out = {'group': g, 'tasks': ' '.join(tasks)}
            for key in ('return', 'p_goal', 'p_detected', 'expected_actions', 'k3_delta_V', 'k3_delta_P_goal', 'k3_coverage', 'k3_unreachable'):
                for method in METHODS:
                    out[f'{method}_{key}'] = gv[(method, key)][g]
            group_rows.append(out)
    for (m, t), row in sorted(valid.items()):
        sets = {f'q_learning_seed{x}': f'q_s{x}' for x in seeds}
        sets.update({'dijkstra': 'dijkstra', 'greedy': 'greedy'})
        for label, prefix in sets.items():
            for b in BUDGETS:
                r = row['removal'][f'{prefix}_k{b}']
                padded = row['seeds'][label[-3:]]['top'][b]['padded'] if label.startswith('q_') else row[label]['top'][b]['padded']
                choke.append({'manifest': m, 'entry': t, 'group': group_of[t], 'goal_mode': row['goal_mode'], 'method_and_seed': label, 'budget_k': int(b), 'horizon': row['horizon'], 'removed_action_ids': ' '.join(r['removed']),
                              'padded': padded, 'delta_V': r['delta_V'], 'delta_P_goal': r['delta_P_goal'], 'delta_P_detected': r['delta_P_detected'], 'dp_occupancy_share_on_removed': r['alternative_edge_coverage'],
                              'reachability_within_h': r['reachability'], 'reachability_explored_states': r['reachability_explored'], 'dp_p_goal_after': r['dp_p_goal_after']})
    write_csv('CHOKE_RESULTS_GOAL_A.csv', choke)
    write_csv('FINAL_METRICS_GOAL_A.csv', final)
    write_csv('FULL_COMPARISON_GOAL_A.csv', comparison)
    write_csv('RL_STRENGTHS_GOAL_A.csv', strengths)
    write_csv('GROUP_SUMMARY.csv', group_rows)

    q_runs = sum(len(r['seeds']) for r in valid.values())
    idle = {}
    for path in sorted(ROWS.glob('idle_*.json')):
        r = json.loads(path.read_text(encoding='utf-8'))
        full = rows.get((r['manifest_seed'], r['entry']))
        s = r['seeds']['101']
        idle[f"{r['manifest_seed']}_{r['entry']}"] = {'q_sha_same_as_full_run': bool(full) and full['seeds']['101']['q_sha256'] == s['q_sha256'], 'performance': s['performance'], 'training_seconds_one_worker': s['training']['seconds']}
    idle_summary = None
    if idle:
        idle_summary = {'runs': len(idle), 'q_sha_same_as_full_run': sum(v['q_sha_same_as_full_run'] for v in idle.values()),
                        'mean': {m: {k: st.mean(v['performance'][m][k] for v in idle.values() if v['performance'][m][k] is not None) for k, *_ in PERFORMANCE} for m in METHODS},
                        'training_seconds_one_worker_mean': st.mean(v['training_seconds_one_worker'] for v in idle.values())}
    summary = {'goal_mode': plan['goal_semantics']['goal_mode'], 'run_kind': plan['run_kind'], 'complete': complete, 'rows': len(rows), 'valid_rows': len(valid), 'row_statuses': statuses, 'expected_rows': expected_rows,
               'q_runs': q_runs, 'expected_q_runs': plan['expected']['q_runs'], 'unique_run_ids': len({r['run_id'] for x in valid.values() for r in x['seeds'].values()}),
               'task_status_in_plan': plan['tasks']['task_status'], 'horizons': sorted({r['horizon'] for r in valid.values()}),
               'invariant_violations': [(list(k), n) for k, r in valid.items() for n, v in r['invariants'].items() if not v], 'non_finite_rows': [list(k) for k, r in valid.items() if not r['finite']],
               'dijkstra_above_no_stop_dp_rows': sum(1 for r in valid.values() if r['dijkstra_above_no_stop_dp']),
               'reachability_inconclusive': sum(1 for r in valid.values() for v in r['removal'].values() if v['reachability'] == 'inconclusive'),
               'goal_scope': {'goal_a_within_h': {s: sum(1 for r in valid.values() if r['goal_scope']['domain_admin_privilege_within_h'] == s) for s in ('reachable', 'unreachable', 'inconclusive')},
                              'goal_b_within_h_a': {s: sum(1 for r in valid.values() if r['goal_scope']['object_control_within_h'] == s) for s in ('reachable', 'unreachable', 'inconclusive')}},
               'padded_choke_sets': sum(1 for r in valid.values() for s in r['seeds'].values() for b in s['top'].values() if b['padded']) + sum(1 for r in valid.values() for m in ('dijkstra', 'greedy') for b in r[m]['top'].values() if b['padded']),
               'timing_seconds_sum': {k: sum(r['timing'].get(k, 0.0) for r in valid.values()) for k in ('train_seconds', 'checkpoint_evaluation_seconds', 'baseline_seconds', 'remediation_seconds')},
               'job_wall_seconds_sum': sum(r['wall_seconds'] for r in valid.values()), 'process_peak_mib_max': max((r['process_peak_mib'] for r in valid.values()), default=None),
               'idle_latency': idle_summary, 'decisions': {d: sum(1 for c in comparison if c['decision'] == d) for d in ('Q_ADVANTAGE', 'RULE_NOT_MET', 'BASELINE_ADVANTAGE')}}
    (OUT / 'run_summary.json').write_text(json.dumps(summary, indent=1), encoding='utf-8')
    if complete:
        names = ['plan.yaml', 'run_summary.json', 'RUNS.jsonl.gz', 'TRAINING_HISTORY.csv', 'FINAL_METRICS_GOAL_A.csv', 'GROUP_SUMMARY.csv', 'CHOKE_RESULTS_GOAL_A.csv', 'RL_STRENGTHS_GOAL_A.csv', 'FULL_COMPARISON_GOAL_A.csv']
        (OUT / 'RESULTS_MANIFEST.json').write_text(json.dumps({'schema': 'proposal-alignment-results-manifest-v1', 'goal_mode': plan['goal_semantics']['goal_mode'], 'goal_meaning': plan['goal_semantics']['meaning'],
                                                               'run_kind': plan['run_kind'], 'win_rule': plan['win_rule'], 'scope': SCOPE, 'plan_source_digest': plan['source_digest'],
                                                               'files': {n: hashlib.sha256((OUT / n).read_bytes()).hexdigest() for n in names}}, indent=1), encoding='utf-8')
    print(json.dumps({k: v for k, v in summary.items() if k != 'task_status_in_plan'}, indent=1, default=str)[:3000])
    for e in strengths:
        print('WIN', e['metric'], '|', e['baseline'], round(e['difference_favoring_q'], 4), e['groups_w_t_l'])


if __name__ == '__main__':
    main()
