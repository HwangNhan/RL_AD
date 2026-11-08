"""Builds the official result files of rl_final_completion_v1 from the finished rows. It reads rows and locked artifacts; it runs nothing else.

    python scripts/rl_final_completion_report.py

Aggregation, confidence interval and win rule are the locked ones (reward_grounded_v2_final_report.compare). A file is written only when its data exists.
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
OUT = ROOT / 'outputs/review3/rl_final_completion_v1'
ROWS = OUT / 'run_rows'
BUDGETS = ('1', '3', '5')
METHODS = {'q_learning': 'Q-learning C5', 'dijkstra': 'Dijkstra fewest hop', 'greedy': 'Topology Greedy'}
POLICY = [('return', 'Expected return', 'higher', 'exact evaluator'), ('p_goal', 'P(goal)', 'higher', 'exact evaluator; probability that this policy reaches the goal'), ('p_detected', 'P(detected)', 'lower', 'exact evaluator'), ('expected_actions', 'Expected actions', 'lower', 'exact evaluator')]
REMOVAL = [('delta_V', 'delta_V', 'higher', 'DP attacker value before minus after removing the edges'), ('delta_P_goal', 'delta_P_goal', 'higher', 'DP attacker P(goal) before minus after'), ('delta_P_detected', 'delta_P_detected', 'higher', 'DP attacker P(detected) after minus before'),
           ('coverage', 'DP occupancy share on removed edges', 'higher', 'Sum of the DP policy occupancy on the removed edges / total DP occupancy, before removal. Registered name: alternative-edge coverage. It does not count alternative routes'), ('unreachable', 'Share unreachable within H', 'higher', 'Finished search over legal actions finds no sequence to the goal within H')]
PERFORMANCE = [('load_or_planning_seconds', 'Load or planning time (s)', 'lower'), ('first_decision_seconds', 'First decision latency (s)', 'lower'), ('warm_decision_seconds', 'Warm decision latency (s)', 'lower'), ('model_file_bytes', 'Model file size (bytes)', 'lower'), ('incremental_ram_bytes', 'Incremental RAM, load or plan + first decision (bytes)', 'lower')]


def write_csv(name, rows):
    if not rows:
        return
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(OUT / name, 'w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=keys)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(v) if isinstance(v, (list, dict)) else v for k, v in row.items()})


def main():
    import yaml
    import reward_grounded_v2_final_report as R
    plan = yaml.safe_load((OUT / 'plan.yaml').read_text(encoding='utf-8'))
    groups = {str(g): [str(t) for t in tasks] for g, tasks in plan['tasks']['groups'].items()}
    manifests = list(plan['tasks']['manifests'] if 'manifests' in plan['tasks'] else plan['dataset_and_manifests']['manifests'])
    seeds = [str(s) for s in plan['tasks']['seeds']]
    group_of = {t: g for g, tasks in groups.items() for t in tasks}
    rows = {}
    for path in sorted(ROWS.glob('full_*.json')):
        row = json.loads(path.read_text(encoding='utf-8'))
        rows[(row['manifest_seed'], row['entry'])] = row
    expected_rows = plan['expected']['baseline_rows']
    complete = len(rows) == expected_rows
    with gzip.open(OUT / 'TRAINING_RUNS.jsonl.gz', 'wt', encoding='utf-8') as handle:
        for (m, t), row in sorted(rows.items()):
            for seed, r in sorted(row['seeds'].items(), key=lambda kv: int(kv[0])):
                handle.write(json.dumps({'run_id': r['run_id'], 'entry': t, 'group': group_of[t], 'dataset': 'registered slice (reward_grounded_v2_pilot.build_slice)', 'goal_mode': row['goal_mode'], 'manifest_seed': m, 'manifest_sha256': row['manifest_sha256'], 'seed': int(seed), 'config_sha256': row['config_sha256'], 'source_digest': row['source_digest'],
                                         'job_started_at': row['started_at'], 'job_finished_at': row['finished_at'], 'status': r['status'], 'episodes_run': r['training']['episodes_run'], 'environment_interactions': r['training']['environment_interactions'], 'q_updates': r['training']['total_q_updates'], 'q_sha256': r['q_sha256'],
                                         'training_seconds_with_recording': r['training']['seconds'], 'evaluation_seconds': r['evaluation_seconds'], **{k: r[k] for k in ('return', 'p_goal', 'p_detected', 'expected_actions', 'identity_error')}, 'dp_value': row['dp']['value'], 'dp_gap': row['dp']['value'] - r['return'], 'checkpoint_exact': r['checkpoint_exact'], 'top': r['top'], 'performance': r['performance'], 'errors': []}) + '\n')
    history = []
    for (m, t), row in sorted(rows.items()):
        for seed, r in row['seeds'].items():
            for h in r['history']:
                history.append({'kind': 'exploring_training_window', 'manifest': m, 'entry': t, 'seed': seed, 'episode': h['episode'], 'window_episodes': plan['history_window_episodes'], **{k: h[k] for k in ('mean_training_return', 'goal', 'detection', 'failure_steps', 'horizon', 'dead_end', 'steps', 'epsilon_next_episode', 'alpha_mean', 'alpha_min', 'alpha_max', 'states_seen', 'state_actions_tried', 'environment_steps_total')}})
            for c, values in r['checkpoint_exact'].items():
                history.append({'kind': 'greedy_policy_exact_checkpoint', 'manifest': m, 'entry': t, 'seed': seed, 'episode': int(c), 'exact_return': values['return'], 'exact_p_goal': values['p_goal'], 'exact_p_detected': values['p_detected']})
    write_csv('TRAINING_HISTORY.csv', history)

    def cell(m, t):
        row = rows[(m, t)]
        s = row['seeds']
        removal = row['removal']
        out = {'q_learning': {}, 'dijkstra': {}, 'greedy': {}}
        for key, *_ in POLICY:
            out['q_learning'][key] = st.mean(s[x][key] for x in seeds)
            out['dijkstra'][key], out['greedy'][key] = row['dijkstra'][key], row['greedy'][key]
        for key, *_ in PERFORMANCE:
            for method in METHODS:
                out[method][key] = st.mean(s[x]['performance'][method][key] for x in seeds)
        for k in BUDGETS:
            names = {'q_learning': [f'q_s{x}_k{k}' for x in seeds], 'dijkstra': [f'dijkstra_k{k}'], 'greedy': [f'greedy_k{k}']}
            for method, sets in names.items():
                for short, src in (('delta_V', 'delta_V'), ('delta_P_goal', 'delta_P_goal'), ('delta_P_detected', 'delta_P_detected'), ('coverage', 'alternative_edge_coverage')):
                    out[method][f'k{k}_{short}'] = st.mean(removal[n][src] for n in sets)
                out[method][f'k{k}_unreachable'] = st.mean(1.0 if removal[n]['reachability'] == 'unreachable' else 0.0 for n in sets)
                out[method][f'k{k}_dp_p_goal_zero'] = st.mean(1.0 if removal[n]['dp_policy_goal_probability_zero'] else 0.0 for n in sets)
                out[method][f'k{k}_inconclusive'] = sum(removal[n]['reachability'] == 'inconclusive' for n in sets)
        out['q_learning']['dp_gap'] = row['dp']['value'] - out['q_learning']['return']
        out['q_learning']['training_seconds_with_recording'] = st.mean(s[x]['training']['seconds'] for x in seeds)
        return out
    cells = {(m, t): cell(m, t) for (m, t) in rows}
    keys = [k for k in next(iter(cells.values()))['q_learning']] if cells else []
    full_design = complete

    def aggregated(method, key):
        return {g: st.mean(st.mean(cells[(m, t)][method][key] for t in tasks) for m in manifests) for g, tasks in groups.items()}

    def per_task(method, key):
        return {t: st.mean(cells[(m, t)][method][key] for m in manifests) for tasks in groups.values() for t in tasks}

    final, comparison, strengths, group_rows, choke = [], [], [], [], []
    if full_design:
        gv, tv = {}, {}
        for method in METHODS:
            for key in keys:
                if key in next(iter(cells.values()))[method]:
                    gv[(method, key)] = aggregated(method, key)
                    tv[(method, key)] = per_task(method, key)
        gv2 = {(('rl' if p == 'q_learning' else p), k): v for (p, k), v in gv.items()}
        tv2 = {(('rl' if p == 'q_learning' else p), k): v for (p, k), v in tv.items()}
        rows_spec = [(k, l, d, f'Policy metric. {n}', 'policy') for k, l, d, n in POLICY]
        rows_spec += [(f'k{b}_{k}', f'Top-{b}: {l}', d, n, 'removal_primary' if b == '3' else 'removal') for b in BUDGETS for k, l, d, n in REMOVAL]
        rows_spec += [(k, l, d, 'Measured in the same job and session; see MEASUREMENT_PROTOCOL.md', 'performance') for k, l, d in PERFORMANCE]
        for key, label, direction, note, family in rows_spec:
            means = {m: st.mean(gv[(m, key)].values()) for m in METHODS}
            final.append({'metric_key': key, 'metric': label, 'family': family, 'direction': direction, **{f'{m}_mean': means[m] for m in METHODS}, 'definition': note, 'runs_q': plan['expected']['q_runs'], 'rows_baseline': expected_rows, 'source': 'TRAINING_RUNS.jsonl.gz and run_rows'})
            for opp in ('dijkstra', 'greedy'):
                c = R.compare(groups, gv2, tv2, key, direction, opp)
                won = bool(c['rl_strength'])
                entry = {'metric_key': key, 'metric': label, 'family': family, 'direction': direction, 'q_learning': means['q_learning'], 'baseline': METHODS[opp], 'baseline_value': means[opp], 'difference_favoring_q': c['favour_rl_mean'], 'ci95_low': c['ci95'][0], 'ci95_high': c['ci95'][1], 'groups_w_t_l': c['groups_w_t_l'], 'tasks_w_t_l': c['tasks_w_t_l'], 'decision': 'Q_ADVANTAGE' if won else ('BASELINE_ADVANTAGE' if c['favour_rl_mean'] < -1e-9 and c['ci95'][1] < 0 and c['groups_w_t_l'][2] >= 6 else 'RULE_NOT_MET'), 'scope': 'fixed evaluation set already used: 41 entries, 3 manifests, seeds 101-105', 'source': 'FULL_COMPARISON.csv from TRAINING_RUNS.jsonl.gz'}
                comparison.append(entry)
                if won:
                    strengths.append(entry)
        final.append({'metric_key': 'dp_gap', 'metric': 'DP gap (DP value - Q return)', 'family': 'policy', 'direction': 'lower', 'q_learning_mean': st.mean(aggregated('q_learning', 'dp_gap').values()), 'definition': 'Same no-stop action set as Q. Dijkstra static abort has a stop option, so no gap is reported for it', 'source': 'TRAINING_RUNS.jsonl.gz'})
        final.append({'metric_key': 'training_seconds_with_recording', 'metric': 'Training time with history recording (s)', 'family': 'performance', 'direction': 'lower', 'q_learning_mean': st.mean(aggregated('q_learning', 'training_seconds_with_recording').values()), 'definition': 'Includes the cost of recording this history and 8 parallel workers. Not comparable with the registered measurement without recording', 'source': 'TRAINING_RUNS.jsonl.gz'})
        for g, tasks in groups.items():
            out = {'group': g, 'tasks': ' '.join(tasks)}
            for key in ('return', 'p_goal', 'p_detected', 'expected_actions', 'k3_delta_V', 'k3_delta_P_goal', 'k3_coverage', 'k3_unreachable'):
                for method in METHODS:
                    out[f'{method}_{key}'] = gv[(method, key)][g]
            group_rows.append(out)
    for (m, t), row in sorted(rows.items()):
        sets = {f'q_learning_seed{x}': f'q_s{x}' for x in seeds}
        sets.update({'dijkstra': 'dijkstra', 'greedy': 'greedy'})
        for label, prefix in sets.items():
            for b in BUDGETS:
                r = row['removal'][f'{prefix}_k{b}']
                choke.append({'manifest': m, 'entry': t, 'group': group_of[t], 'method_and_seed': label, 'budget_k': int(b), 'horizon': row['horizon'], 'removed_action_ids': ' '.join(r['removed']), 'delta_V': r['delta_V'], 'delta_P_goal': r['delta_P_goal'], 'delta_P_detected': r['delta_P_detected'], 'dp_occupancy_share_on_removed': r['alternative_edge_coverage'], 'dp_p_goal_after': r.get('dp_p_goal_after', ''), 'dp_policy_goal_probability_zero': r['dp_policy_goal_probability_zero'], 'reachability_within_h': r['reachability'], 'explored_states': r['reachability_explored'], 'reachability_reason': r['reachability_reason']})
    write_csv('CHOKE_RESULTS.csv', choke)
    write_csv('FINAL_METRICS.csv', final)
    write_csv('FULL_COMPARISON.csv', comparison)
    write_csv('RL_STRENGTHS.csv', strengths)
    write_csv('GROUP_SUMMARY.csv', group_rows)

    # Reproduction: the registered results against this run
    hist = {}
    with gzip.open(ROOT / 'outputs/reward_reference_v2_grounded/final_evaluation_v1/final_runs.jsonl.gz', 'rt', encoding='utf-8') as handle:
        for r in map(json.loads, handle):
            if r.get('kind') == 'hold':
                hist[(r['manifest_seed'], str(r['entry']))] = r
    same_sha = diff_sha = 0
    worst = {k: 0.0 for k in ('return', 'p_goal', 'p_detected', 'expected_actions')}
    worst_checkpoint, worst_top3, top3_differs = 0.0, 0.0, 0
    mismatch = []
    for key, row in rows.items():
        for seed, r in row['seeds'].items():
            old = hist[key]['seeds'][seed]
            if old['q_sha256'] == r['q_sha256']:
                same_sha += 1
            else:
                diff_sha += 1
                mismatch.append(r['run_id'])
            for k in worst:
                worst[k] = max(worst[k], abs(old[k] - r[k]))
            for c, v in r['checkpoint_exact'].items():
                worst_checkpoint = max(worst_checkpoint, abs(old['convergence']['exact_return_at'][c] - v['return']))
            top3_differs += old['top3'] != r['top']['3']['removed']
            old_rem = hist[key]['remediation'][f'rl_s{seed}']
            worst_top3 = max(worst_top3, abs(old_rem['delta_V'] - row['removal'][f'q_s{seed}_k3']['delta_V']))
    with open(ROOT / 'outputs/reward_reference_v2_grounded/baseline_alignment_v1/traditional_baseline_results.csv', encoding='utf-8', newline='') as handle:
        align = {(int(r['manifest_seed']), r['entry']): r for r in csv.DictReader(handle)}
    worst_base = {'dijkstra': 0.0, 'greedy': 0.0}
    for key, row in rows.items():
        old = align[key]
        worst_base['dijkstra'] = max(worst_base['dijkstra'], abs(float(old['dijkstra_hop_return']) - row['dijkstra']['return']))
        worst_base['greedy'] = max(worst_base['greedy'], abs(float(old['greedy_topo_return']) - row['greedy']['return']))
    q_runs = sum(len(r['seeds']) for r in rows.values())
    violations = [(k, n) for k, r in rows.items() for n, v in r['invariants'].items() if not v]
    inconclusive = sum(1 for r in rows.values() for v in r['removal'].values() if v['reachability'] == 'inconclusive')
    summary = {'complete': complete, 'rows': len(rows), 'expected_rows': expected_rows, 'q_runs': q_runs, 'expected_q_runs': plan['expected']['q_runs'], 'unique_run_ids': len({r['run_id'] for x in rows.values() for r in x['seeds'].values()}),
               'q_sha_same_as_registered': same_sha, 'q_sha_different': diff_sha, 'mismatched_runs': mismatch[:20], 'worst_abs_difference_q': worst, 'worst_abs_difference_checkpoint_return': worst_checkpoint, 'top3_lists_different': top3_differs, 'worst_abs_difference_top3_delta_V': worst_top3, 'worst_abs_difference_baseline_return': worst_base,
               'invariant_violations': violations, 'dijkstra_above_no_stop_dp_rows': sum(1 for r in rows.values() if r['dijkstra_above_no_stop_dp']), 'reachability_inconclusive': inconclusive, 'goal_scope': {'object_control_within_h_reachable': sum(r['goal_scope']['object_control_within_h'] == 'reachable' for r in rows.values()), 'controlled_member_within_h': {s: sum(r['goal_scope']['controlled_member_within_h'] == s for r in rows.values()) for s in ('reachable', 'unreachable', 'inconclusive')}},
               'unreachable_vs_dp_zero_disagreements': sum(1 for r in rows.values() for v in r['removal'].values() if v['dp_policy_goal_probability_zero'] and v['reachability'] == 'reachable'), 'unreachable_while_dp_reaches_goal_contradictions': sum(1 for r in rows.values() for v in r['removal'].values() if not v['dp_policy_goal_probability_zero'] and v['reachability'] == 'unreachable'), 'process_peak_mib_max': max((r['process_peak_mib'] for r in rows.values()), default=None), 'job_wall_seconds_sum': sum(r['wall_seconds'] for r in rows.values())}
    (OUT / 'reproduction_summary.json').write_text(json.dumps(summary, indent=1), encoding='utf-8')
    # The app serves these files only while they match this list. It is written last, and only for the complete design.
    if complete:
        names = ['plan.yaml', 'reproduction_summary.json', 'TRAINING_RUNS.jsonl.gz', 'TRAINING_HISTORY.csv', 'FINAL_METRICS.csv', 'GROUP_SUMMARY.csv', 'CHOKE_RESULTS.csv', 'RL_STRENGTHS.csv', 'FULL_COMPARISON.csv']
        records = {n: hashlib.sha256((OUT / n).read_bytes()).hexdigest() for n in names}
        (OUT / 'RESULTS_MANIFEST.json').write_text(json.dumps({'schema': 'rl-final-results-manifest-v1', 'run_kind': plan['run_kind'], 'win_rule': plan['win_rule'], 'scope': plan['tasks']['set_name'], 'plan_source_digest': plan['source_digest'], 'files': records}, indent=1), encoding='utf-8')
    print(json.dumps(summary, indent=1)[:2600])
    for e in strengths:
        print('WIN', e['metric'], '|', e['baseline'], round(e['difference_favoring_q'], 4), e['groups_w_t_l'])


if __name__ == '__main__':
    main()
