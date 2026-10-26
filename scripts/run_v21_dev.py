"""V2.1 development phase: generate the locked development graphs and audit every one with the adaptive gate.

Reads configs/v2_1_generation_plan.yaml (verified before every seed). Generates ONLY the development seeds, in order,
none skipped. No Q-learning, no risk-table change, no holdout, no official run. Raw JSON and generator receipts are kept
under outputs/v2_1/dev/seed<seed>/.
"""
import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'src'), str(ROOT / 'scripts')]

from audit_adsynth_source import DEFAULT_SOURCE  # noqa: E402
from generate_adsynth_candidate import generate, source_fingerprint  # noqa: E402
from rladpath.env.attack_path_env import AttackPathEnv  # noqa: E402
from rladpath.evaluation import choke_point_ground_truth as gt  # noqa: E402
from rladpath.evaluation.adsynth_discovery import scheduled_pairs  # noqa: E402
from rladpath.evaluation.choke_point_targets import entry_eligibility, target_eligibility  # noqa: E402
from rladpath.experiment_v2 import adaptive_gate as gate, v21_plan  # noqa: E402
from rladpath.experiment_v2.data import load_model, prepare_snapshot  # noqa: E402
from rladpath.experiment_v2.online import merged_table  # noqa: E402
from rladpath.experiment_v2.tasks import GOAL_MODES, branching_points, route_groups, target_pool, task_id  # noqa: E402

OUT = ROOT / 'outputs/v2_1/dev'
PRIMARY_NEEDED = 12  # 8 train + 4 development entry-disjoint primary tasks, as in the earlier plan
CSV_FIELDS = ('graph_seed', 'goal_mode', 'entry_name', 'target_name', 'decision', *gate.AUDIT_FIELDS[4:])


def structure(graph, sliced, task, limits):
    plain = AttackPathEnv(graph, sliced, task['entry'], task['target'], task['horizon'], task['goal_mode'],
                          action_model_version='a3-capabilities-v2')
    if plain.is_goal(plain.initial_state()):
        return {'decision': 'rejected_entry_at_goal'}
    result = gt.enumerate_minimal_paths(plain, limits)
    row = {'enumeration_status': result['status'], 'minimal_paths': len(result['paths'])}
    if result['status'] != 'complete_reachable':
        return {**row, 'decision': 'rejected_' + result['status']}
    groups = route_groups(result['paths'], task['target'])
    row.update(route_groups=len(groups), branching_states=len(branching_points(plain, result['paths'])))
    if len(groups) < gate.MIN_ROUTE_GROUPS:
        return {**row, 'decision': 'rejected_single_route_group'}
    if not row['branching_states']:
        return {**row, 'decision': 'rejected_no_shared_branching_state'}
    return {**row, 'decision': 'structure_ok'}


def audit_graph(seed, graph, actions, highvalue, cfg, table, budget_seconds, horizon):
    meta = {n: target_eligibility(n, d, highvalue.get(n, False)) for n, d in graph.nodes(data=True)}
    names = {n: d.get('name') for n, d in graph.nodes(data=True)}
    limits = {'max_states': cfg['tasks']['screen_max_states'], 'max_seconds': cfg['tasks']['screen_pair_seconds'],
              'max_raw_paths': cfg['tasks']['screen_max_states']}
    rows, per_mode = [], {}
    for mode in GOAL_MODES:
        targets = target_pool(graph, actions, meta, mode)
        pairs, scheduling = scheduled_pairs(graph, actions, targets, [], seed=cfg['tasks']['selection_seed'],
                                            max_pairs=cfg['tasks']['max_pairs'], min_distance=1, max_distance=horizon)
        started, examined = perf_counter(), 0
        for entry, target, tier, distance in pairs:
            if perf_counter() - started > budget_seconds:
                break
            if not entry_eligibility(graph, entry, highvalue.get(entry, False), target)['eligible']:
                continue
            examined += 1
            task = {'entry': entry, 'target': target, 'horizon': horizon, 'goal_mode': mode,
                    'task_id': task_id(f'v21_dev_{seed}', entry, target, horizon, mode)}
            base = {'graph_seed': seed, 'goal_mode': mode, 'entry_name': names[entry], 'target_name': names[target],
                    'dataset_id': f'v21_dev_{seed}', 'entry': entry, 'target': target, 'task_id': task['task_id']}
            sliced = gt.dependency_slice(graph, actions, target, mode)
            pre = structure(graph, sliced, task, limits)
            if pre['decision'] != 'structure_ok':
                rows.append({**base, **pre, 'eligible_primary': False, 'eligible_secondary': False,
                             'rejection_reason': pre['decision']})
                continue
            try:
                audit = gate.evaluate_task(cfg, table, graph, actions, task, base['dataset_id'])
            except ValueError as error:  # missing risk row for an action type in the slice
                rows.append({**base, **pre, 'decision': 'rejected_missing_action_type', 'eligible_primary': False,
                             'eligible_secondary': False, 'rejection_reason': str(error)[:200]})
                continue
            rows.append({**base, **audit, 'decision': 'gate_evaluated'})
        per_mode[mode] = {'targets': len(targets), 'pairs_scheduled': len(pairs), 'pairs_examined': examined,
                          'seconds': perf_counter() - started, 'budget_exhausted': perf_counter() - started > budget_seconds}
    return rows, per_mode


def summarize(rows):
    def entry_disjoint(selected):
        used, out = set(), []
        for r in selected:
            if r['entry'] not in used:
                used.add(r['entry'])
                out.append(r)
        return out

    gated = [r for r in rows if r['decision'] == 'gate_evaluated']
    primary = [r for r in rows if r.get('eligible_primary')]
    secondary = [r for r in rows if r.get('eligible_secondary')]
    return {'pairs_examined': len(rows),
            'multi_route_tasks': sum(1 for r in rows if (r.get('route_groups') or 0) >= gate.MIN_ROUTE_GROUPS),
            'shared_branching_tasks': sum(1 for r in rows if (r.get('branching_states') or 0) >= 1 and (r.get('route_groups') or 0) >= 2),
            'tasks_with_policy_switch': sum(1 for r in gated if (r.get('policy_switch_states') or 0) > 0),
            'primary_eligible': len(primary), 'primary_entry_disjoint': len(entry_disjoint(primary)),
            'secondary_eligible': len(secondary), 'secondary_entry_disjoint': len(entry_disjoint(secondary)),
            'max_adaptive_value_gap': max((r['adaptive_value_gap'] for r in gated if r.get('adaptive_value_gap') is not None), default=None)}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--budget-seconds', type=float, default=150.0, help='per graph and goal mode')
    parser.add_argument('--seeds', type=int, nargs='*', help='subset of the locked development seeds (plan order is kept)')
    args = parser.parse_args(argv)
    plan = v21_plan.load_plan()
    fingerprint = source_fingerprint(DEFAULT_SOURCE)
    cfg, table = merged_table()
    preset = DEFAULT_SOURCE / 'adsynth/experiment_params/vul_1k.json'
    horizon = cfg['tasks']['horizon']
    run_dir = OUT / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    run_dir.mkdir(parents=True)
    graphs, all_rows = [], []
    for seed in plan['development_seeds']:
        if args.seeds and seed not in args.seeds:
            continue
        v21_plan.verify_plan(adsynth_fingerprint=fingerprint, seed=seed, phase='development')
        seed_dir = ROOT / 'outputs/v2_1/graphs' / f'seed{seed}'
        receipt_path = seed_dir / f'generation_receipt_seed{seed}.json'
        if receipt_path.is_file():
            receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
        else:
            receipt = generate(DEFAULT_SOURCE, preset, seed, seed_dir)
        info = prepare_snapshot(seed_dir / 'source' / receipt['raw_json'], f'v21_dev_{seed}', seed_dir)
        graph, actions, highvalue = load_model(info)
        started = perf_counter()
        rows, per_mode = audit_graph(seed, graph, actions, highvalue, cfg, table, args.budget_seconds, horizon)
        summary = summarize(rows)
        graphs.append({'seed': seed, 'nodes': graph.number_of_nodes(), 'edges': graph.number_of_edges(), 'actions': len(actions),
                       'raw_json_sha256': receipt['raw_json_sha256'], 'zip_sha256': info['zip_sha256'],
                       'goal_modes': per_mode, 'summary': summary, 'audit_seconds': perf_counter() - started})
        all_rows += rows
        print(seed, graphs[-1]['nodes'], graphs[-1]['edges'], graphs[-1]['actions'], summary, flush=True)
        (run_dir / 'adaptive_gate_audit.json').write_text(json.dumps(
            {'plan_sha256': plan['plan_sha256'], 'gate': gate.GATE_PARAMETERS, 'graphs': graphs, 'rows': all_rows},
            indent=1, default=str), encoding='utf-8')
    with open(run_dir / 'adaptive_gate_audit.csv', 'w', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(CSV_FIELDS), extrasaction='ignore')
        writer.writeheader()
        writer.writerows(all_rows)
    total = summarize(all_rows)
    if total['primary_entry_disjoint'] >= PRIMARY_NEEDED:
        status = 'enough_primary_tasks'
    elif total['primary_eligible'] == 0 and total['secondary_eligible'] > 0:
        status = 'only_secondary_failure_recovery_tasks'
    else:
        status = 'insufficient_adaptive_tasks'
    (run_dir / 'conclusion.json').write_text(json.dumps({'status': status, 'primary_needed': PRIMARY_NEEDED, 'totals': total},
                                                        indent=1), encoding='utf-8')
    print(status, total, run_dir)


if __name__ == '__main__':
    main()
