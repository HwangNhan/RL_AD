"""Execute the locked ADSynth generation plan for choke_point_benchmark_v2.

  python scripts/run_choke_generation_plan.py --lock            # hash plan + code, print run id
  python scripts/run_choke_generation_plan.py --run <run_id>    # generate, qualify, register, assemble (no publish)

Nothing is published and no test label is exported. A changed locked file aborts the run.
"""
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sys
import time
from types import SimpleNamespace

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))

from rladpath.api.intake import admit  # noqa: E402
from rladpath.api.service import CONFIG_DATASETS_DIR, UPLOADS_DIR  # noqa: E402
from rladpath.data.snapshot_importer import ImportLimits, import_snapshot  # noqa: E402
from rladpath.evaluation import choke_point_ground_truth as gt  # noqa: E402
from rladpath.evaluation.adsynth_discovery import lower_bound_action_distances, stable_digest  # noqa: E402
from rladpath.evaluation.choke_point_protocol import select_entry_disjoint  # noqa: E402
from rladpath.evaluation.choke_point_targets import entry_eligibility, target_eligibility  # noqa: E402
import close_adsynth_registration  # noqa: E402
from convert_adsynth_to_sharphound import convert_adsynth_to_sharphound  # noqa: E402
from generate_adsynth_candidate import generate, source_fingerprint  # noqa: E402
from scripts import discover_choke_point_protocol_v2 as disc  # noqa: E402

PLAN = ROOT / 'configs/evaluation/adsynth_generation_plan_choke_v2.yaml'
BASE = ROOT / 'outputs/adsynth_generation_candidates'
LOCKED = ['configs/evaluation/adsynth_generation_plan_choke_v2.yaml',
          'configs/evaluation/choke_point_ground_truth_contract.yaml',
          'src/rladpath/evaluation/choke_point_ground_truth.py', 'src/rladpath/evaluation/choke_point_protocol.py',
          'src/rladpath/evaluation/choke_point_targets.py', 'src/rladpath/evaluation/adsynth_discovery.py',
          'scripts/generate_adsynth_candidate.py', 'scripts/audit_adsynth_source.py',
          'scripts/convert_adsynth_to_sharphound.py', 'scripts/discover_choke_point_protocol_v2.py',
          'scripts/run_choke_generation_plan.py', 'scripts/close_adsynth_registration.py']


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_plan():
    return yaml.safe_load(PLAN.read_text(encoding='utf-8'))


def lock():
    plan = load_plan()
    source = Path(plan['adsynth']['source_path'])
    fingerprint = source_fingerprint(source)
    if fingerprint != plan['adsynth']['source_fingerprint_sha256']:
        raise SystemExit('ADSynth source fingerprint differs from the plan; refusing to lock')
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    out = BASE / run_id
    out.mkdir(parents=True)
    record = {'run_id': run_id, 'locked_utc': datetime.now(timezone.utc).isoformat(),
              'plan_sha256': sha256_file(PLAN), 'source_fingerprint_sha256': fingerprint,
              'files': {p: sha256_file(ROOT / p) for p in LOCKED}, 'generation_started': False}
    (out / 'PLAN_LOCK.json').write_text(json.dumps(record, indent=2, sort_keys=True), encoding='utf-8')
    print(json.dumps(record, indent=2))
    return run_id


def verify_lock(run_id):
    record = json.loads((BASE / run_id / 'PLAN_LOCK.json').read_text(encoding='utf-8'))
    changed = [p for p, digest in record['files'].items() if sha256_file(ROOT / p) != digest]
    if changed:
        raise SystemExit(f'Locked files changed after the plan was locked: {changed}')
    plan = load_plan()
    if source_fingerprint(Path(plan['adsynth']['source_path'])) != record['source_fingerprint_sha256']:
        raise SystemExit('ADSynth source changed after locking')
    return record


def preflight(config_path, holdout):
    """Structure-only measurement of a staged graph; no RL, BFS or Dijkstra output."""
    config, graph, actions = disc.load_model(config_path)
    highvalue = disc.source_highvalue_map(config)
    acted = {a['target'] for a in actions.values()}
    meta = {n: target_eligibility(n, d, highvalue.get(n, False)) for n, d in graph.nodes(data=True)}
    targets = sorted(n for n, m in meta.items() if m['eligible'] and n in acted)
    distances = lower_bound_action_distances(graph, actions, targets, horizon=10)
    entries = [n for n, d in graph.nodes(data=True) if d.get('type') in ('User', 'Computer')]
    reachable = [(e, t, distances[t][e]) for t in targets for e in entries if e in distances[t] and e != t]
    eligible = [(e, t, d) for e, t, d in reachable
                if entry_eligibility(graph, e, highvalue.get(e, False), t)['eligible']]
    kinds = {}
    for n, d in graph.nodes(data=True):
        kinds.setdefault(d.get('type'), [0, 0])
        kinds[d.get('type')][0] += 1
        kinds[d.get('type')][1] += bool(highvalue.get(n))
    result = {'nodes': graph.number_of_nodes(), 'edges': graph.number_of_edges(), 'actions': len(actions),
              'eligible_targets': len(targets),
              'target_classes': {c: sum(meta[t]['target_security_class'] == c for t in targets)
                                 for c in ('tier0_group', 'high_privilege_group', 'domain_object',
                                           'source_highvalue_object')},
              'reachable_pairs_any_entry': len(reachable), 'entry_eligible_pairs': len(eligible),
              'distinct_entries': len({e for e, _, _ in eligible}), 'distinct_targets': len({t for _, t, _ in eligible}),
              'pairs_lower_bound_distance_at_least_2': sum(d >= 2 for _, _, d in eligible),
              'entries_with_distance_at_least_2': len({e for e, _, d in eligible if d >= 2}),
              'source_highvalue_by_type': {k: {'objects': v[0], 'highvalue': v[1]} for k, v in kinds.items()}}
    result['passes'] = (result['distinct_entries'] >= 4 and result['distinct_targets'] >= 2) if holdout \
        else result['entry_eligible_pairs'] > 0
    return result


def prepare_candidate(plan, run_dir, seed, holdout):
    out = run_dir / f'seed{seed}'
    source = Path(plan['adsynth']['source_path'])
    preset = source / plan['profile']['preset']
    if sha256_file(preset) != plan['profile']['preset_sha256']:
        raise SystemExit('Preset differs from the plan')
    generate(source, preset, seed, out)
    raw = next((out / 'source').glob('*.json'))
    converted = out / 'converted'
    converted.mkdir(exist_ok=True)
    archive = converted / f'adsynth_seed{seed}.zip'
    convert_adsynth_to_sharphound(raw, archive, report_path=converted / 'conversion_report.json')
    snapshot = out / 'snapshot'
    import_snapshot(archive, snapshot, stage='AD_SNAPSHOT', snapshot_role='standalone',
                    dataset_id=f'CAND_{seed}', limits=ImportLimits())
    config = {'dataset_id': f'CAND_{seed}', 'stage': 'AD_SNAPSHOT', 'snapshot_role': 'standalone',
              'action_model_version': 'a3-capabilities-v2', 'dataset_dir': str(snapshot / 'json'),
              'manifest': str(snapshot / 'manifest.yaml'), 'output_dir': str(out / 'build'), 'visibility': 'private'}
    config_path = out / 'staging_config.yaml'
    config_path.write_text(yaml.safe_dump(config), encoding='utf-8')
    info = preflight(config_path, holdout)
    (out / 'preflight.json').write_text(json.dumps(info, indent=2, sort_keys=True), encoding='utf-8')
    print(f'seed {seed}: preflight', {k: info[k] for k in ('nodes', 'actions', 'eligible_targets', 'entry_eligible_pairs',
                                                           'distinct_entries', 'distinct_targets', 'passes')}, flush=True)
    return {'seed': seed, 'dir': out, 'config': config_path, 'raw': raw, 'archive': archive, 'preflight': info,
            'dataset_id': f'CAND_{seed}'}


def register_candidate(candidate):
    """Register a qualifying staged graph through the production intake; graph must reload identically."""
    identity = admit(candidate['archive'], root=ROOT, uploads=UPLOADS_DIR, registry=CONFIG_DATASETS_DIR,
                     started=time.perf_counter())
    source_dir = UPLOADS_DIR / identity / 'conversion/source'
    source_dir.mkdir(parents=True, exist_ok=True)
    raw_copy = source_dir / candidate['raw'].name
    shutil.copyfile(candidate['raw'], raw_copy)
    close_adsynth_registration.close(identity, raw_copy)
    _, graph, actions = disc.load_model(ROOT / 'configs/datasets' / f'{identity}.yaml')
    _, staged_graph, staged_actions = disc.load_model(candidate['config'])
    same = (gt.graph_fingerprint(graph) == gt.graph_fingerprint(staged_graph)
            and gt.catalog_fingerprint(actions) == gt.catalog_fingerprint(staged_actions))
    if not same:
        raise SystemExit(f'Registered graph {identity} differs from the staged candidate')
    return identity


def remap(tasks, old, new, horizon):
    for task in tasks:
        if task['dataset_id'] == old:
            task['dataset_id'] = new
            task['task_id'] = disc.task_id(new, task['entry'], task['target'], horizon)


def run(run_id):
    record = verify_lock(run_id)
    plan = load_plan()
    run_dir = BASE / run_id
    contract = plan['task_contract']
    args = SimpleNamespace(seed=plan['seeds']['selection_seed'], horizon=contract['horizon'], max_pairs=5000,
                           screen_seconds=1500.0)
    counters, log, candidates = {'pairs_screened': 0}, [], []
    source_run = ROOT / plan['existing_train_development_pairs']['source_run'] / 'screening_log.csv'
    with source_run.open(newline='', encoding='utf-8') as handle:
        fixed = [(r['entry'], r['target']) for r in csv.DictReader(handle)
                 if r['dataset_id'] == plan['existing_train_development_pairs']['dataset_id']
                 and r['decision'] == 'qualified']
    existing_cfg = ROOT / 'configs/datasets' / f"{plan['existing_train_development_pairs']['dataset_id']}.yaml"
    pool, ctx = disc.screen_graph(existing_cfg, args, 12, counters, log, fixed_pairs=fixed)
    train_dev_pool, train_dev_ctx, staged = list(pool), [ctx], {}
    for seed in plan['seeds']['train_development']:
        if select_entry_disjoint(train_dev_pool, 12, args.seed) is not None:
            break
        candidate = prepare_candidate(plan, run_dir, seed, holdout=False)
        candidates.append({'seed': seed, 'role': 'train_development', 'preflight_passes': candidate['preflight']['passes']})
        if not candidate['preflight']['passes']:
            continue
        found, ctx = disc.screen_graph(candidate['config'], args, 12, counters, log, existing_pool=train_dev_pool)
        candidates[-1]['qualified_tasks'] = len(found)
        if found:
            staged[candidate['dataset_id']] = candidate
        train_dev_pool += found
        train_dev_ctx.append({**ctx, 'candidate_seed': seed})
    test_pool, test_ctx = [], None
    for seed in plan['seeds']['holdout']:
        candidate = prepare_candidate(plan, run_dir, seed, holdout=True)
        candidates.append({'seed': seed, 'role': 'holdout', 'preflight_passes': candidate['preflight']['passes']})
        if not candidate['preflight']['passes']:
            continue
        found, ctx = disc.screen_graph(candidate['config'], args, 4, counters, log)
        candidates[-1]['qualified_tasks'] = len(found)
        if select_entry_disjoint(found, 4, args.seed) is not None:
            test_pool, test_ctx = found, {**ctx, 'candidate_seed': seed}
            staged[candidate['dataset_id']] = candidate
            break
    registered = {}
    if select_entry_disjoint(train_dev_pool, 12, args.seed) is not None and test_pool:
        for staged_id, candidate in staged.items():
            registered[staged_id] = register_candidate(candidate)
        for old, new in registered.items():
            remap(train_dev_pool, old, new, args.horizon)
            remap(test_pool, old, new, args.horizon)
            for context in train_dev_ctx + [test_ctx]:
                if context['dataset_id'] == old:
                    context['dataset_id'] = new
    contexts = {'train_development': train_dev_ctx,
                'test': test_ctx or {'dataset_id': None, 'note': 'no holdout seed satisfied the rule'}}
    extra = {'plan_lock': {'run_id': run_id, 'plan_sha256': record['plan_sha256']}, 'candidates': candidates,
             'registered_candidate_graphs': registered, 'fixed_pairs_requalified': len(fixed)}
    status, out, manifest = disc.assemble_run(args, ROOT / 'outputs/choke_point_protocol_v2', train_dev_pool, test_pool,
                                              contexts, log, counters, extra=extra)
    (run_dir / 'RESULT.json').write_text(json.dumps({'status': status, 'protocol_run': out.name,
                                                     'candidates': candidates, 'registered': registered,
                                                     'counters': counters}, indent=2), encoding='utf-8')
    return 0 if status == 'completed' else 1


def main(argv=None):
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--lock', action='store_true')
    group.add_argument('--run', metavar='RUN_ID')
    args = parser.parse_args(argv)
    if args.lock:
        lock()
        return 0
    return run(args.run)


if __name__ == '__main__':
    raise SystemExit(main())
