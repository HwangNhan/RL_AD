"""Build choke_point_benchmark_v2: non-degenerate ADSynth tasks qualified by structure only.

train/development come from one canonical ADSynth graph, test from the other (holdout graph).
No Q-learning, BFS or Dijkstra output is used to choose tasks. Test labels are computed in memory
only to check structural criteria; the artifact stores structural counts for test tasks, never labels.
"""
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
from time import perf_counter

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT))

from rladpath.env.attack_path_env import AttackPathEnv  # noqa: E402
from rladpath.evaluation import choke_point_ground_truth as gt  # noqa: E402
from rladpath.evaluation.adsynth_discovery import scheduled_pairs, stable_digest  # noqa: E402
from rladpath.data.loader import load_dataset  # noqa: E402
from rladpath.evaluation.choke_point_protocol import PRIMARY_K, qualification, select_entry_disjoint  # noqa: E402
from rladpath.evaluation.choke_point_targets import (entry_eligibility, target_eligibility,  # noqa: E402
                                                     validate_task_semantics)
from rladpath.paths import source_fingerprint  # noqa: E402
from scripts.generate_choke_point_ground_truth import load_model  # noqa: E402

PROTOCOL_VERSION = 'choke_point_benchmark_v2'
TRAIN_DEV_DATASET = 'UP_efa823a54f6f4e44'
TEST_DATASET = 'UP_8124cd85d630496b'
CONTRACT = ROOT / 'configs/evaluation/choke_point_ground_truth_contract.yaml'
CONFIG = ROOT / 'configs/evaluation/adsynth_choke_point_protocol_v2.yaml'
BASE = ROOT / 'outputs/choke_point_protocol_v2'
SCREEN = {'max_states': 30000, 'max_seconds': 5.0, 'max_raw_paths': 30000}
OFFICIAL = {'max_states': 400000, 'max_seconds': 120.0, 'max_raw_paths': 400000}
SPLITS = {'train': 8, 'development': 4}


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def task_id(dataset, entry, target, horizon):
    return 'cpv2_' + stable_digest({'dataset': dataset, 'entry': entry, 'target': target, 'horizon': horizon})[:16]


def screen_graph(config_path, args, wanted, counters, log, existing_pool=(), fixed_pairs=None):
    """Screen scheduled pairs until `wanted` entry-disjoint, target-diverse tasks can be picked.

    The stop rule is feasibility of the locked selection over `existing_pool` plus this graph, not a
    fixed pool size: a pool of qualified tasks that all share one entry cannot satisfy it.
    `fixed_pairs` re-qualifies given (entry, target) pairs instead of scheduling new ones.
    """
    config, graph, actions = load_model(config_path)
    dataset_id = config['dataset_id']
    highvalue = source_highvalue_map(config)
    acted_on = {a['target'] for a in actions.values()}
    target_meta = {n: target_eligibility(n, d, highvalue.get(n, False)) for n, d in graph.nodes(data=True)}
    targets = sorted(n for n, m in target_meta.items() if m['eligible'] and n in acted_on)
    if fixed_pairs is None:
        pairs, scheduling = scheduled_pairs(graph, actions, targets, [], seed=args.seed,
                                            max_pairs=args.max_pairs, min_distance=1, max_distance=args.horizon)
    else:
        pairs, scheduling = [(e, t, 'fixed', 0) for e, t in fixed_pairs if t in targets], {'fixed_pairs': len(fixed_pairs)}
    names = {n: d.get('name') for n, d in graph.nodes(data=True)}
    qualified, started, taken = [], perf_counter(), set()
    scheduling = {**scheduling, 'eligible_targets': len(targets),
                  'target_classes': {c: sum(target_meta[t]['target_security_class'] == c for t in targets)
                                     for c in ('tier0_group', 'high_privilege_group', 'domain_object',
                                               'source_highvalue_object')}}
    for index, (entry, target, tier, distance) in enumerate(pairs, 1):
        if perf_counter() - started > args.screen_seconds:
            break
        if (qualified or existing_pool) and select_entry_disjoint(
                [*existing_pool, *qualified], wanted, args.seed) is not None:
            break
        if entry in taken:
            continue  # an entry can fill only one slot, so further pairs of this entry cannot be selected
        meta = entry_eligibility(graph, entry, highvalue.get(entry, False), target)
        if not meta['eligible']:
            counters['pairs_rejected_entry_gate'] = counters.get('pairs_rejected_entry_gate', 0) + 1
            continue
        env = AttackPathEnv(graph, actions, entry, target, args.horizon, 'OBJECT_CONTROL',
                            action_model_version=config['action_model_version'])
        if env.is_goal(env.initial_state()):
            counters['pairs_rejected_entry_gate'] = counters.get('pairs_rejected_entry_gate', 0) + 1
            continue
        counters['pairs_screened'] += 1
        quick = gt.enumerate_minimal_paths(env, SCREEN)
        row = {'dataset_id': dataset_id, 'sequence': index, 'entry': entry, 'target': target,
               'estimated_distance': distance, 'screen_status': quick['status'],
               'minimal_paths': len(quick['paths']), 'decision': 'rejected_single_or_no_path'}
        if quick['status'] != 'complete_reachable' or len(quick['paths']) < 2:
            if quick['status'].startswith('inconclusive'):
                row['decision'] = 'rejected_screen_inconclusive'
            log.append(row)
            continue
        labelled = gt.label_task(env, **SCREEN)
        result = qualification(labelled)
        row['decision'] = 'qualified_screen' if result['qualified'] else 'rejected_structure'
        row['failed_criteria'] = ';'.join(k for k, v in result['criteria'].items() if not v)
        log.append(row)
        if not result['qualified']:
            continue
        final = gt.label_task(env, **OFFICIAL)
        final_q = qualification(final)
        if not final_q['qualified']:
            row['decision'] = 'rejected_official_limits'
            continue
        row['decision'] = 'qualified'
        taken.add(entry)
        tmeta = target_meta[target]
        qualified.append({'dataset_id': dataset_id, 'entry': entry, 'target': target, 'entry_name': names[entry],
                          'target_name': names[target], 'target_tier': tier, 'estimated_action_distance': distance,
                          'target_security_class': tmeta['target_security_class'],
                          'target_eligibility_reason': tmeta['target_eligibility_reason'],
                          'target_sid': tmeta['target_sid'],
                          'source_highvalue_property': tmeta['source_highvalue_property'],
                          'entry_security_class': meta['entry_security_class'],
                          'entry_eligibility_reason': meta['entry_reason'],
                          'entry_source_highvalue_property': meta['entry_source_highvalue_property'],
                          'goal_mode': 'OBJECT_CONTROL', 'horizon': args.horizon, 'label': final,
                          'qualification': final_q,
                          'task_id': task_id(dataset_id, entry, target, args.horizon)})
        print(dataset_id, 'qualified', len(qualified), names[entry], '->', names[target],
              final_q['structure'], flush=True)
    context = {'dataset_id': dataset_id, 'graph_fingerprint': gt.graph_fingerprint(graph),
               'action_catalog_fingerprint': gt.catalog_fingerprint(actions),
               'action_model_version': config['action_model_version'], 'scheduling': scheduling,
               'source_zip_sha256': yaml.safe_load(Path(config['manifest']).read_text(encoding='utf-8'))
               ['integrity']['source_zip_sha256']}
    return qualified, context


def source_highvalue_map(config):
    """ObjectIdentifier -> highvalue property as recorded by the source (graph nodes do not carry it)."""
    data = load_dataset(config['dataset_dir'], config['manifest'])
    return {obj['ObjectIdentifier']: bool(obj['Properties'].get('highvalue'))
            for objects in data.values() for obj in objects}


def public(task, split):
    keys = ('task_id', 'dataset_id', 'entry', 'target', 'entry_name', 'target_name', 'target_tier',
            'estimated_action_distance', 'goal_mode', 'horizon', 'target_security_class',
            'target_eligibility_reason', 'target_sid', 'source_highvalue_property', 'entry_security_class',
            'entry_eligibility_reason', 'entry_source_highvalue_property')
    out = {k: task[k] for k in keys}
    out.update(split=split, canonical_minimal_path_count=task['qualification']['structure']['minimal_path_count'],
               structure=task['qualification']['structure'], criteria=task['qualification']['criteria'],
               replay_validity=1.0 if task['label']['replay_all_passed'] else 0.0,
               search_status=task['label']['search_status'], limits=task['label']['limits'])
    return out


def assemble_run(args, base, train_dev_pool, test_pool, contexts, log, counters, extra=None):
    """Pick 8/4/4, write protocol, train/dev labels, structural test receipts and the manifest (no publish)."""
    train_dev = select_entry_disjoint(train_dev_pool, sum(SPLITS.values()), args.seed)
    test = select_entry_disjoint(test_pool, 4, args.seed)
    status = 'completed' if train_dev and test else 'insufficient_qualified_tasks'
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    run = Path(base) / run_id
    run.mkdir(parents=True)
    with (run / 'screening_log.csv').open('w', newline='', encoding='utf-8') as stream:
        fields = ['dataset_id', 'sequence', 'entry', 'target', 'estimated_distance', 'screen_status',
                  'minimal_paths', 'decision', 'failed_criteria']
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(log)
    shortage = {'train_development': max(0, 12 - len(train_dev_pool)), 'test': max(0, 4 - len(test_pool)),
                'qualified_train_development_pool': len(train_dev_pool), 'qualified_test_pool': len(test_pool)}
    strip = lambda c: {k: v for k, v in c.items() if k != 'scheduling'}
    manifest = {'protocol_version': PROTOCOL_VERSION, 'run_id': run_id, 'status': status, 'seed': args.seed,
                'horizon': args.horizon, 'screen_limits': SCREEN, 'official_limits': OFFICIAL, 'primary_k': PRIMARY_K,
                'counters': {**counters, 'decisions': {d: sum(r['decision'] == d for r in log)
                                                       for d in sorted({r['decision'] for r in log})}},
                'shortage': shortage, 'published': False,
                'contract_sha256': sha256_file(CONTRACT), 'source_fingerprint': source_fingerprint()['sha256'],
                'datasets': {'train_development': [strip(c) for c in contexts['train_development']],
                             'test': strip(contexts['test'])},
                'selection_uses': 'structure_only', 'learned_or_planner_output_used': False,
                'test_labels_exported': False, 'files': {}, **(extra or {})}
    if status == 'completed':
        tasks = [public(t, 'train') for t in train_dev[:8]] + [public(t, 'development') for t in train_dev[8:]]
        tasks_test = [public(t, 'test') for t in test]
        protocol = {'protocol_version': PROTOCOL_VERSION, 'status': 'completed', 'seed': args.seed,
                    'entry_disjoint_within_graph': True, 'task_counts': {'total': 16, 'train': 8, 'development': 4,
                                                                         'test': 4},
                    'train_tasks': tasks[:8], 'development_tasks': tasks[8:], 'test_tasks': tasks_test,
                    'test_graph_holdout': True, 'primary_scope': 'internal_dependency',
                    'candidate_universe': 'transition_dependency'}
        (run / 'protocol.json').write_text(json.dumps(protocol, indent=2, sort_keys=True), encoding='utf-8')
        labels = [{**public(t, s), 'candidates': t['label']['candidates'], 'paths': t['label']['paths'],
                   'clone_isolation': t['label']['clone_isolation']}
                  for s, group in (('train', train_dev[:8]), ('development', train_dev[8:])) for t in group]
        (run / 'ground_truth_train_dev.json').write_text(json.dumps(labels, indent=2, sort_keys=True),
                                                         encoding='utf-8')
        receipts = [{'task_id': t['task_id'], 'split': t['split'], 'dataset_id': t['dataset_id'],
                     'structure': t['structure'], 'criteria': t['criteria']} for t in tasks + tasks_test]
        (run / 'qualification_receipts.json').write_text(json.dumps(receipts, indent=2, sort_keys=True),
                                                         encoding='utf-8')
    else:
        (run / 'qualification_receipts.json').write_text(json.dumps(
            {'status': status, 'shortage': shortage}, indent=2), encoding='utf-8')
    for path in sorted(run.iterdir()):
        manifest['files'][path.name] = sha256_file(path)
    (run / 'discovery_manifest.json').write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding='utf-8')
    print(json.dumps({'status': status, 'run': str(run), 'shortage': shortage,
                      'counters': manifest['counters']}, indent=2))
    return status, run, manifest


def assemble_run(args, base, train_dev_pool, test_pool, contexts, log, counters, extra=None):
    """Pick 8/4/4, write protocol, train/dev labels, structural test receipts and the manifest (no publish)."""
    train_dev = select_entry_disjoint(train_dev_pool, sum(SPLITS.values()), args.seed)
    test = select_entry_disjoint(test_pool, 4, args.seed)
    status = 'completed' if train_dev and test else 'insufficient_qualified_tasks'
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    run = Path(base) / run_id
    run.mkdir(parents=True)
    with (run / 'screening_log.csv').open('w', newline='', encoding='utf-8') as stream:
        fields = ['dataset_id', 'sequence', 'entry', 'target', 'estimated_distance', 'screen_status',
                  'minimal_paths', 'decision', 'failed_criteria']
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(log)
    shortage = {'train_development': max(0, 12 - len(train_dev_pool)), 'test': max(0, 4 - len(test_pool)),
                'qualified_train_development_pool': len(train_dev_pool), 'qualified_test_pool': len(test_pool)}
    strip = lambda c: {k: v for k, v in c.items() if k != 'scheduling'}
    manifest = {'protocol_version': PROTOCOL_VERSION, 'run_id': run_id, 'status': status, 'seed': args.seed,
                'horizon': args.horizon, 'screen_limits': SCREEN, 'official_limits': OFFICIAL, 'primary_k': PRIMARY_K,
                'counters': {**counters, 'decisions': {d: sum(r['decision'] == d for r in log)
                                                       for d in sorted({r['decision'] for r in log})}},
                'shortage': shortage, 'published': False,
                'contract_sha256': sha256_file(CONTRACT), 'source_fingerprint': source_fingerprint()['sha256'],
                'datasets': {'train_development': [strip(c) for c in contexts['train_development']],
                             'test': strip(contexts['test'])},
                'selection_uses': 'structure_only', 'learned_or_planner_output_used': False,
                'test_labels_exported': False, 'files': {}, **(extra or {})}
    if status == 'completed':
        tasks = [public(t, 'train') for t in train_dev[:8]] + [public(t, 'development') for t in train_dev[8:]]
        tasks_test = [public(t, 'test') for t in test]
        protocol = {'protocol_version': PROTOCOL_VERSION, 'status': 'completed', 'seed': args.seed,
                    'entry_disjoint_within_graph': True, 'task_counts': {'total': 16, 'train': 8, 'development': 4,
                                                                         'test': 4},
                    'train_tasks': tasks[:8], 'development_tasks': tasks[8:], 'test_tasks': tasks_test,
                    'test_graph_holdout': True, 'primary_scope': 'internal_dependency',
                    'candidate_universe': 'transition_dependency'}
        (run / 'protocol.json').write_text(json.dumps(protocol, indent=2, sort_keys=True), encoding='utf-8')
        labels = [{**public(t, s), 'candidates': t['label']['candidates'], 'paths': t['label']['paths'],
                   'clone_isolation': t['label']['clone_isolation']}
                  for s, group in (('train', train_dev[:8]), ('development', train_dev[8:])) for t in group]
        (run / 'ground_truth_train_dev.json').write_text(json.dumps(labels, indent=2, sort_keys=True),
                                                         encoding='utf-8')
        receipts = [{'task_id': t['task_id'], 'split': t['split'], 'dataset_id': t['dataset_id'],
                     'structure': t['structure'], 'criteria': t['criteria']} for t in tasks + tasks_test]
        (run / 'qualification_receipts.json').write_text(json.dumps(receipts, indent=2, sort_keys=True),
                                                         encoding='utf-8')
    else:
        (run / 'qualification_receipts.json').write_text(json.dumps(
            {'status': status, 'shortage': shortage}, indent=2), encoding='utf-8')
    for path in sorted(run.iterdir()):
        manifest['files'][path.name] = sha256_file(path)
    (run / 'discovery_manifest.json').write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding='utf-8')
    print(json.dumps({'status': status, 'run': str(run), 'shortage': shortage,
                      'counters': manifest['counters']}, indent=2))
    return status, run, manifest


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--seed', type=int, default=20261024)
    parser.add_argument('--horizon', type=int, default=6)
    parser.add_argument('--max-pairs', type=int, default=4000)
    parser.add_argument('--screen-seconds', type=float, default=900.0)
    parser.add_argument('--output-dir', type=Path, default=BASE)
    parser.add_argument('--publish', action='store_true')
    args = parser.parse_args(argv)
    counters = {'pairs_screened': 0}
    log = []
    train_dev_pool, train_dev_context = screen_graph(ROOT / 'configs/datasets' / f'{TRAIN_DEV_DATASET}.yaml', args,
                                                     sum(SPLITS.values()), counters, log)
    test_pool, test_context = screen_graph(ROOT / 'configs/datasets' / f'{TEST_DATASET}.yaml', args, 4, counters, log)
    status, run, manifest = assemble_run(args, args.output_dir, train_dev_pool, test_pool,
                                         {'train_development': [train_dev_context], 'test': test_context}, log,
                                         counters)
    if status == 'completed' and args.publish:
        publish(run, manifest)
    return 0 if status == 'completed' else 1


def publish(run, manifest):
    protocol_path = run / 'protocol.json'
    protocol = json.loads(protocol_path.read_text(encoding='utf-8'))
    for task in protocol['train_tasks'] + protocol['development_tasks'] + protocol['test_tasks']:
        validate_task_semantics(task)  # nothing is written when any task lacks target/entry semantics
    digest = sha256_file(protocol_path)
    for name, expected in manifest['files'].items():
        if sha256_file(run / name) != expected:
            raise ValueError('Artifact changed before publication')
    manifest = {**manifest, 'published': True}
    manifest_path = run / 'discovery_manifest.json'
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding='utf-8')
    config = {'protocol_version': PROTOCOL_VERSION, 'status': 'completed', 'run_id': manifest['run_id'],
              'artifact': protocol_path.relative_to(ROOT).as_posix(), 'artifact_sha256': digest,
              'seed': manifest['seed'], 'task_counts': {'total': 16, 'train': 8, 'development': 4, 'test': 4},
              'role': 'choke_point_benchmark', 'path_discovery_protocol': 'configs/evaluation/adsynth_task_protocol.yaml'}
    pointer = {'run_id': manifest['run_id'], 'relative_path': run.name, 'status': 'completed', 'validated': True,
               'protocol_file': 'protocol.json', 'protocol_sha256': digest,
               'manifest_sha256': sha256_file(manifest_path)}
    CONFIG.write_text(yaml.safe_dump(config, sort_keys=False), encoding='utf-8')
    (run.parent / 'current.json').write_text(json.dumps(pointer, indent=2), encoding='utf-8')


if __name__ == '__main__':
    raise SystemExit(main())
