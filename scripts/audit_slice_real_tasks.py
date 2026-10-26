"""Compare sliced and full-graph ground truth on the real choke-point benchmark tasks.

Per task: reachability and canonical minimal-path set, slice versus the full action catalog (budgeted) and versus\nthe slice widened by random forward-reachable actions drawn from the real catalog. Counterfactual labels are\nnot computed here, so no test label is produced. Rows are appended to a JSONL as they finish. A full search that exhausts its budget is recorded as inconclusive, never as a pass.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import random
import sys
from time import perf_counter

import networkx as nx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT))

from rladpath.env.attack_path_env import AttackPathEnv  # noqa: E402
from rladpath.evaluation import choke_point_ground_truth as gt  # noqa: E402
from scripts.generate_choke_point_ground_truth import load_model  # noqa: E402


def path_set(result):
    return sorted(json.dumps(p['dependency_steps'], sort_keys=True) for p in result['paths'])


def forward_extras(graph, actions, env, outside):
    """Actions outside the slice whose principals are all reachable from the entry within the horizon."""
    forward = nx.DiGraph()
    forward.add_nodes_from(graph.nodes)
    for u, v, data in graph.edges(data=True):
        if data.get('relation') == 'MemberOf':
            forward.add_edge(u, v)
    for action in actions.values():
        for field in gt.PRINCIPAL_FIELDS:
            if action.get(field) in graph and action.get('target') in graph:
                forward.add_edge(action[field], action['target'])
    near = nx.single_source_shortest_path_length(forward, env.entry_node, cutoff=env.max_steps + 1)
    return sorted(aid for aid in outside
                  if all(actions[aid].get(f) in near for f in gt.PRINCIPAL_FIELDS if actions[aid].get(f) in graph))


def audit_task(config, graph, actions, task, limits, full_seconds, extras, rounds):
    env = AttackPathEnv(graph, actions, task['entry'], task['target'], task['horizon'], task['goal_mode'],
                        action_model_version=config['action_model_version'])
    started = perf_counter()
    sliced = gt.enumerate_minimal_paths(env, limits, use_slice=True)
    row = {'task_id': task['task_id'], 'dataset_id': task['dataset_id'], 'slice_status': sliced['status'],
           'slice_paths': len(sliced['paths']), 'slice_actions': sliced['slice_action_count'],
           'slice_seconds': round(perf_counter() - started, 2)}
    full = gt.enumerate_minimal_paths(env, {**limits, 'max_seconds': full_seconds}, use_slice=False)
    row.update(full_catalog_actions=full['slice_action_count'], full_status=full['status'],
               full_paths=len(full['paths']))
    inside = gt.dependency_slice(env.G, env.actions_dict, env.target_node, goal_mode=env.goal_mode)
    pool = forward_extras(graph, env.actions_dict, env, [a for a in env.actions_dict if a not in inside])
    row['forward_extra_pool'] = len(pool)
    controls = []
    for seed in range(rounds):
        rng = random.Random(f"{task['task_id']}:{seed}")
        chosen = rng.sample(pool, min(extras, len(pool)))
        wide = env.clone(actions_dict={**inside, **{a: env.actions_dict[a] for a in chosen}})
        result = gt.enumerate_minimal_paths(wide, limits, use_slice=False)
        done = result['status'] in ('complete_reachable', 'complete_unreachable')
        controls.append({'seed': seed, 'extra_actions': len(chosen), 'status': result['status'],
                         'paths_equal': done and path_set(result) == path_set(sliced) and result['status'] == sliced['status']})
    row['wide_controls'] = controls
    if full['status'] in ('complete_reachable', 'complete_unreachable') and sliced['status'] in (
            'complete_reachable', 'complete_unreachable'):
        row['verdict'] = 'exact_equal' if path_set(full) == path_set(sliced) and full['status'] == sliced['status'] else 'MISMATCH'
    elif any(c['status'] in ('complete_reachable', 'complete_unreachable') and not c['paths_equal'] for c in controls):
        row['verdict'] = 'MISMATCH'
    elif all(c['paths_equal'] for c in controls) and sliced['status'].startswith('complete'):
        row['verdict'] = 'full_inconclusive_wide_controls_equal'
    else:
        row['verdict'] = 'inconclusive'
    return row

def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--protocol-run', type=Path, required=True)
    parser.add_argument('--max-states', type=int, default=400000)
    parser.add_argument('--max-seconds', type=float, default=120.0)
    parser.add_argument('--full-seconds', type=float, default=30.0)
    parser.add_argument('--extras', type=int, default=400)
    parser.add_argument('--rounds', type=int, default=3)
    args = parser.parse_args(argv)
    limits = {'max_states': args.max_states, 'max_seconds': args.max_seconds, 'max_raw_paths': args.max_states}
    protocol = json.loads((args.protocol_run / 'protocol.json').read_text(encoding='utf-8'))
    out = ROOT / 'outputs/choke_point_slice_audit' / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    out.mkdir(parents=True)
    models, rows = {}, []
    with (out / 'rows.jsonl').open('w', encoding='utf-8') as handle:
        for split in ('train', 'development', 'test'):
            for task in protocol[split + '_tasks']:
                if task['dataset_id'] not in models:
                    models[task['dataset_id']] = load_model(ROOT / 'configs/datasets' / f"{task['dataset_id']}.yaml")
                row = {'split': split, **audit_task(*models[task['dataset_id']], task, limits, args.full_seconds, args.extras, args.rounds)}
                rows.append(row)
                handle.write(json.dumps(row) + '\n')
                handle.flush()
                print(row, flush=True)
    counts = {v: sum(r['verdict'] == v for r in rows) for v in ('exact_equal', 'full_inconclusive_wide_controls_equal', 'inconclusive', 'MISMATCH')}
    summary = {'protocol_run': args.protocol_run.name, 'limits': limits, 'verdict_counts': counts,
               'slice_revision': 'dependency_slice (principal-field closure)',
               'test_labels_stored': False,
               'claim': 'bounded equivalence evidence only; not a formal proof of slice completeness',
               'tasks': rows}
    (out / 'slice_audit.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(json.dumps(counts), out)
    return 1 if counts['MISMATCH'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
