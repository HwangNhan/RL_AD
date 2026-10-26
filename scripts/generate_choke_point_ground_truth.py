"""Generate choke-point ground-truth artifacts for ADSynth train/development tasks and A3 Real V2 ACL.

The locked test split is refused. Labels come only from exact action-state enumeration
(rladpath.evaluation.choke_point_ground_truth); no planner or learned policy is involved.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
from time import perf_counter

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from rladpath.actions.action_model import build_action_candidates  # noqa: E402
from rladpath.data.dataset_config import load_dataset_config  # noqa: E402
from rladpath.data.loader import load_dataset  # noqa: E402
from rladpath.env.attack_path_env import AttackPathEnv  # noqa: E402
from rladpath.evaluation import choke_point_ground_truth as gt  # noqa: E402
from rladpath.graph.capability_graph import build_multigraph  # noqa: E402
from rladpath.scenarios import resolve_and_validate_goal_spec, validate_scenario  # noqa: E402

CONTRACT = ROOT / 'configs/evaluation/choke_point_ground_truth_contract.yaml'
ALLOWED_SPLITS = ('train', 'development')


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_model(config_path):
    config = load_dataset_config(config_path, ROOT)
    graph = build_multigraph(load_dataset(config['dataset_dir'], config['manifest']),
                             action_model_version=config['action_model_version'])
    return config, graph, build_action_candidates(graph)


def select_tasks(protocol, splits):
    refused = set(splits) - set(ALLOWED_SPLITS)
    if refused:
        raise ValueError(f'Refusing splits {sorted(refused)}: test-set ground truth is not generated in this phase')
    return [{**task, 'split': split} for split in splits for task in protocol[split + '_tasks']]


def context(config, graph, actions):
    return {'dataset_id': config['dataset_id'], 'graph_fingerprint': gt.graph_fingerprint(graph),
            'action_catalog_fingerprint': gt.catalog_fingerprint(actions)}


def summarize(record):
    candidates = record.get('candidates', [])
    return {'subtype_counts': dict(Counter(c['identity']['subtype'] for c in candidates)),
            'label_counts': dict(Counter(c['label'] for c in candidates)),
            'hard_internal': [c['identity']['key'] for c in candidates if c['label'] == 'hard_internal_choke_point']}


def adsynth_records(protocol_path, splits, limits):
    protocol = json.loads(protocol_path.read_text(encoding='utf-8'))
    config, graph, actions = load_model(ROOT / 'configs/datasets' / (protocol['dataset_id'] + '.yaml'))
    base = context(config, graph, actions)
    rows = []
    for task in select_tasks(protocol, splits):
        env = AttackPathEnv(graph, actions, task['entry'], task['target'], task['horizon'], task['goal_mode'],
                            action_model_version=config['action_model_version'])
        started = perf_counter()
        label = gt.label_task(env, **limits)
        rows.append({**base, 'task_id': task['task_id'], 'split': task['split'], 'entry': task['entry'],
                     'target': task['target'], 'goal_mode': task['goal_mode'], 'horizon': task['horizon'],
                     'protocol_run_id': protocol['run_id'], 'seconds': perf_counter() - started,
                     **label, 'summary': summarize(label)})
        print(task['split'], task['task_id'], label['search_status'], label['successful_path_count'],
              summarize(label)['label_counts'], flush=True)
    return rows


def a3_records(limits):
    scenario_path = ROOT / 'configs/scenarios/a3_real_v2_acl_replication.yaml'
    scenario = yaml.safe_load(scenario_path.read_text(encoding='utf-8'))
    config, graph, actions = load_model(ROOT / 'configs/datasets' / (scenario['dataset_id'] + '.yaml'))
    entry, target = validate_scenario(scenario, config['dataset_id'], graph, actions)
    env = AttackPathEnv(graph, actions, entry, target, 10, scenario['goal_mode'],
                        goal_spec=resolve_and_validate_goal_spec(scenario, graph, entry, target),
                        action_model_version=config['action_model_version'])
    label = gt.label_task(env, **limits)
    names = {n: d.get('name') for n, d in graph.nodes(data=True)}
    for candidate in label['candidates']:
        ident = candidate['identity']
        candidate['source_name'], candidate['target_name'] = names.get(ident['source']), names.get(ident['target'])
    acl = {**context(config, graph, actions), 'task_id': 'A3_REAL_V2_ACL_REPLICATION', 'split': 'a3_real_v2',
           'entry': entry, 'target': target, 'goal_mode': scenario['goal_mode'], 'horizon': 10,
           'scenario_file': scenario_path.relative_to(ROOT).as_posix(), **label, 'summary': summarize(label),
           'claim': 'Modeled replication-capable state only; no replication or DCSync executed.'}
    kerberoast = {'task_id': 'A3_REAL_V2_KERBEROAST_TGS', 'split': 'a3_real_v2',
                  'dataset_id': 'A3_REAL_V2_KERBEROAST_ENABLED', 'credential_recovery': False,
                  **gt.not_applicable_record('Event 4769 corroborates a TGS request only',
                                             'action_and_event_corroboration')}
    return [acl, kerberoast]


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--protocol', type=Path,
                        default=ROOT / 'outputs/adsynth_task_discovery/20261022T110335704132Z_12a47666/protocol.json')
    parser.add_argument('--splits', nargs='+', default=list(ALLOWED_SPLITS))
    parser.add_argument('--output-dir', type=Path, default=ROOT / 'outputs/choke_point_ground_truth')
    parser.add_argument('--max-states', type=int, default=400000)
    parser.add_argument('--max-seconds', type=float, default=120.0)
    parser.add_argument('--max-raw-paths', type=int, default=400000)
    args = parser.parse_args(argv)
    select_tasks({'train_tasks': [], 'development_tasks': []}, args.splits)  # refuse any other split early
    limits = {'max_states': args.max_states, 'max_seconds': args.max_seconds, 'max_raw_paths': args.max_raw_paths}
    rows = adsynth_records(args.protocol, args.splits, limits) + a3_records(limits)
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    run = args.output_dir / run_id
    run.mkdir(parents=True)
    (run / 'ground_truth.json').write_text(json.dumps(rows, indent=2, sort_keys=True), encoding='utf-8')
    adsynth = [r for r in rows if r['split'] in ALLOWED_SPLITS]
    manifest = {
        'run_id': run_id, 'contract': CONTRACT.relative_to(ROOT).as_posix(), 'contract_sha256': sha256(CONTRACT),
        'protocol': args.protocol.relative_to(ROOT).as_posix(), 'protocol_sha256': sha256(args.protocol),
        'splits_generated': sorted(args.splits), 'test_split_generated': False, 'limits': limits,
        'files': {'ground_truth.json': sha256(run / 'ground_truth.json')},
        'task_status_counts': dict(Counter(r['ground_truth_status'] for r in rows)),
        'adsynth_search_status_counts': dict(Counter(r['search_status'] for r in adsynth)),
        'adsynth_tasks_with_hard_internal_choke': sum(bool(r['summary']['hard_internal']) for r in adsynth),
        'subtype_counts_adsynth': dict(sum((Counter(r['summary']['subtype_counts']) for r in adsynth), Counter())),
        'label_counts_adsynth': dict(sum((Counter(r['summary']['label_counts']) for r in adsynth), Counter())),
        'clone_isolation_all_unchanged': all(r['clone_isolation']['source_unchanged'] for r in rows
                                             if 'clone_isolation' in r)}
    for row in rows:
        row['contract_sha256'] = manifest['contract_sha256']
    (run / 'ground_truth.json').write_text(json.dumps(rows, indent=2, sort_keys=True), encoding='utf-8')
    manifest['files']['ground_truth.json'] = sha256(run / 'ground_truth.json')
    (run / 'manifest.json').write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding='utf-8')
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
