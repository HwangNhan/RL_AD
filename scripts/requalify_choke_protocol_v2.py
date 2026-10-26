"""Re-qualify the exact tasks of a V2 protocol run with the current dependency slice.

Task ids, entries, targets and splits are never changed and no replacement is chosen. Each task is appended to a
JSONL as soon as it finishes. Test-task candidates and paths are not stored; only status, counts, gate booleans and
a digest are written, and the digest is not derived from candidate labels.
"""
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT))

from rladpath.env.attack_path_env import AttackPathEnv  # noqa: E402
from rladpath.evaluation import choke_point_ground_truth as gt  # noqa: E402
from rladpath.evaluation.choke_point_protocol import qualification  # noqa: E402
from scripts.generate_choke_point_ground_truth import load_model  # noqa: E402

OFFICIAL = {'max_states': 400000, 'max_seconds': 120.0, 'max_raw_paths': 400000}
STRUCTURE_KEYS = ('minimal_path_count', 'internal_route_family_count', 'internal_candidate_count',
                  'hard_positive_count', 'negative_count')


def requalify(models, task, split):
    if task['dataset_id'] not in models:
        models[task['dataset_id']] = load_model(ROOT / 'configs/datasets' / f"{task['dataset_id']}.yaml")
    config, graph, actions = models[task['dataset_id']]
    env = AttackPathEnv(graph, actions, task['entry'], task['target'], task['horizon'], task['goal_mode'],
                        action_model_version=config['action_model_version'])
    started = perf_counter()
    labelled = gt.label_task(env, **OFFICIAL)
    seconds = perf_counter() - started
    verdict = qualification(labelled)
    new = {k: verdict['structure'].get(k) for k in STRUCTURE_KEYS}
    old = {k: task['structure'].get(k) for k in STRUCTURE_KEYS}
    failed = sorted(k for k, ok in verdict['criteria'].items() if not ok)
    complete = labelled['ground_truth_status'] == 'complete'
    if not complete:
        outcome = 'inconclusive'
    elif failed:
        outcome = 'failed_gate'
    elif new != old:
        outcome = 'changed_structure'
    else:
        outcome = 'unchanged'
    digest = hashlib.sha256(json.dumps(sorted(json.dumps(p['dependency_steps'], sort_keys=True)
                                              for p in labelled['paths'])).encode()).hexdigest()
    return {'task_id': task['task_id'], 'split': split, 'dataset_id': task['dataset_id'], 'entry': task['entry'],
            'target': task['target'], 'seconds': round(seconds, 2), 'search_status': labelled['search_status'],
            'ground_truth_status': labelled['ground_truth_status'], 'replay_all_passed': labelled.get('replay_all_passed'),
            'old_structure': old, 'new_structure': new, 'failed_gates': failed, 'qualified': verdict['qualified'],
            'outcome': outcome, 'path_set_sha256': digest, 'candidate_labels_stored': split != 'test'}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--protocol-run', type=Path, required=True)
    parser.add_argument('--first-only', action='store_true')
    parser.add_argument('--out', type=Path)
    args = parser.parse_args(argv)
    protocol = json.loads((args.protocol_run / 'protocol.json').read_text(encoding='utf-8'))
    out = args.out or ROOT / 'outputs/choke_point_protocol_v2_requalification' / datetime.now(
        timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    out.mkdir(parents=True, exist_ok=True)
    models, rows = {}, []
    with (out / 'rows.jsonl').open('w', encoding='utf-8') as handle:
        for split in ('train', 'development', 'test'):
            for task in protocol[split + '_tasks']:
                row = requalify(models, task, split)
                rows.append(row)
                handle.write(json.dumps(row) + '\n')
                handle.flush()
                print({k: row[k] for k in ('task_id', 'split', 'seconds', 'outcome', 'failed_gates', 'new_structure')},
                      flush=True)
                if args.first_only:
                    return 0
    with (out / 'comparison_old_new.csv').open('w', newline='', encoding='utf-8') as handle:
        writer = csv.writer(handle)
        writer.writerow(['task_id', 'split', 'outcome', 'failed_gates'] + [f'old_{k}' for k in STRUCTURE_KEYS]
                        + [f'new_{k}' for k in STRUCTURE_KEYS])
        for r in rows:
            writer.writerow([r['task_id'], r['split'], r['outcome'], ';'.join(r['failed_gates'])]
                            + [r['old_structure'][k] for k in STRUCTURE_KEYS]
                            + [r['new_structure'][k] for k in STRUCTURE_KEYS])
    counts = {o: sum(r['outcome'] == o for r in rows)
              for o in ('unchanged', 'changed_structure', 'failed_gate', 'inconclusive')}
    summary = {'protocol_run': args.protocol_run.name, 'limits': OFFICIAL, 'task_count': len(rows),
               'outcome_counts': counts, 'all_tasks_pass_gates': all(r['qualified'] for r in rows),
               'slice_revision': 'dependency_slice (principal-field closure)', 'published': False,
               'test_candidate_labels_stored': False}
    (out / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(json.dumps(summary))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
