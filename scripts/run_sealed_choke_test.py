"""Sealed test evaluator: the one official run of the four locked test tasks with a frozen configuration.

Stages, in order: verify the frozen config -> predict (no label access) -> write and hash predictions and replay
evidence -> open labels -> score -> verdict. There are no tuning options; the command line only names the frozen
config, an optional technical rerun reason, and --verify-only.
"""
import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT))

from rladpath.env.attack_path_env import AttackPathEnv  # noqa: E402
from rladpath.evaluation import choke_point_evaluator as ev  # noqa: E402
from rladpath.evaluation import choke_point_ground_truth as gt  # noqa: E402
from rladpath.evaluation import choke_point_sealed as sealed  # noqa: E402
from scripts import run_choke_point_predictor as runner  # noqa: E402
from scripts.generate_choke_point_ground_truth import load_model  # noqa: E402

OUT_ROOT = ROOT / 'outputs/choke_point_predictor_test'
LEDGER = OUT_ROOT / 'OFFICIAL_RUN.json'
OFFICIAL_LIMITS = {'max_states': 400000, 'max_seconds': 120.0, 'max_raw_paths': 400000}
METRICS = (*ev.METRIC_FIELDS, 'replay_validity', 'returned_candidate_count')


def now():
    return datetime.now(timezone.utc).isoformat()


class OpenedLabels:
    """Positives for the test tasks; built only by the scoring stage."""

    def __init__(self, positives):
        self._positives = positives

    def positives(self, task_id, split):
        return self._positives[task_id]


def write_jsonl(path, rows):
    with Path(path).open('w', encoding='utf-8') as handle:
        for row in rows:
            handle.write(json.dumps(row) + '\n')


def write_csv(path, rows):
    runner.write_csv(path, rows)


def predict_stage(out, config, protocol, manifest, tasks):
    models, main, diagnostics, slices = {}, [], [], {}
    for task in tasks:
        env, catalog_size, _ = runner.build_env(models, task, manifest)
        m, d, _ = runner.predict_task(env, task, config, with_sensitivity=False)
        main += m
        diagnostics += d
        slices[task['task_id']] = {'slice_action_count': len(env.actions_dict), 'catalog_action_count': catalog_size}
        print('predicted', task['task_id'], flush=True)
    write_jsonl(out / 'predictions.jsonl', main)
    write_jsonl(out / 'diagnostic_predictions.jsonl', diagnostics)
    write_jsonl(out / 'replay_evidence.jsonl', [
        {'task_id': p['task_id'], 'method': p['method'], 'seed': p['seed'], 'replay_validity': p['replay_validity'],
         'successful_path_count': p['successful_path_count'], 'minimization': p['minimization']} for p in main])
    lock = {'predictions_locked_at': now(),
            'files': {n: sealed.sha_file(out / n) for n in ('predictions.jsonl', 'diagnostic_predictions.jsonl',
                                                              'replay_evidence.jsonl')}}
    (out / 'predictions_lock.json').write_text(json.dumps(lock, indent=2), encoding='utf-8')
    return main, slices, lock


def open_labels(out, lock, tasks, manifest):
    """Scoring stage only: refuses to open labels unless the locked prediction files are unchanged."""
    for name, digest in lock['files'].items():
        if sealed.sha_file(out / name) != digest:
            raise sealed.FrozenConfigError(f'{name} changed after the predictions were locked')
    models, positives, checks = {}, {}, {}
    for task in tasks:
        if task['dataset_id'] not in models:
            models[task['dataset_id']] = load_model(ROOT / 'configs/datasets' / f"{task['dataset_id']}.yaml")
        config, graph, actions = models[task['dataset_id']]
        env = AttackPathEnv(graph, actions, task['entry'], task['target'], task['horizon'], task['goal_mode'],
                            action_model_version=config['action_model_version'])
        labelled = gt.label_task(env, **OFFICIAL_LIMITS)
        if labelled['ground_truth_status'] != 'complete':
            raise RuntimeError(f"ground truth for {task['task_id']} is not complete: {labelled['search_status']}")
        positives[task['task_id']] = {c['identity']['key'] for c in labelled['candidates']
                                      if c['scope'] == ev.PRIMARY_SCOPE and c['label'] == ev.PRIMARY_LABEL
                                      and c['identity']['subtype'] == ev.PRIMARY_SUBTYPE}
        checks[task['task_id']] = {'ground_truth_complete': True, 'positive_count': len(positives[task['task_id']]),
                                   'path_count_matches_protocol': labelled['successful_path_count']
                                   == task['structure']['minimal_path_count']}
    return OpenedLabels(positives), checks


def score_stage(out, config, tasks, main, labels, label_checks):
    index = {t['task_id']: ('test', t) for t in tasks}
    seed_rows = runner.metric_rows(main, labels, index)
    task_rows = sealed.per_task_results(seed_rows, METRICS)
    compare = config['comparison']
    methods = [m for m in sealed.MAIN_METHODS]
    comparisons = [sealed.win_tie_loss(task_rows, 'q_learning', base, compare['metric'], compare['tie_tolerance'])
                   for base in ('bfs', 'dijkstra')]
    macro = []
    for method in methods:
        rows = [r for r in task_rows if r['method'] == method]
        scored = [r for r in rows if r['precision_at_1'] is not None]
        ranks = [r['first_positive_rank'] for r in scored if r['first_positive_rank'] is not None]
        macro.append({'method': method, 'aggregation_level': 'macro_over_tasks', 'task_count': len(rows),
                      'sample_count': sum(r['samples'] for r in rows),
                      **{f: (sum(r[f] for r in scored if r[f] is not None) / len(scored) if scored else None)
                         for f in METRICS},
                      'median_first_positive_rank': sorted(ranks)[len(ranks) // 2] if ranks else None})
    stability = []
    for task in tasks:
        rankings = [p['extended_ranking_keys'] for p in main if p['task_id'] == task['task_id']
                    and p['method'] == 'q_learning']
        stability.append({'task_id': task['task_id'], 'training_seeds': len(rankings), **ev.seed_stability(rankings)})
    replay_ok = all(p['replay_validity'] in (1.0, None) for p in main) and all(
        c['ground_truth_complete'] for c in label_checks.values())
    result = sealed.verdict(task_rows, comparisons, replay_ok, len(tasks), compare['metric'], compare['tie_tolerance'])
    write_csv(out / 'per_seed_metrics.csv', seed_rows)
    write_csv(out / 'per_task_metrics.csv', task_rows)
    write_csv(out / 'method_comparison.csv', macro)
    write_csv(out / 'win_tie_loss.csv', comparisons)
    write_csv(out / 'seed_stability.csv', stability)
    (out / 'verdict.json').write_text(json.dumps({
        'verdict': result, 'allowed_verdicts': list(sealed.VERDICTS), 'test_task_count': len(tasks),
        'comparison_metric': compare['metric'], 'tie_tolerance': compare['tie_tolerance'],
        'statistical_claims': 'none: four tasks do not support a superiority or generalization claim',
        'win_tie_loss': comparisons, 'label_checks': label_checks}, indent=2), encoding='utf-8')
    return result


def run(args):
    config = sealed.verify_frozen(args.frozen_config, ROOT)
    protocol = json.loads((runner.PROTOCOL_RUN / 'protocol.json').read_text(encoding='utf-8-sig'))
    manifest = json.loads((runner.PROTOCOL_RUN / 'discovery_manifest.json').read_text(encoding='utf-8-sig'))
    tasks = sealed.check_test_tasks(protocol, config)
    if args.verify_only:
        print(json.dumps({'frozen_config_verified': True, 'config_sha256': config['config_sha256'],
                          'test_tasks': len(tasks), 'test_split_executed': False}))
        return None
    ledger = sealed.Ledger(LEDGER)
    run_id, attempt = ledger.begin(config['config_sha256'], datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'),
                                   now(), args.rerun_reason)
    out = OUT_ROOT / run_id / f'attempt_{attempt}'
    out.mkdir(parents=True)
    try:
        main, slices, lock = predict_stage(out, config, protocol, manifest, tasks)
        opened_at = now()
        labels, checks = open_labels(out, lock, tasks, manifest)
        result = score_stage(out, config, tasks, main, labels, checks)
        (out / 'run_manifest.json').write_text(json.dumps({
            'official_run_id': run_id, 'attempt': attempt, 'phase': 'sealed_test', 'frozen_config_sha256': config['config_sha256'],
            'frozen_config_file_sha256': sealed.sha_file(args.frozen_config),
            'predictions_locked_at': lock['predictions_locked_at'], 'labels_opened_at': opened_at,
            'prediction_files': lock['files'], 'slice_by_task': slices, 'verdict': result, 'published': False,
            'tasks': [t['task_id'] for t in tasks]}, indent=2), encoding='utf-8')
        ledger.finish('evaluated', now(), {'verdict': result})
    except Exception as error:  # noqa: BLE001 - recorded as a technical failure, never as an evaluated run
        (out / 'FAILED_TECHNICAL.json').write_text(json.dumps({'error': repr(error), 'at': now()}, indent=2),
                                                    encoding='utf-8')
        ledger.finish('failed_technical', now(), repr(error))
        raise
    print(result, out)
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description='Run the one official sealed test with a frozen config.')
    parser.add_argument('--frozen-config', type=Path, required=True)
    parser.add_argument('--rerun-reason', help='technical reason; only for a rerun after a failed_technical attempt')
    parser.add_argument('--verify-only', action='store_true')
    run(parser.parse_args(argv))


if __name__ == '__main__':
    main()
